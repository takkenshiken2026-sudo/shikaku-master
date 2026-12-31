#!/usr/bin/env python3
"""アンダーライティング対策マスター ビルド

登録販売者対策マスター（tohan.shikaku-master.jp）の公開版を土台（base/）にし、
data/*.csv と site.json から次を生成して dist/ に出力する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice, kakomon）と一覧ページ
- 過去問対策の入口（kakomon/）と分野別の過去問ページ（kakomon/<分野>/）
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
# 過去問形式の set 列は級（1=初級）。学習画面の「年度」の代わりに表示する
GRADE_NAME = {1: "初級", 2: "中級", 3: "上級"}
GRADES_JP = "・".join(GRADE_NAME.values())
KAKO_LABEL = "過去問形式（{grade}）"
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "用語・基準値・条文を1つ知っていれば解ける問題",
              "標準": "複数の知識を組み合わせて判断する問題",
              "応用": "事例を読んで判断する問題・計算問題"}
# 分野別の過去問ページの住所（/kakomon/<slug>/）
FIELD_SLUG = {f["id"]: f["slug"] for f in FIELDS}
# 以前の分野別ページの住所 → 新しい住所（転送用）
OLD_FIELD_SLUG = {"igaku-junkanki": "junkanki", "igaku-shokaki-gan": "shokaki"}
# 級（1=初級, 2=中級, 3=上級）。どの級も一問一答・実践演習・過去問形式を持つ
FIELD_GRADE = {f["id"]: int(f.get("grade", 1)) for f in FIELDS}
GRADE_DIR = {1: "kakomon/", 2: "kakomon/chukyu/", 3: "kakomon/jokyu/"}
G1 = [f for f in FIELD_ORDER if FIELD_GRADE[f] == 1]
MEDICAL = [f for f in G1 if f <= "c09"]


def grade_fields(g: int) -> list[str]:
    return [f for f in FIELD_ORDER if FIELD_GRADE[f] == g]


def exam_g(g: int) -> str:
    """初級のページは従来どおり「アンダーライティング」、中級・上級は「アンダーライティング中級」などと書く。"""
    return EXAM if g == 1 else f"{EXAM}{GRADE_NAME[g]}"


def grade_hub(g: int) -> str:
    return GRADE_DIR[g] + "index.html"


# 実践演習・一問一答の一覧も級ごとに分ける（初級は従来の住所のまま）
PRAC_DIR = {1: "q/practice/", 2: "q/practice/chukyu/", 3: "q/practice/jokyu/"}
ICHI_DIR = {1: "q/ichimon/", 2: "q/ichimon/chukyu/", 3: "q/ichimon/jokyu/"}


def prac_index(g: int) -> str:
    return PRAC_DIR[g] + "index.html"


def ichi_index(g: int) -> str:
    return ICHI_DIR[g] + "index.html"


def no_grade(no: str) -> int:
    """実践演習の番号から級を求める（初級 1〜199、中級 201〜299、上級 301〜399）。"""
    n = int(no)
    return n // 100 if n >= 200 else 1


def prac_num(r: dict) -> int:
    """画面に出す実践演習の番号（中級・上級は級の中での番号）。"""
    g = no_grade(r["no"])
    return int(r["no"]) - (100 * g if g > 1 else 0)


def anchor_g(base: str, g: int) -> str:
    """学習アプリの入口（#ichimondou・#orig・#past）。中級・上級は -g2・-g3 を付けて級を選んだ状態で開く。"""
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
    if errs:
        raise SystemExit("\n".join(errs))
    return ichi, prac, mock


LONG_ANS_MIN = 15      # 最長の選択肢がこの字数未満の問題は対象外（短い語句の選択肢は長さの差が意味を持たない）
LONG_ANS_RATIO = 1.3   # 正解が最長で、2番目の長さのこの倍を超えると「正解だけが明らかに長い」
LONG_ANS_LIMIT = 0.15  # 全体・各級で、該当する問題の割合の上限
ANS_SHARE_MIN = 0.15   # 各級で、正解の番号1〜4がそれぞれ占める割合の下限


def long_answer(r: dict) -> bool:
    """正解の選択肢だけが明らかに長い（長さだけで正解が推測できる）問題か。"""
    lens = [len(r[f"opt{k}"]) for k in "1234"]
    a = int(r["ans"]) - 1
    if max(lens) < LONG_ANS_MIN:
        return False
    others = lens[:a] + lens[a + 1:]
    return lens[a] > LONG_ANS_RATIO * max(others)


