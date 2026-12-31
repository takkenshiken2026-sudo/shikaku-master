#!/usr/bin/env python3
"""漢字対策マスター ビルド

アンダーライティング対策マスター（subsites/underwriting）と同じ土台（base/ = 登録販売者対策マスターの公開版）を使い、
data/*.csv と site.json から次を生成して dist/ に出力する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice/<級>/, kakomon/<級>/）と一覧ページ
- 過去問対策の入口（kakomon/）・級別の入口（kakomon/<級>/）・分野別の過去問ページ（kakomon/<級>/<分野>/）
- サイト名・分野・説明文の差し替え済みの index.html / about.html など
- sitemap.xml / manifest.webmanifest

資格マスター（shikaku-master.jp）の /kanken/ 配下に置く前提で、
サイト内の住所はすべて basePath（/kanken）から始まる形に書き換える。

級は site.json の grades で決める（id は 1〜10 は級の数字、準1級 15・準2級 25）。
今は3級だけを公開している。級を足すときは README の「級を足す手順」を参照。

使い方:
  python3 tools/build.py                      # dist/ に出力（確認用）
  python3 tools/build.py --out site/kanken    # 資格マスター本体の公開物に出力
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
BRAND = CFG["brandName"]
EXAM = CFG["examName"]            # 「漢検」
EXAM_FULL = CFG["examFullName"]   # 「日本漢字能力検定（漢検）」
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
# 商標の注記（全ページの末尾に入れる）
TM_NOTE = CFG["trademarkNote"]
# 協会サイトへのリンクを張るか（協会への事前連絡が済むまでは false。README 参照）
OFFICIAL_LINK = bool(CFG.get("officialLink", {}).get("enabled"))
OFFICIAL_URL = CFG.get("officialLink", {}).get("url", "")
# ブラウザの保存領域の名前の頭に付ける語（同じドメインの他の分野サイトと記録が混ざらないようにする）
STORAGE_PREFIX = CFG["storagePrefix"]

# 級（site.json の grades の順。最初の級を学習アプリの既定にする）
GRADES = CFG["grades"]
GRADE_IDS = [int(g["id"]) for g in GRADES]
GRADE_NAME = {int(g["id"]): g["name"] for g in GRADES}
# 題名・見出し用の級のまとめ（「5級〜2級」）
GRADE_RANGE = f"{GRADE_NAME[GRADE_IDS[0]]}〜{GRADE_NAME[GRADE_IDS[-1]]}"
GRADE_SLUG = {int(g["id"]): g["slug"] for g in GRADES}
GRADE_INFO = {int(g["id"]): g for g in GRADES}
# 学習アプリの既定の級（site.json の defaultGrade。なければ最初の級）。タブは grades の順に並ぶ
DEFAULT_GRADE = int(CFG.get("defaultGrade", GRADE_IDS[0]))
KAKO_LABEL = "過去問形式（{grade}）"
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "下の級の漢字や、よく使う語の問題",
              "標準": "その級の配当漢字の基本的な読み書きの問題",
              "応用": "まぎらわしい字・読み、意味の理解まで問う問題"}
# 選択肢の数（学習アプリは4択まで）
N_OPT = 4


def grade_fields(g: int) -> list[str]:
    return [f for f in FIELD_ORDER if FIELD_GRADE[f] == g]


def exam_g(g: int) -> str:
    """「漢検3級」のように書く。"""
    return f"{EXAM}{GRADE_NAME[g]}"


def grade_hub(g: int) -> str:
    return f"kakomon/{GRADE_SLUG[g]}/index.html"


def prac_index(g: int) -> str:
    return f"q/practice/{GRADE_SLUG[g]}/index.html"


def ichi_index(g: int) -> str:
    return f"q/ichimon/{GRADE_SLUG[g]}/index.html"


def anchor_g(base: str, g: int) -> str:
    """学習アプリの入口（#ichimondou・#orig・#past）に級を付けて、その級を選んだ状態で開く。"""
    return f"{base}-g{g}"


esc = html.escape


def org_ref() -> str:
    """協会名（リンクの設定が有効なときだけリンクにする）。"""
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
        nos = [(r.get("set") or str(FIELD_GRADE.get(r["field"], 0)), r["no"]) for r in rows]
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
                errs.append(f"{kind} {key} の field {r['field']} は級（set）と合いません")
            opts = [r[f"opt{k}"] for k in range(1, N_OPT + 1)]
            if any(not o for o in opts):
                errs.append(f"{kind} {key} の選択肢が空です")
            if len(set(opts)) != len(opts):
                errs.append(f"{kind} {key} の選択肢に同じものがあります")
            if not r["explanation"].startswith(f"正解は{r['ans']}です。"):
                errs.append(f"{kind} {key} の解説の正解番号が ans と一致しません")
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


# 本番の解答方法（2026年度第1回の公開問題で確認。分野ごと）
ANSWER_STYLE = {g: GRADE_INFO[g].get("answerStyle", {}) for g in GRADE_IDS}


def style_note(fid: str) -> str:
    """本番の答え方と、このサイトの出題形式の違い。"""
    g = FIELD_GRADE[fid]
    st = ANSWER_STYLE[g].get(FIELD_SLUG[fid], "")
    if st == "mark":
        return "本番でもこの分野はマークシート方式（選択式）です。ただし、本番の選択肢の数はこのサイトの4択と違うことがあります。"
    if st == "kigou":
        return ("本番では、この分野は選択肢の中から答えを選び、その記号を答案用紙に書いて答えます（マークシートではありません）。"
                "本番の選択肢の数は、このサイトの4択と違います。")
    if st == "mixed":
        return ("本番では、この分野は手で書いて答える問題（問1）と、マークシート方式で意味を選ぶ問題（問2）があります。"
                "このサイトでは書く問題も選択式に置き換えているため、本番と同じ形式ではありません。正解の字は紙に書いて覚えましょう。")
    return "本番では、この分野は答案用紙に手で書いて答えます。このサイトでは選択式に置き換えているため、本番と同じ形式ではありません。正解の字は紙に書いて覚えましょう。"


