#!/usr/bin/env python3
"""日商簿記対策マスター ビルド

アンダーライティング対策マスター（subsites/underwriting）と同じ仕組みで、
登録販売者対策マスターの公開版を土台（base/）にし、data/*.csv と site.json から次を生成する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice, kakomon）と一覧ページ
- 過去問対策の入口（kakomon/）と分野別の過去問ページ（kakomon/<分野>/）
- サイト名・分野・説明文の差し替え済みの index.html / about.html など
- sitemap.xml / robots.txt / manifest.webmanifest

資格マスター（shikaku-master.jp）の /boki/ 配下に置く前提で、
サイト内の住所はすべて basePath（/boki）から始まる形に書き換える。

使い方:
  python3 tools/build.py                   # dist/ に出力（確認用）
  python3 tools/build.py --out site/boki   # 資格マスター本体の公開物に出力
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

import sys
# 資格マスター共通の部品（トップの CSS・JS を外部ファイルに出す。tools/subsite_assets.py）
sys.path.append(str(Path(__file__).resolve().parents[3] / "tools"))
from subsite_assets import externalize_index  # noqa: E402

from tables import audit_divisions as audit_table_divisions
from tables import build_problems as build_table_problems

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "base"
DATA = ROOT / "data"
DIST = ROOT / "dist"  # main() で --out に置き換える

CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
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
# トップの版表示（例「2027年版｜2027年度試験対応」）。毎年 site.json の editionYear を更新する
EDITION_LABEL = CFG.get("editionLabel", "{year}年版").replace("{year}", str(CFG.get("editionYear", date.today().year + 1)))
# 過去問形式の set 列は級（1=3級。2級を作るときは 2=2級 を足す）。学習画面の「年度」の代わりに表示する
GRADE_NAME = {1: "3級", 2: "2級"}
KAKO_LABEL = "過去問形式（{grade}）"
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "勘定科目や仕訳のルールを1つ知っていれば解ける問題",
              "標準": "複数の知識を組み合わせて仕訳・計算する問題",
              "応用": "資料を読んで計算・判断する問題（決算整理・複数の取引）"}
# 分野別の過去問ページの住所（/kakomon/<slug>/）
FIELD_SLUG = {f["id"]: f["slug"] for f in FIELDS}
# 以前の分野別ページの住所 → 新しい住所（転送用）
OLD_FIELD_SLUG: dict[str, str] = {}
# 級（1=3級。2級を作るときは site.json の分野に "grade": 2 を付ける）
FIELD_GRADE = {f["id"]: int(f.get("grade", 1)) for f in FIELDS}
GRADE_DIR = {1: "kakomon/", 2: "kakomon/2kyu/"}
G1 = [f for f in FIELD_ORDER if FIELD_GRADE[f] == 1]
OTHER_GRADES = [g for g in GRADE_NAME if g > 1]


def grade_fields(g: int) -> list[str]:
    return [f for f in FIELD_ORDER if FIELD_GRADE[f] == g]


def exam_g(g: int) -> str:
    """「日商簿記3級」のように級名まで書く。"""
    return f"{EXAM}{GRADE_NAME[g]}"


def grade_hub(g: int) -> str:
    return GRADE_DIR[g] + "index.html"


# 実践演習・一問一答の一覧も級ごとに分ける（3級は q/practice/ の直下）
PRAC_DIR = {1: "q/practice/", 2: "q/practice/2kyu/"}
ICHI_DIR = {1: "q/ichimon/", 2: "q/ichimon/2kyu/"}


def prac_index(g: int) -> str:
    return PRAC_DIR[g] + "index.html"


def ichi_index(g: int) -> str:
    return ICHI_DIR[g] + "index.html"


def no_grade(no: str) -> int:
    """実践演習の番号から級を求める（3級 1〜999、2級 1001〜1999）。"""
    n = int(no)
    return n // 1000 + 1


def prac_num(r: dict) -> int:
    """画面に出す実践演習の番号（2級は級の中での番号）。"""
    g = no_grade(r["no"])
    return int(r["no"]) - 1000 * (g - 1)


def anchor_g(base: str, g: int) -> str:
    """学習アプリの入口（#ichimondou・#orig・#past）。2級は -g2 を付けて級を選んだ状態で開く。"""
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
    # 2027年度の出題区分表で削除された紙の手形・小切手を、選択肢や仕訳に使っていないか
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        for r in rows:
            if any(w in r[f"opt{k}"] for k in "1234" for w in ("手形", "小切手")):
                errs.append(f"{kind} {r['no']} の選択肢に手形・小切手があります（2027年度の範囲外）")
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
    """一問一答・実践演習のページから、分野別の過去問ページと過去問対策の入口へつなぐ。"""
    p = rel(depth)
    fname = FIELD_NAME[field]
    g = FIELD_GRADE[field]
    ex = exam_g(g)
    hub = f'<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策（過去問形式の問題・勉強法）</a></li>' if g > 1 else ""
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(ex)}の過去問対策</h2>
<p>日本商工会議所は2級・3級の過去問を公開していません。このサイトでは、本番の出題区分に沿った<strong>過去問形式の問題</strong>を全問解説つきで無料公開しています。</p>
<ul>
<li><a href="{p}{field_path(field)}">{esc(ex)}の過去問（{esc(fname)}）</a></li>
<li><a href="{p}renshu/index.html">仕訳・金額・表の記入の入力練習（選択肢を見ずに入力して答え合わせ）</a></li>
{hub}<li><a href="{p}kakomon/index.html">{esc(exam_g(1))}の過去問対策（過去問形式の問題・勉強法）</a></li>
</ul>
</aside>"""


def level_badge(r: dict) -> str:
    lv = r.get("level", "")
    return f'<span class="uw-level uw-level--{LEVELS.index(lv)}" title="{esc(LEVEL_NOTE[lv])}">{esc(lv)}</span>' if lv in LEVELS else ""


def source_html(r: dict) -> str:
    return f'<section class="q-source" aria-label="根拠"><h2 class="q-h2">根拠</h2><p>{esc(r["source"])}</p></section>' if r.get("source") else ""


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
        list_label = "一問一答一覧" if g == 1 else f"{gname}の一問一答一覧"
        for i, r in enumerate(rows):
            depth = 4
            fname = FIELD_NAME[r["field"]]
            title = f"{ex} 一問一答「{short(r['statement'], 30)}」（{fname}）｜{BRAND}"
            desc = f"{ex}の一問一答（{fname}）。{short(r['statement'], 80)} ○か×かを答え、解説で根拠を確認できます。"
            prev = (ichi_path(rows[i - 1]), short(rows[i - 1]["statement"], 26)) if i > 0 else None
            nxt = (ichi_path(rows[i + 1]), short(rows[i + 1]["statement"], 26)) if i + 1 < len(rows) else None
            sims = [(prac_path(p), p["stem"]) for p in prac if p["field"] == r["field"]][:4]
            crumbs = [(list_label, ichi_index(g)), (short(r['statement'], 30), None)]
            body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("ichimon", g)}
<p class="q-meta-line">一問一答 · {'' if g == 1 else gname + ' · '}{esc(fname)}</p>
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
        if g == 1:
            title = fit_title(f"{ex} 一問一答 {len(rows)}問", "分野別・解説つき", BRAND)
            desc = (f"{ex}の過去問対策に使える一問一答{len(rows)}問を分野別に掲載。仕訳のルール・勘定科目・決算整理を○×で確認でき、"
                    "2027年度の出題区分表に沿った解説つきで無料で解けます。")
            intro = about_block()
        else:
            title = fit_title(f"{ex} 一問一答 {len(rows)}問", "分野別・解説つき", BRAND)
            desc = (f"{ex}の過去問対策に使える一問一答{len(rows)}問を{n_f}分野に分けて掲載。"
                    "仕訳のルール・勘定科目・決算整理を1文ずつ○×で確認できます。全問解説つき・無料。")
            intro = ""
        others = "".join(
            f'<li><a href="{rel(depth)}{ichi_index(o)}">{esc(exam_g(o))}の一問一答</a></li>' for o in GRADE_NAME if o != g)
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("ichimon", g)}
<h1 class="q-h1">{esc(ex)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、日商簿記検定の過去問や公式のサンプル問題ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("ichimondou", g)}">{'' if g == 1 else gname + 'の'}一問一答を学習アプリで解く ▶</a>
</div>
{intro}
{''.join(secs)}
{'<section class="q-block"><h2 class="q-h2">ほかの級の一問一答</h2><ul>' + others + '</ul></section>' if others else ''}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def about_block() -> str:
    a = CFG["seoAbout"]
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in a["facts"])
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(ans)}</dd>" for q, ans in a["faq"])
    return f"""<section class="q-block"><h2 class="q-h2">日商簿記検定3級とは</h2>
