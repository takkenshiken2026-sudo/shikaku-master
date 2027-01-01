#!/usr/bin/env python3
"""保育士試験対策マスター ビルド

アンダーライティング対策マスター（subsites/underwriting）と同じ仕組みで、
登録販売者対策マスターの公開版を土台（base/）にし、data/*.csv と site.json から次を生成する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice, kakomon/dai<回>kai）と一覧ページ
- 過去問対策の入口（kakomon/）・回ごとの一覧（kakomon/dai1kai/）・科目別の過去問ページ（kakomon/<科目>/）
- サイト名・科目・説明文の差し替え済みの index.html / about.html など
- sitemap.xml / manifest.webmanifest

資格マスター（shikaku-master.jp）の /hoikushi/ 配下に置く前提で、
サイト内の住所はすべて basePath（/hoikushi）から始まる形に書き換える。

使い方:
  python3 tools/build.py                       # dist/ に出力（確認用）
  python3 tools/build.py --out site/hoikushi   # 資格マスター本体の公開物に出力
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

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "base"
DATA = ROOT / "data"
DIST = ROOT / "dist"  # main() で --out に置き換える

CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
POINTS = json.loads((DATA / "points.json").read_text(encoding="utf-8"))
BRAND = CFG["brandName"]
EXAM = CFG["examName"]
ORIGIN = CFG["siteOrigin"].rstrip("/")
DOMAIN = ORIGIN.split("://", 1)[1]
BASE_PATH = CFG.get("basePath", "").rstrip("/")
ACCENT = CFG["theme"]["accent"]
FIELDS = CFG["fields"]
FIELD_NAME = {f["id"]: f["name"] for f in FIELDS}
FIELD_ORDER = [f["id"] for f in FIELDS]
FIELD_SLUG = {f["id"]: f["slug"] for f in FIELDS}
TODAY = date.today().isoformat()
KAKO = "過去問形式"
EDITION_LABEL = CFG.get("editionLabel", "{year}年版").replace("{year}", str(CFG.get("editionYear", date.today().year + 1)))
# 本番の科目別の問題数（1回分）。過去問形式の各回はこの数にそろえる
EXAM_COUNT = {f: (10 if FIELD_NAME[f] in ("教育原理", "社会的養護") else 20) for f in FIELD_ORDER}
EXAM_TIME = {f: ("30分" if EXAM_COUNT[f] == 10 else "60分") for f in FIELD_ORDER}
EXAM_FULL = {f: (50 if EXAM_COUNT[f] == 10 else 100) for f in FIELD_ORDER}
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "指針・法令の用語や数値を1つ知っていれば解ける問題",
              "標準": "複数の記述の正誤を組み合わせて判断する問題",
              "応用": "事例を読んで保育士の対応を判断する問題"}
OPT_KEYS = "12345"
STMT_KEYS = "abcde"
STMT_LABEL = dict(zip(STMT_KEYS, CFG.get("statementLabels", ["A", "B", "C", "D", "E"])))
OFFICIAL_URL = CFG["externalLinks"][0]["url"]
PAST_URL = "https://www.hoyokyo.or.jp/exam/pasttest/past-test.html"
ORG = "全国保育士養成協議会"

esc = html.escape


def set_name(s: int) -> str:
    return f"第{s}回"


def set_dir(s: int) -> str:
    return f"kakomon/dai{s}kai/"


def set_hub(s: int) -> str:
    return set_dir(s) + "index.html"


PRAC_INDEX = "q/practice/index.html"
ICHI_INDEX = "q/ichimon/index.html"
KAKO_HUB = "kakomon/index.html"


# ---------------------------------------------------------------- データ読込
def read_csv(prefix: str) -> list[dict]:
    """data/<prefix>_*.csv（科目ごとのファイル）をまとめて読む。"""
    rows: list[dict] = []
    files = sorted(DATA.glob(f"{prefix}_*.csv"))
    if not files:
        raise SystemExit(f"data/{prefix}_*.csv がありません")
    for path in files:
        with open(path, encoding="utf-8", newline="") as f:
            part = list(csv.DictReader(f))
        for i, r in enumerate(part, 2):
            if None in r or any(v is None for v in r.values()):
                raise SystemExit(f"{path.name}:{i} 列数が合いません")
            r["_file"] = f"{path.name}:{i}"
            # 問題文・解説の中の改行は \n と書く（CSV に改行を入れないため）
            for k in ("stem", "statement", "explanation"):
                if k in r:
                    r[k] = r[k].replace("\\n", "\n")
        rows += part
    return rows


def opts_of(r: dict) -> list[str]:
    return [r[f"opt{k}"] for k in OPT_KEYS]


def load() -> tuple[list[dict], list[dict], list[dict]]:
    ichi = read_csv("ichimon")
    prac = read_csv("practice")
    mock = read_csv("kakomon")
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
            errs.append(f"一問一答 {r['id']} の id が field（{r['field']}）で始まっていません")
        if not r["statement"] or not r["explanation"]:
            errs.append(f"一問一答 {r['id']} が空です")
        if not r.get("source"):
            errs.append(f"一問一答 {r['id']} の根拠（source）が空です")
        exp_head = "正しい記述です。" if r["answer"] == "○" else "誤りです。"
        if not r["explanation"].startswith(exp_head):
            errs.append(f"一問一答 {r['id']} の解説は「{exp_head}」で始めてください")
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        nos = [(r.get("set", ""), r["no"]) for r in rows]
        for dup in sorted({n for n in nos if nos.count(n) > 1}):
            errs.append(f"{kind} の番号が重複: {'-'.join(x for x in dup if x)}")
        for r in rows:
            key = f"{r.get('set', '')}-{r['no']}" if r.get("set") else r["no"]
            if r.get("level") not in LEVELS:
                errs.append(f"{kind} {key} の level が 基礎/標準/応用 ではありません")
            if not r.get("source"):
                errs.append(f"{kind} {key} の根拠（source）が空です")
            if r["ans"] not in tuple(OPT_KEYS):
                errs.append(f"{kind} {key} の ans が 1〜5 ではありません")
            if r["field"] not in FIELD_NAME:
                errs.append(f"{kind} {key} の field が不正: {r['field']}")
            if any(not o for o in opts_of(r)):
                errs.append(f"{kind} {key} の選択肢が空です")
            if len(set(opts_of(r))) != len(OPT_KEYS):
                errs.append(f"{kind} {key} の選択肢に同じものがあります")
            if not r["explanation"].startswith(f"正解は{r['ans']}"):
                errs.append(f"{kind} {key} の解説の正解番号が ans と一致しません")
    # 過去問形式は、各回とも本番と同じ科目別の問題数・科目の順にそろえる
    for s in sorted({int(r["set"]) for r in mock}):
        rows = sorted((r for r in mock if int(r["set"]) == s), key=lambda r: int(r["no"]))
        for f in FIELD_ORDER:
            n = sum(1 for r in rows if r["field"] == f)
            if n and n != EXAM_COUNT[f]:
                errs.append(f"{KAKO}{set_name(s)} の {FIELD_NAME[f]} は{n}問です（本番は{EXAM_COUNT[f]}問）")
        order = [FIELD_ORDER.index(r["field"]) for r in rows]
        if order != sorted(order):
            errs.append(f"{KAKO}{set_name(s)} の番号が科目の順になっていません")
    if errs:
        raise SystemExit("\n".join(errs))
    return ichi, prac, mock


def check_answer_balance(prac: list[dict], mock: list[dict]) -> None:
    """正解番号の偏りを検査する（科目ごとに各番号の数の差が2以下、同じ番号が4問以上続かない）。"""
    errs = []
    groups = [("実践演習", f, sorted((r for r in prac if r["field"] == f), key=lambda r: int(r["no"]))) for f in FIELD_ORDER]
    for s in sorted({int(r["set"]) for r in mock}):
        groups += [(f"{KAKO}{set_name(s)}", f, sorted((r for r in mock if int(r["set"]) == s and r["field"] == f),
                                                     key=lambda r: int(r["no"]))) for f in FIELD_ORDER]
    for kind, f, rows in groups:
        if not rows:
            continue
        cnt = [sum(1 for r in rows if r["ans"] == k) for k in OPT_KEYS]
        if max(cnt) - min(cnt) > 2:
            errs.append(f"{kind} {FIELD_NAME[f]}：正解番号の数 {dict(zip(OPT_KEYS, cnt))}")
        seq = [r["ans"] for r in rows]
        for i in range(len(seq) - 3):
            if len(set(seq[i:i + 4])) == 1:
                errs.append(f"{kind} {FIELD_NAME[f]}：正解{seq[i]}が4問続いています（no {rows[i]['no']}〜）")
                break
    if errs:
        raise SystemExit("正解番号が偏っています:\n" + "\n".join("  " + e for e in errs))


def check_option_length(prac: list[dict], mock: list[dict]) -> None:
    """正解の選択肢だけが長くて推測できる問題が多すぎないか検査する。
    文章の選択肢（組み合わせ・数値の選択肢を除く）のうち、正解が最も長く、かつ2番目に長い選択肢の1.3倍を超える問題を
    全体でも科目ごとでも15%以下、正解が最も長い問題（同じ長さを除く）を全体で40%以下とする。"""
    stat: dict[str, list[int]] = {f: [0, 0, 0] for f in FIELD_ORDER}  # 対象・最長・最長かつ1.3倍超
    for r in prac + mock:
        o = opts_of(r)
        if all(re.match(r"^[A-E]", x) for x in o) or all(re.match(r"^[0-9０-９]", x) for x in o):
            continue
        L = [len(x) for x in o]
        if max(L) < 15:
            continue
        a = int(r["ans"]) - 1
        s = sorted(L, reverse=True)
        st = stat[r["field"]]
        st[0] += 1
        if L[a] == s[0] and s[0] > s[1]:
            st[1] += 1
            if s[0] > 1.3 * s[1]:
                st[2] += 1
    tot, longest, over = (sum(v[i] for v in stat.values()) for i in range(3))
    bad = [f"{FIELD_NAME[f]}（対象{v[0]}問中{v[2]}問）" for f, v in stat.items() if v[0] and v[2] / v[0] > 0.15]
    if bad:
        raise SystemExit("正解の選択肢が長すぎる問題が多い科目があります：" + "、".join(bad))
    if tot and (over / tot > 0.15 or longest / tot > 0.40):
        raise SystemExit(f"正解の選択肢が長すぎる問題が多すぎます（対象{tot}問：正解が最長かつ1.3倍超 {over}問・正解が最長 {longest}問）")
    print(f"選択肢の長さ：対象{tot}問のうち、正解が最長 {longest}問（{longest / tot:.0%}）・最長かつ1.3倍超 {over}問（{over / tot:.0%}）")
    print("　科目別（正解が最長／最長かつ1.3倍超／対象）：" + "、".join(
        f"{FIELD_NAME[f]} {v[1]}/{v[2]}/{v[0]}" for f, v in stat.items()))


OBVIOUS = re.compile(r"一切|二度と|何もしない|好きなだけ|まったく|叱|強く注意|押さえつけ|すべて禁止")


def check_obvious_distractors(prac: list[dict], mock: list[dict]) -> None:
    """常識だけで外せる誤りの選択肢（「一切」「二度と」「叱る」など極端な語を含むもの）が多すぎないか検査する。
    1問の中に極端な誤りの選択肢が2つ以上ある問題は不可とし、1つ以上ある問題は全体の10%以下とする。"""
    two, one, tot = [], 0, 0
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        for r in rows:
            o = opts_of(r)
            a = int(r["ans"]) - 1
            n = sum(1 for i, x in enumerate(o) if i != a and OBVIOUS.search(x))
            tot += 1
            one += n >= 1
            if n >= 2:
                two.append(f"{kind}{set_name(int(r['set'])) if r.get('set') else ''} {FIELD_NAME[r['field']]} 問{r['no']}")
    if two:
        raise SystemExit("極端な語を含む誤りの選択肢が2つ以上ある問題があります：" + "、".join(two))
    if tot and one / tot > 0.10:
        raise SystemExit(f"極端な語を含む誤りの選択肢がある問題が多すぎます（{one}/{tot}問）")
    print(f"誤りの選択肢：極端な語を含む問題 {one}/{tot}問（{one / tot:.0%}）・2つ以上含む問題 0問")


def stem_text(r: dict) -> str:
    """SPA 用の問題文（A〜E の記述を含む）。"""
    parts = [r["stem"]]
    for k in STMT_KEYS:
        if r.get(k):
            parts.append(f"{STMT_LABEL[k]}　{r[k]}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------- 共通 HTML
def rel(depth: int) -> str:
    return "../" * depth


def head(depth: int, title: str, desc: str, path: str, *, robots: str = "index, follow",
         crumbs: list[tuple[str, str | None]] | None = None, extra_ld: list[dict] | None = None) -> str:
    p = rel(depth)
    url = f"{ORIGIN}/{path[:-len('index.html')] if path.endswith('index.html') else path}"
    graph = [{
        "@type": "WebPage", "@id": url + "#webpage", "url": url, "name": title, "description": desc,
        "inLanguage": "ja-JP", "isPartOf": {"@type": "WebSite", "name": BRAND, "url": ORIGIN + "/"},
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
.hk-level{{display:inline-block;padding:0 .6em;border-radius:999px;font-size:.85em;font-weight:600;border:1px solid currentColor}}
.hk-level--0{{color:#4a7a52}}.hk-level--1{{color:{ACCENT}}}.hk-level--2{{color:#a0522d}}
.q-source{{margin-top:1em;font-size:.92em;color:var(--text2,#555)}}
.hk-table{{width:100%;border-collapse:collapse;font-size:.9em}}.hk-table th,.hk-table td{{padding:.35em .4em;border-bottom:1px solid #e5e5e5;text-align:right}}.hk-table tbody th,.hk-table thead th:first-child{{text-align:left;font-weight:500}}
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
      <a href="https://shikaku-master.jp/c/c-2303.html">保育士の資格情報（資格マスター）</a>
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


MODES = [("kakomon", "過去問形式", KAKO_HUB), ("practice", "実践演習", PRAC_INDEX), ("ichimon", "一問一答", ICHI_INDEX)]


def tabs(current: str) -> str:
    lis = []
    for key, label, href in MODES:
        if key == current:
            lis.append(f'<li class="q-hub-tab is-current" data-mode="{key}"><span class="q-hub-tab-label" aria-current="page">{label}</span></li>')
        else:
            lis.append(f'<li class="q-hub-tab" data-mode="{key}"><a class="q-hub-tab-label" href="/{href}">{label}</a></li>')
    return f'<nav class="q-hub-links q-hub-links--tabs" aria-label="問題タイプ"><ul class="q-hub-tabs-list">{"".join(lis)}</ul></nav>'


def field_path(fid: str) -> str:
    return f"kakomon/{FIELD_SLUG[fid]}/index.html"


def kakomon_band(depth: int, field: str) -> str:
    """一問一答・実践演習のページから、科目別の過去問ページと過去問対策の入口へつなぐ。"""
    p = rel(depth)
    fname = FIELD_NAME[field]
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(EXAM)}の過去問対策</h2>
<p>{ORG}が公開している過去問は著作権の関係で転載できないため、このサイトでは本番と同じ科目・問題数で作った<strong>過去問形式の問題</strong>を全問解説つきで無料公開しています。</p>
<ul>
<li><a href="{p}{field_path(field)}">{esc(EXAM)}の過去問（{esc(fname)}）</a></li>
<li><a href="{p}{KAKO_HUB}">{esc(EXAM)}の過去問対策（公開状況・勉強法・よくある質問）</a></li>
</ul>
</aside>"""


