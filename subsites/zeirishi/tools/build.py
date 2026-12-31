#!/usr/bin/env python3
"""税理士試験対策マスター ビルド

日商簿記対策マスター（subsites/boki）と同じ仕組みで、登録販売者対策マスターの公開版を土台（base/）にし、
data/*.csv・data/past_exams.json と site.json から次を生成する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice, kakomon）と一覧ページ
- 過去問対策の入口（kakomon/）、科目別の入口（kakomon/boki-ron/ など）、年度別の過去問ページ
  （kakomon/boki-ron/r08/ など）と分野別の過去問ページ（kakomon/boki-ron/<分野>/）
- サイト名・科目・説明文の差し替え済みの index.html / about.html など
- sitemap.xml / robots.txt / manifest.webmanifest

科目は日商簿記サイトの「級」の仕組みで切り替える（1=簿記論・2=財務諸表論）。
資格マスター（shikaku-master.jp）の /zeirishi/ 配下に置く前提で、
サイト内の住所はすべて basePath（/zeirishi）から始まる形に書き換える。

使い方:
  python3 tools/build.py                       # dist/ に出力（確認用）
  python3 tools/build.py --out site/zeirishi   # 資格マスター本体の公開物に出力
  python3 tools/build.py --stats               # 問題数・正解番号の集計だけを表示
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
from os.path import commonprefix
import shutil
from datetime import date
from pathlib import Path

import sys
# 資格マスター共通の部品（トップの CSS・JS を外部ファイルに出す。tools/subsite_assets.py）
sys.path.append(str(Path(__file__).resolve().parents[3] / "tools"))
from subsite_assets import externalize_index  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "base"
DATA = ROOT / "data"
DIST = ROOT / "dist"  # main() で --out に置き換える

CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
PAST = json.loads((DATA / "past_exams.json").read_text(encoding="utf-8"))
BRAND = CFG["brandName"]
EXAM = CFG["examName"]
ORIGIN = CFG["siteOrigin"].rstrip("/")
DOMAIN = ORIGIN.split("://", 1)[1]
BASE_PATH = CFG.get("basePath", "").rstrip("/")
ACCENT = CFG["theme"]["accent"]
FIELDS = CFG["fields"]
FIELD_NAME = {f["id"]: f["name"] for f in FIELDS}
FIELD_ORDER = [f["id"] for f in FIELDS]
TODAY = date.today().isoformat()
KAKO = "過去問形式"
# トップの版表示（例「2027年版｜2027年度（第77回）試験対応」）。毎年 site.json の editionYear を更新する
EDITION_LABEL = CFG.get("editionLabel", "{year}年版").replace("{year}", str(CFG.get("editionYear", date.today().year + 1)))
# 科目（日商簿記サイトの「級」の仕組みを使う）。税法科目を足すときは 3 以降を足す
GRADE_NAME = {1: "簿記論", 2: "財務諸表論", 3: "法人税法", 4: "所得税法", 5: "相続税法", 6: "国税徴収法", 7: "住民税", 8: "事業税", 9: "固定資産税", 10: "酒税法"}
GRADE_SLUG = {1: "boki-ron", 2: "zaimu", 3: "houjin", 4: "shotoku", 5: "souzoku", 6: "choshu", 7: "juumin", 8: "jigyou", 9: "kotei", 10: "shuzei"}
KAKO_LABEL = "過去問形式（{grade}）"
# 税法に属する科目（受験資格が必要。法令は2027年4月1日時点で施行済みの条文で照合し、公告後に全問を見直す）
TAX_GRADES = {3, 4, 5, 6, 7, 8, 9, 10}
TAX_SUBJECTS_JP = "・".join(GRADE_NAME[g] for g in sorted(TAX_GRADES))
ACC_GRADES = [g for g in GRADE_NAME if g not in TAX_GRADES]
SUBJECTS_JP = "・".join(GRADE_NAME.values())
TAX_REVIEW_NOTE = "2027年度試験の適用法令（受験案内の公告で示されます）と、令和9年度税制改正の内容を確認したうえで、全問を見直します"
TAX_BASIS = {3: "法人税法・同施行令・租税特別措置法（交際費等・欠損金の繰戻し還付の特例）（e-Gov法令検索の2027年4月1日時点で施行済みの条文）と法人税基本通達",
             4: "所得税法・同施行令・租税特別措置法（土地建物等の譲渡所得の区分）（e-Gov法令検索の2027年4月1日時点で施行済みの条文）と所得税基本通達",
             5: "相続税法・同施行令（e-Gov法令検索の2027年4月1日時点で施行済みの条文）と相続税法基本通達・財産評価基本通達",
             6: "国税徴収法・同施行令・国税通則法（e-Gov法令検索の2027年4月1日時点で施行済みの条文）と国税徴収法基本通達",
             7: "地方税法（道府県民税・市町村民税）（e-Gov法令検索の2027年4月1日時点で施行済みの条文）",
             8: "地方税法（事業税）（e-Gov法令検索の2027年4月1日時点で施行済みの条文）",
             9: "地方税法（固定資産税）（e-Gov法令検索の2027年4月1日時点で施行済みの条文）",
             10: "酒税法・租税特別措置法（酒税の特例）（e-Gov法令検索の2027年4月1日時点で施行済みの条文）"}


BASIS_SHORT = {1: "企業会計基準・会社計算規則", 2: "企業会計基準・会社計算規則", 3: "法人税法・同施行令・法人税基本通達", 4: "所得税法・同施行令・所得税基本通達", 5: "相続税法・同施行令・相続税法基本通達", 6: "国税徴収法・国税通則法・国税徴収法基本通達", 7: "地方税法", 8: "地方税法", 9: "地方税法", 10: "酒税法"}
BASIS_UNIT = {g: ("条文番号など" if g in TAX_GRADES else "会計基準の項番号など") for g in GRADE_NAME}


# 科目ごとの追加の注意書き（まだ扱っていない論点など）
GRADE_EXTRA_NOTE = {9: "附則の特例（土地の負担調整措置・特定市街化区域農地・新築住宅の減額）は、2027年度の評価替えに合わせた令和9年度税制改正と受験案内の公告の後に追加します"}


def tax_note_html(g: int) -> str:
    """税法科目のページに載せる注意書き（法令の基準と、公告後の見直し）。"""
    if g not in TAX_GRADES:
        return ""
    extra = f"{esc(GRADE_EXTRA_NOTE[g])}。" if g in GRADE_EXTRA_NOTE else ""
    return (f'<p class="site-page-note"><strong>法令の基準</strong>：{esc(GRADE_NAME[g])}の問題は、{TAX_BASIS[g]}で照合しています。'
            f'{TAX_REVIEW_NOTE}。{extra}税法に属する科目には受験資格が必要です（<a href="https://www.nta.go.jp/taxes/zeirishi/zeirishishiken/shikaku/shikaku.htm" target="_blank" rel="noopener">国税庁「受験資格の概要」</a>）。</p>')
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "会計基準・法令の定めや処理を1つ知っていれば解ける問題",
              "標準": "複数の処理を組み合わせて仕訳・計算・判断する問題",
              "応用": "資料を読んで複数の段階の計算・判断をする問題（本番の総合問題の一部に近いもの）"}
# 分野別の過去問ページの住所（/kakomon/<科目>/<slug>/）
FIELD_SLUG = {f["id"]: f["slug"] for f in FIELDS}
FIELD_GRADE = {f["id"]: int(f.get("grade", 1)) for f in FIELDS}
FIELD_POINTS = {f["id"]: f.get("points", []) for f in FIELDS}
GRADE_DIR = {g: f"kakomon/{GRADE_SLUG[g]}/" for g in GRADE_NAME}
G1 = [f for f in FIELD_ORDER if FIELD_GRADE[f] == 1]
OTHER_GRADES = [g for g in GRADE_NAME if g > 1]


def grade_fields(g: int) -> list[str]:
    return [f for f in FIELD_ORDER if FIELD_GRADE[f] == g]


def exam_g(g: int) -> str:
    """「税理士試験 簿記論」のように科目名まで書く。"""
    return f"{EXAM} {GRADE_NAME[g]}"


def grade_hub(g: int) -> str:
    return GRADE_DIR[g] + "index.html"


# 実践演習・一問一答の一覧も科目ごとに分ける
PRAC_DIR = {g: f"q/practice/{GRADE_SLUG[g]}/" for g in GRADE_NAME}
ICHI_DIR = {g: f"q/ichimon/{GRADE_SLUG[g]}/" for g in GRADE_NAME}


def prac_index(g: int) -> str:
    return PRAC_DIR[g] + "index.html"


def ichi_index(g: int) -> str:
    return ICHI_DIR[g] + "index.html"


def no_grade(no: str) -> int:
    """実践演習の番号から科目を求める（簿記論 1〜999、財務諸表論 1001〜1999）。"""
    n = int(no)
    return n // 1000 + 1


def prac_num(r: dict) -> int:
    """画面に出す実践演習の番号（科目の中での番号）。"""
    g = no_grade(r["no"])
    return int(r["no"]) - 1000 * (g - 1)


def anchor_g(base: str, g: int) -> str:
    """学習アプリの入口（#ichimondou・#orig・#past）。財務諸表論は -g2 を付けて科目を選んだ状態で開く。"""
    return base if g == 1 else f"{base}-g{g}"


OFFICIAL_URL = CFG["externalLinks"][0]["url"]

esc = html.escape