<p>{esc(a['overview'])}</p>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験の情報は日本商工会議所の公式サイト（<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">{OFFICIAL_URL}</a>）で最新のものを確認してください。</p>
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
<p class="q-meta-line">{mode_label} · {'' if FIELD_GRADE[r['field']] == 1 else GRADE_NAME[FIELD_GRADE[r['field']]] + ' · '}{esc(FIELD_NAME[r['field']])} · {level_badge(r)}</p>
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
{renshu_link(depth, r)}
{seq_nav(depth, prev, nxt)}
{similar(depth, sims)}
{kakomon_band(depth, r['field']) if mode != "kakomon" else ""}
</main>
"""
    return head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth)


def renshu_link(depth: int, r: dict) -> str:
    """仕訳・金額の問題から、同じ問題を入力形式で解く練習ページへつなぐ。"""
    c = r[f"opt{r['ans']}"]
    if c.startswith("（借）"):
        what = "勘定科目を選んで金額を入力する形"
    elif re.fullmatch(r"[\d,]+円", c):
        what = "選択肢を見ずに金額を入力する形"
    else:
        return ""
    rid = renshu_id(r)
    return (f'<p class="q-block">この問題は、{what}でも解けます。→ '
            f'<a href="{rel(depth)}renshu/index.html#{rid}">入力練習で解く</a></p>')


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
        list_label = "実践演習一覧" if g == 1 else f"{gname}の実践演習一覧"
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
        if g == 1:
            n_lv = {lv: sum(1 for r in rows if r["level"] == lv) for lv in LEVELS}
            title = fit_title(f"{ex} 実践演習 {len(rows)}問", "仕訳・計算の四肢択一・解説つき", BRAND)
            desc = fit_desc(f"{ex}の過去問対策に使える実践演習{len(rows)}問。仕訳・金額計算・勘定記入を四肢択一で解けます"
                            f"（基礎{n_lv['基礎']}問・標準{n_lv['標準']}問・応用{n_lv['応用']}問）。2027年度の出題区分表に対応・全問解説つき・無料。",
                            f"{ex}の過去問対策に使える実践演習{len(rows)}問。仕訳・金額計算・勘定記入を四肢択一で解けます。"
                            "2027年度の出題区分表に対応・全問解説つき・無料。")
        else:
            n_lv = {lv: sum(1 for r in rows if r["level"] == lv) for lv in LEVELS}
            title = fit_title(f"{ex} 実践演習 {len(rows)}問", "四肢択一・分野別・解説つき", BRAND)
            desc = (f"{ex}の過去問対策に使える実践演習{len(rows)}問を分野別に掲載。四肢択一で、"
                    f"基礎{n_lv['基礎']}問・標準{n_lv['標準']}問・応用{n_lv['応用']}問。全問解説つき・無料。")
        others = "".join(
            f'<li><a href="{rel(depth)}{prac_index(o)}">{esc(exam_g(o))}の実践演習</a></li>' for o in GRADE_NAME if o != g)
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("practice", g)}
<h1 class="q-h1">{esc(ex)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、日商簿記検定の過去問や公式のサンプル問題ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("orig", g)}">{'' if g == 1 else gname + 'の'}実践演習を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
{'<section class="q-block"><h2 class="q-h2">ほかの級の実践演習</h2><ul>' + others + '</ul></section>' if others else ''}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def kako_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (int(r["set"]), FIELD_ORDER.index(r["field"]), LEVELS.index(r["level"]), int(r["no"])))


def kako_path(r: dict) -> str:
    return f"{GRADE_DIR[int(r['set'])]}q{int(r['no']):03d}/index.html"


def field_path(fid: str) -> str:
    return f"{GRADE_DIR[FIELD_GRADE[fid]]}{FIELD_SLUG[fid]}/index.html"


# 分野ごとの要点（このサイトの問題で扱っている知識。数値・条文は解説と同じ根拠に基づく）
FIELD_POINTS = {
    "k01": [
        "資産・負債・純資産（資本）・収益・費用の5つに分ける。資産と費用は増えたら借方（左）、負債・純資産・収益は増えたら貸方（右）に記入する。",
        "取引は必ず借方と貸方に同じ金額で記録する（貸借平均の原理）。そのため、すべての勘定の借方合計と貸方合計は一致する。",
        "簿記上の取引は、資産・負債・純資産・収益・費用を増減させるもの。契約しただけ（注文を受けた・建物を借りる約束をした）では仕訳しない。盗難・火災による減少は取引になる。",
        "貸借対照表は一定時点の財政状態（資産＝負債＋純資産）、損益計算書は一定期間の経営成績（収益−費用＝当期純利益）を表す。",
    ],
    "k02": [
        "2027年度の出題区分表では紙の手形・小切手の規定が削除され、代金の受け払いは現金・普通預金・当座預金・電子記録債権などで出題される。",
        "帳簿残高と実際有高が合わないときは現金過不足勘定で調整し、決算まで原因がわからなければ雑損（不足）・雑益（過剰）に振り替える。",
        "普通預金・当座預金・定期預金は、口座ごとに「普通預金○○銀行」のような勘定を使って管理することがある（2027年度の区分表で普通預金を明記）。",
        "決算日に当座預金が貸方残高（当座借越）なら、当座借越勘定（または借入金勘定）に振り替え、翌期首に再振替する。",
        "小口現金は定額資金前渡法（インプレスト・システム）で管理し、支払報告を受けたら費用を計上して同額を補給する。",
    ],
    "k03": [
        "三分法：仕入れたときは仕入（費用）、売ったときは売上（収益）、期末の在庫は繰越商品（資産）で処理する。売上原価は「期首商品＋当期仕入−期末商品」。",
        "販売のつど売上原価勘定に振り替える方法（売上原価対立法）は、2027年度から3級の範囲。仕入時は商品勘定、販売時は売上と同時に商品から売上原価へ原価分を振り替える。",
        "仕入時の引取運賃などの付随費用は仕入原価に含める。売上時の発送費を当社が負担するときは発送費（費用）とする。",
        "返品は仕入・売上の取消しとして、もとの仕訳の逆仕訳をする。",
        "商品有高帳は先入先出法・移動平均法で払出単価を決める（総平均法は2級）。",
    ],
    "k04": [
        "商品代金の掛け取引は売掛金・買掛金。得意先・仕入先ごとの明細は売掛金元帳・買掛金元帳（補助簿）で管理する。",
        "クレジットカードやキャッシュレス決済による売上は、信販会社などに対する債権としてクレジット売掛金で処理し、決済手数料は支払手数料とする（2027年度の区分表でキャッシュレス決済を含むと明記）。",
        "電子記録債権・電子記録債務は、売掛金・買掛金を電子記録したときに振り替える。2027年度の区分表では紙の手形の規定がすべて削除された。",
        "前期以前に貸倒れ処理した債権を回収したときは、償却債権取立益（収益）とする。",
        "貸倒れは、当期発生の債権なら全額貸倒損失、前期以前の債権なら貸倒引当金を取り崩し、不足分を貸倒損失とする。",
    ],
    "k05": [
        "商品以外の物（備品・土地など）の代金の未収・未払は未収入金・未払金。商品代金の掛けとは区別する。",
        "商品の注文時に受け払いした手付金は前払金・前受金。商品の受け渡し時に仕入・売上の代金に充てる。",
        "従業員の立替は立替金、給料から差し引いた所得税・社会保険料は預り金（所得税預り金・社会保険料預り金）とする。",
        "内容や金額が未確定の支出・収入は仮払金・仮受金で処理し、確定したら正しい勘定に振り替える。",
        "他店などが発行した商品券を受け取ったときは受取商品券、建物の賃借時に差し入れた敷金は差入保証金（資産）とする。",
    ],
    "k06": [
        "有形固定資産の取得原価には、購入代価のほか、仲介手数料・登記料・据付費・引取運賃などの付随費用を含める。",
        "土地は減価償却しない。建物・備品・車両運搬具は、決算で減価償却費を計上し、減価償却累計額（間接法）を貸方に記入する。",
        "定額法の減価償却費＝（取得原価−残存価額）÷耐用年数。期中に取得・売却したときは月割で計算する。記帳は間接法（減価償却累計額）。",
        "定率法は2027年度から3級の範囲（簡易な出題）。減価償却費＝（取得原価−減価償却累計額）×償却率。",
        "売却時は帳簿価額（取得原価−減価償却累計額）と売却価額の差額を固定資産売却益・売却損とする。除却・廃棄も2027年度から3級の範囲。",
    ],
    "k07": [
        "株式会社の設立・増資で株式を発行したときは、3級では払込金額の全額を資本金とする。",
        "決算で当期純利益は損益勘定から繰越利益剰余金に振り替える（当期純損失は逆）。",
        "剰余金の配当は株主総会の決議で繰越利益剰余金を減らし、未払配当金と利益準備金を計上する。利益準備金は会社法の規定で配当額の10分の1を積み立てる（資本準備金と合わせて資本金の4分の1まで）。",
        "法人税・住民税・事業税は、中間納付を仮払法人税等、決算で法人税等を計上して差額を未払法人税等とする。",
        "消費税は税抜方式で、仕入時に仮払消費税、売上時に仮受消費税とし、決算で相殺して差額を未払消費税とする。固定資産税・印紙税は租税公課（費用）。",
    ],
    "k08": [
        "受取手数料・受取家賃・受取地代・受取利息は収益、給料・法定福利費・広告宣伝費・旅費交通費・通信費・消耗品費・水道光熱費・支払家賃・支払地代・支払利息は費用。",
        "社会保険料の会社負担分は法定福利費、従業員負担分は給料から差し引いて社会保険料預り金とする。",
        "2027年度の区分表では、3級の不動産の賃借は従来どおり支払家賃・支払地代で処理する（短期・少額のリースに当たると想定。2級以上は支払リース料）。",
        "郵便切手・収入印紙は購入時に通信費・租税公課とし、決算で未使用分を貯蔵品に振り替える。",
    ],
    "k09": [
        "主要簿は仕訳帳と総勘定元帳。現金出納帳・当座預金出納帳・仕入帳・売上帳・商品有高帳・売掛金元帳・買掛金元帳・固定資産台帳などは補助簿。",
        "3伝票制では、入金取引は入金伝票、出金取引は出金伝票、それ以外は振替伝票に記入する。一部が現金の取引は、取引を分けるか、全額を掛けとして起票する方法がある。",
        "伝票は仕訳日計表に集計し、総勘定元帳に合計転記する。",
        "試算表は総勘定元帳の記入の正しさを確かめる表。合計試算表・残高試算表・合計残高試算表がある。貸借が一致しても、仕訳の勘定科目の誤りや二重記入は見つけられない。",
    ],
    "k10": [
        "3級の決算整理：当座借越の振替、売上原価の計算（しーくり・くりしー）、貸倒引当金の設定（差額補充法）、減価償却、貯蔵品の棚卸、費用・収益の前払い・前受け・未収・未払い、現金過不足の整理、消費税・法人税等。",
        "前払費用・前受収益・未払費用・未収収益（経過勘定）は、翌期首に再振替仕訳をする。",
        "精算表（8桁）は残高試算表・修正記入・損益計算書・貸借対照表の各欄からなる。当期純利益は損益計算書欄では借方、貸借対照表欄では貸方に記入する。",
        "収益・費用は損益勘定に振り替え、損益勘定の差額（当期純利益）を繰越利益剰余金に振り替える。帳簿は英米式決算法で締め切る。",
        "3級の損益計算書・貸借対照表は勘定式。売上は「売上高」、繰越商品は「商品」、貸倒引当金・減価償却累計額は資産から控除する形で表示する。",
    ],
    "k11": [
        "棚卸減耗損＝（帳簿数量−実地数量）×原価、商品評価損＝実地数量×（原価−正味売却価額）。貸借対照表の商品は実地数量×正味売却価額（低いほう）。",
        "収益は、履行義務を一時点で充足する（商品の引渡し）か、一定の期間にわたり充足する（保守・研修など）かで計上時期を判断する。",
        "引渡し前に受け取った対価は契約負債（前受金）。履行したが請求できない対価は契約資産、請求できる対価は売掛金。",
        "売上割戻の見込額は変動対価として売上に含めず返金負債とする。サービスの原価は提供まで仕掛品とし、収益の計上にあわせて役務原価に振り替える。",
        "仕入割戻は仕入の減少。商品有高帳の総平均法は2級から。",
    ],
    "k12": [
        "電子記録債権の譲渡・割引は2級。割引の差額は電子記録債権売却損。固定資産の売却などで生じたものは営業外電子記録債権・債務（2027年度の区分表で明記）。",
        "紙の手形・小切手の規定は2027年度の区分表で削除された（不渡手形・手形の裏書・割引などは出題されない）。",
        "ファクタリング（売掛債権の譲渡）は2級（※簡易な出題）。差額は売掛債権売却損。2社間では、得意先から入金された代金をファクタリング会社に渡すまで預り金とする。",
        "貸倒引当金は個別評価（※）と一括評価。営業債権の繰入額は販売費及び一般管理費、営業外債権の繰入額は営業外費用。",
        "債務の保証は、保証債務見返と保証債務の対照勘定で備忘記録する。",
    ],
    "k13": [
        "売買目的有価証券は時価法（有価証券評価損益）。購入手数料は取得原価に含める。分記法も2級の範囲。",
        "利払日の間に公社債を売買したときは、端数利息を有価証券利息で精算する（買い手は借方、売り手は貸方）。",
        "満期保有目的債券は償却原価法（2級は定額法）。増額分は有価証券利息。子会社株式・関連会社株式は取得原価。",
        "その他有価証券は全部純資産直入法（その他有価証券評価差額金）で、翌期首に洗い替える。税効果を適用するときは税率分を繰延税金資産・負債とする。",
    ],
    "k14": [
        "2027年度の区分表では、借手のリースは使用権資産・リース負債を計上する（ファイナンス・オペレーティングの区分なし）。利子込み法と利子抜き法（利息は定額法）の両方が2級の範囲。",
        "短期リース・少額リースは賃貸借処理が認められ、2級以上では支払リース料を使う（不動産の賃借も同じ。支払家賃・支払地代は3級）。リースの識別の判断は1級。",
        "圧縮記帳は直接控除方式（固定資産圧縮損）。建設中の支払いは建設仮勘定。生産高比例法、割賦購入（利息は定額法）も2級。",
        "ソフトウェア（自社利用）・のれんは直接法で償却。改良は資本的支出、修繕は修繕費。焼失した資産は保険金の確定まで未決算。",
    ],
    "k15": [
        "賞与・修繕・商品保証・退職給付（※）の各引当金は、繰入で費用を計上し、支出時に取り崩す。超える部分は費用、不要になった残高は戻入。",
        "税効果会計（※）：損金不算入の引当金・減価償却の超過額は繰延税金資産と法人税等調整額（貸方）。その他有価証券の評価差額は評価差額金と相殺する。",
        "外貨建取引（※）：取引日の相場で記録し、決算で売掛金・買掛金などの貨幣項目を決算日の相場に換算し直す（前払金・前受金は換算しない）。差額は為替差損益。",
        "取引と同時に為替予約を結んだ振当処理では予約相場で記録し、2級では為替予約差額の期間配分はしない。",
    ],
    "k16": [
        "株式の払込金額のうち2分の1までは資本準備金にできる（会社法第445条）。設立時の発行費用は創立費、増資時は株式交付費。",
        "配当の際は、配当額の10分の1を、資本準備金と利益準備金の合計が資本金の4分の1に達するまで積み立てる（財源が繰越利益剰余金なら利益準備金、その他資本剰余金なら資本準備金）。",
        "任意積立金（別途積立金など）、株主資本の計数の変動（※）、合併（※）も2級。合併で対価が受入純資産を上回ればのれん、下回れば負ののれん発生益。",
        "株主資本等変動計算書（※）は、2級では株主資本とその他有価証券評価差額金の増減事由に限る。",
    ],
    "k17": [
        "本支店会計：本店は支店勘定、支店は本店勘定で取引を記録し、合併財務諸表の作成時に相殺する（2級は内部利益なし）。本店集中計算制度では支店間取引も本店経由で記録する。",
        "連結の資本連結：子会社株式と子会社の資本を相殺し、差額をのれん、親会社以外の持分を非支配株主持分（純資産）とする。",
        "子会社の当期純利益のうち非支配株主の持分は、非支配株主に帰属する当期純利益として振り替える。子会社の配当は受取配当金と非支配株主持分で消去する。",
        "連結会社間の取引高・債権債務・貸倒引当金を消去し、未実現利益（2級は棚卸資産・土地）を消去する。アップストリームでは非支配株主にも負担させる。",
    ],
    "k18": [
        "報告式の損益計算書：売上総利益→営業利益→経常利益（営業外収益・費用）→税引前当期純利益（特別利益・損失）→当期純利益（法人税等・法人税等調整額）。",
        "固定資産売却損益・除却損は特別損益、支払利息・有価証券評価損益は営業外損益。営業債権の貸倒引当金繰入は販売費及び一般管理費。",
        "1年基準：長期前払費用・投資有価証券・長期貸付金は固定資産。満期まで1年以内の満期保有目的債券は流動資産の有価証券。",
        "月次決算では、年額で見積もった減価償却費・引当金繰入を毎月計上する。キャッシュ・フロー計算書は1級の範囲。",
    ],
    "k19": [
        "原価は材料費・労務費・経費に分かれ、製品との関係で直接費（仕掛品に賦課）と間接費（製造間接費として配賦）に分ける。",
        "材料の購入原価は購入代価＋材料副費（予定配賦も可）。予定価格・予定賃率で消費額を計算したときの差額は材料消費価格差異・賃率差異（予定＜実際なら不利差異）。",
        "直接工の直接作業時間は直接労務費、間接作業・手待時間は間接労務費。賃金消費額＝当月支払−前月未払＋当月未払。外注加工賃は直接経費。",
        "工場会計の独立（※）では、本社と工場の取引を本社勘定・工場勘定で記録する。",
    ],
    "k20": [
        "製造間接費の予定配賦率＝年間予算÷年間基準操業度。予定配賦額と実際発生額の差が配賦差異（配賦不足は不利差異）。年度末は売上原価加減法で処理する。",
        "公式法変動予算：予算差異＝予算許容額（固定費＋変動費率×実際操業度）−実際発生額、操業度差異＝固定費率×（実際操業度−基準操業度）。",
        "部門別計算：部門個別費は賦課、部門共通費は配賦。補助部門費は直接配賦法・相互配賦法（簡便法）で製造部門に配賦する。",
        "個別原価計算：製造指図書ごとに原価を集計し、完成で製品、引渡しで売上原価に振り替える。補修指図書の原価は仕損費として指図書に賦課する。",
    ],
    "k21": [
        "始点投入の材料費は数量で、加工費は換算量（数量×加工進捗度）で完成品と月末仕掛品に按分する。",
        "平均法は月初分と当月分を合わせた平均単価、先入先出法は当月投入分の単価で月末仕掛品を計算する（当月投入換算量＝完成品−月初換算量＋月末換算量）。",
        "正常減損・仕損は度外視法（2級）。始点発生なら完成品と月末仕掛品の両方、終点発生なら完成品だけに負担させる。",
        "等級別は積数（数量×等価係数）で按分、組別は組間接費だけを配賦、工程別（累加法）は前工程費を次工程の始点投入として数量で按分する。",
    ],
    "k22": [
        "直接材料費差異：価格差異＝（標準価格−実際価格）×実際消費量、数量差異＝標準価格×（標準消費量−実際消費量）。直接労務費も賃率差異・作業時間差異に分ける。",
        "製造間接費差異は予算差異・能率差異・操業度差異に分析する。記帳はパーシャル・プラン（仕掛品で差異）とシングル・プラン（各費目の勘定で差異）。",
        "CVP分析：損益分岐点売上高＝固定費÷貢献利益率。目標利益の販売量＝（固定費＋目標利益）÷1個あたり貢献利益。安全余裕率＝（売上高−損益分岐点売上高）÷売上高。",
        "高低点法で変動費率と固定費を分ける。直接原価計算は固定製造原価を期間原価とし、全部原価計算との営業利益の差は在庫の固定製造原価（固定費調整）。",
    ],
}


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
            crumbs = [("過去問対策", "kakomon/index.html")]
            if g > 1:
                crumbs.append((f"{GRADE_NAME[g]}の過去問", grade_hub(g)))
            crumbs += [(f"{fname}の過去問", field_path(fid)), (f"問{r['no']}", None)]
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
        desc = fit_desc(f"{ex}の過去問（{fname}）の対策。2級・3級の過去問は公開されていないため、"
                        f"2027年度の出題区分表に沿ったオリジナル問題{len(rows)}問を正答・解説つきで掲載し、要点もまとめています。",
                        f"{ex}の過去問（{fname}）の対策。2027年度の出題区分表に沿ったオリジナル問題{len(rows)}問を"
                        "正答・解説つきで掲載し、要点もまとめています。")
        points = "".join(f"<li>{esc(t)}</li>" for t in FIELD_POINTS[fid])
        others = "".join(f'<li><a href="{p}{field_path(o)}">{esc(exam_g(g))}の過去問（{esc(FIELD_NAME[o])}）</a></li>'
                         for o in grade_fields(g) if o != fid)
        crumbs = [("過去問対策", "kakomon/index.html")]
        if g > 1:
            crumbs.append((f"{GRADE_NAME[g]}の過去問", grade_hub(g)))
        crumbs.append((f"{fname}の過去問", None))
        more = f"""<li><a href="{p}{prac_index(g)}#{fid}">実践演習（{esc(fname)}・{n_p}問）</a></li>
