#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""試験別の対策サイトをビルドする（exam-prep/sites/<id>/ → exam-prep/dist/<id>/）。

仕組み（MH の build_grade.py と同じ「使い捨てステージ」方式）:
  1) engine/ を一時ディレクトリへ丸ごとコピー（エンジンのツールは ROOT=parents[1] 固定のため）
  2) sites/<id>/ の site-config.json・data/・grades.json・grades/・pages/ を上に重ねる
     - data/ に無い CSV はエンジンのスキーマ（ヘッダーのみ）が使われる＝空でもビルドできる
     - pages/ のファイルはサイトルートへ上書き配置（about.html 等を試験ごとに差し替えたいとき）
  3) EXAM_SKELETON=1 でエンジンの tools/build_site.py を実行（級が複数あれば副級も生成）
  4) 公開前（prepSite.published=false）なら全ページ noindex・robots.txt で全拒否にする
  5) 生成物 public_site/ を dist/<id>/ へ配置し、MH 固有語の混入を検査

使い方:
    python3 exam-prep/tools/build.py <site-id>        # 1サイト
    python3 exam-prep/tools/build.py --all            # sites/ 配下の全サイト（_ で始まるものは除く）
    python3 exam-prep/tools/build.py <id> --keep-stage
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

PREP = Path(__file__).resolve().parents[1]
ENGINE = PREP / "engine"
SITES = PREP / "sites"
DIST = PREP / "dist"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_leaks import scan  # noqa: E402

NOINDEX_META = '<meta name="robots" content="noindex,nofollow">'


def load_config(site_dir: Path) -> dict:
    return json.loads((site_dir / "site-config.json").read_text(encoding="utf-8"))


def _default_grades(cfg: dict) -> dict:
    return {
        "_comment": "単一級サイト（build.py が自動生成）。級が複数ある試験は sites/<id>/grades.json を置く。",
        "grades": [{
            "id": "main",
            "label": cfg.get("examName", ""),
            "shortLabel": cfg.get("examGrade") or cfg.get("brandShortName") or "本試験",
            "examName": cfg.get("examName", ""),
            "root": ".",
            "basePath": "",
            "primary": True,
            "hasEssay": False,
            "published": True,
        }],
    }


def overlay(site_dir: Path, stage: Path) -> None:
    shutil.copy2(site_dir / "site-config.json", stage / "site-config.json")
    src_data = site_dir / "data"
    if src_data.is_dir():
        for p in src_data.rglob("*"):
            if p.is_file():
                dst = stage / "data" / p.relative_to(src_data)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)
    grades = site_dir / "grades.json"
    if grades.is_file():
        shutil.copy2(grades, stage / "grades.json")
    else:
        (stage / "grades.json").write_text(
            json.dumps(_default_grades(load_config(site_dir)), ensure_ascii=False, indent=2),
            encoding="utf-8")
    if (site_dir / "grades").is_dir():
        shutil.copytree(site_dir / "grades", stage / "grades", dirs_exist_ok=True)
        # 副級の data に無い CSV もエンジンのスキーマで補う
        for gdir in (stage / "grades").iterdir():
            if not gdir.is_dir():
                continue
            (gdir / "data").mkdir(exist_ok=True)
            for schema in (ENGINE / "data").glob("*"):
                if not (gdir / "data" / schema.name).exists():
                    shutil.copy2(schema, gdir / "data" / schema.name)
    if (site_dir / "pages").is_dir():
        shutil.copytree(site_dir / "pages", stage, dirs_exist_ok=True)
    # 「このサイトについて」の最終更新日（prepSite.aboutUpdated、未設定ならビルド日）
    about = stage / "about.html"
    if about.is_file():
        upd = (load_config(site_dir).get("prepSite") or {}).get("aboutUpdated") or date.today().isoformat()
        y, m, d = (int(x) for x in upd.split("-"))
        about.write_text(about.read_text(encoding="utf-8").replace(
            "__ABOUT_UPDATED__", f"{y}年{m}月{d}日"), encoding="utf-8")
    # トップの帯（例「2027年度試験対応」）。prepSite.topBadge が空なら帯ごと出さない。
    index = stage / "index.html"
    badge = (load_config(site_dir).get("prepSite") or {}).get("topBadge", "").strip()
    text = index.read_text(encoding="utf-8")
    if badge:
        text = text.replace("__TOP_BADGE__", html.escape(badge))
    else:
        text = re.sub(r'<p[^>]*><span class="exam-ready-tag"[^>]*>__TOP_BADGE__</span></p>\s*', "", text)
    index.write_text(text, encoding="utf-8")