def check_choices(prac: list[dict], mock: list[dict]) -> None:
    """選択肢の作り方を検査する。次のどれかに当たるとビルドを止める。
    - 正解だけが明らかに長い問題の割合が、全体・各級のどれかで LONG_ANS_LIMIT を超える
    - 正解の番号が偏っている（級ごとに、1〜4のどれかの割合が ANS_SHARE_MIN 未満）
    """
    errs, notes = [], []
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
                notes.append(f"{kind}（{gname}）{len(hits)}問")
            if gname == "全体":
                continue
            for k in "1234":
                share = sum(r["ans"] == k for r in rs) / len(rs)
                if share < ANS_SHARE_MIN:
                    errs.append(f"{kind}（{gname}）：正解が{k}の問題の割合が{share:.0%}で、{ANS_SHARE_MIN:.0%}未満です")
    if errs:
        raise SystemExit("選択肢の検査で問題が見つかりました:\n" + "\n".join("  " + e for e in errs))
    if notes:
        print("【参考】正解だけが明らかに長い問題（上限以内）: " + "、".join(notes))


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
    hub = f'<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策（{GRADE_NAME[g]}の過去問形式の問題・勉強法）</a></li>' if g > 1 else ""
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(ex)}の過去問対策</h2>
<p>日本アンダーライティング協会は過去問を公開していません。このサイトでは、択一式の<strong>過去問形式の問題</strong>を全問解説つきで無料公開しています。</p>
<ul>
<li><a href="{p}{field_path(field)}">{esc(ex)}の過去問（{esc(fname)}）</a></li>
{hub}<li><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（過去問形式の問題・勉強法）</a></li>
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
TOPIC_OVERRIDE = {
    "生命保険の保険料計算の基礎となる原則・法則として、誤っているものはどれか。": "保険料計算の原則（大数の法則・収支相等の原則）",
    "引受判断として「延期」が最も適切と考えられるケースはどれか。": "「延期」が適切な引受判断",
    "優良体（健康体）料率の適用を判断する際に、一般に確認される項目として、最も適切でないものはどれか。": "優良体料率の判定項目",
    "保険法上、保険給付を請求する権利の消滅時効の期間として、正しいものはどれか。": "保険給付請求権の消滅時効（保険法第95条）",
    "歩くと足が痛み、休むと回復する「間欠性跛行」がみられる代表的な病気はどれか。": "間欠性跛行がみられる病気",
    "COPD（慢性閉塞性肺疾患）の診断に用いられる、気管支拡張薬吸入後の1秒率（FEV1/FVC）の基準として正しいものはどれか。": "COPDの診断基準（1秒率）",
    "個人の死亡保険の保険金額の妥当性を評価する際に考慮する要素として、最も適切でないものはどれか。": "死亡保険の保険金額の妥当性",
    "法人契約の保険金額の妥当性を評価する際に考慮する要素として、最も適切でないものはどれか。": "法人契約の保険金額の妥当性",
    "告知義務違反があった場合に、保険会社が保険法に基づいて契約を解除できるものはどれか。": "告知義務違反で契約を解除できる場合（保険法第55条）",
    "保険契約者と被保険者が異なる死亡保険契約（他人の生命の保険契約）に関する次の記述のうち、正しいものはどれか。": "他人の生命の保険契約と被保険者の同意",
    "日本高血圧学会のガイドラインにおける、診察室血圧による高血圧の基準として正しいものはどれか。": "高血圧の基準（診察室血圧）",
    "がんに関する次の記述のうち、誤っているものはどれか。": "がんの危険因子と腫瘍マーカー",
    "引受判断に関する次の記述のうち、正しいものの組合せはどれか。": "引受判断（延期・謝絶・条件付き・優良体）",
}
TOPIC_PREFIX = [
    ("保険法では、告知義務違反による解除権は", "告知義務違反の解除権が消滅する期間（保険法第55条）"),
    ("標準死亡率が千分の2.5、ある集団の実際の死亡率", "死亡指数の計算"),
    ("標準死亡率が千分の1.5、ある集団の実際の死亡率", "死亡指数の計算"),
    ("標準死亡率が千分の2.0、ある集団の死亡指数", "超過死亡率の計算"),
    ("30歳の標準死亡率が千分の1、60歳", "超過死亡率が一定のときの死亡指数の変化"),
]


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
            title = fit_title(f"{EXAM} 一問一答 {len(rows)}問", "分野別・解説つき", BRAND)
            desc = (f"{EXAM}の過去問対策に使える一問一答{len(rows)}問を分野別に掲載。"
                    "保険法・医学的な基準・査定手法をもとにした解説つきで、無料で解けます。")
            intro = about_block()
        else:
            title = fit_title(f"{ex} 一問一答 {len(rows)}問", "区分別・解説つき", BRAND)
            desc = (f"{ex}の過去問対策に使える一問一答{len(rows)}問を{n_f}区分に分けて掲載。"
                    "病気の特徴・検査・治療・危険の評価を、1文ずつ○×で確認できます。全問解説つき・無料。")
            intro = ""
        others = "".join(
            f'<li><a href="{rel(depth)}{ichi_index(o)}">{esc(exam_g(o))}の一問一答</a></li>' for o in GRADE_NAME if o != g)
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("ichimon", g)}
<h1 class="q-h1">{esc(ex)} 一問一答一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、日本アンダーライティング協会の過去問ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("ichimondou", g)}">{'' if g == 1 else gname + 'の'}一問一答を学習アプリで解く ▶</a>
</div>
{intro}
{''.join(secs)}
<section class="q-block"><h2 class="q-h2">ほかの級の一問一答</h2><ul>{others}</ul></section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=[(list_label, None)]) + body + foot(depth))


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
            title = fit_title(f"{EXAM} 実践演習 {len(rows)}問", "四肢択一・分野別・解説つき", BRAND)
            desc = f"{EXAM}の過去問対策に使える実践演習{len(rows)}問を分野別に掲載。生命保険の危険選択を四肢択一で、全問に解説つき。無料で解けます。"
        else:
            n_lv = {lv: sum(1 for r in rows if r["level"] == lv) for lv in LEVELS}
            title = fit_title(f"{ex} 実践演習 {len(rows)}問", "四肢択一・区分別・解説つき", BRAND)
            desc = (f"{ex}の過去問対策に使える実践演習{len(rows)}問を区分別に掲載。四肢択一で、"
                    f"基礎{n_lv['基礎']}問・標準{n_lv['標準']}問・応用（事例）{n_lv['応用']}問。全問解説つき・無料。")
        others = "".join(
            f'<li><a href="{rel(depth)}{prac_index(o)}">{esc(exam_g(o))}の実践演習</a></li>' for o in GRADE_NAME if o != g)
        body = f"""<main class="q-static-main">
{crumb(depth, [(list_label, None)])}
{tabs("practice", g)}
<h1 class="q-h1">{esc(ex)} 実践演習一覧</h1>
<p>{esc(desc)} 掲載している問題はすべて編集部が作成したオリジナル問題で、日本アンダーライティング協会の過去問ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{rel(depth)}index.html#{anchor_g("orig", g)}">{'' if g == 1 else gname + 'の'}実践演習を学習アプリで解く ▶</a>
</div>
{''.join(secs)}
<section class="q-block"><h2 class="q-h2">ほかの級の実践演習</h2><ul>{others}</ul></section>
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
    "c01": [
        "白血球数・CRPは炎症や感染の指標。ヘモグロビンが低ければ貧血で、MCV（赤血球の大きさ）が小さい貧血は鉄欠乏性貧血が代表。",
        "AST・ALTは肝臓の指標で、ALTのほうが肝臓に特異的。ASTがALTより高く、γ-GTPも高ければアルコール性肝障害を疑う。",
        "尿蛋白・尿潜血は腎臓や尿路の病気の手がかり。尿糖は血糖が高いときに出るが、血糖が正常でも出ることがある（腎性糖尿、SGLT2阻害薬の服用など）。",
        "心電図：PQ時間0.20秒超は1度房室ブロック、QRS幅0.12秒以上は脚ブロック、ST上昇は急性心筋梗塞、異常Q波は陳旧性心筋梗塞を示唆する。",
        "胸部X線の心胸郭比が50%を超えると心拡大。BNPは心不全、トロポニンは心筋の傷害の指標。",
    ],
    "c02": [
        "BMI＝体重（kg）÷身長（m）の2乗。日本肥満学会の基準では18.5未満が低体重、25以上が肥満、35以上が高度肥満。肥満に健康障害（または内臓脂肪の蓄積）を伴うものが肥満症。",
        "血圧の分類（日本高血圧学会）：正常血圧120/80未満、正常高値120〜129/80未満、高値血圧130〜139/80〜89、高血圧140/90以上（I度140〜159/90〜99、II度160〜179/100〜109、III度180/110以上）。",
        "家庭血圧の高血圧の基準は135/85以上。降圧目標は2025年のガイドラインで全年齢130/80未満（家庭血圧125/75未満）とされた。",
        "診察室では高いが家庭では正常なのが白衣高血圧、その逆が仮面高血圧。高血圧の多くは原因が特定できない本態性で、原因のある二次性高血圧では原発性アルドステロン症が代表。",
        "高血圧は脳卒中・心疾患・腎臓病・大動脈解離の危険因子。評価では複数回の測定値、治療の有無と効果、臓器障害の有無を確認する。",
    ],
    "c03": [
        "糖尿病型：空腹時血糖126mg/dL以上、随時血糖200mg/dL以上、75g経口ブドウ糖負荷試験2時間値200mg/dL以上、HbA1c 6.5%以上。同じ採血で血糖値とHbA1cがともに糖尿病型なら1回で糖尿病と診断できる。",
        "1型糖尿病は膵臓のβ細胞の破壊によるインスリン欠乏（抗GAD抗体など）、2型は生活習慣や体質によるインスリンの作用不足。",
        "三大合併症は網膜症・腎症・神経障害。糖尿病性腎症は透析導入の原因疾患として長年第1位。HbA1cの合併症予防の目標は7.0%未満。",
        "脂質異常症：LDL 140mg/dL以上、HDL 40mg/dL未満、中性脂肪 空腹時150・随時175mg/dL以上、non-HDL 170mg/dL以上。LDLは計算（総コレステロール−HDL−中性脂肪÷5）でも求められる。",
        "甲状腺機能亢進症（バセドウ病）はTSH低値・甲状腺ホルモン高値、甲状腺機能低下症（橋本病）はTSH高値。高尿酸血症は7.0mg/dL超。",
    ],
    "c04": [
        "狭心症は一時的な心筋の虚血、心筋梗塞は冠動脈が詰まって心筋が壊死した状態。安静時や夜間〜早朝に起こる冠攣縮性狭心症は日本人に多い。",
        "心不全の重症度はNYHA分類（I〜IV度）で表し、IV度は安静時にも症状がある。左室駆出率（EF）が40%未満のものをHFrEFという。",
        "心房細動はP波が消え、RR間隔が不規則になる。脳梗塞の危険はCHADS2スコア（心不全・高血圧・75歳以上・糖尿病が各1点、脳卒中・TIAの既往が2点）で評価する。",
        "大動脈弁狭窄症は狭心痛・失神・心不全を起こすと予後が悪い。上行大動脈に解離が及ぶ大動脈解離（Stanford A型）は緊急手術の対象。",
        "肥大型心筋症は若年者の突然死の原因となり、遺伝することがある。末梢動脈疾患はABI（足関節上腕血圧比）0.9以下で疑う。",
    ],
    "c05": [
        "COPDの最大の原因は喫煙で、気管支拡張薬吸入後の1秒率70%未満で診断する。重症度は予測1秒量に対する割合（%FEV1）で80%以上・50〜80%未満・30〜50%未満・30%未満のI〜IV期に分ける。",
        "1秒率が低いのは閉塞性換気障害（COPD・喘息）、%肺活量が80%未満なのは拘束性換気障害（間質性肺炎など）。喘息は気道の閉塞が可逆的なのが特徴。",
        "喫煙指数（ブリンクマン指数）＝1日の本数×喫煙年数。肺がんの組織型で最も多いのは腺がんで、小細胞がんは喫煙との関係が強く進行が速い。",
        "睡眠時無呼吸症候群の重症度は1時間あたりの無呼吸・低呼吸の回数（AHI）で、5以上15未満が軽症、15以上30未満が中等症、30以上が重症。",
        "肺結核の標準治療は4剤で始める6か月間の治療。自然気胸はやせ型の若い男性に多く、再発しやすい。特発性肺線維症は予後不良の間質性肺炎。",
    ],
    "c06": [
        "胃・十二指腸潰瘍の主な原因はヘリコバクター・ピロリ菌の感染と非ステロイド性抗炎症薬（NSAIDs）。ピロリ菌の感染は胃がんの危険因子でもある。",
        "B型・C型肝炎ウイルスは慢性肝炎・肝硬変・肝細胞がんの原因。C型肝炎は飲み薬（直接作用型抗ウイルス薬）で多くが治るようになった。",
        "肝硬変の重症度はChild-Pugh分類（ビリルビン・アルブミン・プロトロンビン時間・腹水・肝性脳症）でA〜Cに分ける。肝細胞がんの腫瘍マーカーはAFP・PIVKA-II。",
        "潰瘍性大腸炎は直腸から連続して広がる大腸の炎症、クローン病は消化管のどこにでも非連続的に起こる全層性の炎症。",
        "慢性膵炎の主な原因は長期間の多量飲酒。膵がんは早期発見が難しく予後が悪い。胆石は無症状なら経過観察が基本。",
    ],
    "c07": [
        "CKD（慢性腎臓病）はeGFR 60未満または腎障害の所見が3か月以上続く状態。重症度は原因（C）・eGFR区分（G1〜G5）・蛋白尿区分（A1〜A3）で評価する。",
        "eGFR区分：G1 90以上、G2 60〜89、G3a 45〜59、G3b 30〜44、G4 15〜29、G5 15未満。eGFRが低いほど、蛋白尿が多いほど危険が高い。",
        "ネフローゼ症候群は、1日3.5g以上の尿蛋白と血清アルブミン3.0g/dL以下（いずれも必須）で診断する。IgA腎症は日本で最も多い慢性糸球体腎炎。",
        "多発性嚢胞腎は遺伝する病気で、脳動脈瘤を合併することがある。透析導入の原因疾患は糖尿病性腎症が長年第1位で、腎硬化症が増えている。",
        "膀胱がんは喫煙が危険因子で、痛みのない血尿が手がかり。前立腺がんはPSAで見つかることが多く、前立腺肥大症とは別の病気。",
    ],
    "c08": [
        "がんの評価では、部位・組織型・病期（TNM分類）・治療内容・治療後の経過年数が重視される。再発の多くは治療後5年以内だが、乳がんのように5年以降に再発するものもある。",
        "がんの死亡数は肺がんが最も多く、次いで大腸がん（2024年）。5年相対生存率は前立腺・甲状腺・乳房で高く、膵臓で低い。",
        "上皮内がんは基底膜を越えて浸潤しておらず、転移の危険はきわめて低い。腫瘍マーカーだけでがんの有無は確定できない。",
        "貧血は原因で分ける：鉄欠乏性（小球性）、ビタミンB12欠乏などの巨赤芽球性（大球性。胃の全摘後に起こる）、再生不良性など。",
        "慢性骨髄性白血病はフィラデルフィア染色体（BCR-ABL）が原因で、分子標的薬で長期の生存が見込めるようになった。多発性骨髄腫ではM蛋白が出る。血友病はX連鎖潜性遺伝で男性に多い。",
    ],
    "c09": [
        "脳卒中は脳梗塞・脳出血・くも膜下出血に分かれ、脳梗塞が最も多い。脳梗塞はアテローム血栓性・心原性（心房細動）・ラクナ梗塞に分ける。",
        "脳出血の最大の危険因子は高血圧で、被殻出血が最も多い。くも膜下出血の主な原因は脳動脈瘤の破裂。",
        "TIA（一過性脳虚血発作）は脳梗塞の前触れ。危険度はABCD2スコア（年齢・血圧・症状・持続時間・糖尿病）で評価する。",
        "パーキンソン病は振戦・筋固縮・無動・姿勢反射障害が特徴。認知症の原因で最も多いのはアルツハイマー型。",
        "うつ病は抑うつ気分か興味・喜びの喪失を含む症状が2週間以上続く。精神疾患の評価では、重症度・入院歴・治療の継続・自殺企図の有無・アルコールや薬物の問題を確認する。",
    ],
    "c10": [
        "危険選択の目的は、契約者間の公平性を保ち、収支相等の原則を維持し、逆選択を防ぐこと。",
        "被保険者の危険は、身体的危険（病歴・身体の状態）・環境的危険（職業・居住地・趣味など）・道徳的危険（モラルリスク）に分けられる。",
        "危険選択は、募集人の観察、診査医・生命保険面接士による診査・面接、本社の査定、契約確認など複数の段階で行われる。診査の方法には医師診査・面接士扱い・告知書扱い・健康診断書扱いがある。",
        "引受判断には、標準体での引受・条件付きの引受（特別保険料徴収法・保険金削減支払法・特定部位不担保法・年齢加算法）・延期・謝絶がある。標準体より危険度が低い人には優良体料率を適用することがある。",
        "危険の型は、時間とともに危険が減る逓減型・一定の恒常型・増える逓増型に分ける。保険金削減支払法は逓減型、特別保険料徴収法は恒常型・逓増型に用いられることが多い。",
    ],
    "c11": [
        "告知義務は、保険会社が告知を求めた事項に答える質問応答義務（保険法第37条）。",
        "故意・重大な過失による不告知・不実告知で解除できる（第55条第1項）。保険会社が知っていた・過失で知らなかった、募集人の告知妨害・不告知教唆があった場合は原則として解除できない（同条第2項）。",
        "解除権は、原因を知った時から1か月、契約締結の時から5年で消滅する（同条第4項）。告知しなかった事実と因果関係のない保険事故には、解除しても保険金が支払われる（第59条第2項第1号）。",
        "他人の生命の死亡保険は被保険者の同意が必要（第38条）。死亡保険の受取人の変更にも被保険者の同意が必要（第45条）で、遺言による変更もできる（第44条）。",
        "免責事由（第51条）、重大事由による解除（第57条）、請求権の時効3年（第95条）。告知義務などの規定は片面的強行規定（第41条・第65条）。",
    ],
    "c12": [
        "財務アンダーライティングは、保険金額が収入・資産・年齢・他社加入分と合わせて妥当かを評価すること。個人の必要保障額は、遺族の今後の支出から見込まれる収入を差し引いて考える。",
        "法人契約では、事業保障（借入金・固定費など）や役員退職金の準備といった目的と、売上・利益などの財務内容から妥当性を確認する。役員退職金は最終報酬月額×在任年数×功績倍率で見積もる方法が一般的。",
        "モラルリスクの兆候には、短期間の複数社への高額申込み、受取人との関係の薄さ、被保険者が契約を知らないこと、多額の借金などがある。",
        "15歳未満を被保険者とする死亡保険では、保険会社が保険金の限度額などの社内規則を定めることが求められている（2008年の金融庁の規制）。",
        "他社の加入状況は契約内容登録制度、支払時の照会は支払査定時照会制度で確認する。所得補償では収入を大きく上回る補償を避ける。",
    ],
    "c13": [
        "環境的危険は、職業・趣味・居住地・海外渡航・運転歴など、本人の健康状態以外の事情による危険。",
        "職業では高所作業・危険物の取扱い・潜水・林業などの危険を評価する。労働災害の死亡者数は建設業が最も多く、死傷年千人率（働く人1,000人あたりの死傷者数）は林業が高い。",
        "危険な趣味（スカイダイビング・高所登山・スキューバダイビング・モータースポーツなど）は、頻度・内容・経験を確認し、条件付きの引受になることがある。",
        "海外渡航は、外務省の危険情報（レベル1：十分注意、レベル2：不要不急の渡航は止める、レベル3：渡航中止勧告、レベル4：退避勧告）や、渡航先・期間・目的で評価する。",
        "飲酒運転や重大な交通違反の履歴は事故の危険を高める。戦争その他の変乱による死亡は保険法第51条の免責事由。",
    ],
    "c14": [
        "死亡指数＝実際の死亡率÷標準死亡率×100。超過死亡率＝実際の死亡率−標準死亡率。超過死亡指数＝死亡指数−100。",
        "数理査定法は、標準体を100として危険を高める要因に加点・下げる要因に減点し、合計で評価する方法（1919年頃に米国で考案）。",
        "生命表では、年齢xの生存数をlx、死亡数をdx（＝lx−lx+1）、死亡率をqx（＝dx÷lx）で表す。平均余命は、その年齢の人がその後生きる年数の平均。",
        "死亡保険は予定死亡率を高く見積もるほど保険料が高く、年金保険は低く見積もるほど保険料が高い。選択効果は加入直後に最も大きく、経過年数とともに薄れる。",
        "超過死亡率が一定なら加齢とともに死亡指数は下がり、死亡指数が一定なら加齢とともに超過死亡率は大きくなる。実際の死亡数÷予定（期待）死亡数で、死亡率の実績を評価する。",
    ],
    "m01": [
        "日本の食道がんは扁平上皮がんが大部分で、飲酒・喫煙が主な危険因子。バレット食道（逆流性食道炎に関係）は腺がんの母地となるため、異形成の有無と定期的な内視鏡検査を確認する。",
        "消化性潰瘍の二大原因はヘリコバクター・ピロリ菌とNSAIDs。除菌に成功し、再発がなく治癒が確認されていれば危険は低い。",
        "大腸ポリープのうち、がん化の危険があるのは腺腫。胃の切除後には食後の動悸・めまいなどのダンピング症候群が起こることがある。",
    ],
    "m02": [
        "C型肝炎は直接作用型抗ウイルス薬（DAA）の内服でウイルスの排除が期待できる。B型肝炎はHBe抗原陰性・HBe抗体陽性でALTが正常、HBV-DNAが少なければ非活動性キャリアの可能性が高い。",
        "飲酒が少ないのに肝臓に脂肪がたまる病気は、近年MASLD（代謝機能障害関連脂肪性肝疾患）、炎症を伴うものはMASHと呼ばれ、肝硬変・肝がんに進むことがある。",
        "肝硬変の重症度はChild-Pugh分類（ビリルビン・アルブミン・プロトロンビン時間・腹水・肝性脳症）で評価する。ALTは含まれない。",
        "原発性胆汁性胆管炎（PBC）は中年女性に多く、抗ミトコンドリア抗体が特徴。症状のない胆のう結石は、すべてが手術の対象になるわけではない。",
    ],
    "m03": [
        "悪性黒色腫の予後を最も左右するのは腫瘍の厚さ（深さ）。潰瘍の有無・リンパ節転移も重要。",
        "前立腺がんの悪性度はグリーソンスコアで評価する。低リスクではすぐに治療せず経過をみる監視療法が選ばれることがある。",
        "乳がんはホルモン受容体陽性のものを中心に、治療後5年を過ぎてから再発することもある。",
        "大腸がんはリンパ節転移があり遠隔転移がなければステージIII。再発の多くは手術後5年以内（特に3年以内）に起こる。",
    ],
    "m04": [
        "子宮内膜症は子宮内膜に似た組織が子宮以外で増える病気。子宮筋腫は良性の腫瘍。卵巣がんの腫瘍マーカーはCA125。",
        "子宮頸部の中等度異形成（CIN2）はがんの前段階の病変で、自然に消えることもあるが経過観察や治療が必要。",
        "妊娠高血圧症候群・妊娠糖尿病の既往がある人は、将来の高血圧・2型糖尿病・心血管病の危険が高い。妊娠中の申込みは経過と合併症を確認し、出産後に改めて評価することもある。",
    ],
    "m05": [
        "髄膜腫は多くが良性でゆっくり大きくなる脳腫瘍。パーキンソン病は中脳の黒質のドパミン神経細胞が減る病気。",
        "多発性硬化症は中枢神経の脱髄が時間と場所を変えて起こり、再発と寛解をくり返す。ALSは運動神経が障害され、感覚障害は目立たない。重症筋無力症は神経と筋肉のつなぎ目が自己抗体で障害される。",
        "高齢者が頭を打って数週間〜数か月後に物忘れや歩行障害が出たら慢性硬膜下血腫を考える。てんかんは服薬を続けて長期間発作がなければ危険は低い。",
    ],
    "m06": [
        "統合失調症は思春期から30歳代ころに発症しやすい。双極性障害の代表的な気分安定薬は炭酸リチウム。",
        "うつ病などの評価で特に重視するのは自殺企図・自傷行為の既往。ほかに入院歴、病気の期間、回復後の安定した期間、就業状況を確認する。",
        "入院のくり返しや自己判断での服薬中断、退院直後の時期は危険が高い。神経性やせ症は死亡の危険が高い病気。",
        "長期間の多量飲酒ではγ-GTPとMCV（平均赤血球容積）が上昇しやすい。",
    ],
    "m07": [
        "サルコイドーシスは胸部X線で両側の肺門リンパ節の腫れ（BHL）が特徴。肺血栓塞栓症の血栓の多くは下肢の深部静脈でできる。",
        "気管支喘息の長期管理の基本は吸入ステロイド薬。発作で気管挿管を受けた既往や救急受診のくり返しは、致死的な発作の危険を示す。",
        "ばち指は特発性肺線維症などでみられる。非結核性抗酸菌症は中高年の女性に多く、人から人へはうつらないとされる。",
        "睡眠時無呼吸症候群はAHI 30以上が重症。CPAPを使っていない重症例は、高血圧・肥満とあわせて評価する。",
    ],
    "m08": [
        "多発性嚢胞腎は遺伝する病気で、腎機能が徐々に低下し、脳動脈瘤を合併することがある。腎細胞がんは画像検査で偶然見つかることが多い。",
        "IgA腎症は尿蛋白が多いほど末期腎不全の危険が高い。小児・若い成人に多くステロイド薬がよく効くネフローゼ症候群は微小変化型。",
        "膀胱がんの典型的な初発症状は、痛みのない目で見てわかる血尿。",
        "CKDの重症度はG（eGFR）とA（蛋白尿）の組合せで表す。糖尿病のない人では尿蛋白/クレアチニン比0.15〜0.49g/gCrがA2。精密検査で原因の病気が否定された尿潜血だけなら危険は低い。",
    ],
    "m09": [
        "コルチゾールの過剰はクッシング症候群（満月様顔貌・中心性肥満）、カテコラミンの過剰は褐色細胞腫（発作的な高血圧・動悸・頭痛）、成長ホルモンの過剰は先端巨大症。",
        "甲状腺がんで最も多く予後も良好なのは乳頭がん。原発性副甲状腺機能亢進症では高カルシウム血症・尿路結石・骨粗しょう症が起こりやすい。",
        "TSHが高くFT4が基準値内なら潜在性甲状腺機能低下症。糖尿病はHbA1cの高さに加え、網膜症・腎症（尿蛋白）などの合併症があると危険が高い。",
    ],
    "m10": [
        "高齢者の大腿骨近位部骨折は、その後の生命予後と日常生活の自立に大きく影響する。評価では骨折後の歩行能力・自立度・再骨折の危険を確認する。",
        "強直性脊椎炎は若い男性に多く、HLA-B27との関係が知られる。変形性関節症は軟骨のすり減りが主な原因で、関節リウマチは自己免疫の病気。",
        "腰椎椎間板ヘルニアの多くは手術をしなくても改善する。骨粗しょう症は、脆弱性骨折がなければ骨密度がYAMの70%以下（または−2.5SD以下）で診断する。",
    ],
    "m11": [
        "僧帽弁狭窄症の主な原因は小児期のリウマチ熱。僧帽弁逸脱症は比較的よくみられ、逆流が軽く症状がなければ予後は良好なことが多い。",
        "大動脈弁狭窄症は弁口面積1.0cm²未満、最高血流速度4.0m/秒以上などで重症。カテーテルで人工弁を留置するTAVIが広まっている。",
        "機械弁に置き換えた人はワルファリンなどの抗凝固薬を生涯飲み続ける。感染性心内膜炎は弁膜症・人工弁のある人に起こりやすい。",
    ],
    "m12": [
        "再生不良性貧血は骨髄の造血の低下で赤血球・白血球・血小板がすべて減る。真性多血症は多くの患者でJAK2遺伝子の変異がみられる。",
        "血友病は凝固因子（Aは第VIII因子、Bは第IX因子）の不足による遺伝性の病気で、ほとんどが男性。溶血性貧血では間接ビリルビン・LDHが上がり、ハプトグロビンは下がる。",
        "MGUSは症状のないM蛋白血症で、年に約1%が多発性骨髄腫などに進む。喫煙者のヘモグロビン高値は二次性の多血症のことがある。",
        "免疫性血小板減少症（ITP）は血小板数の推移と、重い出血の既往・治療の状況を確認する。",
    ],
    "m13": [
        "冠動脈疾患の危険因子は喫煙・高血圧・糖尿病・脂質異常症（LDL高値・HDL低値）・家族歴など。HDLが高いことは危険因子ではない。",
        "運動負荷心電図で水平型・下降型のST低下は虚血を示唆する。冠動脈の石灰化はCTのカルシウムスコアで数値化する。",
        "急性冠症候群は急性心筋梗塞と不安定狭心症。薬剤溶出性ステントで再狭窄は大きく減った。",
        "多枝病変・左室駆出率の低下・喫煙の継続は危険が高い。夜間から早朝の安静時の発作は冠攣縮性狭心症を考える。",
    ],
    "m14": [
        "腹部大動脈瘤は男性で最大径約5.5cm（女性は約5cm）が手術やステントグラフト治療の目安。大きさと拡大の速さ、定期的な検査の継続を確認する。",
        "上行大動脈に解離が及ばないStanford B型で合併症がなければ、降圧と安静による内科的治療が基本。A型は緊急手術の対象。",
        "頸動脈の狭窄は脳梗塞の原因となり超音波で評価する。閉塞性血栓血管炎（バージャー病）は若い男性の喫煙者に多い。深部静脈血栓症の危険因子は長期臥床・手術・がん・妊娠など。",
    ],
    "m15": [
        "服薬歴から病気を推定する。ワルファリンは心房細動・人工弁・静脈血栓症など、ニトログリセリンの舌下錠は狭心症、フロセミドは心不全や腎臓病などのむくみ。",
        "レボチロキシンは甲状腺機能低下症の薬。タクロリムス・シクロスポリンなどの免疫抑制薬は、臓器移植後や自己免疫の病気の治療中を示す。",
        "告知のない薬があれば、その服用理由を確認する（例：低用量アスピリンは心筋梗塞・脳梗塞の既往やステント治療を示すことがある）。",
    ],
    "j01": [
        "抗体はB細胞が変化した形質細胞が作る。HIVはCD4陽性Tリンパ球に感染して減らす。",
        "アナフィラキシーはIgEを介した即時型アレルギーで、命にかかわることがある。1型糖尿病・バセドウ病・関節リウマチは自己免疫の病気。",
        "ステロイド薬の長期服用は、服用理由の病気の重さに加え、感染症・骨粗しょう症・糖尿病などの副作用を確認する。低い値の抗核抗体陽性は健康な人にもみられる。",
    ],
    "j02": [
        "潰瘍性大腸炎は粘血便・下痢が典型で、寛解と再燃をくり返す。病気の期間が長く炎症の範囲が広いほど大腸がんの危険が高く、定期的な内視鏡検査が重要。",
        "クローン病は消化管のどこにでも病変ができ、手術後も再発しやすい。腸切除のくり返しによる短腸症候群や栄養状態にも注意する。",
        "中等症以上では生物学的製剤（抗TNF-α抗体など）が使われる。免疫を抑えるため感染症の危険に注意する。潰瘍性大腸炎は大腸の全摘で腸の病気としては根治が期待できる。",
    ],
    "j03": [
        "関節リウマチは抗CCP抗体が特異性の高い検査。治療の中心はメトトレキサートで、効果が不十分なら生物学的製剤などを加える。",
        "関節リウマチの生命予後は、間質性肺炎・感染症・心血管病などの合併症が左右する。",
        "SLEは若い女性に多く、ループス腎炎や中枢神経の病変が予後を左右する。全身性強皮症は間質性肺炎・肺高血圧症などの肺の病変が予後を最も左右する。",
    ],
    "j04": [
        "HIV感染症は抗HIV薬を続けてウイルスを抑えれば長期生存が期待できる。服薬の継続・ウイルス量・CD4の数・合併症で評価する。感染直後の検査で陽性にならない期間をウインドウ期という。",
        "IGRAは結核菌の感染を調べる血液検査。陽性でも画像に異常がなく症状がなければ潜在性結核感染症で、発病予防の服薬が検討される。",
        "C型肝炎はDAAで多くの人からウイルスを排除できるが、B型肝炎は核酸アナログ製剤でも完全な排除は難しい。",
    ],
    "j05": [
        "高齢者の生命予後は年齢や病名だけでなく、ADL（日常生活動作）・認知機能・体重減少・転倒歴で大きく変わる。",
        "フレイルは要介護の手前の状態で、日本版CHS基準（体重減少・握力低下・疲れやすさ・歩行速度低下・身体活動低下）の3項目以上で判定する。認知機能はHDS-RやMMSEで評価する。",
        "高齢の被保険者の高額の死亡保険では、被保険者が内容を理解して同意できるか、保険金額が目的に照らして妥当かを確認する。",
    ],
    "j06": [
        "ホルター心電図は日常生活中の不整脈を、冠動脈造影は冠動脈の狭窄を直接、心筋シンチグラフィは虚血の範囲を、心臓MRIの遅延造影は心筋の線維化を評価する。",
        "運動負荷心電図は中年の女性などで偽陽性が出ることがあり、冠動脈CTなどの結果とあわせて判断する。",
        "心臓に構造的な病気がない単発の心室期外収縮は、予後は良好なことが多い。",
    ],
    "j07": [
        "P波は心房、QRS波は心室の興奮、T波は心室の再分極を表す。心房粗動は鋸歯状の粗動波が特徴。",
        "QT延長症候群・ブルガダ症候群は心室細動による突然死の危険がある。失神・心停止の既往や突然死の家族歴があれば危険が高い。",
        "PQ時間が一定のままQRS波が突然脱落するモビッツII型の房室ブロックは、完全房室ブロックに進みやすい。ICDを植え込んだ人は、原因の病気・心機能・作動の履歴を確認する。",
    ],
    "j08": [
        "小児がんで最も多いのは白血病、固形腫瘍で最も多いのは脳腫瘍。神経芽腫は乳幼児に多い。",
        "小児がん全体の5年生存率は7〜8割程度まで向上した。",
        "治療を終えた人では、抗がん剤による心機能の低下や二次がんなどの晩期合併症を確認する。遺伝性の網膜芽細胞腫は骨肉腫などの二次がんの危険が高い。",
    ],
    "j09": [
        "慢性骨髄性白血病（CML）はフィラデルフィア染色体（BCR-ABL）が原因で、チロシンキナーゼ阻害薬により長期の生存が期待できるようになった。服薬の継続とBCR-ABLの量の推移を確認する。",
        "慢性リンパ性白血病は日本では少なく、高齢者に多くゆっくり進むものが多い。急性前骨髄球性白血病は発症時の出血に注意が必要だが、治癒率は高い。",
        "ホジキンリンパ腫の治療後は、胸部への放射線治療後の乳がん・肺がんや心臓の病気などの晩期合併症に注意する。",
    ],
    "j10": [
        "がんは低分化（未分化）ほど悪性度が高い傾向がある。診断から年数がたつほど、その後の5年生存率（サバイバー生存率）は高くなる。",
        "大腸がんの手術後はCEAなどの腫瘍マーカーと画像検査で再発をみる。トリプルネガティブ乳がんは手術後早い時期の再発が多く、ホルモン受容体陽性の乳がんは5年以上たってからの再発もある。",
        "遺伝性腫瘍：BRCA1・2（乳がん・卵巣がんなど）、リンチ症候群（大腸がん・子宮体がん）、家族性大腸腺腫症（APC）。転移のない1cm以下の甲状腺乳頭がんは経過観察が選ばれることもある。",
    ],
    "j11": [
        "アルツハイマー型認知症ではアミロイドβなどが脳にたまる。レビー小体型認知症は幻視・パーキンソン症状・認知機能の変動が特徴。",
        "軽度認知障害（MCI）は一部が認知症に進むが、正常に戻る人もいる。",
        "ハンチントン病は常染色体顕性遺伝の神経の病気。デュシェンヌ型筋ジストロフィーは主に男児に起こり、心筋の障害や呼吸不全が予後を左右する。",
        "未破裂脳動脈瘤は大きさ7mm以上、前交通動脈などの部位、いびつな形、拡大があると破裂の危険が高い。",
    ],
    "j12": [
        "財務3表：貸借対照表（資産＝負債＋純資産）、損益計算書（売上総利益→営業利益→経常利益→税引前当期純利益→当期純利益）、キャッシュ・フロー計算書（営業・投資・財務活動）。",
        "安全性の指標：自己資本比率＝純資産÷総資産、流動比率＝流動資産÷流動負債、固定長期適合率＝固定資産÷（自己資本＋固定負債）。負債が資産を上回れば債務超過。",
        "収益性・効率性の指標：ROE＝当期純利益÷自己資本、総資本回転率＝売上高÷総資本。減価償却費は現金の支出を伴わない費用で、間接法の営業キャッシュ・フローでは足し戻す。",
        "営業キャッシュ・フローのマイナスが続く会社や、利益が出ていても現金が足りない黒字倒産に注意する。企業価値の評価にはDCF法・純資産法・類似会社比較法などがある。",
        "法人契約の保険金額は、会社の規模・財務内容・経営者の役割に照らして妥当かを評価する。赤字が続く会社や債務超過の会社からの高額の申込みは慎重に確認する。",
    ],
    "j13": [
        "日本で最も多い先天性心疾患は心室中隔欠損症。小さな穴は自然に閉じることが多い。心房中隔欠損症は成人になって見つかることがある。",
        "ファロー四徴症は心室中隔欠損・肺動脈狭窄・大動脈騎乗・右室肥大。根治手術後も肺動脈弁の逆流・右心室の拡大・不整脈が問題になることがある。",
        "短絡が続いて肺高血圧症が進み、血流が逆転してチアノーゼが出た状態がアイゼンメンジャー症候群で、予後は不良。",
    ],
    "j14": [
        "肥大型心筋症は多くが遺伝性で、突然死の危険因子は突然死の家族歴・原因不明の失神・壁の厚さ30mm以上・非持続性心室頻拍など。",
        "拡張型心筋症は左心室が拡大して収縮力が低下し、心不全や不整脈を起こす。",
        "トランスサイレチン型心アミロイドーシスは高齢の男性に多い。心筋炎の多くはウイルス感染が原因で、劇症型もある。たこつぼ症候群は強いストレスの後に起こり、多くは数週間で回復する。",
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
            grade_txt = "" if g == 1 else f"（{GRADE_NAME[g]}）"
            write(path, choice_page(
                r, path=path, depth=depth, mode="kakomon", mode_label=KAKO, anchor="past" if g == 1 else f"past-g{g}",
                list_href=grade_hub(g), list_label="過去問対策", h1=h1,
                title=f"{ex}の過去問形式 問{r['no']}：{topic(r['stem'])}（{fname}）｜{BRAND}",
                desc=f"{EXAM}資格試験{grade_txt}の過去問形式（択一式）問{r['no']}・{fname}。{short(r['stem'], 60)} 正答と解説つき。",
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
        desc = fit_desc(f"{ex}の過去問（{fname}）の対策。過去問は公開されていないため、"
                        f"択一式のオリジナル問題{len(rows)}問を正答・解説つきで掲載し、要点もまとめています。",
                        f"{ex}の過去問（{fname}）の対策。択一式のオリジナル問題{len(rows)}問を正答・解説つきで掲載し、要点もまとめています。")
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
            hub_link = f'<a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（全分野・勉強法・よくある質問）</a>'
        else:
            more += f'\n<li><a href="{p}{grade_hub(g)}">{esc(ex)}の過去問（全{sum(1 for r in mock if int(r["set"]) == g)}問・区分別の一覧）</a></li>'
            hub_link = f'<a href="{p}{grade_hub(g)}">{esc(ex)}の過去問対策</a> ・ <a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（全級）</a>'
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問（{esc(fname)}）</h1>
<p>{esc(EXAM)}資格試験の過去問は、日本アンダーライティング協会が公開していません。このページでは{'' if g == 1 else GRADE_NAME[g] + 'の'}「{esc(fname)}」の分野について、択一式で作った<strong>過去問形式の問題</strong>と、押さえておきたい要点をまとめています。問題は編集部が作成したオリジナル問題です。</p>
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
KAKOMON_FAQ = [
    ("アンダーライティング資格試験の過去問はどこで手に入りますか？",
     "日本アンダーライティング協会は、資格試験の過去問や問題集を公開しておらず、販売もしていないと公式FAQで案内しています。"
     "そのため、公式の過去問で対策することはできません。協会発行のテキストと参考図書を学習の中心にし、"
     "問題演習には過去問形式の問題を使うのが現実的です。"),
    ("過去問のPDFはありますか？",
     "協会が過去問を公開していないため、公式の過去問PDFはありません。出所のわからない問題は内容が正しいか確認できないため、"
     "テキストと照らし合わせて使ってください。"),
    ("初級・中級・上級それぞれの過去問はありますか？",
     "いずれの級も過去問は公開されていません。このサイトでは、初級・中級・上級それぞれの過去問形式の問題を掲載しています。"
     "初級は医学（検査・血圧・糖尿病・循環器・呼吸器・消化器・腎臓・がん・脳神経）と、危険選択の基礎・保険法・財務・環境的危険・査定手法の14区分、"
     "中級は医学の15区分、上級は医学の応用13区分と財務諸表分析・企業価値評価の14区分です。区分は編集部が設定したもので、協会テキストの章立てではありません。"),
    ("問題の難しさはどのくらいですか？",
     "各区分の問題を、基礎（用語・基準値・条文を1つ知っていれば解ける）、標準（複数の知識を組み合わせて判断する）、"
     "応用（事例を読んで判断する・計算する）の3つの水準に分け、おおむね3：5：2の割合で掲載しています。各問題に水準と、解説の根拠（法令・学会の基準など）を表示しています。"),
    ("過去問がなくても合格できますか？",
     "出題は協会発行のテキストと参考図書から行われると公式に案内されているため、テキストの内容を理解することが合格の基本です。"
     "合格率や難易度は一般に公表されていないため、どの程度の学習で合格できるかはわかりません。"
     "知識の定着を確かめる手段として、一問一答や過去問形式の問題で繰り返し解くことをおすすめします。"),
    ("試験はどのような形式ですか？",
     "2022年度からCBT方式（会場のパソコンで受験する方式）で実施されています。CBTの申込サイトの案内では択一式100問・120分とされていますが、"
     "級や回によって変わる可能性があるため、受験前に協会の公式情報で確認してください。"),
    ("誰でも受験できますか？",
     "公式FAQによると、受験には協会の法人会員に所属しているか、個人会員であることが必要です。会員でない人も、申込締切までに入会と申込を済ませれば受験できます。"),
    ("このサイトの過去問形式の問題は、本番と同じ問題ですか？",
     "いいえ。掲載している問題はすべて編集部が作成したオリジナル問題で、本番の過去問や協会テキストの内容を再現したものではありません。"
     "保険法などの法令、医学の学会基準、生命保険の一般的な仕組みなど、公開されている情報をもとに作成し、全問に解説を付けています。"),
]


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    n_i, n_p, n_m = len(ichi), len(prac), len(mock)
    n_g = {g: sum(1 for r in mock if int(r["set"]) == g) for g in GRADE_NAME}
    mock1 = [r for r in mock if int(r["set"]) == 1]
    n_i1 = sum(1 for r in ichi if FIELD_GRADE[r["field"]] == 1)
    n_p1 = sum(1 for r in prac if FIELD_GRADE[r["field"]] == 1)
    n_ig = {g: sum(1 for r in ichi if FIELD_GRADE[r["field"]] == g) for g in GRADE_NAME}
    n_pg = {g: sum(1 for r in prac if FIELD_GRADE[r["field"]] == g) for g in GRADE_NAME}
    title = fit_title(f"{EXAM} 過去問", f"{GRADES_JP}の過去問形式{n_m}問・公開状況（無料）", BRAND)
    desc = fit_desc(f"{EXAM}の過去問は公開・販売されていません（日本アンダーライティング協会）。代わりに使える過去問形式{n_m}問"
                    f"（初級{n_g[1]}問・中級{n_g[2]}問・上級{n_g[3]}問）・実践演習{n_p}問・一問一答{n_i}問を全問解説つきで無料公開。",
                    f"{EXAM}の過去問は公開・販売されていません。代わりに使える過去問形式{n_m}問"
                    f"（初級{n_g[1]}問・中級{n_g[2]}問・上級{n_g[3]}問）・実践演習{n_p}問・一問一答{n_i}問を全問解説つきで無料公開。")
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
    field_links = "".join(f'<li><a href="{p}{field_path(f)}">{esc(EXAM)}の過去問（{esc(FIELD_NAME[f])}）</a></li>' for f in G1)
    grade_links = "".join(
        f'<li><a href="{p}{grade_hub(g)}">{esc(exam_g(g))}の過去問（過去問形式{n_g[g]}問・{len(grade_fields(g))}区分）</a>：'
        f'<a href="{p}{ichi_index(g)}">一問一答{n_ig[g]}問</a>・<a href="{p}{prac_index(g)}">実践演習{n_pg[g]}問</a>もあります。</li>'
        for g in (2, 3))
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in KAKOMON_FAQ)
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in KAKOMON_FAQ]}
    ld_items = [(f"{EXAM}の過去問（{FIELD_NAME[f]}）", field_path(f)) for f in G1]
    ld_items += [(f"{exam_g(g)}の過去問", grade_hub(g)) for g in (2, 3)]
    item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問（級別・分野別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name,
         "url": f"{ORIGIN}/{u}".replace("/index.html", "/")} for i, (name, u) in enumerate(ld_items)]}
    t = date.today()
    level_list = "".join(f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（初級の過去問形式{sum(1 for r in mock1 if r['level'] == lv)}問）</li>" for lv in LEVELS)
    mix_rows = "".join(
        f'<tr><th><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th><td>{sum(1 for r in mock if r["field"] == f)}問</td>'
        f'<td>{sum(1 for r in prac if r["field"] == f)}問</td><td>{sum(1 for r in ichi if r["field"] == f)}問</td></tr>' for f in G1)
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の過去問対策（{esc(GRADES_JP)}）</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans">
<h2 id="k-ans" class="q-h2">結論：過去問は公開されていません</h2>
<p>日本アンダーライティング協会は、資格試験（初級・中級・上級）の<strong>過去問や問題集を公開しておらず、販売もしていません</strong>（協会の公式FAQより）。合格率も一般には公表されていません。</p>
<p>出題は協会発行のテキストと参考図書から行われるため、<strong>テキストの理解を学習の中心にし、問題演習で知識を定着させる</strong>のが基本の対策です。このサイトでは、過去問の代わりに使える<strong>過去問形式（択一式）の問題{n_m}問</strong>と、実践演習{n_p}問・一問一答{n_i}問を、全問解説つきで無料公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past">過去問形式の問題を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#k-list">問題の一覧を見る</a>
</div>
</section>

<section class="q-block" aria-labelledby="k-grade">
<h2 id="k-grade" class="q-h2">級別の過去問（初級・中級・上級）</h2>
<p>資格試験は初級・中級・上級の順に受験します。級ごとに過去問形式の問題を用意しています。</p>
<ul>
<li><a href="#k-list">{esc(EXAM)}初級の過去問（過去問形式{n_g[1]}問・14区分）</a>：<a href="{p}{ichi_index(1)}">一問一答{n_i1}問</a>・<a href="{p}{prac_index(1)}">実践演習{n_p1}問</a>もあります。</li>
{grade_links}
</ul>
</section>

<section class="q-block" aria-labelledby="k-mix">
<h2 id="k-mix" class="q-h2">初級の問題の構成（区分別・水準別）</h2>
<p>初級テキストは医学の章が多いと受験者の体験談で紹介されているため、医学9区分・医学以外5区分の14区分に分け、問題の約3分の2を医学にしています（区分は協会テキストの章立てそのものではありません）。各区分の問題は、次の3つの水準をおおむね3：5：2で組み合わせています。</p>
<ul>{level_list}</ul>
<table class="uw-mix"><thead><tr><th>区分</th><th>過去問<br>形式</th><th>実践<br>演習</th><th>一問<br>一答</th></tr></thead><tbody>{mix_rows}</tbody></table>
<style>.uw-mix{{width:100%;border-collapse:collapse;font-size:.88em}}.uw-mix th,.uw-mix td{{padding:.35em .3em;border-bottom:1px solid #e5e5e5;text-align:right}}.uw-mix tbody th,.uw-mix thead th:first-child{{text-align:left;font-weight:500}}</style>
</section>

<section class="q-block" aria-labelledby="k-field">
<h2 id="k-field" class="q-h2">初級の分野別の過去問（要点まとめつき）</h2>
<p>分野ごとに、要点のまとめと過去問形式の問題・解説を1ページにまとめています。</p>
<ul>{field_links}</ul>
</section>

<section aria-labelledby="k-list" id="k-list">
<h2 class="q-h2" id="k-list-h">初級の過去問形式の問題 一覧（全{n_g[1]}問）</h2>
{''.join(field_secs)}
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
<li><strong>一問一答で用語と基準値を固める</strong>：血圧・血糖・脂質の基準値、保険法の期間（1か月・5年・3年）など、正誤を分ける細かい知識を1文ずつ確認します。→ 一問一答 <a href="{p}{ichi_index(1)}">初級（{n_ig[1]}問）</a>・<a href="{p}{ichi_index(2)}">中級（{n_ig[2]}問）</a>・<a href="{p}{ichi_index(3)}">上級（{n_ig[3]}問）</a></li>
<li><strong>実践演習で択一式に慣れる</strong>：「正しいもの」「誤っているもの」「組合せ」の形式で、選択肢を見比べて判断する練習をします。→ 実践演習 <a href="{p}{prac_index(1)}">初級（{n_pg[1]}問）</a>・<a href="{p}{prac_index(2)}">中級（{n_pg[2]}問）</a>・<a href="{p}{prac_index(3)}">上級（{n_pg[3]}問）</a></li>
<li><strong>過去問形式の問題で全分野を通して解く</strong>：分野をまたいで続けて解き、苦手な分野を見つけます。→ <a href="#k-list">初級（{n_g[1]}問）</a>・<a href="{p}{grade_hub(2)}">中級（{n_g[2]}問）</a>・<a href="{p}{grade_hub(3)}">上級（{n_g[3]}問）</a></li>
<li><strong>間違えた問題を解き直す</strong>：学習アプリの「復習」では、間違えた問題だけを解き直せます。記録はお使いのブラウザ内にのみ保存されます。</li>
</ol>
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
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld, item_ld]) + with_related(body, depth) + foot(depth))


# ---------------------------------------------------------------- 中級・上級の過去問の入口
GRADE_INFO = {
    2: {
        "scope": "中級試験教科書",
        "about": ("中級は、初級で学んだ基礎の上に、病気ごとの詳しい知識と、それを危険の評価にどう結びつけるかが問われる級です。"
                  "受験者の体験談では、中級の内容はほぼ医学と紹介されています。"),
        "basis": ("区分は、米国の生命保険の引受担当者向けの教育課程（ALU）の中級医学課程の構成などを参考に編集部が設定した15区分で、"
                  "協会の中級試験教科書の章立てではありません。"),
        "study": ["初級の基準値（血圧・血糖・脂質・肝機能など）を一問一答で復習し、土台を固める。",
                  "中級の一問一答で、病気ごとの特徴・検査・治療を1文ずつ確認する。",
                  "区分ごとに、病気のしくみ・検査・治療・予後（危険を左右する要素）をまとめる。",
                  "事例の問題（応用）で、病歴・検査値・治療の経過から危険の高低を判断する練習をする。",
                  "間違えた問題を学習アプリの「復習」で解き直す。"],
    },
    3: {
        "scope": "上級試験教科書と参考図書「新版 財務3表図解分析法」（第1・2章・附章）",
        "about": ("上級は、医学の応用（免疫・感染症・高齢者・小児がん・先天性心疾患など）に加え、"
                  "法人契約の評価に必要な財務諸表分析が出題範囲に含まれる級です。"),
        "basis": ("区分は、米国の生命保険の引受担当者向けの教育課程（ALU）の上級課程の構成と、上級の参考図書（財務3表）の範囲を参考に編集部が設定した14区分で、"
                  "協会の上級試験教科書の章立てではありません。財務の区分は、参考図書が出題範囲に指定されていることから多めにしています。"),
        "study": ["財務3表（貸借対照表・損益計算書・キャッシュ・フロー計算書）のつながりを、参考図書で図にして理解する。",
                  "上級の一問一答と実践演習で、財務の用語と計算、医学の応用知識を確認する。",
                  "自己資本比率・流動比率・ROEなどの指標は、式を覚えるだけでなく実際に計算して確かめる。",
                  "医学の区分は、中級の知識を土台に、治療後の長期経過や合併症まで含めて危険を判断する練習をする。",
                  "間違えた問題を学習アプリの「復習」で解き直す。"],
    },
}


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
        title = fit_title(f"{ex} 過去問", f"過去問形式{n}問と区分別の要点（無料・解説つき）", BRAND)
        desc = fit_desc(f"{ex}の過去問は公開されていません。代わりに使える{gname}の過去問形式{n}問を、{len(fids)}区分・全問解説つきで無料公開。"
                        f"実践演習{n_p}問・一問一答{n_i}問もあり、区分別の要点と勉強法も紹介します。",
                        f"{ex}の過去問は公開されていません。代わりに使える{gname}の過去問形式{n}問を、{len(fids)}区分・全問解説つきで無料公開。"
                        f"実践演習{n_p}問・一問一答{n_i}問もあります。")
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{gname}の過去問", None)]
        level_list = "".join(
            f"<li>{level_badge({'level': lv})}　{esc(LEVEL_NOTE[lv])}（{sum(1 for r in rows if r['level'] == lv)}問）</li>" for lv in LEVELS)
        mix_rows = "".join(
            f'<tr><th><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}</a></th><td>{sum(1 for r in rows if r["field"] == f)}問</td></tr>'
            for f in fids)
        field_links = "".join(f'<li><a href="{p}{field_path(f)}">{esc(ex)}の過去問（{esc(FIELD_NAME[f])}）</a></li>' for f in fids)
        secs = []
        for f in fids:
            items = [r for r in rows if r["field"] == f]
            secs.append(f"""<section class="q-block" id="{FIELD_SLUG[f]}">