<li><a href="{p}{ichi_index(g)}#{fid}">一問一答（{esc(fname)}・{n_i}問）</a></li>"""
        if g == 1:
            hub_link = f'<a href="{p}kakomon/index.html">{esc(ex)}の過去問対策（全分野・勉強法・よくある質問）</a>'
        else:
            more += f'\n<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問（全{sum(1 for r in mock if int(r["set"]) == g)}問・区分別の一覧）</a></li>'
            hub_link = f'<a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策</a> ・ <a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（全級）</a>'
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問（{esc(fname)}）</h1>
<p>{esc(ex)}の過去問は、日本商工会議所が公開していません。このページでは「{esc(fname)}」の分野について、本番の出題区分に沿って作った<strong>過去問形式の問題</strong>と、押さえておきたい要点をまとめています。問題は編集部が作成したオリジナル問題で、2027年度から適用される出題区分表に対応しています。</p>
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
<h2 id="k-oth" class="q-h2">{'' if g == 1 else GRADE_NAME[g] + 'の'}ほかの分野の過去問</h2>
<ul>{others}</ul>
<p>{hub_link}</p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 過去問対策の入口（「過去問」で検索する人向け）
# 公式情報を確認した日（試験の概要・出題区分表・過去問の公開状況）。確認し直したら更新する
CHECKED = "2026年12月23日"
OFFICIAL_KAKO_1Q = "https://www.kentei.ne.jp/bookkeeping/class1/1qkako"
OFFICIAL_SAMPLE = "https://www.kentei.ne.jp/bookkeeping/sample"
OFFICIAL_KUBUN = "https://www.kentei.ne.jp/bookkeeping/exam-list"
OFFICIAL_DATA = "https://www.kentei.ne.jp/bookkeeping/candidate-data"
KAKOMON_FAQ = [
    ("日商簿記3級の過去問はどこで手に入りますか？",
     "日本商工会議所は、2級・3級の試験問題を公式サイトに掲載しないと案内しています（1級は第158回以降を公開）。"
     "公式サイトで手に入るのは、2級・3級の大問ごとのサンプル問題（問題・答案用紙）です。"
     "そのため、このサイトでは過去問の代わりに使える過去問形式のオリジナル問題を用意しています。"),
    ("過去問のPDFはありますか？",
     "2級・3級の過去問のPDFは公式には公開されていません。公式サイトにある3級のサンプル問題のPDFは、著作権が日本商工会議所に帰属し、無断転載・無断営利利用が禁止されています。"
     "出所のわからない問題は2027年度の出題区分表に合っているか確認できないため、注意してください。"),
    ("2027年度から試験の範囲は変わりますか？",
     "変わります。2027年4月1日以降の試験（統一試験・団体試験・ネット試験）には、2026年7月31日に確定した新しい出題区分表が適用されます。"
     "紙の手形・小切手の廃止に伴い手形関連の論点が削除され、3級には「販売のつど売上原価勘定に振り替える方法」「有形固定資産の除却・廃棄」「定率法（簡易な出題）」が2級から移りました。"
     "2027年3月31日までの試験は、これまでの区分表（2022年度版）が適用されます。"),
    ("このサイトの過去問形式の問題は、本番と同じ問題ですか？",
     "いいえ。掲載している問題はすべて編集部が作成したオリジナル問題で、本番の試験問題や公式のサンプル問題を再現したものではありません。"
     "出題区分表と企業会計の一般的な考え方をもとに作成し、全問に解説と根拠を付けています。"),
    ("本番はどのような形式ですか？",
     "3級は商業簿記の大問3題以内・60分で、70%以上で合格です（公式サイト）。公式のサンプル問題では、第1問が仕訳（勘定科目を選択肢から記号で選び、金額を記入）、"
     "第2問が勘定記入や固定資産台帳などの個別の問題、第3問が決算（貸借対照表・損益計算書の作成など）です。配点は一般に第1問45点・第2問20点・第3問35点とされますが、"
     "日本商工会議所の公式サイトでは大問ごとの配点を確認できませんでした。"),
    ("このサイトの問題は本番の形式とどう違いますか？",
     "本番と同じ形式ではありません。公式のサンプル問題の答案用紙は、勘定科目を記号で選び、金額を書く形式で、第2問・第3問では表や勘定を埋めます。このサイトの問題は本番の出題範囲に沿った四肢択一です。"
     "仕訳の問題は「正しい仕訳を4つの中から選ぶ」形にし、決算の問題は資料を短くして決算整理後の金額などを1つの論点ずつ問う形にしています。"
     "表の記入は、入力練習ページの「表の記入」（勘定記入・補助簿・固定資産台帳・語句の選択・精算表・財務諸表など）で空欄を埋める練習ができます。表の形は本番の答案用紙と同じではないため、公式のサンプル問題でも練習してください。"
     "選択肢の仕訳はすべて借方と貸方の金額が一致するように作っているため、金額だけでなく勘定科目と借方・貸方の向きまで確かめる練習になります。"),
    ("ネット試験と統一試験で難しさは違いますか？",
     "日本商工会議所は、統一試験・団体試験・ネット試験の3方式で出題範囲や問題の難易度は同じとしています。合格率は方式や回によって違うため、最新の受験者データを公式サイトで確認してください。"),
]


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    ex = exam_g(1)
    mock1 = [r for r in mock if int(r["set"]) == 1]
    n_m = len(mock1)
    n_i1 = sum(1 for r in ichi if FIELD_GRADE[r["field"]] == 1)
    n_p1 = sum(1 for r in prac if FIELD_GRADE[r["field"]] == 1)
    title = fit_title(f"{ex} 過去問", f"公開状況と過去問形式{n_m}問（2027年度対応・無料）", BRAND)
    desc = (f"{ex}の過去問は日本商工会議所が公開していません。代わりに使える過去問形式{n_m}問・"
            f"実践演習{n_p1}問・一問一答{n_i1}問を、2027年度の出題区分表に合わせて全問解説つきで無料公開。")
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])
    rows = sorted(mock1, key=lambda r: int(r["no"]))
    field_secs = []
    for fid in G1:
        items = [r for r in rows if r["field"] == fid]
        if not items:
            continue
        field_secs.append(f"""<section class="q-block" id="{FIELD_SLUG[fid]}">
