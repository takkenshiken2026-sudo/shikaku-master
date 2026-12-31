#!/usr/bin/env python3
"""証券アナリスト対策マスター ビルド

アンダーライティング対策マスター（subsites/underwriting）と同じ土台（base/。登録販売者対策マスターの公開版）を使い、
data/*.csv と site.json から次を生成して dist/ に出力する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice, kakomon）と一覧ページ
- 過去問対策の入口（kakomon/）・科目別の過去問（kakomon/kamoku1/ など）・分野別の過去問（kakomon/<分野>/）
- サイト名・分野・説明文の差し替え済みの index.html / about.html など
- sitemap.xml / manifest.webmanifest

学習アプリの「級」の仕組みを、1次試験の科目（1=科目Ⅰ, 2=科目Ⅱ, 3=科目Ⅲ）として使う。
資格マスター（shikaku-master.jp）の /shoken-analyst/ 配下に置く前提で、
サイト内の住所はすべて basePath（/shoken-analyst）から始まる形に書き換える。

使い方:
  python3 tools/build.py                                # dist/ に出力（確認用）
  python3 tools/build.py --out site/shoken-analyst      # 資格マスター本体の公開物に出力
"""
from __future__ import annotations

import argparse
import csv
import functools
import hashlib
import math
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

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "base"
DATA = ROOT / "data"
DIST = ROOT / "dist"  # main() で --out に置き換える

CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
BRAND = CFG["brandName"]
EXAM = CFG["examName"]          # 証券アナリスト
EXAM1 = f"{EXAM}1次試験"
ORG = "日本証券アナリスト協会"
ORIGIN = CFG["siteOrigin"].rstrip("/")
DOMAIN = ORIGIN.split("://", 1)[1]
BASE_PATH = CFG.get("basePath", "").rstrip("/")
ACCENT = CFG["theme"]["accent"]
FIELDS = CFG["fields"]
FIELD_NAME = {f["id"]: f["name"] for f in FIELDS}
FIELD_ORDER = [f["id"] for f in FIELDS]
TODAY = date.today().isoformat()
KAKO = "過去問形式"
EDITION_LABEL = CFG.get("editionLabel", "{year}年版").replace("{year}", str(CFG.get("editionYear", date.today().year + 1)))
# 科目（学習アプリの「級」の仕組みを使う）。過去問形式の set 列・実践演習の番号の百の位が科目
GRADE_NAME = {1: "科目Ⅰ", 2: "科目Ⅱ", 3: "科目Ⅲ"}
GRADE_SLUG = {1: "kamoku1", 2: "kamoku2", 3: "kamoku3"}
KAKO_LABEL = "過去問形式（{grade}）"
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "用語・定義・公式を1つ知っていれば解ける問題",
              "標準": "複数の知識を組み合わせて判断する問題",
              "応用": "計算問題・事例を読んで判断する問題"}
FIELD_SLUG = {f["id"]: f["slug"] for f in FIELDS}
FIELD_GRADE = {f["id"]: int(f.get("grade", 1)) for f in FIELDS}
GRADE_DIR = {g: f"kakomon/{GRADE_SLUG[g]}/" for g in GRADE_NAME}
PRAC_DIR = {g: f"q/practice/{GRADE_SLUG[g]}/" for g in GRADE_NAME}
ICHI_DIR = {g: f"q/ichimon/{GRADE_SLUG[g]}/" for g in GRADE_NAME}
OFFICIAL_URL = CFG["externalLinks"][0]["url"]
TEST_URL = CFG["externalLinks"][1]["url"]

# 科目ごとの説明（試験時間・配点・配点割合は協会のスタディ・ガイド（2026年度版）による）
GRADE_INFO = {
    1: {"scope": "証券分析とポートフォリオ・マネジメント", "time": "170分・170点",
        "mix": "株式分析・債券分析・デリバティブ・ポートフォリオ・マネジメントの4区分に分け、問題数は協会が公開している学習ポイントの数（1次の対象）の比率に合わせています。",
        "study": ["株式・債券・デリバティブの評価式（配当割引モデル、債券価格と利回り、プット・コール・パリティなど）を、式を見ずに書けるようにする。",
                  "デュレーションやベータなど、数値の意味（何が何%動くか）を一問一答で確認する。",
                  "ポートフォリオ理論（分散投資・CAPM・パフォーマンス評価）は、2資産の計算を手で解いて理解する。",
                  "170分と長い科目なので、過去問形式の問題を時間を計って通して解く。",
                  "間違えた問題を学習アプリの「復習」で解き直す。"]},
    2: {"scope": "財務分析とコーポレート・ファイナンス", "time": "100分・100点",
        "mix": "協会の案内では財務分析とコーポレート・ファイナンスの配点の割合がおおむね3：1のため、問題数も同じ比率にしています。",
        "study": ["財務諸表（貸借対照表・損益計算書・キャッシュ・フロー計算書）のつながりを図にして理解する。",
                  "収益認識・税効果・退職給付・企業結合・外貨換算などの会計基準の要点を一問一答で確認する。",
                  "ROE・ROA・流動比率・インタレスト・カバレッジ・レシオなどの指標を実際に計算して確かめる。",
                  "コーポレート・ファイナンスは、NPV・IRR・WACC・MM理論を計算問題で押さえる。",
                  "間違えた問題を学習アプリの「復習」で解き直す。"]},
    3: {"scope": "市場と経済の分析、数量分析と確率・統計、職業倫理・行為基準", "time": "90分・90点",
        "mix": "協会の案内では市場と経済の分析・数量分析と確率・統計・職業倫理・行為基準の配点の割合がおおむね6：2：1のため、過去問形式の問題数も同じ比率にしています。職業倫理・行為基準は得点が一定水準に届かないと科目Ⅲが不合格になるため、一問一答を多めにしています。",
        "study": ["職業倫理・行為基準は、協会が公開している職業行為基準の全文を読み、一問一答で「してはならないこと」を確実にする。",
                  "経済は、GDPの三面等価・IS-LM・為替の決まり方など、仕組みを図で説明できるようにする。",
                  "数量分析は、現在価値・期待値と分散・正規分布・回帰分析の計算を手で解く。",
                  "科目Ⅲは90分と短いので、計算問題に時間をかけすぎない練習をする。",
                  "間違えた問題を学習アプリの「復習」で解き直す。"]},
}

esc = html.escape


def grade_fields(g: int) -> list[str]:
    return [f for f in FIELD_ORDER if FIELD_GRADE[f] == g]


def exam_g(g: int) -> str:
    return f"{EXAM}1次 {GRADE_NAME[g]}"


def grade_hub(g: int) -> str:
    return GRADE_DIR[g] + "index.html"


def prac_index(g: int) -> str:
    return PRAC_DIR[g] + "index.html"


def ichi_index(g: int) -> str:
    return ICHI_DIR[g] + "index.html"


def no_grade(no: str) -> int:
    """実践演習の番号から科目を求める（科目Ⅰ 1001〜1999、科目Ⅱ 2001〜、科目Ⅲ 3001〜）。"""
    return int(no) // 1000


def prac_num(r: dict) -> int:
    """画面に出す実践演習の番号（科目の中での番号）。"""
    return int(r["no"]) - 1000 * no_grade(r["no"])


def anchor_g(base: str, g: int) -> str:
    """学習アプリの入口（#ichimondou・#orig・#past）に -g1〜-g3 を付けて科目を選んだ状態で開く。"""
    return f"{base}-g{g}"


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
        elif not r["id"].startswith(r["field"] + "-"):
            errs.append(f"一問一答 {r['id']} の id が field（{r['field']}）から始まっていません")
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
                errs.append(f"{kind} {key} の field {r['field']} は科目（過去問形式は set、実践演習は番号の百の位）と合いません")
            if any(not r[f"opt{k}"] for k in "1234"):
                errs.append(f"{kind} {key} の選択肢が空です")
            if len({r[f"opt{k}"] for k in "1234"}) < 4:
                errs.append(f"{kind} {key} の選択肢に同じものがあります")
            if not r["explanation"].startswith(f"正解は{r['ans']}"):
                errs.append(f"{kind} {key} の解説の正解番号が ans と一致しません")
    errs += check_calc(prac, mock)
    if errs:
        raise SystemExit("\n".join(errs))
    return ichi, prac, mock


def calc_eval(expr: str):
    """検算の式（data/calc.csv の expr。f文字列などのPython式）を評価する。"""
    env = {"math": math, "__builtins__": {"min": min, "max": max, "range": range, "sum": sum, "abs": abs, "round": round, "zip": zip, "len": len,
                                          "__import__": lambda n, *a, **k: {"math": math, "functools": functools}[n]}}
    return eval(expr, env)