<h3 class="q-h2"><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}の過去問（{len(items)}問）</a></h3>
<ul class="q-similar-list">{kako_items(depth, items)}</ul>
</section>""")
        other = 3 if g == 2 else 2
        faq = [
            (f"{ex}の過去問はありますか？",
             f"日本アンダーライティング協会は、{gname}を含むすべての級で過去問・問題集を公開しておらず、販売もしていません（協会の公式FAQより）。"
             f"このページの問題は、過去問の代わりに使えるよう編集部が作成したオリジナルの過去問形式の問題です。"),
            (f"{gname}の出題範囲は何ですか？",
             f"協会の案内では、{gname}は{info['scope']}から出題されます。最新の出題範囲は協会の公式情報で確認してください。"),
            (f"{gname}はいきなり受験できますか？",
             "資格試験は初級・中級・上級の順に受験する仕組みです。受験の条件は協会の公式情報で確認してください。"),
            ("区分はテキストの章と同じですか？", info["basis"]),
        ]
        faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in faq)
        faq_ld = {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
        item_ld = {"@type": "ItemList", "name": f"{ex}の過去問（区分別）", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": f"{ex}の過去問（{FIELD_NAME[f]}）",
             "url": f"{ORIGIN}/{field_path(f)}".replace("/index.html", "/")} for i, f in enumerate(fids)]}
        study = "".join(f"<li>{esc(t)}</li>" for t in info["study"])
        t = date.today()
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon", g)}
<h1 class="q-h1">{esc(ex)}の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="g-ans">
<h2 id="g-ans" class="q-h2">結論：{gname}の過去問は公開されていません</h2>
<p>日本アンダーライティング協会は、{gname}を含む資格試験の<strong>過去問や問題集を公開しておらず、販売もしていません</strong>（協会の公式FAQより）。{gname}の出題範囲は、協会の案内では<strong>{esc(info['scope'])}</strong>です。</p>
<p>{esc(info['about'])}このページでは、過去問の代わりに使える<strong>{gname}の過去問形式（択一式）の問題{n}問</strong>を、全問解説つきで無料公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past-g{g}">{gname}の過去問形式を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#g-list">問題の一覧を見る</a>
</div>
<p class="site-page-note">学習アプリの過去問形式では、「級を選ぶ」で{gname}を選ぶと{gname}の問題だけを続けて解けます（上のボタンからは{gname}を選んだ状態で開きます）。</p>
</section>

<section class="q-block" aria-labelledby="g-mix">
<h2 id="g-mix" class="q-h2">{gname}の問題の構成</h2>
<p>{esc(info['basis'])}各区分の問題は、次の3つの水準を組み合わせています。</p>
<ul>{level_list}</ul>
<table class="uw-mix"><thead><tr><th>区分</th><th>問題数</th></tr></thead><tbody>{mix_rows}</tbody></table>
<style>.uw-mix{{width:100%;border-collapse:collapse;font-size:.88em}}.uw-mix th,.uw-mix td{{padding:.35em .3em;border-bottom:1px solid #e5e5e5;text-align:right}}.uw-mix tbody th,.uw-mix thead th:first-child{{text-align:left;font-weight:500}}</style>
</section>

<section class="q-block" aria-labelledby="g-field">
<h2 id="g-field" class="q-h2">{gname}の区分別の過去問（要点まとめつき）</h2>
<ul>{field_links}</ul>
</section>

<section class="q-block" aria-labelledby="g-more">
<h2 id="g-more" class="q-h2">{gname}の一問一答・実践演習</h2>
<p>過去問形式の問題に取り組む前後に、一問一答で知識を1つずつ確認し、実践演習で択一式の問題に慣れておくと効果的です。</p>
<ul>
<li><a href="{p}{ichi_index(g)}">{esc(ex)}の一問一答（{n_i}問）</a> ・ <a href="{p}index.html#ichimondou-g{g}">学習アプリで解く</a></li>
<li><a href="{p}{prac_index(g)}">{esc(ex)}の実践演習（{n_p}問）</a> ・ <a href="{p}index.html#orig-g{g}">学習アプリで解く</a></li>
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
<h2 class="q-h2">ほかの級の過去問</h2>
<ul>
<li><a href="{p}kakomon/index.html">{esc(EXAM)}初級の過去問・過去問対策（全級の案内）</a></li>
<li><a href="{p}{grade_hub(other)}">{esc(exam_g(other))}の過去問</a></li>
</ul>
<p class="site-page-note">掲載している問題は、医学の学会の基準や診療ガイドライン、会計の一般的な考え方など公開されている情報をもとに編集部が作成したオリジナル問題です。協会テキストの内容を再現したものではなく、実際の引受基準は保険会社ごとに異なります。</p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[faq_ld, item_ld]) + body + foot(depth))


def build_old_mock_redirects(mock: list[dict]) -> None:
    """旧住所（q/mock/…、以前の予想模試）から新しい住所へ転送する。"""
    pairs = [("q/mock/index.html", "kakomon/index.html")]
    # 2026年12月に問題番号を振り直した。旧番号 → 新番号は data/renumber.csv
    renum = read_csv("renumber.csv")
    kmap = {r["old"]: r["new"] for r in renum if r["kind"] == "kakomon"}
    pmap = {r["old"]: r["new"] for r in renum if r["kind"] == "practice"}
    by_no = {r["no"]: r for r in mock if int(r["set"]) == 1}
    pairs += [(f"q/mock/m1/q{int(o):03d}/index.html", kako_path(by_no[n])) for o, n in kmap.items()]
    pairs += [(f"q/practice/p{o}/index.html", prac_path({"no": n})) for o, n in pmap.items()]
    # 6分野だったころの分野別ページの住所
    for old_slug, new_slug in OLD_FIELD_SLUG.items():
        pairs.append((f"kakomon/{old_slug}/index.html", f"kakomon/{new_slug}/index.html"))
    for old, new in pairs:
        depth = old.count("/")
        target = rel(depth) + new
        write(old, f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="0;url={target}">
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{ORIGIN}/{new.replace('index.html', '')}">
<title>ページを移動しました</title></head>
<body><p><a href="{target}">ページを移動しました</a></p></body></html>
""")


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

    # 学習画面の分野の選択肢では、中級・上級の区分に級名を付けて初級と見分けられるようにする
    cfg = dict(CFG)
    cfg["fields"] = [dict(f, name=f["name"] if FIELD_GRADE[f["id"]] == 1 else f"【{GRADE_NAME[FIELD_GRADE[f['id']]]}】{f['name']}")
                     for f in FIELDS]
    write("site-config.js", f"window.SITE_CONFIG = {json.dumps(cfg, ensure_ascii=False, indent=2)};\n")
    return len(rows), len(pq), len(mq)