# ---------------------------------------------------------------- データ読込
def read_csv(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for i, r in enumerate(rows, 2):
        if None in r or any(v is None for v in r.values()):
            raise SystemExit(f"{name}:{i} 列数が合いません")
    return rows


def load() -> tuple[list[dict], list[dict], list[dict]]:
    ichi = read_csv("ichimon.csv")
    prac = read_csv("practice.csv")
    mock = read_csv("kakomon.csv")
    errs = []
    ids = set()
    for r in ichi:
        if r["id"] in ids:
            errs.append(f"一問一答の id 重複: {r['id']}")
        ids.add(r["id"])
        if r["answer"] not in ("○", "×"):
            errs.append(f"一問一答 {r['id']} の answer が ○/× ではありません")
        if r["field"] not in FIELD_NAME:
            errs.append(f"一問一答 {r['id']} の field が不正: {r['field']}")
        if not r["statement"] or not r["explanation"]:
            errs.append(f"一問一答 {r['id']} が空です")
        if not r.get("source"):
            errs.append(f"一問一答 {r['id']} の根拠（source）が空です")
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        nos = [(r.get("set", ""), r["no"]) for r in rows]
        for dup in sorted({n for n in nos if nos.count(n) > 1}):
            errs.append(f"{kind} の番号が重複: {'-'.join(dup)}")
        for r in rows:
            key = r.get("no")
            if r.get("level") not in LEVELS:
                errs.append(f"{kind} {key} の level が 基礎/標準/応用 ではありません")
            if not r.get("source"):
                errs.append(f"{kind} {key} の根拠（source）が空です")
            if r["ans"] not in ("1", "2", "3", "4"):
                errs.append(f"{kind} {key} の ans が 1〜4 ではありません")
            if r["field"] not in FIELD_NAME:
                errs.append(f"{kind} {key} の field が不正: {r['field']}")
            elif FIELD_GRADE[r["field"]] != (int(r["set"]) if "set" in r else no_grade(r["no"])):
                errs.append(f"{kind} {key} の field {r['field']} は級（過去問形式は set、実践演習は番号の百の位）と合いません")
            if any(not r[f"opt{k}"] for k in "1234"):
                errs.append(f"{kind} {key} の選択肢が空です")
            if not r["explanation"].startswith(f"正解は{r['ans']}"):
                errs.append(f"{kind} {key} の解説の正解番号が ans と一致しません")
    errs += check_journals(prac, mock) + check_answer_balance(prac, mock, ichi)
    if errs:
        raise SystemExit("\n".join(errs))
    return ichi, prac, mock


# 仕訳の選択肢は「（借）売掛金 100,000・… ／（貸）売上 100,000」の形で書く。
_JE = re.compile(r"^（借）(.+?) ／（貸）(.+)$")
_JE_ITEM = re.compile(r"^(\S+) ([\d,]+)$")


def je_sides(text: str):
    """仕訳の文字列を借方・貸方の (勘定科目, 金額) の並びに分ける。仕訳でなければ None。"""
    m = _JE.match(text)
    if not m:
        return None
    sides = []
    for part in m.groups():
        items = []
        for it in part.split("・"):
            mm = _JE_ITEM.match(it.strip())
            if not mm:
                raise ValueError(it)
            items.append((mm.group(1), int(mm.group(2).replace(",", ""))))
        sides.append(items)
    return sides


def check_journals(prac: list[dict], mock: list[dict]) -> list[str]:
    """仕訳の選択肢が借方・貸方の金額で一致しているか（誤りの選択肢も含めて全部）確認する。"""
    errs = []
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        for r in rows:
            for k in "1234":
                t = r[f"opt{k}"]
                if "（借）" not in t:
                    continue
                try:
                    sides = je_sides(t)
                except ValueError as e:
                    errs.append(f"{kind} {r['no']} 選択肢{k} の仕訳の書き方が不正: {e}")
                    continue
                if sides is None:
                    errs.append(f"{kind} {r['no']} 選択肢{k} の仕訳の書き方が不正")
                    continue
                dr, cr = (sum(a for _, a in side) for side in sides)
                if dr != cr:
                    errs.append(f"{kind} {r['no']} 選択肢{k} の仕訳の貸借が一致しません（借方{dr:,}・貸方{cr:,}）")
    return errs


def check_answer_balance(prac: list[dict], mock: list[dict], ichi: list[dict]) -> list[str]:
    """正解の番号・○×の偏りを確認する（区分ごとに各番号の数の差を1以内、同じ番号が4問以上続かない）。"""
    errs = []
    for kind, rows, key in (("実践演習", prac, lambda r: int(r["no"])), (KAKO, mock, lambda r: int(r["no"]))):
        for fid in FIELD_ORDER:
            rs = sorted((r for r in rows if r["field"] == fid), key=key)
            if not rs:
                continue
            cnt = [sum(1 for r in rs if r["ans"] == k) for k in "1234"]
            if max(cnt) - min(cnt) > 1:
                errs.append(f"{kind} {fid} の正解番号が偏っています（1〜4: {cnt}）")
            run = 1
            for a, b in zip(rs, rs[1:]):
                run = run + 1 if a["ans"] == b["ans"] else 1
                if run >= 4:
                    errs.append(f"{kind} {fid} で正解{b['ans']}が4問以上続いています（〜{b['no']}）")
    for fid in FIELD_ORDER:
        rs = [r for r in ichi if r["field"] == fid]
        o = sum(1 for r in rs if r["answer"] == "○")
        if rs and abs(o - (len(rs) - o)) > 0:
            errs.append(f"一問一答 {fid} の○×の数がそろっていません（○{o}・×{len(rs) - o}）")
    return errs


LONG_ANS_MIN = 15      # 最長の選択肢がこの字数未満の問題は対象外（短い語句の選択肢は長さの差が意味を持たない）
LONG_ANS_RATIO = 1.3   # 正解が最長で、2番目の長さのこの倍を超えると「正解だけが明らかに長い」
LONG_ANS_LIMIT = 0.15  # 全体・各級で、該当する問題の割合の上限
ANS_SHARE_MIN = 0.15   # 各級で、正解の番号1〜4がそれぞれ占める割合の下限
# 常識だけで外せる誤りの選択肢になりやすい語（正解以外の選択肢に使っていたら警告する）
ABSOLUTE_WORDS = ("必ず", "すべて", "絶対", "一切", "常に", "どんな場合も")


def long_answer(r: dict) -> bool:
    """正解の選択肢だけが明らかに長い（長さだけで正解が推測できる）問題か。"""
    lens = [len(r[f"opt{k}"]) for k in "1234"]
    a = int(r["ans"]) - 1
    if max(lens) < LONG_ANS_MIN:
        return False
    others = lens[:a] + lens[a + 1:]
    return lens[a] > LONG_ANS_RATIO * max(others)


def check_choices(prac: list[dict], mock: list[dict]) -> None:
    """選択肢の作り方を検査する（アンダーライティングの check_choices と同じ基準）。次のどれかに当たるとビルドを止める。
    - 正解だけが明らかに長い問題の割合が、全体・各級のどれかで LONG_ANS_LIMIT を超える
    - 正解の番号が偏っている（級ごとに、1〜4のどれかの割合が ANS_SHARE_MIN 未満）
    誤りの選択肢に「必ず」「すべて」などの語があるものは、常識で外せないか確認するため一覧を出す。
    """
    errs, notes, absol = [], [], []
    for kind, rows, grade_of in (("実践演習", prac, lambda r: no_grade(r["no"])),
                                 (KAKO, mock, lambda r: int(r["set"]))):
        groups: dict[str, list[dict]] = {"全体": rows}
        for r in rows:
            groups.setdefault(GRADE_NAME[grade_of(r)], []).append(r)
        for gname, rs in groups.items():
            target = [r for r in rs if max(len(r[f"opt{k}"]) for k in "1234") >= LONG_ANS_MIN]
            hits = [r for r in target if long_answer(r)]
            rate = len(hits) / len(target) if target else 0.0
            if rate > LONG_ANS_LIMIT:
                ids = "、".join(r["no"] for r in hits[:20])
                errs.append(f"{kind}（{gname}）：正解だけが明らかに長い問題が {len(hits)}/{len(target)}問（{rate:.0%}）で、"
                            f"上限{LONG_ANS_LIMIT:.0%}を超えています（番号 {ids}）")
            elif hits:
                notes.append(f"{kind}（{gname}）{len(hits)}/{len(target)}問")
            if gname == "全体":
                continue
            for k in "1234":
                share = sum(r["ans"] == k for r in rs) / len(rs)
                if share < ANS_SHARE_MIN:
                    errs.append(f"{kind}（{gname}）：正解が{k}の問題の割合が{share:.0%}で、{ANS_SHARE_MIN:.0%}未満です")
        for r in rows:
            for k in "1234":
                if k != r["ans"] and any(w in r[f"opt{k}"] for w in ABSOLUTE_WORDS):
                    absol.append(f"{kind} {GRADE_NAME[grade_of(r)]} {r['no']} 選択肢{k}")
    if errs:
        raise SystemExit("選択肢の検査で問題が見つかりました:\n" + "\n".join("  " + e for e in errs))
    if notes:
        print("【参考】正解だけが明らかに長い問題（上限以内）: " + "、".join(notes))
    if absol:
        print("【要確認】誤りの選択肢に「必ず」「すべて」などの語があります（常識で外せないか確認）: " + "、".join(absol))


def stem_text(r: dict) -> str:
    """SPA 用の問題文（a〜d の記述を含む）。"""
    parts = [r["stem"]]
    for lab in "abcd":
        if r.get(lab):
            parts.append(f"{lab}　{r[lab]}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------- 共通 HTML
def rel(depth: int) -> str:
    return "../" * depth


def head(depth: int, title: str, desc: str, path: str, *, robots: str = "index, follow",
         crumbs: list[tuple[str, str | None]] | None = None, extra_ld: list[dict] | None = None) -> str:
    p = rel(depth)
    url = f"{ORIGIN}/{path[:-len('index.html')] if path.endswith('index.html') else path}"
    graph = [{
        "@type": "WebPage",
        "@id": url + "#webpage",
        "url": url,
        "name": title,
        "description": desc,
        "inLanguage": "ja-JP",
        "isPartOf": {"@type": "WebSite", "name": BRAND, "url": ORIGIN + "/"},
    }]
    if crumbs is not None:
        items = [("トップ", "index.html")] + [(lab, href or path) for lab, href in crumbs]
        graph.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": lab, "item": f"{ORIGIN}/{href}".replace("/index.html", "/")}
            for i, (lab, href) in enumerate(items)]})
    graph += extra_ld or []
    ld = {"@context": "https://schema.org", "@graph": graph}
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" type="image/png" sizes="32x32" href="{p}assets/brand/favicon-32.png">
<link rel="apple-touch-icon" sizes="180x180" href="{p}assets/brand/apple-touch-icon.png">
<meta name="theme-color" content="{ACCENT}">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{ORIGIN}/assets/brand/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{p}site-pages.css">
<link rel="stylesheet" href="{p}site-theme.css">
<style>.q-static-main .q-block>ul,.q-static-main .q-block>ol{{padding-left:1.4em}}.q-static-main .q-block li{{margin:.2em 0}}
.uw-level{{display:inline-block;padding:0 .6em;border-radius:999px;font-size:.85em;font-weight:600;border:1px solid currentColor}}
.uw-level--0{{color:#4a7a52}}.uw-level--1{{color:{ACCENT}}}.uw-level--2{{color:#a0522d}}
.q-source{{margin-top:1em;font-size:.92em;color:var(--text2,#555)}}</style>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<link rel="manifest" href="/manifest.webmanifest">
</head>
<body class="q-static-page site-shell-column-page">
<div class="site-page-wrap">
<header class="topnav site-shell-header">
  <div class="topnav-inner">
    <a class="topnav-logo" href="{p}index.html" aria-label="{esc(BRAND)}のトップへ">
      <div class="topnav-logo-mark logo-mark--narrow" aria-hidden="true"><span class="logo-mark-line">{esc(CFG['brandLogoTop'])}</span><span class="logo-mark-line logo-mark-line--sub">{esc(CFG['brandLogoBottom'])}</span></div>
      <span class="topnav-logo-stack"><span class="topnav-logo-text">{esc(BRAND)}</span><span class="topnav-logo-sub">{esc(EXAM)}</span></span>
    </a>
    <nav class="topnav-links" aria-label="メインナビゲーション">
      <a class="topnav-link" href="/kakomon/index.html">過去問</a>
      <a class="topnav-link" href="/#ichimondou">一問一答</a>
      <a class="topnav-link" href="/#orig">実践演習</a>
      <a class="topnav-link" href="/#review">復習</a>
    </nav>
  </div>
</header>
"""


def foot(depth: int) -> str:
    p = rel(depth)
    return f"""<footer class="site-footer" role="contentinfo">
  <div class="site-footer-scroll"><div class="site-footer-inner">
    <nav class="site-footer-legal" aria-label="サイト情報・ポリシー">
      <a href="{p}index.html">トップ</a>
      <a href="{p}about.html">このサイトについて</a>
      <a href="{p}q/practice/index.html">問題一覧</a>
      <a href="{p}related-sites.html">関連リンク</a>
      <a href="{p}privacy.html">プライバシー</a>
    </nav>
    <span class="site-footer-sep" aria-hidden="true"></span>
    <span class="site-footer-copy">© {date.today().year} {esc(BRAND)}学習支援・{DOMAIN}</span>
  </div></div>
</footer>
<script>window.__GA4_MEASUREMENT_ID__="{CFG.get('ga4MeasurementId','')}";</script>
<script defer src="{p}site-analytics.js"></script>
</div>
</body>
</html>
"""


def crumb(depth: int, items: list[tuple[str, str | None]]) -> str:
    p = rel(depth)
    lis = [f'<li><a href="{p}index.html">トップ</a></li>']
    for label, href in items:
        if href:
            lis.append(f'<li><a href="{p}{href}">{esc(label)}</a></li>')
        else:
            lis.append(f'<li aria-current="page">{esc(label)}</li>')
    return f'<nav class="site-page-header-crumb" aria-label="パンくず"><ol class="q-breadcrumb">{"".join(lis)}</ol></nav>'


MODES = [("kakomon", "過去問形式", "kakomon/index.html"), ("practice", "実践演習", "q/practice/index.html"), ("ichimon", "一問一答", "q/ichimon/index.html")]


def tabs(current: str, g: int = 1) -> str:
    lis = []
    hrefs = {"kakomon": grade_hub(g), "practice": prac_index(g), "ichimon": ichi_index(g)}
    for key, label, _ in MODES:
        href = hrefs[key]
        if key == current:
            lis.append(f'<li class="q-hub-tab is-current" data-mode="{key}"><span class="q-hub-tab-label" aria-current="page">{label}</span></li>')
        else:
            lis.append(f'<li class="q-hub-tab" data-mode="{key}"><a class="q-hub-tab-label" href="/{href}">{label}</a></li>')
    return f'<nav class="q-hub-links q-hub-links--tabs" aria-label="問題タイプ"><ul class="q-hub-tabs-list">{"".join(lis)}</ul></nav>'


def kakomon_band(depth: int, field: str) -> str:
    """一問一答・実践演習のページから、分野別の過去問ページ・科目の入口・過去問対策の入口へつなぐ。"""
    p = rel(depth)
    fname = FIELD_NAME[field]
    g = FIELD_GRADE[field]
    ex = exam_g(g)
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(ex)}の過去問対策</h2>
<p>国税庁は過去の試験問題と出題のポイントを公開しています（模範解答は非公表）。このサイトでは、本番で問われる論点を<strong>過去問形式の問題</strong>（択一式）で確認でき、年度別の出題の論点もまとめています。</p>
<ul>
<li><a href="{p}{field_path(field)}">{esc(ex)}の過去問（{esc(fname)}）</a></li>
<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策（年度別の出題・分野別の問題）</a></li>
<li><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・利用条件・勉強法）</a></li>
</ul>
</aside>"""


def level_badge(r: dict) -> str:
    lv = r.get("level", "")
    return f'<span class="uw-level uw-level--{LEVELS.index(lv)}" title="{esc(LEVEL_NOTE[lv])}">{esc(lv)}</span>' if lv in LEVELS else ""


def source_html(r: dict) -> str:
    if not r.get("source"):
        return ""
    g = FIELD_GRADE[r["field"]]
    note = f'<p class="site-page-note">{esc(TAX_REVIEW_NOTE)}。</p>' if g in TAX_GRADES else ""
    return f'<section class="q-source" aria-label="根拠"><h2 class="q-h2">根拠</h2><p>{esc(r["source"])}</p>{note}</section>'


def nl2br(s: str) -> str:
    return esc(s).replace("\n", "<br>\n")


def cta(depth: int, mode_label: str, anchor: str, list_href: str, field: str) -> str:
    p = rel(depth)
    return f"""<aside class="q-solve-cta" aria-labelledby="q-solve-cta-h">
<div class="q-solve-cta-main">
<p class="q-solve-cta-eyebrow">このまま力試し</p>
<h2 id="q-solve-cta-h" class="q-solve-cta-title">{mode_label}を解くモードで演習する</h2>
<p class="q-solve-cta-text">読むだけで終えず、実際に解くと知識が定着します。「{esc(FIELD_NAME[field])}」を中心に、{mode_label}をこのまま続けて力試ししましょう。</p>
</div>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#{anchor}">{mode_label}を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="{p}{list_href}">{mode_label}一覧を見る</a>
</div>
</aside>"""


def seq_nav(depth: int, prev: tuple[str, str] | None, nxt: tuple[str, str] | None) -> str:
    p = rel(depth)
    out = ['<nav class="q-seq-nav q-seq-nav--2col" aria-label="問題の連番ナビゲーション">']
    if prev:
        out.append(f'<a class="q-seq-link q-seq-prev" href="{p}{prev[0]}"><span class="q-seq-dir">← 前の問題</span><span class="q-seq-label">{esc(prev[1])}</span></a>')
    else:
        out.append("<span></span>")
    if nxt:
        out.append(f'<a class="q-seq-link q-seq-next" href="{p}{nxt[0]}"><span class="q-seq-dir">次の問題 →</span><span class="q-seq-label">{esc(nxt[1])}</span></a>')
    out.append("</nav>")
    return "".join(out)


def similar(depth: int, items: list[tuple[str, str]]) -> str:
    if not items:
        return ""
    p = rel(depth)
    lis = "".join(
        f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{href}"><span class="q-similar-text">{esc(text)}</span></a></li>'
        for href, text in items
    )
    return f'<section class="q-block q-similar" aria-labelledby="q-similar-h"><h2 id="q-similar-h" class="q-h2">同じ分野の問題</h2><ul class="q-similar-list">{lis}</ul></section>'


def write(path: str, text: str) -> None:
    out = DIST / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")


# 問題文から自動で取り出すと長すぎる・短すぎる論点の言い換え（題名に使う）
TOPIC_OVERRIDE: dict[str, str] = {}
TOPIC_PREFIX: list[tuple[str, str]] = []


def topic(stem: str) -> str:
    """問題文から論点（「〜に関する次の記述のうち」の前など）を取り出す。"""
    if stem in TOPIC_OVERRIDE:
        return TOPIC_OVERRIDE[stem]
    for pre, t in TOPIC_PREFIX:
        if stem.startswith(pre):
            return t
    t = re.sub(r"\s+", "", stem)
    m = re.match(r"^(.+?)(?:に関する次の記述|に関する記述|の説明として|の組合せとして|として、|として正しい|として最も|の例として|はどれか|のうち)", t)
    t = m.group(1) if m else t
    t = re.sub(r"^(日本の|次のうち、?)", "", t)
    return short(t, 30)


def short(s: str, n: int = 38) -> str:
    s = re.sub(r"\s+", "", s)
    return s if len(s) <= n else s[: n - 1] + "…"


def fit_title(*parts: str, limit: int = 60) -> str:
    """題名を「｜」でつなぐ。最後の要素はサイト名。limit を超えるときはサイト名を落とし、
    それでも超えるときは間の補足を後ろから落とす。"""
    ps = [p for p in parts if p]
    if len("｜".join(ps)) > limit and len(ps) > 1:
        ps = ps[:-1]
    while len(ps) > 1 and len("｜".join(ps)) > limit:
        del ps[-1]
    return "｜".join(ps)


def fit_desc(*cands: str, limit: int = 120) -> str:
    """説明文の候補から、limit 文字以内に収まる最初のものを返す（どれも超えるときは最後の候補）。"""
    for c in cands:
        if len(c) <= limit:
            return c
    return cands[-1]


def top_h1_fix(s: str, h1: str) -> str:
    """トップの h1 を「試験名の過去問対策」が主旨の1つにまとめる。サイト名はロゴの p 要素に残す。"""
    s = must_sub(s, ".auth-logo h1{", ".auth-logo h1,.auth-logo .auth-logo-name{", "ロゴの見出しの書式")
    s = re.sub(r'(<div class="auth-logo">.*?)<h1>(.*?)</h1>', r'\1<p class="auth-logo-name">\2</p>', s, count=1, flags=re.S)
    s = re.sub(r'(<noscript>.*?)<h1>(.*?)</h1>', r'\1<p><strong>\2</strong></p>', s, count=1, flags=re.S)
    s = re.sub(r'(<h1 id="doc-main-h1"[^>]*>)[^<]*(</h1>)', lambda m: m.group(1) + esc(h1) + m.group(2), s)
    s = must_sub(s, "const _HOME_STATIC_TITLE = document.title;",
                 "const _HOME_STATIC_TITLE = document.title;\n"
                 "const _HOME_STATIC_H1 = (document.getElementById('doc-main-h1') || {}).textContent || '';",
                 "トップの h1 の保持")
    s = must_sub(s, "if (docH1) docH1.textContent = seo.title;",
                 "if (docH1) docH1.textContent = (id === 'quiz-start' && _HOME_STATIC_H1) ? _HOME_STATIC_H1 : seo.title;",
                 "トップの h1 の更新")
    if s.count("<h1") != 1:
        raise SystemExit(f"トップの h1 が1つになっていません: {s.count('<h1')}")
    return s


def unique_excerpts(rows: list[dict], key: str = "statement", n: int = 30) -> dict:
    """題名用の抜粋。同じ分野で抜粋が重なる問題だけ、違いが出るところまで抜粋を延ばす。"""
    out = {r["id"]: short(r[key], n) for r in rows}
    groups: dict = {}
    for r in rows:
        groups.setdefault((r["field"], out[r["id"]]), []).append(r)
    for grp in groups.values():
        if len(grp) < 2:
            continue
        texts = [re.sub(r"\s+", "", r[key]) for r in grp]
        for r, t in zip(grp, texts):
            others = [o for o in texts if o != t]
            k = max((len(commonprefix([t, o])) for o in others), default=0)
            out[r["id"]] = short(r[key], min(max(n, k + 8), 70))
        seen: dict = {}
        for r in grp:
            seen.setdefault(out[r["id"]], []).append(r)
        for ex, same in seen.items():
            if len(same) > 1:
                for r in same:
                    out[r["id"]] = f"{ex}（{r['id']}）"
    return out


# ---------------------------------------------------------------- 一問一答
def ichi_sorted(ichi: list[dict]) -> list[dict]:
    """区分順に並べ、区分内は○と×が偏らないよう比率に応じて交互に並べる（URLの番号は変えない）。"""
    out: list[dict] = []
    for fid in FIELD_ORDER:
        rs = sorted((r for r in ichi if r["field"] == fid), key=lambda r: r["id"])
        o = [r for r in rs if r["answer"] == "○"]
        x = [r for r in rs if r["answer"] != "○"]
        i = j = 0
        while i < len(o) or j < len(x):
            if j >= len(x) or (i < len(o) and (i + 0.5) / len(o) <= (j + 0.5) / len(x)):
                out.append(o[i]); i += 1
            else:
                out.append(x[j]); j += 1
    return out


def ichi_path(r: dict) -> str:
    return f"q/ichimon/s/{r['id']}/index.html"


def build_ichimon(ichi: list[dict], prac: list[dict]) -> None:
    for g in GRADE_NAME:
        rows = ichi_sorted([r for r in ichi if FIELD_GRADE[r["field"]] == g])
        if not rows:
            continue
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        list_label = f"{gname}の一問一答一覧"
        excerpt = unique_excerpts(rows)
        for i, r in enumerate(rows):
            depth = 4
            fname = FIELD_NAME[r["field"]]
            title = f"{ex} 一問一答「{excerpt[r['id']]}」（{fname}）｜{BRAND}"
            desc = f"{ex}の一問一答（{fname}）。{short(r['statement'], 80)} ○か×かを答え、解説で根拠を確認できます。"
            prev = (ichi_path(rows[i - 1]), short(rows[i - 1]["statement"], 26)) if i > 0 else None
            nxt = (ichi_path(rows[i + 1]), short(rows[i + 1]["statement"], 26)) if i + 1 < len(rows) else None
            sims = [(prac_path(p), p["stem"]) for p in prac if p["field"] == r["field"]][:4]
            crumbs = [(list_label, ichi_index(g)), (short(r['statement'], 30), None)]
            body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("ichimon", g)}
<p class="q-meta-line">一問一答 · {gname + ' · '}{esc(fname)}</p>
<h1 class="q-h1">{esc(ex)} 一問一答（{esc(fname)}）</h1>
<section class="q-block" aria-labelledby="q-stem-h">
<h2 id="q-stem-h" class="q-h2">問題</h2>
<div class="q-stem q-stem-ichimon"><p>{esc(r['statement'])}</p></div>
</section>
<details class="q-block q-answer-acc">
<summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body">
<section class="q-answer" aria-labelledby="q-ans-h"><h2 id="q-ans-h" class="q-h2">正答</h2>
<p class="q-ichimon-answer">答えは <strong class="q-marubatsu">{r['answer']}</strong> です。</p></section>
<section aria-labelledby="q-exp-h"><h2 id="q-exp-h" class="q-h2">解説</h2>
<div class="q-exp"><section class="q-exp-section"><p>{nl2br(r['explanation'])}</p></section></div></section>
{source_html(r)}
</div>
</details>
{cta(depth, "一問一答", anchor_g("ichimondou", g), ichi_index(g), r["field"])}
{seq_nav(depth, prev, nxt)}
{similar(depth, sims)}
{kakomon_band(depth, r["field"])}
</main>
"""
            write(ichi_path(r), head(depth, title, desc, ichi_path(r), crumbs=crumbs) + body + foot(depth))

        # 一覧
        path = ichi_index(g)
        depth = path.count("/")
        secs = []
        for fid in grade_fields(g):
            items = [r for r in rows if r["field"] == fid]
            if not items:
                continue
            lis = "".join(
                f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{ichi_path(r)}"><span class="q-similar-text">{esc(r["statement"])}</span></a></li>'
                for r in items
            )
            secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
        n_f = len([f for f in grade_fields(g) if any(r["field"] == f for r in rows)])
        title = fit_title(f"{ex} 一問一答 {len(rows)}問", "分野別・解説つき", BRAND)
        desc = fit_desc(f"{ex}の過去問対策に使える一問一答{len(rows)}問を{n_f}分野に分けて掲載。"
                        f"{BASIS_SHORT[g]}の定めを1文ずつ○×で確認できます。全問解説・根拠つき・無料。",
                        f"{ex}の過去問対策に使える一問一答{len(rows)}問を{n_f}分野に分けて掲載。"
                        "定めを1文ずつ○×で確認できます。全問解説・根拠つき・無料。")
        intro = about_block() if g == 1 else tax_note_html(g) + about_block(g)
        others = "".join(
            f'<li><a href="{rel(depth)}{ichi_index(o)}">{esc(exam_g(o))}の一問一答</a></li>' for o in GRADE_NAME if o != g)
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("ichimon", g)}
<h1 class="q-h1">{esc(ex)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、国税庁が公開している税理士試験の過去問を転載したものではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("ichimondou", g)}">{gname + 'の'}一問一答を学習アプリで解く ▶</a>
</div>
{intro}
{''.join(secs)}
{'<section class="q-block"><h2 class="q-h2">ほかの科目の一問一答</h2><ul>' + others + '</ul></section>' if others else ''}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def about_block(g: int = 1) -> str:
    a = CFG["seoAbout"]
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in a["facts"])
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(ans)}</dd>" for q, ans in a["faq"])
    return f"""<section class="q-block"><h2 class="q-h2">税理士試験（{esc(SUBJECTS_JP)}）とは</h2>
<p>{esc(a['overview'])}</p>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験の情報は国税庁の公式サイト（<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">{OFFICIAL_URL}</a>）で最新のものを確認してください。</p>
</section>
<section class="q-block"><h2 class="q-h2">{esc(a['faqHeading'])}</h2><dl>{faq}</dl></section>"""


# ---------------------------------------------------------------- 択一（実践演習・模試）
def choice_body(r: dict) -> tuple[str, str]:
    stmts = ""
    labs = [lab for lab in "abcd" if r.get(lab)]
    if labs:
        lis = "".join(f'<li><strong>{lab}</strong> {esc(r[lab])}</li>' for lab in labs)
        stmts = f'<ol class="q-stmt-list" style="list-style:none;padding-left:0;">{lis}</ol>'
    # 仕訳の選択肢は借方と貸方を2行に分けて見やすくする
    opts = "".join(f'<li class="q-opt"><span class="q-opt-num">（{k}）</span> {esc(r["opt" + k]).replace(" ／（貸）", "<br>（貸）")}</li>' for k in "1234")
    return stmts, opts


def choice_page(r: dict, *, path: str, depth: int, mode: str, mode_label: str, anchor: str, list_href: str,
                list_label: str, h1: str, title: str, desc: str, prev, nxt, sims, crumbs=None) -> str:
    stmts, opts = choice_body(r)
    crumbs = crumbs or [(list_label, list_href), (h1, None)]
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs(mode, FIELD_GRADE[r['field']])}
<p class="q-meta-line">{mode_label} · {GRADE_NAME[FIELD_GRADE[r['field']]]} · {esc(FIELD_NAME[r['field']])} · {level_badge(r)}</p>
<h1 class="q-h1">{esc(h1)}</h1>
<section class="q-block" aria-labelledby="q-stem-h">
<h2 id="q-stem-h" class="q-h2">問題</h2>
<div class="q-stem"><p>{esc(r['stem'])}</p>{stmts}</div>
</section>
<section class="q-block" aria-labelledby="q-opts-h">
<h2 id="q-opts-h" class="q-h2">選択肢</h2>
<ol class="q-opts">{opts}</ol>
</section>
<details class="q-block q-answer-acc">
<summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body">
<section class="q-answer" aria-labelledby="q-ans-h"><h2 id="q-ans-h" class="q-h2">正答</h2><p>正答は <strong>（{r['ans']}）</strong> です。</p></section>
<section aria-labelledby="q-exp-h"><h2 id="q-exp-h" class="q-h2">解説</h2>
<div class="q-exp"><section class="q-exp-section"><p>{nl2br(r['explanation'])}</p></section></div></section>
{source_html(r)}
</div>
</details>
{cta(depth, mode_label, anchor, list_href, r['field'])}
{seq_nav(depth, prev, nxt)}
{similar(depth, sims)}
{kakomon_band(depth, r['field']) if mode != "kakomon" else ""}
</main>
"""
    return head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth)


def prac_path(r: dict) -> str:
    return f"{PRAC_DIR[no_grade(r['no'])]}p{prac_num(r)}/index.html"


def build_practice(prac: list[dict]) -> None:
    for g in GRADE_NAME:
        rows = sorted((r for r in prac if no_grade(r["no"]) == g),
                      key=lambda r: (FIELD_ORDER.index(r["field"]), LEVELS.index(r["level"]), int(r["no"])))
        if not rows:
            continue
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        list_label = f"{gname}の実践演習一覧"
        for i, r in enumerate(rows):
            fname = FIELD_NAME[r["field"]]
            k = prac_num(r)
            h1 = f"{ex} 実践演習 第{k}問（{fname}）"
            prev = (prac_path(rows[i - 1]), f"第{prac_num(rows[i - 1])}問") if i > 0 else None
            nxt = (prac_path(rows[i + 1]), f"第{prac_num(rows[i + 1])}問") if i + 1 < len(rows) else None
            sims = [(prac_path(p), p["stem"]) for p in rows if p["field"] == r["field"] and p is not r][:4]
            path = prac_path(r)
            write(path, choice_page(
                r, path=path, depth=path.count("/"), mode="practice", mode_label="実践演習", anchor=anchor_g("orig", g),
                list_href=prac_index(g), list_label=list_label, h1=h1,
                title=f"{ex} 実践演習 第{k}問：{topic(r['stem'])}（{fname}）｜{BRAND}",
                desc=f"{ex}の実践演習 第{k}問（{fname}）。{short(r['stem'], 70)} 選択肢と解説を掲載。",
                prev=prev, nxt=nxt, sims=sims))
        path = prac_index(g)
        depth = path.count("/")
        secs = []
        for fid in grade_fields(g):
            items = [r for r in rows if r["field"] == fid]
            if not items:
                continue
            lis = "".join(
                f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{prac_path(r)}"><span class="q-similar-text">第{prac_num(r)}問　{level_badge(r)}　{esc(r["stem"])}</span></a></li>'
                for r in items)
            secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
        n_lv = {lv: sum(1 for r in rows if r["level"] == lv) for lv in LEVELS}
        what = {1: "仕訳・金額計算", 2: "理論（会計基準の定め）と計算"}.get(g, "法令の定めと所得・税額の計算")
        title = fit_title(f"{ex} 実践演習 {len(rows)}問", f"{what}の四肢択一・解説つき", BRAND)
        desc = fit_desc(f"{ex}の過去問対策に使える実践演習{len(rows)}問。{what}を四肢択一で解けます"
                        f"（基礎{n_lv['基礎']}問・標準{n_lv['標準']}問・応用{n_lv['応用']}問）。全問に解説と根拠（{BASIS_UNIT[g]}）つき・無料。",
                        f"{ex}の過去問対策に使える実践演習{len(rows)}問。{what}を四肢択一で解けます"
                        f"（基礎{n_lv['基礎']}問・標準{n_lv['標準']}問・応用{n_lv['応用']}問）。全問解説つき・無料。")
        others = "".join(
            f'<li><a href="{rel(depth)}{prac_index(o)}">{esc(exam_g(o))}の実践演習</a></li>' for o in GRADE_NAME if o != g)
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("practice", g)}
<h1 class="q-h1">{esc(ex)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、国税庁が公開している税理士試験の過去問を転載したものではありません。</p>
{tax_note_html(g)}
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("orig", g)}">{gname + 'の'}実践演習を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
{'<section class="q-block"><h2 class="q-h2">ほかの科目の実践演習</h2><ul>' + others + '</ul></section>' if others else ''}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def kako_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (int(r["set"]), FIELD_ORDER.index(r["field"]), LEVELS.index(r["level"]), int(r["no"])))


def kako_path(r: dict) -> str:
    return f"{GRADE_DIR[int(r['set'])]}q{int(r['no']):03d}/index.html"


def field_path(fid: str) -> str:
    return f"{GRADE_DIR[FIELD_GRADE[fid]]}{FIELD_SLUG[fid]}/index.html"


def kako_items(depth: int, rows: list[dict]) -> str:
    p = rel(depth)
    return "".join(
        f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{kako_path(r)}"><span class="q-similar-text">問{r["no"]}　{level_badge(r)}　{esc(r["stem"])}</span></a></li>'
        for r in rows)


def kako_inline(depth: int, r: dict) -> str:
    """分野別ページに載せる問題（問題文・選択肢・正答と解説の開閉）。"""
    stmts, opts = choice_body(r)
    return f"""<section class="q-block">
<h3 class="q-h2">問{r['no']}　{level_badge(r)}　<a href="{rel(depth)}{kako_path(r)}">{esc(topic(r['stem']))}</a></h3>
<div class="q-stem"><p>{esc(r['stem'])}</p>{stmts}</div>
<ol class="q-opts">{opts}</ol>
<details class="q-answer-acc"><summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body"><p>正答は <strong>（{r['ans']}）</strong> です。</p><p>{nl2br(r['explanation'])}</p>{source_html(r)}</div></details>
</section>"""


def build_kakomon_questions(mock: list[dict], prac: list[dict], ichi: list[dict]) -> None:
    for g in sorted({int(r["set"]) for r in mock}):
        rows = kako_sorted([r for r in mock if int(r["set"]) == g])
        ex = exam_g(g)
        for i, r in enumerate(rows):
            fid = r["field"]
            fname = FIELD_NAME[fid]
            path = kako_path(r)
            depth = path.count("/")
            h1 = f"{ex} {KAKO} 問{r['no']}（{fname}）"
            prev = (kako_path(rows[i - 1]), f"問{rows[i - 1]['no']}") if i > 0 else None
            nxt = (kako_path(rows[i + 1]), f"問{rows[i + 1]['no']}") if i + 1 < len(rows) else None
            sims = [(kako_path(m), f"問{m['no']}　{m['stem']}") for m in rows if m["field"] == fid and m is not r][:3]
            sims += [(prac_path(m), f"実践演習　{m['stem']}") for m in prac if m["field"] == fid][:2]
            crumbs = [("過去問対策", "kakomon/index.html"), (f"{GRADE_NAME[g]}の過去問", grade_hub(g)),
                      (f"{fname}の過去問", field_path(fid)), (f"問{r['no']}", None)]
            write(path, choice_page(
                r, path=path, depth=depth, mode="kakomon", mode_label=KAKO, anchor="past" if g == 1 else f"past-g{g}",
                list_href=grade_hub(g), list_label="過去問対策", h1=h1,
                title=f"{ex}の過去問形式 問{r['no']}：{topic(r['stem'])}（{fname}）｜{BRAND}",
                desc=f"{ex}の過去問形式（四肢択一）問{r['no']}・{fname}。{short(r['stem'], 60)} 正答と解説つき。",
                prev=prev, nxt=nxt, sims=sims, crumbs=crumbs))


def build_kakomon_fields(mock: list[dict], prac: list[dict], ichi: list[dict]) -> None:
    for fid in FIELD_ORDER:
        g = FIELD_GRADE[fid]
        ex = exam_g(g)
        fname = FIELD_NAME[fid]
        rows = kako_sorted([r for r in mock if r["field"] == fid])
        if not rows:
            continue
        path = field_path(fid)
        depth = path.count("/")
        p = rel(depth)
        n_p = sum(1 for r in prac if r["field"] == fid)
        n_i = sum(1 for r in ichi if r["field"] == fid)
        title = fit_title(f"{ex}の過去問（{fname}）", "問題と解説・要点まとめ", BRAND)
        desc = fit_desc(f"{ex}の過去問（{fname}）の対策。本番で問われる論点を、"
                        f"{BASIS_SHORT[g]}と照合したオリジナル問題{len(rows)}問（正答・解説・根拠つき）と要点まとめで確認できます。",
                        f"{ex}の過去問（{fname}）の対策。本番で問われる論点を、"
                        f"オリジナル問題{len(rows)}問（正答・解説・根拠つき）と要点まとめで確認できます。",
                        f"{ex}の過去問（{fname}）の対策。オリジナル問題{len(rows)}問（正答・解説・根拠つき）と要点まとめ。")
        points = "".join(f"<li>{esc(t)}</li>" for t in FIELD_POINTS[fid])
        others = "".join(f'<li><a href="{p}{field_path(o)}">{esc(exam_g(g))}の過去問（{esc(FIELD_NAME[o])}）</a></li>'
                         for o in grade_fields(g) if o != fid)
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{GRADE_NAME[g]}の過去問", grade_hub(g)), (f"{fname}の過去問", None)]
        more = f"""<li><a href="{p}{prac_index(g)}#{fid}">実践演習（{esc(fname)}・{n_p}問）</a></li>
<li><a href="{p}{ichi_index(g)}#{fid}">一問一答（{esc(fname)}・{n_i}問）</a></li>"""
        more += f'\n<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問（年度別の出題・過去問形式{sum(1 for r in mock if int(r["set"]) == g)}問）</a></li>'
        hub_link = f'<a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策</a> ・ <a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・勉強法）</a>'
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問（{esc(fname)}）</h1>
<p>{esc(ex)}の過去の試験問題は国税庁が公開していますが、模範解答は公表されていません。このページでは「{esc(fname)}」の分野について、本番で問われる論点を確認できる<strong>過去問形式の問題</strong>（択一式）と、押さえておきたい要点をまとめています。問題は編集部が作成したオリジナル問題で、{esc(BASIS_SHORT[g])}の本文と照合しています。年度ごとの本番の出題は<a href="{p}{grade_hub(g)}#k-years">{esc(ex)}の年度別の過去問</a>にまとめています。</p>
{tax_note_html(g)}
<section class="q-block" aria-labelledby="k-pt">
<h2 id="k-pt" class="q-h2">{esc(fname)}の要点</h2>
<ul>{points}</ul>
</section>
<section aria-labelledby="k-q">
<h2 id="k-q" class="q-h2">{esc(fname)}の過去問形式の問題（{len(rows)}問）</h2>
{''.join(kako_inline(depth, r) for r in rows)}
</section>
<section class="q-block" aria-labelledby="k-more">
<h2 id="k-more" class="q-h2">この分野をさらに演習する</h2>
<ul>
{more}
<li><a href="{p}index.html#{'past' if g == 1 else f'past-g{g}'}">学習アプリで過去問形式の問題を続けて解く</a>（間違えた問題は「復習」で解き直せます）</li>
</ul>
</section>
<section class="q-block" aria-labelledby="k-oth">
<h2 id="k-oth" class="q-h2">{GRADE_NAME[g]}のほかの分野の過去問</h2>
<ul>{others}</ul>
<p>{hub_link}</p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 過去問対策の入口（「過去問」で検索する人向け）
# 公式情報を確認した日（試験の概要・過去問の公開状況・利用規約）。確認し直したら更新する
CHECKED = "2026年12月24日"
NTA_TOP = "https://www.nta.go.jp/taxes/zeirishi/zeirishishiken/zeirishi.htm"
NTA_GAIYO = "https://www.nta.go.jp/taxes/zeirishi/zeirishishiken/gaiyo/gaiyou.htm"
NTA_SHIKAKU = "https://www.nta.go.jp/taxes/zeirishi/zeirishishiken/shikaku/shikaku.htm"
NTA_SCHEDULE = "https://www.nta.go.jp/taxes/zeirishi/zeirishishiken/pdf/0026011-098.pdf"
NTA_RESULT75 = "https://www.nta.go.jp/taxes/zeirishi/zeirishishiken/shikenkekka/75/pdf/0025011-071-15.pdf"
NTA_COPY = "https://www.nta.go.jp/chuijiko/copy.htm"
NDL_OLD = "https://warp.da.ndl.go.jp/info:ndljp/pid/11373864/www.nta.go.jp/taxes/zeirishi/zeirishishiken/zeirishi.htm"
# 本番の大問構成（令和5〜8年度の試験問題・出題のポイントで確認）
EXAM_FORMAT = {
    1: [("第一問", "25点", "計算（仕訳・勘定記入・推定。個別の論点を2つ程度）"),
        ("第二問", "25点", "計算（企業会計基準による処理と帳簿記入など）"),
        ("第三問", "50点", "計算（決算整理後残高試算表・損益勘定などを作る総合問題）")],
    2: [("第一問", "25点", "理論（会計基準の空欄補充と記述。概念フレームワークからの出題が続いている）"),
        ("第二問", "25点", "理論（会計基準の空欄補充・記述・簡単な計算）"),
        ("第三問", "50点", "計算（会社法・会社計算規則による貸借対照表・損益計算書の作成）")],
    3: [("第一問", "50点", "理論（事例に法人税法の規定を当てはめて、取扱いと理由を記述する）"),
        ("第二問", "50点", "計算（資料から所得の金額と法人税額を計算する総合問題）")],
    4: [("第一問", "50点", "理論（事例に所得税法の規定を当てはめて、課税関係と理由を記述する）"),
        ("第二問", "50点", "計算（資料から各種所得の金額・所得控除・税額を計算する総合問題）")],
    5: [("第一問", "50点", "理論（事例に相続税法の規定を当てはめて、課税関係と理由を記述する）"),
        ("第二問", "50点", "計算（親族関係・財産評価から各人の納付すべき相続税額を計算する総合問題）")],
    6: [("第一問", "配点は年度で異なる（令和5年度65点・令和6年度60点・令和7年度40点・令和8年度40点）", "理論（国税徴収法・国税通則法の規定の理解を問う）"),
        ("第二問", "配点は年度で異なる（令和5年度35点・令和6年度40点・令和7年度60点・令和8年度60点）", "理論（事例に第二次納税義務・差押えなどの規定を当てはめる応用問題）")],
    7: [("第一問", "50点", "理論（個人住民税・利子割などの規定と趣旨を記述する）"),
        ("第二問", "50点", "計算（所得税の所得計算を基に個人住民税の所得割額などを計算する総合問題）")],
    8: [("第一問", "50点", "理論（法人・個人の事業税の規定と事例への当てはめを記述する）"),
        ("第二問", "50点", "計算（法人の付加価値割・資本割・所得割や個人の事業税の税額を計算する）")],
    9: [("第一問", "50点", "理論（納税義務者・課税台帳・評価・不服申立てなどの規定と趣旨を記述する）"),
        ("第二問", "50点", "計算（土地・家屋・償却資産の固定資産税額を計算する）")],
    10: [("第一問", "30点", "理論（酒類の定義・製造免許・免税・控除・申告納付などの規定と趣旨を記述する）"),
         ("第二問", "70点", "計算（8つの酒類の品目判定と理由、課税標準数量・税額・控除額・納付すべき税額を求める）")],
}
KAKOMON_FAQ = [
    ("税理士試験の過去問はどこで手に入りますか？",
     "国税庁の「税理士試験」のページで、令和元年度（第69回）以降の試験問題と答案用紙、正誤表、出題のポイントが公開されています。"
     "平成30年度（第68回）以前は、国立国会図書館の保存ページ（インターネット資料収集保存事業）から見られます。"),
    ("過去問の模範解答はありますか？",
     "国税庁は模範解答を公表していません。公開されているのは試験問題・答案用紙・正誤表と、出題の意図や論点を説明した「出題のポイント」です。"
     "出題のポイントと配点等の試験問題に関する問合せにも応じないとされています。解答を確かめるには、出題のポイントで論点をつかんだうえで、企業会計基準などの本文で処理を確認するのが確実です。"),
    ("過去問をこのサイトに載せていないのはなぜですか？",
     "国税庁のサイトの内容は、公共データ利用規約（第1.0版）に従い、出典を書けば利用できます。ただし、試験問題には企業会計基準など他の機関の文章の引用が含まれます。"
     "そのため、このサイトでは本文を転載せず、公式のPDFへのリンクと、出題のポイントをもとに編集部がまとめた論点の一覧を載せています。"),
    ("このサイトの過去問形式の問題は、本番と同じ形式ですか？",
     "いいえ。本番の簿記論は金額や語句を書き込む計算問題、財務諸表論は記述の理論問題と財務諸表を作る計算問題、法人税法・所得税法・相続税法は事例に規定を当てはめる理論問題と課税価格・所得・税額の計算問題、国税徴収法は規定の理解と事例への当てはめを問う理論問題、住民税・事業税・固定資産税・酒税法は理論問題と税額などの計算問題で、択一式の問題はありません。"
     "このサイトの問題は、本番で問われる論点（会計基準・法令の定め・処理・計算）を四肢択一で確認するためのオリジナル問題です。仕上げには、国税庁が公開している試験問題を時間を計って解いてください。"),
    ("2027年度の試験は、いつの法令・会計基準で出題されますか？",
     "令和8年度の試験問題には「令和8年4月3日現在の施行法令等によって出題されています」と書かれていました（官報公告の日）。"
     "令和9年度（第77回）の官報公告は2027年4月1日の予定ですが、基準日は公告で発表されるため、現時点ではわかりません。"
     "会計基準は改正や新しい基準の適用時期が年によって違うため、このサイトでは適用時期を本文で確かめ、扱いが定まっていない論点は問題にしていません。リース（2027年4月1日以後開始する年度から新しいリース会計基準を適用）は、2027年度の試験での扱いを受験案内の公告で確かめてから問題を追加します。"
     "税法科目（" + TAX_SUBJECTS_JP + "）の問題は、2027年4月1日時点で施行済みの条文で照合しています。" + TAX_REVIEW_NOTE + "。"),
    ("簿記論と財務諸表論はどちらから受けるのがよいですか？",
     "国税庁の公表では、令和7年度の合格率は簿記論11.1%、財務諸表論31.9%、令和6年度は簿記論17.4%、財務諸表論8.0%で、年によって大きく変わります。"
     "財務諸表論の第三問（50点）は簿記論と同じ計算力を使うため、同じ年に2科目を受ける人も多くいます。どちらも受験資格は不要です。"),
    ("税法に属する科目（法人税法・所得税法・相続税法・国税徴収法・住民税・事業税・固定資産税・酒税法など）の受験に受験資格は必要ですか？",
     "必要です。令和5年度（第73回）から受験資格が不要になったのは会計学に属する科目（簿記論・財務諸表論）だけで、法人税法・所得税法・相続税法・国税徴収法・住民税・事業税・固定資産税・酒税法などの税法に属する科目は、学識・資格・職歴などの受験資格が必要です（国税庁「税理士試験受験資格の概要」）。"
     "令和7年度の法人税法は受験者3,606人・合格者488人・合格率13.5%、所得税法は受験者1,120人・合格者146人・合格率13.0%、相続税法は受験者2,413人・合格者333人・合格率13.8%、国税徴収法は受験者1,671人・合格者231人・合格率13.8%、住民税は受験者439人・合格者78人・合格率17.8%、事業税は受験者310人・合格者38人・合格率12.3%、固定資産税は受験者928人・合格者144人・合格率15.5%、酒税法は受験者590人・合格者72人・合格率12.2%でした（国税庁「令和7年度（第75回）税理士試験結果」）。"),
]


def year_path(g: int, y: dict) -> str:
    return f"{GRADE_DIR[g]}{y['slug']}/index.html"


def year_items(g: int) -> list[dict]:
    return [y for y in PAST["years"] if str(g) in y["subjects"]]


def build_year_pages(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """年度別の過去問ページ（公式PDFへのリンク・出題の構成・論点のまとめ）。"""
    for g in GRADE_NAME:
        ys = year_items(g)
        for i, y in enumerate(ys):
            path = year_path(g, y)
            depth = path.count("/")
            p = rel(depth)
            ex = exam_g(g)
            title = f"{ex}の過去問 {y['label']}｜問題PDF・出題の論点・解き方のポイント｜{BRAND}"
            desc = (f"{ex}の{y['label']}の過去問。国税庁が公開している試験問題・答案用紙のPDFへのリンクと、"
                    f"出題のポイントをもとに大問ごとの論点をまとめています。論点を確認できる過去問形式の問題つき。")
            crumbs = [("過去問対策", "kakomon/index.html"), (f"{GRADE_NAME[g]}の過去問", grade_hub(g)), (y["label"], None)]
            secs = []
            for big, theme, pts in y["subjects"][str(g)]:
                lis = "".join(f"<li>{esc(t)}</li>" for t in pts)
                secs.append(f'<section class="q-block"><h3 class="q-h2">{esc(big)}　{esc(theme)}</h3><ul>{lis}</ul></section>')
            res = ""
            if y.get("result") and y["result"].get(str(g)):
                n, ok, rate = y["result"][str(g)]
                if n:
                    res = f"<p>{esc(y['label'])}の{esc(GRADE_NAME[g])}は、受験者{esc(n)}・合格者{esc(ok)}・合格率{esc(rate)}でした（国税庁「令和7年度（第75回）税理士試験結果」）。</p>"
                else:
                    res = f"<p>{esc(y['label'])}の{esc(GRADE_NAME[g])}の合格率は{esc(rate)}でした（国税庁「令和7年度（第75回）税理士試験結果」の前年度の欄）。</p>"
            oth = "".join(f'<li><a href="{p}{year_path(g, o)}">{esc(ex)}の過去問 {esc(o["label"])}</a></li>' for o in ys if o is not y)
            n_m = sum(1 for r in mock if int(r["set"]) == g)
            body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問 {esc(y['label'])}</h1>
<section class="q-block" aria-labelledby="y-pdf">
<h2 id="y-pdf" class="q-h2">試験問題・答案用紙（国税庁）</h2>
<p>{esc(y['label'])}の税理士試験は{esc(y['date'])}に行われました。試験問題は「{esc(y['law_date'])}現在の施行法令等によって出題されています」と書かれています。問題文・答案用紙は国税庁のサイトで公開されています。</p>
<ul>
<li><a href="{y['mondai'][str(g)]}" target="_blank" rel="noopener">{esc(GRADE_NAME[g])}の試験問題（PDF・国税庁）</a></li>
<li><a href="{y['touan'][str(g)]}" target="_blank" rel="noopener">{esc(GRADE_NAME[g])}の答案用紙（PDF・国税庁）</a></li>
<li><a href="{y['point'][str(g)]}" target="_blank" rel="noopener">出題のポイント（国税庁）</a></li>
<li><a href="{y['page']}" target="_blank" rel="noopener">全科目の試験問題・答案用紙・正誤表の一覧（国税庁）</a></li>
</ul>
<p class="site-page-note">模範解答は国税庁から公表されていません。試験問題の本文はこのサイトには転載していません。</p>
{res}
</section>
<section aria-labelledby="y-pt">
<h2 id="y-pt" class="q-h2">大問ごとの出題の論点</h2>
<p>国税庁「出題のポイント」と試験問題をもとに、編集部が大問ごとの論点をまとめました（出典：国税庁ホームページ「{esc(y['label'])}税理士試験出題のポイント」を加工して作成）。</p>
{''.join(secs)}
{tax_note_html(g)}
</section>
<section class="q-block" aria-labelledby="y-how">
<h2 id="y-how" class="q-h2">この年度の過去問の使い方</h2>
<ol>
<li>答案用紙を印刷し、2時間を計って解く。</li>
<li>出題のポイントで、大問ごとの論点と出題の意図を確かめる。</li>
<li>解けなかった論点を、このサイトの<a href="{p}{grade_hub(g)}#k-field">分野別の過去問形式の問題</a>（{n_m}問）と<a href="{p}{prac_index(g)}">実践演習</a>で確認する。根拠に挙げた{'条文' if g in TAX_GRADES else '会計基準の項'}を読み直す。</li>
</ol>
</section>
<section class="q-block">
<h2 class="q-h2">ほかの年度の過去問</h2>
<ul>{oth}</ul>
<p><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策</a> ・ <a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・勉強法）</a></p>
</section>
</main>
"""
            write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


def build_subject_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """科目別の過去問の入口（kakomon/boki-ron/ など）。"""
    for g in GRADE_NAME:
        rows = kako_sorted([r for r in mock if int(r["set"]) == g])
        if not rows:
            continue
        path = grade_hub(g)
        depth = path.count("/")
        p = rel(depth)
        ex = exam_g(g)
        n_m, n_p = len(rows), sum(1 for r in prac if FIELD_GRADE[r["field"]] == g)
        n_i = sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)
        ys = year_items(g)
        title = fit_title(f"{ex} 過去問", f"年度別の出題（{ys[-1]['label'][:4]}〜{ys[0]['label'][:4]}）と過去問形式{n_m}問", BRAND)
        desc = (f"{ex}の過去問対策。国税庁が公開している試験問題へのリンクと年度別の出題の論点、"
                f"論点を確認できる過去問形式の問題{n_m}問・実践演習{n_p}問・一問一答{n_i}問（全問解説・根拠つき・無料）。")
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{GRADE_NAME[g]}の過去問", None)]
        fmt = "".join(f"<tr><th>{esc(a)}</th><td>{esc(b)}</td><td>{esc(c)}</td></tr>" for a, b, c in EXAM_FORMAT[g])
        year_lis = "".join(
            f'<li><a href="{p}{year_path(g, y)}">{esc(y["label"])}</a>：'
            + "／".join(esc(theme) for _, theme, _ in y["subjects"][str(g)]) + "</li>" for y in ys)
        field_secs, field_links = [], []
        for fid in grade_fields(g):
            items = [r for r in rows if r["field"] == fid]
            if not items:
                continue
            field_links.append(f'<li><a href="{p}{field_path(fid)}">{esc(FIELD_NAME[fid])}の過去問</a>（{len(items)}問）</li>')
            field_secs.append(f"""<section class="q-block" id="{FIELD_SLUG[fid]}">
<h3 class="q-h2"><a href="{p}{field_path(fid)}">{esc(FIELD_NAME[fid])}の過去問（{len(items)}問）</a></h3>
<ul class="q-similar-list">{kako_items(depth, items)}</ul>
</section>""")
        mix_rows = "".join(
            f'<tr><th><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th><td>{sum(1 for r in rows if r["field"] == f)}問</td>'
            f'<td>{sum(1 for r in prac if r["field"] == f)}問</td><td>{sum(1 for r in ichi if r["field"] == f)}問</td></tr>' for f in grade_fields(g))
        level_list = "".join(f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（{sum(1 for r in rows if r['level'] == lv)}問）</li>" for lv in LEVELS)
        others = "".join(f'<li><a href="{p}{grade_hub(o)}">{esc(exam_g(o))}の過去問</a></li>' for o in GRADE_NAME if o != g)
        item_ld = {"@type": "ItemList", "name": f"{ex}の過去問（年度別・分野別）", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "url": f"{ORIGIN}/{u}".replace("/index.html", "/")}
            for i, (name, u) in enumerate([(f"{ex}の過去問 {y['label']}", year_path(g, y)) for y in ys]
                                          + [(f"{ex}の過去問（{FIELD_NAME[f]}）", field_path(f)) for f in grade_fields(g)
                                             if any(r["field"] == f for r in rows)])]}
        t = date.today()
        lease_note = ("\n<p class=\"site-page-note\">リースは簿記論の主要な論点ですが、2027年4月1日以後開始する年度から新しいリース会計基準が適用されるため、2027年度の試験での扱いを受験案内の公告で確かめてから問題を追加します（令和8年度の第三問は従来の基準の用語で出題されています）。</p>" if g == 1 else "")
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>
<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">{esc(GRADE_NAME[g])}の過去問は国税庁が公開しています</h2>
<p>{esc(GRADE_NAME[g])}の試験問題と答案用紙は、国税庁が令和元年度以降のものを公開しています（{CHECKED}確認）。模範解答は公表されておらず、代わりに大問ごとの論点を説明した「出題のポイント」が公開されています。</p>
<p>このページでは、年度別の出題の論点と公式のPDFへのリンク、本番の論点を確認できる<strong>過去問形式の問題{n_m}問</strong>（オリジナル・択一式）、実践演習{n_p}問・一問一答{n_i}問をまとめています。</p>{lease_note}
{tax_note_html(g)}
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#{anchor_g('past', g)}">過去問形式の問題を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#k-years">年度別の過去問を見る</a>
</div>
</section>
<section class="q-block" aria-labelledby="k-format">
<h2 id="k-format" class="q-h2">本番の出題形式（2時間・100点満点・60点で合格）</h2>
<table class="uw-mix"><thead><tr><th>大問</th><th>配点</th><th>内容</th></tr></thead><tbody>{fmt}</tbody></table>
<p class="site-page-note">令和5〜8年度の試験問題と出題のポイントで確認した構成です。合格基準は満点の60%（国税庁「税理士試験の概要」）。択一式の問題は出ません。</p>
</section>
<section class="q-block" aria-labelledby="k-years" id="k-years">
<h2 class="q-h2" id="k-years-h">年度別の過去問（出題の論点と公式PDF）</h2>
<ul>{year_lis}</ul>
<p class="site-page-note">令和4年度以前の問題は<a href="{NTA_TOP}" target="_blank" rel="noopener">国税庁の税理士試験のページ</a>（令和元年度〜）と<a href="{NDL_OLD}" target="_blank" rel="noopener">国立国会図書館の保存ページ</a>（平成30年度以前）で見られます。</p>
</section>
<section class="q-block" aria-labelledby="k-mix">
<h2 id="k-mix" class="q-h2">このサイトの問題の構成（分野別・水準別）</h2>
<p>{esc(GRADE_NAME[g])}の出題範囲を、本番の出題をもとに編集部が{len(grade_fields(g))}の分野に分けています。過去問形式の問題は次の3つの水準を組み合わせています。</p>
<ul>{level_list}</ul>
<table class="uw-mix"><thead><tr><th>分野</th><th>過去問<br>形式</th><th>実践<br>演習</th><th>一問<br>一答</th></tr></thead><tbody>{mix_rows}</tbody></table>
<style>.uw-mix{{width:100%;border-collapse:collapse;font-size:.88em}}.uw-mix th,.uw-mix td{{padding:.35em .3em;border-bottom:1px solid #e5e5e5;text-align:right}}.uw-mix tbody th,.uw-mix thead th:first-child,.uw-mix td:last-child{{text-align:left;font-weight:500}}</style>
</section>
<section class="q-block" aria-labelledby="k-field" id="k-field">
<h2 class="q-h2">分野別の過去問（要点まとめつき）</h2>
<ul>{''.join(field_links)}</ul>
</section>
<section aria-labelledby="k-list" id="k-list">
<h2 class="q-h2">過去問形式の問題 一覧（全{n_m}問）</h2>
{''.join(field_secs)}
</section>
<section class="q-block">
<h2 class="q-h2">ほかの科目の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・利用条件・勉強法・よくある質問）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[item_ld]) + body + foot(depth))


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    n_m, n_p, n_i = len(mock), len(prac), len(ichi)
    title = fit_title(f"{EXAM} 過去問", f"全{len(GRADE_NAME)}科目の年度別の出題と過去問形式{n_m}問（無料・解説つき）", BRAND)
    desc = (f"{EXAM}の過去問は国税庁が令和元年度以降を公開（模範解答は非公表）。全{len(GRADE_NAME)}科目の年度別の出題の論点と、"
            f"過去問形式{n_m}問・実践演習{n_p}問・一問一答{n_i}問を解説つきで無料公開。")
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])
    subj = "".join(
        f'<li><a href="{p}{grade_hub(g)}"><strong>{esc(exam_g(g))}の過去問</strong></a>：年度別の出題（'
        + "・".join(f'<a href="{p}{year_path(g, y)}">{esc(y["label"][:4])}</a>' for y in year_items(g))
        + f'）・過去問形式{sum(1 for r in mock if int(r["set"]) == g)}問・<a href="{p}{prac_index(g)}">実践演習{sum(1 for r in prac if FIELD_GRADE[r["field"]] == g)}問</a>・'
          f'<a href="{p}{ichi_index(g)}">一問一答{sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)}問</a></li>'
        for g in GRADE_NAME)
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in KAKOMON_FAQ)
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in KAKOMON_FAQ]}
    ld_items = [(f"{exam_g(g)}の過去問", grade_hub(g)) for g in GRADE_NAME]
    ld_items += [(f"{exam_g(g)}の過去問 {y['label']}", year_path(g, y)) for g in GRADE_NAME for y in year_items(g)]
    item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問（科目別・年度別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, "url": f"{ORIGIN}/{u}".replace("/index.html", "/")}
        for i, (name, u) in enumerate(ld_items)]}
    t = date.today()
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の過去問対策（全{len(GRADE_NAME)}科目）</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">結論：過去問は国税庁が公開。模範解答はありません</h2>
<p>国税庁の<a href="{NTA_TOP}" target="_blank" rel="noopener">税理士試験のページ</a>で、<strong>令和元年度（第69回）以降の試験問題・答案用紙・正誤表</strong>と、大問ごとの論点を説明した<strong>「出題のポイント」</strong>が公開されています。平成30年度（第68回）以前は<a href="{NDL_OLD}" target="_blank" rel="noopener">国立国会図書館の保存ページ</a>で見られます。<strong>模範解答と配点の内訳は公表されていません</strong>（{CHECKED}確認）。</p>
<p>このサイトでは、年度別の出題の論点と公式PDFへのリンクに加えて、本番で問われる論点を確認できる<strong>過去問形式の問題{n_m}問</strong>・実践演習{n_p}問・一問一答{n_i}問を、全問に解説と根拠（企業会計基準の項番号など）をつけて無料公開しています。</p>
</section>

<section class="q-block" aria-labelledby="k-subj">
<h2 id="k-subj" class="q-h2">科目別の過去問</h2>
<ul>{subj}</ul>
<p class="site-page-note">税法に属する科目は、いまは{esc(TAX_SUBJECTS_JP)}を扱っています（消費税法などは未対応）。税法科目の問題は、2027年4月1日時点で施行済みの条文で照合しています。{esc(TAX_REVIEW_NOTE)}。</p>
</section>

<section class="q-block" aria-labelledby="k-terms">
<h2 id="k-terms" class="q-h2">公開されている過去問の利用条件</h2>
<p>国税庁のサイトの内容は、特に書かれていない限り「公共データ利用規約（第1.0版）」に従って利用できます。利用するときは出典（例：出典：国税庁ホームページ（ページのURL））を書き、編集・加工したときはそのことも書く必要があります。また、加工した情報を国が作ったように見せてはいけません（<a href="{NTA_COPY}" target="_blank" rel="noopener">国税庁「利用規約・免責事項・著作権」</a>）。</p>
<p>試験問題には企業会計基準など他の機関の文章の引用も含まれることがあるため、このサイトでは本文を転載せず、公式のPDFへのリンクと、出題のポイントをもとに編集部がまとめた論点（加工して作成）を載せています。</p>
</section>

<section class="q-block" aria-labelledby="k-diff">
<h2 id="k-diff" class="q-h2">本番の形式と、このサイトの問題の違い</h2>
<p>本番はどの科目も2時間・100点満点で、満点の60%が合格基準です。簿記論は第一問から第三問まですべて計算問題、財務諸表論は第一問・第二問が理論（空欄補充と記述）、第三問が貸借対照表・損益計算書を作る計算問題、法人税法・所得税法・相続税法は第一問（50点）が理論、第二問（50点）が所得・課税価格・税額の計算問題、国税徴収法は第一問・第二問とも理論（第二問は事例問題。配点は年度で異なる）、住民税・事業税・固定資産税は第一問（50点）が理論、第二問（50点）が税額などの計算問題、酒税法は第一問（30点）が理論、第二問（70点）が品目判定と税額の計算問題です。択一式の問題はありません。</p>
<p>このサイトの過去問形式の問題は、<strong>本番と同じ形式ではありません</strong>。本番で問われる論点（会計基準・法令の定め、仕訳・金額の計算）を、四肢択一で1つずつ確認するためのオリジナル問題です。総合問題の練習と時間配分は、国税庁が公開している試験問題で行ってください。</p>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問を使った勉強法</h2>
<ol>
<li><strong>論点を1つずつ固める</strong>：一問一答で会計基準・法令の定めを確認し、実践演習・過去問形式の問題で仕訳と計算を練習する。</li>
<li><strong>過去問を時間を計って解く</strong>：国税庁の試験問題と答案用紙を印刷し、2時間で解く。簿記論は第三問（50点）の総合問題で、取れる論点から埋める練習をする。</li>
<li><strong>出題のポイントで答え合わせの方向を確かめる</strong>：模範解答はないため、出題のポイントで論点をつかみ、会計基準・法令の本文で処理を確かめる。</li>
<li><strong>苦手な論点を分野別の問題で解き直す</strong>：学習アプリの「復習」で、間違えた問題だけを解き直せます（記録はお使いのブラウザ内にのみ保存）。</li>
</ol>
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">{esc(EXAM)}の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<style>.seo-info-table th{{white-space:nowrap;vertical-align:top;padding-right:.8em}}</style>
<p class="site-page-note">出典：<a href="{NTA_GAIYO}" target="_blank" rel="noopener">税理士試験の概要</a>・<a href="{NTA_SHIKAKU}" target="_blank" rel="noopener">受験資格の概要</a>・<a href="{NTA_SCHEDULE}" target="_blank" rel="noopener">令和9年度（第77回）実施スケジュール（予定）</a>・<a href="{NTA_RESULT75}" target="_blank" rel="noopener">令和7年度（第75回）試験結果</a>（いずれも国税庁。{CHECKED}確認）。日程は変わることがあるため、官報公告と受験案内で必ず確認してください。</p>
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(EXAM)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">あわせて使えるページ</h2>
<ul>
<li><a href="https://shikaku-master.jp/boki/kakomon/2kyu/">日商簿記2級の過去問対策</a>：簿記論の基礎になる商業簿記を確認できます（資格マスターの日商簿記サイト）。</li>
<li><a href="https://shikaku-master.jp/c/c-2503.html">税理士の受験料・合格率・難易度</a>（資格マスター）</li>
<li><a href="https://shikaku-master.jp/articles/zeirishi-ni-naruniwa.html">税理士になるには</a>（資格マスター）</li>
</ul>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld, item_ld]) + with_related(body, depth) + foot(depth))


def build_q_indexes(ichi: list[dict], prac: list[dict]) -> None:
    """q/practice/・q/ichimon/ の入口（科目を選ぶ）。"""
    for kind, label, fn, rows in (("practice", "実践演習", prac_index, prac), ("ichimon", "一問一答", ichi_index, ichi)):
        path = f"q/{kind}/index.html"
        depth = 2
        p = rel(depth)
        lis = "".join(f'<li><a href="{p}{fn(g)}">{esc(exam_g(g))}の{label}（{sum(1 for r in rows if FIELD_GRADE[r["field"]] == g)}問）</a></li>'
                      for g in GRADE_NAME)
        title = fit_title(f"{EXAM} {label}", f"全{len(GRADE_NAME)}科目{len(rows)}問（無料・解説つき）", BRAND)
        desc = (f"{EXAM}の過去問対策に使える{label}{len(rows)}問（{SUBJECTS_JP}）。"
                "科目を選んで、分野別の問題と解説を見られます。")
        body = f"""<main class="q-static-main">
{crumb(depth, [(f"{label}一覧", None)])}
{tabs(kind)}
<h1 class="q-h1">{esc(EXAM)}の{label}一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題です。</p>
<section class="q-block"><h2 class="q-h2">科目を選ぶ</h2><ul>{lis}</ul></section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(f"{label}一覧", None)]) + body + foot(depth))


