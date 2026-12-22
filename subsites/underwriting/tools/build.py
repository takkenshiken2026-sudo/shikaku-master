#!/usr/bin/env python3
"""アンダーライティング対策マスター ビルド

登録販売者対策マスター（tohan.shikaku-master.jp）の公開版を土台（base/）にし、
data/*.csv と site.json から次を生成して dist/ に出力する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice, q/mock）と一覧ページ
- サイト名・分野・説明文の差し替え済みの index.html / about.html など
- sitemap.xml / robots.txt / manifest.webmanifest / CNAME

資格マスター（shikaku-master.jp）の /underwriting/ 配下に置く前提で、
サイト内の住所はすべて basePath（/underwriting）から始まる形に書き換える。

使い方:
  python3 tools/build.py                      # dist/ に出力（確認用）
  python3 tools/build.py --out site/underwriting   # 資格マスター本体の公開物に出力
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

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
MOCK_LABEL = "過去問形式の予想模試 第{n}回"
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
    mock = read_csv("mock.csv")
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
    for kind, rows in (("実践演習", prac), ("模試", mock)):
        for r in rows:
            key = r.get("no")
            if r["ans"] not in ("1", "2", "3", "4"):
                errs.append(f"{kind} {key} の ans が 1〜4 ではありません")
            if r["field"] not in FIELD_NAME:
                errs.append(f"{kind} {key} の field が不正: {r['field']}")
            if any(not r[f"opt{k}"] for k in "1234"):
                errs.append(f"{kind} {key} の選択肢が空です")
            if not r["explanation"].startswith(f"正解は{r['ans']}"):
                errs.append(f"{kind} {key} の解説の正解番号が ans と一致しません")
    if errs:
        raise SystemExit("\n".join(errs))
    return ichi, prac, mock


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
    url = f"{ORIGIN}/{path}"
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
      <a class="topnav-link" href="/kakomon/index.html">過去問対策</a>
      <a class="topnav-link" href="/#ichimondou">一問一答</a>
      <a class="topnav-link" href="/#orig">実践演習</a>
      <a class="topnav-link" href="/#past">予想模試</a>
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


MODES = [("practice", "実践演習", "q/practice/index.html"), ("ichimon", "一問一答", "q/ichimon/index.html"), ("mock", "予想模試", "q/mock/index.html")]


def tabs(current: str) -> str:
    lis = []
    for key, label, href in MODES:
        if key == current:
            lis.append(f'<li class="q-hub-tab is-current" data-mode="{key}"><span class="q-hub-tab-label" aria-current="page">{label}</span></li>')
        else:
            lis.append(f'<li class="q-hub-tab" data-mode="{key}"><a class="q-hub-tab-label" href="/{href}">{label}</a></li>')
    return f'<nav class="q-hub-links q-hub-links--tabs" aria-label="問題タイプ"><ul class="q-hub-tabs-list">{"".join(lis)}</ul></nav>'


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


def short(s: str, n: int = 38) -> str:
    s = re.sub(r"\s+", "", s)
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- 一問一答
def ichi_path(r: dict) -> str:
    return f"q/ichimon/s/{r['id']}/index.html"


def build_ichimon(ichi: list[dict], prac: list[dict]) -> None:
    rows = sorted(ichi, key=lambda r: (FIELD_ORDER.index(r["field"]), r["id"]))
    for i, r in enumerate(rows):
        depth = 4
        fname = FIELD_NAME[r["field"]]
        title = f"{EXAM} 一問一答「{short(r['statement'], 30)}」（{fname}）｜{BRAND}"
        desc = f"{EXAM}の一問一答（{fname}）。{short(r['statement'], 80)} ○か×かを答え、解説で根拠を確認できます。"
        prev = (ichi_path(rows[i - 1]), short(rows[i - 1]["statement"], 26)) if i > 0 else None
        nxt = (ichi_path(rows[i + 1]), short(rows[i + 1]["statement"], 26)) if i + 1 < len(rows) else None
        sims = [(f"q/practice/p{p['no']}/index.html", p["stem"]) for p in prac if p["field"] == r["field"]][:4]
        body = f"""<main class="q-static-main">
{crumb(depth, [("一問一答一覧", "q/ichimon/index.html"), (short(r['statement'], 30), None)])}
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
</div>
</details>
{cta(depth, "一問一答", "ichimondou", "q/ichimon/index.html", r["field"])}
{seq_nav(depth, prev, nxt)}
{similar(depth, sims)}
</main>
"""
        write(ichi_path(r), head(depth, title, desc, ichi_path(r), crumbs=[("一問一答一覧", "q/ichimon/index.html"), (short(r['statement'], 30), None)]) + body + foot(depth))

    # 一覧
    depth = 2
    secs = []
    for fid in FIELD_ORDER:
        items = [r for r in rows if r["field"] == fid]
        if not items:
            continue
        lis = "".join(
            f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{ichi_path(r)}"><span class="q-similar-text">{esc(r["statement"])}</span></a></li>'
            for r in items
        )
        secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
    title = f"{EXAM}の一問一答 {len(rows)}問（分野別・解説つき）｜{BRAND}"
    desc = CFG["seoCopy"]["ichimonIndexDescription"].replace("{count}", str(len(rows)))
    body = f"""<main class="q-static-main">
{crumb(depth, [("一問一答一覧", None)])}
{tabs("ichimon")}
<h1 class="q-h1">{esc(EXAM)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、日本アンダーライティング協会の過去問ではありません。</p>
{about_block()}
{''.join(secs)}
</main>
"""
    write("q/ichimon/index.html", head(depth, title, desc, "q/ichimon/index.html", crumbs=[("一問一答一覧", None)]) + body + foot(depth))


def about_block() -> str:
    a = CFG["seoAbout"]
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in a["facts"])
    faq = "".join(f"<dt>{esc(q)}</dt><dd>{esc(ans)}</dd>" for q, ans in a["faq"])
    return f"""<section class="q-block"><h2 class="q-h2">アンダーライティング資格試験とは</h2>
<p>{esc(a['overview'])}</p>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">試験の情報は日本アンダーライティング協会の公式サイト（<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">{OFFICIAL_URL}</a>）で最新のものを確認してください。</p>
</section>
<section class="q-block"><h2 class="q-h2">{esc(a['faqHeading'])}</h2><dl>{faq}</dl></section>"""


# ---------------------------------------------------------------- 択一（実践演習・模試）
def choice_body(r: dict) -> tuple[str, str]:
    stmts = ""
    labs = [lab for lab in "abcd" if r.get(lab)]
    if labs:
        lis = "".join(f'<li><strong>{lab}</strong> {esc(r[lab])}</li>' for lab in labs)
        stmts = f'<ol class="q-stmt-list" style="list-style:none;padding-left:0;">{lis}</ol>'
    opts = "".join(f'<li class="q-opt"><span class="q-opt-num">（{k}）</span> {esc(r["opt" + k])}</li>' for k in "1234")
    return stmts, opts


def choice_page(r: dict, *, path: str, depth: int, mode: str, mode_label: str, anchor: str, list_href: str,
                list_label: str, h1: str, title: str, desc: str, prev, nxt, sims) -> str:
    stmts, opts = choice_body(r)
    body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, list_href), (h1, None)])}
{tabs(mode)}
<p class="q-meta-line">{mode_label} · {esc(FIELD_NAME[r['field']])}</p>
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
</div>
</details>
{cta(depth, mode_label, anchor, list_href, r['field'])}
{seq_nav(depth, prev, nxt)}
{similar(depth, sims)}
</main>
"""
    return head(depth, title, desc, path, crumbs=[(list_label, list_href), (h1, None)]) + body + foot(depth)


def prac_path(r: dict) -> str:
    return f"q/practice/p{r['no']}/index.html"


def build_practice(prac: list[dict]) -> None:
    rows = sorted(prac, key=lambda r: (FIELD_ORDER.index(r["field"]), int(r["no"])))
    for i, r in enumerate(rows):
        fname = FIELD_NAME[r["field"]]
        h1 = f"{EXAM} 実践演習 第{r['no']}問（{fname}）"
        prev = (prac_path(rows[i - 1]), f"第{rows[i - 1]['no']}問") if i > 0 else None
        nxt = (prac_path(rows[i + 1]), f"第{rows[i + 1]['no']}問") if i + 1 < len(rows) else None
        sims = [(prac_path(p), p["stem"]) for p in rows if p["field"] == r["field"] and p is not r][:4]
        write(prac_path(r), choice_page(
            r, path=prac_path(r), depth=3, mode="practice", mode_label="実践演習", anchor="orig",
            list_href="q/practice/index.html", list_label="実践演習一覧", h1=h1, title=f"{h1}｜{BRAND}",
            desc=f"{EXAM}の実践演習 第{r['no']}問（{fname}）。{short(r['stem'], 70)} 選択肢と解説を掲載。",
            prev=prev, nxt=nxt, sims=sims))
    depth = 2
    secs = []
    for fid in FIELD_ORDER:
        items = [r for r in rows if r["field"] == fid]
        if not items:
            continue
        lis = "".join(
            f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{prac_path(r)}"><span class="q-similar-text">第{r["no"]}問　{esc(r["stem"])}</span></a></li>'
            for r in items)
        secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
    title = f"{EXAM}の実践演習 {len(rows)}問（四肢択一・分野別・解説つき）｜{BRAND}"
    desc = f"{EXAM}（生命保険の危険選択）の実践演習{len(rows)}問を分野別に掲載。四肢択一で、全問に解説つき。無料で解けます。"
    body = f"""<main class="q-static-main">
{crumb(depth, [("実践演習一覧", None)])}
{tabs("practice")}
<h1 class="q-h1">{esc(EXAM)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、日本アンダーライティング協会の過去問ではありません。</p>
{''.join(secs)}
</main>
"""
    write("q/practice/index.html", head(depth, title, desc, "q/practice/index.html", crumbs=[("実践演習一覧", None)]) + body + foot(depth))


def mock_path(r: dict) -> str:
    return f"q/mock/m{int(r['set'])}/q{int(r['no']):03d}/index.html"


def build_mock(mock: list[dict]) -> None:
    sets = sorted({int(r["set"]) for r in mock})
    for s in sets:
        rows = sorted([r for r in mock if int(r["set"]) == s], key=lambda r: int(r["no"]))
        label = MOCK_LABEL.format(n=s)
        for i, r in enumerate(rows):
            h1 = f"{EXAM} {label} 問{r['no']}（{FIELD_NAME[r['field']]}）"
            prev = (mock_path(rows[i - 1]), f"問{rows[i - 1]['no']}") if i > 0 else None
            nxt = (mock_path(rows[i + 1]), f"問{rows[i + 1]['no']}") if i + 1 < len(rows) else None
            write(mock_path(r), choice_page(
                r, path=mock_path(r), depth=4, mode="mock", mode_label="予想模試", anchor="past",
                list_href="q/mock/index.html", list_label="予想模試一覧", h1=h1, title=f"{h1}｜{BRAND}",
                desc=f"{EXAM}の{label} 問{r['no']}。{short(r['stem'], 70)} 選択肢と解説を掲載。",
                prev=prev, nxt=nxt, sims=[]))
    depth = 2
    secs = []
    for s in sets:
        rows = sorted([r for r in mock if int(r["set"]) == s], key=lambda r: int(r["no"]))
        lis = "".join(
            f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{mock_path(r)}"><span class="q-similar-text">問{r["no"]}　{esc(r["stem"])}</span></a></li>'
            for r in rows)
        secs.append(f'<section class="q-block"><h2 class="q-h2">{MOCK_LABEL.format(n=s)}（{len(rows)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
    title = f"{EXAM}の過去問形式の予想模試【無料・全問解説】｜{BRAND}"
    desc = (f"{EXAM}資格試験の過去問は公開されていないため、過去問形式（択一式）のオリジナル予想模試を用意しました。"
            "保険法・医学・財務・査定手法の全分野から出題し、全問に解説つきで無料で解けます。")
    body = f"""<main class="q-static-main">
{crumb(depth, [("予想模試一覧", None)])}
{tabs("mock")}
<h1 class="q-h1">{esc(EXAM)} 過去問形式の予想模試</h1>
<p>{esc(desc)}</p>
<p>過去問が公開されていない理由と、過去問の代わりにどう対策すればよいかは「<a href="{rel(depth)}kakomon/index.html">{esc(EXAM)}の過去問対策</a>」で解説しています。</p>
<p class="site-page-note">日本アンダーライティング協会は過去問を公開・販売していません。この予想模試は、本試験の過去問を再現したものではなく、編集部が作成したオリジナル問題です。学習アプリの「予想模試」から、時間を計って通しで解けます。</p>
{''.join(secs)}
</main>
"""
    write("q/mock/index.html", head(depth, title, desc, "q/mock/index.html", crumbs=[("予想模試一覧", None)]) + body + foot(depth))



# ---------------------------------------------------------------- 過去問対策ページ（「過去問」で検索する人向けの入口）
KAKOMON_FAQ = [
    ("アンダーライティング資格試験の過去問はどこで手に入りますか？",
     "日本アンダーライティング協会は、資格試験の過去問や問題集を公開しておらず、販売もしていないと公式FAQで案内しています。"
     "そのため、市販や公式の過去問で対策することはできません。協会発行のテキストと参考図書を学習の中心にし、"
     "問題演習には過去問形式の予想問題を使うのが現実的です。"),
    ("過去問がなくても合格できますか？",
     "出題は協会発行のテキストと参考図書から行われると公式に案内されているため、テキストの内容を理解することが合格の基本です。"
     "合格率や難易度は一般に公表されていないため、どの程度の学習で合格できるかはわかりません。"
     "知識の定着を確かめる手段として、一問一答や予想模試で繰り返し解くことをおすすめします。"),
    ("試験はどのような形式ですか？",
     "2022年度からCBT方式（会場のパソコンで受験する方式）で実施されています。CBTの申込サイトの案内では択一式100問・120分とされていますが、"
     "級や回によって変わる可能性があるため、受験前に協会の公式情報で確認してください。"),
    ("誰でも受験できますか？",
     "公式FAQによると、受験には協会の法人会員に所属しているか、個人会員であることが必要です。会員でない人も、申込締切までに入会と申込を済ませれば受験できます。"),
    ("このサイトの予想模試は本番と同じ問題ですか？",
     "いいえ。掲載している問題はすべて編集部が作成したオリジナル問題で、本番の過去問や協会テキストの内容を再現したものではありません。"
     "保険法などの法令、医学の学会基準、生命保険の一般的な仕組みなど、公開されている情報をもとに作成し、全問に解説を付けています。"),
]


def build_kakomon(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    n_i, n_p, n_m = len(ichi), len(prac), len(mock)
    title = f"{EXAM}の過去問は公開されている？過去問形式の予想問題で無料対策｜{BRAND}"
    desc = (f"{EXAM}資格試験（日本アンダーライティング協会）の過去問は公開・販売されていません。"
            f"過去問がない試験の勉強法と、過去問形式の予想模試{n_m}問・実践演習{n_p}問・一問一答{n_i}問（全問解説つき）を紹介します。")
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])

    # 分野ごとに1問ずつ例題（予想模試から）
    samples = []
    for fid in FIELD_ORDER:
        r = next((m for m in sorted(mock, key=lambda m: int(m["no"])) if m["field"] == fid), None)
        if not r:
            continue
        stmts, opts = choice_body(r)
        samples.append(f"""<section class="q-block">
<h3 class="q-h2">例題：{esc(FIELD_NAME[fid])}（予想模試 第{int(r['set'])}回 問{r['no']}）</h3>
<div class="q-stem"><p>{esc(r['stem'])}</p>{stmts}</div>
<ol class="q-opts">{opts}</ol>
<details class="q-answer-acc"><summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body"><p>正答は <strong>（{r['ans']}）</strong> です。</p><p>{nl2br(r['explanation'])}</p>
<p><a href="{p}{mock_path(r)}">この問題のページを開く</a></p></div></details>
</section>""")

    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in KAKOMON_FAQ)
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in KAKOMON_FAQ]}
    t = date.today()
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
<h1 class="q-h1">{esc(EXAM)}資格試験の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">結論：過去問は公開されていません</h2>
<p>日本アンダーライティング協会は、資格試験（初級・中級・上級）の<strong>過去問や問題集を公開しておらず、販売もしていません</strong>（協会の公式FAQより）。合格率も一般には公表されていません。</p>
<p>出題は協会発行のテキストと参考図書から行われるため、<strong>テキストの理解を学習の中心にし、問題演習で知識を定着させる</strong>のが基本の対策です。このサイトでは、過去問の代わりに使える<strong>過去問形式（択一式）の予想模試</strong>と、一問一答・実践演習を無料で公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past">予想模試を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="{p}q/mock/index.html">予想模試の問題一覧</a>
</div>
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">{esc(EXAM)}資格試験の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<style>.seo-info-table th{{white-space:nowrap;vertical-align:top;padding-right:.8em}}</style>
<p class="site-page-note">試験日程・受験料・出題範囲は変わることがあります。受験前に<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">日本アンダーライティング協会の公式サイト</a>で必ず確認してください。</p>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問がない試験の勉強法</h2>
<ol>
<li><strong>テキストを通読して全体像をつかむ</strong>：出題元は協会のテキストと参考図書です。まず全章に目を通し、医学・法律・財務・査定手法のどこに重点があるかを把握します。</li>
<li><strong>一問一答で用語と基準値を固める</strong>：血圧・血糖・脂質の基準値、保険法の期間（1か月・5年・3年）など、正誤を分ける細かい知識を1文ずつ確認します。→ <a href="{p}q/ichimon/index.html">一問一答（{n_i}問）</a></li>
<li><strong>実践演習で択一形式に慣れる</strong>：「正しいもの」「誤っているもの」「組合せ」の形式で、選択肢を見比べて判断する練習をします。→ <a href="{p}q/practice/index.html">実践演習（{n_p}問）</a></li>
<li><strong>予想模試で全分野を通して解く</strong>：分野をまたいで続けて解き、苦手な分野を見つけます。→ <a href="{p}q/mock/index.html">過去問形式の予想模試（{n_m}問）</a></li>
<li><strong>間違えた問題を解き直す</strong>：学習アプリの「復習」では、間違えた問題だけを解き直せます。記録はお使いのブラウザ内にのみ保存されます。</li>
</ol>
</section>

