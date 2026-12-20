#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""メンタルヘルスマスターの「試験対策サイト・エンジン」を exam-prep/engine/ へ取り込む。

取り込み元（mentalhealth-master）は **読むだけ** で、一切書き込まない。
（git archive で取り出したコピーから読むので、作業ツリーにも触れない）

やること:
  1) 取り込み元の HEAD を一時ディレクトリへ git archive で展開
  2) ビルド本線（tools/build_all.py ほか）が import する tools/*.py の依存閉包だけをコピー
     （MH 固有の一括執筆スクリプト・記事バッチ等は持ち込まない）
  3) SPA（index.html）・静的ページ・CSS/JS・ブランド画像をコピー
  4) data/*.csv は「ヘッダー行（スキーマ）だけ」をコピー（MH の問題・記事本文は持ち込まない）
  5) 手書きHTML/JSに焼き込まれた MH 固有語を、エンジンのプレースホルダーへ戻す
     （apply_site_config.py がビルド時に各試験の site-config.json で置換する）
  6) 取り込み元のコミットを engine/ENGINE_SOURCE.json に記録

使い方:
    python3 exam-prep/tools/import_engine.py --from /path/to/mentalhealth-master
    python3 exam-prep/tools/import_engine.py --from ../mentalhealth-master --dry-run

注意: engine/ は丸ごと作り直す。engine/ に直接入れた改修は消えるため、
      エンジン側の改修は exam-prep/engine_patches.py（取り込み後に毎回適用）へ書くこと。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import date
from pathlib import Path

PREP = Path(__file__).resolve().parents[1]
ENGINE = PREP / "engine"

# ビルド本線の入口（ここから import / 実行される tools を辿る）
ENTRY_TOOLS = [
    "build_all.py",
    "build_grade.py",
    "build_site.py",
    "grades.py",
    "scaffold_grade.py",
    "rekey_grade.py",
    "validate_csv.py",
]
EXTRA_TOOL_FILES = ["__init__.py", "index_spa_patch_regions.txt"]

# ルートからコピーする手書きファイル（生成物・MH固有ファイルは含めない）
ROOT_FILES = [
    "index.html",
    "about.html",
    "privacy.html",
    "related-sites.html",
    "404.html",
    "site-pages.css",
    "seo-editorial.css",
    "site-q-index.js",
    "site-analytics.js",
    "sokuhou-selfcheck.js",
    "_headers",
    ".nojekyll",
]
ROOT_DIRS = ["assets/brand"]

# data/ のうち「中身ごと」持ち込む JSON（空の初期値で置き換える）
DATA_JSON_DEFAULTS = {
    "hub_redirects.json": {"compare": {}, "numbers": {}, "mistakes": {}},
    "guide_retired.json": {"updated": "", "_comment": "廃止した記事URL → 移転先", "redirects": {}},
}
# MH 固有の CSV（日程表・速報等）は試験ごとに中身が違うのでスキーマのみ
DATA_CSV_SKIP = {"guide_seo_candidates.csv"}

# 手書きファイルの MH 固有語 → エンジンのプレースホルダー（長いものから順に置換）
# 右辺は tools/apply_site_config.py の replace_all() が site-config.json で置換する語。
NEUTRALIZE = [
    ("© 2026 メンタルヘルス二種マスター学習支援・mentalhealth-master.jp",
     "© 2026 Sampleマスター学習支援・YOUR-DOMAIN.example"),
    ("メンタルヘルス・マネジメント検定II種（ラインケアコース）", "◯◯試験（プレースホルダー）"),
    ("メンタルヘルス・マネジメント検定II種", "◯◯試験（プレースホルダー）"),
    ("メンタルヘルス・マネジメント検定 解答速報", "◯◯試験（プレースホルダー） 解答速報"),
    ("メンタルヘルス二種マスター", "Sampleマスター"),
    ("https://mentalhealth-master.jp", "https://YOUR-DOMAIN.example"),
    ("mentalhealth-master.jp", "YOUR-DOMAIN.example"),
    ("https://forms.gle/N4ZcNRjLyxRbSwsv5", "https://example.com/contact"),
    ("https://forms.gle/XazAUQxqgngAdnwb7", "https://example.com/contact"),
    ("大阪商工会議所", "一般社団法人 試験実施団体"),
]
NEUTRALIZE_TARGETS = ROOT_FILES[:10]


def _tool_deps(tools_dir: Path) -> list[str]:
    seen: set[str] = set()
    stack = list(ENTRY_TOOLS)
    src = (tools_dir / "build_all.py").read_text(encoding="utf-8")
    stack += [m + ".py" for m in re.findall(r"tools/([a-z_0-9]+)\.py", src)]
    stack += re.findall(r"tools/([a-z_0-9]+\.sh)", src)
    while stack:
        f = stack.pop()
        p = tools_dir / f
        if f in seen or not p.is_file():
            continue
        seen.add(f)
        s = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.findall(r"(?:from\s+(?:tools\.|\.)?|import\s+(?:tools\.)?)([a-z_0-9]+)", s):
            if (tools_dir / f"{m}.py").is_file():
                stack.append(f"{m}.py")
        stack += re.findall(r"tools/([a-z_0-9]+\.(?:py|sh|txt|paths))", s)
        for m in re.findall(r"[\"']([a-z_0-9]+\.(?:py|txt|paths|json))[\"']", s):
            if (tools_dir / m).is_file():
                stack.append(m)
    return sorted(seen)


def _export(src_repo: Path, dest: Path) -> str:
    sha = subprocess.run(["git", "-C", str(src_repo), "rev-parse", "HEAD"],
                         check=True, capture_output=True, text=True).stdout.strip()
    tar_path = dest / "src.tar"
    with tar_path.open("wb") as fh:
        subprocess.run(["git", "-C", str(src_repo), "archive", "HEAD"], check=True, stdout=fh)
    with tarfile.open(tar_path) as tf:
        tf.extractall(dest / "src", filter="data")
    tar_path.unlink()
    return sha


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from", dest="src", required=True, help="mentalhealth-master のパス（読むだけ）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    src_repo = Path(args.src).resolve()
    if not (src_repo / "tools" / "build_all.py").is_file():
        raise SystemExit(f"取り込み元にエンジンがありません: {src_repo}")

    with tempfile.TemporaryDirectory(prefix="engine-import-") as tmp:
        tmp_p = Path(tmp)
        sha = _export(src_repo, tmp_p)
        src = tmp_p / "src"
        tools = _tool_deps(src / "tools")
        print(f"取り込み元: {src_repo} @ {sha[:10]} / tools {len(tools)} 本")
        if args.dry_run:
            print("\n".join(tools))
            return 0

        if ENGINE.exists():
            shutil.rmtree(ENGINE)
        (ENGINE / "tools").mkdir(parents=True)
        (ENGINE / "data").mkdir()
        for f in tools + EXTRA_TOOL_FILES:
            if (src / "tools" / f).is_file():
                shutil.copy2(src / "tools" / f, ENGINE / "tools" / f)
        for f in ROOT_FILES:
            shutil.copy2(src / f, ENGINE / f)
        for d in ROOT_DIRS:
            shutil.copytree(src / d, ENGINE / d)
        for csv_path in sorted((src / "data").glob("*.csv")):
            if csv_path.name in DATA_CSV_SKIP:
                continue
            with csv_path.open(encoding="utf-8-sig") as fh:
                header = fh.readline().rstrip("\r\n")
            (ENGINE / "data" / csv_path.name).write_text(header + "\n", encoding="utf-8")
        for name, value in DATA_JSON_DEFAULTS.items():
            (ENGINE / "data" / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        for f in NEUTRALIZE_TARGETS:
            p = ENGINE / f
            text = p.read_text(encoding="utf-8")
            for old, new in NEUTRALIZE:
                text = text.replace(old, new)
            p.write_text(text, encoding="utf-8")

        (ENGINE / "ENGINE_SOURCE.json").write_text(json.dumps({
            "source": "takkenshiken2026-sudo/mentalhealth-master",
            "commit": sha,
            "imported_at": date.today().isoformat(),
            "tools": len(tools),
            "note": "取り込み後の改修は exam-prep/engine_patches.py で適用する（engine/ 直接編集は再取り込みで消える）",
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    patches = PREP / "engine_patches.py"
    if patches.is_file():
        subprocess.run([sys.executable, str(patches)], check=True)
    print(f"engine を作成しました: {ENGINE.relative_to(PREP.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