def build_data_js(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    rows = [{
        "id": r["id"], "field": r["field"], "statement": r["statement"],
        "correctAnswer": r["answer"] == "○", "exp": r["explanation"], "publicPath": ichi_path(r),
    } for r in ichi_sorted(ichi)]
    write("exam-site-data-ichimondou.js",
          "/* AUTO-GENERATED by tools/build.py — data/ichimon.csv を編集して再実行 */\n"
          f"window.ICHIMONDOU_ROWS = {json.dumps(rows, ensure_ascii=False, indent=2)};\n")

    pq = []
    for r in sorted(prac, key=lambda r: (FIELD_ORDER.index(r["field"]), LEVELS.index(r["level"]), int(r["no"]))):
        pq.append({"id": 900000 + int(r["no"]), "year": "orig", "num": prac_num(r), "field": r["field"],
                   "text": stem_text(r), "opts": [r[f"opt{k}"] for k in "1234"], "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": prac_path(r)})
    write("exam-site-data-practice.js",
          "/* AUTO-GENERATED by tools/build.py — data/practice.csv を編集して再実行 */\n"
          f"const CSV_IMPORTED_PRACTICE_QUESTION_COUNT = {len(pq)};\n"
          f"const PRACTICE_QUESTIONS = {json.dumps({'1': pq, '2': [], '3': []}, ensure_ascii=False, indent=2)};\n")

    mq = []
    labels = {}
    for r in kako_sorted(mock):
        s = int(r["set"])
        labels[str(s)] = KAKO_LABEL.format(grade=GRADE_NAME.get(s, f"第{s}回"))
        mq.append({"id": s * 1000 + int(r["no"]), "year": s, "num": int(r["no"]), "field": r["field"],
                   "text": stem_text(r), "opts": [r[f"opt{k}"] for k in "1234"], "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": kako_path(r)})
    write("exam-site-data-past.js",
          "// AUTO-GENERATED by tools/build.py — data/kakomon.csv を編集し再生成（過去問形式の問題。年度の代わりに回数で管理）\n"
          f"const CSV_IMPORTED_PAST_YEAR_COUNT = {len(labels)};\n"
          f"const CSV_IMPORTED_YEAR_LABELS = {json.dumps(labels, ensure_ascii=False)};\n"
          'const CSV_IMPORTED_PRACTICE_POOL_YEARS = ["orig"];\n'
          f"const CSV_IMPORTED_QUESTIONS = {json.dumps(mq, ensure_ascii=False, indent=2)};\n\n"
          "if (typeof applyCsvImportedQuestions === 'function') {\n  applyCsvImportedQuestions();\n}\n")

    # 学習画面の分野の選択肢では、財務諸表論の分野に科目名を付けて簿記論と見分けられるようにする
    cfg = dict(CFG)
    cfg["fields"] = [{k: v for k, v in dict(f, name=f["name"] if FIELD_GRADE[f["id"]] == 1 else f"【{GRADE_NAME[FIELD_GRADE[f['id']]]}】{f['name']}").items()
                      if k != "points"} for f in FIELDS]
    write("site-config.js", f"window.SITE_CONFIG = {json.dumps(cfg, ensure_ascii=False, indent=2)};\n")
    return len(rows), len(pq), len(mq)


# ---------------------------------------------------------------- 土台ページの差し替え
GLOBAL_REPLACE = [
    ("登録販売者試験の学習を支援する無料Webサイト「登録販売者対策マスター」の運営・編集主体。厚生労働省「試験問題の作成に関する手引き」に沿った実践演習と一問一答を制作・公開しています。", CFG["organizationDescription"]),
    ("tohan.shikaku-master.jp", DOMAIN),
    ('<span class="logo-mark-line">登録販売者</span>', f'<span class="logo-mark-line">{CFG["brandLogoTop"]}</span>'),
    ('title="登録販売者対策マスター">登販<', f'title="{BRAND}">{CFG["brandMark"]}<'),
    ("登録販売者対策マスター", BRAND),
    ("登録販売者対策サイト", "税理士試験対策サイト"),
    ("登録販売者対策のトップへ", "税理士試験対策のトップへ"),
    ("登録販売者試験", f"税理士試験（{SUBJECTS_JP}）"),
    ("登録販売者", EXAM),
    ("サイト名「アンダーライティング対策マスター」は長く", "サイト名は長く"),
    ("#2E7D5B", ACCENT),
    ("#2e7d5b", ACCENT),
]


def related_kakomon_links() -> list:
    """関連する分野サイトの過去問の入口（subsites/related-kakomon.json の pairs で結んだ相手）。"""
    rel = json.loads((ROOT.parent / "related-kakomon.json").read_text(encoding="utf-8"))
    me = ROOT.name
    others = [b if a == me else a for a, b in rel["pairs"] if me in (a, b)]
    return [(o, rel["sites"][o]) for o in others]


def related_kakomon_html(depth: int, top: bool = False) -> str:
    """「関連する過去問対策」の欄。depth はサイトの入口からの深さ（本体のドメイン直下の相手サイトへ張る）。"""
    links = related_kakomon_links()
    if not links:
        return ""
    up = "../" * (depth + 1)
    lis = "".join(f'<li><a href="{up}{d}/kakomon/">{esc(s["exam"])}の過去問（無料・解説つき）</a>：{esc(s["note"])}</li>'
                  for d, s in links)
    if top:
        return ('<section class="top-related-kakomon" aria-labelledby="top-rel-h" style="margin:28px 0 8px;font-size:14px;line-height:1.9">'
                '<h2 id="top-rel-h" style="font-size:15px;font-weight:700;margin:0 0 6px">関連する過去問対策</h2>'
                f'<ul style="margin:0;padding-left:1.2em">{lis}</ul></section>')
    return (f'<section class="q-block" aria-labelledby="k-rel"><h2 id="k-rel" class="q-h2">関連する過去問対策</h2>'
            f'<ul>{lis}</ul></section>')


def with_related(body: str, depth: int) -> str:
    """本文の </main> の前に「関連する過去問対策」の欄を入れる。"""
    i = body.rfind("</main>")
    return body if i < 0 else body[:i] + related_kakomon_html(depth) + "\n" + body[i:]


def replace_block(s: str, start: str, end: str, new: str) -> str:
    i, j = s.find(start), s.find(end)
    if i < 0 or j < 0:
        raise SystemExit(f"マーカーが見つかりません: {start}")
    return s[: i + len(start)] + "\n" + new + "\n" + s[j:]


def must_sub(s: str, old: str, new: str, label: str) -> str:
    if old not in s:
        raise SystemExit(f"差し替え対象が見つかりません: {label}")
    return s.replace(old, new)


def index_seo_head(n_ichi: int, n_prac: int, n_mock: int) -> str:
    title = fit_title(f"{EXAM} 過去問", f"全{len(GRADE_NAME)}科目の過去問形式・一問一答（2027年度対応・無料）", BRAND)
    desc = (f"{EXAM}の過去問対策サイト。簿記論・財務諸表論と法人税法など税法{len(TAX_GRADES)}科目の年度別の出題の論点と、"
            f"過去問形式{n_mock}問・実践演習{n_prac}問・一問一答{n_ichi}問を全問解説・根拠つきで無料公開。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": f"税理士試験の{SUBJECTS_JP}",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="税理士試験,簿記論,財務諸表論,法人税法,所得税法,相続税法,国税徴収法,住民税,事業税,固定資産税,酒税法,過去問,過去問形式,一問一答,企業会計基準,会社計算規則,2027年度">
<meta name="robots" content="index, follow">
<meta name="application-name" content="{esc(BRAND)}">
<link rel="canonical" href="{ORIGIN}/" id="canonical-link">
<meta property="og:type" content="website">
<meta property="og:url" content="{ORIGIN}/">
<meta property="og:title" content="{esc(BRAND)}｜{esc(EXAM)} 無料学習プラットフォーム">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:locale" content="ja_JP">
<meta property="og:site_name" content="{esc(BRAND)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(BRAND)}｜{esc(EXAM)} 無料学習プラットフォーム">
<meta name="twitter:description" content="{esc(desc)}">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
</script>
""", title


def index_noscript() -> str:
    fl = "".join(f"<li>{esc(FIELD_NAME[f])}</li>" for f in G1)
    fl += "".join(f'<li>{esc(exam_g(g))}（{len(grade_fields(g))}分野）：<a href="{grade_hub(g)}">過去問</a> ・ '
                  f'<a href="{prac_index(g)}">実践演習</a> ・ <a href="{ichi_index(g)}">一問一答</a></li>' for g in OTHER_GRADES)
    return f"""    <noscript>
      <div style="max-width:860px;margin:40px auto;padding:0 20px;font-family:sans-serif;line-height:1.8">
        <h1>{esc(BRAND)}｜{esc(EXAM)} 無料学習プラットフォーム</h1>
        <p>税理士試験の{esc(SUBJECTS_JP)}を学ぶ無料の学習プラットフォームです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>主な機能</h2>
        <ul>
          <li><strong>一問一答</strong>：会計基準・法令の定めと処理を1文ずつ○×で確認する問題</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題（仕訳・金額計算・理論。オリジナル問題）</li>
          <li><strong>過去問形式</strong>：本番で問われる論点を分野別に確認するオリジナル問題（<a href="kakomon/index.html">過去問対策・年度別の出題</a>）</li>
        </ul>
        <h2>対応分野</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="q/practice/index.html">実践演習一覧</a> ・ <a href="q/ichimon/index.html">一問一答一覧</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは「過去問形式」の問題（オリジナル）として使う。
    # このサイト独自の文言（題名・説明・注意書き）を入れる前に置き換える。
    s = s.replace("（過去問）ではありません", "\0KEEP\0")
    s = s.replace("_pageSeo('過去問演習', '{exam}の過去問を年度別・分野別に絞り込んで学習。'",
                  "_pageSeo('過去問形式の問題', '{exam}資格試験の過去問形式（択一式）の問題を、分野別に絞り込んで解けます。'")
    s = s.replace("過去問を年度別・分野別", "過去問形式の問題を分野別")
    s = s.replace("過去問を味方につけましょう", "過去問形式の問題で力試ししましょう")
    s = s.replace("過去問を解く", "過去問形式の問題を解く")
    s = re.sub(r"過去問(?!形式)", "過去問形式", s)
    s = s.replace("\0KEEP\0", "（過去問）ではありません")
    seo, title = index_seo_head(n_ichi, n_prac, n_mock)
    s = replace_block(s, "<!--INDEX_SEO_HEAD-->", "<!--/INDEX_SEO_HEAD-->", seo)
    s = replace_block(s, "<!--INDEX_NOSCRIPT-->", "<!--/INDEX_NOSCRIPT-->", index_noscript())
    # 見出し（視覚的に隠した h1）
    s = top_h1_fix(s, f"{EXAM}の過去問対策（全{len(GRADE_NAME)}科目・2027年度対応）")
    # 分野の既定値（SITE_CONFIG が無い場合の予備）
    fields_js = ",\n".join(
        f'      {{ id: "{f["id"]}", name: "{f["name"]}", aliases: {json.dumps(f["aliases"], ensure_ascii=False)}, legacyGlossaryCat: "{f["id"]}" }}'
        for f in FIELDS if FIELD_GRADE[f["id"]] == 1)
    s = re.sub(r'      \{ id: "ch1".*?legacyGlossaryCat: "ch5" \}', lambda m: fields_js, s, flags=re.S)
    # トップの版表示タグ
    s = re.sub(r'(<span class="exam-ready-tag"[^>]*>)手引き（令和8年4月一部改訂）対応(</span>)',
               lambda m: m.group(1) + esc(EDITION_LABEL) + m.group(2), s)
    # トップ下部の注意書き
    s = re.sub(r"※ 掲載問題は、厚生労働省「試験問題の作成に関する手引き.*?</div>",
               lambda m: ("※ 掲載問題は、企業会計基準・会社計算規則・法人税法・所得税法・相続税法・国税徴収法・地方税法・酒税法などの公開資料をもとに編集部が作成したオリジナル問題で、"
                          "国税庁が公開している税理士試験の過去問を転載・再現したものではありません。全問に根拠（資料の名称と項番号・条文番号など）を示しています。"
                          "税法科目の問題は2027年4月1日時点で施行済みの条文で照合しており、" + TAX_REVIEW_NOTE + "。"
                          f'試験日程・受験資格などは<a href="{OFFICIAL_URL}" target="_blank" rel="noopener" style="color:var(--text2);text-decoration:underline">国税庁</a>の公式情報をご確認ください。\n      </div>'),
               s, count=1, flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "分野を選び、仕訳・金額計算・会計基準と法令の定めを四肢択一で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'本番の論点を分野別に解きたい（{n_mock}問掲載）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "本番の論点を分野別に解きたい")
    # 表の記入は練習用の形で、本番の答案用紙と同じではないため、「本番と同じ形式」とは書かない
    s = s.replace("で本番と同じ120問の時間配分を確かめませんか？", "で力試ししませんか？")
    s = s.replace("本番と同じ形式（4択", "択一式（4択")
    s = s.replace("本番と同じく分野（公式テキストの章）順に", "分野順に")
    # 学習アプリの級の表示（土台は 1=初級・2=中級・3=上級）
    s = must_sub(s, "var GRADE_LABEL={1:'初級',2:'中級',3:'上級'};", "var GRADE_LABEL={" + ",".join(f"{g}:'{n}'" for g, n in GRADE_NAME.items()) + "};", "科目の表示")
    s = s.replace("uw_study_grade", "zr_study_grade")
    # 学習画面の「級」の表示を「科目」にする（分野名の頭の【財務諸表論】も級名と同じように省いて表示する）
    s = s.replace("学習する級を選ぶ", "学習する科目を選ぶ").replace("級を選ぶ", "科目を選ぶ").replace('aria-label="級"', 'aria-label="科目"')
    s = s.replace("/^【.級】/", "/^【[^】]+】/")
    # 同じ shikaku-master.jp の /boki/ などと学習記録（ブラウザ保存）が混ざらないよう、保存名に zr: を付ける
    if "<head>" not in s:
        raise SystemExit("差し替え対象が見つかりません: 保存名の接頭辞")
    s = s.replace("<head>", "<head>\n" + STORAGE_PREFIX_JS, 1)
    # トップから過去問対策ページへの導線
    s = s.replace("の公式情報をご確認ください。\n      </div>",
                  "の公式情報をご確認ください。"
                  f'過去問の公開状況と年度別の出題は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}の過去問対策</a>にまとめています。\n      </div>', 1)
    s = must_sub(s, '<div id="daily-status-wrap"></div>',
                 '<div id="daily-status-wrap"></div>\n      ' + related_kakomon_html(0, top=True), "トップの関連する過去問対策")
    write("index.html", s)


STORAGE_PREFIX_JS = ("<script>(function(){try{var P='zr:',S=Storage.prototype,g=S.getItem,s=S.setItem,r=S.removeItem;"
                     "S.getItem=function(k){return g.call(this,P+k)};S.setItem=function(k,v){return s.call(this,P+k,v)};"
                     "S.removeItem=function(k){return r.call(this,P+k)};}catch(e){}})();</script>")


ABOUT_MAIN = """    <main class="site-page-main">
      <nav class="site-page-header-crumb" aria-label="パンくず">
      <ol class="q-breadcrumb">
        <li><a href="index.html">トップ</a></li>
        <li aria-current="page">このサイトについて</li>
      </ol>
    </nav>
      <h1>このサイトについて</h1>
      <p class="site-page-lead">
        「<strong>{brand}</strong>」は、<strong>税理士試験の{subjects}</strong>の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習（四肢択一）・一問一答をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-purpose">
        <h2 id="sec-purpose">目的</h2>
        <p>税理士試験の会計学に属する科目（簿記論・財務諸表論）と税法に属する科目（いまは{subjects_tax}）の受験者が、本番で問われる会計基準・法令の定め、仕訳・計算を1つずつ確認できるようにすることを目的としています。2027年度（第77回）試験に向けて作成しています。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>一問一答</strong>：会計基準・法令の定めと処理を1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題です（{n_prac}問）。仕訳・金額計算・理論を扱います。</li>
          <li><strong>過去問形式</strong>：本番で問われる論点を分野別に確認するオリジナル問題です（{subjects}の計{n_mock}問）。分野別の要点まとめつき。</li>
          <li><strong>年度別の過去問ページ</strong>：国税庁が公開している試験問題へのリンクと、出題のポイントをもとにした大問ごとの論点のまとめです。</li>
          <li><strong>問題ごとのページ</strong>：各問題に個別のURLがあり、解説と根拠をそのまま確認できます。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
        <p>収録分野：{fields}</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>オリジナル問題</strong>：掲載している問題はすべて編集部が作成したオリジナル問題で、国税庁が公開している試験問題を転載・再現したものではありません。</li>
          <li><strong>根拠と照合</strong>：企業会計基準（企業会計基準委員会）、企業会計審議会の会計基準、会社計算規則、法人税法・同施行令・法人税基本通達、所得税法・同施行令・所得税基本通達、相続税法・同施行令・相続税法基本通達・財産評価基本通達、国税徴収法・国税通則法・国税徴収法基本通達、地方税法、酒税法などの本文をもとに作成し、全問に根拠（資料の名称と項番号など）を示しています。作成のたびに資料の本文と照合し、その記録を残しています。問題文と解説の作成には生成AIを使っています。</li>
          <li><strong>適用時期</strong>：会計基準の改正や新しい基準は適用時期を本文で確かめています。2027年度の試験での扱いが定まっていない論点は問題にしていません。リース（2027年4月1日以後開始する年度から新しいリース会計基準を適用）は、2027年度の試験での扱いを受験案内の公告で確かめてから問題を追加します。</li>
          <li><strong>税法の基準</strong>：税法科目（{subjects_tax}）の問題は、2027年4月1日時点で施行済みの条文（e-Gov法令検索）と国税庁の通達（法人税基本通達・所得税基本通達・相続税法基本通達・財産評価基本通達・国税徴収法基本通達）で照合しています。令和9年度税制改正の内容は前提にしていません。{tax_note}。金額の基準や期限付きの特例など改正で変わりやすい規定は、照合の記録に「改正確認対象」と記しています。</li>
          <li><strong>形式</strong>：本番は金額や語句を書き込む計算問題と記述の理論問題ですが、このサイトでは論点を確認するために四肢択一と○×にしています。</li>
          <li><strong>監修</strong>：現時点では、税理士・公認会計士による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、国税審議会・国税庁とは関係ありません。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">試験日程・受験資格・受験手数料・適用法令の基準日は、<a href="{official}" target="_blank" rel="noopener">国税庁の税理士試験のページ</a>と受験案内で必ずご確認ください。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-domain">
        <h2 id="sec-domain">運営</h2>
        <p>本サイトは資格情報サイト「資格マスター」（<a href="https://shikaku-master.jp/">shikaku-master.jp</a>）の分野別サイトです。受験料・合格率は<a href="https://shikaku-master.jp/c/c-2503.html">税理士の資格情報</a>をご覧ください。公式URLは <strong>{domain}</strong> です。</p>
      </section>

      <p class="site-page-note" style="margin-top:24px">最終更新：{today}</p>
    </main>"""


def build_static_pages(n_ichi: int, n_prac: int, n_mock: int) -> None:
    # about
    s = (BASE / "about.html").read_text(encoding="utf-8")
    i, j = s.find('    <main class="site-page-main">'), s.find("    </main>") + len("    </main>")
    t = date.today()
    s = s[:i] + ABOUT_MAIN.format(brand=BRAND, n_ichi=n_ichi, n_prac=n_prac, n_mock=n_mock,
                                  fields="簿記論：" + "・".join(FIELD_NAME[f] for f in G1) + "。財務諸表論：" + "・".join(FIELD_NAME[f] for f in grade_fields(2)), official=OFFICIAL_URL,
                                  domain=DOMAIN, today=f"{t.year}年{t.month}月{t.day}日",
                                  subjects=SUBJECTS_JP, tax_note=TAX_REVIEW_NOTE, subjects_tax=TAX_SUBJECTS_JP) + s[j:]
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("about.html", s)

    # 関連リンク
    s = (BASE / "related-sites.html").read_text(encoding="utf-8")
    links = "\n".join(
        f'          <li><a href="{l["url"]}" target="_blank" rel="noopener noreferrer">{esc(l["label"])}</a>\n            … {esc(l["description"])}</li>'
        for l in CFG["externalLinks"])
    s = re.sub(r'(<ul[^>]*>)\s*<li>\s*<a href="https://www\.mhlw\.go\.jp.*?</ul>',
               lambda m: m.group(1) + "\n" + links + "\n        </ul>", s, count=1, flags=re.S)
    s = s.replace("公的・準公的な公式サイトへのリンク集", "国税庁・企業会計基準委員会などの公式ページへのリンク集")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("related-sites.html", s)

    # プライバシー・404
    for name in ("privacy.html",):
        s = (BASE / name).read_text(encoding="utf-8")
        s = s.replace("手引きの根拠を確認できます", "解説を確認できます")
        for old, new in GLOBAL_REPLACE:
            s = s.replace(old, new)
        write(name, s)

    # そのままコピーするファイル
    for name in ("seo-editorial.css", "site-analytics.js", "site-pages.css", "site-q-index.js"):
        shutil.copy(BASE / name, DIST / name)
    theme = (BASE / "site-theme.css").read_text(encoding="utf-8")
    for old, new in GLOBAL_REPLACE:
        theme = theme.replace(old, new)
    # 対策サイト共通の表示崩れの修正（subsites/_shared/fixes.css）。デザインはカードのまま、本体に揃えない
    theme += (BASE.parent.parent / "_shared" / "fixes.css").read_text(encoding="utf-8")
    write("site-theme.css", theme)

    sw = (BASE / "sw.js").read_text(encoding="utf-8")
    sw = re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'zeirishi-pwa-{TODAY}';", sw)
    write("sw.js", sw)

    man = json.loads((BASE / "manifest.webmanifest").read_text(encoding="utf-8"))
    man.update({"name": BRAND, "short_name": "税理士対策マスター", "description": CFG["siteDescription"], "theme_color": ACCENT})
    write("manifest.webmanifest", json.dumps(man, ensure_ascii=False, indent=2) + "\n")

    # 問題一覧の入口
    write("q/index.html", f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="0;url=practice/index.html">
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{ORIGIN}/q/practice/index.html">
<title>問題一覧</title></head>
<body><p><a href="practice/index.html">問題一覧へ移動します</a></p></body></html>
""")
    brand_src = ROOT / "brand"
    if brand_src.exists():
        shutil.copytree(brand_src, DIST / "assets" / "brand", dirs_exist_ok=True)
        if (brand_src / "favicon.ico").exists():
            shutil.copy(brand_src / "favicon.ico", DIST / "favicon.ico")


def build_sitemap() -> None:
    urls = ["", "about.html", "related-sites.html", "privacy.html"]
    for p in sorted(DIST.rglob("index.html")):
        rp = p.relative_to(DIST).as_posix()
        if rp in ("index.html", "q/index.html") or rp.startswith("q/mock/"):
            continue
        urls.append(rp)
    def prio(u: str) -> str:
        if u == "":
            return "1.0"
        if u == "kakomon/index.html" or re.fullmatch(r"kakomon/[\w-]+/index\.html", u):
            return "0.9"
        if u.startswith("kakomon/") and not re.match(r"kakomon/[\w-]+/q\d+/", u):
            return "0.8"
        if re.fullmatch(r"q/(?:practice|ichimon)/(?:[\w-]+/)?index\.html", u):
            return "0.8"
        return "0.5"
    body = "".join(f"  <url><loc>{ORIGIN}/{u.replace('index.html', '') if u.endswith('index.html') else u}</loc><lastmod>{TODAY}</lastmod><priority>{prio(u)}</priority></url>\n" for u in urls)
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n')


def apply_base_path() -> None:
    """最上位から書かれた住所（/q/... や /#past など）に basePath を付ける。"""
    if not BASE_PATH:
        return
    attr = re.compile(r'((?:href|src|action)=")/(?!/)')
    for p in DIST.rglob("*.html"):
        t = p.read_text(encoding="utf-8")
        t = attr.sub(lambda m: m.group(1) + BASE_PATH + "/", t)
        t = t.replace("register('/sw.js')", f"register('{BASE_PATH}/sw.js',{{scope:'{BASE_PATH}/'}})")
        p.write_text(t, encoding="utf-8")
    sw = DIST / "sw.js"
    t = sw.read_text(encoding="utf-8")
    t = re.sub(r"""(['"])/(?!/)""", lambda m: m.group(1) + BASE_PATH + "/", t)
    sw.write_text(t, encoding="utf-8")
    man_p = DIST / "manifest.webmanifest"
    man = json.loads(man_p.read_text(encoding="utf-8"))
    man["start_url"] = BASE_PATH + "/?utm_source=pwa"
    man["scope"] = BASE_PATH + "/"
    for ic in man.get("icons", []):
        if ic["src"].startswith("/"):
            ic["src"] = BASE_PATH + ic["src"]
    man_p.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


ASSETS = ["site-theme.css", "site-pages.css", "seo-editorial.css", "site-q-index.js", "site-analytics.js", "site-config.js",
          "exam-site-data-ichimondou.js", "exam-site-data-practice.js", "exam-site-data-past.js"]


def version_assets() -> None:
    """CSS・JS の住所に中身の要約値（?v=…）を付け、公開のたびに端末や Service Worker の古い控えが使われないようにする。
    Service Worker の控えの名前も中身から決め、更新があれば古い控えを消させる（同じ日に2回公開しても入れ替わる）。"""
    ver = {}
    for name in ASSETS:
        f = DIST / name
        if f.exists():
            ver[name] = hashlib.md5(f.read_bytes()).hexdigest()[:10]
    pat = re.compile(r'((?:href|src)="[^"?#]*?(?<![\w.-])(' + "|".join(re.escape(n) for n in ver) + r'))"')
    for p in DIST.rglob("*.html"):
        t = p.read_text(encoding="utf-8")
        t2 = pat.sub(lambda m: f'{m.group(1)}?v={ver[m.group(2)]}"', t)
        if t2 != t:
            p.write_text(t2, encoding="utf-8")
    sw = DIST / "sw.js"
    t = sw.read_text(encoding="utf-8")
    key = hashlib.md5((t + json.dumps(ver, sort_keys=True)).encode("utf-8")).hexdigest()[:10]
    sw.write_text(re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'zeirishi-pwa-{key}';", t), encoding="utf-8")


def check_root_paths() -> None:
    """basePath の外を指す住所が残っていないか確認する。"""
    if not BASE_PATH:
        return
    bad = []
    attr = re.compile(r'(?:href|src|action)="(/[^"/][^"]*|/)"')
    for p in DIST.rglob("*.html"):
        for u in attr.findall(p.read_text(encoding="utf-8")):
            if not u.startswith(BASE_PATH + "/"):
                bad.append(f"{p.relative_to(DIST)}: {u}")
    if bad:
        raise SystemExit("basePath の外を指す住所があります:\n" + "\n".join(bad[:20]))


def add_root_robots() -> None:
    """出力先の親（資格マスター本体の公開物）に robots.txt があれば、こちらの sitemap を追記する。"""
    robots = DIST.parent / "robots.txt"
    if not robots.exists():
        return
    line = f"Sitemap: {ORIGIN}/sitemap.xml"
    t = robots.read_text(encoding="utf-8")
    if line not in t:
        robots.write_text(t.rstrip("\n") + "\n" + line + "\n", encoding="utf-8")


LEFTOVER = ["登録販売", "手引き", "厚生労働", "都道府県", "医薬品", "tohan", "登販", "五肢", "予想模試", "過去問形式形式",
            "アンダーライティング", "医学", "生命保険会社", "商工会議所", "出題区分表", "3級", "renshu", "入力練習"]


def check_duplicates(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """問題文と正解がほぼ同じ問題を警告する（言い回しを変えただけの重複を防ぐ）。"""
    from difflib import SequenceMatcher
    # 正解が違うもの（○×の対になった一問一答、数値を変えた計算問題）は意図した類題なので対象外
    items = [(f"一問一答 {r['id']}", r["statement"], r["answer"]) for r in ichi]
    items += [(f"実践演習 {r['no']}", stem_text(r), r[f"opt{r['ans']}"]) for r in prac]
    items += [(f"{KAKO}（{GRADE_NAME[int(r['set'])]}）{r['no']}", stem_text(r), r[f"opt{r['ans']}"]) for r in mock]
    hits = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i][2] != items[j][2]:
                continue
            a, b = items[i][1], items[j][1]
            if abs(len(a) - len(b)) > 0.2 * max(len(a), len(b)):
                continue
            ratio = SequenceMatcher(None, a, b).ratio()
            if ratio >= 0.9:
                hits.append(f"  {items[i][0]} と {items[j][0]}（一致率{ratio:.0%}）")
    if hits:
        print("【要確認】ほぼ同じ問題があります:")
        print("\n".join(hits))


def check_leftovers() -> None:
    bad = []
    for p in DIST.rglob("*"):
        if p.suffix not in (".html", ".js", ".json", ".webmanifest", ".css", ".xml", ".txt"):
            continue
        text = p.read_text(encoding="utf-8")
        for w in LEFTOVER:
            # 学習画面の有料模試の案内欄（設定したときだけ表示）の既定文言は対象外
            if w == "予想模試" and p.name == "index.html" and p.parent == DIST:
                continue
            # 問題データ（厚生労働省の統計・外務省の情報などを根拠にした問題）から作るページは対象外
            rel_p = p.relative_to(DIST).as_posix()
            if w in ("厚生労働", "都道府県", "医薬品", "手引き") and (rel_p.startswith(("kakomon/", "q/")) or p.name.startswith("exam-site-data-")):
                continue
            n = text.count(w)
            if n:
                bad.append(f"{p.relative_to(DIST)}: 「{w}」{n}件")
    if bad:
        print("【要確認】ほかのサイトの文言や、2027年度の範囲外の語が残っています:")
        print("\n".join("  " + b for b in bad))


def print_stats(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    for g in GRADE_NAME:
        print(f"■{GRADE_NAME[g]}")
        for fid in grade_fields(g):
            i = [r for r in ichi if r["field"] == fid]
            pr = [r for r in prac if r["field"] == fid]
            m = [r for r in mock if r["field"] == fid]
            o = sum(1 for r in i if r["answer"] == "○")
            ans = lambda rs: "".join(str(sum(1 for r in rs if r["ans"] == k)) for k in "1234")
            print(f"  {fid} {FIELD_NAME[fid]}: 一問一答{len(i)}（○{o}）実践{len(pr)}（正解{ans(pr)}）過去問形式{len(m)}（正解{ans(m)}）")


def main() -> None:
    global DIST
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="出力先（既定: subsites/zeirishi/dist）")
    ap.add_argument("--stats", action="store_true", help="集計だけを表示する")
    args = ap.parse_args()
    if args.out:
        DIST = Path(args.out).resolve()
    ichi, prac, mock = load()
    if args.stats:
        print_stats(ichi, prac, mock)
        return
    check_choices(prac, mock)
    if DIST.exists():
        # 別のディレクトリを誤って消さないよう、このサイトの生成物があるときだけ作り直す
        if any(DIST.iterdir()) and not (DIST / "exam-site-data-ichimondou.js").exists():
            raise SystemExit(f"{DIST} はこのサイトの出力先ではないようです（中身があるため中止）")
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    n_ichi, n_prac, n_mock = build_data_js(ichi, prac, mock)
    build_ichimon(ichi, prac)
    build_practice(prac)
    build_kakomon_questions(mock, prac, ichi)
    build_kakomon_fields(mock, prac, ichi)
    build_kakomon_hub(ichi, prac, mock)
    build_subject_hub(ichi, prac, mock)
    build_year_pages(ichi, prac, mock)
    build_q_indexes(ichi, prac)
    build_index(n_ichi, n_prac, n_mock)
    build_static_pages(n_ichi, n_prac, n_mock)
    build_sitemap()
    apply_base_path()
    version_assets()
    check_root_paths()
    add_root_robots()
    check_leftovers()
    check_duplicates(ichi, prac, mock)
    # 検査がすべて済んでから、トップの大きな CSS・JS を外部ファイルに出す（表示速度の改善）
    externalize_index(DIST)
    n_pages = len(list(DIST.rglob("*.html")))
    print(f"一問一答 {n_ichi}問 / 実践演習 {n_prac}問 / 過去問形式 {n_mock}問 → {DIST}（HTML {n_pages}ページ）")


if __name__ == "__main__":
    main()