<h3 class="q-h2"><a href="{p}{field_path(fid)}">{esc(FIELD_NAME[fid])}の過去問（{len(items)}問）</a></h3>
<ul class="q-similar-list">{kako_items(depth, items)}</ul>
</section>""")
    field_links = "".join(f'<li><a href="{p}{field_path(f)}">{esc(ex)}の過去問（{esc(FIELD_NAME[f])}）</a></li>' for f in G1)
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in KAKOMON_FAQ)
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in KAKOMON_FAQ]}
    ld_items = [(f"{ex}の過去問（{FIELD_NAME[f]}）", field_path(f)) for f in G1]
    ld_items += [(f"{exam_g(g)}の過去問", grade_hub(g)) for g in OTHER_GRADES]
    item_ld = {"@type": "ItemList", "name": f"{ex}の過去問（分野別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name,
         "url": f"{ORIGIN}/{u}".replace("/index.html", "/")} for i, (name, u) in enumerate(ld_items)]}
    t = date.today()
    level_list = "".join(f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（過去問形式{sum(1 for r in mock1 if r['level'] == lv)}問）</li>" for lv in LEVELS)
    n_je = sum(1 for r in mock1 if r[f"opt{r['ans']}"].startswith("（借）"))
    n_num = sum(1 for r in mock1 if re.match(r"^[\d,]+円", r[f"opt{r['ans']}"]))
    n_oth = n_m - n_je - n_num
    n_k910 = sum(1 for r in mock1 if r["field"] in ("k09", "k10"))
    grade_links = "".join(
        f'<li><a href="{p}{grade_hub(g)}">{esc(exam_g(g))}の過去問（過去問形式{sum(1 for r in mock if int(r["set"]) == g)}問・{len(grade_fields(g))}分野）</a>：'
        f'<a href="{p}{ichi_index(g)}">一問一答{sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)}問</a>・'
        f'<a href="{p}{prac_index(g)}">実践演習{sum(1 for r in prac if FIELD_GRADE[r["field"]] == g)}問</a>もあります。</li>' for g in OTHER_GRADES)
    mix_rows = "".join(
        f'<tr><th><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th><td>{sum(1 for r in mock1 if r["field"] == f)}問</td>'
        f'<td>{sum(1 for r in prac if r["field"] == f)}問</td><td>{sum(1 for r in ichi if r["field"] == f)}問</td></tr>' for f in G1)
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon")}
<h1 class="q-h1">{esc(ex)}の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">結論：3級の過去問は公開されていません</h2>
<p>日本商工会議所は、<strong>2級・3級の試験問題を公式サイトに掲載していません</strong>（公式サイト「1級過去問題」のページに「2級・3級につきましては、掲載いたしません」と明記。{CHECKED}確認）。公開されているのは、1級の第158回以降の問題と、2級・3級の<strong>大問ごとのサンプル問題</strong>です。</p>
<p>そのため、このサイトでは過去問の代わりに使える<strong>過去問形式の問題{n_m}問</strong>（うち仕訳の問題{n_je}問）と、実践演習{n_p1}問・一問一答{n_i1}問を、全問解説つきで無料公開しています。問題はすべて編集部が作成したオリジナル問題で、<strong>2027年4月から適用される出題区分表</strong>に合わせています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past">過去問形式の問題を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#k-list">問題の一覧を見る</a>
</div>
{paid_mock_hint(PAID_GRADE)}
</section>

<section class="q-block" aria-labelledby="k-grade">
<h2 id="k-grade" class="q-h2">級別の過去問（3級・2級）</h2>
<ul>
<li><a href="#k-list">{esc(ex)}の過去問（過去問形式{n_m}問・10分野）</a>：<a href="{p}{ichi_index(1)}">一問一答{n_i1}問</a>・<a href="{p}{prac_index(1)}">実践演習{n_p1}問</a>もあります。</li>
{grade_links}
</ul>
</section>

<section class="q-block" aria-labelledby="k-daimon">
<h2 id="k-daimon" class="q-h2">本番の大問構成と、このサイトの問題の対応</h2>
<p>3級は商業簿記の大問3題以内・60分・70%以上で合格です（公式サイト）。公式のサンプル問題の構成は次のとおりです。配点は一般に第1問45点・第2問20点・第3問35点とされますが、日本商工会議所の公式サイトでは大問ごとの配点は確認できませんでした（{CHECKED}確認）。</p>
<table class="uw-mix"><thead><tr><th>大問</th><th>内容</th><th>配点（一般的な説明）</th></tr></thead><tbody>
<tr><th>第1問</th><td>仕訳（15問程度。勘定科目を記号で選び、金額を記入）</td><td>45点</td></tr>
<tr><th>第2問</th><td>勘定記入・補助簿・固定資産台帳・語句の穴埋めなど（表や勘定の記入）</td><td>20点</td></tr>
<tr><th>第3問</th><td>決算整理と財務諸表（貸借対照表・損益計算書）または精算表の作成</td><td>35点</td></tr>
</tbody></table>
<p>このサイトの過去問形式の問題は、<strong>本番の出題範囲に沿った択一式（四肢択一）の問題</strong>で、本番と同じ形式ではありません。主に<strong>第1問（仕訳）</strong>と、第2問・第3問で問われる<strong>各論点の理解の確認</strong>に対応しています。{n_m}問の内訳は、仕訳を選ぶ問題{n_je}問、金額を計算して選ぶ問題{n_num}問（決算整理後の金額・売上原価・減価償却費・当期純利益など）、勘定科目や帳簿・処理方法の知識を問う問題{n_oth}問です。帳簿・伝票・試算表と決算整理・精算表・財務諸表の分野だけで{n_k910}問あります。</p>
<p>第2問・第3問のように表や勘定を埋める記入は、四肢択一では練習できないため、入力練習ページに<a href="{p}renshu/index.html#t"><strong>表の記入</strong></a>を用意しています（第2問型{n_tab(1, '第2問型')}問：勘定記入・補助簿・固定資産台帳・商品有高帳・語句の選択、第3問型{n_tab(1, '第3問型')}問：精算表・財務諸表）。空欄に金額や勘定科目を入れると、空欄ごとの正誤と表全体の得点が出て、各空欄の計算の流れを解説で確かめられます。表の形は編集部が作成したもので本番の答案用紙と同じではないため、仕上げに公式のサンプル問題（答案用紙つき）も解いてください。仕訳と金額計算は、選択肢を見ずに勘定科目を選んで金額を入力する<a href="{p}renshu/index.html">仕訳・金額の入力練習</a>で練習できます。</p>
</section>

<section class="q-block" aria-labelledby="k-kaitei">
<h2 id="k-kaitei" class="q-h2">2027年度からの出題範囲の改定（3級に関係する主な点）</h2>
<p>日本商工会議所は2026年7月31日に、2027年度（2027年4月1日〜2028年3月31日）の試験に適用する出題区分表を確定しました。統一試験・団体試験・ネット試験のすべてが対象です。</p>
<ul>
<li><strong>紙の手形・小切手の廃止</strong>：手形に関する規定（受取手形・支払手形・手形の裏書・割引など）が削除されました。代金の決済は普通預金・当座預金・電子記録債権などで出題されます。区分表には普通預金が明記されました。</li>
<li><strong>2級から3級に移った論点</strong>：販売のつど売上原価勘定に振り替える方法（売上原価対立法）、有形固定資産の除却・廃棄、定率法による減価償却（償却率を示した簡易な出題に限る）。</li>
<li><strong>クレジット売掛金</strong>：キャッシュレス決済による売上も含むことが明記されました。</li>
<li><strong>家賃・地代</strong>：3級では従来どおり支払家賃・支払地代で出題されます（2級以上は新しいリース会計基準により支払リース料に統一）。</li>
</ul>
<p class="site-page-note">2027年3月31日までの試験には、これまでの出題区分表（2022年度版）が適用されます。それまでに受験する人は、手形・小切手の論点も含めて学習してください。出典：<a href="{OFFICIAL_KUBUN}" target="_blank" rel="noopener">日本商工会議所「出題区分表」</a>（{CHECKED}確認）</p>
</section>

<section class="q-block" aria-labelledby="k-mix">
<h2 id="k-mix" class="q-h2">問題の構成（分野別・水準別）</h2>
<p>3級の出題範囲を、出題区分表の項目をもとに編集部が10の分野に分けています（区分表の項目そのものではありません）。各分野の過去問形式の問題は、次の3つの水準を組み合わせています。</p>
<ul>{level_list}</ul>
<table class="uw-mix"><thead><tr><th>分野</th><th>過去問<br>形式</th><th>実践<br>演習</th><th>一問<br>一答</th></tr></thead><tbody>{mix_rows}</tbody></table>
<style>.uw-mix{{width:100%;border-collapse:collapse;font-size:.88em}}.uw-mix th,.uw-mix td{{padding:.35em .3em;border-bottom:1px solid #e5e5e5;text-align:right}}.uw-mix tbody th,.uw-mix thead th:first-child{{text-align:left;font-weight:500}}</style>
</section>

<section class="q-block" aria-labelledby="k-field">
<h2 id="k-field" class="q-h2">分野別の過去問（要点まとめつき）</h2>
<p>分野ごとに、要点のまとめと過去問形式の問題・解説を1ページにまとめています。</p>
<ul>{field_links}</ul>
</section>

<section aria-labelledby="k-list" id="k-list">
<h2 class="q-h2" id="k-list-h">過去問形式の問題 一覧（全{n_m}問）</h2>
{''.join(field_secs)}
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">日商簿記3級の試験の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<style>.seo-info-table th{{white-space:nowrap;vertical-align:top;padding-right:.8em}}</style>
<p class="site-page-note">試験日程・受験料・出題範囲は変わることがあります。受験前に<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">日本商工会議所の公式サイト</a>で必ず確認してください。合格率は<a href="{OFFICIAL_DATA}" target="_blank" rel="noopener">公式の受験者データ</a>と、資格マスターの<a href="https://shikaku-master.jp/series/nissho-boki.html">日商簿記検定とは（受験料・合格率の一覧）</a>にまとめています。</p>
</section>

<section class="q-block" aria-labelledby="k-official">
<h2 id="k-official" class="q-h2">公式に公開されている問題の使い方</h2>
<ul>
<li><a href="{OFFICIAL_SAMPLE}" target="_blank" rel="noopener">サンプル問題（2級・3級）</a>：大問ごとに問題と答案用紙が公開されています。本番の答案用紙の形（記号で選ぶ欄・金額を書く欄）を確かめるのに使えます。著作権は日本商工会議所にあり、このサイトには転載していません。</li>
<li><a href="{OFFICIAL_KAKO_1Q}" target="_blank" rel="noopener">1級過去問題（第158回〜）</a>：1級だけは試験問題が公開されています。無断転載・営利目的の使用は禁止されているため、このサイトには載せていません。</li>
</ul>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問がない3級の勉強法</h2>
<ol>
<li><strong>勘定科目の5つの区分と、増減の記入場所を覚える</strong>：資産・費用は増えたら借方、負債・純資産・収益は増えたら貸方。すべての仕訳の土台です。→ <a href="{p}{ichi_index(1)}">一問一答（{n_i1}問）</a></li>
<li><strong>仕訳を分野ごとに練習する</strong>：本番の第1問は仕訳です。実践演習で、取引を読んで正しい仕訳を選ぶ練習をします。紙に借方・貸方を書いてから選択肢を見ると、本番の記述式の練習になります。→ <a href="{p}{prac_index(1)}">実践演習（{n_p1}問）</a></li>
<li><strong>決算整理を1つずつ固める</strong>：第3問（決算）は、売上原価・貸倒引当金・減価償却・経過勘定などの決算整理の積み重ねです。過去問形式の問題で論点ごとに確認します。→ <a href="#k-list">過去問形式（{n_m}問）</a></li>
<li><strong>公式のサンプル問題で答案用紙の形に慣れる</strong>：最後に、公式サイトのサンプル問題を時間を計って解き、60分の時間配分を確かめます。</li>
<li><strong>間違えた問題を解き直す</strong>：学習アプリの「復習」では、間違えた問題だけを解き直せます。記録はお使いのブラウザ内にのみ保存されます。</li>
</ol>
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(ex)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">このサイトの問題について</h2>
<p>掲載している問題は、商工会議所簿記検定試験出題区分表（2027年度適用）と改定項目の説明書、企業会計原則、会社法などの公開情報をもとに編集部が作成したオリジナル問題です。本番の試験問題や公式のサンプル問題を再現したものではありません。詳しくは<a href="{p}about.html">このサイトについて</a>をご覧ください。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld, item_ld]) + with_related(body, depth) + foot(depth))


# ---------------------------------------------------------------- 2級の過去問の入口
KAKOMON_FAQ_2 = [
    ("日商簿記2級の過去問はどこで手に入りますか？",
     "日本商工会議所は、2級・3級の試験問題を公式サイトに掲載しないと案内しています（1級は第158回以降を公開）。"
     "公式サイトで手に入るのは、2級の大問ごとのサンプル問題（問題・答案用紙）です。このサイトでは、過去問の代わりに使える2級の過去問形式のオリジナル問題を用意しています。"),
    ("2027年度から2級の範囲はどう変わりますか？",
     "2027年4月1日以降の試験には新しい出題区分表が適用されます。2級に関係する主な点は、紙の手形・小切手の規定の削除、売掛債権の譲渡（ファクタリング）の明確化、"
     "営業外電子記録債権・債務の明記、新しいリース会計基準による使用権資産・リース負債の計上と短期・少額リースの取扱いの新設、不動産の賃借を賃貸借処理する場合の支払リース料への統一です。"
     "また、販売のつど売上原価勘定に振り替える方法・固定資産の除却・定率法は3級に移りました（2級でも引き続き使います）。工業簿記・原価計算の区分表は変更ありません。"),
    ("本番はどのような形式ですか？",
     "2級は商業簿記と工業簿記の大問5題以内・90分で、70%以上で合格です（公式サイト）。公式のサンプル問題では、第1問が仕訳、第2問が商業簿記の個別論点、第3問が決算（財務諸表の作成など）、"
     "第4問が工業簿記の仕訳と原価計算、第5問が原価計算（標準原価計算・直接原価計算・CVP分析など）です。配点は一般に各20点とされますが、日本商工会議所の公式サイトでは大問ごとの配点を確認できませんでした。"),
    ("このサイトの問題は本番と同じ形式ですか？",
     "本番と同じ形式ではありません。このサイトの問題は本番の出題範囲に沿った四肢択一で、主に第1問・第4問(1)の仕訳と、各論点の理解・計算の確認に対応しています。"
     "第2問〜第5問のような表の記入は、入力練習ページの「表の記入」（株主資本等変動計算書・連結・財務諸表・本支店会計・原価計算表・差異分析・直接原価計算の損益計算書）で空欄を埋める練習ができます。"
     "表の形は本番の答案用紙と同じではないため、公式のサンプル問題でも練習してください。仕訳と金額も入力練習ページで、選択肢を見ずに答える練習ができます。"),
    ("3級を受けずに2級から受験できますか？",
     "日商簿記検定に受験資格の制限はないため、2級から受験できます。ただし2級の商業簿記は3級の内容を前提にしているので、3級の範囲（仕訳・決算の基本）を先に固めることをおすすめします。"),
]


def build_kakomon_hub_2(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    g = 2
    rows = kako_sorted([r for r in mock if int(r["set"]) == g])
    if not rows:
        return
    path = grade_hub(g)
    depth = path.count("/")
    p = rel(depth)
    ex = exam_g(g)
    n_m = len(rows)
    fids = grade_fields(g)
    n_p = sum(1 for r in prac if FIELD_GRADE[r["field"]] == g)
    n_i = sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)
    n_je = sum(1 for r in rows if r[f"opt{r['ans']}"].startswith("（借）"))
    n_num = sum(1 for r in rows if re.match(r"^[\d,]+(円|個)", r[f"opt{r['ans']}"]))
    n_oth = n_m - n_je - n_num
    shogyo = [f for f in fids if f <= "k18"]
    kogyo = [f for f in fids if f > "k18"]
    n_sho = sum(1 for r in rows if r["field"] in shogyo)
    title = fit_title(f"{ex} 過去問", f"商業簿記・工業簿記の過去問形式{n_m}問（2027年度対応・無料）", BRAND)
    desc = fit_desc(f"{ex}の過去問は日本商工会議所が公開していません。代わりに使える過去問形式{n_m}問・実践演習{n_p}問・一問一答{n_i}問を、"
                    "2027年度の出題区分表（リースの新基準・手形の廃止など）に合わせて全問解説つきで無料公開。",
                    f"{ex}の過去問は日本商工会議所が公開していません。代わりに使える過去問形式{n_m}問・実践演習{n_p}問・一問一答{n_i}問を、"
                    "2027年度の出題区分表に合わせて全問解説つきで無料公開。")
    crumbs = [("過去問対策", "kakomon/index.html"), (f"{GRADE_NAME[g]}の過去問", None)]
    level_list = "".join(f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（{sum(1 for r in rows if r['level'] == lv)}問）</li>" for lv in LEVELS)
    mix_rows = "".join(
        f'<tr><th><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th><td>{sum(1 for r in rows if r["field"] == f)}問</td>'
        f'<td>{sum(1 for r in prac if r["field"] == f)}問</td><td>{sum(1 for r in ichi if r["field"] == f)}問</td></tr>' for f in fids)
    secs = []
    for f in fids:
        items = [r for r in rows if r["field"] == f]
        secs.append(f"""<section class="q-block" id="{FIELD_SLUG[f]}">
