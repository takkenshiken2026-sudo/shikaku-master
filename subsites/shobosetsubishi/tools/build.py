#!/usr/bin/env python3
"""消防設備士試験対策マスター ビルド

漢字対策マスター（subsites/kanken）の生成スクリプトをもとにし、同じ土台（base/ = 登録販売者対策マスターの公開版）を使い、
data/*.csv と site.json から次を生成して dist/ に出力する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice/<区分>/, kakomon/<区分>/<回>/）と一覧ページ
- 過去問対策の入口（kakomon/）・区分別の入口（kakomon/<区分>/）・回ごとの一覧（kakomon/<区分>/<回>/）
  ・科目別の過去問ページ（kakomon/<区分>/<科目>/）
- サイト名・科目・説明文の差し替え済みの index.html / about.html など
- sitemap.xml / manifest.webmanifest

資格マスター（shikaku-master.jp）の /shobosetsubishi/ 配下に置く前提で、
サイト内の住所はすべて basePath（/shobosetsubishi）から始まる形に書き換える。

区分（甲種・乙種と類）は site.json の grades で決める。id は乙種が 10＋類（乙種第6類＝16）、甲種が 20＋類（甲種第4類＝24、特類＝20）。
過去問形式は区分ごとに複数回を持つ（kakomon.csv の kai 列）。学習アプリでは「区分×10＋回」（乙種第6類の第1回＝161）を年度の代わりに使う。

使い方:
  python3 tools/build.py                               # dist/ に出力（確認用）
  python3 tools/build.py --out site/shobosetsubishi    # 資格マスター本体の公開物に出力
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
BRAND = CFG["brandName"]
EXAM = CFG["examName"]            # 「消防設備士」
EXAM_FULL = CFG["examFullName"]   # 「消防設備士試験」
ORG = CFG["officialOrganization"]
ORIGIN = CFG["siteOrigin"].rstrip("/")
DOMAIN = ORIGIN.split("://", 1)[1]
BASE_PATH = CFG.get("basePath", "").rstrip("/")
ACCENT = CFG["theme"]["accent"]
FIELDS = CFG["fields"]
FIELD_NAME = {f["id"]: f["name"] for f in FIELDS}
FIELD_ORDER = [f["id"] for f in FIELDS]
FIELD_SLUG = {f["id"]: f["slug"] for f in FIELDS}
FIELD_GRADE = {f["id"]: int(f["grade"]) for f in FIELDS}
TODAY = date.today().isoformat()
KAKO = "過去問形式"
EDITION_LABEL = CFG.get("editionLabel", "{year}年版").replace("{year}", str(CFG.get("editionYear", date.today().year + 1)))
# センターとは関係がない旨の注記（全ページの末尾に入れる）
TM_NOTE = CFG["trademarkNote"]
# センターのサイトへのリンクを張るか（センターへの事前連絡が済むまでは false。README 参照）
OFFICIAL_LINK = bool(CFG.get("officialLink", {}).get("enabled"))
OFFICIAL_URL = CFG.get("officialLink", {}).get("url", "")
# ブラウザの保存領域の名前の頭に付ける語（同じドメインの他の科目サイトと記録が混ざらないようにする）
STORAGE_PREFIX = CFG["storagePrefix"]

# 区分（甲種・乙種と類。site.json の grades の順）
GRADES = CFG["grades"]
GRADE_IDS = [int(g["id"]) for g in GRADES]
GRADE_NAME = {int(g["id"]): g["name"] for g in GRADES}
GRADE_SLUG = {int(g["id"]): g["slug"] for g in GRADES}
GRADE_INFO = {int(g["id"]): g for g in GRADES}
GRADE_SHORT = {int(g["id"]): g["short"] for g in GRADES}   # 「乙6」
GRADE_KIND = {int(g["id"]): g["kind"] for g in GRADES}     # 「乙種」
# 問題の根拠にする法令の時点
LAW_DATE = CFG["lawBaseDate"]
# 学習アプリの既定の区分（site.json の defaultGrade。なければ最初の区分）。タブは grades の順に並ぶ
DEFAULT_GRADE = int(CFG.get("defaultGrade", GRADE_IDS[0]))
KAKO_LABEL = "{grade} 第{kai}回"
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "条文・規格の数値や用語を1つ知っていれば解ける問題",
              "標準": "複数の知識を組み合わせて判断する問題",
              "応用": "事例にあてはめて判断する問題・計算問題"}
# 選択肢の数（学習アプリは4択まで）
N_OPT = 4


def grade_fields(g: int) -> list[str]:
    return [f for f in FIELD_ORDER if FIELD_GRADE[f] == g]


# 題名・見出し用の区分のまとめ（「乙種・甲種 全13区分」）
KINDS_LABEL = "・".join(dict.fromkeys(GRADE_KIND[g] for g in sorted(GRADE_KIND, key=lambda g: GRADE_KIND[g] != "乙種"))) + f" 全{len(GRADE_KIND)}区分"


def exam_g(g: int) -> str:
    """「消防設備士乙種第6類」のように書く。"""
    return f"{EXAM}{GRADE_NAME[g]}"


def exam_gs(g: int) -> str:
    """題名用の短い書き方（「消防設備士乙6」）。"""
    return f"{EXAM}{GRADE_SHORT[g]}"


def kai_list(mock: list[dict], g: int) -> list[int]:
    return sorted({int(r["kai"]) for r in mock if int(r["set"]) == g})


def kai_hub(g: int, kai: int) -> str:
    return f"kakomon/{GRADE_SLUG[g]}/{kai}/index.html"


def past_year(g: int, kai: int) -> int:
    """学習アプリで年度の代わりに使う番号（区分×10＋回）。"""
    return g * 10 + kai


def grade_hub(g: int) -> str:
    return f"kakomon/{GRADE_SLUG[g]}/index.html"


def prac_index(g: int) -> str:
    return f"q/practice/{GRADE_SLUG[g]}/index.html"


def ichi_index(g: int) -> str:
    return f"q/ichimon/{GRADE_SLUG[g]}/index.html"


def anchor_g(base: str, g: int) -> str:
    """学習アプリの入口（#ichimondou・#orig・#past）に区分を付けて、その区分を選んだ状態で開く。"""
    return f"{base}-g{g}"


esc = html.escape


def org_ref() -> str:
    """センター名（リンクの設定が有効なときだけリンクにする）。"""
    if OFFICIAL_LINK and OFFICIAL_URL:
        return f'<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">{esc(ORG)}の公式サイト</a>'
    return f"{esc(ORG)}の公式サイト"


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
        if not r["explanation"].startswith("正しい記述です。" if r["answer"] == "○" else "誤りです。"):
            errs.append(f"一問一答 {r['id']} の解説の書き出しが答え（{r['answer']}）と合いません")
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        nos = [(r.get("set") or str(FIELD_GRADE.get(r["field"], 0)), r.get("kai", ""), r["no"]) for r in rows]
        for dup in sorted({n for n in nos if nos.count(n) > 1}):
            errs.append(f"{kind} の番号が重複: {'-'.join(dup)}")
        for r in rows:
            key = r.get("no")
            if r.get("level") not in LEVELS:
                errs.append(f"{kind} {key} の level が 基礎/標準/応用 ではありません")
            if not r.get("source"):
                errs.append(f"{kind} {key} の根拠（source）が空です")
            if not r.get("key"):
                errs.append(f"{kind} {key} の key（題名に使う語）が空です")
            if r["ans"] not in [str(k) for k in range(1, N_OPT + 1)]:
                errs.append(f"{kind} {key} の ans が 1〜{N_OPT} ではありません")
            if r["field"] not in FIELD_NAME:
                errs.append(f"{kind} {key} の field が不正: {r['field']}")
            elif "set" in r and FIELD_GRADE[r["field"]] != int(r["set"]):
                errs.append(f"{kind} {key} の field {r['field']} は区分（set）と合いません")
            if "set" in r and not (r.get("kai", "").isdigit() and 1 <= int(r["kai"]) <= 9):
                errs.append(f"{kind} {key} の kai（回）が 1〜9 ではありません")
            opts = [r[f"opt{k}"] for k in range(1, N_OPT + 1)]
            if any(not o for o in opts):
                errs.append(f"{kind} {key} の選択肢が空です")
            if len(set(opts)) != len(opts):
                errs.append(f"{kind} {key} の選択肢に同じものがあります")
            if not r["explanation"].startswith(f"正解は{r['ans']}です。"):
                errs.append(f"{kind} {key} の解説の正解番号が ans と一致しません")
    # 過去問形式は1回分ごとに、本番と同じ科目・問題数（site.json の examMix）にそろえる
    for g in GRADE_IDS:
        mix = GRADE_INFO[g]["examMix"]
        for kai in sorted({r["kai"] for r in mock if r["set"].isdigit() and int(r["set"]) == g}):
            rs = [r for r in mock if int(r["set"]) == g and r["kai"] == kai]
            for f in grade_fields(g):
                m = re.fullmatch(r"(\d+)問", mix.get(FIELD_SLUG[f], ""))
                if not m:
                    continue  # 実技（製図）など、過去問形式（筆記）に含めない科目
                want = int(m.group(1))
                got = sum(1 for r in rs if r["field"] == f)
                if got != want:
                    errs.append(f"{KAKO} {GRADE_NAME[g]} 第{kai}回の「{FIELD_NAME[f]}」が{got}問です（本番は{want}問）")
            nos = sorted(int(r["no"]) for r in rs)
            if nos != list(range(1, len(rs) + 1)):
                errs.append(f"{KAKO} {GRADE_NAME[g]} 第{kai}回の問番号が1からの連番ではありません")
    if errs:
        raise SystemExit("\n".join(errs))
    return ichi, prac, mock


