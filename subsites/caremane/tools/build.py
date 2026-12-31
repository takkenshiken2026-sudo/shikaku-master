#!/usr/bin/env python3
"""ケアマネ試験対策マスター ビルド

アンダーライティング対策マスター（subsites/underwriting）と同じ仕組みで、
登録販売者対策マスターの公開版を土台（base/）にし、data/*.csv と site.json から次を生成する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice, kakomon/<回>/q01〜）と一覧ページ
- 過去問対策の入口（kakomon/）・回ごとの一覧（kakomon/<回>/）・分野別の過去問ページ（kakomon/<分野>/）
- サイト名・分野・説明文を差し替えた index.html / about.html など
- sitemap.xml / manifest.webmanifest

本番の試験は「5つの選択肢から正しいもの（適切なもの）を2つまたは3つ選ぶ」形式のため、
実践演習・過去問形式は5つの選択肢・複数正解で作る。学習アプリ（base/index.html）には
生成時に「複数選択」の処理を差し込む（patch_app_multi）。

資格マスター（shikaku-master.jp）の /caremane/ 配下に置く前提で、
サイト内の住所はすべて basePath（/caremane）から始まる形に書き換える。

使い方:
  python3 tools/build.py                      # dist/ に出力（確認用）
  python3 tools/build.py --out site/caremane  # 資格マスター本体の公開物に出力
  python3 tools/build.py --stats              # 正解の偏りなどの集計だけを表示
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import shutil
from collections import Counter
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
EXAM = CFG["examName"]                      # ケアマネ試験
EXAM_FULL = CFG["examFullName"]             # 介護支援専門員実務研修受講試験
ORIGIN = CFG["siteOrigin"].rstrip("/")
DOMAIN = ORIGIN.split("://", 1)[1]
BASE_PATH = CFG.get("basePath", "").rstrip("/")
ACCENT = CFG["theme"]["accent"]
FIELDS = CFG["fields"]
FIELD_NAME = {f["id"]: f["name"] for f in FIELDS}
FIELD_ORDER = [f["id"] for f in FIELDS]
FIELD_SLUG = {f["id"]: f["slug"] for f in FIELDS}
FIELD_AREA = {f["id"]: f["area"] for f in FIELDS}
TODAY = date.today().isoformat()
KAKO = "過去問形式"
EDITION_LABEL = CFG.get("editionLabel", "{year}年版").replace("{year}", str(CFG.get("editionYear", date.today().year + 1)))
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "条文・数字・用語を1つ知っていれば判断できる問題",
              "標準": "複数の知識を組み合わせて判断する問題",
              "応用": "事例を読んで判断する問題"}
# 本番の区分（出題区分）と、60問の中の問題数。合格基準は「介護支援分野」と「保健医療福祉サービス分野」の2つで判定される
AREAS = ["介護支援分野", "保健医療サービスの知識等", "福祉サービスの知識等"]
AREA_COUNT = {"介護支援分野": 25, "保健医療サービスの知識等": 20, "福祉サービスの知識等": 15}
SCORE_AREA = {"介護支援分野": "介護支援分野", "保健医療サービスの知識等": "保健医療福祉サービス分野",
              "福祉サービスの知識等": "保健医療福祉サービス分野"}
SET_NAME = {1: "その1", 2: "その2", 3: "その3"}
OFFICIAL_URL = CFG["externalLinks"][0]["url"]
SSSC_PAST_URL = "https://www.sssc.or.jp/pastissues/index.html"
TOKYO_URL = "https://www.fukushi.metro.tokyo.lg.jp/kourei/hoken/kaigo_lib/care/shikenjyouhou"
OPTS = "12345"

esc = html.escape


# ---------------------------------------------------------------- 複数正解の扱い
def ans_list(r: dict) -> list[int]:
    """ans 列（例「135」）を番号の並び [1, 3, 5] にする。"""
    return [int(c) for c in r["ans"]]


def ans_label(r: dict) -> str:
    return "・".join(r["ans"])


def ans_mask(r: dict) -> int:
    """学習アプリに渡す正解。選択肢 i（0始まり）を選んだら 1<<i を足した値（例：1・3・5 → 0b10101 = 21）。"""
    return sum(1 << (n - 1) for n in ans_list(r))


def pick_count(stem: str) -> int | None:
    m = re.search(r"([23])つ選べ。$", stem)
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- データ読込
def read_csv(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for i, r in enumerate(rows, 2):
        if None in r or any(v is None for v in r.values()):
            raise SystemExit(f"{name}:{i} 列数が合いません")
        for k, v in r.items():
            if '"' in v:
                raise SystemExit(f"{name}:{i} の {k} に半角の二重引用符があります")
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
            errs.append(f"一問一答 {r['id']} の id が field（{r['field']}）で始まっていません")
        if not r["statement"] or not r["explanation"]:
            errs.append(f"一問一答 {r['id']} が空です")
        if not r.get("source"):
            errs.append(f"一問一答 {r['id']} の根拠（source）が空です")
        want = "正しい記述です。" if r["answer"] == "○" else "誤りです。"
        if not r["explanation"].startswith(want):
            errs.append(f"一問一答 {r['id']} の解説が「{want}」で始まっていません")
    for kind, rows in (("実践演習", prac), (KAKO, mock)):
        nos = [(r.get("set", ""), r["no"]) for r in rows]
        for dup in sorted({n for n in nos if nos.count(n) > 1}):
            errs.append(f"{kind} の番号が重複: {'-'.join(x for x in dup if x)}")
        for r in rows:
            key = f"{r['set']}-{r['no']}" if "set" in r else r["no"]
            if r.get("level") not in LEVELS:
                errs.append(f"{kind} {key} の level が 基礎/標準/応用 ではありません")
            if not r.get("source"):
                errs.append(f"{kind} {key} の根拠（source）が空です")
            if r["field"] not in FIELD_NAME:
                errs.append(f"{kind} {key} の field が不正: {r['field']}")
            if any(not r[f"opt{k}"] for k in OPTS):
                errs.append(f"{kind} {key} の選択肢が空です")
            a = r["ans"]
            if not re.fullmatch(r"[1-5]{2,3}", a) or list(a) != sorted(set(a)):
                errs.append(f"{kind} {key} の ans は「13」「245」のように小さい順の2つか3つの番号にしてください: {a}")
                continue
            k = pick_count(r["stem"])
            if k is None:
                errs.append(f"{kind} {key} の問題文が「2つ選べ。」「3つ選べ。」で終わっていません")
            elif k != len(a):
                errs.append(f"{kind} {key} の問題文は{k}つ選ぶ指示ですが、正解（ans）は{len(a)}つです")
            if not r["explanation"].startswith(f"正解は{ans_label(r)}です。"):
                errs.append(f"{kind} {key} の解説が「正解は{ans_label(r)}です。」で始まっていません")
            # 解説では5つの選択肢すべてに触れる（「1 正しい。」「2 誤り。」の形）
            for n in OPTS:
                if not re.search(rf"(?:^|。|\s){n}[　 ]", r["explanation"]):
                    errs.append(f"{kind} {key} の解説に選択肢{n}の説明がありません")
                    break
        if kind == KAKO:
            for s in sorted({int(r["set"]) for r in rows}):
                srows = [r for r in rows if int(r["set"]) == s]
                cnt = Counter(FIELD_AREA[r["field"]] for r in srows if r["field"] in FIELD_AREA)
                for area, n in AREA_COUNT.items():
                    if cnt.get(area, 0) != n:
                        errs.append(f"{KAKO} {SET_NAME.get(s, s)} の「{area}」は{cnt.get(area, 0)}問です（本番は{n}問）")
                nos2 = sorted(int(r["no"]) for r in srows)
                if nos2 != list(range(1, len(srows) + 1)):
                    errs.append(f"{KAKO} {SET_NAME.get(s, s)} の問題番号が1から連番になっていません")
                order = [AREAS.index(FIELD_AREA[r["field"]]) for r in sorted(srows, key=lambda r: int(r["no"])) if r["field"] in FIELD_AREA]
                if order != sorted(order):
                    errs.append(f"{KAKO} {SET_NAME.get(s, s)} は本番と同じく介護支援分野→保健医療→福祉の順に並べてください")
    if errs:
        raise SystemExit("\n".join(errs))
    return ichi, prac, mock


# ---------------------------------------------------------------- 正解の偏りの検査
def bias_report(prac: list[dict], mock: list[dict], ichi: list[dict], *, strict: bool) -> list[str]:
    """正解の番号・正解の数（2つ/3つ）の偏りを集計する。strict なら目安を外れたものを誤りとして返す。"""
    lines, errs = [], []

    def one(label: str, rows: list[dict]) -> None:
        if not rows:
            return
        n = len(rows)
        k2 = sum(1 for r in rows if len(r["ans"]) == 2)
        pos = Counter(c for r in rows for c in r["ans"])
        total = sum(pos.values())
        share = {c: pos.get(c, 0) / total for c in OPTS}
        lines.append(f"{label}: {n}問（2つ選ぶ {k2}・3つ選ぶ {n - k2}）／正解に含まれる番号 "
                     + " ".join(f"{c}:{pos.get(c, 0)}({share[c]:.0%})" for c in OPTS))
        # 目安：各番号が正解に含まれる割合は 20%±6%（5つの番号に均等なら20%）
        for c in OPTS:
            if not 0.14 <= share[c] <= 0.26:
                errs.append(f"{label} の正解に番号{c}が含まれる割合が {share[c]:.0%} です（目安 14〜26%）")
        # 同じ正解の組合せが3問以上続かない
        run = 1
        for a, b in zip(rows, rows[1:]):
            run = run + 1 if a["ans"] == b["ans"] else 1
            if run >= 3:
                errs.append(f"{label} で同じ正解（{b['ans']}）が3問以上続いています（{b.get('no')}まで）")
        # 1つの組合せに集中しない（10組の組合せ×2種類のうち、同じ組合せが全体の15%を超えない）
        for combo, m in Counter(r["ans"] for r in rows).items():
            if n >= 20 and m / n > 0.15:
                errs.append(f"{label} で正解 {combo} が {m}問（{m / n:.0%}）あります（目安 15%以下）")

    def length_bias(label: str, rows: list[dict]) -> None:
        """正解の選択肢の群が誤りの群より明らかに長い（平均で1.2倍超）問題が15%を超えないか。
        誤りの選択肢の言い切り（「一切」「必ず」など、常識だけで外せる手がかり）も数える。"""
        if not rows:
            return
        long_q = []
        absolute = 0
        for r in rows:
            c = [len(r[f"opt{k}"]) for k in OPTS if k in r["ans"]]
            w = [len(r[f"opt{k}"]) for k in OPTS if k not in r["ans"]]
            if sum(c) / len(c) > 1.2 * sum(w) / len(w):
                long_q.append(r.get("no"))
            absolute += sum(1 for k in OPTS if k not in r["ans"] and re.search(r"一切|全く", r[f"opt{k}"]))
        share = len(long_q) / len(rows)
        lines.append(f"{label}: 正解群が誤り群の1.2倍超の問題 {len(long_q)}問（{share:.0%}）・誤りの選択肢の「一切」「全く」{absolute}件")
        if share > 0.15:
            errs.append(f"{label} で正解群が誤り群より明らかに長い問題が {share:.0%} あります（目安 15%以下）: {long_q[:30]}")
        if absolute > len(rows) * 0.05:
            errs.append(f"{label} で誤りの選択肢の「一切」「全く」が {absolute}件あります（目安 問題数の5%以下）")

    length_bias("実践演習", prac_sorted(prac))
    length_bias(KAKO, kako_sorted(mock))
    for s in sorted({int(r["set"]) for r in mock}):
        one(f"{KAKO} {SET_NAME.get(s, s)}", sorted([r for r in mock if int(r["set"]) == s], key=lambda r: int(r["no"])))
    one("実践演習（全体）", prac_sorted(prac))
    for fid in FIELD_ORDER:
        rows = [r for r in prac_sorted(prac) if r["field"] == fid]
        if rows:
            pos = Counter(c for r in rows for c in r["ans"])
            lines.append(f"  実践演習 {fid}: {len(rows)}問 " + " ".join(f"{c}:{pos.get(c, 0)}" for c in OPTS))
    o = sum(1 for r in ichi if r["answer"] == "○")
    lines.append(f"一問一答: {len(ichi)}問（○ {o}・× {len(ichi) - o}）")
    for fid in FIELD_ORDER:
        rs = [r for r in ichi if r["field"] == fid]
        if rs:
            o2 = sum(1 for r in rs if r["answer"] == "○")
            if abs(o2 - (len(rs) - o2)) > max(2, len(rs) // 5):
                errs.append(f"一問一答 {fid} の○×が偏っています（○{o2}・×{len(rs) - o2}）")
    print("\n".join(lines))
    if errs:
        print("【偏りの要確認】\n" + "\n".join("  " + e for e in errs))
    return errs if strict else []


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
.cm-level{{display:inline-block;padding:0 .6em;border-radius:999px;font-size:.85em;font-weight:600;border:1px solid currentColor}}
.cm-level--0{{color:#4a7a52}}.cm-level--1{{color:{ACCENT}}}.cm-level--2{{color:#6b4c9a}}
.cm-pick{{display:inline-block;margin-left:.4em;padding:0 .5em;border-radius:4px;background:{ACCENT};color:#fff;font-size:.85em;font-weight:700}}
.q-source{{margin-top:1em;font-size:.92em;color:var(--text2,#555)}}
.cm-table{{width:100%;border-collapse:collapse;font-size:.9em}}.cm-table th,.cm-table td{{padding:.4em .4em;border-bottom:1px solid #e5e5e5;text-align:left;vertical-align:top}}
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
      <a href="{p}q/practice/index.html">問題一覧</a>
      <a href="{p}related-sites.html">関連リンク</a>
      <a href="{p}privacy.html">プライバシー</a>
      <a href="https://shikaku-master.jp/">資格マスター</a>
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


MODES = [("kakomon", "過去問形式", "kakomon/index.html"), ("practice", "実践演習", "q/practice/index.html"),
         ("ichimon", "一問一答", "q/ichimon/index.html")]


def tabs(current: str) -> str:
    lis = []
    for key, label, href in MODES:
        if key == current:
            lis.append(f'<li class="q-hub-tab is-current" data-mode="{key}"><span class="q-hub-tab-label" aria-current="page">{label}</span></li>')
        else:
            lis.append(f'<li class="q-hub-tab" data-mode="{key}"><a class="q-hub-tab-label" href="/{href}">{label}</a></li>')
    return f'<nav class="q-hub-links q-hub-links--tabs" aria-label="問題タイプ"><ul class="q-hub-tabs-list">{"".join(lis)}</ul></nav>'


def kakomon_band(depth: int, field: str) -> str:
    """一問一答・実践演習のページから、分野別の過去問ページと過去問対策の入口へつなぐ。"""
    p = rel(depth)
    fname = FIELD_NAME[field]
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(EXAM)}の過去問対策</h2>
<p>本番と同じ「5つの選択肢から2つ・3つ選ぶ」形式の<strong>過去問形式の問題（60問×3回分）</strong>を、全問解説・根拠つきで無料公開しています。</p>
<ul>
<li><a href="{p}{field_path(field)}">{esc(EXAM)}の過去問（{esc(fname)}）</a></li>
<li><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・過去問形式の問題・勉強法）</a></li>
</ul>
</aside>"""