def kakomon_band(depth: int, field: str) -> str:
    """一問一答・実践演習のページから、分野別の過去問ページと過去問対策の入口へつなぐ。"""
    p = rel(depth)
    fname = FIELD_NAME[field]
    g = FIELD_GRADE[field]
    ex = exam_g(g)
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(ex)}の過去問対策</h2>
<p>公式の過去問題は協会が公開・販売しています。このサイトでは、本番の出題分野の並びに合わせた<strong>過去問形式のオリジナル問題</strong>を全問解説つきで無料公開しています。</p>
<ul>
<li><a href="{p}{field_path(field)}">{esc(ex)}の過去問（{esc(fname)}）</a></li>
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
    return f'<section class="q-block q-similar" aria-labelledby="q-similar-h"><h2 id="q-similar-h" class="q-h2">同じ分野の問題</h2><ul class="q-similar-list">{lis}</ul></section>'


def write(path: str, text: str) -> None:
    out = DIST / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")


# 題名に使う論点（CSV の key 列と分野から作る。例「「鋳造」の読み」）
TOPIC_FMT = {
    "yomi": "「{k}」の読み", "onkun": "「{k}」の読み（音読みと訓読み）", "doon-dokun": "「{k}」の漢字（同音・同訓異字）", "shikibetsu": "「{k}」に共通する漢字",
    "jukugo-kosei": "「{k}」の熟語の構成", "bushu": "「{k}」の部首", "taigigo-ruigigo": "{k}",
    "okurigana": "「{k}」の送り仮名", "yojijukugo": "四字熟語「{k}」", "gojiteisei": "誤字訂正「{k}」",
    "kakitori": "「{k}」の書き取り",
    "hitsujun-kakusu": "「{k}」の筆順・画数", "onkun-kumiawase": "「{k}」の音と訓", "jukugo-tsukuri": "熟語作り「{k}」",
}


def topic(r: dict) -> str:
    return TOPIC_FMT[FIELD_SLUG[r["field"]]].format(k=r["key"])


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
    for g in GRADE_IDS:
        rows = ichi_sorted([r for r in ichi if FIELD_GRADE[r["field"]] == g])
        if not rows:
            continue
        ex = exam_g(g)
        gname = GRADE_NAME[g]
        list_label = f"{gname}の一問一答一覧"
        for i, r in enumerate(rows):
            depth = 4
            fname = FIELD_NAME[r["field"]]
            title = f"{ex} 一問一答「{short(r['statement'], 30)}」（{fname}）｜{BRAND}"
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
        title = fit_title(f"{ex} 一問一答 {len(rows)}問", "分野別・解説つき・無料", BRAND)
        desc = (f"{ex}の過去問対策に使える一問一答{len(rows)}問を{n_f}分野に分けて掲載。"
                f"読み・書き取り・部首・送り仮名・四字熟語などを1文ずつ○×で確認できます。全問解説・根拠つき。")
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("ichimon", g)}
<h1 class="q-h1">{esc(ex)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、協会の過去問題ではありません。</p>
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
        title = fit_title(f"{ex} 実践演習 {len(rows)}問", "4択・分野別・解説つき・無料", BRAND)
        desc = fit_desc(f"{ex}の過去問対策に使える実践演習{len(rows)}問を分野別に掲載。"
                        f"本番の配点に近い配分（{mix}問）の4択問題で、全問に解説と根拠つき。",
                        f"{ex}の過去問対策に使える実践演習{len(rows)}問を分野別に掲載。"
                        "本番の配点に近い配分の4択問題で、全問に解説と根拠つき・無料。")
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("practice", g)}
<h1 class="q-h1">{esc(ex)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、協会の過去問題ではありません。</p>
<p class="site-page-note">読み・書き取り・送り仮名・四字熟語・対義語類義語・誤字訂正は、本番では手で書いて答えます。このサイトでは4択に置き換えているため、本番と同じ形式ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("orig", g)}">{esc(gname)}の実践演習を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


def kako_sorted(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (GRADE_IDS.index(int(r["set"])), int(r["no"])))


def kako_path(r: dict) -> str:
    return f"kakomon/{GRADE_SLUG[int(r['set'])]}/q{int(r['no']):03d}/index.html"


def field_path(fid: str) -> str:
    return f"kakomon/{GRADE_SLUG[FIELD_GRADE[fid]]}/{FIELD_SLUG[fid]}/index.html"


def kako_items(depth: int, rows: list[dict]) -> str:
    p = rel(depth)
    return "".join(
        f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{kako_path(r)}"><span class="q-similar-text">問{r["no"]}　{level_badge(r)}　{esc(topic(r))}</span></a></li>'
        for r in rows)