# ---------------------------------------------------------------- 土台ページの差し替え
GLOBAL_REPLACE = [
    ("本番と同じ形式（4択", "択一式（4択"),  # 非表示の本番形式テスト画面の文言（本番の形式は未確認のため）
    ("で本番と同じ120問の時間配分を", "で時間配分を"),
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
    title = fit_title(f"{EXAM} 過去問", f"{GRADES_JP}の過去問形式・一問一答（無料・解説つき）", BRAND)
    desc = (f"{EXAM}の過去問対策サイト。過去問は公開されていないため、{GRADES_JP}の過去問形式{n_mock}問・"
            f"実践演習{n_prac}問・一問一答{n_ichi}問を全問解説つきで無料公開。保険法・医学・査定手法を学べます。")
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
<meta name="keywords" content="アンダーライティング,過去問,過去問形式,危険選択,生命保険,一問一答,日本アンダーライティング協会,資格試験">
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
    fl += "".join(f'<li>{esc(exam_g(g))}（{len(grade_fields(g))}区分）：<a href="{grade_hub(g)}">過去問</a> ・ '
                  f'<a href="{prac_index(g)}">実践演習</a> ・ <a href="{ichi_index(g)}">一問一答</a></li>' for g in (2, 3))
    return f"""    <noscript>
      <div style="max-width:860px;margin:40px auto;padding:0 20px;font-family:sans-serif;line-height:1.8">
        <h1>{esc(BRAND)}｜{esc(EXAM)} 無料学習プラットフォーム</h1>
        <p>生命保険のアンダーライティング（危険選択）を学ぶ無料の学習プラットフォームです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>主な機能</h2>
        <ul>
          <li><strong>一問一答</strong>：用語・基準値・法令を1文ずつ○×で確認する問題</li>
          <li><strong>実践演習</strong>：分野別の四肢択一問題（オリジナル問題）</li>
          <li><strong>過去問形式</strong>：択一式で全分野から出題するオリジナル問題（<a href="kakomon/index.html">過去問対策</a>）</li>
        </ul>
        <h2>対応分野</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="q/practice/index.html">実践演習一覧</a> ・ <a href="q/ichimon/index.html">一問一答一覧</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    # 土台の「過去問」モードは「過去問形式」の問題として使う（協会は過去問を公開していないため）。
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
    s = top_h1_fix(s, f"{EXAM}の過去問対策（{GRADES_JP}）")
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
               lambda m: ("※ 掲載問題は、保険法などの法令・医学的な基準・生命保険の一般的な仕組みをもとに編集部が作成したオリジナル問題で、"
                          "日本アンダーライティング協会の過去問ではなく、協会テキストの内容を再現したものでもありません。"
                          f'試験日程・受験資格などは<a href="{OFFICIAL_URL}" target="_blank" rel="noopener" style="color:var(--text2);text-decoration:underline">日本アンダーライティング協会</a>の公式情報をご確認ください。\n      </div>'),
               s, count=1, flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "分野を選び、四肢択一（正しいもの・誤っているもの・組合せ）で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'択一式で全分野を解きたい（{n_mock}問掲載）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "択一式で全分野を解きたい")
    # トップから過去問対策ページへの導線
    s = s.replace("の公式情報をご確認ください。\n      </div>",
                  "の公式情報をご確認ください。"
                  f'過去問の公開状況と対策方法は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}の過去問対策</a>にまとめています。\n      </div>', 1)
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
        「<strong>{brand}</strong>」は、生命保険の<strong>アンダーライティング（危険選択）</strong>の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習（四肢択一）・一問一答をブラウザ上で利用できます。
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
          <li><strong>過去問形式</strong>：択一式で全分野から出題するオリジナル問題です（初級・中級・上級の計{n_mock}問）。分野別の要点まとめつき。</li>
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
                                  fields="・".join(FIELD_NAME[f] for f in G1) + "（初級）。中級は消化器・神経・心臓弁膜症など15区分、上級は免疫・感染症・財務諸表分析など14区分", official=OFFICIAL_URL,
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
    # 対策サイト共通の表示崩れの修正（subsites/_shared/fixes.css）。デザインはカードのまま、本体に揃えない
    theme += (BASE.parent.parent / "_shared" / "fixes.css").read_text(encoding="utf-8")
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
        if rp in ("index.html", "q/index.html") or rp.startswith("q/mock/"):
            continue
        urls.append(rp)
    def prio(u: str) -> str:
        if u == "":
            return "1.0"
        if u in ("kakomon/index.html", "kakomon/chukyu/index.html", "kakomon/jokyu/index.html"):
            return "0.9"
        if u.startswith("kakomon/") and not re.match(r"kakomon/(?:chukyu/|jokyu/)?q\d+/", u):
            return "0.8"
        if re.fullmatch(r"q/(?:practice|ichimon)/(?:chukyu/|jokyu/)?index\.html", u):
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
    sw.write_text(re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'uw-pwa-{key}';", t), encoding="utf-8")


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


LEFTOVER = ["登録販売", "手引き", "厚生労働", "都道府県", "医薬品", "tohan", "登販", "五肢", "予想模試", "過去問形式形式"]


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
    build_kakomon_grade_hubs(mock, prac, ichi)
    build_old_mock_redirects(mock)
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