def check_calc(prac: list[dict], mock: list[dict]) -> list[str]:
    """計算問題をすべて再計算し、正解の選択肢の文字列と一致するか確かめる（一致しなければビルドを止める）。"""
    errs = []
    by_key = {("kakomon", r["set"], r["no"]): r for r in mock}
    by_key.update({("practice", "", r["no"]): r for r in prac})
    rows = read_csv("calc.csv")
    for c in rows:
        r = by_key.get((c["kind"], c["set"], c["no"]))
        if r is None:
            errs.append(f"calc.csv の {c['kind']} {c['set']} {c['no']} に当たる問題がありません")
            continue
        try:
            got = calc_eval(c["expr"])
        except Exception as e:  # noqa: BLE001
            errs.append(f"検算の式を計算できません（{c['kind']} {c['set']} {c['no']}）: {e}")
            continue
        want = r[f"opt{r['ans']}"]
        if got != want:
            errs.append(f"検算が合いません（{c['kind']} {c['set']} {c['no']}）: 計算 {got} ／ 正解の選択肢 {want}")
    print(f"計算問題の検算：{len(rows)}問（不一致{sum('検算' in e for e in errs)}問）")
    return errs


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
.q-source{{margin-top:1em;font-size:.92em;color:var(--text2,#555)}}
.uw-mix{{width:100%;border-collapse:collapse;font-size:.88em}}.uw-mix th,.uw-mix td{{padding:.35em .3em;border-bottom:1px solid #e5e5e5;text-align:right}}.uw-mix tbody th,.uw-mix thead th:first-child{{text-align:left;font-weight:500}}
.seo-info-table th{{white-space:nowrap;vertical-align:top;padding-right:.8em}}</style>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<link rel="manifest" href="/manifest.webmanifest">
</head>
<body class="q-static-page site-shell-column-page">
<div class="site-page-wrap">
<header class="topnav site-shell-header">
  <div class="topnav-inner">
    <a class="topnav-logo" href="{p}index.html" aria-label="{esc(BRAND)}のトップへ">
      <div class="topnav-logo-mark logo-mark--narrow" aria-hidden="true"><span class="logo-mark-line">{esc(CFG['brandLogoTop'])}</span><span class="logo-mark-line logo-mark-line--sub">{esc(CFG['brandLogoBottom'])}</span></div>
      <span class="topnav-logo-stack"><span class="topnav-logo-text">{esc(BRAND)}</span><span class="topnav-logo-sub">{esc(EXAM1)}</span></span>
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


MODES = [("kakomon", "過去問形式"), ("practice", "実践演習"), ("ichimon", "一問一答")]


def tabs(current: str, g: int | None = None) -> str:
    if g is None:
        hrefs = {"kakomon": "kakomon/index.html", "practice": "q/practice/index.html", "ichimon": "q/ichimon/index.html"}
    else:
        hrefs = {"kakomon": grade_hub(g), "practice": prac_index(g), "ichimon": ichi_index(g)}
    lis = []
    for key, label in MODES:
        if key == current:
            lis.append(f'<li class="q-hub-tab is-current" data-mode="{key}"><span class="q-hub-tab-label" aria-current="page">{label}</span></li>')
        else:
            lis.append(f'<li class="q-hub-tab" data-mode="{key}"><a class="q-hub-tab-label" href="/{hrefs[key]}">{label}</a></li>')
    return f'<nav class="q-hub-links q-hub-links--tabs" aria-label="問題タイプ"><ul class="q-hub-tabs-list">{"".join(lis)}</ul></nav>'


def kakomon_band(depth: int, field: str) -> str:
    """一問一答・実践演習のページから、分野別・科目別の過去問ページと過去問対策の入口へつなぐ。"""
    p = rel(depth)
    fname = FIELD_NAME[field]
    g = FIELD_GRADE[field]
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(EXAM)}1次試験の過去問対策</h2>
<p>{ORG}の過去問は講座の受講者向けに提供されており、一般には公開されていません。このサイトでは、択一式の<strong>過去問形式の問題</strong>を全問解説つきで無料公開しています。</p>
<ul>
<li><a href="{p}{field_path(field)}">{esc(EXAM)}1次の過去問（{esc(fname)}）</a></li>
<li><a href="{p}{grade_hub(g)}">{esc(exam_g(g))}の過去問（{esc(GRADE_INFO[g]['scope'])}）</a></li>
<li><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・勉強法・よくある質問）</a></li>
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


# 問題文から自動で取り出すと長すぎる・わかりにくい論点の言い換え（題名に使う）
TOPIC_OVERRIDE: dict[str, str] = {}


def topic(stem: str) -> str:
    """問題文から論点（「〜に関する次の記述のうち」の前など）を取り出す。"""
    if stem in TOPIC_OVERRIDE:
        return TOPIC_OVERRIDE[stem]
    t = re.sub(r"\s+", "", stem)
    t = re.sub(r"^(?:次の|ある|いま、?|現在、?)", "", t)
    m = re.match(r"^(.+?)(?:に関する次の記述|に関する記述|についての記述|の説明として|の組合せとして|として、|として正しい|として最も|の例として|はどれか|のうち|を求めよ|はいくらか|はいくつか)", t)
    t = m.group(1) if m else t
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


def mini_hub(path: str, mode: str, label: str, counts: dict[int, int], anchor: str, desc: str) -> None:
    """一問一答・実践演習の入口（科目別の一覧へ案内する）。"""
    depth = path.count("/")
    p = rel(depth)
    total = sum(counts.values())
    lis = "".join(
        f'<li><a href="{p}{(ichi_index if mode == "ichimon" else prac_index)(g)}">{esc(exam_g(g))}の{label}（{GRADE_INFO[g]["scope"]}・{counts[g]}問）</a>'
        f' ・ <a href="{p}index.html#{anchor_g(anchor, g)}">学習アプリで解く</a></li>' for g in GRADE_NAME)
    title = fit_title(f"{EXAM1} {label} {total}問", "科目別・解説つき", BRAND)
    body = f"""<main class="q-static-main">
{crumb(depth, [(f"{label}一覧", None)])}
{tabs(mode)}
<h1 class="q-h1">{esc(EXAM)}1次試験 {label}一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、{ORG}の過去問ではありません。</p>
<section class="q-block"><h2 class="q-h2">科目を選ぶ</h2><ul>{lis}</ul></section>
{about_block()}
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[(f"{label}一覧", None)]) + body + foot(depth))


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
    counts = {}
    for g in GRADE_NAME:
        rows = ichi_sorted([r for r in ichi if FIELD_GRADE[r["field"]] == g])
        counts[g] = len(rows)
        if not rows:
            continue
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        list_label = f"{gname}の一問一答一覧"
        for i, r in enumerate(rows):
            depth = 4
            fname = FIELD_NAME[r["field"]]
            title = f"{EXAM}1次 一問一答「{short(r['statement'], 30)}」（{fname}）｜{BRAND}"
            desc = f"{ex}の一問一答（{fname}）。{short(r['statement'], 80)} ○か×かを答え、解説で根拠を確認できます。"
            prev = (ichi_path(rows[i - 1]), short(rows[i - 1]["statement"], 26)) if i > 0 else None
            nxt = (ichi_path(rows[i + 1]), short(rows[i + 1]["statement"], 26)) if i + 1 < len(rows) else None
            sims = [(prac_path(p), p["stem"]) for p in prac if p["field"] == r["field"]][:4]
            crumbs = [(list_label, ichi_index(g)), (short(r['statement'], 30), None)]
            body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("ichimon", g)}
<p class="q-meta-line">一問一答 · {gname} · {esc(fname)}</p>
<h1 class="q-h1">{esc(EXAM)}1次 一問一答（{esc(fname)}）</h1>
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

        path = ichi_index(g)
        depth = path.count("/")
        secs = []
        for fid in grade_fields(g):
            items = [r for r in rows if r["field"] == fid]
            if not items:
                continue
            lis = "".join(
                f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{ichi_path(r)}"><span class="q-similar-text">{esc(r["statement"])}</span></a></li>'
                for r in items)
            secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
        title = fit_title(f"{ex} 一問一答 {len(rows)}問", f"{GRADE_INFO[g]['scope']}・解説つき", BRAND)
        desc = fit_desc(f"{EXAM1}{gname}の過去問対策に使える一問一答{len(rows)}問（{GRADE_INFO[g]['scope']}）を分野別に掲載。"
                        "用語・定義・公式を1文ずつ○×で確認できます。全問解説つき・無料。",
                        f"{EXAM1}{gname}の過去問対策に使える一問一答{len(rows)}問を分野別に掲載。"
                        "用語・定義・公式を1文ずつ○×で確認できます。全問解説つき・無料。")
        others = "".join(f'<li><a href="{rel(depth)}{ichi_index(o)}">{esc(exam_g(o))}の一問一答</a></li>' for o in GRADE_NAME if o != g)
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("ichimon", g)}
<h1 class="q-h1">{esc(ex)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、{ORG}の過去問ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("ichimondou", g)}">{gname}の一問一答を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
<section class="q-block"><h2 class="q-h2">ほかの科目の一問一答</h2><ul>{others}</ul></section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))
    mini_hub("q/ichimon/index.html", "ichimon", "一問一答", counts, "ichimondou",
             f"{EXAM1}の過去問対策に使える一問一答{sum(counts.values())}問を科目別・分野別に掲載。"
             "用語・定義・公式を1文ずつ○×で確認できます。全問解説つき・無料。")


def about_block() -> str:
    a = CFG["seoAbout"]
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in a["facts"])
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(ans)}</dd>" for q, ans in a["faq"])
    return f"""<section class="q-block"><h2 class="q-h2">証券アナリスト1次試験とは</h2>
<p>{esc(a['overview'])}</p>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験の情報は{ORG}の公式サイト（<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">{OFFICIAL_URL}</a>）で最新のものを確認してください。</p>
</section>
<section class="q-block"><h2 class="q-h2">{esc(a['faqHeading'])}</h2><dl>{faq}</dl></section>"""


# ---------------------------------------------------------------- 択一（実践演習・過去問形式）
def choice_body(r: dict) -> tuple[str, str]:
    stmts = ""
    labs = [lab for lab in "abcd" if r.get(lab)]
    if labs:
        lis = "".join(f'<li><strong>{lab}</strong> {esc(r[lab])}</li>' for lab in labs)
        stmts = f'<ol class="q-stmt-list" style="list-style:none;padding-left:0;">{lis}</ol>'
    opts = "".join(f'<li class="q-opt"><span class="q-opt-num">（{k}）</span> {esc(r["opt" + k])}</li>' for k in "1234")
    return stmts, opts


def choice_page(r: dict, *, path: str, depth: int, mode: str, mode_label: str, anchor: str, list_href: str,
                list_label: str, h1: str, title: str, desc: str, prev, nxt, sims, crumbs=None) -> str:
    stmts, opts = choice_body(r)
    g = FIELD_GRADE[r['field']]
    crumbs = crumbs or [(list_label, list_href), (h1, None)]
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs(mode, g)}
<p class="q-meta-line">{mode_label} · {GRADE_NAME[g]} · {esc(FIELD_NAME[r['field']])} · {level_badge(r)}</p>
<h1 class="q-h1">{esc(h1)}</h1>
<section class="q-block" aria-labelledby="q-stem-h">
<h2 id="q-stem-h" class="q-h2">問題</h2>
<div class="q-stem"><p>{nl2br(r['stem'])}</p>{stmts}</div>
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


def prac_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (FIELD_ORDER.index(r["field"]), LEVELS.index(r["level"]), int(r["no"])))


def prac_path(r: dict) -> str:
    return f"{PRAC_DIR[no_grade(r['no'])]}p{prac_num(r)}/index.html"


def build_practice(prac: list[dict]) -> None:
    counts = {}
    for g in GRADE_NAME:
        rows = prac_sorted([r for r in prac if no_grade(r["no"]) == g])
        counts[g] = len(rows)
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
        title = fit_title(f"{ex} 実践演習 {len(rows)}問", "四肢択一・分野別・解説つき", BRAND)
        desc = fit_desc(f"{EXAM1}{gname}の過去問対策に使える実践演習{len(rows)}問（{GRADE_INFO[g]['scope']}）を分野別に掲載。四肢択一で、"
                        f"基礎{n_lv['基礎']}問・標準{n_lv['標準']}問・応用（計算・事例）{n_lv['応用']}問。全問解説つき・無料。",
                        f"{EXAM1}{gname}の過去問対策に使える実践演習{len(rows)}問を分野別に掲載。四肢択一で、"
                        f"基礎{n_lv['基礎']}問・標準{n_lv['標準']}問・応用（計算・事例）{n_lv['応用']}問。全問解説つき・無料。")
        others = "".join(f'<li><a href="{rel(depth)}{prac_index(o)}">{esc(exam_g(o))}の実践演習</a></li>' for o in GRADE_NAME if o != g)
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("practice", g)}
<h1 class="q-h1">{esc(ex)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、{ORG}の過去問ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("orig", g)}">{gname}の実践演習を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
<section class="q-block"><h2 class="q-h2">ほかの科目の実践演習</h2><ul>{others}</ul></section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))
    mini_hub("q/practice/index.html", "practice", "実践演習", counts, "orig",
             f"{EXAM1}の過去問対策に使える実践演習{sum(counts.values())}問を科目別・分野別に掲載。四肢択一で、計算問題を含む全問に解説つき。無料で解けます。")


def kako_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (int(r["set"]), int(r["no"])))


def kako_path(r: dict) -> str:
    return f"{GRADE_DIR[int(r['set'])]}q{int(r['no']):03d}/index.html"


def field_path(fid: str) -> str:
    return f"kakomon/{FIELD_SLUG[fid]}/index.html"


# 分野ごとの要点（このサイトの問題で扱っている知識。式・数値・規定は解説と同じ根拠に基づく）
FIELD_POINTS: dict[str, list[str]] = json.loads((DATA / "field_points.json").read_text(encoding="utf-8"))


def kako_items(depth: int, rows: list[dict]) -> str:
    p = rel(depth)
    return "".join(
        f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{kako_path(r)}"><span class="q-similar-text">問{r["no"]}　{level_badge(r)}　{esc(r["stem"])}</span></a></li>'
        for r in rows)


def kako_inline(depth: int, r: dict) -> str:
    """分野別ページに載せる問題（問題文・選択肢・正答と解説の開閉）。"""
    stmts, opts = choice_body(r)
    return f"""<section class="q-block">
<h3 class="q-h2">{GRADE_NAME[int(r['set'])]} 問{r['no']}　{level_badge(r)}　<a href="{rel(depth)}{kako_path(r)}">{esc(topic(r['stem']))}</a></h3>
<div class="q-stem"><p>{nl2br(r['stem'])}</p>{stmts}</div>
<ol class="q-opts">{opts}</ol>
<details class="q-answer-acc"><summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body"><p>正答は <strong>（{r['ans']}）</strong> です。</p><p>{nl2br(r['explanation'])}</p>{source_html(r)}</div></details>
</section>"""


def build_kakomon_questions(mock: list[dict], prac: list[dict]) -> None:
    for g in GRADE_NAME:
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
                r, path=path, depth=depth, mode="kakomon", mode_label=KAKO, anchor=anchor_g("past", g),
                list_href=grade_hub(g), list_label="過去問対策", h1=h1,
                title=f"{ex}の過去問形式 問{r['no']}：{topic(r['stem'])}（{fname}）｜{BRAND}",
                desc=f"{EXAM1}{GRADE_NAME[g]}の過去問形式（択一式）問{r['no']}・{fname}。{short(r['stem'], 60)} 正答と解説つき。",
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
        title = fit_title(f"{EXAM1}の過去問（{fname}・{GRADE_NAME[g]}）", "問題と解説・要点まとめ", BRAND)
        desc = fit_desc(f"{EXAM1}の過去問（{GRADE_NAME[g]}・{fname}）の対策。過去問は一般に公開されていないため、"
                        f"択一式のオリジナル問題{len(rows)}問を正答・解説つきで掲載し、要点もまとめています。",
                        f"{EXAM1}の過去問（{GRADE_NAME[g]}・{fname}）の対策。"
                        f"択一式のオリジナル問題{len(rows)}問を正答・解説つきで掲載し、要点もまとめています。")
        points = "".join(f"<li>{esc(t)}</li>" for t in FIELD_POINTS[fid])
        others = "".join(f'<li><a href="{p}{field_path(o)}">{esc(EXAM)}1次の過去問（{esc(FIELD_NAME[o])}・{GRADE_NAME[FIELD_GRADE[o]]}）</a></li>'
                         for o in FIELD_ORDER if o != fid)
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{GRADE_NAME[g]}の過去問", grade_hub(g)), (f"{fname}の過去問", None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(EXAM)}1次試験の過去問（{esc(fname)}）</h1>
<p>{esc(EXAM)}1次試験の過去問は、{ORG}が講座の受講者向けに提供しているもので、一般には公開されていません。このページでは{GRADE_NAME[g]}（{esc(GRADE_INFO[g]['scope'])}）のうち「{esc(fname)}」について、択一式で作った<strong>過去問形式の問題</strong>と、押さえておきたい要点をまとめています。問題は編集部が作成したオリジナル問題です。</p>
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
<li><a href="{p}{prac_index(g)}#{fid}">実践演習（{esc(fname)}・{n_p}問）</a></li>
<li><a href="{p}{ichi_index(g)}#{fid}">一問一答（{esc(fname)}・{n_i}問）</a></li>
<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問（全{sum(1 for r in mock if int(r["set"]) == g)}問・分野別の一覧）</a></li>
<li><a href="{p}index.html#{anchor_g('past', g)}">学習アプリで{GRADE_NAME[g]}の過去問形式の問題を続けて解く</a>（間違えた問題は「復習」で解き直せます）</li>
</ul>
</section>
<section class="q-block" aria-labelledby="k-oth">
<h2 id="k-oth" class="q-h2">ほかの分野の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・勉強法・よくある質問）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 過去問対策の入口（「過去問」で検索する人向け）
KAKOMON_FAQ = [
    ("証券アナリスト1次試験の過去問はどこで手に入りますか？",
     "日本証券アナリスト協会は、2017年〜2025年春に実施した1次試験の問題を、第1次レベル講座の受講者向けのデジタル教材（e-Learning）で提供しています。"
     "協会の公式サイトには、一般向けに過去問を公開・販売している案内は見当たりません。受講すれば講座の教材として過去問を解けます。"),
    ("過去問のPDFはありますか？",
     "協会の公式サイトで一般向けに公開されている1次試験の過去問PDFは見当たりません。出所のわからない問題は内容や現在の講座テキストとの対応を確認できないため、"
     "使う場合は講座テキストと照らし合わせてください。"),
    ("古い過去問は今の試験の対策に使えますか？",
     "協会は、2021年以前の試験問題はプログラム改定前の講座テキストに基づく出題だと注意しています。古い問題を解くときは、現在の学習ポイントに含まれる内容かどうかを確認してください。"),
    ("2次試験の過去問はありますか？",
     "協会の案内では、第2次レベル講座の教材として直近3回分の試験問題と解答例（解説つき）が冊子で配布され、マイページでは直近5回分を閲覧できます。2次試験は記述式で、このサイトは現在1次試験だけに対応しています。"),
    ("1次試験はどのような形式ですか？",
     "科目Ⅰ（170分・170点）・科目Ⅱ（100分・100点）・科目Ⅲ（90分・90点）の3科目で、すべて正解が1つの選択式（計算問題・穴埋め問題を含む）です。"
     "国内の会場（東京の一部を除く）はCBT方式、東京の一部会場と海外はマークシート方式です。問題数は協会の公式サイトでは確認できませんでした。"),
    ("科目ごとの配点の割合は決まっていますか？",
     "協会のスタディ・ガイドでは、科目Ⅱの財務分析とコーポレート・ファイナンスの配点の割合はおおむね3：1、"
     "科目Ⅲの市場と経済の分析・数量分析と確率・統計・職業倫理・行為基準はおおむね6：2：1が目安とされています。このサイトの過去問形式の問題数も、この比率に合わせています。"),
    ("合格率はどのくらいですか？",
     "協会の試験データでは、1次試験（3科目の単純合計）の合格者の比率は2026年春44.6%・秋49.6%です。合否は上位の一定割合の受験者の平均得点を基準に決まり、"
     "科目Ⅲは職業倫理・行為基準の得点が一定水準に達しないと不合格になります。"),
    ("誰でも受験できますか？",
     "受験には協会の第1次レベル講座の受講が必要です（講座はどなたでも受講できます）。受講した年度の試験は受けられず、翌年から原則3年間受験できます。"),
    ("このサイトの過去問形式の問題は、本番の試験問題ですか？",
     "いいえ。掲載している問題はすべて編集部が作成したオリジナル問題で、本番の過去問や講座テキストの内容を再現したものではありません。"
     "会社法などの法令、企業会計基準、協会が公開している証券アナリスト職業行為基準、ファイナンスと経済学の標準的な理論をもとに作成し、全問に解説と根拠を付けています。"),
]


def faq_parts(faq: list[tuple[str, str]]) -> tuple[str, dict]:
    html_ = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in faq)
    ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
    return html_, ld


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    n_i, n_p, n_m = len(ichi), len(prac), len(mock)
    n_g = {g: sum(1 for r in mock if int(r["set"]) == g) for g in GRADE_NAME}
    n_ig = {g: sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g) for g in GRADE_NAME}
    n_pg = {g: sum(1 for r in prac if FIELD_GRADE[r["field"]] == g) for g in GRADE_NAME}
    title = fit_title(f"{EXAM1} 過去問", f"科目Ⅰ・Ⅱ・Ⅲの過去問形式{n_m}問・公開状況（無料）", BRAND)
    desc = fit_desc(f"{EXAM1}の過去問は受講者向けに提供され、一般には公開されていません。代わりに使える過去問形式{n_m}問"
                    f"（科目Ⅰ{n_g[1]}問・科目Ⅱ{n_g[2]}問・科目Ⅲ{n_g[3]}問）・実践演習{n_p}問・一問一答{n_i}問を全問解説つきで無料公開。",
                    f"{EXAM1}の過去問は受講者向けに提供され、一般には公開されていません。代わりに使える過去問形式{n_m}問・"
                    f"実践演習{n_p}問・一問一答{n_i}問を全問解説つきで無料公開。")
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])
    grade_links = "".join(
        f'<li><a href="{p}{grade_hub(g)}">{esc(exam_g(g))}の過去問（{esc(GRADE_INFO[g]["scope"])}・{GRADE_INFO[g]["time"]}）</a>：'
        f'過去問形式{n_g[g]}問。<a href="{p}{ichi_index(g)}">一問一答{n_ig[g]}問</a>・<a href="{p}{prac_index(g)}">実践演習{n_pg[g]}問</a>もあります。</li>'
        for g in GRADE_NAME)
    field_links = "".join(f'<li><a href="{p}{field_path(f)}">{esc(EXAM)}1次の過去問（{esc(FIELD_NAME[f])}）</a>　{GRADE_NAME[FIELD_GRADE[f]]}</li>' for f in FIELD_ORDER)
    faq_html, faq_ld = faq_parts(KAKOMON_FAQ)
    ld_items = [(f"{exam_g(g)}の過去問", grade_hub(g)) for g in GRADE_NAME]
    ld_items += [(f"{EXAM}1次の過去問（{FIELD_NAME[f]}）", field_path(f)) for f in FIELD_ORDER]
    item_ld = {"@type": "ItemList", "name": f"{EXAM}1次試験の過去問（科目別・分野別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name,
         "url": f"{ORIGIN}/{u}".replace("/index.html", "/")} for i, (name, u) in enumerate(ld_items)]}
    t = date.today()
    level_list = "".join(f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（過去問形式{sum(1 for r in mock if r['level'] == lv)}問）</li>" for lv in LEVELS)
    mix_rows = "".join(
        f'<tr><th>{GRADE_NAME[FIELD_GRADE[f]]}　<a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th><td>{sum(1 for r in mock if r["field"] == f)}問</td>'
        f'<td>{sum(1 for r in prac if r["field"] == f)}問</td><td>{sum(1 for r in ichi if r["field"] == f)}問</td></tr>' for f in FIELD_ORDER)
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM1)}の過去問対策（科目Ⅰ・Ⅱ・Ⅲ）</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">結論：過去問は受講者向けで、一般には公開されていません</h2>
<p>{ORG}は、2017年〜2025年春に実施した1次試験の問題を、<strong>第1次レベル講座の受講者向けのデジタル教材（e-Learning）</strong>で提供しています。協会の公式サイトには、<strong>一般向けに過去問を公開・販売している案内は見当たりません</strong>。また協会は、2021年以前の問題はプログラム改定前の講座テキストに基づく出題だと注意しています。</p>
<p>1次試験の出題範囲は第1次レベル講座のすべての学習ポイントで、講座テキストの内容から出題されます。<strong>講座テキストの理解を学習の中心にし、問題演習で知識を定着させる</strong>のが基本の対策です。このサイトでは、択一式の<strong>過去問形式の問題{n_m}問</strong>と、実践演習{n_p}問・一問一答{n_i}問を、全問解説つきで無料公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="#k-grade">科目を選んで過去問形式を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#k-field">分野別の過去問を見る</a>
</div>
</section>

<section class="q-block" aria-labelledby="k-grade">
<h2 id="k-grade" class="q-h2">科目別の過去問（科目Ⅰ・Ⅱ・Ⅲ）</h2>
<p>1次試験は3科目に分けて行われ、科目ごとに合否が決まります。科目ごとに過去問形式の問題を用意しています。</p>
<ul>{grade_links}</ul>
</section>

<section class="q-block" aria-labelledby="k-mix">
<h2 id="k-mix" class="q-h2">問題の構成（分野別・水準別）</h2>
<p>過去問形式の問題は、科目の配点（170点：100点：90点）の比率で作った1セット（科目Ⅰ85問・科目Ⅱ50問・科目Ⅲ45問）を<strong>2回分</strong>掲載しています（各科目の前半が第1回、後半が第2回）。本番の科目ごとの問題数は、協会の公式サイトでは確認できませんでした。科目の中の配分は、協会のスタディ・ガイドの配点の割合（科目Ⅱは3：1、科目Ⅲは6：2：1）と、協会が公開している学習ポイントの数に合わせています。計算問題は、選択肢を数値の小さい順に並べ、誤りの選択肢をよくある計算の誤り（符号の取り違え、年率と期間の取り違え、単純平均と加重平均の取り違えなど）から作っています。各問題は次の3つの水準に分けています。</p>
<ul>{level_list}</ul>
<table class="uw-mix"><thead><tr><th>科目・分野</th><th>過去問<br>形式</th><th>実践<br>演習</th><th>一問<br>一答</th></tr></thead><tbody>{mix_rows}</tbody></table>
</section>

<section class="q-block" aria-labelledby="k-field">
<h2 id="k-field" class="q-h2">分野別の過去問（要点まとめつき）</h2>
<p>分野ごとに、要点のまとめと過去問形式の問題・解説を1ページにまとめています。</p>
<ul>{field_links}</ul>
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">{esc(EXAM)}1次試験の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験日程・受験資格・出題範囲は変わることがあります。受験前に<a href="{TEST_URL}" target="_blank" rel="noopener">{ORG}の公式サイト</a>で必ず確認してください。</p>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問形式の問題を使った勉強法</h2>
<ol>
<li><strong>講座テキストで学習ポイントを理解する</strong>：出題元は講座テキストです。各章の学習ポイントと章末の練習問題を軸に、全体像をつかみます。</li>
<li><strong>一問一答で用語・定義・公式を固める</strong>：正誤を分ける細かい知識を1文ずつ確認します。→ 一問一答 <a href="{p}{ichi_index(1)}">科目Ⅰ（{n_ig[1]}問）</a>・<a href="{p}{ichi_index(2)}">科目Ⅱ（{n_ig[2]}問）</a>・<a href="{p}{ichi_index(3)}">科目Ⅲ（{n_ig[3]}問）</a></li>
<li><strong>実践演習で計算と択一式に慣れる</strong>：債券価格・ポートフォリオのリスク・NPV・回帰分析などの計算問題を、手を動かして解きます。→ 実践演習 <a href="{p}{prac_index(1)}">科目Ⅰ（{n_pg[1]}問）</a>・<a href="{p}{prac_index(2)}">科目Ⅱ（{n_pg[2]}問）</a>・<a href="{p}{prac_index(3)}">科目Ⅲ（{n_pg[3]}問）</a></li>
<li><strong>過去問形式の問題で科目を通して解く</strong>：分野をまたいで続けて解き、苦手な分野を見つけます。→ <a href="{p}{grade_hub(1)}">科目Ⅰ（{n_g[1]}問）</a>・<a href="{p}{grade_hub(2)}">科目Ⅱ（{n_g[2]}問）</a>・<a href="{p}{grade_hub(3)}">科目Ⅲ（{n_g[3]}問）</a></li>
<li><strong>職業倫理・行為基準は取りこぼさない</strong>：科目Ⅲは倫理の得点が一定水準に届かないと不合格になります。協会が公開している職業行為基準の全文を読み、一問一答で確認します。</li>
<li><strong>間違えた問題を解き直す</strong>：学習アプリの「復習」では、間違えた問題だけを解き直せます。記録はお使いのブラウザ内にのみ保存されます。</li>
</ol>
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(EXAM)}1次試験の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">このサイトの問題について</h2>
<p>掲載している問題は、会社法・金融商品取引法などの法令、企業会計基準、協会が公開している証券アナリスト職業行為基準、ファイナンスと経済学・統計学の標準的な理論をもとに編集部が作成したオリジナル問題です。講座テキストや過去問の内容を再現したものではありません。詳しくは<a href="{p}about.html">このサイトについて</a>をご覧ください。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld, item_ld]) + with_related(body, depth) + foot(depth))


def build_kakomon_grade_hubs(mock: list[dict], prac: list[dict], ichi: list[dict]) -> None:
    for g, info in GRADE_INFO.items():
        rows = kako_sorted([r for r in mock if int(r["set"]) == g])
        if not rows:
            continue
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        path = grade_hub(g)
        depth = path.count("/")
        p = rel(depth)
        n = len(rows)
        fids = grade_fields(g)
        n_p = sum(1 for r in prac if FIELD_GRADE[r["field"]] == g)
        n_i = sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)
        title = fit_title(f"{ex} 過去問", (f"{info['scope']}の過去問形式{n}問（無料・解説つき）" if len(info["scope"]) <= 25
                                            else f"過去問形式{n}問と分野別の要点（無料・解説つき）"), BRAND)
        desc = fit_desc(f"{ex}の過去問対策（{info['scope']}・{info['time']}）。過去問は一般に公開されていないため、"
                        f"代わりに使える過去問形式{n}問を全問解説つきで無料公開。実践演習{n_p}問・一問一答{n_i}問もあります。",
                        f"{ex}の過去問対策（{info['time']}）。過去問は一般に公開されていないため、"
                        f"代わりに使える過去問形式{n}問を全問解説つきで無料公開。実践演習{n_p}問・一問一答{n_i}問もあります。")
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", None)]
        level_list = "".join(
            f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（{sum(1 for r in rows if r['level'] == lv)}問）</li>" for lv in LEVELS)
        mix_rows = "".join(
            f'<tr><th><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th><td>{sum(1 for r in rows if r["field"] == f)}問</td></tr>'
            for f in fids)
        field_links = "".join(f'<li><a href="{p}{field_path(f)}">{esc(EXAM)}1次の過去問（{esc(FIELD_NAME[f])}）</a></li>' for f in fids)
        secs = []
        for f in fids:
            items = [r for r in rows if r["field"] == f]
            secs.append(f"""<section class="q-block" id="{FIELD_SLUG[f]}">
<h3 class="q-h2"><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}の過去問（{len(items)}問）</a></h3>
<ul class="q-similar-list">{kako_items(depth, items)}</ul>
</section>""")
        faq = [
            (f"{ex}の過去問はありますか？",
             f"{ORG}は、2017年〜2025年春の1次試験の問題を受講者向けのデジタル教材で提供しています。協会の公式サイトには、一般向けに公開・販売している案内は見当たりません。"
             f"このページの問題は、過去問の代わりに使えるよう編集部が作成したオリジナルの過去問形式の問題です。"),
            (f"{gname}の出題範囲は何ですか？",
             f"{gname}は「{info['scope']}」の学習分野が対象で、第1次レベル講座のすべての学習ポイントから出題されます。試験時間・配点は{info['time']}です（協会のスタディ・ガイドより）。"),
            ("科目ごとに受験できますか？",
             "1次試験は3科目に分けて行われ、科目別に受験できます（協会の案内より）。3科目すべてに合格すると第2次レベル講座に進めます。"),
            ("分野の分け方は講座テキストと同じですか？",
             f"分野は協会が公開している学習分野の名称に合わせています。{info['mix']}"),
        ]
        faq_html, faq_ld = faq_parts(faq)
        item_ld = {"@type": "ItemList", "name": f"{ex}の過去問（分野別）", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": f"{EXAM}1次の過去問（{FIELD_NAME[f]}）",
             "url": f"{ORIGIN}/{field_path(f)}".replace("/index.html", "/")} for i, f in enumerate(fids)]}
        study = "".join(f"<li>{esc(t)}</li>" for t in info["study"])
        others = "".join(f'<li><a href="{p}{grade_hub(o)}">{esc(exam_g(o))}の過去問（{esc(GRADE_INFO[o]["scope"])}）</a></li>' for o in GRADE_NAME if o != g)
        t = date.today()
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問対策（{esc(info['scope'])}）</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="g-ans">
<h2 id="g-ans" class="q-h2">結論：{gname}の過去問は一般には公開されていません</h2>
<p>{ORG}は、1次試験の過去問を<strong>講座の受講者向けのデジタル教材</strong>で提供しており、協会の公式サイトには一般向けに公開・販売している案内は見当たりません。{gname}は「<strong>{esc(info['scope'])}</strong>」が対象で、試験時間・配点は<strong>{info['time']}</strong>です。</p>
<p>このページでは、過去問の代わりに使える<strong>{gname}の過去問形式（択一式）の問題{n}問</strong>を、全問解説つきで無料公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#{anchor_g('past', g)}">{gname}の過去問形式を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#g-list">問題の一覧を見る</a>
</div>
<p class="site-page-note">学習アプリの過去問形式では、「科目を選ぶ」で{gname}を選ぶと{gname}の問題だけを続けて解けます（上のボタンからは{gname}を選んだ状態で開きます）。</p>
</section>

<section class="q-block" aria-labelledby="g-mix">
<h2 id="g-mix" class="q-h2">{gname}の問題の構成</h2>
<p>{esc(info['mix'])}過去問形式は同じ配分のセットを2回分（問1〜問{n // 2}が第1回、問{n // 2 + 1}〜問{n}が第2回）掲載しています。本番の問題数は協会の公式サイトでは確認できませんでした。各問題は次の3つの水準に分けています。</p>
<ul>{level_list}</ul>
<table class="uw-mix"><thead><tr><th>分野</th><th>問題数</th></tr></thead><tbody>{mix_rows}</tbody></table>
</section>

<section class="q-block" aria-labelledby="g-field">
<h2 id="g-field" class="q-h2">{gname}の分野別の過去問（要点まとめつき）</h2>
<ul>{field_links}</ul>
</section>

<section class="q-block" aria-labelledby="g-more">
<h2 id="g-more" class="q-h2">{gname}の一問一答・実践演習</h2>
<p>過去問形式の問題に取り組む前後に、一問一答で知識を1つずつ確認し、実践演習で計算と択一式の問題に慣れておくと効果的です。</p>
<ul>
<li><a href="{p}{ichi_index(g)}">{esc(ex)}の一問一答（{n_i}問）</a> ・ <a href="{p}index.html#{anchor_g('ichimondou', g)}">学習アプリで解く</a></li>
<li><a href="{p}{prac_index(g)}">{esc(ex)}の実践演習（{n_p}問）</a> ・ <a href="{p}index.html#{anchor_g('orig', g)}">学習アプリで解く</a></li>
</ul>
</section>

<section aria-labelledby="g-list-h" id="g-list">
<h2 class="q-h2" id="g-list-h">{gname}の過去問形式の問題 一覧（全{n}問）</h2>
{''.join(secs)}
</section>

<section class="q-block" aria-labelledby="g-how">
<h2 id="g-how" class="q-h2">{gname}の勉強法</h2>
<ol>{study}</ol>
</section>

<section aria-labelledby="g-faq">
<h2 id="g-faq" class="q-h2">{esc(ex)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">ほかの科目の過去問</h2>
<ul>
{others}
<li><a href="{p}kakomon/index.html">{esc(EXAM)}1次試験の過去問対策（公開状況・勉強法）</a></li>
</ul>
<p class="site-page-note">掲載している問題は、法令・企業会計基準・証券アナリスト職業行為基準・ファイナンスと経済学の標準的な理論など公開されている情報をもとに編集部が作成したオリジナル問題です。講座テキストや過去問の内容を再現したものではありません。</p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[faq_ld, item_ld]) + body + foot(depth))


# ---------------------------------------------------------------- SPA データ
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
        labels[str(s)] = KAKO_LABEL.format(grade=GRADE_NAME[s])
        mq.append({"id": s * 1000 + int(r["no"]), "year": s, "num": int(r["no"]), "field": r["field"],
                   "text": stem_text(r), "opts": [r[f"opt{k}"] for k in "1234"], "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": kako_path(r)})
    write("exam-site-data-past.js",
          "// AUTO-GENERATED by tools/build.py — data/kakomon.csv を編集し再生成（過去問形式の問題。年度の代わりに科目で管理）\n"
          f"const CSV_IMPORTED_PAST_YEAR_COUNT = {len(labels)};\n"
          f"const CSV_IMPORTED_YEAR_LABELS = {json.dumps(labels, ensure_ascii=False)};\n"
          'const CSV_IMPORTED_PRACTICE_POOL_YEARS = ["orig"];\n'
          f"const CSV_IMPORTED_QUESTIONS = {json.dumps(mq, ensure_ascii=False, indent=2)};\n\n"
          "if (typeof applyCsvImportedQuestions === 'function') {\n  applyCsvImportedQuestions();\n}\n")

    write("site-config.js", f"window.SITE_CONFIG = {json.dumps(CFG, ensure_ascii=False, indent=2)};\n")
    return len(rows), len(pq), len(mq)


# ---------------------------------------------------------------- 土台ページの差し替え
GLOBAL_REPLACE = [
    ("登録販売者試験の学習を支援する無料Webサイト「登録販売者対策マスター」の運営・編集主体。厚生労働省「試験問題の作成に関する手引き」に沿った実践演習と一問一答を制作・公開しています。", CFG["organizationDescription"]),
    ("tohan.shikaku-master.jp", DOMAIN),
    ('<span class="logo-mark-line">登録販売者</span>', f'<span class="logo-mark-line">{CFG["brandLogoTop"]}</span>'),
    ('title="登録販売者対策マスター">登販<', f'title="{BRAND}">{CFG["brandMark"]}<'),
    ("登録販売者対策マスター", BRAND),
    ("登録販売者対策サイト", "証券アナリスト対策サイト"),
    ("登録販売者対策のトップへ", "証券アナリスト対策のトップへ"),
    ("登録販売者試験", "証券アナリスト1次試験"),
    ("登録販売者", EXAM),
    ("アンダーライティング対策マスター", BRAND),
    ("#2E7D5B", ACCENT),
    ("#2e7d5b", ACCENT),
]

# 同じ shikaku-master.jp の中にある別のサイト（/underwriting/ など）と学習記録が混ざらないよう、
# ブラウザ保存の名前に「sa:」を付ける（localStorage は同じドメインの全ページで共通のため）
STORAGE_SHIM = ("<script>(function(){try{var P='sa:',S=Storage.prototype,g=S.getItem,s=S.setItem,r=S.removeItem;"
                "S.getItem=function(k){return g.call(this,P+k)};S.setItem=function(k,v){return s.call(this,P+k,v)};"
                "S.removeItem=function(k){return r.call(this,P+k)};}catch(e){}})();</script>")

# 学習アプリの「級」を「科目」として使う。あわせて、土台に残る「本番と同じ」「予想模試」を置き換える
# （選択肢の数などが本番と同じかは協会サイトで確認できていない。予想模試は有料で別に販売する予定のため無料サイトでは使わない）
APP_REPLACE = [
    ("で本番と同じ120問の時間配分を確かめませんか？", "で力試ししませんか？"),
    ("本番と同じ形式（4択", "択一式（4択"),
    ("本番と同じく分野（公式テキストの章）順に", "分野順に"),
    ("本番想定の予想模試3回分", "追加の問題"),
    ("予想模試3回分", "追加の問題"),
    ("本番形式の予想模試", "有料の問題集"),
    ("有料の予想模試（note）", "有料の問題集（note）"),
    ("予想模試＋分野別問題集", "分野別問題集のセット"),
    ("有料の予想模試・問題集・セット", "有料の問題集・セット"),
    ("予想模試", "有料の問題集"),
    ("var GRADE_LABEL={1:'初級',2:'中級',3:'上級'};", "var GRADE_LABEL={1:'科目Ⅰ',2:'科目Ⅱ',3:'科目Ⅲ'};"),
    ("級を選ぶ</h2>", "科目を選ぶ</h2>"),
    ('aria-label="級"', 'aria-label="科目"'),
    ("!(f.grade>1)", "true"),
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
    title = fit_title(f"{EXAM1} 過去問", "科目Ⅰ・Ⅱ・Ⅲの過去問形式・一問一答（無料・解説つき）", BRAND)
    desc = (f"{EXAM1}の過去問対策サイト。過去問は一般に公開されていないため、科目Ⅰ・Ⅱ・Ⅲの過去問形式{n_mock}問・"
            f"実践演習{n_prac}問・一問一答{n_ichi}問を全問解説つきで無料公開。スマホですぐ学習できます。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": "証券分析・財務分析・経済・統計・職業倫理（証券アナリスト1次試験）",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="証券アナリスト,過去問,1次試験,過去問形式,一問一答,科目1,科目2,科目3,日本証券アナリスト協会">
<meta name="robots" content="index, follow">
<meta name="application-name" content="{esc(BRAND)}">
<link rel="canonical" href="{ORIGIN}/" id="canonical-link">
<meta property="og:type" content="website">
<meta property="og:url" content="{ORIGIN}/">
<meta property="og:title" content="{esc(BRAND)}｜{esc(EXAM1)} 無料学習プラットフォーム">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:locale" content="ja_JP">
<meta property="og:site_name" content="{esc(BRAND)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(BRAND)}｜{esc(EXAM1)} 無料学習プラットフォーム">
<meta name="twitter:description" content="{esc(desc)}">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
</script>
""", title


def index_noscript() -> str:
    fl = "".join(f'<li>{esc(exam_g(g))}（{esc(GRADE_INFO[g]["scope"])}）：<a href="{grade_hub(g)}">過去問</a> ・ '
                 f'<a href="{prac_index(g)}">実践演習</a> ・ <a href="{ichi_index(g)}">一問一答</a></li>' for g in GRADE_NAME)
    return f"""    <noscript>
      <div style="max-width:860px;margin:40px auto;padding:0 20px;font-family:sans-serif;line-height:1.8">
        <h1>{esc(BRAND)}｜{esc(EXAM1)} 無料学習プラットフォーム</h1>
        <p>証券アナリスト1次試験（科目Ⅰ・Ⅱ・Ⅲ）を学ぶ無料の学習プラットフォームです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>主な機能</h2>
        <ul>
          <li><strong>一問一答</strong>：用語・定義・公式を1文ずつ○×で確認する問題</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題（計算問題を含むオリジナル問題）</li>
          <li><strong>過去問形式</strong>：択一式で科目ごとに出題するオリジナル問題（<a href="kakomon/index.html">過去問対策</a>）</li>
        </ul>
        <h2>対応科目</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="q/practice/index.html">実践演習一覧</a> ・ <a href="q/ichimon/index.html">一問一答一覧</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは「過去問形式」の問題として使う（過去問は一般に公開されていないため）。
    s = s.replace("（過去問）ではありません", "\0KEEP\0")
    s = s.replace("_pageSeo('過去問演習', '{exam}の過去問を年度別・分野別に絞り込んで学習。'",
                  "_pageSeo('過去問形式の問題', '{exam}1次試験の過去問形式（択一式）の問題を、科目別・分野別に絞り込んで解けます。'")
    s = s.replace("過去問を年度別・分野別", "過去問形式の問題を科目別・分野別")
    s = s.replace("過去問を味方につけましょう", "過去問形式の問題で力試ししましょう")
    s = s.replace("過去問を解く", "過去問形式の問題を解く")
    s = re.sub(r"過去問(?!形式)", "過去問形式", s)
    s = s.replace("\0KEEP\0", "（過去問）ではありません")
    seo, title = index_seo_head(n_ichi, n_prac, n_mock)
    s = replace_block(s, "<!--INDEX_SEO_HEAD-->", "<!--/INDEX_SEO_HEAD-->", seo)
    s = replace_block(s, "<!--INDEX_NOSCRIPT-->", "<!--/INDEX_NOSCRIPT-->", index_noscript())
    if "<head>" not in s:
        raise SystemExit("差し替え対象が見つかりません: 保存名の切り替え")
    s = s.replace("<head>", "<head>\n" + STORAGE_SHIM, 1)
    s = top_h1_fix(s, f"{EXAM1}の過去問対策（科目Ⅰ・Ⅱ・Ⅲ）")
    fields_js = ",\n".join(
        f'      {{ id: "{f["id"]}", name: "{f["name"]}", aliases: {json.dumps(f["aliases"], ensure_ascii=False)}, legacyGlossaryCat: "{f["id"]}", grade: {FIELD_GRADE[f["id"]]} }}'
        for f in FIELDS)
    s = re.sub(r'      \{ id: "ch1".*?legacyGlossaryCat: "ch5" \}', lambda m: fields_js, s, flags=re.S)
    s = re.sub(r'(<span class="exam-ready-tag"[^>]*>)手引き（令和8年4月一部改訂）対応(</span>)',
               lambda m: m.group(1) + esc(EDITION_LABEL) + m.group(2), s)
    s = re.sub(r"※ 掲載問題は、厚生労働省「試験問題の作成に関する手引き.*?</div>",
               lambda m: ("※ 掲載問題は、法令・企業会計基準・証券アナリスト職業行為基準・ファイナンスと経済学の標準的な理論をもとに編集部が作成したオリジナル問題で、"
                          "日本証券アナリスト協会の過去問ではなく、講座テキストの内容を再現したものでもありません。"
                          f'試験日程・受験資格などは<a href="{OFFICIAL_URL}" target="_blank" rel="noopener" style="color:var(--text2);text-decoration:underline">日本証券アナリスト協会</a>の公式情報をご確認ください。\n      </div>'),
               s, count=1, flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "科目と分野を選び、四肢択一（正しいもの・誤っているもの・計算）で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE + APP_REPLACE:
        s = s.replace(old, new)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'択一式で科目ごとに解きたい（{n_mock}問掲載）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "択一式で科目ごとに解きたい")
    s = s.replace("の公式情報をご確認ください。\n      </div>",
                  "の公式情報をご確認ください。"
                  f'過去問の公開状況と対策方法は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}1次試験の過去問対策</a>にまとめています。\n      </div>', 1)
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
        「<strong>{brand}</strong>」は、<strong>証券アナリスト1次試験</strong>（日本証券アナリスト協会。科目Ⅰ・Ⅱ・Ⅲ）の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習（四肢択一）・一問一答をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-purpose">
        <h2 id="sec-purpose">目的</h2>
        <p>証券アナリスト1次試験の受験者が、講座テキストで学んだ知識を問題演習で反復して確認できるようにすることを目的としています。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>一問一答</strong>：用語・定義・公式を1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題です（計算問題を含む{n_prac}問）。</li>
          <li><strong>過去問形式</strong>：択一式で科目ごとに出題するオリジナル問題です（科目Ⅰ・Ⅱ・Ⅲの計{n_mock}問）。分野別の要点まとめつき。</li>
          <li><strong>問題ごとのページ</strong>：各問題に個別のURLがあり、解説と根拠をそのまま確認できます。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
        <p>収録分野：{fields}</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>過去問ではありません</strong>：日本証券アナリスト協会の1次試験の過去問は、講座の受講者向けの教材として提供されています。掲載している問題はすべて編集部が作成したオリジナル問題で、過去問や講座テキストの内容を再現したものではありません。</li>
          <li><strong>根拠</strong>：会社法・金融商品取引法などの法令、企業会計基準委員会の会計基準、協会が公開している「証券アナリスト職業行為基準」、ファイナンス・経済学・統計学の標準的な理論と公式をもとに作成し、全問に根拠を示しています。計算問題の答えはすべて計算で検算しています。問題文と解説の作成には生成AIを使っています。</li>
          <li><strong>出題の比率</strong>：過去問形式の問題数は、協会のスタディ・ガイドに示された科目の配点（170点・100点・90点）と科目の中の配点の割合に合わせています。分野の名称は協会が公開している学習分野に合わせていますが、問題の内容は講座テキストの章立てに沿ったものではありません。</li>
          <li><strong>監修</strong>：現時点では、証券アナリストの有資格者による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、日本証券アナリスト協会とは関係ありません。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">講座の受講・試験日程・受験料・出題範囲は、<a href="{official}" target="_blank" rel="noopener">日本証券アナリスト協会</a>の公式情報で必ずご確認ください。法令や会計基準の改正により、正しい内容が変わることがあります。</p>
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
    fields = "、".join(f"{GRADE_NAME[g]}（{'・'.join(FIELD_NAME[f] for f in grade_fields(g))}）" for g in GRADE_NAME)
    s = s[:i] + ABOUT_MAIN.format(brand=BRAND, n_ichi=n_ichi, n_prac=n_prac, n_mock=n_mock, fields=fields,
                                  official=OFFICIAL_URL, domain=DOMAIN, today=f"{t.year}年{t.month}月{t.day}日") + s[j:]
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("about.html", s)

    s = (BASE / "related-sites.html").read_text(encoding="utf-8")
    links = "\n".join(
        f'          <li><a href="{l["url"]}" target="_blank" rel="noopener noreferrer">{esc(l["label"])}</a>\n            … {esc(l["description"])}</li>'
        for l in CFG["externalLinks"])
    s = re.sub(r'(<ul[^>]*>)\s*<li>\s*<a href="https://www\.mhlw\.go\.jp.*?</ul>',
               lambda m: m.group(1) + "\n" + links + "\n        </ul>", s, count=1, flags=re.S)
    s = s.replace("公的・準公的な公式サイトへのリンク集", "公式サイト・基準へのリンク集")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("related-sites.html", s)

    s = (BASE / "privacy.html").read_text(encoding="utf-8")
    s = s.replace("手引きの根拠を確認できます", "解説を確認できます")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("privacy.html", s)

    for name in ("seo-editorial.css", "site-analytics.js", "site-pages.css"):
        shutil.copy(BASE / name, DIST / name)
    write("site-q-index.js", STORAGE_SHIM[len("<script>"):-len("</script>")] + "\n" + (BASE / "site-q-index.js").read_text(encoding="utf-8"))
    theme = (BASE / "site-theme.css").read_text(encoding="utf-8")
    for old, new in GLOBAL_REPLACE:
        theme = theme.replace(old, new)
    # 対策サイト共通の表示崩れの修正（subsites/_shared/fixes.css）。デザインはカードのまま、本体に揃えない
    theme += (BASE.parent.parent / "_shared" / "fixes.css").read_text(encoding="utf-8")
    write("site-theme.css", theme)

    # Service Worker：控えの名前を「sa-pwa-」で始め、消すのも自分の控えだけにする（/underwriting/ の控えを消さない）
    sw = (BASE / "sw.js").read_text(encoding="utf-8")
    sw = re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'sa-pwa-{TODAY}';", sw)
    sw = must_sub(sw, "keys.filter((k) => k !== CACHE)", "keys.filter((k) => k !== CACHE && k.startsWith('sa-pwa-'))", "控えの削除")
    write("sw.js", sw)

    man = json.loads((BASE / "manifest.webmanifest").read_text(encoding="utf-8"))
    man.update({"name": BRAND, "short_name": "証券アナリスト対策", "description": CFG["siteDescription"], "theme_color": ACCENT})
    write("manifest.webmanifest", json.dumps(man, ensure_ascii=False, indent=2) + "\n")

    write("q/index.html", f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="0;url=practice/index.html">
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{ORIGIN}/q/practice/">
<title>問題一覧</title></head>
<body><p><a href="practice/index.html">問題一覧へ移動します</a></p></body></html>
""")
    brand_src = ROOT / "brand"
    shutil.copytree(brand_src, DIST / "assets" / "brand", dirs_exist_ok=True)
    shutil.copy(brand_src / "favicon.ico", DIST / "favicon.ico")


def build_sitemap() -> None:
    urls = ["", "about.html", "related-sites.html", "privacy.html"]
    for p in sorted(DIST.rglob("index.html")):
        rp = p.relative_to(DIST).as_posix()
        if rp in ("index.html", "q/index.html"):
            continue
        urls.append(rp)

    def prio(u: str) -> str:
        if u == "":
            return "1.0"
        if re.fullmatch(r"kakomon/(?:kamoku\d/)?index\.html", u):
            return "0.9"
        if u.startswith("kakomon/") and not re.match(r"kakomon/kamoku\d/q\d+/", u):
            return "0.8"
        if re.fullmatch(r"q/(?:practice|ichimon)/(?:kamoku\d/)?index\.html", u):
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
    """CSS・JS の住所に中身の要約値（?v=…）を付け、Service Worker の控えの名前も中身から決める。"""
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
    sw.write_text(re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'sa-pwa-{key}';", t), encoding="utf-8")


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


def check_links() -> None:
    """サイト内の相対リンクの行き先があるか確認する。"""
    bad = []
    attr = re.compile(r'(?:href|src)="([^"#?:]+)(?:[?#][^"]*)?"')
    for p in DIST.rglob("*.html"):
        for u in attr.findall(p.read_text(encoding="utf-8")):
            if u.startswith(("http", "//", "mailto", "javascript")) or "${" in u:
                continue
            target = (DIST / u[len(BASE_PATH) + 1:]) if u.startswith(BASE_PATH + "/") else (p.parent / u)
            if not target.resolve().is_relative_to(DIST):
                continue  # 本体の別のディレクトリ（ほかの分野サイト）へのリンクは、ここでは確かめない
            if target.is_dir() or u.endswith("/"):
                target = target / "index.html"
            if not target.exists():
                bad.append(f"{p.relative_to(DIST)}: {u}")
    if bad:
        raise SystemExit("行き先のないリンクがあります:\n" + "\n".join(sorted(set(bad))[:20]))


def add_root_robots() -> None:
    """出力先の親（資格マスター本体の公開物）に robots.txt があれば、こちらの sitemap を追記する。"""
    robots = DIST.parent / "robots.txt"
    if not robots.exists():
        return
    line = f"Sitemap: {ORIGIN}/sitemap.xml"
    t = robots.read_text(encoding="utf-8")
    if line not in t:
        robots.write_text(t.rstrip("\n") + "\n" + line + "\n", encoding="utf-8")


# 土台・下敷きのサイトの文言が残っていないか。「予想模試」は有料で販売する予定のため無料サイトでは使わない
LEFTOVER = ["登録販売", "手引き", "厚生労働", "都道府県", "医薬品", "tohan", "登販", "五肢", "予想模試", "本番と同じ", "過去問形式形式",
            "アンダーライティング", "危険選択", "初級", "中級", "上級", "CMA"]


def check_duplicates(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """問題文と正解がほぼ同じ問題を警告する（言い回しを変えただけの重複を防ぐ）。"""
    from difflib import SequenceMatcher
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


def check_answer_balance(prac: list[dict], mock: list[dict]) -> None:
    """正解の番号の偏りを確認する（分野ごとに各番号が全体の15%以上・同じ番号が4問以上続かない）。"""
    warn = []
    for kind, rows, order in (("実践演習", prac, prac_sorted(prac)), (KAKO, mock, kako_sorted(mock))):
        for fid in FIELD_ORDER:
            ans = [r["ans"] for r in order if r["field"] == fid]
            if not ans:
                continue
            cnt = {k: ans.count(k) for k in "1234"}
            if len(ans) >= 8 and min(cnt.values()) < 0.15 * len(ans):
                warn.append(f"  {kind} {FIELD_NAME[fid]}: 正解の番号の数 {cnt}")
        seq = [r["ans"] for r in order]
        run = 1
        for a, b in zip(seq, seq[1:]):
            run = run + 1 if a == b else 1
            if run == 4:
                warn.append(f"  {kind}: 正解{a}が4問以上続いています")
    if warn:
        print("【要確認】正解の番号に偏りがあります:")
        print("\n".join(warn))


def check_leftovers() -> None:
    bad = []
    for p in DIST.rglob("*"):
        if p.suffix not in (".html", ".js", ".json", ".webmanifest", ".css", ".xml", ".txt"):
            continue
        text = p.read_text(encoding="utf-8")
        for w in LEFTOVER:
            # 土台の学習アプリの「級」の仕組みの説明（画面には出ない注記）は対象外
            if w in ("初級", "中級", "上級") and p.name == "index.html" and p.parent == DIST:
                continue
            # 問題データ（ディフェンシブ業種の例としての医薬品など）から作るページは対象外
            rel_p = p.relative_to(DIST).as_posix()
            if w in ("医薬品",) and (rel_p.startswith(("kakomon/", "q/")) or p.name.startswith("exam-site-data-")):
                continue
            n = text.count(w)
            if n:
                bad.append(f"{p.relative_to(DIST)}: 「{w}」{n}件")
    if bad:
        print("【要確認】土台・下敷きのサイトの文言が残っています:")
        print("\n".join("  " + b for b in bad))
    # 「予想模試」（有料で別売りの予定）と「本番と同じ」（形式が同じか確認できていない）は1件でも残れば止める
    must_not = [b for b in bad if "「予想模試」" in b or "「本番と同じ」" in b]
    if must_not:
        raise SystemExit("生成物に「予想模試」または「本番と同じ」が残っています:\n" + "\n".join(must_not[:20]))


# 正解の選択肢だけが明らかに長い問題（長さで正解が推測できる）の割合の上限
LONG_ANSWER_RATIO = 1.3     # 正解が最長で、2番目に長い選択肢のこの倍を超えると「明らかに長い」とみなす
LONG_ANSWER_MAX_SHARE = 0.15


def check_long_answers(prac: list[dict], mock: list[dict]) -> None:
    """文章の選択肢（最長15字以上）の問題で、正解だけが明らかに長いものの割合を検査する。"""
    rows = [r for r in prac + mock if max(len(r[f"opt{k}"]) for k in "1234") >= 15]
    hits = []
    for r in rows:
        lens = [len(r[f"opt{k}"]) for k in "1234"]
        a = lens[int(r["ans"]) - 1]
        second = sorted(lens)[-2]
        if a == max(lens) and a > LONG_ANSWER_RATIO * second:
            hits.append(r)
    share = len(hits) / len(rows) if rows else 0
    print(f"正解だけが明らかに長い問題：{len(hits)}問／文章の選択肢の問題{len(rows)}問（{share:.0%}）")
    if share > LONG_ANSWER_MAX_SHARE:
        raise SystemExit(f"正解だけが明らかに長い問題の割合が{LONG_ANSWER_MAX_SHARE:.0%}を超えています")


def main() -> None:
    global DIST
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="出力先（既定: subsites/shoken-analyst/dist）")
    args = ap.parse_args()
    if args.out:
        DIST = Path(args.out).resolve()
    ichi, prac, mock = load()
    if DIST.exists():
        if any(DIST.iterdir()) and not (DIST / "exam-site-data-ichimondou.js").exists():
            raise SystemExit(f"{DIST} はこのサイトの出力先ではないようです（中身があるため中止）")
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    n_ichi, n_prac, n_mock = build_data_js(ichi, prac, mock)
    build_ichimon(ichi, prac)
    build_practice(prac)
    build_kakomon_questions(mock, prac)
    build_kakomon_fields(mock, prac, ichi)
    build_kakomon_hub(ichi, prac, mock)
    build_kakomon_grade_hubs(mock, prac, ichi)
    build_index(n_ichi, n_prac, n_mock)
    build_static_pages(n_ichi, n_prac, n_mock)
    build_sitemap()
    apply_base_path()
    version_assets()
    check_root_paths()
    check_links()
    add_root_robots()
    check_leftovers()
    check_duplicates(ichi, prac, mock)
    check_answer_balance(prac, mock)
    check_long_answers(prac, mock)
    # 検査がすべて済んでから、トップの大きな CSS・JS を外部ファイルに出す（表示速度の改善）
    externalize_index(DIST)
    n_pages = len(list(DIST.rglob("*.html")))
    print(f"一問一答 {n_ichi}問 / 実践演習 {n_prac}問 / 過去問形式 {n_mock}問 → {DIST}（HTML {n_pages}ページ）")


if __name__ == "__main__":
    main()