def kako_inline(depth: int, r: dict) -> str:
    """分野別ページに載せる問題（問題文・選択肢・正答と解説の開閉）。"""
    opts = choice_body(r)
    return f"""<section class="q-block">
<h3 class="q-h2">問{r['no']}　{level_badge(r)}　<a href="{rel(depth)}{kako_path(r)}">{esc(topic(r))}</a></h3>
<div class="q-stem"><p>{esc(r['stem'])}</p></div>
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
            path = kako_path(r)
            depth = path.count("/")
            h1 = f"{ex} {KAKO} 問{r['no']}（{fname}）"
            prev = (kako_path(rows[i - 1]), f"問{rows[i - 1]['no']}") if i > 0 else None
            nxt = (kako_path(rows[i + 1]), f"問{rows[i + 1]['no']}") if i + 1 < len(rows) else None
            sims = [(kako_path(m), f"問{m['no']}　{topic(m)}") for m in rows if m["field"] == fid and m is not r][:3]
            sims += [(prac_path(m), f"実践演習　{topic(m)}") for m in prac if m["field"] == fid][:2]
            crumbs = [("過去問対策", "kakomon/index.html"), (f"{GRADE_NAME[g]}の過去問", grade_hub(g)),
                      (f"{fname}の過去問", field_path(fid)), (f"問{r['no']}", None)]
            write(path, choice_page(
                r, path=path, depth=depth, mode="kakomon", mode_label=KAKO, anchor=anchor_g("past", g),
                list_href=grade_hub(g), list_label="過去問対策", h1=h1,
                title=f"{ex}の過去問形式 問{r['no']}：{topic(r)}（{fname}）｜{BRAND}",
                desc=f"{EXAM_FULL}{GRADE_NAME[g]}の過去問形式 問{r['no']}・{fname}。{short(r['stem'], 60)} 正答・解説・根拠つき。",
                prev=prev, nxt=nxt, sims=sims, crumbs=crumbs))


def field_points(fid: str) -> list[str]:
    """分野の要点。級ごとの要点（"<級のslug>/<分野のslug>"）があればそれを使う。"""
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
        title = fit_title(f"{ex}の過去問（{fname}）", "問題と解説・要点まとめ", BRAND)
        desc = fit_desc(f"{ex}の過去問（{fname}）の対策。"
                        f"本番の出題に合わせたオリジナル問題{len(rows)}問を正答・解説つきで掲載し、要点と本番の答え方もまとめています。",
                        f"{ex}の過去問（{fname}）の対策。オリジナル問題{len(rows)}問を正答・解説つきで掲載し、要点もまとめています。")
        points = "".join(f"<li>{esc(t)}</li>" for t in field_points(fid))
        others = "".join(f'<li><a href="{p}{field_path(o)}">{esc(ex)}の過去問（{esc(FIELD_NAME[o])}）</a></li>'
                         for o in grade_fields(g) if o != fid)
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", grade_hub(g)), (f"{fname}の過去問", None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問（{esc(fname)}）</h1>
<p>このページでは{esc(gname)}の「{esc(fname)}」の分野について、本番の出題に合わせて作った<strong>過去問形式の問題</strong>と、押さえておきたい要点をまとめています。問題は編集部が作成したオリジナル問題で、協会の過去問題ではありません。</p>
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
<h2 id="k-more" class="q-h2">この分野をさらに演習する</h2>
<ul>
<li><a href="{p}{prac_index(g)}#{FIELD_SLUG[fid]}">実践演習（{esc(fname)}・{n_p}問）</a></li>
<li><a href="{p}{ichi_index(g)}#{FIELD_SLUG[fid]}">一問一答（{esc(fname)}・{n_i}問）</a></li>
<li><a href="{p}index.html#{anchor_g('past', g)}">学習アプリで過去問形式の問題を続けて解く</a>（間違えた問題は「復習」で解き直せます）</li>
</ul>
</section>
<section class="q-block" aria-labelledby="k-oth">
<h2 id="k-oth" class="q-h2">{esc(gname)}のほかの分野の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策（全分野・公式の過去問の入手方法・勉強法）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 過去問対策の入口（「過去問」で検索する人向け）
def official_kakomon_html() -> str:
    """公式の過去問の入手方法（リンクの設定が無効なときは文字だけで案内する）。"""
    k = CFG["officialPastExams"]
    lis = "".join(f"<li><strong>{esc(t)}</strong>：{esc(d)}</li>" for t, d in k["items"])
    return f"""<p>{esc(k['lead'])}</p>