<h3 class="q-h2"><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}の過去問（{len(items)}問）</a></h3>
<ul class="q-similar-list">{kako_items(depth, items)}</ul>
</section>""")
    link = lambda fs: "".join(f'<li><a href="{p}{field_path(f)}">{esc(ex)}の過去問（{esc(FIELD_NAME[f])}）</a></li>' for f in fs)
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in KAKOMON_FAQ_2)
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in KAKOMON_FAQ_2]}
    item_ld = {"@type": "ItemList", "name": f"{ex}の過去問（分野別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": f"{ex}の過去問（{FIELD_NAME[f]}）",
         "url": f"{ORIGIN}/{field_path(f)}".replace("/index.html", "/")} for i, f in enumerate(fids)]}
    t = date.today()
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="g-ans">
<h2 id="g-ans" class="q-h2">結論：2級の過去問は公開されていません</h2>
<p>日本商工会議所は、<strong>2級・3級の試験問題を公式サイトに掲載していません</strong>（公式サイト「1級過去問題」のページに「2級・3級につきましては、掲載いたしません」と明記。{CHECKED}確認）。公開されているのは、1級の第158回以降の問題と、2級・3級の<strong>大問ごとのサンプル問題</strong>です。</p>
<p>そのため、このサイトでは過去問の代わりに使える<strong>2級の過去問形式の問題{n_m}問</strong>（商業簿記{n_sho}問・工業簿記{n_m - n_sho}問）と、実践演習{n_p}問・一問一答{n_i}問を、全問解説つきで無料公開しています。問題はすべて編集部が作成したオリジナル問題で、<strong>2027年4月から適用される出題区分表</strong>に合わせています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past-g2">2級の過去問形式を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#g-list">問題の一覧を見る</a>
</div>
{paid_mock_hint(2)}
<p class="site-page-note">学習アプリでは「級を選ぶ」で2級を選ぶと、2級の問題だけを続けて解けます（上のボタンからは2級を選んだ状態で開きます）。</p>
</section>

<section class="q-block" aria-labelledby="g-daimon">
<h2 id="g-daimon" class="q-h2">本番の大問構成と、このサイトの問題の対応</h2>
<p>2級は商業簿記・工業簿記（原価計算を含む）の大問5題以内・90分・70%以上で合格です（公式サイト）。公式のサンプル問題の構成は次のとおりです。配点は一般に各20点とされますが、日本商工会議所の公式サイトでは大問ごとの配点は確認できませんでした（{CHECKED}確認）。</p>
<table class="uw-mix"><thead><tr><th>大問</th><th>内容</th></tr></thead><tbody>
<tr><th>第1問</th><td>商業簿記の仕訳（5問程度）</td></tr>
<tr><th>第2問</th><td>商業簿記の個別論点（有価証券・固定資産・株主資本等変動計算書・連結など。勘定や表の記入）</td></tr>
<tr><th>第3問</th><td>決算（貸借対照表・損益計算書の作成、本支店会計、連結精算表など）</td></tr>
<tr><th>第4問</th><td>(1) 工業簿記の仕訳（3問程度）　(2) 個別原価計算・総合原価計算・部門別計算など</td></tr>
<tr><th>第5問</th><td>標準原価計算・直接原価計算・CVP分析など</td></tr>
</tbody></table>
<p>このサイトの過去問形式の問題は、<strong>本番の出題範囲に沿った択一式（四肢択一）の問題</strong>で、本番と同じ形式ではありません。主に第1問・第4問(1)の仕訳と、各論点の理解・計算の確認に対応しています。{n_m}問の内訳は、仕訳を選ぶ問題{n_je}問、金額・数量を計算して選ぶ問題{n_num}問、処理方法や表示・差異の判断などを問う問題{n_oth}問です。</p>
<p>第2問〜第5問のように表や勘定を埋める記入は、四肢択一では練習できないため、入力練習ページに<a href="{p}renshu/index.html#tg2"><strong>表の記入</strong></a>を用意しています（第2問型{n_tab(2, '第2問型')}問：株主資本等変動計算書・連結、第3問型{n_tab(2, '第3問型')}問：損益計算書・貸借対照表・本支店会計、第4問(2)型{n_tab(2, '第4問(2)型')}問：総合原価計算・個別原価計算・部門別計算、第5問型{n_tab(2, '第5問型')}問：標準原価計算の差異分析・直接原価計算）。空欄ごとの正誤と表全体の得点が出て、各空欄の計算の流れを解説で確かめられます。表の形は編集部が作成したもので本番の答案用紙と同じではないため、仕上げに公式のサンプル問題（答案用紙つき）も解いてください。仕訳と金額計算は、選択肢を見ずに入力する<a href="{p}renshu/index.html#g2">仕訳・金額の入力練習</a>で練習できます。</p>
</section>

<section class="q-block" aria-labelledby="g-kaitei">
<h2 id="g-kaitei" class="q-h2">2027年度からの出題範囲の改定（2級に関係する主な点）</h2>
<ul>
<li><strong>紙の手形・小切手の廃止</strong>：手形に関する規定（不渡手形・手形の裏書・割引・営業外受取手形など）が削除されました。電子記録債権の譲渡・割引は引き続き2級の範囲で、営業外電子記録債権・営業外電子記録債務が明記されました。</li>
<li><strong>ファクタリング</strong>：売掛債権の譲渡が「ファクタリングなど」と明確化され、2級では買取型（2社間・3社間）の簡易な出題に限るとされました。</li>
<li><strong>新しいリース会計基準</strong>：借手は使用権資産・リース負債を計上し、ファイナンス・リースとオペレーティング・リースの区分がなくなりました。利子込み法・利子抜き法（定額法）は従来どおりです。短期リース・少額リースの取扱いが2級に新設されました。</li>
<li><strong>支払リース料への統一</strong>：2級以上では、不動産の賃借を賃貸借として処理する場合、支払家賃・支払地代ではなく支払リース料を使います。</li>
<li><strong>工業簿記・原価計算</strong>：2022年度版の区分表から変更はありません。</li>
</ul>
<p class="site-page-note">2027年3月31日までの試験には、これまでの出題区分表（2022年度版）が適用されます。出典：<a href="{OFFICIAL_KUBUN}" target="_blank" rel="noopener">日本商工会議所「出題区分表」</a>（{CHECKED}確認）</p>
</section>

<section class="q-block" aria-labelledby="g-mix">
<h2 id="g-mix" class="q-h2">2級の問題の構成（分野別・水準別）</h2>
<p>2級の出題範囲を、出題区分表の項目をもとに編集部が商業簿記8分野・工業簿記4分野に分けています（区分表の項目そのものではありません）。過去問形式の問題は、次の3つの水準を組み合わせています。</p>
<ul>{level_list}</ul>
<table class="uw-mix"><thead><tr><th>分野</th><th>過去問<br>形式</th><th>実践<br>演習</th><th>一問<br>一答</th></tr></thead><tbody>{mix_rows}</tbody></table>
<style>.uw-mix{{width:100%;border-collapse:collapse;font-size:.88em}}.uw-mix th,.uw-mix td{{padding:.35em .3em;border-bottom:1px solid #e5e5e5;text-align:right}}.uw-mix tbody th,.uw-mix thead th:first-child{{text-align:left;font-weight:500}}.uw-mix td:nth-child(2):not(:last-child){{text-align:left}}</style>
</section>

<section class="q-block" aria-labelledby="g-field">
<h2 id="g-field" class="q-h2">分野別の過去問（要点まとめつき）</h2>
<h3 class="q-h2">商業簿記</h3><ul>{link(shogyo)}</ul>
<h3 class="q-h2">工業簿記</h3><ul>{link(kogyo)}</ul>
</section>

<section class="q-block" aria-labelledby="g-more">
<h2 id="g-more" class="q-h2">2級の一問一答・実践演習・入力練習</h2>
<ul>
<li><a href="{p}{ichi_index(g)}">{esc(ex)}の一問一答（{n_i}問）</a> ・ <a href="{p}index.html#ichimondou-g2">学習アプリで解く</a></li>
<li><a href="{p}{prac_index(g)}">{esc(ex)}の実践演習（{n_p}問）</a> ・ <a href="{p}index.html#orig-g2">学習アプリで解く</a></li>
<li><a href="{p}renshu/index.html#g2">仕訳・金額の入力練習（2級）</a></li>
<li><a href="{p}renshu/index.html#tg2">表の記入（2級：株主資本等変動計算書・連結・財務諸表・本支店会計・原価計算表など{n_tab(2)}問）</a></li>
</ul>
</section>

<section aria-labelledby="g-list-h" id="g-list">
<h2 class="q-h2" id="g-list-h">2級の過去問形式の問題 一覧（全{n_m}問）</h2>
{''.join(secs)}
</section>

<section class="q-block" aria-labelledby="g-how">
<h2 id="g-how" class="q-h2">過去問がない2級の勉強法</h2>
<ol>
<li><strong>3級の仕訳と決算を固める</strong>：2級の商業簿記は3級の内容が前提です。不安があれば<a href="{p}kakomon/index.html">3級の過去問形式</a>から始めます。</li>
<li><strong>2027年度の改定点を押さえる</strong>：リース（使用権資産・支払リース料）、ファクタリング、手形の廃止は、古い教材と処理が違います。</li>
<li><strong>商業簿記は分野ごとに仕訳を練習する</strong>：実践演習と<a href="{p}renshu/index.html#g2">入力練習</a>で、仕訳を選択肢なしで書けるようにします。</li>
<li><strong>工業簿記は計算の型を覚える</strong>：総合原価計算（平均法・先入先出法・減損）、差異分析、CVP分析は計算問題で手順を身につけます。</li>
<li><strong>表の記入を練習する</strong>：<a href="{p}renshu/index.html#tg2">表の記入</a>で財務諸表・原価計算表・差異分析などの空欄を埋め、計算の流れを確かめます。</li>
<li><strong>公式のサンプル問題で答案用紙の形に慣れる</strong>：連結精算表や財務諸表の記入は、公式のサンプル問題を時間を計って解いて練習します。</li>
</ol>
</section>

<section aria-labelledby="g-faq">
<h2 id="g-faq" class="q-h2">{esc(ex)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

{paid_mock_html(2)}
<section class="q-block">
<h2 class="q-h2">ほかの級の過去問</h2>
<ul><li><a href="{p}kakomon/index.html">{esc(exam_g(1))}の過去問・過去問対策</a></li>
<li><a href="https://shikaku-master.jp/zeirishi/kakomon/">2級の次のステップに：税理士試験（簿記論・財務諸表論）の過去問対策</a>（資格マスターの別サイト。簿記論・財務諸表論は受験資格なしで受験できます）</li></ul>
<p class="site-page-note">掲載している問題は、商工会議所簿記検定試験出題区分表（2027年度適用）と改定項目の説明書、企業会計基準、原価計算基準、会社法などの公開情報をもとに編集部が作成したオリジナル問題です。本番の試験問題や公式のサンプル問題を再現したものではありません。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[faq_ld, item_ld]) + body + foot(depth))


# ---------------------------------------------------------------- 入力練習（勘定科目を選び金額を入力する）
RENSHU = "renshu/index.html"
COMMON_ACCOUNTS = ["現金", "普通預金", "当座預金", "売掛金", "買掛金", "未収入金", "未払金", "前払金", "前受金",
                   "仮払金", "仮受金", "仕入", "売上", "支払手数料", "雑損", "雑益"]


def renshu_id(r: dict) -> str:
    if "set" in r:
        return ("k" if r["set"] == "1" else f"k{r['set']}-") + str(int(r["no"]))
    return "p" + str(int(r["no"]))


def renshu_stem(stem: str) -> str:
    """選択式の問題文を、記入式の問い方に直す。"""
    t = stem.replace("仕訳として正しいものはどれか", "仕訳を答えなさい")
    t = t.replace("、正しい仕訳はどれか", "の仕訳を答えなさい")
    t = t.replace("として正しい仕訳はどれか", "の仕訳を答えなさい").replace("正しい仕訳はどれか", "仕訳を答えなさい")
    if "答えなさい" not in t:
        raise SystemExit(f"入力練習の問題文を直せません: {stem}")
    return t


def renshu_items(prac: list[dict], mock: list[dict]) -> list[dict]:
    items = []
    rows = sorted(prac, key=lambda r: (FIELD_ORDER.index(r["field"]), int(r["no"]))) + kako_sorted(mock)
    for r in rows:
        c = r[f"opt{r['ans']}"]
        ex = re.sub(r"^正解は\d+です。", "", r["explanation"])
        url = prac_path(r) if "set" not in r else kako_path(r)
        base = {"id": renshu_id(r), "g": FIELD_GRADE[r["field"]], "f": r["field"], "src": r["source"], "ex": ex,
                "url": url.replace("index.html", ""), "lab": GRADE_NAME[FIELD_GRADE[r["field"]]] + " " + ("過去問形式 問" + r["no"] if "set" in r else f"実践演習 第{prac_num(r)}問")}
        if c.startswith("（借）"):
            dr, cr = je_sides(c)
            accs = []
            for k in "1234":
                for side in je_sides(r[f"opt{k}"]):
                    for a, _ in side:
                        if a not in accs:
                            accs.append(a)
            correct = {a for side in (dr, cr) for a, _ in side}
            extra = [a for a in accs if a not in correct]
            pool = [a for a in COMMON_ACCOUNTS if a not in accs]
            h = int(hashlib.md5(base["id"].encode()).hexdigest(), 16)
            while len(correct) + len(extra) < 6 and pool:
                extra.append(pool.pop(h % len(pool)))
            extra = extra[: max(0, 8 - len(correct))]
            choices = sorted(list(correct) + extra, key=lambda a: hashlib.md5((base["id"] + a).encode()).hexdigest())
            items.append(dict(base, k="j", st=renshu_stem(r["stem"]), dr=dr, cr=cr, acc=choices))
        elif re.fullmatch(r"[\d,]+円", c):
            items.append(dict(base, k="n", st=r["stem"], ans=int(c[:-1].replace(",", ""))))
    return items


# ---------------------------------------------------------------- 表の記入（入力練習）
TABLES: list[dict] = []  # tables.py が作る表の記入問題（main で読み込み、検算してから使う）
TABLE_TYPES = {
    1: [("第2問型", "第2問型（勘定記入・補助簿・固定資産台帳・商品有高帳・語句の選択）"), ("第3問型", "第3問型（精算表・財務諸表）")],
    2: [("第2問型", "第2問型（株主資本等変動計算書・連結）"), ("第3問型", "第3問型（損益計算書・貸借対照表・本支店会計）"),
        ("第4問(2)型", "第4問(2)型（総合原価計算・個別原価計算・部門別計算）"), ("第5問型", "第5問型（標準原価計算の差異分析・直接原価計算）")],
}
TABLE_MIN = {(1, "第2問型"): 8, (1, "第3問型"): 8, (2, "第2問型"): 6, (2, "第3問型"): 6, (2, "第4問(2)型"): 6, (2, "第5問型"): 6}


def n_tab(g: int, typ: str | None = None) -> int:
    return sum(1 for t in TABLES if t["g"] == g and (typ is None or t["type"] == typ))


def check_tables(probs: list[dict]) -> None:
    """表の記入問題の検算。1つでも合わなければビルドを止める。"""
    errs = audit_table_divisions()  # 金額の割り算で端数が切り捨てられていないか
    seen = set()
    for t in probs:
        pid = t["id"]
        if pid in seen:
            errs.append(f"{pid}: 番号が重複しています")
        seen.add(pid)
        if not t["checks"]:
            errs.append(f"{pid}: 検算がありません")
        for name, a, b in t["checks"]:
            if a != b:
                errs.append(f"{pid}: 検算「{name}」が合いません（{a} と {b}）")
        if t["field"] not in FIELD_NAME or FIELD_GRADE[t["field"]] != t["g"]:
            errs.append(f"{pid}: 分野 {t['field']} が級と合いません")
        if t["type"] not in dict(TABLE_TYPES.get(t["g"], [])):
            errs.append(f"{pid}: 型 {t['type']} がありません")
        if not t["exp"] or not t["src"] or not t["intro"]:
            errs.append(f"{pid}: 資料・解説・根拠のどれかが空です")
        keys = []
        for tb in t["tables"]:
            for row in tb["rows"]:
                if len(row) != len(tb["head"]):
                    errs.append(f"{pid}: 「{tb['cap']}」の列の数が見出しと違います")
                for c in row:
                    if not isinstance(c, dict):
                        if not isinstance(c, (str, int)) or isinstance(c, bool):
                            errs.append(f"{pid}: 表のセルの形が不正です（{c!r}）")
                        continue
                    keys.append(c["b"])
                    v = t["ans"].get(c["b"])
                    if "o" in c:
                        if v not in c["o"]:
                            errs.append(f"{pid}: 空欄 {c['b']} の正解が選択肢にありません")
                    elif not isinstance(v, int) or isinstance(v, bool) or v < 0:
                        errs.append(f"{pid}: 空欄 {c['b']} の正解が0以上の整数ではありません（{v!r}）")
        if len(keys) != len(set(keys)) or set(keys) != set(t["ans"]):
            errs.append(f"{pid}: 空欄と正解の対応が合いません")
        text = json.dumps(t, ensure_ascii=False)
        for w in ("手形", "小切手", "予想模試"):
            if w in text:
                errs.append(f"{pid}: 使わない語「{w}」が入っています")
    for (g, typ), m in TABLE_MIN.items():
        n = sum(1 for t in probs if t["g"] == g and t["type"] == typ)
        if n < m:
            errs.append(f"{GRADE_NAME[g]} {typ}: {n}問（{m}問以上必要）")
    if errs:
        raise SystemExit("表の記入の検算で合わない点があります（ビルドを中止）:\n  " + "\n  ".join(errs))
    print("表の記入: " + " / ".join(f"{GRADE_NAME[g]} {typ} {sum(1 for t in probs if t['g'] == g and t['type'] == typ)}問"
                                  for g in TABLE_TYPES for typ, _ in TABLE_TYPES[g])
          + f"（空欄 {sum(len(t['ans']) for t in probs)}か所・検算 {sum(len(t['checks']) for t in probs)}件 すべて一致）")


def table_items(probs: list[dict]) -> tuple[list[dict], list[list[str]]]:
    """ページに埋め込む形にする。同じ選択肢の並びは1つにまとめて番号で指す。"""
    opts: list[list[str]] = []
    idx: dict[tuple, int] = {}

    def oi(o):
        k = tuple(o)
        if k not in idx:
            idx[k] = len(opts)
            opts.append(list(o))
        return idx[k]

    out = []
    for t in probs:
        tbs = [{"c": tb["cap"], "h": tb["head"], "w": 1 if tb["wide"] else 0,
                "r": [[({"b": c["b"], "o": oi(c["o"])} if isinstance(c, dict) and "o" in c else c) for c in row]
                      for row in tb["rows"]]} for tb in t["tables"]]
        out.append({"id": t["id"], "g": t["g"], "ty": t["type"], "ti": t["title"], "in": t["intro"], "t": tbs,
                    "a": t["ans"], "ex": t["exp"], "src": t["src"]})
    return out, opts


RENSHU_JS = r"""
(function(){
var D=window.RENSHU||[],FN=window.RENSHU_FIELDS||{},T=window.RENSHU_T||[],TO=window.RENSHU_TO||[],TL=window.RENSHU_TL||{},KEY='boki:renshu_v1';
function ld(){try{return JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){return {}}}
function sv(o){try{localStorage.setItem(KEY,JSON.stringify(o))}catch(e){}}
var rec=ld(),st={k:'j',g:1,f:'',wrong:false,i:0};
var $=function(id){return document.getElementById(id)};
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function fmt(n){return Number(n).toLocaleString('ja-JP')}
function num(s){s=String(s||'').replace(/[０-９]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-65248)}).replace(/[,，円\s]/g,'');return /^\d+$/.test(s)?Number(s):null}
function list(){
  if(st.k==='t')return T.filter(function(q){return q.g===st.g&&(!st.f||q.ty===st.f)&&(!st.wrong||rec[q.id]===0)});
  return D.filter(function(q){return q.k===st.k&&q.g===st.g&&(!st.f||q.f===st.f)&&(!st.wrong||rec[q.id]===0)})}