def level_badge(r: dict) -> str:
    lv = r.get("level", "")
    return f'<span class="cm-level cm-level--{LEVELS.index(lv)}" title="{esc(LEVEL_NOTE[lv])}">{esc(lv)}</span>' if lv in LEVELS else ""


def pick_badge(r: dict) -> str:
    return f'<span class="cm-pick">{len(r["ans"])}つ選ぶ</span>'


def source_html(r: dict) -> str:
    return f'<section class="q-source" aria-label="根拠"><h2 class="q-h2">根拠</h2><p>{esc(r["source"])}</p></section>' if r.get("source") else ""


def nl2br(s: str) -> str:
    return esc(s).replace("\n", "<br>\n")


def exp_html(s: str) -> str:
    """解説の「1 正しい。…」「2 誤り。…」を選択肢ごとの段落に分けて表示する。"""
    parts = re.split(r"(?<=。)\s*(?=[1-5][　 ])", s)
    return "".join(f"<p>{nl2br(t)}</p>" for t in parts if t.strip())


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


def topic(stem: str) -> str:
    """問題文から論点（「〜について」「〜に関する」の前など）を取り出す。"""
    t = re.sub(r"\s+", "", stem)
    t = re.sub(r"[23]つ選べ。$", "", t)
    m = re.match(r"^(.+?)(?:について|に関する|として|の説明で|のうち|はどれか)", t)
    t = m.group(1) if m else t
    t = re.sub(r"^(次の|介護保険法上の|介護保険法における)", "", t)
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
    """分野順に並べ、分野内は○と×が偏らないよう比率に応じて交互に並べる（URLの番号は変えない）。"""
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
    rows = ichi_sorted(ichi)
    list_label = "一問一答一覧"
    for i, r in enumerate(rows):
        depth = 4
        fname = FIELD_NAME[r["field"]]
        title = f"{EXAM} 一問一答「{short(r['statement'], 30)}」（{fname}）｜{BRAND}"
        desc = f"{EXAM}（{EXAM_FULL}）の一問一答（{fname}）。{short(r['statement'], 80)} ○か×かを答え、解説と根拠を確認できます。"
        prev = (ichi_path(rows[i - 1]), short(rows[i - 1]["statement"], 26)) if i > 0 else None
        nxt = (ichi_path(rows[i + 1]), short(rows[i + 1]["statement"], 26)) if i + 1 < len(rows) else None
        sims = [(prac_path(p), p["stem"]) for p in prac_sorted(prac) if p["field"] == r["field"]][:4]
        crumbs = [(list_label, "q/ichimon/index.html"), (short(r['statement'], 30), None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("ichimon")}
<p class="q-meta-line">一問一答 · {esc(FIELD_AREA[r['field']])} · {esc(fname)}</p>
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
{cta(depth, "一問一答", "ichimondou", "q/ichimon/index.html", r["field"])}
{seq_nav(depth, prev, nxt)}
{similar(depth, sims)}
{kakomon_band(depth, r["field"])}
</main>
"""
        write(ichi_path(r), head(depth, title, desc, ichi_path(r), crumbs=crumbs) + body + foot(depth))

    path = "q/ichimon/index.html"
    depth = 2
    secs = []
    for area in AREAS:
        for fid in [f for f in FIELD_ORDER if FIELD_AREA[f] == area]:
            items = [r for r in rows if r["field"] == fid]
            if not items:
                continue
            lis = "".join(
                f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{ichi_path(r)}"><span class="q-similar-text">{esc(r["statement"])}</span></a></li>'
                for r in items)
            secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><p class="site-page-note">{esc(area)}</p><ul class="q-similar-list">{lis}</ul></section>')
    title = fit_title(f"{EXAM} 一問一答 {len(rows)}問", "分野別・解説つき", BRAND)
    desc = (f"{EXAM}の過去問対策に使える一問一答{len(rows)}問を分野別に掲載。"
            "介護保険法などの定めを1文ずつ○×で確認できます。全問解説・根拠つき・無料。")
    body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("ichimon")}
<h1 class="q-h1">{esc(EXAM)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、実際の試験問題（過去問）ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#ichimondou">一問一答を学習アプリで解く ▶</a>
</div>
{about_block()}
{''.join(secs)}
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def about_block() -> str:
    a = CFG["seoAbout"]
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in a["facts"])
    return f"""<section class="q-block"><h2 class="q-h2">{esc(EXAM)}（{esc(EXAM_FULL)}）とは</h2>
<p>{esc(a['overview'])}</p>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験日程・受験資格・受験手数料は、受験する都道府県の受験要項で必ず確認してください（<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">厚生労働省の発表</a>・<a href="https://www.sssc.or.jp/shien/index.html" target="_blank" rel="noopener">都道府県の担当課の一覧</a>）。</p>
</section>"""


# ---------------------------------------------------------------- 5つの選択肢から選ぶ問題（実践演習・過去問形式）
def choice_opts(r: dict) -> str:
    return "".join(f'<li class="q-opt"><span class="q-opt-num">{k}</span> {esc(r["opt" + k])}</li>' for k in OPTS)


def answer_html(r: dict) -> str:
    return f'<p>正答は <strong>{ans_label(r)}</strong> です（{len(r["ans"])}つすべて選んで正解）。</p>'


def choice_page(r: dict, *, path: str, depth: int, mode: str, mode_label: str, anchor: str, list_href: str,
                list_label: str, h1: str, title: str, desc: str, prev, nxt, sims, crumbs=None, meta_extra: str = "") -> str:
    crumbs = crumbs or [(list_label, list_href), (h1, None)]
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs(mode)}
<p class="q-meta-line">{mode_label}{meta_extra} · {esc(FIELD_AREA[r['field']])} · {esc(FIELD_NAME[r['field']])} · {level_badge(r)} {pick_badge(r)}</p>
<h1 class="q-h1">{esc(h1)}</h1>
<section class="q-block" aria-labelledby="q-stem-h">
<h2 id="q-stem-h" class="q-h2">問題</h2>
<div class="q-stem"><p>{esc(r['stem'])}</p></div>
</section>
<section class="q-block" aria-labelledby="q-opts-h">
<h2 id="q-opts-h" class="q-h2">選択肢</h2>
<ol class="q-opts" style="list-style:none;padding-left:0">{choice_opts(r)}</ol>
</section>
<details class="q-block q-answer-acc">
<summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body">
<section class="q-answer" aria-labelledby="q-ans-h"><h2 id="q-ans-h" class="q-h2">正答</h2>{answer_html(r)}</section>
<section aria-labelledby="q-exp-h"><h2 id="q-exp-h" class="q-h2">解説</h2>
<div class="q-exp"><section class="q-exp-section">{exp_html(r['explanation'])}</section></div></section>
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


def prac_sorted(prac: list[dict]) -> list[dict]:
    return sorted(prac, key=lambda r: int(r["no"]))


def prac_path(r: dict) -> str:
    return f"q/practice/p{int(r['no'])}/index.html"


def build_practice(prac: list[dict]) -> None:
    rows = sorted(prac, key=lambda r: (FIELD_ORDER.index(r["field"]), int(r["no"])))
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
            list_href="q/practice/index.html", list_label=list_label, h1=h1,
            title=f"{EXAM} 実践演習 第{k}問：{topic(r['stem'])}（{fname}）｜{BRAND}",
            desc=f"{EXAM}の実践演習 第{k}問（{fname}）。{short(r['stem'], 70)} 5つの選択肢・正答・解説・根拠を掲載。",
            prev=prev, nxt=nxt, sims=sims))
    path = "q/practice/index.html"
    depth = 2
    secs = []
    for area in AREAS:
        for fid in [f for f in FIELD_ORDER if FIELD_AREA[f] == area]:
            items = [r for r in rows if r["field"] == fid]
            if not items:
                continue
            lis = "".join(
                f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{prac_path(r)}"><span class="q-similar-text">第{r["no"]}問　{level_badge(r)}　{esc(r["stem"])}</span></a></li>'
                for r in items)
            secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><p class="site-page-note">{esc(area)}</p><ul class="q-similar-list">{lis}</ul></section>')
    k2 = sum(1 for r in rows if len(r["ans"]) == 2)
    title = fit_title(f"{EXAM} 実践演習 {len(rows)}問", "5つから2つ・3つ選ぶ・解説つき", BRAND)
    desc = fit_desc(f"{EXAM}の過去問対策に使える実践演習{len(rows)}問を分野別に掲載。本番と同じく5つの選択肢から"
                    f"2つ（{k2}問）または3つ（{len(rows) - k2}問）選ぶ形式で、全問に解説と根拠つき。無料で解けます。",
                    f"{EXAM}の過去問対策に使える実践演習{len(rows)}問を分野別に掲載。本番と同じく5つの選択肢から"
                    "2つまたは3つ選ぶ形式で、全問に解説と根拠つき。無料で解けます。")
    body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("practice")}
<h1 class="q-h1">{esc(EXAM)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、実際の試験問題（過去問）ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#orig">実践演習を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


# ---------------------------------------------------------------- 過去問形式
def kako_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (int(r["set"]), int(r["no"])))


def set_path(s: int) -> str:
    return f"kakomon/{s}/index.html"


def kako_path(r: dict) -> str:
    return f"kakomon/{int(r['set'])}/q{int(r['no']):02d}/index.html"


def field_path(fid: str) -> str:
    return f"kakomon/{FIELD_SLUG[fid]}/index.html"


def kako_label(r: dict) -> str:
    return f"{SET_NAME[int(r['set'])]} 問{int(r['no'])}"


# 分野ごとの要点（このサイトの問題で扱っている知識。数値・条文は解説と同じ根拠に基づく）
def field_points() -> dict[str, list[str]]:
    p = DATA / "points.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def kako_items(depth: int, rows: list[dict], with_set: bool = False) -> str:
    p = rel(depth)
    return "".join(
        f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{kako_path(r)}"><span class="q-similar-text">'
        f'{kako_label(r) if with_set else "問" + str(int(r["no"]))}　{level_badge(r)}　{esc(r["stem"])}</span></a></li>'
        for r in rows)


def kako_inline(depth: int, r: dict) -> str:
    """分野別ページに載せる問題（問題文・選択肢・正答と解説の開閉）。"""
    return f"""<section class="q-block">
<h3 class="q-h2">{kako_label(r)}　{level_badge(r)} {pick_badge(r)}　<a href="{rel(depth)}{kako_path(r)}">{esc(topic(r['stem']))}</a></h3>
<div class="q-stem"><p>{esc(r['stem'])}</p></div>
<ol class="q-opts" style="list-style:none;padding-left:0">{choice_opts(r)}</ol>
<details class="q-answer-acc"><summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body">{answer_html(r)}{exp_html(r['explanation'])}{source_html(r)}</div></details>
</section>"""


def build_kakomon_questions(mock: list[dict], prac: list[dict]) -> None:
    for s in sorted({int(r["set"]) for r in mock}):
        rows = kako_sorted([r for r in mock if int(r["set"]) == s])
        for i, r in enumerate(rows):
            fid = r["field"]
            fname = FIELD_NAME[fid]
            path = kako_path(r)
            depth = path.count("/")
            h1 = f"{EXAM} {KAKO}（{SET_NAME[s]}）問{int(r['no'])}（{fname}）"
            prev = (kako_path(rows[i - 1]), f"問{int(rows[i - 1]['no'])}") if i > 0 else None
            nxt = (kako_path(rows[i + 1]), f"問{int(rows[i + 1]['no'])}") if i + 1 < len(rows) else None
            sims = [(kako_path(m), f"{kako_label(m)}　{m['stem']}") for m in kako_sorted(mock) if m["field"] == fid and m is not r][:3]
            sims += [(prac_path(m), f"実践演習　{m['stem']}") for m in prac_sorted(prac) if m["field"] == fid][:2]
            crumbs = [("過去問対策", "kakomon/index.html"), (f"{KAKO}（{SET_NAME[s]}）", set_path(s)), (f"問{int(r['no'])}", None)]
            write(path, choice_page(
                r, path=path, depth=depth, mode="kakomon", mode_label=KAKO, anchor="past",
                list_href=set_path(s), list_label=f"{KAKO}（{SET_NAME[s]}）", h1=h1, meta_extra=f"（{SET_NAME[s]}）",
                title=f"{EXAM}の過去問形式（{SET_NAME[s]}）問{int(r['no'])}：{topic(r['stem'])}（{fname}）｜{BRAND}",
                desc=f"{EXAM}（{EXAM_FULL}）の過去問形式（{SET_NAME[s]}）問{int(r['no'])}・{fname}。{short(r['stem'], 60)} 正答・解説・根拠つき。",
                prev=prev, nxt=nxt, sims=sims, crumbs=crumbs))


def area_table(rows: list[dict]) -> str:
    trs = []
    for area in AREAS:
        rs = [r for r in rows if FIELD_AREA[r["field"]] == area]
        if not rs:
            continue
        nos = [int(r["no"]) for r in rs]
        trs.append(f"<tr><th>{esc(area)}</th><td>問{min(nos)}〜問{max(nos)}</td><td>{len(rs)}問</td><td>{esc(SCORE_AREA[area])}</td></tr>")
    return f'<table class="cm-table"><thead><tr><th>出題区分</th><th>問題番号</th><th>問題数</th><th>合格基準の分野</th></tr></thead><tbody>{"".join(trs)}</tbody></table>'


def build_kakomon_sets(mock: list[dict]) -> None:
    sets = sorted({int(r["set"]) for r in mock})
    for s in sets:
        rows = kako_sorted([r for r in mock if int(r["set"]) == s])
        path = set_path(s)
        depth = path.count("/")
        p = rel(depth)
        k2 = sum(1 for r in rows if len(r["ans"]) == 2)
        title = f"{EXAM}の過去問形式（{SET_NAME[s]}）全{len(rows)}問｜本番と同じ分野の配分・解説つき｜{BRAND}"
        desc = (f"{EXAM}（{EXAM_FULL}）の過去問形式の問題（{SET_NAME[s]}）。本番と同じ介護支援分野25問・保健医療福祉サービス分野35問の"
                f"計{len(rows)}問を、5つの選択肢から2つ・3つ選ぶ形式で掲載。正答・解説・根拠つき。")
        secs = []
        for area in AREAS:
            items = [r for r in rows if FIELD_AREA[r["field"]] == area]
            secs.append(f'<section class="q-block"><h2 class="q-h2">{esc(area)}（{len(items)}問）</h2><ul class="q-similar-list">{kako_items(depth, items)}</ul></section>')
        others = "".join(f'<li><a href="{p}{set_path(o)}">{KAKO}（{SET_NAME[o]}）</a></li>' for o in sets if o != s)
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{KAKO}（{SET_NAME[s]}）", None)]
        item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問形式（{SET_NAME[s]}）", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": f"問{int(r['no'])} {topic(r['stem'])}",
             "url": f"{ORIGIN}/{kako_path(r)}".replace("/index.html", "/")} for i, r in enumerate(rows)]}
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の過去問形式（{SET_NAME[s]}）</h1>
<p>{esc(desc)} 問題は編集部が作成したオリジナル問題で、実際の試験問題（過去問）ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past">学習アプリで{SET_NAME[s]}を通して解く ▶</a>
</div>
<section class="q-block"><h2 class="q-h2">問題の構成と合格の目安</h2>
{area_table(rows)}
<p>2つ選ぶ問題が{k2}問、3つ選ぶ問題が{len(rows) - k2}問です。本番の合格基準は、<strong>介護支援分野</strong>と<strong>保健医療福祉サービス分野</strong>のそれぞれで、正答率70％を基準に問題の難易度で補正した点数です（第29回は25問中20点・35問中25点）。どちらかの分野が基準に届かないと不合格になるため、分野ごとに7割以上を目安にしてください。</p>
<p class="site-page-note">学習アプリでは「回を選ぶ」で{SET_NAME[s]}を選び、出題数「全問」・出題順「番号順」にすると本番と同じ順に解けます。</p>
</section>
{''.join(secs)}
<section class="q-block"><h2 class="q-h2">ほかの回</h2><ul>{others}<li><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・勉強法）</a></li></ul></section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[item_ld]) + body + foot(depth))


def build_kakomon_fields(mock: list[dict], prac: list[dict], ichi: list[dict]) -> None:
    points = field_points()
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
        desc = fit_desc(f"{EXAM}の過去問（{fname}）の対策。本番と同じ5つの選択肢から選ぶ問題{len(rows)}問を"
                        "正答・解説・根拠つきで掲載し、要点もまとめています。",
                        f"{EXAM}の過去問（{fname}）の対策。5つの選択肢から選ぶ問題{len(rows)}問を正答・解説・根拠つきで掲載。")
        pts = "".join(f"<li>{esc(t)}</li>" for t in points.get(fid, []))
        pts_html = f'<section class="q-block" aria-labelledby="k-pt"><h2 id="k-pt" class="q-h2">{esc(fname)}の要点</h2><ul>{pts}</ul></section>' if pts else ""
        others = "".join(f'<li><a href="{p}{field_path(o)}">{esc(EXAM)}の過去問（{esc(FIELD_NAME[o])}）</a></li>'
                         for o in FIELD_ORDER if o != fid and FIELD_AREA[o] == FIELD_AREA[fid])
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{fname}の過去問", None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の過去問（{esc(fname)}）</h1>
<p>{esc(EXAM_FULL)}の出題区分「{esc(FIELD_AREA[fid])}」のうち、「{esc(fname)}」の分野について、本番と同じ形式で作った<strong>過去問形式の問題</strong>と、押さえておきたい要点をまとめています。問題は編集部が作成したオリジナル問題です。実際の過去問の公開状況は<a href="{p}kakomon/index.html#k-ans">過去問対策のページ</a>にまとめています。</p>
{pts_html}
<section aria-labelledby="k-q">
<h2 id="k-q" class="q-h2">{esc(fname)}の過去問形式の問題（{len(rows)}問）</h2>
{''.join(kako_inline(depth, r) for r in rows)}
</section>
<section class="q-block" aria-labelledby="k-more">
<h2 id="k-more" class="q-h2">この分野をさらに演習する</h2>
<ul>
<li><a href="{p}q/practice/index.html#{fid}">実践演習（{esc(fname)}・{n_p}問）</a></li>
<li><a href="{p}q/ichimon/index.html#{fid}">一問一答（{esc(fname)}・{n_i}問）</a></li>
<li><a href="{p}index.html#past">学習アプリで過去問形式の問題を続けて解く</a>（間違えた問題は「復習」で解き直せます）</li>
</ul>
</section>
<section class="q-block" aria-labelledby="k-oth">
<h2 id="k-oth" class="q-h2">{esc(FIELD_AREA[fid])}のほかの分野の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（全分野・勉強法・よくある質問）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 過去問対策の入口（「過去問」で検索する人向け）
# ---------------------------------------------------------------- 年度別の過去問ページ（kakomon/dai25kai/〜）
PAST = json.loads((DATA / "past_exams.json").read_text(encoding="utf-8"))
YEARS = PAST["years"]
TOKYO_DOC = "https://www.fukushi.metro.tokyo.lg.jp/documents/d/fukushi/"


def year_path(y: dict) -> str:
    return f"kakomon/{y['slug']}/index.html"


def year_label(y: dict) -> str:
    return f"{y['kai']}（{y['nendo']}）"


def field_links(depth: int, fids: list[str], mock: list[dict], prac: list[dict], ichi: list[dict]) -> str:
    p = rel(depth)
    return "<br>".join(
        f'<a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}の過去問形式（{sum(1 for r in mock if r["field"] == f)}問）</a>'
        f'・<a href="{p}q/practice/index.html#{f}">実践演習（{sum(1 for r in prac if r["field"] == f)}問）</a>'
        f'・<a href="{p}q/ichimon/index.html#{f}">一問一答（{sum(1 for r in ichi if r["field"] == f)}問）</a>' for f in fids)


def year_sources(y: dict) -> list[tuple[str, str]]:
    return [(f"厚生労働省「{y['kai']}介護支援専門員実務研修受講試験の実施状況について」", y["mhlw"]),
            (f"東京都「{y['nendo']}（{y['kai']}）」正答番号・合格基準（PDF）", TOKYO_DOC + y["tokyo"]["seitou"]),
            (f"東京都「{y['nendo']}（{y['kai']}）」試験問題（PDF）", TOKYO_DOC + y["tokyo"]["mondai"]),
            ("東京都福祉局「介護支援専門員の試験情報」", TOKYO_URL)]


def build_year_pages(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    for y in YEARS:
        path = year_path(y)
        depth = path.count("/")
        p = rel(depth)
        lab = year_label(y)
        title = f"ケアマネ試験 {lab}の過去問｜合格率・合格基準と出題の論点｜{BRAND}"
        desc = fit_desc(f"{EXAM}の過去問（{lab}・{y['date'][:5]}実施）。受験者{y['exam']}・合格率{y['rate']}、"
                        f"合格基準（介護支援分野{y['kijun'][0]}・保健医療福祉サービス分野{y['kijun'][1]}）と出題の論点、過去問形式の問題つき。",
                        f"{EXAM}の過去問（{lab}）。合格率{y['rate']}、"
                        f"合格基準（介護支援分野{y['kijun'][0]}・保健医療福祉サービス分野{y['kijun'][1]}）と出題の論点、過去問形式の問題つき。")
        crumbs = [("過去問対策", "kakomon/index.html"), (lab, None)]
        topics = "".join(
            f'<section class="q-block"><h3 class="q-h2">{esc(name)}</h3><p>{esc(text)}</p>'
            f'<p class="site-page-note">この分野を練習する：<br>{field_links(depth, fids, mock, prac, ichi)}</p></section>'
            for fids, name, text in y["topics"])
        srcs = "".join(f'<li><a href="{u}" target="_blank" rel="noopener">{esc(t)}</a></li>' for t, u in year_sources(y))
        others = "".join(f'<li><a href="{p}{year_path(o)}">ケアマネ試験 {esc(year_label(o))}の過去問</a>（合格率{esc(o["rate"])}）</li>'
                         for o in YEARS if o is not y)
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">ケアマネ試験 {esc(lab)}の過去問</h1>
<section class="q-block" aria-labelledby="y-res">
<h2 id="y-res" class="q-h2">試験の結果（厚生労働省の発表）</h2>
<table class="seo-info-table"><tbody>
<tr><th>試験日</th><td>{esc(y['date'])}</td></tr>
<tr><th>受験者数（全国）</th><td>{esc(y['exam'])}</td></tr>
<tr><th>合格者数（全国）</th><td>{esc(y['pass'])}</td></tr>
<tr><th>合格率</th><td>{esc(y['rate'])}</td></tr>
</tbody></table>
</section>
<section class="q-block" aria-labelledby="y-kijun">
<h2 id="y-kijun" class="q-h2">合格基準と補正</h2>
<table class="cm-table"><thead><tr><th>分野</th><th>問題数</th><th>合格点</th></tr></thead><tbody>
<tr><th>介護支援分野</th><td>25問</td><td>{esc(y['kijun'][0])}以上</td></tr>
<tr><th>保健医療福祉サービス分野</th><td>35問</td><td>{esc(y['kijun'][1])}以上</td></tr>
</tbody></table>
<p>配点は1問1点で、2つの分野の両方で合格点に達した人が合格です。合格点は、分野ごとに正答率70％を基準とし、問題の難易度で補正して決められています（{esc(y['kai'])}も補正あり）。</p>
</section>
<section class="q-block" aria-labelledby="y-prob">
<h2 id="y-prob" class="q-h2">試験問題と正答番号</h2>
<p>{esc(y['kai'])}の試験問題と正答番号・合格基準は、東京都が公式サイトで公開しています。</p>
<ul>
<li><a href="{TOKYO_DOC}{y['tokyo']['mondai']}" target="_blank" rel="noopener">{esc(y['kai'])} 試験問題（PDF・東京都）</a></li>
<li><a href="{TOKYO_DOC}{y['tokyo']['seitou']}" target="_blank" rel="noopener">{esc(y['kai'])} 正答番号・合格基準（PDF・東京都）</a></li>
<li><a href="{TOKYO_URL}" target="_blank" rel="noopener">介護支援専門員の試験情報（東京都福祉局）</a></li>
</ul>
<p class="site-page-note">問題の作成機関である社会福祉振興・試験センターの「<a href="{SSSC_PAST_URL}" target="_blank" rel="noopener">過去問題利用にあたっての留意事項等</a>」に従い、このページでは問題の文言を載せず、論点だけを編集部の言葉でまとめています。このページの説明は試験センター・東京都とは関係がありません。</p>
</section>
<section aria-labelledby="y-pt">
<h2 id="y-pt" class="q-h2">出題の論点</h2>
<p>東京都が公開している{esc(y['kai'])}の試験問題を読み、区分ごとに問われた主な論点を編集部がまとめました。その後の制度改正で結論が変わる論点があるため、今の制度での確認には、各分野のページの問題を使ってください。</p>
{topics}
</section>
<section class="q-block" aria-labelledby="y-how">
<h2 id="y-how" class="q-h2">この回の過去問の使い方</h2>
<ol>
<li>公開されている60問を、本番と同じく時間を計って通して解き、介護支援分野と保健医療福祉サービス分野のそれぞれで合格点に届いたかを確かめる。</li>
<li>間違えた論点を、このサイトの分野別の<a href="{p}kakomon/index.html#k-field">過去問形式の問題</a>・実践演習・一問一答で、今の制度で確認する。</li>
<li>本番と同じ60問で通して解くなら、<a href="{p}{set_path(1)}">過去問形式（{SET_NAME[1]}）</a>を使う。</li>
</ol>
</section>
<section class="q-block" aria-labelledby="y-src">
<h2 id="y-src" class="q-h2">確かめた資料（{esc(PAST['checked'])}確認）</h2>
<ul>{srcs}</ul>
</section>
<section class="q-block">
<h2 class="q-h2">ほかの回の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・勉強法）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


def year_list_html(depth: int) -> str:
    p = rel(depth)
    rows = "".join(
        f'<tr><th><a href="{p}{year_path(y)}">{esc(year_label(y))}</a></th><td>{esc(y["date"][:y["date"].index("（")])}</td>'
        f'<td>{esc(y["exam"])}</td><td>{esc(y["pass"])}</td><td>{esc(y["rate"])}</td>'
        f'<td>介護支援{esc(y["kijun"][0])}・保健医療福祉{esc(y["kijun"][1])}</td></tr>' for y in YEARS)
    return (f'<table class="cm-table"><thead><tr><th>回</th><th>試験日</th><th>受験者</th><th>合格者</th><th>合格率</th><th>合格点</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


KAKOMON_FAQ = [
    ("ケアマネ試験の過去問はどこで見られますか？",
     "東京都が公式サイトで、第21回（2018年度）から第29回（2026年度）までの試験問題と、正答番号・合格基準を公開しています。"
     "正答番号と合格基準は、大阪府・広島県・静岡県などほかの府県も公表しています。"
     "問題を作成している社会福祉振興・試験センターのサイトには、ケアマネ試験の問題そのものは掲載されていません（2026年12月時点）。"),
    ("過去問を教材に使ってもよいですか？",
     "社会福祉振興・試験センターの「過去問題利用にあたっての留意事項等」では、教育目的など試験制度の意義に反しない限り、"
     "過去問を問題集・テキスト・アプリなどに使うときの許諾の申し出や使用料の支払いは不要とされています。"
     "ただし、問題の文言を変えないこと、独自の解説を付けるときはセンターと関係がないことがわかるようにすることが条件です。"
     "センターは著作権を放棄していないと明記しています。"),
    ("古い過去問はそのまま使えますか？",
     "注意が必要です。介護保険制度は3年ごとに見直され、介護報酬もおおむね3年ごとに改定されます。"
     "試験センターも、過去問にはその後の法改正等により現時点では問題として成立していないものが含まれると注意しています。"
     "たとえば2026年6月に成立した改正法により、2027年4月1日から夜間対応型訪問介護は定期巡回・随時対応型訪問介護看護に統合されます。"
     "古い年度の問題は、解説を最新の法令と照らし合わせて使ってください。"),
    ("このサイトの過去問形式の問題は、本番と同じ問題ですか？",
     "いいえ。掲載している問題はすべて編集部が作成したオリジナル問題です。"
     "本番と同じ「5つの選択肢から正しいもの（適切なもの）を2つまたは3つ選ぶ」形式で、1回分を本番と同じ分野の配分（介護支援分野25問・保健医療サービスの知識等20問・福祉サービスの知識等15問）にしています。"
     "全問に解説と根拠（介護保険法などの条文・厚生労働省の資料）を付けています。"),
    ("合格点は何点ですか？",
     "合格基準は、介護支援分野と保健医療福祉サービス分野のそれぞれで、正答率70％を基準に問題の難易度で補正して決められます。"
     "第29回（2026年10月11日）は、介護支援分野が25問中20点、保健医療福祉サービス分野が35問中25点でした（1問1点）。"
     "2つの分野の両方で基準に達する必要があります。"),
    ("部分点はありますか？",
     "公表されている合格基準は「1問1点」で、2つ（または3つ）の正答をすべて選んだときに得点になる扱いとして案内されるのが一般的です。"
     "部分点の扱いを明記した公式資料は確認できていません。このサイトの学習アプリでは、指示された数をすべて正しく選んだときだけ正解にしています。"),
    ("2027年度（第30回）の試験は、どの時点の制度で出題されますか？",
     "出題の基準となる日付は、試験センター・都道府県の公開資料では確認できませんでした（2026年12月時点）。"
     "第29回の問題冊子では、居宅サービスの基準などの厚生労働省令で定める事項は当該省令の定める内容による、と注記されています。"
     "このサイトでは、2026年12月時点で施行されている法令と、施行日が決まっている改正をもとに問題を作り、施行日や内容が決まっていない見直しは問題にしていません。"),
    ("受験資格は変わりますか？",
     "国の社会保障審議会介護保険部会では、受験に必要な実務経験を5年から3年に短縮し、診療放射線技師・臨床検査技師・臨床工学技士・救急救命士・公認心理師を対象に加える見直しが了承されています。"
     "ただし、2026年12月時点で、どの年度の試験から適用されるかは公式に発表されていません。受験する都道府県の受験要項で確認してください。"),
]


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    n_i, n_p, n_m = len(ichi), len(prac), len(mock)
    sets = sorted({int(r["set"]) for r in mock})
    title = fit_title(f"{EXAM} 過去問", f"公開状況と過去問形式{n_m}問（60問×{len(sets)}回分・無料）", BRAND)
    desc = fit_desc(f"{EXAM}の過去問は東京都が第21回〜第29回の問題を公開し、正答番号と合格基準は各府県も公表しています。"
                    f"公開状況と使うときの注意、過去問形式{n_m}問・実践演習{n_p}問・一問一答{n_i}問を紹介。",
                    f"{EXAM}の過去問は東京都が第21回〜第29回の問題を公開しています。"
                    f"公開状況と使うときの注意、過去問形式{n_m}問・実践演習{n_p}問・一問一答{n_i}問を紹介。")
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])
    set_links = "".join(
        f'<li><a href="{p}{set_path(s)}">{esc(EXAM)}の過去問形式（{SET_NAME[s]}）全{sum(1 for r in mock if int(r["set"]) == s)}問</a></li>' for s in sets)
    field_secs = []
    for area in AREAS:
        lis = "".join(
            f'<li><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}の過去問</a>（過去問形式{sum(1 for r in mock if r["field"] == f)}問・'
            f'実践演習{sum(1 for r in prac if r["field"] == f)}問・一問一答{sum(1 for r in ichi if r["field"] == f)}問）</li>'
            for f in FIELD_ORDER if FIELD_AREA[f] == area)
        field_secs.append(f'<h3 class="q-h2">{esc(area)}（本番{AREA_COUNT[area]}問）</h3><ul>{lis}</ul>')
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in KAKOMON_FAQ)
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in KAKOMON_FAQ]}
    ld_items = [(f"{EXAM}の過去問形式（{SET_NAME[s]}）", set_path(s)) for s in sets]
    ld_items += [(f"ケアマネ試験 {year_label(y)}の過去問", year_path(y)) for y in YEARS]
    ld_items += [(f"{EXAM}の過去問（{FIELD_NAME[f]}）", field_path(f)) for f in FIELD_ORDER]
    item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問（回別・分野別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name,
         "url": f"{ORIGIN}/{u}".replace("/index.html", "/")} for i, (name, u) in enumerate(ld_items)]}
    t = date.today()
    level_list = "".join(f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（過去問形式{sum(1 for r in mock if r['level'] == lv)}問）</li>" for lv in LEVELS)
    k2 = sum(1 for r in mock if len(r["ans"]) == 2)
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}（{esc(EXAM_FULL)}）の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans" id="k-ans">
<h2 id="k-ans-h" class="q-h2">結論：過去問は東京都などが公開しています</h2>
<ul>
<li><strong>試験問題</strong>：東京都が公式サイトの「<a href="{TOKYO_URL}" target="_blank" rel="noopener">介護支援専門員の試験情報</a>」で、第21回（2018年度）〜第29回（2026年度）の試験問題を公開しています。東京都庁第一本庁舎3階の都民情報ルームでも閲覧できます。</li>
<li><strong>正答番号・合格基準</strong>：東京都のほか、大阪府・広島県・静岡県なども毎回公表しています。</li>
<li><strong>問題の作成機関</strong>：社会福祉振興・試験センターです。センターのサイトには、ケアマネ試験の問題そのものは掲載されていません（2026年12月時点）。</li>
</ul>
<p>このサイトでは、過去問を解いたあとの仕上げや、最新の制度での確認に使えるよう、本番と同じ形式・分野の配分で作った<strong>過去問形式の問題{n_m}問（60問×{len(sets)}回分）</strong>と、実践演習{n_p}問・一問一答{n_i}問を、全問解説・根拠つきで無料公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past">過去問形式の問題を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#k-sets">回ごとの一覧を見る</a>
</div>
</section>

<section class="q-block" aria-labelledby="k-rule">
<h2 id="k-rule" class="q-h2">過去問を使うときの条件と注意</h2>
<p>社会福祉振興・試験センターの「<a href="{SSSC_PAST_URL}" target="_blank" rel="noopener">過去問題利用にあたっての留意事項等</a>」は、ケアマネ試験（介護支援専門員実務研修受講試験）の過去問も対象にしています。要点は次のとおりです。</p>
<ul>
<li>センターは過去問の著作権を放棄していない。</li>
<li>教育目的など、試験制度の意義に反しない限り、問題集・テキスト・アプリなどに使うときの許諾の申し出と使用料の支払いは不要。</li>
<li>過去問の文言は一切変更しない。</li>
<li>独自に解説を付けるときは、その解説がセンターと関係がないことがわかるようにする。</li>
<li>過去問には、その後の法改正などで現時点では問題として成立していないものが含まれる。</li>
</ul>
<p>個人で過去問を解いて勉強するぶんには、特別な手続きはいりません。ただし、<strong>古い年度の問題は、その後の制度改正で正解が変わっていることがあります</strong>。介護保険制度は3年ごとに見直され、2027年4月1日にも改正法の多くが施行されます（下の「2027年度試験に関係する制度の動き」）。過去問の解説は、最新の法令と照らし合わせて使ってください。</p>
</section>

<section class="q-block" aria-labelledby="k-sets" id="k-sets">
<h2 id="k-sets-h" class="q-h2">過去問形式の問題（60問×{len(sets)}回分）</h2>
<p>1回分を本番と同じ60問・同じ分野の配分（介護支援分野25問・保健医療サービスの知識等20問・福祉サービスの知識等15問）にしています。{len(sets)}回分の合計で、2つ選ぶ問題が{k2}問、3つ選ぶ問題が{n_m - k2}問です（第29回の本番は2つ選ぶ問題15問・3つ選ぶ問題45問）。</p>
<ul>{set_links}</ul>
<p>各問題には、次の3つの水準を表示しています。</p>
<ul>{level_list}</ul>
</section>

<section class="q-block" aria-labelledby="k-years-h" id="k-years">
<h2 id="k-years-h" class="q-h2">回ごとの過去問（合格率・合格基準・出題の論点）</h2>
<p>直近5回について、試験日・受験者数・合格率（厚生労働省の発表）、合格基準（東京都が公開している資料）、公式の問題へのリンクと分野ごとの出題の論点をまとめています。</p>
{year_list_html(depth)}
</section>

<section class="q-block" aria-labelledby="k-field">
<h2 id="k-field" class="q-h2">分野別の過去問（要点まとめつき）</h2>
<p>分野ごとに、要点のまとめと、{len(sets)}回分の過去問形式の問題・解説を1ページにまとめています。</p>
{''.join(field_secs)}
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">{esc(EXAM)}の概要（2026年12月時点）</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験日程・受験資格・受験手数料は、受験する都道府県の受験要項で必ず確認してください。合格者数・合格率は<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">厚生労働省の発表</a>、合格基準・正答番号は都道府県の発表によります。</p>
</section>

<section class="q-block" aria-labelledby="k-law">
<h2 id="k-law" class="q-h2">2027年度試験に関係する制度の動き</h2>
<p><strong>決まっていること</strong></p>
<ul>
<li>社会福祉法等の一部を改正する法律（令和8年法律第51号）が2026年6月19日に成立し、6月25日に公布された。施行日は原則2027年4月1日。</li>
<li>2027年4月1日施行の主な改正：夜間対応型訪問介護を廃止し、定期巡回・随時対応型訪問介護看護に統合／中重度の要介護者を入居させる有料老人ホームの登録制度と「登録施設介護支援」の創設／中山間・人口減少地域の「特定地域サービス」の創設／介護被保険者証の電子資格確認の導入／要介護認定の申請代行ができる事業者・施設の追加など。</li>
<li>介護支援専門員の更新制の廃止と法定研修の見直し：施行日は「公布後1年6月以内に政令で定める日」（2026年12月時点で政令は確認できていない）。</li>
</ul>
<p><strong>決まっていないこと（このサイトでは問題にしていません）</strong></p>
<ul>
<li>受験要件の見直し（実務経験5年→3年、対象資格の追加）：介護保険部会で了承済み。適用年度は未発表。</li>
<li>令和9年度（2027年度）介護報酬改定：社会保障審議会介護給付費分科会で審議報告の取りまとめ中。改定率・単位数は未確定（予定）。</li>
</ul>
<p class="site-page-note">出典：厚生労働省 社会保障審議会介護保険部会（第135回・2026年6月29日）参考資料1「社会福祉法等の一部を改正する法律の広報資料について」、同部会（第127回・2025年10月27日）資料。</p>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問を使った勉強法</h2>
<ol>
<li><strong>まず1回分を時間を計って解く</strong>：本番と同じ60問を通して解き、介護支援分野と保健医療福祉サービス分野のそれぞれで何割取れたかを確かめます。→ <a href="{p}{set_path(1)}">過去問形式（{SET_NAME[1]}）</a></li>
<li><strong>間違えた分野を一問一答で固める</strong>：数字（期限・割合・人数）、だれが行うか（市町村・都道府県・国保連）、どの計画か、といった正誤を分ける知識を1文ずつ確認します。→ <a href="{p}q/ichimon/index.html">一問一答（{n_i}問）</a></li>
<li><strong>実践演習で「5つから2つ・3つ選ぶ」に慣れる</strong>：1つでも選び間違えると得点にならないため、5つの記述を1つずつ正誤判断する練習をします。→ <a href="{p}q/practice/index.html">実践演習（{n_p}問）</a></li>
<li><strong>公開されている過去問で出題の傾向を確かめる</strong>：東京都が公開している過去問で、どの分野がどのような聞き方で出るかを確かめます。古い年度の問題は、制度改正で正解が変わっていないか解説を確認します。</li>
<li><strong>残りの回で仕上げる</strong>：{"・".join(f'<a href="{p}{set_path(s)}">{SET_NAME[s]}</a>' for s in sets[1:])}を解き、両分野で7割以上を安定して取れるか確かめます。間違えた問題は学習アプリの「復習」で解き直せます。</li>
</ol>
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(EXAM)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">関連ページ（資格マスター）</h2>
<ul>
<li><a href="https://shikaku-master.jp/articles/caremane-ni-naruniwa.html">ケアマネジャーになるには？資格の取り方と仕事内容</a></li>
<li><a href="https://shikaku-master.jp/articles/kaigofukushishi-caremane-chigai.html">介護福祉士とケアマネの違い</a></li>
<li><a href="https://shikaku-master.jp/c/c-2308.html">介護支援専門員（ケアマネジャー）の資格情報</a></li>
</ul>
</section>

<section class="q-block">
<h2 class="q-h2">このサイトの問題について</h2>
<p>掲載している問題は、介護保険法・同法施行令・施行規則、指定基準などの厚生労働省令、厚生労働省の公表資料などをもとに編集部が作成したオリジナル問題です。社会福祉振興・試験センターや都道府県とは関係がありません。詳しくは<a href="{p}about.html">このサイトについて</a>をご覧ください。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld, item_ld]) + with_related(body, depth) + foot(depth))


# ---------------------------------------------------------------- SPA データ
def app_exp(r: dict) -> str:
    """学習アプリの解説（HTMLとして表示される）。選択肢ごとに改行する。"""
    body = r["explanation"][len(f"正解は{ans_label(r)}です。"):].strip()
    parts = [esc(t) for t in re.split(r"(?<=。)\s*(?=[1-5][　 ])", body) if t.strip()]
    return f"<strong>正解 {ans_label(r)}</strong><br>" + "<br>".join(parts)


def build_data_js(ichi: list[dict], prac: list[dict], mock: list[dict]) -> tuple[int, int, int]:
    rows = [{
        "id": r["id"], "field": r["field"], "statement": r["statement"],
        "correctAnswer": r["answer"] == "○", "exp": r["explanation"], "publicPath": ichi_path(r),
    } for r in ichi_sorted(ichi)]
    write("exam-site-data-ichimondou.js",
          "/* AUTO-GENERATED by tools/build.py — data/ichimon.csv を編集して再実行 */\n"
          f"window.ICHIMONDOU_ROWS = {json.dumps(rows, ensure_ascii=False, indent=2)};\n")

    def q(r: dict, qid: int, year, num: int, path: str) -> dict:
        # ans は選択肢の組（ビットの和）、multi は選ぶ数。学習アプリは multi があると複数選択で出題する
        return {"id": qid, "year": year, "num": num, "field": r["field"], "text": r["stem"],
                "opts": [r[f"opt{k}"] for k in OPTS], "ans": ans_mask(r), "multi": len(r["ans"]),
                "exp": app_exp(r),
                "publicPath": path}

    pq = [q(r, 900000 + int(r["no"]), "orig", int(r["no"]), prac_path(r))
          for r in sorted(prac, key=lambda r: (FIELD_ORDER.index(r["field"]), int(r["no"])))]
    write("exam-site-data-practice.js",
          "/* AUTO-GENERATED by tools/build.py — data/practice.csv を編集して再実行 */\n"
          f"const CSV_IMPORTED_PRACTICE_QUESTION_COUNT = {len(pq)};\n"
          f"const PRACTICE_QUESTIONS = {json.dumps({'1': pq, '2': [], '3': []}, ensure_ascii=False, indent=2)};\n")

    mq = []
    labels = {}
    for r in kako_sorted(mock):
        s = int(r["set"])
        labels[str(s)] = f"{KAKO}（{SET_NAME[s]}）"
        mq.append(q(r, s * 1000 + int(r["no"]), s, int(r["no"]), kako_path(r)))
    write("exam-site-data-past.js",
          "// AUTO-GENERATED by tools/build.py — data/kakomon.csv を編集し再生成（過去問形式の問題。年度の代わりに回で管理）\n"
          f"const CSV_IMPORTED_PAST_YEAR_COUNT = {len(labels)};\n"
          f"const CSV_IMPORTED_YEAR_LABELS = {json.dumps(labels, ensure_ascii=False)};\n"
          'const CSV_IMPORTED_PRACTICE_POOL_YEARS = ["orig"];\n'
          f"const CSV_IMPORTED_QUESTIONS = {json.dumps(mq, ensure_ascii=False, indent=2)};\n\n"
          "if (typeof applyCsvImportedQuestions === 'function') {\n  applyCsvImportedQuestions();\n}\n")
    write("site-config.js", f"window.SITE_CONFIG = {json.dumps(CFG, ensure_ascii=False, indent=2)};\n")
    return len(rows), len(pq), len(mq)


# ---------------------------------------------------------------- 学習アプリの差し替え
GLOBAL_REPLACE = [
    ("登録販売者試験の学習を支援する無料Webサイト「登録販売者対策マスター」の運営・編集主体。厚生労働省「試験問題の作成に関する手引き」に沿った実践演習と一問一答を制作・公開しています。", CFG["organizationDescription"]),
    ("tohan.shikaku-master.jp", DOMAIN),
    ('<span class="logo-mark-line">登録販売者</span>', f'<span class="logo-mark-line">{CFG["brandLogoTop"]}</span>'),
    ('title="登録販売者対策マスター">登販<', f'title="{BRAND}">{CFG["brandMark"]}<'),
    ("登録販売者対策マスター", BRAND),
    ("登録販売者対策サイト", "ケアマネ試験対策サイト"),
    ("登録販売者対策のトップへ", "ケアマネ試験対策のトップへ"),
    ("登録販売者試験", EXAM),
    ("登録販売者", EXAM),
    ("#2E7D5B", ACCENT),
    ("#2e7d5b", ACCENT),
]


# 同じ shikaku-master.jp の中にある別のサイト（/underwriting/・/boki/ など）と学習記録が混ざらないよう、
# ブラウザ保存の名前に「cm:」を付ける（localStorage は同じドメインの全ページで共通のため）
STORAGE_SHIM = ("<script>(function(){try{var P='cm:',S=Storage.prototype,g=S.getItem,s=S.setItem,r=S.removeItem;"
                "S.getItem=function(k){return g.call(this,P+k)};S.setItem=function(k,v){return s.call(this,P+k,v)};"
                "S.removeItem=function(k){return r.call(this,P+k)};}catch(e){}})();</script>")

# 土台に残る元の仕組みの文言を置き換える（表示されない部分も含む）。
# 予想模試は有料で別に販売する予定のため、無料サイトでは使わない
APP_REPLACE = [
    ("で本番と同じ120問の時間配分を確かめませんか？", "で力試ししませんか？"),
    ("本番と同じ形式（4択", "本番と同じ形式（5つから2つ・3つ選ぶ"),
    ("本番と同じく分野（公式テキストの章）順に", "分野順に"),
    ("本番想定の予想模試3回分", "追加の問題"),
    ("予想模試3回分", "追加の問題"),
    ("本番形式の予想模試", "有料の問題集"),
    ("有料の予想模試（note）", "有料の問題集（note）"),
    ("予想模試＋分野別問題集", "分野別問題集のセット"),
    ("有料の予想模試・問題集・セット", "有料の問題集・セット"),
    ("予想模試", "有料の問題集"),
    ("4択 1–4", "番号キー"),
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


def must_re(s: str, pat: str, new, label: str, flags: int = 0) -> str:
    s2, n = re.subn(pat, new, s, flags=flags)
    if not n:
        raise SystemExit(f"差し替え対象が見つかりません: {label}")
    return s2


MULTI_JS = r"""
/* caremane: 5つの選択肢から2つ・3つ選ぶ問題（q.multi = 選ぶ数、q.ans = 選択肢の組のビットの和）。
   指示された数をすべて正しく選んだときだけ正解にする。tools/build.py の patch_app_multi が差し込む */
function isAnsIdx(q,j){return q&&q.multi?((Number(q.ans)>>j)&1)===1:j===q.ans;}
function isPickedIdx(q,i,j){return q&&q.multi?((Number(i)>>j)&1)===1:j===i;}
function multiNums(m){const a=[];for(let j=0;j<8;j++)if((Number(m)>>j)&1)a.push(j+1);return a.join('・');}
function multiSubmitHTML(q){return `<div class="multi-submit-wrap" id="multi-submit-wrap"><p class="multi-hint" id="multi-hint" aria-live="polite">${q.multi}つ選んでください（${q.multi}つすべて正しいときだけ正解）</p><button type="button" class="multi-submit" id="multi-submit" disabled onclick="submitMultiOpt()">解答する</button></div>`;}
function updateMultiHint(q){
  const n=document.querySelectorAll('#opts .opt.picked').length;
  const b=document.getElementById('multi-submit'),h=document.getElementById('multi-hint');
  if(b)b.disabled=n!==q.multi;
  if(h)h.textContent=n===q.multi?`${q.multi}つ選びました。「解答する」を押してください`:(n>q.multi?`選びすぎです（${q.multi}つ選ぶ問題）`:`あと${q.multi-n}つ選んでください（${q.multi}つ選ぶ問題）`);
}
function toggleMultiOpt(j){
  if(quizState.scoreReplayMode)return;
  const el=document.getElementById('opt'+j);
  if(!el||el.classList.contains('disabled'))return;
  const q=quizState.queue[quizState.idx];
  if(!el.classList.contains('picked')&&document.querySelectorAll('#opts .opt.picked').length>=q.multi){updateMultiHint(q);return;}
  el.classList.toggle('picked');
  el.setAttribute('aria-pressed',el.classList.contains('picked')?'true':'false');
  updateMultiHint(q);
}
function submitMultiOpt(){
  const q=quizState.queue[quizState.idx];
  let m=0; document.querySelectorAll('#opts .opt.picked').forEach(el=>{m|=1<<Number(el.id.slice(3));});
  if(multiNums(m).split('・').filter(Boolean).length!==q.multi)return;
  const w=document.getElementById('multi-submit-wrap'); if(w)w.remove();
  document.querySelectorAll('#opts .opt.picked').forEach(el=>el.classList.remove('picked'));
  pickOpt(m);
}
function multiAnsLine(q,i){return q&&q.multi?`<div class="multi-ans-line">正解：${multiNums(q.ans)}　／　あなたの解答：${multiNums(i)}</div>`:'';}
"""

MULTI_CSS = """
.opt.picked{border-color:var(--accent, #B5562F);background:#fbf1ec}
.opt.picked .opt-num{color:var(--accent, #B5562F)}
.multi-submit-wrap{margin:12px 0 4px;display:flex;flex-direction:column;gap:8px;align-items:stretch}
.multi-hint{margin:0;font-size:var(--fs-sub);color:var(--text2)}
.multi-submit{padding:12px 16px;border-radius:var(--r);border:none;background:#B5562F;color:#fff;font-size:var(--fs-body);font-weight:700;cursor:pointer;font-family:var(--font)}
.multi-submit:disabled{background:var(--bg4);color:var(--text3);cursor:default}
.multi-ans-line{margin:6px 0 10px;font-weight:700;font-size:var(--fs-sub)}
"""


def patch_app_multi(s: str) -> str:
    """学習アプリに複数選択（2つ・3つ選ぶ）を加える。q.multi が無い問題（一問一答など）の動きは変えない。"""
    s = must_sub(s, "function pickOpt(i){", MULTI_JS + "\nfunction pickOpt(i){", "pickOpt の前")
    # 出題画面：複数選択の問題は、選択肢を押すと「選ぶ／外す」になり、「解答する」で答え合わせする
    s = must_sub(s, """`<div class="opt" id="opt${i}" onclick="pickOpt(${i})"><span class="opt-num">${i+1}</span><span>${o}</span></div>`).join('');
  updateOptsKeyHint(true,q.opts.length);""",
                 """`<div class="opt" id="opt${i}" onclick="${q.multi?'toggleMultiOpt':'pickOpt'}(${i})"${q.multi?' role="button" aria-pressed="false"':''}><span class="opt-num">${i+1}</span><span>${o}</span></div>`).join('')+(q.multi?multiSubmitHTML(q):'');
  updateOptsKeyHint(true,q.opts.length);""", "出題画面の選択肢")
    # 答え合わせの色分け（出題画面・結果からの見直しの両方）
    s, n = re.subn(r"if\(j===q\.ans\)\s*el\.classList\.add\('correct'\);\s*else if\(j===i&&!correct\)\s*el\.classList\.add\('wrong'\);",
                   "if(isAnsIdx(q,j))el.classList.add('correct');\n    else if(isPickedIdx(q,i,j)&&!correct)el.classList.add('wrong');", s)
    if n != 2:
        raise SystemExit(f"答え合わせの色分けの差し替えが {n} か所でした（2か所のはず）")
    s, n = re.subn(r"(\$\{feedbackLabel\})", r"\1${multiAnsLine(q,i)}", s)
    if n != 2:
        raise SystemExit(f"正解の表示の差し替えが {n} か所でした（2か所のはず）")
    s = must_sub(s, "  e.preventDefault();\n  pickOpt(idx);",
                 "  e.preventDefault();\n  {const _q=quizState.queue[quizState.idx]; if(_q&&_q.multi) toggleMultiOpt(idx); else pickOpt(idx);}",
                 "番号キー")
    s = must_sub(s, "<span class=\"opts-key-hint-label\">で回答できます</span>",
                 "<span class=\"opts-key-hint-label\">${(quizState.queue&&quizState.queue[quizState.idx]&&quizState.queue[quizState.idx].multi)?'で選べます':'で回答できます'}</span>",
                 "番号キーの案内")
    s = must_sub(s, ".opt.correct{border-color:var(--green);background:var(--grn-s)}",
                 ".opt.correct{border-color:var(--green);background:var(--grn-s)}" + MULTI_CSS, "選択肢の見た目")
    return s


def patch_app_sets(s: str) -> str:
    """過去問形式の「回」の切り替え。土台は回＝級として扱うため、回だけを切り替えるようにする（級はない）。"""
    s = must_sub(s, "  applyStudyGradeHash();\n  pastGrade=studyGrade;\n  if(pastGrade==null||!allYears.includes(pastGrade)) pastGrade=allYears[0];",
                 "  applyStudyGradeHash();\n  if(pastGrade==null||!allYears.includes(pastGrade)) pastGrade=allYears[0];", "回の既定値")
    s = must_sub(s, "function selectPastGrade(y){ setStudyGrade(y); }",
                 "function selectPastGrade(y){ pastGrade=y; buildYearGrid(); }", "回の切り替え")
    return s


def index_seo_head(n_ichi: int, n_prac: int, n_mock: int) -> tuple[str, str]:
    title = fit_title(f"{EXAM} 過去問", f"過去問形式{n_mock}問・実践演習・一問一答（無料・解説つき）", BRAND)
    desc = fit_desc(f"{EXAM}の過去問対策サイト（{EXAM_FULL}）。本番と同じ形式の過去問形式{n_mock}問（60問×3回分）・"
                    f"実践演習{n_prac}問・一問一答{n_ichi}問を、介護保険法などの根拠と解説つきで無料公開。",
                    f"{EXAM}の過去問対策サイト。本番と同じ形式の過去問形式{n_mock}問（60問×3回分）・"
                    f"実践演習{n_prac}問・一問一答{n_ichi}問を、介護保険法などの根拠と解説つきで無料公開。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": "介護支援専門員実務研修受講試験（ケアマネジャー試験）",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="ケアマネ試験,ケアマネジャー,介護支援専門員,実務研修受講試験,過去問,過去問形式,一問一答,介護保険">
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
    fl = "".join(f"<li>{esc(a)}：" + "・".join(esc(FIELD_NAME[f]) for f in FIELD_ORDER if FIELD_AREA[f] == a) + "</li>" for a in AREAS)
    return f"""    <noscript>
      <div style="max-width:860px;margin:40px auto;padding:0 20px;font-family:sans-serif;line-height:1.8">
        <h1>{esc(BRAND)}｜{esc(EXAM)}（{esc(EXAM_FULL)}） 無料学習プラットフォーム</h1>
        <p>ケアマネジャー試験の無料の学習プラットフォームです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>主な機能</h2>
        <ul>
          <li><strong>一問一答</strong>：介護保険制度の数字・期限・役割分担などを1文ずつ○×で確認する問題</li>
          <li><strong>実践演習</strong>：本番と同じく5つの選択肢から2つ・3つ選ぶ分野別の問題（オリジナル問題）</li>
          <li><strong>過去問形式</strong>：本番と同じ60問・同じ分野の配分で作ったオリジナル問題3回分（<a href="kakomon/index.html">過去問対策</a>）</li>
        </ul>
        <h2>対応分野</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="q/practice/index.html">実践演習一覧</a> ・ <a href="q/ichimon/index.html">一問一答一覧</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは「過去問形式」の問題として使う（掲載しているのは実際の過去問ではないため）
    s = s.replace("（過去問）ではありません", "\0KEEP\0")
    s = s.replace("_pageSeo('過去問演習', '{exam}の過去問を年度別・分野別に絞り込んで学習。'",
                  "_pageSeo('過去問形式の問題', '{exam}の過去問形式の問題（60問×3回分）を、回別・分野別に絞り込んで解けます。'")
    s = s.replace("過去問を年度別・分野別", "過去問形式の問題を回別・分野別")
    s = s.replace("過去問を味方につけましょう", "過去問形式の問題で力試ししましょう")
    s = s.replace("過去問を解く", "過去問形式の問題を解く")
    s = re.sub(r"過去問(?!形式)", "過去問形式", s)
    s = s.replace("\0KEEP\0", "（過去問）ではありません")
    s = s.replace("級を選ぶ", "回を選ぶ")
    seo, title = index_seo_head(n_ichi, n_prac, n_mock)
    s = replace_block(s, "<!--INDEX_SEO_HEAD-->", "<!--/INDEX_SEO_HEAD-->", seo)
    s = replace_block(s, "<!--INDEX_NOSCRIPT-->", "<!--/INDEX_NOSCRIPT-->", index_noscript())
    s = top_h1_fix(s, f"{EXAM}の過去問対策（{EXAM_FULL}）")
    fields_js = ",\n".join(
        f'      {{ id: "{f["id"]}", name: "{f["name"]}", aliases: {json.dumps(f["aliases"], ensure_ascii=False)}, legacyGlossaryCat: "{f["id"]}" }}'
        for f in FIELDS)
    s = must_re(s, r'      \{ id: "ch1".*?legacyGlossaryCat: "ch5" \}', lambda m: fields_js, "分野の既定値", flags=re.S)
    s = must_re(s, r'(<span class="exam-ready-tag"[^>]*>)手引き（令和8年4月一部改訂）対応(</span>)',
                lambda m: m.group(1) + esc(EDITION_LABEL) + m.group(2), "版表示")
    s = must_re(s, r"※ 掲載問題は、厚生労働省「試験問題の作成に関する手引き.*?</div>",
                lambda m: ("※ 掲載問題は、介護保険法などの法令と厚生労働省の資料をもとに編集部が作成したオリジナル問題（過去問形式）で、"
                           "実際の試験問題（過去問）ではありません。社会福祉振興・試験センターや都道府県とは関係がありません。"
                           f'試験日程・受験資格などは受験する都道府県の受験要項でご確認ください（<a href="{OFFICIAL_URL}" target="_blank" rel="noopener" style="color:var(--text2);text-decoration:underline">厚生労働省の発表</a>）。'
                           f'過去問の公開状況と対策方法は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}の過去問対策</a>にまとめています。\n      </div>'),
                "トップ下部の注意書き", flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "分野を選び、本番と同じく5つの選択肢から正しいもの（適切なもの）を2つ・3つ選ぶ形式で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'本番と同じ60問・同じ分野の配分で解きたい（3回分・{n_mock}問）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "本番と同じ60問・同じ分野の配分で解きたい")
    s = patch_app_multi(s)
    s = patch_app_sets(s)
    for old, new in APP_REPLACE:
        s = s.replace(old, new)
    s = s.replace("<head>", "<head>\n" + STORAGE_SHIM, 1)
    # 土台のプログラム内の注記に残る「4択」（動作には関係しない）も書き換える
    s = s.replace("4択", "選択式")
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
        「<strong>{brand}</strong>」は、<strong>ケアマネジャー試験（介護支援専門員実務研修受講試験）</strong>の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習・一問一答をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>一問一答</strong>：介護保険制度の数字・期限・役割分担などを1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>実践演習</strong>：本番と同じく5つの選択肢から正しいもの（適切なもの）を2つまたは3つ選ぶ、分野別の問題です（{n_prac}問）。</li>
          <li><strong>過去問形式</strong>：本番と同じ60問・同じ分野の配分（介護支援分野25問・保健医療サービスの知識等20問・福祉サービスの知識等15問）で作ったオリジナル問題です（3回分・{n_mock}問）。分野別の要点まとめつき。</li>
          <li><strong>問題ごとのページ</strong>：各問題に個別のURLがあり、解説と根拠をそのまま確認できます。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
        <p>収録分野：{fields}</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>過去問ではありません</strong>：掲載している問題はすべて編集部が作成したオリジナル問題です。実際の試験問題（過去問）は東京都の公式サイトなどで公開されています（<a href="kakomon/index.html">過去問対策</a>）。</li>
          <li><strong>根拠</strong>：介護保険法・同法施行令・施行規則、指定基準などの厚生労働省令、厚生労働省の通知・公表資料などをもとに作成し、全問に根拠を示しています。問題文と解説の作成には生成AIを使っています。</li>
          <li><strong>制度の時点</strong>：2026年12月時点で施行されている法令と、施行日が決まっている改正（2027年4月1日施行の改正など）をもとにしています。受験要件の見直しや令和9年度介護報酬改定など、2026年12月時点で内容や施行日が決まっていないものは問題にしていません。</li>
          <li><strong>監修</strong>：現時点では、介護支援専門員の有資格者による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、社会福祉振興・試験センター、都道府県、厚生労働省とは関係ありません。解説は編集部が独自に作成したものです。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">試験日程・受験資格・受験手数料は、受験する都道府県の受験要項で必ずご確認ください。合格者数・合格率は<a href="{official}" target="_blank" rel="noopener">厚生労働省の発表</a>で確認できます。法令の改正により、正しい内容が変わることがあります。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-domain">
        <h2 id="sec-domain">運営</h2>
        <p>本サイトは資格情報サイト「資格マスター」（<a href="https://shikaku-master.jp/">shikaku-master.jp</a>）の分野別サイトです。公式URLは <strong>{domain}</strong> です。ケアマネジャーの仕事やなり方は、資格マスターの<a href="https://shikaku-master.jp/articles/caremane-ni-naruniwa.html">ケアマネジャーになるには</a>で紹介しています。</p>
      </section>

      <p class="site-page-note" style="margin-top:24px">最終更新：{today}</p>
    </main>"""


def build_static_pages(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "about.html").read_text(encoding="utf-8")
    i, j = s.find('    <main class="site-page-main">'), s.find("    </main>") + len("    </main>")
    t = date.today()
    fields = "／".join(f"{a}（" + "・".join(FIELD_NAME[f] for f in FIELD_ORDER if FIELD_AREA[f] == a) + "）" for a in AREAS)
    s = s[:i] + ABOUT_MAIN.format(brand=BRAND, n_ichi=n_ichi, n_prac=n_prac, n_mock=n_mock, fields=fields,
                                  official=OFFICIAL_URL, domain=DOMAIN, today=f"{t.year}年{t.month}月{t.day}日") + s[j:]
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    write("about.html", s)

    s = (BASE / "related-sites.html").read_text(encoding="utf-8")
    links = "\n".join(
        f'          <li><a href="{l["url"]}" target="_blank" rel="noopener noreferrer">{esc(l["label"])}</a>\n            … {esc(l["description"])}</li>'
        for l in CFG["externalLinks"])
    s = must_re(s, r'(<ul[^>]*>)\s*<li>\s*<a href="https://(?:www\.mhlw\.go\.jp|uwaj\.or\.jp).*?</ul>',
                lambda m: m.group(1) + "\n" + links + "\n        </ul>", "関連リンク", flags=re.S)
    s = s.replace("公的・準公的な公式サイトへのリンク集", "公式サイト・法令へのリンク集")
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
    # 問題ページから読み込む学習記録の処理も、同じ保存名の接頭辞を使う
    write("site-q-index.js", STORAGE_SHIM[len("<script>"):-len("</script>")] + "\n" + (BASE / "site-q-index.js").read_text(encoding="utf-8"))
    theme = (BASE / "site-theme.css").read_text(encoding="utf-8")
    theme = theme.replace("#2B4C7E", ACCENT).replace("#2b4c7e", ACCENT).replace("アンダーライティング対策マスター", BRAND)
    for old, new in GLOBAL_REPLACE:
        theme = theme.replace(old, new)
    # 対策サイト共通の表示崩れの修正（subsites/_shared/fixes.css）。デザインはカードのまま、本体に揃えない
    theme += (BASE.parent.parent / "_shared" / "fixes.css").read_text(encoding="utf-8")
    write("site-theme.css", theme)

    sw = (BASE / "sw.js").read_text(encoding="utf-8")
    sw = re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'cm-pwa-{TODAY}';", sw)
    # 同じドメインのほかのサイト（/boki/ など）の控えを消さないよう、削除の対象をこのサイトの控え（cm-pwa-）に限る
    old = "keys.filter((k) => k !== CACHE)"
    if sw.count(old) != 1:
        raise SystemExit("sw.js の控えの削除の処理が見つかりません")
    sw = sw.replace(old, "keys.filter((k) => k !== CACHE && k.startsWith('cm-pwa-'))")
    write("sw.js", sw)

    man = json.loads((BASE / "manifest.webmanifest").read_text(encoding="utf-8"))
    man.update({"name": BRAND, "short_name": "ケアマネ対策", "description": CFG["siteDescription"], "theme_color": ACCENT})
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

    def prio(u: str) -> str:
        if u == "":
            return "1.0"
        if u == "kakomon/index.html":
            return "0.9"
        if u.startswith("kakomon/") and not re.match(r"kakomon/\d+/q\d+/", u):
            return "0.8"
        if re.fullmatch(r"q/(?:practice|ichimon)/index\.html", u):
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
    sw.write_text(re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'cm-pwa-{key}';", t), encoding="utf-8")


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


# 土台（登録販売者サイト）・アンダーライティングの文言が残っていないか。「予想模試」は無料サイトでは使わない
LEFTOVER = ["登録販売", "手引き", "医薬品", "tohan", "登販", "五肢", "四肢", "4択", "四択", "予想模試", "過去問形式形式",
            "アンダーライティング", "日本アンダーライティング協会", "初級", "中級", "上級"]


def check_duplicates(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """問題文と正解がほぼ同じ問題を警告する（言い回しを変えただけの重複を防ぐ）。"""
    from difflib import SequenceMatcher
    items = [(f"一問一答 {r['id']}", r["statement"], r["answer"]) for r in ichi]
    items += [(f"実践演習 {r['no']}", r["stem"] + "".join(r[f"opt{k}"] for k in OPTS), r["ans"]) for r in prac]
    items += [(f"{KAKO} {kako_label(r)}", r["stem"] + "".join(r[f"opt{k}"] for k in OPTS), r["ans"]) for r in mock]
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
        # 「関連する過去問対策」の欄は、ほかの分野サイトの名前を書くので対象外
        text = re.sub(r'<section class="[^"]*" aria-labelledby="(?:top-rel-h|k-rel)".*?</section>', "", text, flags=re.S)
        rel_p = p.relative_to(DIST).as_posix()
        for w in LEFTOVER:
            # 学習アプリの「級」の仕組み（中級・上級の区分があるときだけ表示）は対象外
            if w in ("初級", "中級", "上級") and rel_p == "index.html":
                continue
            # 問題データ（薬の管理や厚生労働省の「〜の手引き」を根拠にする問題）から作るページは対象外
            if w in ("医薬品", "手引き") and (rel_p.startswith(("kakomon/", "q/")) or p.name.startswith("exam-site-data-")):
                continue
            n = text.count(w)
            if n:
                bad.append(f"{rel_p}: 「{w}」{n}件")
    if bad:
        raise SystemExit("土台・ほかのサイトの文言が残っています:\n" + "\n".join("  " + b for b in bad[:40]))


def main() -> None:
    global DIST
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="出力先（既定: subsites/caremane/dist）")
    ap.add_argument("--stats", action="store_true", help="正解の偏りなどの集計だけを表示する")
    args = ap.parse_args()
    ichi, prac, mock = load()
    errs = bias_report(prac, mock, ichi, strict=not args.stats)
    if args.stats:
        return
    if errs:
        raise SystemExit("正解の偏りが目安を外れています（上の【偏りの要確認】を直してください）")
    if args.out:
        DIST = Path(args.out).resolve()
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