def prac_grade(r: dict) -> int:
    return FIELD_GRADE[r["field"]]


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
<link rel="icon" href="{p}favicon.ico" sizes="48x48">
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
.kk-level{{display:inline-block;padding:0 .6em;border-radius:999px;font-size:.85em;font-weight:600;border:1px solid currentColor}}
.kk-level--0{{color:#4a7a52}}.kk-level--1{{color:{ACCENT}}}.kk-level--2{{color:#a0522d}}
.q-source{{margin-top:1em;font-size:.92em;color:var(--text2,#555)}}
.kk-mix{{width:100%;border-collapse:collapse;font-size:.9em}}.kk-mix th,.kk-mix td{{padding:.35em .3em;border-bottom:1px solid #e5e5e5;text-align:right}}.kk-mix tbody th,.kk-mix thead th:first-child{{text-align:left;font-weight:500}}
.kk-mix--text td{{text-align:left}}
.seo-info-table th{{white-space:nowrap;vertical-align:top;padding-right:.8em}}
.kk-tm{{max-width:1080px;margin:0 auto;padding:6px 16px 14px;font-size:11px;line-height:1.6;color:var(--text3,#777)}}</style>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<link rel="manifest" href="{p}manifest.webmanifest">
</head>
<body class="q-static-page site-shell-column-page">
<div class="site-page-wrap">
<header class="topnav site-shell-header">
  <div class="topnav-inner">
    <a class="topnav-logo" href="{p}index.html" aria-label="{esc(BRAND)}のトップへ">
      <div class="topnav-logo-mark logo-mark--narrow" aria-hidden="true"><span class="logo-mark-line">{esc(CFG['brandLogoTop'])}</span><span class="logo-mark-line logo-mark-line--sub">{esc(CFG['brandLogoBottom'])}</span></div>
      <span class="topnav-logo-stack"><span class="topnav-logo-text">{esc(BRAND)}</span><span class="topnav-logo-sub">{esc(EXAM_FULL)}</span></span>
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
      <a href="{p}kakomon/index.html">過去問対策</a>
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


MODES = [("kakomon", "過去問形式"), ("practice", "実践演習"), ("ichimon", "一問一答")]


def tabs(current: str, g: int) -> str:
    lis = []
    hrefs = {"kakomon": grade_hub(g), "practice": prac_index(g), "ichimon": ichi_index(g)}
    for key, label in MODES:
        href = hrefs[key]
        if key == current:
            lis.append(f'<li class="q-hub-tab is-current" data-mode="{key}"><span class="q-hub-tab-label" aria-current="page">{label}</span></li>')
        else:
            lis.append(f'<li class="q-hub-tab" data-mode="{key}"><a class="q-hub-tab-label" href="/{href}">{label}</a></li>')
    return f'<nav class="q-hub-links q-hub-links--tabs" aria-label="問題タイプ"><ul class="q-hub-tabs-list">{"".join(lis)}</ul></nav>'


def style_note(fid: str) -> str:
    """本番の答え方との関係（筆記は本番と同じ四肢択一式）。"""
    return (f"本番の筆記と同じ四肢択一式の問題です。問題は{LAW_DATE}に施行されている法令に基づいています。"
            "実技（鑑別等）は、本番では写真・イラストなどを見て書いて答えます。")


# 過去問形式の問題がある科目（main で設定する。製図対策など、過去問形式のない科目は科目別の過去問ページを作らない）
KAKO_FIELDS: set[str] = set()


def kakomon_band(depth: int, field: str) -> str:
    """一問一答・実践演習のページから、科目別の過去問ページと過去問対策の入口へつなぐ。"""
    p = rel(depth)
    fname = FIELD_NAME[field]
    g = FIELD_GRADE[field]
    ex = exam_g(g)
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(ex)}の過去問対策</h2>
<p>消防試験研究センターは過去の試験問題の一部だけを公開しています。このサイトでは、本番の筆記と同じ科目・問題数の並びで作った<strong>過去問形式のオリジナル問題</strong>を全問解説・根拠つきで無料公開しています。</p>
<ul>
{f'<li><a href="{p}{field_path(field)}">{esc(ex)}の過去問（{esc(fname)}）</a></li>' if field in KAKO_FIELDS else ""}
<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策（過去問形式の問題・公式の過去問の入手方法・勉強法）</a></li>
</ul>
</aside>"""


def level_badge(r: dict) -> str:
    lv = r.get("level", "")
    return f'<span class="kk-level kk-level--{LEVELS.index(lv)}" title="{esc(LEVEL_NOTE[lv])}">{esc(lv)}</span>' if lv in LEVELS else ""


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
<p class="q-solve-cta-text">読むだけで終えず、実際に解くと覚えやすくなります。「{esc(FIELD_NAME[field])}」を中心に、{mode_label}をこのまま続けて力試ししましょう。</p>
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
    return f'<section class="q-block q-similar" aria-labelledby="q-similar-h"><h2 id="q-similar-h" class="q-h2">同じ科目の問題</h2><ul class="q-similar-list">{lis}</ul></section>'


def write(path: str, text: str) -> None:
    out = DIST / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")


def topic(r: dict) -> str:
    """題名に使う論点（CSV の key 列）。"""
    return r["key"]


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
    """科目順に並べ、科目内は○と×が偏らないよう比率に応じて交互に並べる（URLの番号は変えない）。"""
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
    for g in GRADE_IDS:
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
            desc = f"{ex}の一問一答（{fname}）。{short(r['statement'], 80)} ○か×かを答え、解説と根拠を確認できます。"
            prev = (ichi_path(rows[i - 1]), short(rows[i - 1]["statement"], 26)) if i > 0 else None
            nxt = (ichi_path(rows[i + 1]), short(rows[i + 1]["statement"], 26)) if i + 1 < len(rows) else None
            sims = [(prac_path(p), p["stem"]) for p in prac if p["field"] == r["field"]][:4]
            crumbs = [(list_label, ichi_index(g)), (short(r['statement'], 30), None)]
            body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("ichimon", g)}
<p class="q-meta-line">一問一答 · {esc(gname)} · {esc(fname)}</p>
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
            secs.append(f'<section class="q-block" id="{FIELD_SLUG[fid]}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
        n_f = len([f for f in grade_fields(g) if any(r["field"] == f for r in rows)])
        title = fit_title(f"{ex} 一問一答 {len(rows)}問", "科目別・解説つき・無料", BRAND)
        desc = (f"{ex}の過去問対策に使える一問一答{len(rows)}問を{n_f}科目に分けて掲載。"
                "法令・規格の数値や構造・点検の知識を1文ずつ○×で確認できます。全問解説・根拠つき。")
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("ichimon", g)}
<h1 class="q-h1">{esc(ex)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、センターが公開している過去の試験問題ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("ichimondou", g)}">{esc(gname)}の一問一答を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
{about_block()}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def about_block() -> str:
    a = CFG["seoAbout"]
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in a["facts"])
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(ans)}</dd>" for q, ans in a["faq"])
    return f"""<section class="q-block"><h2 class="q-h2">{esc(EXAM_FULL)}とは</h2>
<p>{esc(a['overview'])}</p>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験の最新情報は{org_ref()}で確認してください。</p>
</section>
<section class="q-block"><h2 class="q-h2">{esc(a['faqHeading'])}</h2><dl>{faq}</dl></section>"""


# ---------------------------------------------------------------- 択一（実践演習・過去問形式）
def choice_body(r: dict) -> str:
    return "".join(f'<li class="q-opt"><span class="q-opt-num">（{k}）</span> {esc(r["opt" + str(k)])}</li>' for k in range(1, N_OPT + 1))


def choice_page(r: dict, *, path: str, depth: int, mode: str, mode_label: str, anchor: str, list_href: str,
                list_label: str, h1: str, title: str, desc: str, prev, nxt, sims, crumbs=None) -> str:
    opts = choice_body(r)
    g = FIELD_GRADE[r["field"]]
    crumbs = crumbs or [(list_label, list_href), (h1, None)]
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs(mode, g)}
<p class="q-meta-line">{mode_label} · {esc(GRADE_NAME[g])} · {esc(FIELD_NAME[r['field']])} · {level_badge(r)}</p>
<h1 class="q-h1">{esc(h1)}</h1>
<section class="q-block" aria-labelledby="q-stem-h">
<h2 id="q-stem-h" class="q-h2">問題</h2>
<div class="q-stem"><p>{esc(r['stem'])}</p></div>
</section>
<section class="q-block" aria-labelledby="q-opts-h">
<h2 id="q-opts-h" class="q-h2">選択肢</h2>
<ol class="q-opts">{opts}</ol>
</section>
<details class="q-block q-answer-acc">
<summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body">
<section class="q-answer" aria-labelledby="q-ans-h"><h2 id="q-ans-h" class="q-h2">正答</h2><p>正答は <strong>（{r['ans']}）{esc(r['opt' + r['ans']])}</strong> です。</p></section>
<section aria-labelledby="q-exp-h"><h2 id="q-exp-h" class="q-h2">解説</h2>
<div class="q-exp"><section class="q-exp-section"><p>{nl2br(r['explanation'])}</p></section></div></section>
{source_html(r)}
</div>
</details>
<p class="site-page-note">{esc(style_note(r['field']))}</p>
{cta(depth, mode_label, anchor, list_href, r['field'])}
{seq_nav(depth, prev, nxt)}
{similar(depth, sims)}
{kakomon_band(depth, r['field']) if mode != "kakomon" else ""}
</main>
"""
    return head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth)


def prac_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (FIELD_ORDER.index(r["field"]), int(r["no"])))


def prac_path(r: dict) -> str:
    return f"q/practice/{GRADE_SLUG[prac_grade(r)]}/p{int(r['no'])}/index.html"


def build_practice(prac: list[dict]) -> None:
    for g in GRADE_IDS:
        rows = prac_sorted([r for r in prac if prac_grade(r) == g])
        if not rows:
            continue
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        list_label = f"{gname}の実践演習一覧"
        for i, r in enumerate(rows):
            fname = FIELD_NAME[r["field"]]
            k = int(r["no"])
            h1 = f"{ex} 実践演習 第{k}問（{fname}）"
            prev = (prac_path(rows[i - 1]), f"第{rows[i - 1]['no']}問") if i > 0 else None
            nxt = (prac_path(rows[i + 1]), f"第{rows[i + 1]['no']}問") if i + 1 < len(rows) else None
            sims = [(prac_path(p), p["stem"]) for p in rows if p["field"] == r["field"] and p is not r][:4]
            path = prac_path(r)
            write(path, choice_page(
                r, path=path, depth=path.count("/"), mode="practice", mode_label="実践演習", anchor=anchor_g("orig", g),
                list_href=prac_index(g), list_label=list_label, h1=h1,
                title=f"{ex} 実践演習 第{k}問：{topic(r)}（{fname}）｜{BRAND}",
                desc=f"{ex}の実践演習 第{k}問（{fname}）。{short(r['stem'], 70)} 選択肢・解説・根拠を掲載。",
                prev=prev, nxt=nxt, sims=sims))
        path = prac_index(g)
        depth = path.count("/")
        secs = []
        for fid in grade_fields(g):
            items = [r for r in rows if r["field"] == fid]
            if not items:
                continue
            lis = "".join(
                f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{prac_path(r)}"><span class="q-similar-text">第{r["no"]}問　{level_badge(r)}　{esc(topic(r))}</span></a></li>'
                for r in items)
            secs.append(f'<section class="q-block" id="{FIELD_SLUG[fid]}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
        mix = "・".join(f"{FIELD_NAME[f]}{sum(1 for r in rows if r['field'] == f)}" for f in grade_fields(g))
        title = fit_title(f"{ex} 実践演習 {len(rows)}問", "四肢択一・科目別・解説つき・無料", BRAND)
        desc = fit_desc(f"{ex}の過去問対策に使える実践演習{len(rows)}問を科目別に掲載。"
                        f"科目ごとの問題数（{mix}問）の四肢択一問題で、全問に解説と根拠つき。",
                        f"{ex}の過去問対策に使える実践演習{len(rows)}問を科目別に掲載。"
                        "四肢択一問題で、全問に解説と根拠つき・無料。")
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("practice", g)}
<h1 class="q-h1">{esc(ex)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、センターが公開している過去の試験問題ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("orig", g)}">{esc(gname)}の実践演習を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def kako_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (GRADE_IDS.index(int(r["set"])), int(r["kai"]), int(r["no"])))


def kako_path(r: dict) -> str:
    return f"kakomon/{GRADE_SLUG[int(r['set'])]}/{int(r['kai'])}/q{int(r['no']):02d}/index.html"


def kako_label(r: dict) -> str:
    """「第1回 問5」"""
    return f"第{int(r['kai'])}回 問{int(r['no'])}"


def field_path(fid: str) -> str:
    return f"kakomon/{GRADE_SLUG[FIELD_GRADE[fid]]}/{FIELD_SLUG[fid]}/index.html"


def kako_items(depth: int, rows: list[dict], with_kai: bool = True) -> str:
    p = rel(depth)
    return "".join(
        f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{kako_path(r)}"><span class="q-similar-text">'
        f'{kako_label(r) if with_kai else "問" + r["no"]}　{level_badge(r)}　{esc(topic(r))}</span></a></li>'
        for r in rows)


def kako_inline(depth: int, r: dict) -> str:
    """科目別・回ごとのページに載せる問題（問題文・選択肢・正答と解説の開閉）。"""
    opts = choice_body(r)
    return f"""<section class="q-block">
<h3 class="q-h2">{kako_label(r)}　{level_badge(r)}　<a href="{rel(depth)}{kako_path(r)}">{esc(topic(r))}</a></h3>
<div class="q-stem"><p>{nl2br(r['stem'])}</p></div>
<ol class="q-opts">{opts}</ol>
<details class="q-answer-acc"><summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body"><p>正答は <strong>（{r['ans']}）{esc(r['opt' + r['ans']])}</strong> です。</p><p>{nl2br(r['explanation'])}</p>{source_html(r)}</div></details>
</section>"""


def build_kakomon_questions(mock: list[dict], prac: list[dict]) -> None:
    for g in GRADE_IDS:
        rows = kako_sorted([r for r in mock if int(r["set"]) == g])
        ex = exam_g(g)
        for i, r in enumerate(rows):
            fid = r["field"]
            fname = FIELD_NAME[fid]
            kai = int(r["kai"])
            path = kako_path(r)
            depth = path.count("/")
            h1 = f"{ex} {KAKO} {kako_label(r)}（{fname}）"
            prev = (kako_path(rows[i - 1]), kako_label(rows[i - 1])) if i > 0 else None
            nxt = (kako_path(rows[i + 1]), kako_label(rows[i + 1])) if i + 1 < len(rows) else None
            sims = [(kako_path(m), f"{kako_label(m)}　{topic(m)}") for m in rows if m["field"] == fid and m is not r][:3]
            sims += [(prac_path(m), f"実践演習　{topic(m)}") for m in prac if m["field"] == fid][:2]
            crumbs = [("過去問対策", "kakomon/index.html"), (f"{GRADE_NAME[g]}の過去問", grade_hub(g)),
                      (f"第{kai}回", kai_hub(g, kai)), (f"問{r['no']}", None)]
            write(path, choice_page(
                r, path=path, depth=depth, mode="kakomon", mode_label=KAKO, anchor=anchor_g("past", g),
                list_href=kai_hub(g, kai), list_label=f"第{kai}回の問題一覧", h1=h1,
                title=f"{exam_gs(g)}の過去問形式 {kako_label(r)}：{topic(r)}（{fname}）｜{BRAND}",
                desc=f"{EXAM_FULL}{GRADE_NAME[g]}の過去問形式 {kako_label(r)}・{fname}。{short(r['stem'], 60)} 正答・解説・根拠つき。",
                prev=prev, nxt=nxt, sims=sims, crumbs=crumbs))


def build_kakomon_kai(mock: list[dict]) -> None:
    """回ごとの一覧（kakomon/<区分>/<回>/）。本番と同じ問題の並びで、問題・正答・解説をまとめて載せる。"""
    for g in GRADE_IDS:
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        kais = kai_list(mock, g)
        for kai in kais:
            rows = kako_sorted([r for r in mock if int(r["set"]) == g and int(r["kai"]) == kai])
            path = kai_hub(g, kai)
            depth = path.count("/")
            p = rel(depth)
            crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", grade_hub(g)), (f"第{kai}回", None)]
            title = f"{exam_gs(g)}の過去問形式 第{kai}回（筆記{len(rows)}問・解説つき）｜{BRAND}"
            desc = fit_desc(f"{ex}の過去問形式 第{kai}回。本番の筆記と同じ科目・問題数（{GRADE_INFO[g]['examOrder'].split('と、')[0]}）の"
                            f"四肢択一{len(rows)}問を、正答・解説・根拠つきで無料公開。",
                            f"{ex}の過去問形式 第{kai}回。本番の筆記と同じ科目・問題数の"
                            f"四肢択一{len(rows)}問を、正答・解説・根拠つきで無料公開。")
            secs = []
            for f in grade_fields(g):
                items = [r for r in rows if r["field"] == f]
                if items:
                    secs.append(f'<h2 class="q-h2" id="{FIELD_SLUG[f]}">{esc(FIELD_NAME[f])}（{len(items)}問）</h2>'
                                + "".join(kako_inline(depth, r) for r in items))
            others = "".join(f'<li><a href="{p}{kai_hub(g, k)}">{esc(ex)} 過去問形式 第{k}回</a></li>' for k in kais if k != kai)
            item_ld = {"@type": "ItemList", "name": f"{ex} 過去問形式 第{kai}回", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": f"{kako_label(r)} {topic(r)}",
                 "url": f"{ORIGIN}/{kako_path(r)}".replace("/index.html", "/")} for i, r in enumerate(rows)]}
            body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)} 過去問形式 第{kai}回</h1>
<p>{esc(gname)}の本番の筆記と同じ科目・問題数の並びで作った、<strong>過去問形式のオリジナル問題（{len(rows)}問）</strong>です。本番と同じ四肢択一式で、問題は{esc(LAW_DATE)}に施行されている法令に基づいています。センターが公開している過去の試験問題ではありません。</p>
<p class="site-page-note">合格の目安：科目ごとに40％以上、かつ全体で60％以上（{len(rows)}問中{-(-len(rows) * 6 // 10)}問以上）。本番の試験時間は{esc(GRADE_INFO[g]["examTime"])}で、実技（鑑別等）もあります。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#{anchor_g('past', g)}">学習アプリで過去問形式を解く ▶</a>
</div>
{''.join(secs)}
<section class="q-block">
<h2 class="q-h2">ほかの回・関連ページ</h2>
<ul>{others}<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策（全科目・勉強法・よくある質問）</a></li></ul>
</section>
</main>
"""
            write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[item_ld]) + body + foot(depth))


def field_points(fid: str) -> list[str]:
    """科目の要点。区分ごとの要点（"<区分のslug>/<科目のslug>"）があればそれを使う。"""
    fp = CFG["fieldPoints"]
    return fp.get(f"{GRADE_SLUG[FIELD_GRADE[fid]]}/{FIELD_SLUG[fid]}") or fp[FIELD_SLUG[fid]]


def build_kakomon_fields(mock: list[dict], prac: list[dict], ichi: list[dict]) -> None:
    for fid in FIELD_ORDER:
        g = FIELD_GRADE[fid]
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        fname = FIELD_NAME[fid]
        rows = kako_sorted([r for r in mock if r["field"] == fid])
        if not rows:
            continue
        path = field_path(fid)
        depth = path.count("/")
        p = rel(depth)
        n_p = sum(1 for r in prac if r["field"] == fid)
        n_i = sum(1 for r in ichi if r["field"] == fid)
        title = fit_title(f"{exam_gs(g)}の過去問（{fname}）", "問題と解説・要点まとめ", BRAND)
        desc = fit_desc(f"{ex}の過去問（{fname}）の対策。"
                        f"本番と同じ四肢択一式のオリジナル問題{len(rows)}問を正答・解説・根拠つきで掲載し、要点もまとめています。",
                        f"{ex}の過去問（{fname}）の対策。四肢択一式のオリジナル問題{len(rows)}問を正答・解説・根拠つきで掲載。")
        points = "".join(f"<li>{esc(t)}</li>" for t in field_points(fid))
        others = "".join(f'<li><a href="{p}{field_path(o)}">{esc(ex)}の過去問（{esc(FIELD_NAME[o])}）</a></li>'
                         for o in grade_fields(g) if o != fid and any(r["field"] == o for r in mock))
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", grade_hub(g)), (f"{fname}の過去問", None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問（{esc(fname)}）</h1>
<p>このページでは{esc(gname)}の「{esc(fname)}」について、本番に合わせて作った<strong>過去問形式の問題</strong>と、押さえておきたい要点をまとめています。本番の出題数は1回{esc(GRADE_INFO[g]['examMix'][FIELD_SLUG[fid]])}です。問題は編集部が作成したオリジナル問題で、センターが公開している過去の試験問題ではありません。</p>
<p class="site-page-note">{esc(style_note(fid))}</p>
<section class="q-block" aria-labelledby="k-pt">
<h2 id="k-pt" class="q-h2">{esc(fname)}の要点</h2>
<ul>{points}</ul>
</section>
<section aria-labelledby="k-q">
<h2 id="k-q" class="q-h2">{esc(fname)}の過去問形式の問題（{len(rows)}問）</h2>
{''.join(kako_inline(depth, r) for r in rows)}
</section>
<section class="q-block" aria-labelledby="k-more">
<h2 id="k-more" class="q-h2">この科目をさらに演習する</h2>
<ul>
<li><a href="{p}{prac_index(g)}#{FIELD_SLUG[fid]}">実践演習（{esc(fname)}・{n_p}問）</a></li>
<li><a href="{p}{ichi_index(g)}#{FIELD_SLUG[fid]}">一問一答（{esc(fname)}・{n_i}問）</a></li>
<li><a href="{p}index.html#{anchor_g('past', g)}">学習アプリで過去問形式の問題を続けて解く</a>（間違えた問題は「復習」で解き直せます）</li>
</ul>
</section>
<section class="q-block" aria-labelledby="k-oth">
<h2 id="k-oth" class="q-h2">{esc(gname)}のほかの科目の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策（全科目・公式の過去問の公開状況・勉強法）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 過去問対策の入口（「過去問」で検索する人向け）
def official_kakomon_html() -> str:
    """公式の過去問の公開状況（リンクの設定が無効なときは文字だけで案内する）。"""
    k = CFG["officialPastExams"]
    lis = "".join(f"<li><strong>{esc(t)}</strong>：{esc(d)}</li>" for t, d in k["items"])
    return f"""<p>{esc(k['lead'])}</p>
<ul>{lis}</ul>
<p class="site-page-note">{esc(k['note'])}最新の公開状況は{org_ref()}で確認してください。</p>"""


def grade_mix_table(g: int, mock: list[dict], prac: list[dict], ichi: list[dict], depth: int) -> str:
    p = rel(depth)
    info = GRADE_INFO[g]
    rows = "".join(
        f'<tr><th><a href="{p}{field_path(f) if any(r["field"] == f for r in mock) else prac_index(g) + "#" + FIELD_SLUG[f]}">{esc(FIELD_NAME[f])}</a></th>'
        f'<td>{esc(info["examMix"].get(FIELD_SLUG[f], "—"))}</td>'
        f'<td>{sum(1 for r in mock if r["field"] == f)}問</td><td>{sum(1 for r in prac if r["field"] == f)}問</td>'
        f'<td>{sum(1 for r in ichi if r["field"] == f)}問</td></tr>' for f in grade_fields(g))
    return (f'<table class="kk-mix"><thead><tr><th>科目</th><th>本番の<br>問題数</th><th>過去問<br>形式</th><th>実践<br>演習</th><th>一問<br>一答</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def faq_ld(faq: list[tuple[str, str]]) -> dict:
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """全区分の入口（kakomon/）。"""
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    gs = [g for g in GRADE_IDS if any(int(r["set"]) == g for r in mock)]
    n_m = len(mock)
    title = fit_title(f"{EXAM} 過去問", f"{KINDS_LABEL}の公開状況と過去問形式{n_m}問（無料・解説つき）", BRAND)
    desc = (f"{EXAM}の過去問は、消防試験研究センターが一部だけを公開しています。公開状況と、{KINDS_LABEL}の"
            f"過去問形式{n_m}問・実践演習{len(prac)}問・一問一答{len(ichi)}問（全問解説・根拠つき・無料）をまとめました。")
    grade_links = "".join(
        f'<li><a href="{p}{grade_hub(g)}">{esc(exam_gs(g))}（{esc(GRADE_NAME[g])}・{esc(GRADE_INFO[g]["equipment"])}）の過去問'
        f'（過去問形式{len(kai_list(mock, g))}回分・{sum(1 for r in mock if int(r["set"]) == g)}問）</a>：'
        f'<a href="{p}{prac_index(g)}">実践演習{sum(1 for r in prac if prac_grade(r) == g)}問</a>・'
        f'<a href="{p}{ichi_index(g)}">一問一答{sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)}問</a>もあります。</li>'
        for g in gs)
    faq = CFG["kakomonFaq"]
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in faq)
    item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問（区分別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": f"{exam_gs(g)}（{GRADE_NAME[g]}）の過去問",
         "url": f"{ORIGIN}/{grade_hub(g)}".replace("/index.html", "/")} for i, g in enumerate(gs)]}
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])
    grades_tbl = "".join(f"<tr><th>{esc(n)}</th><td>{esc(c)}</td><td>{esc(w)}</td></tr>" for n, c, w in CFG["gradeTable"])
    t = date.today()
    first = gs[0]
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon", first)}
<h1 class="q-h1">{esc(EXAM)}の過去問対策（{esc(KINDS_LABEL)}）</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">結論：公式の過去問は一部だけ公開されています</h2>
{official_kakomon_html()}
<p>このサイトでは、本番の筆記と同じ科目・問題数の並びで作った<strong>過去問形式のオリジナル問題</strong>と、実践演習・一問一答を全問解説・根拠つきで無料公開しています。公開されている過去の問題で本番の問い方をつかみ、このサイトの問題で科目ごとの練習量を増やす使い方を想定しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}{grade_hub(first)}">{esc(exam_gs(first))}の過去問形式を見る ▶</a>
</div>
</section>

<section class="q-block" aria-labelledby="k-grade">
<h2 id="k-grade" class="q-h2">区分別の過去問対策</h2>
<p>現在は{'・'.join(GRADE_NAME[g] for g in gs)}に対応しています。受験者数・合格率は、区分ごとの過去問対策のページにまとめています。ほかの類は、受験者の多い順に追加する予定です。</p>
<ul>{grade_links}</ul>
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">{esc(EXAM_FULL)}の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<h3 class="q-h2">免状の種類と、工事・整備ができる設備</h3>
<table class="kk-mix kk-mix--text"><thead><tr><th>免状の種類</th><th>対象の設備</th><th>できること</th></tr></thead><tbody>{grades_tbl}</tbody></table>
<p class="site-page-note">{esc(CFG['gradeTableNote'])}試験日程・受験手続は都道府県（センターの支部）ごとに異なります。受験前に{org_ref()}で必ず確認してください。</p>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問の使い方と勉強法</h2>
<ol>{''.join(f'<li>{esc(s)}</li>' for s in CFG['studySteps'])}</ol>
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(EXAM)}試験の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">このサイトの問題について</h2>
<p>掲載している問題は、消防法・消防法施行令・消防法施行規則・規格省令（e-Gov法令検索で確認）と消防庁告示などの公開資料をもとに、編集部が作成したオリジナル問題です。法令は{esc(LAW_DATE)}に施行されているものに基づきます。センターが公開している過去の試験問題を転載・改変したものではありません。詳しくは<a href="{p}about.html">このサイトについて</a>をご覧ください。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld(faq), item_ld]) + with_related(body, depth) + foot(depth))


def kanb_link(g: int, depth: int) -> str:
    """区分の入口から鑑別対策へ案内する（鑑別の問題があるときだけ）。"""
    if not (DATA / "kanbetsu.csv").exists() or not any(int(r["set"]) == g for r in read_csv("kanbetsu.csv")):
        return ""
    n = sum(1 for r in read_csv("kanbetsu.csv") if int(r["set"]) == g)
    return (f'<section class="q-block" aria-labelledby="g-kb"><h2 id="g-kb" class="q-h2">{esc(GRADE_NAME[g])}の実技（鑑別等）対策</h2>'
            f'<p>本番の鑑別は写真で出題される記述式です。このサイトでは文章と一般的な形の線画で練習できます。</p>'
            f'<p><a href="{rel(depth)}{kanb_hub(g)}">{esc(exam_g(g))}の鑑別対策（記述式{n}問・解答例と採点の要点つき）</a></p></section>')


def build_kakomon_grade_hubs(mock: list[dict], prac: list[dict], ichi: list[dict]) -> None:
    for g in GRADE_IDS:
        rows = kako_sorted([r for r in mock if int(r["set"]) == g])
        if not rows:
            continue
        info = GRADE_INFO[g]
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        path = grade_hub(g)
        depth = path.count("/")
        p = rel(depth)
        n = len(rows)
        kais = kai_list(mock, g)
        fids = [f for f in grade_fields(g) if any(r["field"] == f for r in rows)]   # 過去問形式の問題がある科目（製図対策などは除く）
        n_p = sum(1 for r in prac if prac_grade(r) == g)
        n_i = sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)
        title = fit_title(f"{exam_gs(g)} 過去問（{gname}）", f"過去問形式{len(kais)}回分{n}問・公開状況（無料・解説つき）", BRAND)
        desc = fit_desc(f"{exam_gs(g)}（{gname}・{info['equipment']}）の過去問対策。公式の過去問の公開状況と、"
                        f"本番と同じ科目・問題数の過去問形式{len(kais)}回分{n}問、実践演習{n_p}問・一問一答{n_i}問を全問解説つきで無料公開。",
                        f"{exam_gs(g)}（{gname}）の過去問対策。公式の過去問の公開状況と、"
                        f"本番と同じ科目・問題数の過去問形式{len(kais)}回分{n}問、実践演習{n_p}問・一問一答{n_i}問を全問解説つきで無料公開。")
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", None)]
        field_links = "".join(f'<li><a href="{p}{field_path(f)}">{esc(ex)}の過去問（{esc(FIELD_NAME[f])}）</a></li>' for f in fids)
        kai_links = "".join(
            f'<li><a href="{p}{kai_hub(g, k)}">過去問形式 第{k}回（{sum(1 for r in rows if int(r["kai"]) == k)}問）</a></li>' for k in kais)
        secs = []
        for k in kais:
            items = [r for r in rows if int(r["kai"]) == k]
            secs.append(f"""<section class="q-block" id="kai{k}">
<h3 class="q-h2"><a href="{p}{kai_hub(g, k)}">第{k}回（{len(items)}問）</a></h3>
<ul class="q-similar-list">{kako_items(depth, items)}</ul>
</section>""")
        faq = [(q.replace("{grade}", gname), a.replace("{grade}", gname)) for q, a in info["faq"]]
        faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in faq)
        ld_items = [(f"{ex} 過去問形式 第{k}回", kai_hub(g, k)) for k in kais] + \
                   [(f"{ex}の過去問（{FIELD_NAME[f]}）", field_path(f)) for f in fids]
        item_ld = {"@type": "ItemList", "name": f"{ex}の過去問（回別・科目別）", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name,
             "url": f"{ORIGIN}/{u}".replace("/index.html", "/")} for i, (name, u) in enumerate(ld_items)]}
        study = "".join(f"<li>{esc(t)}</li>" for t in info["study"])
        facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in info["facts"])
        t = date.today()
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(exam_gs(g))}（{esc(gname)}）の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="g-ans">
<h2 id="g-ans" class="q-h2">{esc(gname)}の過去問の公開状況とこのページの問題</h2>
{official_kakomon_html()}
<p>このページでは、{esc(gname)}の本番の筆記と同じ科目・問題数の並び（{esc(info['examOrder'])}）で作った<strong>過去問形式のオリジナル問題{len(kais)}回分（{n}問）</strong>を、全問解説・根拠つきで無料公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#{anchor_g('past', g)}">{esc(gname)}の過去問形式を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#g-list">問題の一覧を見る</a>
</div>
</section>

<section class="q-block" aria-labelledby="g-kai">
<h2 id="g-kai" class="q-h2">回ごとの過去問形式（本番1回分の並び）</h2>
<ul>{kai_links}</ul>
</section>

<section class="q-block" aria-labelledby="g-exam">
<h2 id="g-exam" class="q-h2">{esc(gname)}の試験の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
</section>

<section class="q-block" aria-labelledby="g-mix">
<h2 id="g-mix" class="q-h2">{esc(gname)}の試験科目と問題数</h2>
<p>{esc(info['mixNote'])}</p>
{grade_mix_table(g, mock, prac, ichi, depth)}
<p class="site-page-note">科目と問題数は、消防試験研究センターの受験案内（試験科目及び問題数）で確認したものです。</p>
</section>

{kanb_link(g, depth)}
<section class="q-block" aria-labelledby="g-field">
<h2 id="g-field" class="q-h2">{esc(gname)}の科目別の過去問（要点まとめつき）</h2>
<ul>{field_links}</ul>
</section>

<section class="q-block" aria-labelledby="g-more">
<h2 id="g-more" class="q-h2">{esc(gname)}の一問一答・実践演習</h2>
<ul>
<li><a href="{p}{ichi_index(g)}">{esc(ex)}の一問一答（{n_i}問）</a> ・ <a href="{p}index.html#{anchor_g('ichimondou', g)}">学習アプリで解く</a></li>
<li><a href="{p}{prac_index(g)}">{esc(ex)}の実践演習（{n_p}問）</a> ・ <a href="{p}index.html#{anchor_g('orig', g)}">学習アプリで解く</a></li>
</ul>
</section>

<section aria-labelledby="g-list-h" id="g-list">
<h2 class="q-h2" id="g-list-h">{esc(gname)}の過去問形式の問題 一覧（全{n}問）</h2>
{''.join(secs)}
</section>

<section class="q-block" aria-labelledby="g-how">
<h2 id="g-how" class="q-h2">{esc(gname)}の勉強法</h2>
<ol>{study}</ol>
</section>

<section aria-labelledby="g-faq">
<h2 id="g-faq" class="q-h2">{esc(exam_gs(g))}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<p><a href="{p}kakomon/index.html">{esc(EXAM_FULL)}の過去問対策（全区分の案内・試験の概要）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[faq_ld(faq), item_ld]) + body + foot(depth))


# ---------------------------------------------------------------- 実技（鑑別等）
KANBETSU_NOTE = ("本番の実技（鑑別等）は、写真・イラスト・図面などを見て、答えを書いて答える記述式です。"
                 "このサイトでは、写真の代わりに文章と自作の線画で出題しています。線画はメーカーの製品の形を写したものではなく、一般的な形で描いています。"
                 "本番の写真では、実物の色や形で見分ける力も問われるため、実物やセンターが公開している過去の問題の図もあわせて確認してください。")


def kanb_hub(g: int) -> str:
    return f"kakomon/{GRADE_SLUG[g]}/kanbetsu/index.html"


def kanb_path(r: dict) -> str:
    return f"kakomon/{GRADE_SLUG[int(r['set'])]}/kanbetsu/{r['id'].split('-')[-1]}/index.html"


def split_items(s: str) -> str:
    return "".join(f"<li>{esc(t.strip())}</li>" for t in s.split("／") if t.strip())


def kanb_figure(depth: int, r: dict) -> str:
    if not r["figure"]:
        return ""
    return (f'<figure class="sb-fig"><img src="{rel(depth)}assets/figures/{esc(r["figure"])}" alt="{esc(r["key"])}の線画（一般的な形）" '
            f'width="320" loading="lazy"><figcaption>図（一般的な形の線画。実際の製品の形とは異なります）</figcaption></figure>')


def build_kanbetsu(kanb: list[dict]) -> None:
    if not kanb:
        return
    src = ROOT / "figures"
    if src.exists():
        shutil.copytree(src, DIST / "assets" / "figures", dirs_exist_ok=True)
    style = ('<style>.sb-fig{margin:12px 0;padding:12px;border:1px solid #e5e5e5;border-radius:10px;background:#fff;text-align:center}'
             '.sb-fig img{max-width:100%;height:auto}.sb-fig figcaption{font-size:.85em;color:var(--text2,#555);margin-top:6px}.sb-kb ul{padding-left:1.4em}.sb-kb li{margin:.25em 0}</style>')
    for g in GRADE_IDS:
        rows = [r for r in kanb if int(r["set"]) == g]
        if not rows:
            continue
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        for i, r in enumerate(rows):
            path = kanb_path(r)
            depth = path.count("/")
            p = rel(depth)
            no = int(r["no"])
            crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", grade_hub(g)),
                      ("実技（鑑別等）", kanb_hub(g)), (f"第{no}問", None)]
            prev = (kanb_path(rows[i - 1]), f"第{rows[i - 1]['no']}問") if i > 0 else None
            nxt = (kanb_path(rows[i + 1]), f"第{rows[i + 1]['no']}問") if i + 1 < len(rows) else None
            title = f"{exam_gs(g)}の鑑別対策 第{no}問：{r['key']}（記述式・解答例つき）｜{BRAND}"
            desc = f"{EXAM_FULL}{gname}の実技（鑑別等）の練習問題 第{no}問。{short(r['question'], 60)} 解答例と採点の要点・根拠つき。"
            body = f"""<main class="q-static-main">
{style}
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<p class="q-meta-line">実技（鑑別等） · {esc(gname)} · 記述式</p>
<h1 class="q-h1">{esc(ex)} 鑑別対策 第{no}問（{esc(r['key'])}）</h1>
<section class="q-block" aria-labelledby="q-stem-h">
<h2 id="q-stem-h" class="q-h2">問題</h2>
{kanb_figure(depth, r)}
<div class="q-stem"><p>{esc(r['question'])}</p></div>
<p class="site-page-note">答えを紙に書いてから、解答例を開いて確かめましょう。</p>
</section>
<details class="q-block q-answer-acc">
<summary class="q-answer-acc-summary">解答例と採点の要点を表示</summary>
<div class="q-answer-acc-body sb-kb">
<section aria-labelledby="q-ans-h"><h2 id="q-ans-h" class="q-h2">解答例</h2><ul>{split_items(r['answers'])}</ul></section>
<section aria-labelledby="q-pt-h"><h2 id="q-pt-h" class="q-h2">採点の要点</h2><ul>{split_items(r['points'])}</ul></section>
{source_html(r)}
</div>
</details>
<p class="site-page-note">{esc(KANBETSU_NOTE)}</p>
{seq_nav(depth, prev, nxt)}
<section class="q-block"><p><a href="{p}{kanb_hub(g)}">{esc(ex)}の鑑別対策（全{len(rows)}問）</a> ・ <a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策</a></p></section>
</main>
"""
            write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))

        path = kanb_hub(g)
        depth = path.count("/")
        p = rel(depth)
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", grade_hub(g)), ("実技（鑑別等）", None)]
        title = f"{exam_gs(g)}の実技（鑑別）対策｜記述式の練習問題{len(rows)}問（解答例・採点の要点つき）｜{BRAND}"
        desc = (f"{EXAM_FULL}{gname}の実技（鑑別等）の対策。本番は写真などを見て書いて答える記述式です。"
                f"文章と一般的な形の線画で作った練習問題{len(rows)}問を、解答例・採点の要点・根拠つきで無料公開。")
        groups = []
        for k in range(0, len(rows), 5):
            part = rows[k:k + 5]
            lis = "".join(f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{kanb_path(r)}"><span class="q-similar-text">'
                          f'第{r["no"]}問　{"［図あり］" if r["figure"] else ""}{esc(r["key"])}</span></a></li>' for r in part)
            groups.append(f'<section class="q-block"><h3 class="q-h2">第{k // 5 + 1}組（本番1回分の5問）</h3><ul class="q-similar-list">{lis}</ul></section>')
        item_ld = {"@type": "ItemList", "name": f"{ex}の鑑別対策", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": f"第{r['no']}問 {r['key']}",
             "url": f"{ORIGIN}/{kanb_path(r)}".replace("/index.html", "/")} for i, r in enumerate(rows)]}
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(exam_gs(g))}（{esc(gname)}）の実技（鑑別等）対策</h1>
<section class="q-block" aria-labelledby="kb-about">
<h2 id="kb-about" class="q-h2">本番の鑑別とこのページの問題</h2>
<p><strong>本番の鑑別は写真で出題されます。</strong>写真・イラスト・図面などを見て、答えを書いて答える記述式で、{esc(gname)}では5問出題されます（消防試験研究センターの受験案内）。実技は60％以上の成績が必要です。</p>
<p><strong>このサイトでは、写真の代わりに文章と自作の線画で出題しています。</strong>線画はメーカーの製品の形を写したものではなく、一般的な形で描いています。本番の写真では実物の色や形で見分ける力も問われるため、実物やセンターが公開している過去の問題の図もあわせて確認してください。</p>
<p>問題はすべて編集部が作成したオリジナル問題で、センターが公開している過去の試験問題ではありません。各問に解答例・採点の要点・根拠（条文・告示）を付けています。採点の要点は編集部が根拠から作ったもので、本番の採点基準ではありません。</p>
</section>
{''.join(groups)}
<section class="q-block">
<h2 class="q-h2">筆記の対策</h2>
<ul>
<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策（過去問形式・科目別の要点）</a></li>
<li><a href="{p}{prac_index(g)}">{esc(ex)}の実践演習</a> ・ <a href="{p}{ichi_index(g)}">一問一答</a></li>
</ul>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[item_ld]) + body + foot(depth))


# ---------------------------------------------------------------- 学習アプリのデータ
def build_data_js(ichi: list[dict], prac: list[dict], mock: list[dict]) -> tuple[int, int, int]:
    rows = [{
        "id": r["id"], "field": r["field"], "statement": r["statement"],
        "correctAnswer": r["answer"] == "○", "exp": r["explanation"], "publicPath": ichi_path(r),
    } for r in ichi_sorted(ichi)]
    write("exam-site-data-ichimondou.js",
          "/* AUTO-GENERATED by tools/build.py — data/ichimon.csv を編集して再実行 */\n"
          f"window.ICHIMONDOU_ROWS = {json.dumps(rows, ensure_ascii=False, indent=2)};\n")

    pq = []
    for r in prac_sorted(prac):
        g = prac_grade(r)
        # id は区分ごとに分ける（区分を足しても番号がぶつからないように）
        pq.append({"id": 900000 + g * 1000 + int(r["no"]), "year": "orig", "num": int(r["no"]), "field": r["field"],
                   "text": r["stem"], "opts": [r[f"opt{k}"] for k in range(1, N_OPT + 1)], "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": prac_path(r)})
    write("exam-site-data-practice.js",
          "/* AUTO-GENERATED by tools/build.py — data/practice.csv を編集して再実行 */\n"
          f"const CSV_IMPORTED_PRACTICE_QUESTION_COUNT = {len(pq)};\n"
          f"const PRACTICE_QUESTIONS = {json.dumps({'1': pq, '2': [], '3': []}, ensure_ascii=False, indent=2)};\n")

    mq = []
    labels = {}
    for r in kako_sorted(mock):
        g, kai = int(r["set"]), int(r["kai"])
        y = past_year(g, kai)
        labels[str(y)] = KAKO_LABEL.format(grade=GRADE_NAME[g], kai=kai)
        mq.append({"id": y * 100 + int(r["no"]), "year": y, "num": int(r["no"]), "field": r["field"],
                   "text": r["stem"], "opts": [r[f"opt{k}"] for k in range(1, N_OPT + 1)], "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": kako_path(r)})
    write("exam-site-data-past.js",
          "// AUTO-GENERATED by tools/build.py — data/kakomon.csv を編集し再生成（過去問形式の問題。年度の代わりに「区分×10＋回」で管理）\n"
          f"const CSV_IMPORTED_PAST_YEAR_COUNT = {len(labels)};\n"
          f"const CSV_IMPORTED_YEAR_LABELS = {json.dumps(labels, ensure_ascii=False)};\n"
          'const CSV_IMPORTED_PRACTICE_POOL_YEARS = ["orig"];\n'
          f"const CSV_IMPORTED_QUESTIONS = {json.dumps(mq, ensure_ascii=False, indent=2)};\n\n"
          "if (typeof applyCsvImportedQuestions === 'function') {\n  applyCsvImportedQuestions();\n}\n")

    # 学習画面の科目の選択肢には区分名を付ける（区分が2つ以上になったときに見分けられるように）
    cfg = {k: v for k, v in CFG.items() if k not in ("seoAbout", "kakomonFaq", "fieldPoints", "grades", "officialPastExams",
                                                    "gradeTable", "studySteps", "officialLink")}
    cfg["fields"] = [dict(f, name=f"【{GRADE_NAME[FIELD_GRADE[f['id']]]}】{f['name']}" if len(GRADE_IDS) > 1 else f["name"])
                     for f in FIELDS]
    cfg["externalLinks"] = external_links()
    write("site-config.js", f"window.SITE_CONFIG = {json.dumps(cfg, ensure_ascii=False, indent=2)};\n")
    return len(rows), len(pq), len(mq)


def external_links() -> list[dict]:
    """関連リンク（センターのサイトはリンクの設定が有効なときだけ載せる）。"""
    out = []
    for l in CFG["externalLinks"]:
        if l.get("official") and not OFFICIAL_LINK:
            continue
        out.append(l)
    return out


# ---------------------------------------------------------------- 土台ページの差し替え
GLOBAL_REPLACE = [
    ("登録販売者試験の学習を支援する無料Webサイト「登録販売者対策マスター」の運営・編集主体。厚生労働省「試験問題の作成に関する手引き」に沿った実践演習と一問一答を制作・公開しています。", CFG["organizationDescription"]),
    ("tohan.shikaku-master.jp", DOMAIN),
    ('<span class="logo-mark-line">登録販売者</span>', f'<span class="logo-mark-line">{CFG["brandLogoTop"]}</span>'),
    ('title="登録販売者対策マスター">登販<', f'title="{BRAND}">{CFG["brandMark"]}<'),
    ("登録販売者対策マスター", BRAND),
    ("登録販売者対策サイト", f"{EXAM}対策サイト"),
    ("登録販売者対策のトップへ", f"{EXAM}対策のトップへ"),
    ("登録販売者試験", EXAM_FULL),
    ("登録販売者", EXAM),
    ("#2E7D5B", ACCENT),
    ("#2e7d5b", ACCENT),
]

# 学習アプリの「級を選ぶ」の部分（base/index.html の GRADE_LABEL から selectPastGrade まで）を、
# 区分（甲種・乙種の2段のタブ）と回を選ぶ作りに置き換える
APP_GRADE_JS = r"""/* shobo: 学習する区分（甲種・乙種と類）。一問一答・実践演習・過去問形式で共通にし、ブラウザに保存する。
   #past-g16・#orig-g16・#ichimondou-g16 のように区分を指定して開ける。
   過去問形式の year は「区分×10＋回」（乙種第6類の第1回＝161）。区分を選んでから回を選ぶ */
var GRADE_LABEL=__LABELS__;var GRADE_ORDER=__ORDER__;var GRADE_KIND=__KINDS__;
var studyGrade=(function(){var v=Number(_getItem('__P__study_grade'));return GRADE_LABEL[v]?v:__D__;})(), studyGradeHashUsed=false;
function studyGrades(){return [...new Set(FIELDS.map(f=>f.grade||__D__))].sort((a,b)=>GRADE_ORDER.indexOf(a)-GRADE_ORDER.indexOf(b));}
function fieldGrade(fid){const f=FIELDS.find(x=>x.id===fid);return f?(f.grade||__D__):__D__;}
function pastYearGrade(y){return Math.floor(Number(y)/10);}
function gradeKinds(){return [...new Set(studyGrades().map(g=>GRADE_KIND[g]))];}
function applyStudyGradeHash(){
  if(!studyGrades().includes(studyGrade)) studyGrade=studyGrades()[0]||__D__;
  if(studyGradeHashUsed)return; studyGradeHashUsed=true;
  const m=(location.hash||'').match(/^#(?:past|orig|ichimondou)-g(\d+)$/);
  if(m&&studyGrades().includes(Number(m[1]))){studyGrade=Number(m[1]);_setItem('__P__study_grade',String(studyGrade));}
}
function gradeCounts(g){
  const past=(typeof QUESTIONS!=='undefined'?QUESTIONS:[]).filter(q=>q&&typeof q.year==='number'&&pastYearGrade(q.year)===g).length;
  const prac=(typeof collectPracticeQuestionsFlat==='function'?collectPracticeQuestionsFlat():[]).filter(q=>q&&fieldGrade(q.field)===g).length;
  const ichi=(typeof ICHIMONDOU_ROWS!=='undefined'&&Array.isArray(ICHIMONDOU_ROWS)?ICHIMONDOU_ROWS:[]).filter(r=>fieldGrade(r.field)===g).length;
  return {past,prac,ichi};
}
function gradeTabsHTML(withCount){
  const gs=studyGrades(), kinds=gradeKinds();
  const btn=g=>{
    const n=withCount?gradeCounts(g):null;
    const sub=n?`<span class="grade-tab-n">${n.past+n.prac+n.ichi}問</span>`:'';
    const label=kinds.length>1?String(GRADE_LABEL[g]||g).replace(GRADE_KIND[g],''):(GRADE_LABEL[g]||g);
    return `<button type="button" class="grade-tab ${g===studyGrade?'on':''}" role="tab" aria-selected="${g===studyGrade}" data-grade="${g}" onclick="setStudyGrade(${g})">${label}${sub}</button>`;
  };
  if(kinds.length<=1) return gs.map(btn).join('');
  /* 甲種と乙種があるときは、上の段で種類、下の段で類を選ぶ */
  const cur=GRADE_KIND[studyGrade];
  const kindRow=kinds.map(k=>{const first=gs.includes(studyGrade)&&GRADE_KIND[studyGrade]===k?studyGrade:gs.find(g=>GRADE_KIND[g]===k);
    return `<button type="button" class="grade-tab ${k===cur?'on':''}" role="tab" aria-selected="${k===cur}" onclick="setStudyGrade(${first})">${k}</button>`;}).join('');
  return `<div class="grade-tabs" role="tablist" aria-label="種類">${kindRow}</div>`
    +`<div class="grade-tabs" role="tablist" aria-label="類" style="margin-top:6px">${gs.filter(g=>GRADE_KIND[g]===cur).map(btn).join('')}</div>`;
}
function renderGradeChips(){
  const gs=studyGrades(), two=gradeKinds().length>1;
  [['ichi-grade-chips-wrap','ichi-grade-chips',false],['orig-grade-chips-wrap','orig-grade-chips',false],['grade-chips-wrap','grade-chips',false],['home-grade-wrap','home-grade-tabs',true]].forEach(function(a){
    const w=document.getElementById(a[0]),c=document.getElementById(a[1]);
    if(c){c.innerHTML=gradeTabsHTML(a[2]);c.classList.toggle('grade-tabs',!two);}
    if(w){ if(a[0]==='home-grade-wrap') w.hidden=gs.length<=1; else w.style.display=gs.length>1?'':'none'; }
  });
  updateGradeModeStats();
}
function updateGradeModeStats(){
  if(studyGrades().length<=1)return;
  const n=gradeCounts(studyGrade), L=GRADE_LABEL[studyGrade]||'';
  const set=(id,t)=>{const el=document.getElementById(id); if(el) el.textContent=t;};
  set('mode-ichi-purpose',`${L}：隙間時間に知識を定着させたい（${n.ichi}問）`);
  set('mode-past-purpose',`${L}：本番と同じ科目の並びで解きたい（${n.past}問）`);
  set('mode-orig-purpose',`${L}：科目別に実力をつけたい（${n.prac}問）`);
}
function setStudyGrade(g){
  studyGrade=g; _setItem('__P__study_grade',String(g));
  pastGrade=g; quizState.fields=FIELDS.map(f=>f.id);
  origState.fields=FIELDS.filter(f=>(f.grade||__D__)===g).map(f=>f.id);
  buildIchiFieldChips(); buildYearGrid(); renderOrigPage(); renderGradeChips();
}
let pastGrade=null;
function buildYearGrid(){
  applyStudyGradeHash();
  pastGrade=studyGrade;
  const ys=getPastOnlyYearsSorted().filter(y=>pastYearGrade(y)===pastGrade).sort((a,b)=>a-b);
  quizState.years=[...ys];
  renderGradeChips();
  const grid=document.getElementById('year-grid'), kw=document.getElementById('kai-wrap');
  if(grid) grid.innerHTML=ys.map(y=>`<button type="button" class="year-btn on" id="yb${y}" onclick="toggleYear(${y})">${String(formatPastYearLabel(y)).replace(/^.*\s(第\d+回)$/,'$1')}</button>`).join('');
  if(kw) kw.style.display=ys.length>1?'':'none';
  buildFieldChips();
}
function selectPastGrade(y){ setStudyGrade(y); }"""

KAI_HTML = """      <div id="kai-wrap" style="display:none;margin-bottom:22px">
        <h2 class="section-label"><svg class="sec-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M4 6h16M4 12h16M4 18h10"/></svg>回を選ぶ（複数選べます）</h2>
        <div class="year-grid" id="year-grid"></div>
      </div>
"""


def app_grade_js() -> str:
    return (APP_GRADE_JS
            .replace("__LABELS__", json.dumps({str(g): GRADE_NAME[g] for g in GRADE_IDS}, ensure_ascii=False))
            .replace("__ORDER__", json.dumps(GRADE_IDS))
            .replace("__KINDS__", json.dumps({str(g): GRADE_KIND[g] for g in GRADE_IDS}, ensure_ascii=False))
            .replace("__P__", STORAGE_PREFIX)
            .replace("__D__", str(DEFAULT_GRADE)))


# 学習アプリ（base/index.html）の区分・保存名の決め打ちを、このサイトの設定に合わせて書き換える
# （「級を選ぶ」の関数群は app_grade_js() で丸ごと置き換えた後に、残りをここで書き換える）
def app_replacements() -> list[tuple[str, str, str]]:
    d = DEFAULT_GRADE
    return [
        ("if (/^#past-g\\d$/.test(hash))", "if (/^#past-g\\d+$/.test(hash))", "過去問形式の入口"),
        ("if (/^#orig-g\\d$/.test(hash))", "if (/^#orig-g\\d+$/.test(hash))", "実践演習の入口"),
        ("if (/^#ichimondou-g\\d$/.test(hash))", "if (/^#ichimondou-g\\d+$/.test(hash))", "一問一答の入口"),
        ("(f.grade||1)", f"(f.grade||{d})", "科目の級の既定値"),
        ("FIELDS.filter(f=>!(f.grade>1)||", f"FIELDS.filter(f=>!(f.grade&&f.grade!=={d})||", "成績表の科目"),
        (".replace(/^【.級】/,'')", ".replace(/^【[^】]*】/,'')", "科目名の級名を省く"),
        ("_getItem('exam_site_shell_v1')", f"_getItem('{STORAGE_PREFIX}exam_site_shell_v1')", "学習記録の保存名"),
        ("_setItem('exam_site_shell_v1'", f"_setItem('{STORAGE_PREFIX}exam_site_shell_v1'", "学習記録の保存名"),
        ("const SRS_KEY = 'exam_site_shell_srs_v1';", f"const SRS_KEY = '{STORAGE_PREFIX}exam_site_shell_srs_v1';", "復習の保存名"),
        ("const STATE_KEY='mocktest_state_v1';", f"const STATE_KEY='{STORAGE_PREFIX}mocktest_state_v1';", "模試の保存名"),
        ("const HIST_KEY='mocktest_history_v1';", f"const HIST_KEY='{STORAGE_PREFIX}mocktest_history_v1';", "模試の保存名"),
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


def index_seo_head(n_ichi: int, n_prac: int, n_mock: int) -> tuple[str, str]:
    gs = "・".join(GRADE_SHORT[g] for g in GRADE_IDS)
    gl = "・".join(GRADE_NAME[g] for g in GRADE_IDS)
    title = fit_title(f"{EXAM} 過去問", f"{KINDS_LABEL}の過去問形式・一問一答（無料・解説つき）", BRAND)
    desc = fit_desc(f"{EXAM}の過去問対策サイト。{KINDS_LABEL}（乙6・乙4・甲4など）の過去問形式{n_mock}問・実践演習{n_prac}問・"
                    f"一問一答{n_ichi}問を全問解説・根拠つきで無料公開。{LAW_DATE}施行の法令に対応。",
                    f"{EXAM}の過去問対策サイト。{KINDS_LABEL}の過去問形式{n_mock}問・実践演習{n_prac}問・"
                    f"一問一答{n_ichi}問を全問解説・根拠つきで無料公開。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": "消防設備士試験の消防関係法令・基礎的知識・消防用設備等の構造・機能及び整備",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    kw = ",".join(["消防設備士", "消防設備士試験", "過去問", "過去問形式"] + [f"消防設備士{GRADE_SHORT[g]}" for g in GRADE_IDS]
                  + [GRADE_NAME[g] for g in GRADE_IDS] + ["一問一答", "消防関係法令", "消火器"])
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="{esc(kw)}">
<meta name="robots" content="index, follow">
<meta name="application-name" content="{esc(BRAND)}">
<link rel="canonical" href="{ORIGIN}/" id="canonical-link">
<meta property="og:type" content="website">
<meta property="og:url" content="{ORIGIN}/">
<meta property="og:title" content="{esc(BRAND)}｜{esc(EXAM_FULL)}の無料学習サイト">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{ORIGIN}/assets/brand/og-image.png">
<meta property="og:locale" content="ja_JP">
<meta property="og:site_name" content="{esc(BRAND)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(BRAND)}｜{esc(EXAM_FULL)}の無料学習サイト">
<meta name="twitter:description" content="{esc(desc)}">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
</script>
""", title


def index_noscript() -> str:
    fl = "".join(f'<li>{esc(exam_g(g))}：<a href="{grade_hub(g)}">過去問</a> ・ '
                 f'<a href="{prac_index(g)}">実践演習</a> ・ <a href="{ichi_index(g)}">一問一答</a></li>' for g in GRADE_IDS)
    return f"""    <noscript>
      <div style="max-width:860px;margin:40px auto;padding:0 20px;font-family:sans-serif;line-height:1.8">
        <h1>{esc(BRAND)}｜{esc(EXAM_FULL)}の無料学習サイト</h1>
        <p>{esc(EXAM_FULL)}の対策を、過去問形式の問題・実践演習・一問一答で練習できる無料の学習サイトです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>対応している区分</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは「過去問形式」の問題として使う（このサイトの問題はセンターが公開している過去の試験問題ではないため）。
    s = s.replace("（過去問）ではありません", "\0KEEP\0")
    s = s.replace("_pageSeo('過去問演習', '{exam}の過去問を年度別・分野別に絞り込んで学習。'",
                  "_pageSeo('過去問形式の問題', '{exam}の過去問形式の問題を、区分・回・科目別に絞り込んで解けます。'")
    s = s.replace("過去問を年度別・分野別", "過去問形式の問題を区分・回・科目別")
    s = s.replace("過去問を味方につけましょう", "過去問形式の問題で力試ししましょう")
    s = s.replace("過去問を解く", "過去問形式の問題を解く")
    s = re.sub(r"過去問(?!形式)", "過去問形式", s)
    s = s.replace("\0KEEP\0", "（過去問）ではありません")
    seo, title = index_seo_head(n_ichi, n_prac, n_mock)
    s = replace_block(s, "<!--INDEX_SEO_HEAD-->", "<!--/INDEX_SEO_HEAD-->", seo)
    s = replace_block(s, "<!--INDEX_NOSCRIPT-->", "<!--/INDEX_NOSCRIPT-->", index_noscript())
    s = top_h1_fix(s, f"{EXAM}の過去問対策（{KINDS_LABEL}）")
    # 科目の既定値（SITE_CONFIG が無い場合の予備）
    fields_js = ",\n".join(
        f'      {{ id: "{f["id"]}", name: "{f["name"]}", aliases: {json.dumps(f["aliases"], ensure_ascii=False)}, legacyGlossaryCat: "{f["id"]}", grade: {f["grade"]} }}'
        for f in FIELDS)
    s = re.sub(r'      \{ id: "ch1".*?legacyGlossaryCat: "ch5" \}', lambda m: fields_js, s, flags=re.S)
    s = re.sub(r'(<span class="exam-ready-tag"[^>]*>)手引き（令和8年4月一部改訂）対応(</span>)',
               lambda m: m.group(1) + esc(EDITION_LABEL) + m.group(2), s)
    s = re.sub(r"※ 掲載問題は、厚生労働省「試験問題の作成に関する手引き.*?</div>",
               lambda m: (f"※ 掲載問題は、消防法令・規格省令などの公開資料をもとに編集部が作成したオリジナル問題で、{LAW_DATE}に施行されている法令に基づいています。"
                          "消防試験研究センターが公開している過去の試験問題ではありません。"
                          f"試験日程・受験案内は{org_ref()}をご確認ください。"
                          f'過去問の公開状況と対策は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}試験の過去問対策</a>にまとめています。\n      </div>'),
               s, count=1, flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "科目を選び、本番の筆記と同じ四肢択一で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    # 「級を選ぶ」の関数群を、区分（甲種・乙種と類）と回を選ぶ作りに置き換える
    i = s.find("/* exam-prep: 学習する級（1=初級, 2=中級, 3=上級）")
    j = s.find("function selectPastGrade(y){ setStudyGrade(y); }")
    if i < 0 or j < 0:
        raise SystemExit("学習アプリの「級を選ぶ」の部分が見つかりません")
    s = s[:i] + app_grade_js() + s[j + len("function selectPastGrade(y){ setStudyGrade(y); }"):]
    for old, new, label in app_replacements():
        s = must_sub(s, old, new, label)
    # 過去問形式の画面でも、区分のタブを出題数より上（画面の先頭）に置き、その下に回を選ぶ欄を置く
    m = re.search(r'\n      <div id="grade-chips-wrap".*?</div>\n      </div>\n', s, flags=re.S)
    anchor = '<div class="page-sub">分野を選んで学習スタート</div>\n'
    if not m or s.count(anchor) != 1:
        raise SystemExit("過去問形式の区分のタブを移す位置が見つかりません")
    s = s.replace(m.group(0), "\n", 1).replace(anchor, anchor + m.group(0).lstrip("\n") + KAI_HTML, 1)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'本番と同じ科目の並びで解きたい（{n_mock}問掲載）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "本番と同じ科目の並びで解きたい")
    s = s.replace("択一式で全分野を解きたい", "本番と同じ科目の並びで解きたい")
    # 画面の「級」「分野」の表記を、この試験の言い方（区分・科目）にそろえる
    s = s.replace("学習する級を選ぶ", "学習する区分を選ぶ").replace(">級を選ぶ<", ">区分を選ぶ<").replace('aria-label="級"', 'aria-label="区分"')
    s = s.replace("分野を選んで学習スタート", "科目を選んで学習スタート").replace(">分野を選ぶ<", ">科目を選ぶ<")
    # 土台に残る、有料商品を設定したときだけ表示する案内欄（window.__paidPromo）の既定文言。無料サイトでは「予想模試」の語を使わない
    s = s.replace("有料の予想模試", "有料の模擬問題")
    s = s.replace("予想模試", "有料の模擬問題")
    s = s.replace("本番と同じ形式（4択", "本番の筆記と同じ四肢択一（")  # 本番には実技もあるため「本番と同じ形式」とは書かない
    s = s.replace("localStorage.getItem('promoABVariant')", f"localStorage.getItem('{STORAGE_PREFIX}promoABVariant')")
    s = s.replace("localStorage.setItem('promoABVariant'", f"localStorage.setItem('{STORAGE_PREFIX}promoABVariant'")
    s = must_sub(s, '<div id="daily-status-wrap"></div>',
                 '<div id="daily-status-wrap"></div>\n      ' + related_kakomon_html(0, top=True), "トップの関連する過去問対策")
    write("index.html", s)


ABOUT_MAIN = """    <main class="site-page-main">
      <nav class="site-page-header-crumb" aria-label="パンくず">
      <ol class="q-breadcrumb">
        <li><a href="index.html">トップ</a></li>
        <li aria-current="page">このサイトについて</li>
      </ol>
    </nav>
      <h1>このサイトについて</h1>
      <p class="site-page-lead">
        「<strong>{brand}</strong>」は、{exam_full}の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習（四肢択一）・一問一答（○×）をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>過去問形式</strong>：本番の筆記と同じ科目・問題数の並びで作ったオリジナル問題です（{grades}・計{n_mock}問）。科目別の要点まとめつき。</li>
          <li><strong>実践演習</strong>：科目別の四肢択一問題です（{n_prac}問）。</li>
          <li><strong>一問一答</strong>：法令・規格の数値や構造・点検の知識を1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-format">
        <h2 id="sec-format">本番の形式との関係</h2>
        <p>本番の筆記は四肢択一式（マークカード）で、このサイトの過去問形式と実践演習も同じ四肢択一式です。実技（鑑別等）は、本番では写真・イラスト・図面などを見て書いて答える記述式で、このサイトの過去問形式には含めていません。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>センターが公開している過去の試験問題ではありません</strong>：センターは過去の試験問題の一部を公開していますが、その著作権はセンターにあるため、このサイトでは転載・改変していません。掲載している問題はすべて編集部が作成したオリジナル問題です。</li>
          <li><strong>法令の時点</strong>：問題は{law_date}に施行されている法令に基づいています。センターは、法令が改正された場合、施行日以降に実施される試験は改正後の内容で出題するとしています。</li>
          <li><strong>根拠</strong>：消防法・消防法施行令・消防法施行規則・消火器の技術上の規格を定める省令・消火器用消火薬剤の技術上の規格を定める省令（e-Gov法令検索）、消防用設備等の点検の基準などの消防庁告示（消防庁ホームページ）をもとにしています。全問に根拠（条文番号・告示の名称）を表示し、問題ごとに一次資料と照合した結果を記録しています。問題文と解説の作成には生成AIを使っています。</li>
          <li><strong>監修</strong>：現時点では、専門家による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、{org}とは関係ありません。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">試験日程・受験案内・試験科目は、{org_ref}で必ずご確認ください。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-domain">
        <h2 id="sec-domain">運営</h2>
        <p>本サイトは資格情報サイト「資格マスター」（<a href="https://shikaku-master.jp/">shikaku-master.jp</a>）の分野別サイトです。公式URLは <strong>{domain}</strong> です。</p>
      </section>

      <p class="site-page-note" style="margin-top:24px">最終更新：{today}</p>
    </main>"""


def build_static_pages(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "about.html").read_text(encoding="utf-8")
    i, j = s.find('    <main class="site-page-main">'), s.find("    </main>") + len("    </main>")
    t = date.today()
    s = s[:i] + ABOUT_MAIN.format(brand=esc(BRAND), exam=esc(EXAM), exam_full=esc(EXAM_FULL), n_ichi=n_ichi, n_prac=n_prac, n_mock=n_mock,
                                  grades="・".join(GRADE_NAME[g] for g in GRADE_IDS), org=esc(ORG), org_ref=org_ref(), law_date=esc(LAW_DATE),
                                  domain=DOMAIN, today=f"{t.year}年{t.month}月{t.day}日") + s[j:]
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("about.html", s)

    # 関連リンク
    s = (BASE / "related-sites.html").read_text(encoding="utf-8")
    links = "\n".join(
        f'          <li><a href="{l["url"]}" target="_blank" rel="noopener noreferrer">{esc(l["label"])}</a>\n            … {esc(l["description"])}</li>'
        for l in external_links())
    if not OFFICIAL_LINK:
        links = (f'          <li>{esc(ORG)}（公式サイト）\n            … 試験日程・受験案内・過去に出題された問題などの公式情報です。'
                 "「消防試験研究センター」で検索してご確認ください。</li>\n") + links
    s = re.sub(r'(<ul[^>]*>)\s*<li>\s*<a href="https://www\.mhlw\.go\.jp.*?</ul>',
               lambda m: m.group(1) + "\n" + links + "\n        </ul>", s, count=1, flags=re.S)
    s = s.replace("試験・資格（公式・準公式）", "試験の公式情報・公的な資料")
    s = s.replace("公的・準公的な公式サイトへのリンク集", "公式情報と公的な資料へのリンク集")
    s = s.replace("試験制度・登録・法令の", "試験の日程・出題内容・法令の")
    s = s.replace("試験主催者・国の機関とは関係ありません", f"{ORG}・国の機関とは関係ありません")
    # 土台の「一問一答の問題一覧」（q/ichimon/index.html）はこのサイトにはない（区分ごとの一覧）ため、過去問対策の入口へ案内する
    s = must_sub(s, '<li><a href="q/ichimon/index.html">一問一答の問題一覧（問題ごとのページ）</a></li>',
                 '<li><a href="kakomon/index.html">過去問対策（区分別の過去問形式・実践演習・一問一答の一覧）</a></li>', "関連リンクの問題一覧")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("related-sites.html", s)

    for name in ("privacy.html",):
        s = (BASE / name).read_text(encoding="utf-8")
        s = s.replace("手引きの根拠を確認できます", "解説を確認できます")
        for old, new in GLOBAL_REPLACE:
            s = s.replace(old, new)
        write(name, s)

    for name in ("seo-editorial.css", "site-analytics.js", "site-pages.css"):
        shutil.copy(BASE / name, DIST / name)
    # 問題ページも学習記録を読むので、保存名をそろえる
    q = must_sub((BASE / "site-q-index.js").read_text(encoding="utf-8"), "localStorage.getItem('exam_site_shell_v1')",
                 f"localStorage.getItem('{STORAGE_PREFIX}exam_site_shell_v1')", "問題ページの学習記録の保存名")
    write("site-q-index.js", q)
    theme = (BASE / "site-theme.css").read_text(encoding="utf-8")
    for old, new in GLOBAL_REPLACE:
        theme = theme.replace(old, new)
    # 対策サイト共通の表示崩れの修正（subsites/_shared/fixes.css）。デザインはカードのまま、本体に揃えない
    theme += (BASE.parent.parent / "_shared" / "fixes.css").read_text(encoding="utf-8")
    write("site-theme.css", theme)

    sw = (BASE / "sw.js").read_text(encoding="utf-8")
    sw = re.sub(r"const CACHE = '[^']*';", f"const CACHE = '{CFG['cachePrefix']}{TODAY}';", sw)
    # 同じドメインの他の科目サイトの控えを消さないよう、このサイトの控えだけを入れ替える
    sw = must_sub(sw, "keys.filter((k) => k !== CACHE)",
                  f"keys.filter((k) => k.startsWith('{CFG['cachePrefix']}') && k !== CACHE)", "控えの入れ替え")
    sw = must_sub(sw, "(await caches.match(req))", "(await (await caches.open(CACHE)).match(req))", "控えの参照")
    write("sw.js", sw)

    man = json.loads((BASE / "manifest.webmanifest").read_text(encoding="utf-8"))
    man.update({"name": BRAND, "short_name": CFG["brandShortName"], "description": CFG["siteDescription"], "theme_color": ACCENT})
    write("manifest.webmanifest", json.dumps(man, ensure_ascii=False, indent=2) + "\n")

    write("q/index.html", f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="0;url=../kakomon/index.html">
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{ORIGIN}/kakomon/">
<title>問題一覧</title></head>
<body><p><a href="../kakomon/index.html">問題一覧へ移動します</a></p></body></html>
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
        if rp in ("index.html", "q/index.html"):
            continue
        urls.append(rp)
    slugs = "|".join(re.escape(GRADE_SLUG[g]) for g in GRADE_IDS)

    def prio(u: str) -> str:
        if u == "":
            return "1.0"
        if u == "kakomon/index.html" or re.fullmatch(rf"kakomon/(?:{slugs})/index\.html", u):
            return "0.9"
        if u.startswith("kakomon/") and not re.search(r"/q\d+/", u):
            return "0.8"
        if re.fullmatch(rf"q/(?:practice|ichimon)/(?:{slugs})/index\.html", u):
            return "0.8"
        return "0.5"
    body = "".join(f"  <url><loc>{ORIGIN}/{u.replace('index.html', '') if u.endswith('index.html') else u}</loc><lastmod>{TODAY}</lastmod><priority>{prio(u)}</priority></url>\n" for u in urls)
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n')


def add_trademark_note() -> None:
    """全ページの末尾（</footer> の直後）に商標の注記を入れる。"""
    note = f'<p class="kk-tm">{esc(TM_NOTE)}</p>'
    for p in DIST.rglob("*.html"):
        t = p.read_text(encoding="utf-8")
        if "</footer>" not in t:
            continue  # 転送用のページ
        if "kk-tm" not in t.split("</style>")[0] and ".kk-tm" not in t:
            note_full = '<style>.kk-tm{max-width:1080px;margin:0 auto;padding:6px 16px 14px;font-size:11px;line-height:1.6;color:var(--text3,#777)}</style>' + note
        else:
            note_full = note
        t = t.replace("</footer>", "</footer>\n" + note_full, 1)
        p.write_text(t, encoding="utf-8")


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
    """CSS・JS の住所に中身の要約値（?v=…）を付け、公開のたびに古い控えが使われないようにする。"""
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
    sw.write_text(re.sub(r"const CACHE = '[^']*';", f"const CACHE = '{CFG['cachePrefix']}{key}';", t), encoding="utf-8")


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


def check_official_links() -> None:
    """リンクの設定が無効なときに、センターのサイトへのリンクが残っていないか確認する（あればエラー）。"""
    if OFFICIAL_LINK:
        return
    bad = []
    for p in DIST.rglob("*"):
        if p.suffix not in (".html", ".js"):
            continue
        if "shoubo-shiken.or.jp" in p.read_text(encoding="utf-8"):
            bad.append(str(p.relative_to(DIST)))
    if bad:
        raise SystemExit("センターのサイトへのリンク（shoubo-shiken.or.jp）が残っています（officialLink が無効）:\n" + "\n".join(bad[:20]))


def check_brand_name() -> None:
    """「予想模試」の語（有料で販売する予定のため無料サイトでは使わない）と、土台の漢検サイトの名前が残っていればエラー。"""
    bad = []
    for p in DIST.rglob("*"):
        if p.suffix not in (".html", ".js", ".json", ".webmanifest", ".xml"):
            continue
        t = p.read_text(encoding="utf-8")
        for w in ("漢字対策マスター", "漢検", "予想模試"):
            if w in t:
                bad.append(f"{p.relative_to(DIST)}: 「{w}」")
    if bad:
        raise SystemExit("サイト名・文言の残りがあります:\n" + "\n".join(bad[:20]))


def check_trademark_note() -> None:
    miss = [str(p.relative_to(DIST)) for p in DIST.rglob("*.html")
            if "</footer>" in p.read_text(encoding="utf-8") and TM_NOTE not in p.read_text(encoding="utf-8")]
    if miss:
        raise SystemExit("商標の注記がないページがあります:\n" + "\n".join(miss[:20]))


def add_root_robots() -> None:
    """出力先の親（資格マスター本体の公開物）に robots.txt があれば、こちらの sitemap を追記する。"""
    robots = DIST.parent / "robots.txt"
    if not robots.exists():
        return
    line = f"Sitemap: {ORIGIN}/sitemap.xml"
    t = robots.read_text(encoding="utf-8")
    if line not in t:
        robots.write_text(t.rstrip("\n") + "\n" + line + "\n", encoding="utf-8")


LEFTOVER = ["本番と同じ形式（", "('promoABVariant'", "('exam_site_shell", "登録販売", "手引き", "厚生労働", "医薬品", "tohan", "登販", "五肢", "予想模試", "過去問形式形式",
            "アンダーライティング", "uw_", "初級", "中級", "上級", "漢字", "級を選ぶ"]


def check_duplicates(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """同じ語・同じ正解の問題が、同じ科目の中で重ならないか警告する。"""
    seen: dict[tuple, str] = {}
    hits = []
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        for r in rows:
            k = (r["field"], r["key"], r["opt" + r["ans"]])
            lab = f"{kind} {r['no']}"
            if k in seen:
                hits.append(f"  {seen[k]} と {lab}（{r['key']}）")
            else:
                seen[k] = lab
    st: dict[str, str] = {}
    for r in ichi:
        if r["statement"] in st:
            hits.append(f"  一問一答 {st[r['statement']]} と {r['id']}")
        st[r["statement"]] = r["id"]
    if hits:
        print("【要確認】同じ問題があります:")
        print("\n".join(hits))


def check_long_answers(prac: list[dict], mock: list[dict]) -> None:
    """正解の選択肢だけが目立って長い問題（正解が最長で、2番目の1.3倍を超える）の割合を、科目ごとに15％以下にする。"""
    bad = []
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        for fid in FIELD_ORDER:
            rs = [r for r in rows if r["field"] == fid]
            if not rs:
                continue
            hit = []
            for r in rs:
                lens = sorted((len(r[f"opt{k}"]) for k in range(1, N_OPT + 1)), reverse=True)
                if len(r["opt" + r["ans"]]) == lens[0] and lens[0] > 1.3 * lens[1]:
                    hit.append(r["no"])
            if len(hit) > 0.15 * len(rs):
                bad.append(f"  {kind} {FIELD_NAME[fid]}: {len(hit)}/{len(rs)}問（問 {', '.join(hit)}）")
    if bad:
        raise SystemExit("正解の選択肢だけが長い問題が多すぎます（上限15％）:\n" + "\n".join(bad))


ANS_SHARE_MIN = 0.15   # 四肢択一：区分ごとに、正解の番号1〜4がそれぞれ占める割合の下限（20問以上のとき）
MARU_SHARE = (0.35, 0.65)   # 一問一答：区分ごとの○の割合の範囲（20問以上のとき）


def check_answer_balance(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """正解の番号（○×）の偏りを検査する。偏っていればビルドを止める。"""
    bad = []
    for g in GRADE_IDS:
        for kind, rows in (("実践演習", [r for r in prac if prac_grade(r) == g]),
                           (KAKO, [r for r in mock if int(r["set"]) == g])):
            if len(rows) < 20:
                continue
            for k in "1234":
                share = sum(r["ans"] == k for r in rows) / len(rows)
                if share < ANS_SHARE_MIN:
                    bad.append(f"  {kind}（{GRADE_NAME[g]}）：正解が{k}の問題が{share:.0%}（下限{ANS_SHARE_MIN:.0%}）")
        rs = [r for r in ichi if FIELD_GRADE[r["field"]] == g]
        if len(rs) >= 20:
            share = sum(r["answer"] == "○" for r in rs) / len(rs)
            if not MARU_SHARE[0] <= share <= MARU_SHARE[1]:
                bad.append(f"  一問一答（{GRADE_NAME[g]}）：○の割合が{share:.0%}（{MARU_SHARE[0]:.0%}〜{MARU_SHARE[1]:.0%}にする）")
    if bad:
        raise SystemExit("正解の番号・○×が偏っています:\n" + "\n".join(bad))


def check_leftovers() -> None:
    bad = []
    for p in DIST.rglob("*"):
        if p.suffix not in (".html", ".js", ".json", ".webmanifest", ".css", ".xml", ".txt"):
            continue
        text = re.sub(r"/\*.*?\*/", "", p.read_text(encoding="utf-8"), flags=re.S)  # 説明書き（コメント）は除く
        for w in LEFTOVER:
            # 問題データ由来（例：「都道府県」「上級」を含む語の問題）は対象外
            rel_p = p.relative_to(DIST).as_posix()
            if w in ("都道府県", "初級", "中級", "上級") and (rel_p.startswith(("kakomon/", "q/")) or p.name.startswith("exam-site-data-")):
                continue
            n = text.count(w)
            if n:
                bad.append(f"{rel_p}: 「{w}」{n}件")
    if bad:
        print("【要確認】土台のサイトの文言が残っています:")
        print("\n".join("  " + b for b in bad))


def main() -> None:
    global DIST
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="出力先（既定: subsites/shobosetsubishi/dist）")
    args = ap.parse_args()
    if args.out:
        DIST = Path(args.out).resolve()
    ichi, prac, mock = load()
    KAKO_FIELDS.update(r["field"] for r in mock)
    if DIST.exists():
        if any(DIST.iterdir()) and not (DIST / "exam-site-data-ichimondou.js").exists():
            raise SystemExit(f"{DIST} はこのサイトの出力先ではないようです（中身があるため中止）")
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    n_ichi, n_prac, n_mock = build_data_js(ichi, prac, mock)
    build_ichimon(ichi, prac)
    build_practice(prac)
    build_kakomon_questions(mock, prac)
    build_kakomon_kai(mock)
    build_kakomon_fields(mock, prac, ichi)
    build_kakomon_hub(ichi, prac, mock)
    build_kakomon_grade_hubs(mock, prac, ichi)
    kanb = read_csv("kanbetsu.csv") if (DATA / "kanbetsu.csv").exists() else []
    build_kanbetsu(kanb)
    build_index(n_ichi, n_prac, n_mock)
    build_static_pages(n_ichi, n_prac, n_mock)
    build_sitemap()
    add_trademark_note()
    apply_base_path()
    version_assets()
    check_root_paths()
    check_official_links()
    check_trademark_note()
    check_brand_name()
    add_root_robots()
    check_leftovers()
    check_long_answers(prac, mock)
    check_answer_balance(ichi, prac, mock)
    check_duplicates(ichi, prac, mock)
    # 検査がすべて済んでから、トップの大きな CSS・JS を外部ファイルに出す（表示速度の改善）
    externalize_index(DIST)
    n_pages = len(list(DIST.rglob("*.html")))
    print(f"一問一答 {n_ichi}問 / 実践演習 {n_prac}問 / 過去問形式 {n_mock}問 → {DIST}（HTML {n_pages}ページ）")


if __name__ == "__main__":
    main()