function fsel(){
  var h;
  if(st.k==='t'){h='<option value="">すべての型</option>';(TL[st.g]||[]).forEach(function(x){h+='<option value="'+esc(x[0])+'">'+esc(x[1])+'</option>'});$('rs-flab').textContent='型'}
  else{h='<option value="">すべての分野</option>';Object.keys(FN).forEach(function(f){if(D.some(function(q){return q.f===f&&q.g===st.g}))h+='<option value="'+f+'">'+esc(FN[f])+'</option>'});$('rs-flab').textContent='分野'}
  $('rs-field').innerHTML=h;st.f=''}
function setg(g){st.g=g;st.i=0;document.querySelectorAll('[data-rg]').forEach(function(x){var on=Number(x.dataset.rg)===g;x.classList.toggle('on',on);x.setAttribute('aria-pressed',on)});fsel()}
function setk(k){st.k=k;st.i=0;document.querySelectorAll('[data-rk]').forEach(function(x){var on=x.dataset.rk===k;x.classList.toggle('is-on',on);x.setAttribute('aria-pressed',on)});fsel()}
function je(q){return '（借）'+q.dr.map(function(x){return esc(x[0])+' '+fmt(x[1])}).join('・')+'<br>（貸）'+q.cr.map(function(x){return esc(x[0])+' '+fmt(x[1])}).join('・')}
function rows(side,q){var h='';for(var i=0;i<3;i++){h+='<div class="rs-row"><select data-s="'+side+'" aria-label="'+(side==='d'?'借方':'貸方')+'の勘定科目'+(i+1)+'"><option value="">（勘定科目）</option>'+q.acc.map(function(a,j){return '<option value="'+esc(a)+'">'+'アイウエオカキク'.charAt(j)+'．'+esc(a)+'</option>'}).join('')+'</select><input data-s="'+side+'" inputmode="numeric" autocomplete="off" placeholder="金額" aria-label="'+(side==='d'?'借方':'貸方')+'の金額'+(i+1)+'"></div>'}return h}
function agg(pairs){var o={};pairs.forEach(function(p){o[p[0]]=(o[p[0]]||0)+p[1]});return o}
function same(a,b){var ka=Object.keys(a),kb=Object.keys(b);if(ka.length!==kb.length)return false;return ka.every(function(k){return b[k]===a[k]})}
function cellT(c,n){
  if(c!==null&&typeof c==='object'){
    var lab='空欄'+n;
    if(c.o!==undefined)return '<td class="rs-b" data-b="'+esc(c.b)+'"><select aria-label="'+lab+'"><option value="">（選ぶ）</option>'+TO[c.o].map(function(o){return '<option value="'+esc(o)+'">'+esc(o)+'</option>'}).join('')+'</select></td>';
    return '<td class="rs-b rs-n" data-b="'+esc(c.b)+'">'+(c.p?'<span class="rs-pre">'+esc(c.p)+'</span>':'')+'<input inputmode="numeric" autocomplete="off" aria-label="'+lab+(c.p?'（'+esc(c.p)+'を除いた金額）':'')+'"></td>'}
  if(typeof c==='number')return '<td class="rs-n">'+fmt(c)+'</td>';
  return '<td'+(c&&/^[△\d,]+$/.test(c)?' class="rs-n"':'')+'>'+esc(c)+'</td>'}
function renderT(q){
  var n=0,h='<p class="q-meta-line">'+esc(q.ty)+'</p><h2 class="rs-ttl">'+esc(q.ti)+'</h2><div class="q-stem">'+q['in'].map(function(p){return '<p>'+esc(p)+'</p>'}).join('')+'</div>';
  h+='<p class="rs-note">金額は数字で、勘定科目などは選択肢から選んで入力してください。横に長い表は、表の部分だけ横に動かして見られます。</p>';
  q.t.forEach(function(tb){
    h+='<div class="rs-tw" tabindex="0" role="region" aria-label="'+esc(tb.c)+'"><table class="rs-t'+(tb.w?' rs-t--w':'')+'"><caption>'+esc(tb.c)+'</caption><thead><tr>'+tb.h.map(function(x){return '<th scope="col">'+esc(x)+'</th>'}).join('')+'</tr></thead><tbody>';
    tb.r.forEach(function(r){h+='<tr>'+r.map(function(c){if(c!==null&&typeof c==='object')n++;return cellT(c,n)}).join('')+'</tr>'});
    h+='</tbody></table></div>'});
  return h}