<ul>{lis}</ul>
<p class="site-page-note">{esc(k['note'])}最新の入手方法は{org_ref()}で確認してください。</p>"""


def grade_mix_table(g: int, mock: list[dict], prac: list[dict], ichi: list[dict], depth: int) -> str:
    p = rel(depth)
    info = GRADE_INFO[g]
    rows = "".join(
        f'<tr><th><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th>'
        f'<td>{esc(info["examMix"].get(FIELD_SLUG[f], "—"))}</td>'
        f'<td>{ {"mark": "マーク", "mixed": "記述・マーク", "kigou": "記号を書く"}.get(info.get("answerStyle", {}).get(FIELD_SLUG[f]), "記述")}</td>'
        f'<td>{sum(1 for r in mock if r["field"] == f)}問</td><td>{sum(1 for r in prac if r["field"] == f)}問</td>'
        f'<td>{sum(1 for r in ichi if r["field"] == f)}問</td></tr>' for f in grade_fields(g))
    return (f'<table class="kk-mix"><thead><tr><th>分野</th><th>本番の問題数・配点</th><th>本番の答え方</th><th>過去問<br>形式</th><th>実践<br>演習</th><th>一問<br>一答</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def faq_ld(faq: list[tuple[str, str]]) -> dict:
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """全級の入口（kakomon/）。"""
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    gs = [g for g in GRADE_IDS if any(int(r["set"]) == g for r in mock)]
    n_m = len(mock)
    title = fit_title(f"{EXAM} 過去問", f"{GRADE_RANGE}の過去問形式{n_m}問・公式の過去問の入手方法（無料）", BRAND)
    desc = (f"{EXAM}の過去問は、日本漢字能力検定協会が直近1回分を無料で公開し、問題集も販売しています。入手方法と、"
            f"{GRADE_RANGE}の過去問形式{n_m}問・実践演習{len(prac)}問・一問一答{len(ichi)}問（全問解説つき・無料）をまとめました。")
    grade_links = "".join(
        f'<li><a href="{p}{grade_hub(g)}">{esc(exam_g(g))}の過去問（過去問形式{sum(1 for r in mock if int(r["set"]) == g)}問・{len(grade_fields(g))}分野）</a>：'
        f'<a href="{p}{prac_index(g)}">実践演習{sum(1 for r in prac if prac_grade(r) == g)}問</a>・'
        f'<a href="{p}{ichi_index(g)}">一問一答{sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)}問</a>もあります。</li>'
        for g in gs)
    faq = CFG["kakomonFaq"]
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in faq)
    item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問（級別・年度別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name,
         "url": f"{ORIGIN}/{u}".replace("/index.html", "/")} for i, (name, u) in enumerate(
            [(f"{exam_g(g)}の過去問", grade_hub(g)) for g in gs] + [(f"{EXAM} {pg['label']}の過去問", year_path(pg)) for pg in PAST["pages"]])]}
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])
    grades_tbl = "".join(f"<tr><th>{esc(n)}</th><td>{esc(c)}</td><td>{esc(lv)}</td><td>{esc(ps)}</td></tr>"
                         for n, c, lv, ps in CFG["gradeTable"])
    t = date.today()
    first = gs[0]
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon", first)}
<h1 class="q-h1">{esc(EXAM)}の過去問対策（{esc(GRADE_RANGE)}）</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">結論：公式の過去問は協会から入手できます</h2>
{official_kakomon_html()}
<p>このサイトでは、公式の過去問とは別に、本番の出題分野の並びに合わせた<strong>過去問形式のオリジナル問題</strong>と、実践演習・一問一答を全問解説つきで無料公開しています。公式の過去問で本番の形式をつかみ、このサイトの問題で分野ごとの練習量を増やす使い方を想定しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}{grade_hub(first)}">{esc(exam_g(first))}の過去問形式を見る ▶</a>
</div>
</section>

<section class="q-block" aria-labelledby="k-grade">
<h2 id="k-grade" class="q-h2">級別の過去問対策</h2>
<p>現在は{'・'.join(GRADE_NAME[g] for g in gs)}に対応しています。各級の志願者数・合格率は、級ごとの過去問対策のページにまとめています。ほかの級は順次追加する予定です。</p>
<ul>{grade_links}</ul>
</section>

<section class="q-block" aria-labelledby="k-years" id="k-years-s">
<h2 id="k-years" class="q-h2">年度・回ごとの過去問（級別の合格率）</h2>
<p>協会が公表している級別の志願者数・合格率と、検定問題の公開状況を、年度・回ごとにまとめています。</p>
<ul>{year_list_html(depth)}</ul>
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">{esc(EXAM_FULL)}の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<h3 class="q-h2">級ごとの対象漢字数・程度・合格基準</h3>
<table class="kk-mix"><thead><tr><th>級</th><th>対象漢字数</th><th>程度</th><th>満点・合格の目安</th></tr></thead><tbody>{grades_tbl}</tbody></table>
<p class="site-page-note">{esc(CFG['gradeTableNote'])}検定日程・検定料などは変わることがあります。受検前に{org_ref()}で必ず確認してください。</p>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問の使い方と勉強法</h2>
<ol>{''.join(f'<li>{esc(s)}</li>' for s in CFG['studySteps'])}</ol>
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(EXAM)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">このサイトの問題について</h2>
<p>掲載している問題は、常用漢字表（平成22年内閣告示）・送り仮名の付け方（内閣告示）・学年別漢字配当表など公開されている資料と、国語辞典の一般的な語義をもとに編集部が作成したオリジナル問題です。協会の過去問題や問題集を転載・改変したものではありません。詳しくは<a href="{p}about.html">このサイトについて</a>をご覧ください。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld(faq), item_ld]) + with_related(body, depth) + foot(depth))


# ---------------------------------------------------------------- 年度・回ごとの過去問ページ（kakomon/2026-1/・kakomon/2025/）
PAST = json.loads((DATA / "past_exams.json").read_text(encoding="utf-8"))
ROUNDS = {r["label"]: r for r in PAST["rounds"]}
GRADE_BY_NAME = {GRADE_NAME[g]: g for g in GRADE_IDS}
ANSWER_LABEL = {"mark": "マークシート", "kigou": "記号を書く", "mixed": "書く問題とマークシートの問題"}


def year_path(pg: dict) -> str:
    return f"kakomon/{pg['slug']}/index.html"


def round_table(depth: int, r: dict) -> str:
    p = rel(depth)
    trs = []
    for name, ap, ex, ok, rate in r["rows"]:
        g = GRADE_BY_NAME.get(name)
        th = f'<a href="{p}{grade_hub(g)}">{esc(name)}</a>' if g else esc(name)
        trs.append(f"<tr><th>{th}</th><td>{esc(ap)}</td><td>{esc(ex)}</td><td>{esc(ok)}</td><td>{esc(rate)}</td></tr>")
    return (f'<table class="kk-mix"><thead><tr><th>級</th><th>志願者数</th><th>受検者数</th><th>合格者数</th><th>合格率</th></tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table>'
            f'<p class="site-page-note">確定日{esc(r["fixed"])}（{esc(r["published"])}公開）。級名にリンクがあるのは、このサイトが対応している級です。</p>')


def grade_rate(r: dict, g: int) -> str:
    for name, _ap, _ex, _ok, rate in r["rows"]:
        if name == GRADE_NAME[g]:
            return rate
    return ""


def build_year_pages(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    src = PAST["sources"]
    for pg in PAST["pages"]:
        path = year_path(pg)
        depth = path.count("/")
        p = rel(depth)
        rs = [ROUNDS[x] for x in pg["rounds"]]
        lab = pg["label"]
        gs = [g for g in GRADE_IDS if any(int(r["set"]) == g for r in mock)]
        title = f"{EXAM} {lab}の過去問｜級別の合格率と{'出題の構成' if pg['public'] else '過去問の入手方法'}｜{BRAND}"
        rate_txt = "・".join(f"{GRADE_NAME[g]}{grade_rate(rs[0], g)}" for g in (3, 25, 2) if g in GRADE_IDS)
        tail = "各級の出題分野と過去問形式の問題つき。" if pg["public"] else "過去問の入手方法と過去問形式の問題つき。"
        desc = fit_desc(f"{EXAM}の過去問（{lab}）と受検データ。全級の受検者数・合格率（{rs[0]['label']}は{rate_txt}など）を協会の公表データで確認。" + tail,
                        f"{EXAM}の過去問（{lab}）と受検データ。全級の受検者数・合格率を協会の公表データで確認。" + tail)
        crumbs = [("過去問対策", "kakomon/index.html"), (lab, None)]
        tables = "".join(f'<h3 class="q-h2">{esc(r["label"])}</h3>{round_table(depth, r)}' for r in rs) if len(rs) > 1 else round_table(depth, rs[0])
        if pg["public"]:
            prob = (f"<p>{esc(lab)}の検定問題と標準解答は、{org_ref()}の「問題例」のページで、1級から10級までの各級についてPDFで無料公開されています（{esc(PAST['checked'])}確認。公開されるのは直近1回分です）。</p>"
                    "<p class=\"site-page-note\">過去問題の著作権は協会にあり、使用は著作権法の範囲内に限られます（協会の注意書き）。このページには検定問題の本文や出題された語を載せていません。</p>")
            secs = []
            for g in gs:
                info = GRADE_INFO[g]
                marks = "・".join(f"{FIELD_NAME[f]}（{ANSWER_LABEL[info['answerStyle'][FIELD_SLUG[f]]]}）"
                                 for f in grade_fields(g) if info.get("answerStyle", {}).get(FIELD_SLUG[f]))
                ans = f"記号やマークで答える分野は{marks}で、ほかの分野は手で書いて答えます。" if marks else "すべての分野を答案用紙に手で書いて答えます。"
                secs.append(
                    f'<section class="q-block"><h3 class="q-h2">{esc(GRADE_NAME[g])}（合格率{esc(grade_rate(rs[0], g))}）</h3>'
                    f"<p><strong>出題の構成</strong>：{esc(info['examOrder'])}。</p><p>{esc(ans)}</p>"
                    f"{grade_mix_table(g, mock, prac, ichi, depth)}"
                    f'<p class="site-page-note">練習する：<a href="{p}{grade_hub(g)}">{esc(exam_g(g))}の過去問形式</a>・<a href="{p}{prac_index(g)}">実践演習</a>・<a href="{p}{ichi_index(g)}">一問一答</a></p></section>')
            topics = (f"<p>{esc(lab)}の検定問題（協会の公開PDF）で、このサイトが対応している級の出題分野・問題数・配点と答え方を確かめました。"
                      "準2級と2級では、この回は部首の問題が出ていません（協会の「各級の概要」では、部首も出題分野に入っています）。</p>" + "".join(secs))
            date_row = f"<p>{esc(lab)}の公開会場（紙で受検）の検定日は{esc(pg['date'])}でした（協会の検定日程）。</p>"
        else:
            prob = (f"<p>{esc(lab)}の検定問題は、協会の公式サイトでは無料公開されていません（無料のPDFは直近1回分だけで、{esc(PAST['checked'])}時点では2026年度第1回）。"
                    "過去の回の問題は、協会が発行する書籍『漢検 過去問題集』、公式オンラインストア限定の『過去問プリント』、コンビニのマルチコピー機で買える過去問で入手できます（協会の「問題例」のページの案内）。</p>")
            rows = "".join(f'<tr><th><a href="{p}{grade_hub(g)}">{esc(GRADE_NAME[g])}</a></th>'
                           + "".join(f"<td>{esc(grade_rate(r, g))}</td>" for r in rs) + "</tr>" for g in gs)
            topics = ("<p>問題の本文は無料公開されていないため、論点のまとめは載せていません。級ごとの合格率は次のとおりです。</p>"
                      f'<table class="kk-mix"><thead><tr><th>級</th>{"".join(f"<th>{esc(r["label"][-3:])}</th>" for r in rs)}</tr></thead><tbody>{rows}</tbody></table>'
                      "<p>出題分野と問題数は、無料公開されている2026年度第1回の検定問題で確かめ、各級の過去問対策のページにまとめています。</p>")
            date_row = ""
        others = "".join(f'<li><a href="{p}{year_path(o)}">{esc(EXAM)} {esc(o["label"])}の過去問</a></li>' for o in PAST["pages"] if o is not pg)
        srcs = "".join(f"<li>{esc(src[k][0])}</li>" for k in ("data", "sample", "schedule", "overview"))
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", gs[0])}
<h1 class="q-h1">{esc(EXAM)} {esc(lab)}の過去問</h1>
<section class="q-block" aria-labelledby="y-res">
<h2 id="y-res" class="q-h2">級別の志願者数・合格率（協会の公表データ）</h2>
{date_row}
{tables}
<p>合格の目安は、2級が200点満点の80％程度、準2級〜5級が200点満点の70％程度です（協会の「各級の概要」）。</p>
</section>
<section class="q-block" aria-labelledby="y-prob">
<h2 id="y-prob" class="q-h2">検定問題の公開状況</h2>
{prob}
</section>
<section aria-labelledby="y-pt">
<h2 id="y-pt" class="q-h2">{'出題の構成' if pg['public'] else '級ごとの合格率の推移'}</h2>
{topics}
</section>
<section class="q-block" aria-labelledby="y-src">
<h2 id="y-src" class="q-h2">確かめた資料（{esc(PAST['checked'])}確認）</h2>
<ul>{srcs}</ul>
<p class="site-page-note">協会サイトへのリンクには事前の連絡が必要なため、資料名だけを書いています。</p>
</section>
<section class="q-block">
<h2 class="q-h2">ほかの年度・回の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（入手方法・勉強法）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


def year_list_html(depth: int) -> str:
    p = rel(depth)
    return "".join(f'<li><a href="{p}{year_path(pg)}">{esc(EXAM)} {esc(pg["label"])}の過去問</a>'
                   f'（{"検定問題を無料公開・出題の構成" if pg["public"] else "級別の合格率・過去問の入手方法"}）</li>' for pg in PAST["pages"])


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
        fids = grade_fields(g)
        n_p = sum(1 for r in prac if prac_grade(r) == g)
        n_i = sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g)
        title = fit_title(f"{ex} 過去問", f"過去問形式{n}問・公式の過去問の入手方法（無料・解説つき）", BRAND)
        desc = fit_desc(f"{ex}の過去問対策（{info['level']}・対象漢字{info['kanjiCount']}）。"
                        f"本番1回分と同じ分野・問題数の過去問形式{n}問を全問解説つきで無料公開。"
                        f"実践演習{n_p}問・一問一答{n_i}問と、公式の過去問の入手方法も紹介します。",
                        f"{ex}の過去問対策。本番1回分と同じ分野・問題数の過去問形式{n}問を全問解説つきで無料公開。"
                        f"実践演習{n_p}問・一問一答{n_i}問と、公式の過去問の入手方法も紹介します。")
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", None)]
        field_links = "".join(f'<li><a href="{p}{field_path(f)}">{esc(ex)}の過去問（{esc(FIELD_NAME[f])}）</a></li>' for f in fids)
        secs = []
        for f in fids:
            items = [r for r in rows if r["field"] == f]
            secs.append(f"""<section class="q-block" id="{FIELD_SLUG[f]}">