<section aria-labelledby="k-sample">
<h2 id="k-sample" class="q-h2">分野別の例題（過去問形式の予想模試より）</h2>
<p>このサイトで扱う6分野から1問ずつ紹介します。本番の過去問ではなく、編集部が作成したオリジナル問題です。</p>
{''.join(samples)}
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(EXAM)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">このサイトの問題について</h2>
<p>掲載している問題は、保険法・保険業法などの法令、日本高血圧学会・日本糖尿病学会などの診断基準、生命保険の一般的な仕組みをもとに編集部が作成したオリジナル問題です。協会テキストの内容を再現したものではなく、実際の引受基準は保険会社ごとに異なります。詳しくは<a href="{p}about.html">このサイトについて</a>をご覧ください。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld]) + body + foot(depth))

# ---------------------------------------------------------------- SPA データ
def build_data_js(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    rows = [{
        "id": r["id"], "field": r["field"], "statement": r["statement"],
        "correctAnswer": r["answer"] == "○", "exp": r["explanation"], "publicPath": ichi_path(r),
    } for r in sorted(ichi, key=lambda r: (FIELD_ORDER.index(r["field"]), r["id"]))]
    write("exam-site-data-ichimondou.js",
          "/* AUTO-GENERATED by tools/build.py — data/ichimon.csv を編集して再実行 */\n"
          f"window.ICHIMONDOU_ROWS = {json.dumps(rows, ensure_ascii=False, indent=2)};\n")

    pq = []
    for r in sorted(prac, key=lambda r: (FIELD_ORDER.index(r["field"]), int(r["no"]))):
        pq.append({"id": 900000 + int(r["no"]), "year": "orig", "num": int(r["no"]), "field": r["field"],
                   "text": stem_text(r), "opts": [r[f"opt{k}"] for k in "1234"], "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": prac_path(r)})
    write("exam-site-data-practice.js",
          "/* AUTO-GENERATED by tools/build.py — data/practice.csv を編集して再実行 */\n"
          f"const CSV_IMPORTED_PRACTICE_QUESTION_COUNT = {len(pq)};\n"
          f"const PRACTICE_QUESTIONS = {json.dumps({'1': pq, '2': [], '3': []}, ensure_ascii=False, indent=2)};\n")

    mq = []
    labels = {}
    for r in sorted(mock, key=lambda r: (int(r["set"]), int(r["no"]))):
        s = int(r["set"])
        labels[str(s)] = MOCK_LABEL.format(n=s)
        mq.append({"id": s * 1000 + int(r["no"]), "year": s, "num": int(r["no"]), "field": r["field"],
                   "text": stem_text(r), "opts": [r[f"opt{k}"] for k in "1234"], "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": mock_path(r)})
    write("exam-site-data-past.js",
          "// AUTO-GENERATED by tools/build.py — data/mock.csv を編集し再生成（予想模試は年度の代わりに回数で管理）\n"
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
    ("登録販売者対策サイト", "アンダーライティング対策サイト"),
    ("登録販売者対策のトップへ", "アンダーライティング対策のトップへ"),
    ("登録販売者試験", "アンダーライティング資格試験"),
    ("登録販売者", EXAM),
    ("#2E7D5B", ACCENT),
    ("#2e7d5b", ACCENT),
]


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
    title = f"{EXAM}過去問対策の無料問題集【予想模試・一問一答{n_ichi}問】｜{BRAND}"
    desc = (f"{EXAM}資格試験（日本アンダーライティング協会）の過去問対策に。過去問は公開されていないため、"
            f"過去問形式の予想模試{n_mock}問・実践演習{n_prac}問・一問一答{n_ichi}問を全問解説つきで無料公開。"
            "保険法・医学・財務・査定手法をスマホですぐ学習できます。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": "生命保険のアンダーライティング（危険選択）",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="アンダーライティング,過去問,予想問題,危険選択,生命保険,一問一答,日本アンダーライティング協会,資格試験">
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
    fl = "".join(f"<li>{esc(f['name'])}</li>" for f in FIELDS)
    return f"""    <noscript>
      <div style="max-width:860px;margin:40px auto;padding:0 20px;font-family:sans-serif;line-height:1.8">
        <h1>{esc(BRAND)}｜{esc(EXAM)} 無料学習プラットフォーム</h1>
        <p>生命保険のアンダーライティング（危険選択）を学ぶ無料の学習プラットフォームです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>主な機能</h2>
        <ul>
          <li><strong>一問一答</strong>：用語・基準値・法令を1文ずつ○×で確認する問題</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題（オリジナル問題）</li>
          <li><strong>予想模試</strong>：全分野から出題するオリジナルの模擬試験</li>
        </ul>
        <h2>対応分野</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="q/practice/index.html">実践演習一覧</a> ・ <a href="q/ichimon/index.html">一問一答一覧</a> ・ <a href="q/mock/index.html">予想模試一覧</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは予想模試として使う（協会は過去問を公開していないため）。
    # このサイト独自の文言（題名・説明・注意書き）を入れる前に置き換える。
    s = s.replace("過去問を年度別・分野別", "予想模試を回ごと・分野別").replace("過去問", "予想模試")
    seo, title = index_seo_head(n_ichi, n_prac, n_mock)
    s = replace_block(s, "<!--INDEX_SEO_HEAD-->", "<!--/INDEX_SEO_HEAD-->", seo)
    s = replace_block(s, "<!--INDEX_NOSCRIPT-->", "<!--/INDEX_NOSCRIPT-->", index_noscript())
    # 見出し（視覚的に隠した h1）
    s = re.sub(r'(<h1 id="doc-main-h1"[^>]*>)[^<]*(</h1>)', lambda m: m.group(1) + esc(title) + m.group(2), s)
    # 分野の既定値（SITE_CONFIG が無い場合の予備）
    fields_js = ",\n".join(
        f'      {{ id: "{f["id"]}", name: "{f["name"]}", aliases: {json.dumps(f["aliases"], ensure_ascii=False)}, legacyGlossaryCat: "{f["id"]}" }}'
        for f in FIELDS)
    s = re.sub(r'      \{ id: "ch1".*?legacyGlossaryCat: "ch5" \}', lambda m: fields_js, s, flags=re.S)
    # トップの版表示タグ
    s = re.sub(r'(<span class="exam-ready-tag"[^>]*>)手引き（令和8年4月一部改訂）対応(</span>)',
               lambda m: m.group(1) + "オリジナル問題・全問解説つき" + m.group(2), s)
    # トップ下部の注意書き
    s = re.sub(r"※ 掲載問題は、厚生労働省「試験問題の作成に関する手引き.*?</div>",
               lambda m: ("※ 掲載問題は、保険法などの法令・医学的な基準・生命保険の一般的な仕組みをもとに編集部が作成したオリジナル問題で、"
                          "日本アンダーライティング協会の過去問ではなく、協会テキストの内容を再現したものでもありません。"
                          f'試験日程・受験資格などは<a href="{OFFICIAL_URL}" target="_blank" rel="noopener" style="color:var(--text2);text-decoration:underline">日本アンダーライティング協会</a>の公式情報をご確認ください。\n      </div>'),
               s, count=1, flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "分野を選び、四肢択一（正しいもの・誤っているもの・組合せ）で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    s = s.replace("' + years + '年分掲載）'", "' + years + '回分掲載）'")
    s = s.replace("本番の出題傾向を押さえたい", "過去問形式で全分野を通して解きたい")
    s = s.replace("_pageSeo('予想模試演習', '{exam}の予想模試を回ごと・分野別に絞り込んで学習。'",
                  "_pageSeo('過去問形式の予想模試', '{exam}資格試験の過去問形式（択一式）のオリジナル予想模試を、回ごと・分野別に解けます。'")
    # トップから過去問対策ページへの導線
    s = s.replace("の公式情報をご確認ください。\n      </div>",
                  "の公式情報をご確認ください。"
                  f'過去問の公開状況と対策方法は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}の過去問対策</a>にまとめています。\n      </div>', 1)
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
        「<strong>{brand}</strong>」は、生命保険の<strong>アンダーライティング（危険選択）</strong>の学習を支援する無料のWebサイトです。一問一答・実践演習（四肢択一）・オリジナル予想模試をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-purpose">
        <h2 id="sec-purpose">目的</h2>
        <p>日本アンダーライティング協会の資格試験の受験者や、生命保険会社で引受査定に携わる人が、基礎知識を反復して確認できるようにすることを目的としています。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>一問一答</strong>：用語・基準値・法令の内容を1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題です（{n_prac}問）。</li>
          <li><strong>予想模試</strong>：全分野から出題するオリジナルの模擬試験です（{n_mock}問）。</li>
          <li><strong>問題ごとのページ</strong>：各問題に個別のURLがあり、解説をそのまま確認できます。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
        <p>収録分野：{fields}</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>過去問ではありません</strong>：日本アンダーライティング協会は資格試験の過去問・問題集を公開・販売していません。掲載している問題はすべて編集部が作成したオリジナル問題で、協会テキストの内容を再現したものでもありません。</li>
          <li><strong>根拠</strong>：保険法・保険業法などの法令、日本高血圧学会・日本糖尿病学会などの学会の診断基準、生命保険の一般的な仕組みなど、公開されている情報をもとに作成しています。問題文と解説の作成には生成AIを使っています。</li>
          <li><strong>監修</strong>：現時点では、アンダーライティングの有資格者・医師による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>引受基準について</strong>：実際の引受判断の基準は保険会社ごとに異なります。本サイトの解説は一般的な考え方を示したもので、特定の会社の基準ではありません。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、日本アンダーライティング協会とは関係ありません。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">試験日程・受験資格・受験料・出題範囲は、<a href="{official}" target="_blank" rel="noopener">日本アンダーライティング協会</a>の公式情報で必ずご確認ください。法令の改正や診断基準の改訂により、正しい内容が変わることがあります。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-domain">
        <h2 id="sec-domain">運営</h2>
        <p>本サイトは資格情報サイト「資格マスター」（<a href="https://shikaku-master.jp/">shikaku-master.jp</a>）の分野別サイトです。公式URLは <strong>{domain}</strong> です。</p>
      </section>

      <p class="site-page-note" style="margin-top:24px">最終更新：{today}</p>
    </main>"""


def build_static_pages(n_ichi: int, n_prac: int, n_mock: int) -> None:
    # about
    s = (BASE / "about.html").read_text(encoding="utf-8")
    i, j = s.find('    <main class="site-page-main">'), s.find("    </main>") + len("    </main>")
    t = date.today()
    s = s[:i] + ABOUT_MAIN.format(brand=BRAND, n_ichi=n_ichi, n_prac=n_prac, n_mock=n_mock,
                                  fields="・".join(f["name"] for f in FIELDS), official=OFFICIAL_URL,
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
    s = s.replace("公的・準公的な公式サイトへのリンク集", "公式サイト・法令へのリンク集")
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
    write("site-theme.css", theme)

    sw = (BASE / "sw.js").read_text(encoding="utf-8")
    sw = re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'uw-pwa-{TODAY}';", sw)
    write("sw.js", sw)

    man = json.loads((BASE / "manifest.webmanifest").read_text(encoding="utf-8"))
    man.update({"name": BRAND, "short_name": "UW対策マスター", "description": CFG["siteDescription"], "theme_color": ACCENT})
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
        if rp in ("index.html", "q/index.html"):
            continue
        urls.append(rp)
    def prio(u: str) -> str:
        if u == "":
            return "1.0"
        if u in ("kakomon/index.html", "q/mock/index.html"):
            return "0.9"
        if u.endswith("q/practice/index.html") or u.endswith("q/ichimon/index.html"):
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


LEFTOVER = ["登録販売", "手引き", "厚生労働", "都道府県", "医薬品", "tohan", "登販", "五肢"]


def check_leftovers() -> None:
    bad = []
    for p in DIST.rglob("*"):
        if p.suffix not in (".html", ".js", ".json", ".webmanifest", ".css", ".xml", ".txt"):
            continue
        text = p.read_text(encoding="utf-8")
        for w in LEFTOVER:
            n = text.count(w)
            if n:
                bad.append(f"{p.relative_to(DIST)}: 「{w}」{n}件")
    if bad:
        print("【要確認】登録販売者サイトの文言が残っています:")
        print("\n".join("  " + b for b in bad))


def main() -> None:
    global DIST
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="出力先（既定: subsites/underwriting/dist）")
    args = ap.parse_args()
    if args.out:
        DIST = Path(args.out).resolve()
    ichi, prac, mock = load()
    if DIST.exists():
        # 別のディレクトリを誤って消さないよう、このサイトの生成物があるときだけ作り直す
        if any(DIST.iterdir()) and not (DIST / "exam-site-data-ichimondou.js").exists():
            raise SystemExit(f"{DIST} はこのサイトの出力先ではないようです（中身があるため中止）")
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    n_ichi, n_prac, n_mock = build_data_js(ichi, prac, mock)
    build_ichimon(ichi, prac)
    build_practice(prac)
    build_mock(mock)
    build_kakomon(ichi, prac, mock)
    build_index(n_ichi, n_prac, n_mock)
    build_static_pages(n_ichi, n_prac, n_mock)
    build_sitemap()
    apply_base_path()
    check_root_paths()
    add_root_robots()
    check_leftovers()
    n_pages = len(list(DIST.rglob("*.html")))
    print(f"一問一答 {n_ichi}問 / 実践演習 {n_prac}問 / 予想模試 {n_mock}問 → {DIST}（HTML {n_pages}ページ）")


if __name__ == "__main__":
    main()