function render(){
  var L=list(),q=L[st.i];
  var done=L.filter(function(x){return rec[x.id]===1}).length;
  $('rs-count').textContent=L.length?('全'+L.length+'問中 '+(st.i+1)+'問目（'+(st.k==='t'?'全空欄正解':'正解済み')+' '+done+'問）'):'';
  if(!q){$('rs-q').innerHTML='<p>該当する問題がありません。条件を変えてください。</p>';return}
  var h;
  if(st.k==='t')h=renderT(q);
  else{
    h='<p class="q-meta-line">'+esc(FN[q.f]||'')+'</p><div class="q-stem"><p>'+esc(q.st)+'</p></div>';
    if(q.k==='j'){h+='<p class="rs-note">勘定科目は選択肢から選び、金額は数字で入力してください。使わない行は空けておきます。</p><div class="rs-grid"><div><h3>借方</h3>'+rows('d',q)+'</div><div><h3>貸方</h3>'+rows('c',q)+'</div></div>'}
    else{h+='<div class="rs-row"><input id="rs-num" inputmode="numeric" autocomplete="off" placeholder="金額" aria-label="答えの金額"> 円</div>'}}
  h+='<div class="q-solve-cta-actions" style="margin-top:14px"><button type="button" class="q-solve-cta-btn q-solve-cta-btn--primary" id="rs-check">答え合わせ</button><button type="button" class="q-solve-cta-btn q-solve-cta-btn--ghost" id="rs-next">次の問題 ▶</button></div><div id="rs-res" aria-live="polite"></div>';
  $('rs-q').innerHTML=h;
  $('rs-check').onclick=function(){st.k==='t'?checkT(q):check(q)};
  $('rs-next').onclick=function(){st.i=(st.i+1)%list().length||0;render();window.scrollTo(0,$('rs-top').offsetTop-8)};
}
function checkT(q){
  var ok=0,tot=0;
  document.querySelectorAll('#rs-q td[data-b]').forEach(function(td){
    tot++;var a=q.a[td.dataset.b],el=td.querySelector('select,input'),v=el.tagName==='SELECT'?el.value:num(el.value),good=v===a;
    td.classList.toggle('is-ok',good);td.classList.toggle('is-ng',!good);
    var old=td.querySelector('.rs-c');if(old)td.removeChild(old);
    if(!good){var sp=document.createElement('span');sp.className='rs-c';sp.textContent='正解 '+(typeof a==='number'?fmt(a):a);td.appendChild(sp)}
    if(good)ok++});
  var all=ok===tot;rec[q.id]=all?1:0;sv(rec);
  $('rs-res').innerHTML='<div class="q-block"><p class="'+(all?'rs-ok':'rs-ng')+'">得点：空欄'+tot+'か所中 '+ok+'か所正解'+(all?'（全問正解です）':'')+'</p>'+(all?'':'<p>間違えた空欄は赤く表示し、正解を空欄の下に示しています。</p>')+'<p><strong>解き方</strong></p><ol class="rs-ex">'+q.ex.map(function(p){return '<li>'+esc(p)+'</li>'}).join('')+'</ol><p class="q-source">根拠：'+esc(q.src)+'</p></div>';
}
function check(q){
  var ok,msg='';
  if(q.k==='j'){
    var p={d:[],c:[]},bad=false;
    document.querySelectorAll('#rs-q .rs-row').forEach(function(row){var s=row.querySelector('select'),i=row.querySelector('input');if(!s.value&&!i.value)return;var n=num(i.value);if(!s.value||n===null){bad=true;return}p[s.dataset.s].push([s.value,n])});
    if(bad){$('rs-res').innerHTML='<p class="rs-ng">勘定科目と金額は、同じ行にそろえて入力してください（金額は数字のみ）。</p>';return}
    var sd=p.d.reduce(function(a,x){return a+x[1]},0),sc=p.c.reduce(function(a,x){return a+x[1]},0);
    ok=same(agg(p.d),agg(q.dr))&&same(agg(p.c),agg(q.cr));
    if(!ok&&sd!==sc)msg='<p>借方の合計（'+fmt(sd)+'）と貸方の合計（'+fmt(sc)+'）が一致していません。</p>';
    var ans='<p><strong>正しい仕訳</strong><br>'+je(q)+'</p>';
  }else{var n=num($('rs-num').value);ok=n===q.ans;var ans='<p><strong>答え</strong>：'+fmt(q.ans)+'円</p>'}
  rec[q.id]=ok?1:0;sv(rec);
  $('rs-res').innerHTML='<div class="q-block"><p class="'+(ok?'rs-ok':'rs-ng')+'">'+(ok?'正解です。':'不正解です。')+'</p>'+msg+ans+'<p>'+esc(q.ex)+'</p><p class="q-source">根拠：'+esc(q.src)+'</p><p><a href="../'+esc(q.url)+'">選択式で見る（'+esc(q.lab)+'）</a></p></div>';
}
function bind(){
  document.querySelectorAll('[data-rk]').forEach(function(b){b.onclick=function(){setk(b.dataset.rk);render()}});
  $('rs-field').onchange=function(){st.f=this.value;st.i=0;render()};
  $('rs-wrong').onchange=function(){st.wrong=this.checked;st.i=0;render()};
  document.querySelectorAll('[data-rg]').forEach(function(b){b.onclick=function(){setg(Number(b.dataset.rg));render()}});
  setg(1);
  var m=location.hash.match(/^#(p\d+|k\d+|k2-\d+|g2|t|tg2|t[23]-\d+)$/),h=m?m[1]:'';
  if(h==='g2'){setg(2)}
  else if(h==='t'||h==='tg2'){setk('t');setg(h==='t'?1:2)}
  else if(/^t\d/.test(h)){var t=T.filter(function(x){return x.id===h})[0];if(t){setk('t');setg(t.g);st.i=list().indexOf(t)}}
  else if(h){var q=D.filter(function(x){return x.id===h})[0];if(q){setk(q.k);setg(q.g);st.i=list().indexOf(q)}}
  render();
}
bind();
})();
"""


def build_renshu(prac: list[dict], mock: list[dict]) -> int:
    items = renshu_items(prac, mock)
    nj = sum(1 for q in items if q["k"] == "j")
    n_g = {g: sum(1 for q in items if q["g"] == g) + n_tab(g) for g in GRADE_NAME}
    nn = len(items) - nj
    nt = len(TABLES)
    t_items, t_opts = table_items(TABLES)
    t_cnt = "".join(f"<li>{esc(GRADE_NAME[g])}　{esc(lab)}：{n_tab(g, typ)}問</li>" for g in TABLE_TYPES for typ, lab in TABLE_TYPES[g])
    path = RENSHU
    depth = 1
    p = rel(depth)
    ex = f"{EXAM}3級・2級"
    title = f"{ex} 仕訳・金額・表の記入の入力練習（仕訳{nj}問・金額{nn}問・表{nt}問・無料）｜{BRAND}"
    desc = (f"{ex}の仕訳{nj}問・金額計算{nn}問と、勘定記入・精算表などの表の記入{nt}問を、"
            "選択肢を見ずに入力して答え合わせできる無料の練習ページ。表は空欄ごとの正誤と解説つき。2027年度の出題区分表に対応。")
    cnt = "".join(f"<li>{esc(GRADE_NAME[FIELD_GRADE[f]])}　{esc(FIELD_NAME[f])}：仕訳{sum(1 for q in items if q['f'] == f and q['k'] == 'j')}問・金額{sum(1 for q in items if q['f'] == f and q['k'] == 'n')}問</li>"
                  for f in FIELD_ORDER if any(q['f'] == f for q in items))
    data = json.dumps(items, ensure_ascii=False, separators=(",", ":"))
    crumbs = [("過去問対策", "kakomon/index.html"), ("仕訳・金額・表の記入の入力練習", None)]
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
<h1 class="q-h1" id="rs-top">{esc(ex)} 仕訳・金額・表の記入の入力練習</h1>
<p>選択肢を見ずに、<strong>勘定科目を選んで金額を入力する</strong>形で解く練習ページです（3級・2級）。公式のサンプル問題の仕訳の問題も、勘定科目を記号で選び金額を記入する形式なので、選択式で覚えた知識を記述で再現できるかを確かめられます。仕訳{nj}問・金額計算{nn}問は実践演習・過去問形式と同じオリジナル問題です。</p>
<p><strong>表の記入</strong>（{nt}問）では、本番の第2問・第3問（2級は第2問〜第5問）で問われるような勘定・補助簿・精算表・財務諸表・原価計算表などの空欄に、金額や勘定科目を入れて答え合わせできます。空欄ごとの正誤と表全体の得点を表示し、各空欄の計算の流れを解説しています。</p>
<p class="site-page-note">表の記入の問題は、編集部が作成したオリジナル問題です。表の形は一般的な勘定・精算表・財務諸表などの形式で、本番の答案用紙と同じではありません。本番の形に慣れるには<a href="https://www.kentei.ne.jp/bookkeeping/sample" target="_blank" rel="noopener">公式のサンプル問題</a>も解いてください。答え合わせの記録はお使いのブラウザ内にのみ保存されます。</p>
<div class="q-block">
<p class="grade-tabs-label">学習する級を選ぶ</p>
<div class="grade-tabs" role="group" aria-label="級"><button type="button" class="grade-tab on" data-rg="1" aria-pressed="true">3級<span class="grade-tab-n">{n_g[1]}問</span></button><button type="button" class="grade-tab" data-rg="2" aria-pressed="false">2級<span class="grade-tab-n">{n_g[2]}問</span></button></div>
<div class="rs-modes" role="group" aria-label="練習の種類"><button type="button" class="rs-mode is-on" data-rk="j" aria-pressed="true">仕訳を入力</button><button type="button" class="rs-mode" data-rk="n" aria-pressed="false">金額を入力</button><button type="button" class="rs-mode" data-rk="t" aria-pressed="false">表の記入</button></div>
<p><label><span id="rs-flab">分野</span> <select id="rs-field"><option value="">すべての分野</option></select></label>　<label><input type="checkbox" id="rs-wrong"> 間違えた問題だけ</label></p>
<p class="q-meta-line" id="rs-count"></p>
<div id="rs-q"><noscript><p>このページの答え合わせにはJavaScriptが必要です。</p></noscript></div>
</div>
<section class="q-block"><h2 class="q-h2">収録している問題</h2><h3>仕訳・金額</h3><ul>{cnt}</ul><h3>表の記入</h3><ul>{t_cnt}</ul>
<p>選択式で解く場合は、3級の<a href="{p}{prac_index(1)}">実践演習</a>・<a href="{p}kakomon/index.html">過去問形式</a>、2級の<a href="{p}{prac_index(2)}">実践演習</a>・<a href="{p}{grade_hub(2)}">過去問形式</a>をどうぞ。</p></section>
<style>.grade-tabs{{display:flex;width:100%;border:1.5px solid rgba(0,0,0,.14);border-radius:10px;overflow:hidden;background:#fff;margin-bottom:12px}}
.grade-tab{{flex:1 1 0;min-width:0;padding:11px 4px;font-size:15px;font-weight:600;line-height:1.2;background:transparent;color:#555;border:0;border-right:1.5px solid rgba(0,0,0,.14);cursor:pointer;font-family:inherit}}
.grade-tab:last-child{{border-right:0}}.grade-tab:hover{{background:#f4f4f5}}.grade-tab.on{{background:{ACCENT};color:#fff}}
.grade-tab-n{{display:block;font-size:11px;font-weight:500;opacity:.85;margin-top:3px}}.grade-tabs-label{{font-size:13px;color:#555;margin:0 0 6px;font-weight:600}}
.rs-modes{{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}}
#rs-field{{display:block;width:100%;max-width:100%;margin-top:4px}}.rs-grid>div{{min-width:0}}.rs-row select{{width:0}}.rs-row input{{width:0}}#rs-num{{width:10em;flex:0 0 auto}}.rs-mode{{padding:.5em 1em;border:1px solid #ccc;border-radius:999px;background:#fff;font:inherit;cursor:pointer}}.rs-mode.is-on{{background:{ACCENT};color:#fff;border-color:{ACCENT}}}
.rs-grid{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}@media (max-width:640px){{.rs-grid{{grid-template-columns:1fr}}}}.rs-grid h3{{font-size:1em;margin:.3em 0}}
.rs-row{{display:flex;gap:6px;margin:6px 0;align-items:center}}.rs-row select{{flex:1 1 60%;min-width:0;padding:.45em;font:inherit}}.rs-row input{{flex:1 1 40%;min-width:0;padding:.45em;font:inherit;text-align:right}}#rs-num{{max-width:12em}}
.rs-ttl{{font-size:1.1em;margin:.2em 0 .5em}}.rs-ex li{{margin:.3em 0}}
.rs-tw{{overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%;margin:10px 0 16px}}
.rs-t{{border-collapse:collapse;width:100%;font-size:14px;background:#fff}}.rs-t--w{{min-width:760px}}
.rs-t caption{{text-align:left;font-weight:700;padding:2px 0 6px;caption-side:top}}
.rs-t th,.rs-t td{{border:1px solid #c8c8c8;padding:4px 6px;vertical-align:middle}}.rs-t th{{background:#f4f4f5;font-weight:600;white-space:nowrap}}
.rs-t td.rs-n{{text-align:right;white-space:nowrap}}.rs-t td:not(.rs-n):not(.rs-b){{min-width:6.5em}}.rs-t--w td:first-child{{min-width:9em}}.rs-t td.rs-b{{background:#fffbe6}}
.rs-pre{{margin-right:2px}}#rs-q .rs-t input{{width:7.5em;padding:.3em;text-align:right;font:inherit;font-size:16px}}#rs-q .rs-t select{{max-width:13em;padding:.3em;font:inherit;font-size:16px}}
.rs-t td.is-ok{{background:#e8f5e9}}.rs-t td.is-ng{{background:#fdecea}}.rs-c{{display:block;font-size:12px;color:#b3261e;font-weight:700;white-space:nowrap;text-align:right}}td.rs-b:not(.rs-n) .rs-c{{white-space:normal;text-align:left}}
.rs-note{{font-size:.9em;color:#555}}.rs-ok{{color:#2e7d32;font-weight:700}}.rs-ng{{color:#b3261e;font-weight:700}}#rs-q select,#rs-field{{font-size:16px}}#rs-q input{{font-size:16px}}</style>
<script>window.RENSHU={data};window.RENSHU_FIELDS={json.dumps(FIELD_NAME, ensure_ascii=False)};
window.RENSHU_T={json.dumps(t_items, ensure_ascii=False, separators=(",", ":"))};window.RENSHU_TO={json.dumps(t_opts, ensure_ascii=False, separators=(",", ":"))};
window.RENSHU_TL={json.dumps({g: [list(x) for x in v] for g, v in TABLE_TYPES.items()}, ensure_ascii=False)};</script>
<script>{RENSHU_JS}</script>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))
    return len(items) + nt


# ---------------------------------------------------------------- SPA データ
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

    # 学習画面の分野の選択肢では、2級の分野に級名を付けて3級と見分けられるようにする
    cfg = dict(CFG)
    cfg["fields"] = [dict(f, name=f["name"] if FIELD_GRADE[f["id"]] == 1 else f"【{GRADE_NAME[FIELD_GRADE[f['id']]]}】{f['name']}")
                     for f in FIELDS]
    write("site-config.js", f"window.SITE_CONFIG = {json.dumps(cfg, ensure_ascii=False, indent=2)};\n")
    return len(rows), len(pq), len(mq)


# ---------------------------------------------------------------- 土台ページの差し替え
GLOBAL_REPLACE = [
    ("登録販売者試験の学習を支援する無料Webサイト「登録販売者対策マスター」の運営・編集主体。厚生労働省「試験問題の作成に関する手引き」に沿った実践演習と一問一答を制作・公開しています。", CFG["organizationDescription"]),
    ("tohan.shikaku-master.jp", DOMAIN),
    ('<span class="logo-mark-line">登録販売者</span>', f'<span class="logo-mark-line">{CFG["brandLogoTop"]}</span>'),
    ('title="登録販売者対策マスター">登販<', f'title="{BRAND}">{CFG["brandMark"]}<'),
    ("登録販売者対策マスター", BRAND),
    ("登録販売者対策サイト", "日商簿記対策サイト"),
    ("登録販売者対策のトップへ", "日商簿記対策のトップへ"),
    ("登録販売者試験", "日商簿記検定3級"),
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


def paid_mock_html(grade=None) -> str:
    """有料の直前対策模試（note）の案内欄。site.json の paidMockExam.items に url があるときだけ出す。
    grade を渡すと、その級の模試だけを出す（日商簿記）。"""
    items = [it for it in CFG.get("paidMockExam", {}).get("items", [])
             if it.get("url") and (grade is None or it.get("grade") in (None, grade))]
    if not items:
        return ""
    lis = "".join(f'<li><a href="{esc(it["url"])}" target="_blank" rel="noopener">{esc(it["title"])}</a>'
                  f'（{esc(it.get("priceLabel", ""))}・{esc(it.get("meta", ""))}）</li>' for it in items)
    return ('<section class="q-block" aria-labelledby="k-paid"><h2 id="k-paid" class="q-h2">本番形式で仕上げる（有料の直前対策模試）</h2>'
            '<p>このサイトの過去問形式・実践演習は無料です。仕上げに、時間を計って通しで解く模試を、'
            '資格マスターが note（ノート）で販売しています。購入と支払いは note のページで行います。</p>'
            f'<ul>{lis}</ul></section>')


def paid_mock_hint(grade=None) -> str:
    """過去問の入口ページの冒頭に置く、ページ下の有料模試の案内欄（#k-paid）への1行の案内。
    案内欄はページの最後にあり、スマホでは20画面以上下になるため、冒頭から存在が分かるようにする。"""
    if not paid_mock_html(grade):
        return ""
    return ('<p class="site-page-note">時間を計って本番形式で通して解きたい方へ：'
            '<a href="#k-paid">有料の直前対策模試（note）</a>もあります。問題演習はすべて無料です。</p>')


PAID_GRADE = 1 if ROOT.name == "boki" else None  # 過去問の入口（kakomon/）に出す模試の級


def with_related(body: str, depth: int) -> str:
    """本文の </main> の前に「関連する過去問対策」の欄を入れる。"""
    i = body.rfind("</main>")
    return body if i < 0 else body[:i] + paid_mock_html(PAID_GRADE) + related_kakomon_html(depth) + "\n" + body[i:]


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
    title = fit_title(f"{EXAM} 過去問", "3級・2級の過去問形式・一問一答（2027年度対応・無料）", BRAND)
    desc = (f"{EXAM}の過去問対策サイト（3級・2級）。過去問は公開されていないため、過去問形式{n_mock}問・実践演習{n_prac}問・"
            f"一問一答{n_ichi}問を全問解説つきで無料公開。2027年度の出題区分表に対応しています。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": "日商簿記検定3級・2級の商業簿記・工業簿記",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="日商簿記,簿記3級,簿記2級,過去問,過去問形式,仕訳,工業簿記,一問一答,出題区分表,2027年度">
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
        <p>日商簿記検定3級・2級の仕訳・決算・工業簿記を学ぶ無料の学習プラットフォームです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>主な機能</h2>
        <ul>
          <li><strong>一問一答</strong>：勘定科目と仕訳のルールを1文ずつ○×で確認する問題</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題（仕訳・金額計算・勘定記入。オリジナル問題）</li>
          <li><strong>過去問形式</strong>：本番の出題区分に沿って全分野から出題するオリジナル問題（<a href="kakomon/index.html">過去問対策</a>）</li>
        </ul>
        <h2>対応分野</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="q/practice/index.html">実践演習一覧</a> ・ <a href="q/ichimon/index.html">一問一答一覧</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは「過去問形式」の問題として使う（2級・3級の過去問は公開されていないため）。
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
    s = top_h1_fix(s, f"{EXAM}の過去問対策（3級・2級・2027年度対応）")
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
               lambda m: ("※ 掲載問題は、商工会議所簿記検定試験出題区分表（2027年度適用）と企業会計の一般的な考え方をもとに編集部が作成したオリジナル問題で、"
                          "日商簿記検定の過去問や公式のサンプル問題を転載・再現したものではありません。2027年3月31日までの試験には旧区分表（手形・小切手を含む）が適用されます。"
                          f'試験日程・受験料などは<a href="{OFFICIAL_URL}" target="_blank" rel="noopener" style="color:var(--text2);text-decoration:underline">日本商工会議所</a>の公式情報をご確認ください。\n      </div>'),
               s, count=1, flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "分野を選び、仕訳・金額計算・勘定記入を四肢択一で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'本番の出題区分に沿って全分野を解きたい（{n_mock}問掲載）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "本番の出題区分に沿って全分野を解きたい")
    # 表の記入は練習用の形で、本番の答案用紙と同じではないため、「本番と同じ形式」とは書かない
    s = s.replace("で本番と同じ120問の時間配分を確かめませんか？", "で力試ししませんか？")
    s = s.replace("本番と同じ形式（4択", "択一式（4択")
    s = s.replace("本番と同じく分野（公式テキストの章）順に", "分野順に")
    # 学習アプリの級の表示（土台は 1=初級・2=中級・3=上級）
    s = must_sub(s, "var GRADE_LABEL={1:'初級',2:'中級',3:'上級'};", "var GRADE_LABEL={1:'3級',2:'2級'};", "級の表示")
    s = s.replace("uw_study_grade", "boki_study_grade")
    # 同じ shikaku-master.jp の /underwriting/ などと学習記録（ブラウザ保存）が混ざらないよう、保存名に boki: を付ける
    if "<head>" not in s:
        raise SystemExit("差し替え対象が見つかりません: 保存名の接頭辞")
    s = s.replace("<head>", "<head>\n" + STORAGE_PREFIX_JS, 1)
    # トップから過去問対策ページへの導線
    s = s.replace("の公式情報をご確認ください。\n      </div>",
                  "の公式情報をご確認ください。"
                  f'過去問の公開状況と対策方法は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{exam_g(1)}の過去問対策</a>にまとめています。'
                  f'仕訳や表の空欄を自分で入力して答え合わせする<a href="renshu/index.html" style="color:var(--text2);text-decoration:underline">仕訳・金額・表の記入の入力練習</a>もあります。\n      </div>', 1)
    s = must_sub(s, '<div id="daily-status-wrap"></div>',
                 '<div id="daily-status-wrap"></div>\n      ' + related_kakomon_html(0, top=True), "トップの関連する過去問対策")
    write("index.html", s)


STORAGE_PREFIX_JS = ("<script>(function(){try{var P='boki:',S=Storage.prototype,g=S.getItem,s=S.setItem,r=S.removeItem;"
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
        「<strong>{brand}</strong>」は、<strong>日商簿記検定3級・2級</strong>の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習（四肢択一）・一問一答・仕訳と金額の入力練習をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-purpose">
        <h2 id="sec-purpose">目的</h2>
        <p>日商簿記検定（3級・2級）の受験者が、仕訳・決算・工業簿記の基本を反復して確認できるようにすることを目的としています。2027年4月から適用される出題区分表に合わせて作成しています。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>一問一答</strong>：勘定科目と仕訳のルールを1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題です（{n_prac}問）。仕訳・金額計算・勘定記入を扱います。</li>
          <li><strong>過去問形式</strong>：本番の出題区分に沿って全分野から出題するオリジナル問題です（3級・2級の計{n_mock}問）。分野別の要点まとめつき。</li>
          <li><strong>入力練習</strong>：仕訳と金額計算を、選択肢を見ずに勘定科目を選び金額を入力して答え合わせできます。</li>
          <li><strong>問題ごとのページ</strong>：各問題に個別のURLがあり、解説と根拠をそのまま確認できます。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
        <p>収録分野：{fields}</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>過去問ではありません</strong>：日本商工会議所は2級・3級の試験問題を公開していません。掲載している問題はすべて編集部が作成したオリジナル問題で、本番の試験問題や公式のサンプル問題（著作権は日本商工会議所に帰属）を転載・再現したものではありません。</li>
          <li><strong>根拠</strong>：商工会議所簿記検定試験出題区分表（2027年度適用）と改定項目の説明書、商業簿記標準・許容勘定科目表、企業会計基準、原価計算基準、会社法などの公開情報をもとに作成し、全問に根拠を示しています。問題文と解説の作成には生成AIを使っています。</li>
          <li><strong>形式</strong>：本番の仕訳は勘定科目を選んで金額を書く形式ですが、このサイトでは四肢択一にしています。仕訳の選択肢は、誤りの選択肢も含めて借方と貸方の金額が一致するように作っています。</li>
          <li><strong>監修</strong>：現時点では、簿記の有資格者による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、日本商工会議所・各地商工会議所とは関係ありません。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">試験日程・受験料・出題範囲は、<a href="{official}" target="_blank" rel="noopener">日本商工会議所</a>の公式情報で必ずご確認ください。2027年3月31日までの試験には旧区分表（2022年度版）が適用されます。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-domain">
        <h2 id="sec-domain">運営</h2>
        <p>本サイトは資格情報サイト「資格マスター」（<a href="https://shikaku-master.jp/">shikaku-master.jp</a>）の分野別サイトです。受験料・合格率の一覧は<a href="https://shikaku-master.jp/series/nissho-boki.html">日商簿記検定とは</a>をご覧ください。公式URLは <strong>{domain}</strong> です。</p>
      </section>

      <p class="site-page-note" style="margin-top:24px">最終更新：{today}</p>
    </main>"""