def mark_unpublished(out: Path) -> int:
    n = 0
    for p in out.rglob("*.html"):
        t = p.read_text(encoding="utf-8")
        t2 = re.sub(r'<meta name="robots" content="[^"]*">\s*', "", t)
        t2 = t2.replace("<head>", "<head>\n" + NOINDEX_META, 1) if "<head>" in t2 else t2
        if t2 != t:
            p.write_text(t2, encoding="utf-8")
            n += 1
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    for junk in ("CNAME", "ads.txt"):
        if (out / junk).is_file():
            (out / junk).unlink()
    return n


def build(site_id: str, keep_stage: bool = False) -> Path:
    site_dir = SITES / site_id
    if not (site_dir / "site-config.json").is_file():
        raise SystemExit(f"サイト設定がありません: {site_dir}/site-config.json")
    cfg = load_config(site_dir)
    prep = cfg.get("prepSite") or {}
    published = bool(prep.get("published", False))

    stage_root = Path(tempfile.mkdtemp(prefix=f"prepbuild-{site_id}-"))
    stage = stage_root / "site"
    try:
        shutil.copytree(ENGINE, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        overlay(site_dir, stage)
        env = {**os.environ, "EXAM_SITE_ROOT": str(stage), "EXAM_SKELETON": "1",
               "PYTHONDONTWRITEBYTECODE": "1"}
        print(f"[{site_id}] build (stage: {stage})")
        subprocess.run([sys.executable, "tools/build_site.py"], cwd=stage, check=True, env=env)
        out_src = stage / "public_site"
        if not (out_src / "index.html").is_file():
            raise SystemExit(f"[{site_id}] public_site/index.html が生成されませんでした")
        if not published:
            n = mark_unpublished(out_src)
            print(f"[{site_id}] 公開前: {n} ページに noindex、robots.txt で全拒否、CNAME 除去")
        dst = DIST / site_id
        if dst.exists():
            shutil.rmtree(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(out_src, dst)
    finally:
        if keep_stage:
            print(f"[{site_id}] stage を保持: {stage_root}")
        else:
            shutil.rmtree(stage_root, ignore_errors=True)

    leaks = scan(dst)
    if leaks:
        print(f"[{site_id}] 警告: 複製元の固有語・未記入が {len(leaks)} 箇所あります（先頭10件）")
        for path, word, ctx in leaks[:10]:
            print(f"   {path}: 「{word}」… {ctx}")
    else:
        print(f"[{site_id}] 固有語チェック: OK")
    files = sum(1 for _ in dst.rglob("*") if _.is_file())
    print(f"[{site_id}] -> {dst.relative_to(PREP.parent)}（{files} ファイル）")
    return dst


def main() -> int:
    ap = argparse.ArgumentParser(description="試験別の対策サイトをビルド")
    ap.add_argument("site", nargs="?", help="サイトID（exam-prep/sites/<id>）")
    ap.add_argument("--all", action="store_true", help="全サイトをビルド")
    ap.add_argument("--keep-stage", action="store_true")
    a = ap.parse_args()
    if a.all:
        ids = sorted(p.name for p in SITES.iterdir()
                     if p.is_dir() and not p.name.startswith("_") and (p / "site-config.json").is_file())
    elif a.site:
        ids = [a.site]
    else:
        ap.error("サイトIDか --all を指定してください")
    for sid in ids:
        build(sid, keep_stage=a.keep_stage)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