def level_badge(r: dict) -> str:
    lv = r.get("level", "")
    return f'<span class="hk-level hk-level--{LEVELS.index(lv)}" title="{esc(LEVEL_NOTE[lv])}">{esc(lv)}</span>' if lv in LEVELS else ""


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
        for href, text in items)
    return f'<section class="q-block q-similar" aria-labelledby="q-similar-h"><h2 id="q-similar-h" class="q-h2">同じ科目の問題</h2><ul class="q-similar-list">{lis}</ul></section>'


def write(path: str, text: str) -> None:
    out = DIST / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")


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


def topic(r: dict) -> str:
    """題名に使う論点。CSV の topic 列があればそれを使い、無ければ問題文から取り出す。"""
    if r.get("topic"):
        return r["topic"]
    t = re.sub(r"\s+", "", r["stem"])
    t = re.sub(r"^次の(?:文は|うち|【事例】を読んで)、?", "", t)
    m = re.match(r"^(.+?)(?:に関する次の記述|に関する記述|の説明として|の組み合わせとして|として、|として正しい|として最も|として適切|はどれか|のうち|の一部である)", t)
    t = m.group(1) if m else t
    return short(t, 30)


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


def prac_path(r: dict) -> str:
    return f"q/practice/p{int(r['no'])}/index.html"


def kako_path(r: dict) -> str:
    return f"{set_dir(int(r['set']))}q{int(r['no']):03d}/index.html"


def kako_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (int(r["set"]), int(r["no"])))


def kako_subno(r: dict, mock: list[dict]) -> int:
    """科目の中での問題番号（本番と同じく科目ごとに問1から数える）。"""
    same = sorted((m for m in mock if m["set"] == r["set"] and m["field"] == r["field"]), key=lambda m: int(m["no"]))
    return [m["no"] for m in same].index(r["no"]) + 1


