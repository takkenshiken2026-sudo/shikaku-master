#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新しい試験の対策サイトのひな形を作る（exam-prep/sites/<id>/）。

資格マスター本体のデータ（data/certifications.csv ほか）に載っている資格なら、
--cert で資格ID（c-xxxx）を指定すると、試験名・主催団体・公式URL・試験形式・受験料・
合格率・実施時期・試験科目・勉強時間の目安を site-config.json に差し込む。
（いずれも資格マスター側で公式の一次情報から確認済みの値。確認日は prepSite に記録）

使い方:
    python3 exam-prep/tools/new_site.py itpassport --cert c-1538
    python3 exam-prep/tools/new_site.py boki3 --cert c-3625 --subdomain boki3.shikaku-master.jp
    python3 exam-prep/tools/new_site.py sample   # 資格マスターに無い試験（手で埋める）

作成後:
    1) site-config.json の「（要記入）」と fields（分野）を埋める
    2) data/*.csv に問題・記事を入れる（列はエンジンの data/*.csv と同じ）
    3) python3 exam-prep/tools/build.py <id>
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from pathlib import Path

PREP = Path(__file__).resolve().parents[1]
REPO = PREP.parent
TEMPLATE = PREP / "sites" / "_template"
ENGINE_DATA = PREP / "engine" / "data"

# 新サイトの data/ に最初から置く CSV（中身はヘッダーのみ）
STARTER_CSVS = [
    "ichimon_questions.csv",
    "practice_questions.csv",
    "past_questions.csv",
    "guide_articles.csv",
    "question_levels.csv",
]


def _rows(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as fh:
        return {r["slug"]: r for r in csv.DictReader(fh)}


def cert_info(slug: str) -> dict:
    base = _rows(REPO / "data" / "certifications.csv").get(slug)
    if not base:
        raise SystemExit(f"資格マスターのデータに {slug} がありません（data/certifications.csv）")
    info = dict(base)
    for name, col in (("exam_details.csv", "exam_subjects"), ("study_time.csv", "study_hours"),
                      ("descriptions.csv", "description")):
        row = _rows(REPO / "data" / name).get(slug) or {}
        info[col] = row.get(col, "")
    return info


def _short(name: str) -> str:
    # ブランドロゴ用の短い表記（全角換算で6文字程度）
    s = re.sub(r"[（(].*?[）)]", "", name)
    return s[:6]


def apply_cert(cfg: dict, info: dict) -> None:
    name = info["name"]
    cfg["examName"] = name
    cfg["brandName"] = f"{name}対策マスター"
    cfg["brandShortName"] = "対策マスター"
    cfg["brandLogoTop"] = _short(name)
    cfg["brandLogoBottom"] = "対策マスター"
    cfg["brandMark"] = _short(name)[:2]
    cfg["brandFaviconMark"] = _short(name)[:2]
    cfg["officialOrganization"] = info.get("authority") or cfg["officialOrganization"]
    if info.get("official_url"):
        cfg["externalLinks"] = [{
            "label": f"{name}（公式）",
            "url": info["official_url"],
            "description": "試験日程・申込・出題範囲・合格基準などの公式情報です。",
        }]
    facts = [
        ("主催", info.get("authority")),
        ("受験資格", info.get("eligibility")),
        ("試験形式", info.get("exam_format")),
        ("試験科目", info.get("exam_subjects")),
        ("受験料", info.get("fee")),
        ("合格率", info.get("pass_rate")),
        ("実施時期", info.get("frequency")),
        ("勉強時間の目安", info.get("study_hours")),
    ]
    about = cfg["seoAbout"]
    about["facts"] = [[k, v] for k, v in facts if v]
    if info.get("description"):
        about["overview"] = info["description"] + "（要記入: このサイトで解ける問題の範囲を1文で追記）"
    about["scopeHeading"] = f"{name}の出題範囲"
    about["studyHeading"] = f"{name} 合格に向けた学習の進め方"
    about["faqHeading"] = f"{name} よくある質問"
    about["relatedHeading"] = f"{name}の学習に役立つページ"
    cfg["prepSite"]["shikakuMasterSlug"] = info["slug"]
    cfg["prepSite"]["factsCheckedAt"] = info.get("source_checked_at", "")


def main() -> int:
    ap = argparse.ArgumentParser(description="新しい試験の対策サイトのひな形を作る")
    ap.add_argument("site_id", help="サイトID（英小文字・数字・ハイフン。サブドメイン名の想定）")
    ap.add_argument("--cert", help="資格マスターの資格ID（例: c-1538）")
    ap.add_argument("--subdomain", help="公開予定のホスト名（既定: <id>.shikaku-master.jp）")
    ap.add_argument("--force", action="store_true", help="既存の site-config.json を上書き（data/ は消さない）")
    a = ap.parse_args()

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", a.site_id):
        raise SystemExit("サイトIDは英小文字・数字・ハイフンで指定してください（例: itpassport）")
    dest = PREP / "sites" / a.site_id
    if (dest / "site-config.json").exists() and not a.force:
        raise SystemExit(f"既にあります: {dest}（上書きは --force）")

    cfg = json.loads((TEMPLATE / "site-config.json").read_text(encoding="utf-8"))
    host = a.subdomain or f"{a.site_id}.shikaku-master.jp"
    cfg.pop("_note", None)
    cfg["prepSite"].update({"id": a.site_id, "published": False, "subdomain": host})
    cfg["siteOrigin"] = f"https://{host}"
    if a.cert:
        apply_cert(cfg, cert_info(a.cert))

    (dest / "data").mkdir(parents=True, exist_ok=True)
    (dest / "site-config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name in STARTER_CSVS:
        out = dest / "data" / name
        if not out.exists():
            shutil.copy2(ENGINE_DATA / name, out)
    print(f"作成しました: {dest.relative_to(REPO)}")
    print("次に site-config.json の「（要記入）」と fields（分野）を埋めてください。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