<h3 class="q-h2"><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}の過去問（{len(items)}問）</a></h3>
<ul class="q-similar-list">{kako_items(depth, items)}</ul>
</section>""")
        faq = [(q.replace("{grade}", gname), a.replace("{grade}", gname)) for q, a in info["faq"]]
        faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in faq)
        item_ld = {"@type": "ItemList", "name": f"{ex}の過去問（分野別）", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": f"{ex}の過去問（{FIELD_NAME[f]}）",
             "url": f"{ORIGIN}/{field_path(f)}".replace("/index.html", "/")} for i, f in enumerate(fids)]}
        study = "".join(f"<li>{esc(t)}</li>" for t in info["study"])
        facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in info["facts"])
        t = date.today()
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="g-ans">
<h2 id="g-ans" class="q-h2">{esc(gname)}の過去問の入手方法とこのページの問題</h2>
{official_kakomon_html()}
<p>このページでは、{esc(gname)}の本番1回分と同じ分野・問題数の並び（{esc(info['examOrder'])}）で作った<strong>過去問形式のオリジナル問題{n}問</strong>を、全問解説・根拠つきで無料公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#{anchor_g('past', g)}">{esc(gname)}の過去問形式を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#g-list">問題の一覧を見る</a>
</div>
<p class="site-page-note">本番では、読み・書き取りなど多くの分野を手で書いて答えます。このサイトでは全問を4択（一問一答は○×）に置き換えているため、本番と同じ形式ではありません。答え方の違いは下の表を見てください。</p>
</section>

<section class="q-block" aria-labelledby="g-exam">
<h2 id="g-exam" class="q-h2">{esc(gname)}の試験の概要</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
</section>

<section class="q-block" aria-labelledby="g-mix">
<h2 id="g-mix" class="q-h2">{esc(gname)}の出題分野と問題数</h2>
<p>{esc(info['mixNote'])}</p>
{grade_mix_table(g, mock, prac, ichi, depth)}
<p class="site-page-note">分野と問題数は、協会が公開している2026年度第1回の検定問題で確認したものです。協会は「毎回すべての分野から出題されるとは限らない」としており、回によって変わることがあります。</p>
</section>

<section class="q-block" aria-labelledby="g-field">
<h2 id="g-field" class="q-h2">{esc(gname)}の分野別の過去問（要点まとめつき）</h2>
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
<h2 id="g-faq" class="q-h2">{esc(ex)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<p><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（全級の案内・試験の概要）</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[faq_ld(faq), item_ld]) + body + foot(depth))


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
        # id は級ごとに分ける（級を足しても番号がぶつからないように）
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
        s = int(r["set"])
        labels[str(s)] = KAKO_LABEL.format(grade=GRADE_NAME[s])
        mq.append({"id": s * 1000 + int(r["no"]), "year": s, "num": int(r["no"]), "field": r["field"],
                   "text": r["stem"], "opts": [r[f"opt{k}"] for k in range(1, N_OPT + 1)], "ans": int(r["ans"]) - 1,
                   "exp": r["explanation"], "publicPath": kako_path(r)})
    write("exam-site-data-past.js",
          "// AUTO-GENERATED by tools/build.py — data/kakomon.csv を編集し再生成（過去問形式の問題。年度の代わりに級で管理）\n"
          f"const CSV_IMPORTED_PAST_YEAR_COUNT = {len(labels)};\n"
          f"const CSV_IMPORTED_YEAR_LABELS = {json.dumps(labels, ensure_ascii=False)};\n"
          'const CSV_IMPORTED_PRACTICE_POOL_YEARS = ["orig"];\n'
          f"const CSV_IMPORTED_QUESTIONS = {json.dumps(mq, ensure_ascii=False, indent=2)};\n\n"
          "if (typeof applyCsvImportedQuestions === 'function') {\n  applyCsvImportedQuestions();\n}\n")

    # 学習画面の分野の選択肢には級名を付ける（級が2つ以上になったときに見分けられるように）
    cfg = {k: v for k, v in CFG.items() if k not in ("seoAbout", "kakomonFaq", "fieldPoints", "grades", "officialPastExams",
                                                    "gradeTable", "studySteps", "officialLink")}
    cfg["fields"] = [dict(f, name=f"【{GRADE_NAME[FIELD_GRADE[f['id']]]}】{f['name']}" if len(GRADE_IDS) > 1 else f["name"])
                     for f in FIELDS]
    cfg["externalLinks"] = external_links()
    write("site-config.js", f"window.SITE_CONFIG = {json.dumps(cfg, ensure_ascii=False, indent=2)};\n")
    return len(rows), len(pq), len(mq)


def external_links() -> list[dict]:
    """関連リンク（協会サイトはリンクの設定が有効なときだけ載せる）。"""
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

# 学習アプリ（base/index.html）の級・保存名の決め打ちを、このサイトの設定に合わせて書き換える
def app_replacements() -> list[tuple[str, str, str]]:
    labels = json.dumps({str(g): GRADE_NAME[g] for g in GRADE_IDS}, ensure_ascii=False)
    d = DEFAULT_GRADE
    return [
        ("var GRADE_LABEL={1:'初級',2:'中級',3:'上級'};", f"var GRADE_LABEL={labels};var GRADE_ORDER={json.dumps(GRADE_IDS)};", "級の名前と並び順"),
        ("function studyGrades(){return [...new Set(FIELDS.map(f=>f.grade||1))].sort((a,b)=>a-b);}",
         "function studyGrades(){return [...new Set(FIELDS.map(f=>f.grade||1))].sort((a,b)=>GRADE_ORDER.indexOf(a)-GRADE_ORDER.indexOf(b));}", "級のタブの並び順"),
        ("const allYears=getPastOnlyYearsSorted().slice().sort((a,b)=>a-b);",
         "const allYears=getPastOnlyYearsSorted().slice().sort((a,b)=>GRADE_ORDER.indexOf(a)-GRADE_ORDER.indexOf(b));", "過去問形式の級の並び順"),
        ("allYears.slice().sort((a,b)=>a-b).map(y=>", "allYears.slice().sort((a,b)=>GRADE_ORDER.indexOf(a)-GRADE_ORDER.indexOf(b)).map(y=>", "過去問形式の級のタブの並び順"),
        ("var v=Number(_getItem('uw_study_grade'));return (v>=1&&v<=3)?v:1;",
         f"var v=Number(_getItem('{STORAGE_PREFIX}study_grade'));return GRADE_LABEL[v]?v:{d};", "選んだ級の読み出し"),
        ("_setItem('uw_study_grade'", f"_setItem('{STORAGE_PREFIX}study_grade'", "選んだ級の保存"),
        ("/^#(?:past|orig|ichimondou)-g(\\d)$/", "/^#(?:past|orig|ichimondou)-g(\\d+)$/", "級の指定（#past-g3 など）"),
        ("if (/^#past-g\\d$/.test(hash))", "if (/^#past-g\\d+$/.test(hash))", "過去問形式の入口"),
        ("if (/^#orig-g\\d$/.test(hash))", "if (/^#orig-g\\d+$/.test(hash))", "実践演習の入口"),
        ("if (/^#ichimondou-g\\d$/.test(hash))", "if (/^#ichimondou-g\\d+$/.test(hash))", "一問一答の入口"),
        ("(f.grade||1)", f"(f.grade||{d})", "分野の級の既定値"),
        ("FIELDS.filter(f=>!(f.grade>1)||", f"FIELDS.filter(f=>!(f.grade&&f.grade!=={d})||", "成績表の分野"),
        (".replace(/^【.級】/,'')", ".replace(/^【[^】]*】/,'')", "分野名の級名を省く"),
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
    gs = "・".join(GRADE_NAME[g] for g in GRADE_IDS)
    title = fit_title(f"{EXAM} 過去問", f"{GRADE_RANGE}の過去問形式・実践演習・一問一答（無料）", BRAND)
    desc = fit_desc(f"{EXAM}の過去問対策サイト。{gs}の出題分野に合わせた過去問形式{n_mock}問・実践演習{n_prac}問・一問一答{n_ichi}問を"
                    "全問解説・根拠つきで無料公開。読み・書き取り・部首・四字熟語などをスマホで練習できます。",
                    f"{EXAM}の過去問対策サイト。{GRADE_RANGE}の過去問形式{n_mock}問・実践演習{n_prac}問・一問一答{n_ichi}問を"
                    "全問解説・根拠つきで無料公開。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": "常用漢字の読み書き（日本漢字能力検定の対策）",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="漢検,漢字検定,日本漢字能力検定,{gs},過去問,過去問形式,一問一答,読み,書き取り,四字熟語">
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
        <h2>対応している級</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは「過去問形式」の問題として使う（このサイトの問題は協会の過去問題ではないため）。
    s = s.replace("（過去問）ではありません", "\0KEEP\0")
    s = s.replace("_pageSeo('過去問演習', '{exam}の過去問を年度別・分野別に絞り込んで学習。'",
                  "_pageSeo('過去問形式の問題', '{exam}の過去問形式の問題を、級・分野別に絞り込んで解けます。'")
    s = s.replace("過去問を年度別・分野別", "過去問形式の問題を級・分野別")
    s = s.replace("過去問を味方につけましょう", "過去問形式の問題で力試ししましょう")
    s = s.replace("過去問を解く", "過去問形式の問題を解く")
    s = re.sub(r"過去問(?!形式)", "過去問形式", s)
    s = s.replace("\0KEEP\0", "（過去問）ではありません")
    seo, title = index_seo_head(n_ichi, n_prac, n_mock)
    s = replace_block(s, "<!--INDEX_SEO_HEAD-->", "<!--/INDEX_SEO_HEAD-->", seo)
    s = replace_block(s, "<!--INDEX_NOSCRIPT-->", "<!--/INDEX_NOSCRIPT-->", index_noscript())
    s = top_h1_fix(s, f"{EXAM}の過去問対策（{GRADE_RANGE}）")
    # 分野の既定値（SITE_CONFIG が無い場合の予備）
    fields_js = ",\n".join(
        f'      {{ id: "{f["id"]}", name: "{f["name"]}", aliases: {json.dumps(f["aliases"], ensure_ascii=False)}, legacyGlossaryCat: "{f["id"]}", grade: {f["grade"]} }}'
        for f in FIELDS)
    s = re.sub(r'      \{ id: "ch1".*?legacyGlossaryCat: "ch5" \}', lambda m: fields_js, s, flags=re.S)
    s = re.sub(r'(<span class="exam-ready-tag"[^>]*>)手引き（令和8年4月一部改訂）対応(</span>)',
               lambda m: m.group(1) + esc(EDITION_LABEL) + m.group(2), s)
    s = re.sub(r"※ 掲載問題は、厚生労働省「試験問題の作成に関する手引き.*?</div>",
               lambda m: ("※ 掲載問題は、常用漢字表（平成22年内閣告示）などの公開資料をもとに編集部が作成したオリジナル問題で、"
                          "協会の過去問題ではありません。本番では読み・書き取りなどを手で書いて答えますが、このサイトでは選択式で出題しています。"
                          f"検定日程・検定料などは{org_ref()}をご確認ください。"
                          f'過去問の入手方法と対策は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}の過去問対策</a>にまとめています。\n      </div>'),
               s, count=1, flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "分野を選び、4択で演習できます（本番で手書きの分野も選択式にしています）。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    for old, new, label in app_replacements():
        s = must_sub(s, old, new, label)
    # 過去問形式の画面でも、級のタブを出題数より上（画面の先頭）に置く（一問一答・実践演習は土台の時点で先頭にある）
    m = re.search(r'\n      <div id="grade-chips-wrap".*?</div>\n      </div>\n', s, flags=re.S)
    anchor = '<div class="page-sub">分野を選んで学習スタート</div>\n'
    if not m or s.count(anchor) != 1:
        raise SystemExit("過去問形式の級のタブを移す位置が見つかりません")
    s = s.replace(m.group(0), "\n", 1).replace(anchor, anchor + m.group(0).lstrip("\n"), 1)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'本番と同じ分野の並びで解きたい（{n_mock}問掲載）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "本番と同じ分野の並びで解きたい")
    s = s.replace("択一式で全分野を解きたい", "本番と同じ分野の並びで解きたい")  # 級のタブを選んだときの表示
    # 土台に残る、有料商品を設定したときだけ表示する案内欄（window.__paidPromo）の既定文言。無料サイトでは「予想模試」の語を使わない
    # （無料サイトでは「予想模試」の語を使わない。選択式なので「本番と同じ形式」とは書かない）
    s = s.replace("有料の予想模試", "有料の模擬問題")
    s = s.replace("予想模試", "有料の模擬問題")
    s = s.replace("本番と同じ形式（4択", "本番の分野の並び（4択")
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
        「<strong>{brand}</strong>」は、{exam_full}の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習（4択）・一問一答（○×）をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>過去問形式</strong>：本番1回分と同じ分野・問題数の並びで作ったオリジナル問題です（{grades}・計{n_mock}問）。分野別の要点まとめつき。</li>
          <li><strong>実践演習</strong>：本番の配点に近い配分の4択問題です（{n_prac}問）。</li>
          <li><strong>一問一答</strong>：読み・書き取り・部首・送り仮名などを1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-format">
        <h2 id="sec-format">本番の形式との違い</h2>
        <p>本番の{exam}では、読み・書き取り・送り仮名・四字熟語・対義語類義語・誤字訂正などを答案用紙に手で書いて答えます（2026年度第1回の検定問題では、3級・4級の同音同訓異字・漢字識別・熟語の構成・部首と、準2級・2級の熟語の構成・四字熟語の意味の問題がマークシート方式）。このサイトでは、すべての問題を4択（一問一答は○×）で出題しているため、本番と同じ形式ではありません。とめ・はね・はらいまで正しく書けるよう、正解の字は紙に書いて練習してください。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>協会の過去問題ではありません</strong>：協会は過去問題を公開・販売していますが、その著作権は協会にあるため、このサイトでは転載・改変していません。掲載している問題はすべて編集部が作成したオリジナル問題です。</li>
          <li><strong>根拠</strong>：漢字の読みと字体は常用漢字表（平成22年内閣告示）、送り仮名は「送り仮名の付け方」（内閣告示）、級ごとの漢字の範囲は協会が公開している級別漢字表と学年別漢字配当表をもとにしています。部首・四字熟語・対義語・類義語は公的な基準がないため、漢和辞典・国語辞典の一般的な扱いに従い、辞書によって扱いが分かれるものは出題していません。全問に根拠を表示しています。問題文と解説の作成には生成AIを使い、上の資料と自動で照合しています。</li>
          <li><strong>監修</strong>：現時点では、専門家による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、{org}とは関係ありません。協会のロゴは使用していません。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">検定日程・検定料・出題内容・採点基準は、{org_ref}で必ずご確認ください。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-tm">
        <h2 id="sec-tm">商標について</h2>
        <p>{tm}</p>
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
                                  grades="・".join(GRADE_NAME[g] for g in GRADE_IDS), org=esc(ORG), org_ref=org_ref(), tm=esc(TM_NOTE),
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
        links = (f'          <li>{esc(ORG)}（公式サイト）\n            … 検定日程・検定料・申込方法・公式の過去問題の案内などの公式情報です。'
                 "「日本漢字能力検定協会」で検索してご確認ください。</li>\n") + links
    s = re.sub(r'(<ul[^>]*>)\s*<li>\s*<a href="https://www\.mhlw\.go\.jp.*?</ul>',
               lambda m: m.group(1) + "\n" + links + "\n        </ul>", s, count=1, flags=re.S)
    s = s.replace("試験・資格（公式・準公式）", "試験の公式情報・公的な資料")
    s = s.replace("公的・準公的な公式サイトへのリンク集", "公式情報と公的な資料へのリンク集")
    s = s.replace("試験制度・登録・法令の", "検定の日程・出題内容・採点基準の")
    s = s.replace("試験主催者・国の機関とは関係ありません", f"{ORG}・国の機関とは関係ありません")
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
    # 同じドメインの他の分野サイトの控えを消さないよう、このサイトの控えだけを入れ替える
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
    """リンクの設定が無効なときに、協会サイトへのリンクが残っていないか確認する（あればエラー）。"""
    if OFFICIAL_LINK:
        return
    bad = []
    for p in DIST.rglob("*"):
        if p.suffix not in (".html", ".js"):
            continue
        if "kanken.or.jp" in p.read_text(encoding="utf-8"):
            bad.append(str(p.relative_to(DIST)))
    if bad:
        raise SystemExit("協会サイトへのリンク（kanken.or.jp）が残っています（officialLink が無効）:\n" + "\n".join(bad[:20]))


def check_brand_name() -> None:
    """サイト名に商標を含めない（旧サイト名「漢検対策マスター」・「予想模試」の語が残っていればエラー）。"""
    bad = []
    for p in DIST.rglob("*"):
        if p.suffix not in (".html", ".js", ".json", ".webmanifest", ".xml"):
            continue
        t = p.read_text(encoding="utf-8")
        for w in ("漢検対策マスター", "予想模試"):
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


LEFTOVER = ["本番と同じ形式（", "('promoABVariant'", "('exam_site_shell", "登録販売", "手引き", "厚生労働", "都道府県", "医薬品", "tohan", "登販", "五肢", "予想模試", "過去問形式形式",
            "アンダーライティング", "uw_", "初級", "中級", "上級"]


def check_duplicates(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    """同じ語・同じ正解の問題が、同じ分野の中で重ならないか警告する。"""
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
    """正解の選択肢だけが目立って長い問題（正解が最長で、2番目の1.3倍を超える）の割合を、分野ごとに15％以下にする。"""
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
    ap.add_argument("--out", help="出力先（既定: subsites/kanken/dist）")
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
    build_year_pages(ichi, prac, mock)
    build_kakomon_grade_hubs(mock, prac, ichi)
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
    check_duplicates(ichi, prac, mock)
    # 検査がすべて済んでから、トップの大きな CSS・JS を外部ファイルに出す（表示速度の改善）
    externalize_index(DIST)
    n_pages = len(list(DIST.rglob("*.html")))
    print(f"一問一答 {n_ichi}問 / 実践演習 {n_prac}問 / 過去問形式 {n_mock}問 → {DIST}（HTML {n_pages}ページ）")


if __name__ == "__main__":
    main()