def build_ichimon(ichi: list[dict], prac: list[dict]) -> None:
    rows = ichi_sorted(ichi)
    list_label = "一問一答一覧"
    for i, r in enumerate(rows):
        depth = 4
        fname = FIELD_NAME[r["field"]]
        title = f"{EXAM} 一問一答「{short(r['statement'], 30)}」（{fname}）｜{BRAND}"
        desc = f"{EXAM}の一問一答（{fname}）。{short(r['statement'], 80)} ○か×かを答え、解説で根拠を確認できます。"
        prev = (ichi_path(rows[i - 1]), short(rows[i - 1]["statement"], 26)) if i > 0 else None
        nxt = (ichi_path(rows[i + 1]), short(rows[i + 1]["statement"], 26)) if i + 1 < len(rows) else None
        sims = [(prac_path(p), p["stem"]) for p in prac if p["field"] == r["field"]][:4]
        crumbs = [(list_label, ICHI_INDEX), (short(r['statement'], 30), None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("ichimon")}
<p class="q-meta-line">一問一答 · {esc(fname)}</p>
<h1 class="q-h1">{esc(EXAM)} 一問一答（{esc(fname)}）</h1>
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
{cta(depth, "一問一答", "ichimondou", ICHI_INDEX, r["field"])}
{seq_nav(depth, prev, nxt)}
{similar(depth, sims)}
{kakomon_band(depth, r["field"])}
</main>
"""
        write(ichi_path(r), head(depth, title, desc, ichi_path(r), crumbs=crumbs) + body + foot(depth))

    path = ICHI_INDEX
    depth = path.count("/")
    secs = []
    for fid in FIELD_ORDER:
        items = [r for r in rows if r["field"] == fid]
        if not items:
            continue
        lis = "".join(
            f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{ichi_path(r)}"><span class="q-similar-text">{esc(r["statement"])}</span></a></li>'
            for r in items)
        secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
    title = fit_title(f"{EXAM} 一問一答 {len(rows)}問", "科目別・解説つき", BRAND)
    desc = (f"{EXAM}の過去問対策に使える一問一答{len(rows)}問を筆記9科目に分けて掲載。"
            "保育所保育指針・児童福祉法などの定めを1文ずつ○×で確認できます。全問解説つき・無料。")
    toc = " ・ ".join(f'<a href="#{f}">{esc(FIELD_NAME[f])}</a>' for f in FIELD_ORDER)
    body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("ichimon")}
<h1 class="q-h1">{esc(EXAM)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、{ORG}の過去問ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#ichimondou">一問一答を学習アプリで解く ▶</a>
</div>
<p>科目：{toc}</p>
{about_block()}
{''.join(secs)}
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def about_block() -> str:
    a = CFG["seoAbout"]
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in a["facts"])
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(ans)}</dd>" for q, ans in a["faq"])
    return f"""<section class="q-block"><h2 class="q-h2">{esc(EXAM)}とは</h2>
<p>{esc(a['overview'])}</p>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験の情報は{ORG}の公式サイト（<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">{OFFICIAL_URL}</a>）で最新のものを確認してください。</p>
</section>
<section class="q-block"><h2 class="q-h2">{esc(a['faqHeading'])}</h2><dl>{faq}</dl></section>"""


# ---------------------------------------------------------------- 択一（実践演習・過去問形式）
def choice_body(r: dict) -> tuple[str, str]:
    stmts = ""
    labs = [k for k in STMT_KEYS if r.get(k)]
    if labs:
        lis = "".join(f'<li><strong>{STMT_LABEL[k]}</strong>　{esc(r[k])}</li>' for k in labs)
        stmts = f'<ol class="q-stmt-list" style="list-style:none;padding-left:0;">{lis}</ol>'
    opts = "".join(f'<li class="q-opt"><span class="q-opt-num">（{k}）</span> {esc(r["opt" + k])}</li>' for k in OPT_KEYS)
    return stmts, opts


def choice_page(r: dict, *, path: str, depth: int, mode: str, mode_label: str, anchor: str, list_href: str,
                h1: str, title: str, desc: str, prev, nxt, sims, crumbs, meta: str) -> str:
    stmts, opts = choice_body(r)
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs(mode)}
<p class="q-meta-line">{esc(meta)} · {level_badge(r)}</p>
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


def build_practice(prac: list[dict]) -> None:
    rows = sorted(prac, key=lambda r: int(r["no"]))
    list_label = "実践演習一覧"
    for i, r in enumerate(rows):
        fname = FIELD_NAME[r["field"]]
        k = int(r["no"])
        h1 = f"{EXAM} 実践演習 第{k}問（{fname}）"
        prev = (prac_path(rows[i - 1]), f"第{rows[i - 1]['no']}問") if i > 0 else None
        nxt = (prac_path(rows[i + 1]), f"第{rows[i + 1]['no']}問") if i + 1 < len(rows) else None
        sims = [(prac_path(p), p["stem"]) for p in rows if p["field"] == r["field"] and p is not r][:4]
        path = prac_path(r)
        write(path, choice_page(
            r, path=path, depth=path.count("/"), mode="practice", mode_label="実践演習", anchor="orig",
            list_href=PRAC_INDEX, h1=h1, meta=f"実践演習 · {fname}",
            title=f"{EXAM} 実践演習 第{k}問：{topic(r)}（{fname}）｜{BRAND}",
            desc=f"{EXAM}の実践演習 第{k}問（{fname}）。{short(r['stem'], 70)} 選択肢と解説を掲載。",
            prev=prev, nxt=nxt, sims=sims, crumbs=[(list_label, PRAC_INDEX), (h1, None)]))
    path = PRAC_INDEX
    depth = path.count("/")
    secs = []
    for fid in FIELD_ORDER:
        items = [r for r in rows if r["field"] == fid]
        if not items:
            continue
        lis = "".join(
            f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{prac_path(r)}"><span class="q-similar-text">第{r["no"]}問　{level_badge(r)}　{esc(r["stem"])}</span></a></li>'
            for r in items)
        secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
    title = fit_title(f"{EXAM} 実践演習 {len(rows)}問", "五肢択一・科目別・解説つき", BRAND)
    desc = (f"{EXAM}の過去問対策に使える実践演習{len(rows)}問を筆記9科目別に掲載。5つの選択肢から正解を1つ選ぶ形式で、"
            "保育所保育指針・児童福祉法などを根拠にした解説つき。無料で解けます。")
    toc = " ・ ".join(f'<a href="#{f}">{esc(FIELD_NAME[f])}</a>' for f in FIELD_ORDER)
    body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("practice")}
<h1 class="q-h1">{esc(EXAM)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、{ORG}の過去問ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#orig">実践演習を学習アプリで解く ▶</a>
</div>
<p>科目：{toc}</p>
{''.join(secs)}
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def kako_items(depth: int, rows: list[dict], mock: list[dict]) -> str:
    p = rel(depth)
    return "".join(
        f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{kako_path(r)}"><span class="q-similar-text">'
        f'{set_name(int(r["set"]))} {esc(FIELD_NAME[r["field"]])} 問{kako_subno(r, mock)}　{level_badge(r)}　{esc(r["stem"])}</span></a></li>'
        for r in rows)


def kako_inline(depth: int, r: dict, mock: list[dict]) -> str:
    """科目別ページに載せる問題（問題文・選択肢・正答と解説の開閉）。"""
    stmts, opts = choice_body(r)
    return f"""<section class="q-block">
<h3 class="q-h2">{set_name(int(r['set']))} 問{kako_subno(r, mock)}　{level_badge(r)}　<a href="{rel(depth)}{kako_path(r)}">{esc(topic(r))}</a></h3>
<div class="q-stem"><p>{nl2br(r['stem'])}</p>{stmts}</div>
<ol class="q-opts">{opts}</ol>
<details class="q-answer-acc"><summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body"><p>正答は <strong>（{r['ans']}）</strong> です。</p><p>{nl2br(r['explanation'])}</p>{source_html(r)}</div></details>
</section>"""


def build_kakomon_questions(mock: list[dict], prac: list[dict]) -> None:
    for s in sorted({int(r["set"]) for r in mock}):
        rows = kako_sorted([r for r in mock if int(r["set"]) == s])
        for i, r in enumerate(rows):
            fid = r["field"]
            fname = FIELD_NAME[fid]
            sub = kako_subno(r, mock)
            path = kako_path(r)
            depth = path.count("/")
            h1 = f"{EXAM} {KAKO}{set_name(s)} {fname} 問{sub}"
            lab = lambda m: f"{FIELD_NAME[m['field']]} 問{kako_subno(m, mock)}"
            prev = (kako_path(rows[i - 1]), lab(rows[i - 1])) if i > 0 else None
            nxt = (kako_path(rows[i + 1]), lab(rows[i + 1])) if i + 1 < len(rows) else None
            sims = [(kako_path(m), f"{lab(m)}　{m['stem']}") for m in rows if m["field"] == fid and m is not r][:3]
            sims += [(prac_path(m), f"実践演習　{m['stem']}") for m in prac if m["field"] == fid][:2]
            crumbs = [("過去問対策", KAKO_HUB), (f"{KAKO}{set_name(s)}", set_hub(s)), (f"{fname} 問{sub}", None)]
            write(path, choice_page(
                r, path=path, depth=depth, mode="kakomon", mode_label=KAKO, anchor=f"past-g{s}",
                list_href=set_hub(s), h1=h1, meta=f"{KAKO}{set_name(s)} · {fname}（全{EXAM_COUNT[fid]}問中 問{sub}）",
                title=f"{EXAM}の過去問形式 {fname} 問{sub}：{topic(r)}（{set_name(s)}）｜{BRAND}",
                desc=f"{EXAM}の過去問形式（{set_name(s)}・{fname} 問{sub}）。{short(r['stem'], 60)} 正答と解説つき。",
                prev=prev, nxt=nxt, sims=sims, crumbs=crumbs))


def build_kakomon_sets(mock: list[dict]) -> None:
    """回ごとの一覧（本番と同じ科目の順・問題数）。"""
    for s in sorted({int(r["set"]) for r in mock}):
        rows = kako_sorted([r for r in mock if int(r["set"]) == s])
        path = set_hub(s)
        depth = path.count("/")
        p = rel(depth)
        title = f"{EXAM}の過去問形式 {set_name(s)}（筆記9科目・{len(rows)}問・解説つき）｜{BRAND}"
        desc = (f"{EXAM}の筆記試験と同じ9科目・科目別の問題数（{len(rows)}問）で作った過去問形式の問題 {set_name(s)}。"
                "5つの選択肢から正解を1つ選ぶ形式で、全問に正答・解説・根拠つき。無料で解けます。")
        table = "".join(
            f'<tr><th><a href="#{FIELD_SLUG[f]}">{esc(FIELD_NAME[f])}</a></th><td>{sum(1 for r in rows if r["field"] == f)}問</td>'
            f'<td>{EXAM_TIME[f]}</td><td>{EXAM_FULL[f]}点</td></tr>' for f in FIELD_ORDER)
        secs = "".join(f"""<section class="q-block" id="{FIELD_SLUG[f]}">
<h2 class="q-h2"><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a>（{EXAM_COUNT[f]}問・{EXAM_TIME[f]}）</h2>
<ul class="q-similar-list">{kako_items(depth, [r for r in rows if r['field'] == f], mock)}</ul>
</section>""" for f in FIELD_ORDER if any(r["field"] == f for r in rows))
        crumbs = [("過去問対策", KAKO_HUB), (f"{KAKO}{set_name(s)}", None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の過去問形式 {set_name(s)}</h1>
<p>{esc(desc)} 問題は編集部が作成したオリジナル問題で、{ORG}の過去問ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past-g{s}">学習アプリで{set_name(s)}を解く ▶</a>
</div>
<p class="site-page-note">ほかの回：{"・".join(f'<a href="{p}{set_hub(o)}">{KAKO}{set_name(o)}</a>' for o in sorted({int(m["set"]) for m in mock}) if o != s)}（学習アプリでは「回を選ぶ」で切り替えられます）</p>
<section class="q-block"><h2 class="q-h2">科目と問題数（本番と同じ）</h2>
<table class="hk-table"><thead><tr><th>科目</th><th>問題数</th><th>本番の時間</th><th>満点</th></tr></thead><tbody>{table}</tbody></table>
<p class="site-page-note">合格基準は各科目とも満点の6割以上です。教育原理と社会的養護は、同じ回で両方とも6割以上が必要です。</p>
</section>
{secs}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


def build_kakomon_fields(mock: list[dict], prac: list[dict], ichi: list[dict]) -> None:
    for fid in FIELD_ORDER:
        fname = FIELD_NAME[fid]
        rows = kako_sorted([r for r in mock if r["field"] == fid])
        if not rows:
            continue
        path = field_path(fid)
        depth = path.count("/")
        p = rel(depth)
        n_p = sum(1 for r in prac if r["field"] == fid)
        n_i = sum(1 for r in ichi if r["field"] == fid)
        title = fit_title(f"{EXAM}の過去問（{fname}）", "問題と解説・要点まとめ", BRAND)
        desc = fit_desc(f"{EXAM}の過去問（{fname}）の対策。本番は{EXAM_COUNT[fid]}問・{EXAM_TIME[fid]}・{EXAM_FULL[fid]}点満点。"
                        f"五肢択一のオリジナル問題{len(rows)}問を正答・解説つきで掲載し、出題の要点もまとめています。",
                        f"{EXAM}の過去問（{fname}）の対策。"
                        f"五肢択一のオリジナル問題{len(rows)}問を正答・解説つきで掲載し、出題の要点もまとめています。")
        pt = POINTS[fid]
        points = "".join(f"<li>{esc(t)}</li>" for t in pt["points"])
        others = "".join(f'<li><a href="{p}{field_path(o)}">{esc(EXAM)}の過去問（{esc(FIELD_NAME[o])}）</a></li>'
                         for o in FIELD_ORDER if o != fid)
        crumbs = [("過去問対策", KAKO_HUB), (f"{fname}の過去問", None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の過去問（{esc(fname)}）</h1>
<p>{esc(EXAM)}の過去問は{ORG}が直近の回の分を公開していますが、著作権は協会にあり転載できません。このページでは「{esc(fname)}」について、本番と同じ科目・問題数の配分で作った<strong>過去問形式の問題</strong>（5つの選択肢から正解を1つ選ぶ形式）と、押さえておきたい要点をまとめています。問題は編集部が作成したオリジナル問題です。公式の過去問は<a href="{PAST_URL}" target="_blank" rel="noopener">協会の「過去の試験問題」</a>で確認できます。</p>
<section class="q-block" aria-labelledby="k-ov">
<h2 id="k-ov" class="q-h2">{esc(fname)}の出題</h2>
<p>本番は<strong>{EXAM_COUNT[fid]}問・{EXAM_TIME[fid]}・{EXAM_FULL[fid]}点満点</strong>で、6割以上で合格です。{esc(pt['overview'])}</p>
</section>
<section class="q-block" aria-labelledby="k-pt">
<h2 id="k-pt" class="q-h2">{esc(fname)}の要点</h2>
<ul>{points}</ul>
</section>
<section aria-labelledby="k-q">
<h2 id="k-q" class="q-h2">{esc(fname)}の過去問形式の問題（{len(rows)}問）</h2>
{''.join(kako_inline(depth, r, mock) for r in rows)}
</section>
<section class="q-block" aria-labelledby="k-more">
<h2 id="k-more" class="q-h2">この科目をさらに演習する</h2>
<ul>
<li><a href="{p}{PRAC_INDEX}#{fid}">実践演習（{esc(fname)}・{n_p}問）</a></li>
<li><a href="{p}{ICHI_INDEX}#{fid}">一問一答（{esc(fname)}・{n_i}問）</a></li>
<li><a href="{p}index.html#past">学習アプリで過去問形式の問題を続けて解く</a>（間違えた問題は「復習」で解き直せます）</li>
</ul>
</section>
<section class="q-block" aria-labelledby="k-oth">
<h2 id="k-oth" class="q-h2">ほかの科目の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}{KAKO_HUB}">{esc(EXAM)}の過去問対策（公開状況・勉強法・よくある質問）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 過去問対策の入口（「過去問」で検索する人向け）
KAKOMON_FAQ = [
    ("保育士試験の過去問はどこで見られますか？",
     "全国保育士養成協議会の公式サイトの「過去の試験問題」で、直近の回（現在は令和8年の前期・後期）の筆記試験の問題（PDF）と正答が公開されています。"
     "それより前の回は公式サイトには掲載されていません。"),
    ("過去問をコピーして使ったり、ほかのサイトに載せたりしてよいですか？",
     "協会の「ご利用にあたって」では、サイトに掲載している情報の著作権は協会にあり、無断で使用・転載することは固く断るとされています。"
     "自分で解いて学習する範囲で閲覧し、転載が必要な場合は協会に確認してください。このサイトの問題も、過去問を転載せずに編集部が作成しています。"),
    ("過去問に解説はありますか？",
     "公式に公開されているのは問題と正答だけで、解説はありません。このサイトの過去問形式の問題には、全問に解説と根拠（保育所保育指針の章や法令の条文など）を付けています。"),
    ("本番はどのような形式ですか？",
     "マークシート方式で、5つの選択肢から選びます。令和8年の試験では、問題文に「1つ選びなさい」「2つ選びなさい」「3つ選びなさい」と正答の数が示され、"
     "示された数と違う数を選ぶと不正解になると問題用紙に明記されています。○と×の正しい組み合わせを選ぶ問題や、語句の組み合わせを選ぶ問題、事例を読んで答える問題も出ます。"),
    ("問題数と試験時間は？",
     "教育原理と社会的養護は各10問・30分・50点満点、そのほかの7科目（保育原理・子ども家庭福祉・社会福祉・保育の心理学・子どもの保健・子どもの食と栄養・保育実習理論）は"
     "各20問・60分・100点満点です。合格基準は各科目とも満点の6割以上で、教育原理と社会的養護は同じ回で両方とも6割以上が必要です。"),
    ("どの時点の法令や指針から出題されますか？",
     "令和9年前期の筆記試験は、令和8年4月1日以前に施行された法令・保育所保育指針等に基づいて出題されると協会が案内しています。"
     "保育所保育指針は改定の審議が進んでいますが、令和9年前期は現行の指針（平成29年告示）が基準です。後期の基準日は、協会の案内が出てから確認してください。"),
    ("このサイトの過去問形式の問題は、本番と同じ問題ですか？",
     "いいえ。掲載している問題はすべて編集部が作成したオリジナル問題で、本番の過去問を転載・改変したものではありません。"
     "保育所保育指針・児童福祉法などの公開されている法令・指針・国のガイドラインをもとに作成し、全問に解説と根拠を付けています。"),
    ("過去問は何年分解けばよいですか？",
     "一般には、公開されている直近の回を本番と同じ時間で解き、出題の形式と時間配分を確かめるのが有効です。"
     "ただし公式に公開されているのは直近の回のみのため、知識の定着にはこのサイトの過去問形式の問題・実践演習・一問一答もあわせて使ってください。"),
]


# ---------------------------------------------------------------- 年度別の過去問ページ（kakomon/r08-zenki/・r08-kouki/）
PAST = json.loads((DATA / "past_exams.json").read_text(encoding="utf-8"))
HY_PDF = "https://www.hoyokyo.or.jp/08AP{n}-{s}.pdf"


def year_path(y: dict) -> str:
    return f"kakomon/{y['slug']}/index.html"


def build_year_pages(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    an = PAST["annual"]
    for y in PAST["exams"]:
        path = year_path(y)
        depth = path.count("/")
        p = rel(depth)
        lab = y["label"]
        title = f"{EXAM} {lab}の過去問｜合格基準と科目ごとの出題範囲｜{BRAND}"
        desc = (f"{EXAM}{lab}の筆記試験の過去問。全国保育士養成協議会が公開している9科目の問題・正答へのリンク、合格基準（各科目6割以上）、"
                f"科目ごとに出題された分野・法令・指針の章と、対応する過去問形式・実践演習・一問一答の問題をまとめています。")
        crumbs = [("過去問対策", KAKO_HUB), (lab, None)]
        rows = []
        for i, f in enumerate(FIELD_ORDER, 1):
            rows.append(
                f'<section class="q-block"><h3 class="q-h2">{esc(FIELD_NAME[f])}（{EXAM_COUNT[f]}問・{EXAM_TIME[f]}・{EXAM_FULL[f]}点満点）</h3>'
                f'<p>{esc(y["topics"][f])}</p>'
                f'<p class="site-page-note"><a href="{HY_PDF.format(n=i, s=y["suffix"])}" target="_blank" rel="noopener">{esc(FIELD_NAME[f])}の問題（PDF・協議会）</a><br>'
                f'この科目を練習する：<a href="{p}{field_path(f)}">過去問形式（{sum(1 for r in mock if r["field"] == f)}問）</a>・'
                f'<a href="{p}{PRAC_INDEX}#{f}">実践演習（{sum(1 for r in prac if r["field"] == f)}問）</a>・'
                f'<a href="{p}{ICHI_INDEX}#{f}">一問一答（{sum(1 for r in ichi if r["field"] == f)}問）</a></p></section>')
        law = f"<tr><th>出題の基準</th><td>{esc(y['law_date'])}</td></tr>" if y["law_date"] else \
              "<tr><th>出題の基準</th><td>前期の案内ページが現在掲載されていないため、確かめられていません</td></tr>"
        corr = f"<p>{esc(y['correction'])}</p>" if y["correction"] else ""
        srcs = "".join(f'<li><a href="{u}" target="_blank" rel="noopener">{esc(t)}</a></li>' for t, u in y["sources"] + [an["source"]])
        others = "".join(f'<li><a href="{p}{year_path(o)}">{esc(EXAM)} {esc(o["label"])}の過去問</a></li>' for o in PAST["exams"] if o is not y)
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)} {esc(lab)}の過去問</h1>
<section class="q-block" aria-labelledby="y-res">
<h2 id="y-res" class="q-h2">試験の日程と合格基準</h2>
<table class="seo-info-table"><tbody>
<tr><th>筆記試験</th><td>{esc(y['written'])}</td></tr>
<tr><th>実技試験</th><td>{esc(y['practical'])}</td></tr>
{law}
<tr><th>合格基準</th><td>各科目とも満点の6割以上。教育原理と社会的養護は、同じ回の筆記試験で両方とも6割以上が必要（片方だけでは合格にならない）。実技試験は2分野とも6割以上</td></tr>
</tbody></table>
<p class="site-page-note">合格基準の出典：{esc(y['kijun_src'])}。</p>
{corr}
</section>
<section class="q-block" aria-labelledby="y-rate">
<h2 id="y-rate" class="q-h2">受験者数・合格者数</h2>
<p>前期・後期ごとの受験者数・合格者数・合格率は、協議会のサイトでもこども家庭庁の資料でも公表が確認できないため、載せていません（{esc(PAST['checked'])}確認）。こども家庭庁が公表している年度の合計は次のとおりです。</p>
<table class="seo-info-table"><tbody>
<tr><th>対象</th><td>{esc(an['label'])}</td></tr>
<tr><th>受験申請者数</th><td>{esc(an['apply'])}</td></tr>
<tr><th>全科目合格者数</th><td>{esc(an['pass'])}（うち全部免除者{esc(an['exempt'])}。国家戦略特別区域限定保育士試験を含む）</td></tr>
</tbody></table>
<p class="site-page-note">出典：{esc(an['source'][0])}。全科目合格者数には全部免除者が含まれ、分母も受験者数ではなく受験申請者数のため、この2つの数から試験の合格率を計算することはできません。</p>
</section>
<section class="q-block" aria-labelledby="y-prob">
<h2 id="y-prob" class="q-h2">試験問題と正答（協議会）</h2>
<p>全国保育士養成協議会が、{esc(lab)}の筆記試験9科目の問題（PDF）と正答を「<a href="{PAST_URL}" target="_blank" rel="noopener">過去の試験問題</a>」で公開しています。公開されているのは直近の回（令和8年前期・後期）だけで、解説はありません。</p>
<ul><li><a href="{y['sources'][0][1]}" target="_blank" rel="noopener">{esc(y['sources'][0][0])}</a></li></ul>
<p class="site-page-note"><strong>利用の条件</strong>：協議会の「ご利用にあたって」では、サイトに掲載される全ての情報の著作権は協議会にあるとされ、無断の使用・転載は断られています。このページには問題文・選択肢・正答を載せず、言い換えて使うこともしていません。下の「出題された分野」は、科目ごとに出題された分野・法令・指針の章の名前を並べたもので、1問ごとの内容や正解は書いていません。</p>
</section>
<section aria-labelledby="y-pt">
<h2 id="y-pt" class="q-h2">科目ごとに出題された分野・法令・指針の章</h2>
<p>協議会が公開している{esc(lab)}の問題を読み、出題された主な分野・法令・指針の章を、編集部が科目ごとに並べました。問題文の言い回しは使っていません。</p>
{''.join(rows)}
</section>
<section class="q-block" aria-labelledby="y-how">
<h2 id="y-how" class="q-h2">この回の過去問の使い方</h2>
<ol>
<li>公開されている問題を、科目ごとの試験時間（教育原理・社会的養護は30分、ほかは60分）で解き、各科目6割に届いたかを確かめる。</li>
<li>出題された分野・指針の章を、このサイトの科目別の過去問形式・実践演習・一問一答で確認する（全問解説・根拠つき）。</li>
<li>本番と同じ9科目で通して解くなら、<a href="{p}{set_hub(1)}">{KAKO}{set_name(1)}</a>を使う。</li>
</ol>
</section>
<section class="q-block" aria-labelledby="y-src">
<h2 id="y-src" class="q-h2">確かめた資料（{esc(PAST['checked'])}確認）</h2>
<ul>{srcs}<li><a href="https://www.hoyokyo.or.jp/terms/" target="_blank" rel="noopener">協議会「ご利用にあたって」</a></li></ul>
</section>
<section class="q-block">
<h2 class="q-h2">ほかの回の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}{KAKO_HUB}">{esc(EXAM)}の過去問対策（公開状況・勉強法）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + with_paid(body) + foot(depth))


def year_list_html(depth: int) -> str:
    p = rel(depth)
    return "".join(f'<li><a href="{p}{year_path(y)}">{esc(EXAM)} {esc(y["label"])}の過去問</a>（筆記試験 {esc(y["written"].split("（")[0] if "協議会" in y["written"] else y["written"])}・科目ごとの出題範囲）</li>'
                   for y in PAST["exams"])


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    depth = 1
    p = rel(depth)
    path = KAKO_HUB
    n_i, n_p, n_m = len(ichi), len(prac), len(mock)
    sets = sorted({int(r["set"]) for r in mock})
    title = fit_title(f"{EXAM} 過去問", f"筆記9科目の公開状況と過去問形式{n_m}問（無料・解説つき）", BRAND)
    desc = (f"{EXAM}の過去問は全国保育士養成協議会が直近の回の分を公開していますが、解説はありません。"
            f"本番と同じ科目・問題数の過去問形式{n_m}問・実践演習{n_p}問・一問一答{n_i}問を全問解説つきで無料公開。")
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])
    set_links = "".join(
        f'<li><a href="{p}{set_hub(s)}">{KAKO}{set_name(s)}（9科目・{sum(1 for r in mock if int(r["set"]) == s)}問）</a>'
        f'　<a href="{p}index.html#past-g{s}">学習アプリで解く</a></li>' for s in sets)
    field_links = "".join(f'<li><a href="{p}{field_path(f)}">{esc(EXAM)}の過去問（{esc(FIELD_NAME[f])}）</a></li>' for f in FIELD_ORDER)
    mix_rows = "".join(
        f'<tr><th><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th><td>{EXAM_COUNT[f]}問</td><td>{EXAM_TIME[f]}</td>'
        f'<td>{sum(1 for r in mock if r["field"] == f)}問</td><td>{sum(1 for r in prac if r["field"] == f)}問</td>'
        f'<td>{sum(1 for r in ichi if r["field"] == f)}問</td></tr>' for f in FIELD_ORDER)
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in KAKOMON_FAQ)
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in KAKOMON_FAQ]}
    ld_items = [(f"{KAKO}{set_name(s)}", set_hub(s)) for s in sets]
    ld_items += [(f"{EXAM}の過去問（{FIELD_NAME[f]}）", field_path(f)) for f in FIELD_ORDER]
    ld_items += [(f"{EXAM} {y['label']}の過去問", year_path(y)) for y in PAST["exams"]]
    item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問（回別・科目別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name,
         "url": f"{ORIGIN}/{u}".replace("/index.html", "/")} for i, (name, u) in enumerate(ld_items)]}
    t = date.today()
    level_list = "".join(f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（過去問形式{sum(1 for r in mock if r['level'] == lv)}問）</li>" for lv in LEVELS)
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の過去問対策（筆記9科目）</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">結論：協議会のサイトで直近の回の問題と正答が公開されています（転載不可・解説なし）</h2>
<p>{ORG}は、公式サイトの<a href="{PAST_URL}" target="_blank" rel="noopener">「過去の試験問題」</a>で、<strong>直近の回（令和8年の前期・後期）の筆記試験の問題と正答</strong>を公開しています。ただし、それより前の回は掲載されておらず、<strong>解説もありません</strong>。また、協会のサイトの情報の著作権は協会にあり、無断の転載は断られています。</p>
<p>このサイトでは、過去問を転載せずに、<strong>本番と同じ9科目・科目別の問題数で作った過去問形式の問題{n_m}問</strong>（5つの選択肢から正解を1つ選ぶ形式）と、実践演習{n_p}問・一問一答{n_i}問を、全問解説・根拠つきで無料公開しています。公式の過去問で形式と時間配分を確かめ、このサイトの問題で知識を固める使い方をおすすめします。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past">過去問形式の問題を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#k-field">科目別の過去問を見る</a>
</div>
{paid_mock_hint(PAID_GRADE)}
</section>

<section class="q-block" aria-labelledby="k-set">
<h2 id="k-set" class="q-h2">回別の過去問形式（本番1回分と同じ構成）</h2>
<p>各回とも、本番と同じ科目の順に、教育原理・社会的養護は10問、そのほかの7科目は20問ずつ（計160問）で構成しています。</p>
<ul>{set_links}</ul>
</section>

<section class="q-block" aria-labelledby="k-years">
<h2 id="k-years" class="q-h2">回ごとの過去問（公式の問題・合格基準・出題範囲）</h2>
<p>協議会が問題を公開している回について、試験の日程と合格基準、公式の問題へのリンク、科目ごとに出題された分野・指針の章をまとめています。</p>
<ul>{year_list_html(depth)}</ul>
</section>

<section class="q-block" aria-labelledby="k-field">
<h2 id="k-field" class="q-h2">科目別の過去問（要点まとめつき）</h2>
<p>科目ごとに、出題の要点と過去問形式の問題・解説を1ページにまとめています。</p>
<ul>{field_links}</ul>
<table class="hk-table"><thead><tr><th>科目</th><th>本番の<br>問題数</th><th>本番の<br>時間</th><th>過去問<br>形式</th><th>実践<br>演習</th><th>一問<br>一答</th></tr></thead><tbody>{mix_rows}</tbody></table>
</section>

<section class="q-block" aria-labelledby="k-lv">
<h2 id="k-lv" class="q-h2">問題の水準</h2>
<p>各科目の問題を、次の3つの水準に分けています。各問題に水準と、解説の根拠（保育所保育指針の章、法令の条文、国のガイドラインなど）を表示しています。</p>
<ul>{level_list}</ul>
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">{esc(EXAM)}の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験日程・受験資格・受験手数料は変わることがあります。受験前に<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">{ORG}の公式サイト</a>で必ず確認してください。</p>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問を使った勉強法</h2>
<ol>
<li><strong>公式の過去問で形式をつかむ</strong>：直近の回の問題を、本番と同じ時間（60分・30分）で解き、出題の形式と時間配分を確かめます。</li>
<li><strong>保育所保育指針を読み込む</strong>：保育原理・保育実習理論・子どもの保健などで、指針の文章の穴埋めや正誤が繰り返し出ます。章の構成と、ねらい・内容の言葉を押さえます。</li>
<li><strong>一問一答で用語・数値・法令を固める</strong>：法律の制定年や対象年齢、発達の目安など、正誤を分ける細かい知識を1文ずつ確認します。→ <a href="{p}{ICHI_INDEX}">一問一答（{n_i}問）</a></li>
<li><strong>実践演習で五肢択一と組み合わせ問題に慣れる</strong>：○×の組み合わせや語句の組み合わせを選ぶ問題で、複数の記述を正確に判断する練習をします。→ <a href="{p}{PRAC_INDEX}">実践演習（{n_p}問）</a></li>
<li><strong>過去問形式で9科目を通して解く</strong>：本番と同じ構成で解き、6割に届かない科目を見つけます。→ {"・".join(f'<a href="{p}{set_hub(s)}">{set_name(s)}</a>' for s in sets)}</li>
<li><strong>間違えた問題を解き直す</strong>：学習アプリの「復習」では、間違えた問題だけを解き直せます。記録はお使いのブラウザ内にのみ保存されます。</li>
</ol>
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(EXAM)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">このサイトの問題について</h2>
<p>掲載している問題は、保育所保育指針（平成29年告示）・児童福祉法などの法令、国の指針・ガイドラインをもとに編集部が作成したオリジナル問題です。現在は5つの選択肢から正解を1つ選ぶ形式で作っており、本番の「2つ選びなさい」「3つ選びなさい」のように正答の数を示して複数を選ぶ形式は、今後追加する予定です（それまでは○×の組み合わせを1つ選ぶ問題で練習できます）。保育所保育指針は改定の審議が進んでおり（2026年11月30日に答申案、告示・施行の時期は未定）、改定が告示されたら問題を見直します。詳しくは<a href="{p}about.html">このサイトについて</a>をご覧ください。</p>
<p>保育士の仕事や資格の取り方は、資格マスターの<a href="https://shikaku-master.jp/articles/hoikushi-ni-naruniwa.html">保育士になるには</a>・<a href="https://shikaku-master.jp/c/c-2303.html">保育士の資格情報</a>・<a href="https://shikaku-master.jp/vs/hoikushi-yochien.html">保育士と幼稚園教諭の比較</a>で紹介しています。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld, item_ld]) + with_related(body, depth) + foot(depth))


# ---------------------------------------------------------------- SPA データ
def build_data_js(ichi: list[dict], prac: list[dict], mock: list[dict]) -> tuple[int, int, int]:
    rows = [{
        "id": r["id"], "field": r["field"], "statement": r["statement"],
        "correctAnswer": r["answer"] == "○", "exp": r["explanation"], "publicPath": ichi_path(r),
    } for r in ichi_sorted(ichi)]
    write("exam-site-data-ichimondou.js",
          "/* AUTO-GENERATED by tools/build.py — data/ichimon_*.csv を編集して再実行 */\n"
          f"window.ICHIMONDOU_ROWS = {json.dumps(rows, ensure_ascii=False, indent=2)};\n")

    pq = []
    for r in sorted(prac, key=lambda r: int(r["no"])):
        pq.append({"id": 900000 + int(r["no"]), "year": "orig", "num": int(r["no"]), "field": r["field"],
                   "text": stem_text(r), "opts": opts_of(r), "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": prac_path(r)})
    write("exam-site-data-practice.js",
          "/* AUTO-GENERATED by tools/build.py — data/practice_*.csv を編集して再実行 */\n"
          f"const CSV_IMPORTED_PRACTICE_QUESTION_COUNT = {len(pq)};\n"
          f"const PRACTICE_QUESTIONS = {json.dumps({'1': pq}, ensure_ascii=False, indent=2)};\n")

    mq = []
    labels = {}
    for r in kako_sorted(mock):
        s = int(r["set"])
        labels[str(s)] = f"{KAKO}（{set_name(s)}）"
        mq.append({"id": s * 1000 + int(r["no"]), "year": s, "num": int(r["no"]), "field": r["field"],
                   "text": stem_text(r), "opts": opts_of(r), "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": kako_path(r)})
    write("exam-site-data-past.js",
          "// AUTO-GENERATED by tools/build.py — data/kakomon_*.csv を編集し再生成（過去問形式の問題。年度の代わりに回数で管理）\n"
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
    ("アンダーライティング対策マスター", BRAND),
    ("登録販売者対策サイト", "保育士試験対策サイト"),
    ("登録販売者対策のトップへ", "保育士試験対策のトップへ"),
    ("登録販売者試験", EXAM),
    ("登録販売者", "保育士"),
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


PAID_GRADE = 1 if ROOT.name == "boki" else None  # 過去問の入口（kakomon/）に出す模試の級


def paid_mock_hint(grade=None) -> str:
    """過去問の入口ページの冒頭に置く、ページ下の有料模試の案内欄（#k-paid）への1行の案内。
    案内欄はページの最後にあり、スマホではかなり下になるため、冒頭から存在が分かるようにする。"""
    if not paid_mock_html(grade):
        return ""
    return ('<p class="site-page-note">時間を計って本番形式で通して解きたい方へ：'
            '<a href="#k-paid">有料の直前対策模試（note）</a>もあります。問題演習はすべて無料です。</p>')


def with_paid(body: str) -> str:
    """本文の </main> の前に、有料の直前対策模試の案内欄を入れる（年度別の過去問ページ）。"""
    i = body.rfind("</main>")
    return body if i < 0 else body[:i] + paid_mock_html() + "\n" + body[i:]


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


def index_seo_head(n_ichi: int, n_prac: int, n_mock: int) -> tuple[str, str]:
    title = fit_title(f"{EXAM} 過去問", f"筆記9科目の過去問形式・一問一答 計{n_ichi + n_prac + n_mock}問（無料）", BRAND)
    desc = (f"{EXAM}の過去問対策サイト（筆記9科目）。本番と同じ科目・問題数の過去問形式{n_mock}問・"
            f"実践演習{n_prac}問・一問一答{n_ichi}問を全問解説つきで無料公開。保育所保育指針・児童福祉法などを学べます。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": "保育士試験（筆記試験9科目）",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="保育士試験,過去問,過去問形式,一問一答,保育所保育指針,保育原理,子ども家庭福祉,保育実習理論">
<meta name="robots" content="index, follow">
<meta name="application-name" content="{esc(BRAND)}">
<link rel="canonical" href="{ORIGIN}/" id="canonical-link">
<meta property="og:type" content="website">
<meta property="og:url" content="{ORIGIN}/">
<meta property="og:title" content="{esc(BRAND)}｜{esc(EXAM)} 無料学習プラットフォーム">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:locale" content="ja_JP">
<meta property="og:site_name" content="{esc(BRAND)}">
<meta property="og:image" content="{ORIGIN}/assets/brand/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(BRAND)}｜{esc(EXAM)} 無料学習プラットフォーム">
<meta name="twitter:description" content="{esc(desc)}">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
</script>
""", title


def index_noscript() -> str:
    fl = "".join(f'<li><a href="{field_path(f)}">{esc(FIELD_NAME[f])}</a>（本番{EXAM_COUNT[f]}問・{EXAM_TIME[f]}）</li>' for f in FIELD_ORDER)
    return f"""    <noscript>
      <div style="max-width:860px;margin:40px auto;padding:0 20px;font-family:sans-serif;line-height:1.8">
        <h1>{esc(BRAND)}｜{esc(EXAM)} 無料学習プラットフォーム</h1>
        <p>保育士試験の筆記9科目を学ぶ無料の学習プラットフォームです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>主な機能</h2>
        <ul>
          <li><strong>一問一答</strong>：保育所保育指針・法令・発達などの知識を1文ずつ○×で確認する問題</li>
          <li><strong>実践演習</strong>：科目別の五肢択一問題（オリジナル問題）</li>
          <li><strong>過去問形式</strong>：本番と同じ9科目・問題数で作ったオリジナル問題（<a href="kakomon/index.html">過去問対策</a>）</li>
        </ul>
        <h2>対応科目</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="q/practice/index.html">実践演習一覧</a> ・ <a href="q/ichimon/index.html">一問一答一覧</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは「過去問形式」の問題として使う（公式の過去問は転載できないため）。
    s = s.replace("（過去問）ではありません", "\0KEEP\0")
    s = s.replace("_pageSeo('過去問演習', '{exam}の過去問を年度別・分野別に絞り込んで学習。'",
                  "_pageSeo('過去問形式の問題', '{exam}の過去問形式（五肢択一）の問題を、回別・科目別に絞り込んで解けます。'")
    s = s.replace("過去問を年度別・分野別", "過去問形式の問題を回別・科目別")
    s = s.replace("過去問を味方につけましょう", "過去問形式の問題で力試ししましょう")
    s = s.replace("過去問を解く", "過去問形式の問題を解く")
    s = re.sub(r"過去問(?!形式)", "過去問形式", s)
    s = s.replace("\0KEEP\0", "（過去問）ではありません")
    seo, title = index_seo_head(n_ichi, n_prac, n_mock)
    s = replace_block(s, "<!--INDEX_SEO_HEAD-->", "<!--/INDEX_SEO_HEAD-->", seo)
    s = replace_block(s, "<!--INDEX_NOSCRIPT-->", "<!--/INDEX_NOSCRIPT-->", index_noscript())
    s = top_h1_fix(s, f"{EXAM}の過去問対策（筆記9科目）")
    fields_js = ",\n".join(
        f'      {{ id: "{f["id"]}", name: "{f["name"]}", aliases: {json.dumps(f["aliases"], ensure_ascii=False)}, legacyGlossaryCat: "{f["id"]}" }}'
        for f in FIELDS)
    s = re.sub(r'      \{ id: "ch1".*?legacyGlossaryCat: "ch5" \}', lambda m: fields_js, s, flags=re.S)
    s = re.sub(r'(<span class="exam-ready-tag"[^>]*>)手引き（令和8年4月一部改訂）対応(</span>)',
               lambda m: m.group(1) + esc(EDITION_LABEL) + m.group(2), s)
    s = re.sub(r"※ 掲載問題は、厚生労働省「試験問題の作成に関する手引き.*?</div>",
               lambda m: ("※ 掲載問題は、保育所保育指針・児童福祉法などの法令、国の指針・ガイドラインをもとに編集部が作成したオリジナル問題で、"
                          f"{ORG}の過去問ではありません。"
                          f'試験日程・受験資格などは<a href="{OFFICIAL_URL}" target="_blank" rel="noopener" style="color:var(--text2);text-decoration:underline">{ORG}</a>の公式情報をご確認ください。\n      </div>'),
               s, count=1, flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "科目を選び、5つの選択肢から正解を1つ選ぶ形式（正しいもの・誤っているもの・○×の組み合わせ・語句の組み合わせ・事例）で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'本番と同じ9科目・問題数で解きたい（{n_mock}問掲載）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "本番と同じ9科目・問題数で解きたい")
    # 画面の「分野」は保育士試験では「科目」と呼ぶ
    s = s.replace("分野", "科目")
    # 複数の正解を選ぶ本番の形式はまだ再現していないため、「本番と同じ形式」とは書かない
    s = s.replace("で本番と同じ120問の時間配分を確かめませんか？", "で力試ししませんか？")
    s = s.replace("本番と同じ形式（4択", "択一式（5択")
    s = s.replace("本番と同じく科目（公式テキストの章）順に", "科目順に")
    s = s.replace("uw_study_grade", "hk_study_grade")
    # 土台に残る「予想模試」は置き換える（予想模試は有料で別に販売する予定のため、無料サイトでは使わない）
    for old, new in (("本番想定の予想模試3回分", "追加の問題"), ("予想模試3回分", "追加の問題"),
                     ("本番形式の予想模試", "有料の問題集"), ("有料の予想模試（note）", "有料の問題集（note）"),
                     ("予想模試＋科目別問題集", "科目別問題集のセット"), ("有料の予想模試・問題集・セット", "有料の問題集・セット"),
                     ("予想模試", "有料の問題集")):
        s = s.replace(old, new)
    # 同じ shikaku-master.jp の /underwriting/ などと学習記録（ブラウザ保存）が混ざらないよう、保存名に hk: を付ける
    if "<head>" not in s:
        raise SystemExit("差し替え対象が見つかりません: 保存名の接頭辞")
    s = s.replace("<head>", "<head>\n" + STORAGE_PREFIX_JS, 1)
    s = s.replace("の公式情報をご確認ください。\n      </div>",
                  "の公式情報をご確認ください。"
                  f'過去問の公開状況と対策方法は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}の過去問対策</a>にまとめています。\n      </div>', 1)
    s = must_sub(s, '<div id="daily-status-wrap"></div>',
                 '<div id="daily-status-wrap"></div>\n      ' + related_kakomon_html(0, top=True), "トップの関連する過去問対策")
    write("index.html", s)


STORAGE_PREFIX_JS = ("<script>(function(){try{var P='hk:',S=Storage.prototype,g=S.getItem,s=S.setItem,r=S.removeItem;"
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
        「<strong>{brand}</strong>」は、<strong>保育士試験</strong>の筆記試験（9科目）の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習（五肢択一）・一問一答をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-purpose">
        <h2 id="sec-purpose">目的</h2>
        <p>保育士試験の受験者が、保育所保育指針や法令、子どもの発達・保健・栄養などの知識を、スマホで反復して確認できるようにすることを目的としています。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>一問一答</strong>：指針・法令・発達などの内容を1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>実践演習</strong>：科目別の五肢択一問題です（{n_prac}問）。</li>
          <li><strong>過去問形式</strong>：本番と同じ9科目・科目別の問題数で作ったオリジナル問題です（{n_mock}問）。科目別の要点まとめつき。</li>
          <li><strong>問題ごとのページ</strong>：各問題に個別のURLがあり、解説と根拠をそのまま確認できます。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
        <p>収録科目：{fields}</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>過去問ではありません</strong>：全国保育士養成協議会は直近の回の過去問を公開していますが、著作権は協会にあり転載できません。掲載している問題はすべて編集部が作成したオリジナル問題で、過去問を転載・改変したものではありません。</li>
          <li><strong>根拠</strong>：保育所保育指針（平成29年告示）・児童福祉法などの法令（令和8年4月1日時点）、国の指針・ガイドラインなど、公開されている情報をもとに作成し、全問に根拠を示しています。問題文と解説の作成には生成AIを使っています。</li>
          <li><strong>出題形式</strong>：現在は5つの選択肢から正解を1つ選ぶ形式です。本番の「2つ選びなさい」「3つ選びなさい」のように正答の数を示して複数を選ぶ形式は今後追加する予定で、それまでは○×の組み合わせを1つ選ぶ問題で練習できます。楽譜を使う問題と実技試験は扱っていません。</li>
          <li><strong>保育所保育指針の改定</strong>：こども家庭審議会で改定の審議が進み、2026年11月30日に答申案が示されました（告示・施行の時期は未定）。問題は現行の指針（平成29年告示）に基づいて作成しており、改定が告示されたら見直します。</li>
          <li><strong>監修</strong>：現時点では、保育士などの有資格者による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、全国保育士養成協議会・こども家庭庁とは関係ありません。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">試験日程・受験資格・受験手数料は、<a href="{official}" target="_blank" rel="noopener">全国保育士養成協議会</a>の公式情報で必ずご確認ください。法令や保育所保育指針の改正により、正しい内容が変わることがあります。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-domain">
        <h2 id="sec-domain">運営</h2>
        <p>本サイトは資格情報サイト「資格マスター」（<a href="https://shikaku-master.jp/">shikaku-master.jp</a>）の資格別の学習サイトです。公式URLは <strong>{domain}</strong> です。保育士の仕事や資格の取り方は<a href="https://shikaku-master.jp/articles/hoikushi-ni-naruniwa.html">保育士になるには</a>で紹介しています。</p>
      </section>

      <p class="site-page-note" style="margin-top:24px">最終更新：{today}</p>
    </main>"""


def build_static_pages(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "about.html").read_text(encoding="utf-8")
    i, j = s.find('    <main class="site-page-main">'), s.find("    </main>") + len("    </main>")
    t = date.today()
    s = s[:i] + ABOUT_MAIN.format(brand=BRAND, n_ichi=n_ichi, n_prac=n_prac, n_mock=n_mock,
                                  fields="・".join(FIELD_NAME[f] for f in FIELD_ORDER), official=OFFICIAL_URL,
                                  domain=DOMAIN, today=f"{t.year}年{t.month}月{t.day}日") + s[j:]
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("about.html", s)

    s = (BASE / "related-sites.html").read_text(encoding="utf-8")
    links = "\n".join(
        f'          <li><a href="{l["url"]}" target="_blank" rel="noopener noreferrer">{esc(l["label"])}</a>\n            … {esc(l["description"])}</li>'
        for l in CFG["externalLinks"])
    links += ('\n          <li><a href="https://shikaku-master.jp/c/c-2303.html">保育士（資格マスター）</a>\n'
              '            … 受験資格・試験の概要など、保育士の資格情報をまとめたページです。</li>')
    s = re.sub(r'(<ul[^>]*>)\s*<li>\s*<a href="https://www\.mhlw\.go\.jp.*?</ul>',
               lambda m: m.group(1) + "\n" + links + "\n        </ul>", s, count=1, flags=re.S)
    s = s.replace("公的・準公的な公式サイトへのリンク集", "公式サイト・法令へのリンク集")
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
    # 問題一覧の検索画面の「分野」は「科目」と呼ぶ
    write("site-q-index.js", (BASE / "site-q-index.js").read_text(encoding="utf-8").replace("分野", "科目"))
    theme = (BASE / "site-theme.css").read_text(encoding="utf-8")
    for old, new in GLOBAL_REPLACE:
        theme = theme.replace(old, new)
    # 対策サイト共通の表示崩れの修正（subsites/_shared/fixes.css）。デザインはカードのまま、本体に揃えない
    theme += (BASE.parent.parent / "_shared" / "fixes.css").read_text(encoding="utf-8")
    write("site-theme.css", theme)

    sw = (BASE / "sw.js").read_text(encoding="utf-8")
    sw = re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'hk-pwa-{TODAY}';", sw)
    # 古い控えの削除は、このサイトの控え（hk-pwa-）だけに限る（同じドメインの /underwriting/ などの控えを消さない）
    sw = must_sub(sw, "k.startsWith('uw-pwa-')", "k.startsWith('hk-pwa-')", "Service Worker の控えの名前")
    write("sw.js", sw)

    man = json.loads((BASE / "manifest.webmanifest").read_text(encoding="utf-8"))
    man.update({"name": BRAND, "short_name": "保育士対策", "description": CFG["siteDescription"], "theme_color": ACCENT})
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
        if u == KAKO_HUB:
            return "0.9"
        if u.startswith("kakomon/") and not re.match(r"kakomon/dai\d+kai/q\d+/", u):
            return "0.8"
        if u in (PRAC_INDEX, ICHI_INDEX):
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
    sw.write_text(re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'hk-pwa-{key}';", t), encoding="utf-8")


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


LEFTOVER = ["登録販売", "手引き", "医薬品", "tohan", "登販", "予想模試", "本番と同じ形式", "過去問形式形式", "アンダーライティング", "生命保険", "分野"]


def check_duplicates(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """問題文と正解がほぼ同じ問題を警告する（言い回しを変えただけの重複を防ぐ）。"""
    from difflib import SequenceMatcher
    items = [(f"一問一答 {r['id']}", r["statement"], r["answer"]) for r in ichi]
    items += [(f"実践演習 {r['no']}", stem_text(r), r[f"opt{r['ans']}"]) for r in prac]
    items += [(f"{KAKO}{set_name(int(r['set']))} {r['no']}", stem_text(r), r[f"opt{r['ans']}"]) for r in mock]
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
        rel_p = p.relative_to(DIST).as_posix()
        for w in LEFTOVER:
            # 問題データ（与薬・医薬品などを扱う子どもの保健の問題）から作るページは対象外
            if w in ("医薬品", "分野") and (rel_p.startswith(("kakomon/", "q/")) or p.name.startswith(("exam-site-data-", "site-config"))):
                continue
            # 土台の内部名（CSS のクラス名・JS の識別子）に含まれる「分野」は表示されない
            if w == "分野" and p.suffix in (".css",):
                continue
            n = text.count(w)
            if n:
                bad.append(f"{rel_p}: 「{w}」{n}件")
    # 「予想模試」「本番と同じ形式」は残っていたら公開しない
    fatal = [b for b in bad if "「予想模試」" in b or "「本番と同じ形式」" in b]
    if fatal:
        raise SystemExit("使わない文言が残っています:\n" + "\n".join("  " + b for b in fatal))
    if bad:
        print("【要確認】土台サイトの文言が残っています:")
        print("\n".join("  " + b for b in bad))


def main() -> None:
    global DIST
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="出力先（既定: subsites/hoikushi/dist）")
    args = ap.parse_args()
    if args.out:
        DIST = Path(args.out).resolve()
    ichi, prac, mock = load()
    check_answer_balance(prac, mock)
    check_option_length(prac, mock)
    check_obvious_distractors(prac, mock)
    if DIST.exists():
        # 別のディレクトリを誤って消さないよう、このサイトの生成物があるときだけ作り直す
        if any(DIST.iterdir()) and not (DIST / "exam-site-data-ichimondou.js").exists():
            raise SystemExit(f"{DIST} はこのサイトの出力先ではないようです（中身があるため中止）")
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    n_ichi, n_prac, n_mock = build_data_js(ichi, prac, mock)
    build_ichimon(ichi, prac)
    build_practice(prac)
    build_kakomon_questions(mock, prac)
    build_kakomon_sets(mock)
    build_kakomon_fields(mock, prac, ichi)
    build_kakomon_hub(ichi, prac, mock)
    build_year_pages(ichi, prac, mock)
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