def build_static_pages(n_ichi: int, n_prac: int, n_mock: int) -> None:
    # about
    s = (BASE / "about.html").read_text(encoding="utf-8")
    i, j = s.find('    <main class="site-page-main">'), s.find("    </main>") + len("    </main>")
    t = date.today()
    s = s[:i] + ABOUT_MAIN.format(brand=BRAND, n_ichi=n_ichi, n_prac=n_prac, n_mock=n_mock,
                                  fields="・".join(FIELD_NAME[f] for f in G1) + "（3級）。" + "・".join(FIELD_NAME[f] for f in grade_fields(2)) + "（2級）", official=OFFICIAL_URL,
                                  domain=DOMAIN, today=f"{t.year}年{t.month}月{t.day}日") + s[j:]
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
    s = s.replace("公的・準公的な公式サイトへのリンク集", "日本商工会議所の公式ページへのリンク集")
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
    sw = re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'boki-pwa-{TODAY}';", sw)
    write("sw.js", sw)

    man = json.loads((BASE / "manifest.webmanifest").read_text(encoding="utf-8"))
    man.update({"name": BRAND, "short_name": "簿記対策マスター", "description": CFG["siteDescription"], "theme_color": ACCENT})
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
        if u in ("kakomon/index.html", "kakomon/2kyu/index.html"):
            return "0.9"
        if u.startswith("kakomon/") and not re.match(r"kakomon/(?:2kyu/)?q\d+/", u):
            return "0.8"
        if re.fullmatch(r"q/(?:practice|ichimon)/(?:2kyu/)?index\.html", u):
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
    sw.write_text(re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'boki-pwa-{key}';", t), encoding="utf-8")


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
            "アンダーライティング", "日本アンダーライティング協会", "医学", "生命保険会社"]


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


def main() -> None:
    global DIST
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="出力先（既定: subsites/boki/dist）")
    args = ap.parse_args()
    if args.out:
        DIST = Path(args.out).resolve()
    ichi, prac, mock = load()
    check_choices(prac, mock)
    TABLES[:] = build_table_problems()
    check_tables(TABLES)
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
    build_kakomon_hub_2(ichi, prac, mock)
    n_renshu = build_renshu(prac, mock)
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
