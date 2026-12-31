#!/usr/bin/env python3
"""社労士試験対策マスター ビルド

ケアマネ試験対策マスター（subsites/caremane）と同じ仕組みで、
登録販売者対策マスターの公開版を土台（base/）にし、data/*.csv と site.json から次を生成する。

- exam-site-data-ichimondou.js / -practice.js / -past.js / site-config.js
- 静的な問題ページ（q/ichimon, q/practice, q/sentaku, kakomon/<回>/q01〜・s1〜）と一覧ページ
- 過去問対策の入口（kakomon/）・回ごとの一覧（kakomon/<回>/ と kakomon/<回>/sentaku/）・科目別の過去問ページ
- 合格基準と補正のページ（kakomon/gokaku-kijun/）・2027年度試験の法改正のページ（kakomon/hokaisei/）
- サイト名・科目・説明文を差し替えた index.html / about.html など、sitemap.xml / manifest.webmanifest

本番の試験は次の2つの形式で行われる。
- 選択式：文中の空欄A〜Eに入る語句を、20の語句（①〜⑳）から選ぶ。8科目×1問（空欄5つ）
- 択一式：5つの選択肢（A〜E）から1つ選ぶ。7科目×10問
学習アプリでは、択一式は選択肢をA〜Eで表示し、選択式は空欄ごとに4つの候補（語群の番号つき）から選ぶ問題として出す。

資格マスター（shikaku-master.jp）の /sharoshi/ 配下に置く前提で、サイト内の住所はすべて basePath から始まる形に書き換える。

使い方:
  python3 tools/convert.py                    # 原稿（data/src）→ CSV
  python3 tools/build.py                      # dist/ に出力（確認用）
  python3 tools/build.py --out site/sharoshi  # 資格マスター本体の公開物に出力
  python3 tools/build.py --stats              # 正解の偏りなどの集計だけを表示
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
EXAM = CFG["examName"]                      # 社労士試験
EXAM_FULL = CFG["examFullName"]             # 社会保険労務士試験
ORIGIN = CFG["siteOrigin"].rstrip("/")
DOMAIN = ORIGIN.split("://", 1)[1]
BASE_PATH = CFG.get("basePath", "").rstrip("/")
ACCENT = CFG["theme"]["accent"]
FIELDS = CFG["fields"]
FIELD_NAME = {f["id"]: f["name"] for f in FIELDS}
FIELD_ORDER = [f["id"] for f in FIELDS]
FIELD_SLUG = {f["id"]: f["slug"] for f in FIELDS}
FIELD_AREA = {f["id"]: f["area"] for f in FIELDS}
AREAS = list(dict.fromkeys(FIELD_AREA[f] for f in FIELD_ORDER))
BLOCKS = CFG["takuitsuBlocks"]
SENTAKU_SUBJ = CFG["sentakuSubjects"]
TODAY = date.today().isoformat()
KAKO = "過去問形式"
EDITION_LABEL = CFG.get("editionLabel", "{year}年版").replace("{year}", str(CFG.get("editionYear", date.today().year + 1)))
LEVELS = ["基礎", "標準", "応用"]
LEVEL_NOTE = {"基礎": "条文・数字・用語を1つ知っていれば判断できる問題",
              "標準": "複数の知識を組み合わせて判断する問題",
              "応用": "事例を読んで判断する問題"}
SET_NAME = {1: "その1", 2: "その2", 3: "その3"}
OFFICIAL_URL = "https://www.sharosi-siken.or.jp/"
RESULTS_URL = "https://www.sharosi-siken.or.jp/results/"
MHLW_URL = "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/koyou_roudou/roudoukijun/roumushi/"
OPTS = "12345"
LETTERS = "ABCDE"
BLANK_KEYS = "ABCDE"
BLANK_ZEN = dict(zip("ABCDE", "ＡＢＣＤＥ"))
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
TAKU_N = sum(p["count"] for b in BLOCKS for p in b["parts"])   # 70
SEN_APP_DIFF = "本番の選択式は、空欄A〜Eの5つに対して共通の20の語句（①〜⑳）から選ぶ形式です。このサイトの問題ページでも本番と同じく20の語群を示していますが、学習アプリでは操作しやすいよう、空欄ごとに語群のうちの4つの候補（番号は語群と同じ）から選ぶ形にしています。アプリで解けても、本番は候補がしぼられていない分だけ難しくなる点に注意してください。"
TYPE_RE = re.compile(r"(正しいもの|誤っているもの)はどれか。$")

esc = html.escape


def letter(r: dict) -> str:
    return LETTERS[int(r["ans"]) - 1]


def q_type(r: dict) -> str:
    return "正" if r["stem"].endswith("正しいものはどれか。") else "誤"


# ---------------------------------------------------------------- 本番の科目（択一式の10問のまとまり）
def block_of_no(no: int) -> tuple[int, dict, int]:
    """過去問形式の通し番号（1〜70）→（科目の番号0〜6、科目、科目の中の問番号1〜10）。"""
    i = 0
    for bi, b in enumerate(BLOCKS):
        n = sum(p["count"] for p in b["parts"])
        if no <= i + n:
            return bi, b, no - i
        i += n
    raise ValueError(no)


def sentaku_subject(fid: str) -> str:
    for s in SENTAKU_SUBJ:
        if fid in s["fields"]:
            return s["name"]
    return FIELD_NAME[fid]


# ---------------------------------------------------------------- データ読込
def read_csv(name: str) -> list[dict]:
    p = DATA / name
    if not p.exists():
        return []
    with open(p, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for i, r in enumerate(rows, 2):
        if None in r or any(v is None for v in r.values()):
            raise SystemExit(f"{name}:{i} 列数が合いません")
        for k, v in r.items():
            if '"' in v:
                raise SystemExit(f"{name}:{i} の {k} に半角の二重引用符があります")
    return rows


def blank_words(r: dict, k: str) -> list[str]:
    return [w.strip() for w in r[k].split("/")]


def load() -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    ichi = read_csv("ichimon.csv")
    prac = read_csv("practice.csv")
    mock = read_csv("kakomon.csv")
    sen = read_csv("sentaku.csv")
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
            if not re.fullmatch(r"[1-5]", r["ans"]):
                errs.append(f"{kind} {key} の ans は 1〜5 の1つにしてください: {r['ans']}")
                continue
            if not TYPE_RE.search(r["stem"]):
                errs.append(f"{kind} {key} の問題文が「正しいものはどれか。」「誤っているものはどれか。」で終わっていません")
            if not r["explanation"].startswith(f"正解は{letter(r)}です。"):
                errs.append(f"{kind} {key} の解説が「正解は{letter(r)}です。」で始まっていません")
            # 解説では5つの選択肢すべてに触れる（「A 正しい。」「B 誤り。」の形）。正解の選択肢の判定が問題の種類と合うか
            for i, L in enumerate(LETTERS):
                m = re.search(rf"(?:^|。|\s){L} (正しい|誤り)。", r["explanation"])
                if not m:
                    errs.append(f"{kind} {key} の解説に選択肢{L}の説明がありません")
                    break
                is_ans = (i + 1) == int(r["ans"])
                want = ("正しい" if is_ans else "誤り") if q_type(r) == "正" else ("誤り" if is_ans else "正しい")
                if m.group(1) != want:
                    errs.append(f"{kind} {key} の選択肢{L}の判定（{m.group(1)}）が問題の種類と合いません")
        if kind == KAKO:
            for s in sorted({int(r["set"]) for r in rows}):
                srows = sorted([r for r in rows if int(r["set"]) == s], key=lambda r: int(r["no"]))
                if [int(r["no"]) for r in srows] != list(range(1, len(srows) + 1)):
                    errs.append(f"{KAKO} {SET_NAME[s]} の問題番号が1から連番になっていません")
                if len(srows) != TAKU_N:
                    errs.append(f"{KAKO} {SET_NAME[s]} は{len(srows)}問です（本番の択一式は{TAKU_N}問）")
                    continue
                want = [p["field"] for b in BLOCKS for p in b["parts"] for _ in range(p["count"])]
                got = [r["field"] for r in srows]
                for no, (w, g) in enumerate(zip(want, got), 1):
                    if w != g:
                        errs.append(f"{KAKO} {SET_NAME[s]} 問{no} の科目が本番の並び（{FIELD_NAME[w]}）と違います（{FIELD_NAME[g]}）")
                        break
    # 選択式
    for r in sen:
        key = f"選択式 {r['set']}-{r['no']}"
        if r["field"] not in FIELD_NAME:
            errs.append(f"{key} の field が不正")
        if not r.get("source"):
            errs.append(f"{key} の根拠が空です")
        marks = re.findall(r"［([ＡＢＣＤＥ])］", r["text"])
        if marks != list("ＡＢＣＤＥ"):
            errs.append(f"{key} の本文の空欄が［Ａ］〜［Ｅ］の順になっていません")
        words = []
        for k in BLANK_KEYS:
            w = blank_words(r, k)
            if len(w) != 4 or not all(w):
                errs.append(f"{key} の空欄{k}の語句は4つ（正解1つ・誤り3つ）にしてください")
            words += w
        if len(set(words)) != len(words):
            errs.append(f"{key} の語群に同じ語句があります")
    for s in sorted({int(r["set"]) for r in sen if r["set"] != "0"}):
        got = sorted(sentaku_subject(r["field"]) for r in sen if r["set"] == str(s))
        want = sorted(x["name"] for x in SENTAKU_SUBJ)
        if got != want:
            errs.append(f"選択式 {SET_NAME[s]} の科目が本番の8科目と合いません: {got}")
    if errs:
        raise SystemExit("\n".join(errs))
    return ichi, prac, mock, sen


# ---------------------------------------------------------------- 正解の偏りの検査
ABSOLUTE = r"一切|全く|いかなる場合も|例外なく|必ず"


def bias_report(prac: list[dict], mock: list[dict], ichi: list[dict], *, strict: bool) -> list[str]:
    lines, errs = [], []

    def one(label: str, rows: list[dict]) -> None:
        if not rows:
            return
        n = len(rows)
        pos = Counter(letter(r) for r in rows)
        typ = Counter(q_type(r) for r in rows)
        lines.append(f"{label}: {n}問（正しいもの {typ['正']}・誤っているもの {typ['誤']}）／正解 "
                     + " ".join(f"{L}:{pos.get(L, 0)}({pos.get(L, 0) / n:.0%})" for L in LETTERS))
        if n >= 20:
            for L in LETTERS:
                if not 0.14 <= pos.get(L, 0) / n <= 0.26:
                    errs.append(f"{label} の正解{L}の割合が {pos.get(L, 0) / n:.0%} です（目安 14〜26%）")
            if min(typ["正"], typ["誤"]) / n < 0.25:
                errs.append(f"{label} で「正しいもの」「誤っているもの」の問題の片方が25%未満です（{dict(typ)}）")
        run = 1
        for a, b in zip(rows, rows[1:]):
            run = run + 1 if a["ans"] == b["ans"] else 1
            if run >= 3:
                errs.append(f"{label} で同じ正解（{letter(b)}）が3問以上続いています（{b.get('no')}まで）")

    def length_bias(label: str, rows: list[dict]) -> None:
        """正解の選択肢だけが目立って長い（ほかの4つの平均の1.3倍超）問題が15%を超えないか。
        誤りの選択肢の言い切り（「一切」「必ず」など、常識だけで外せる手がかり）も数える。"""
        if not rows:
            return
        long_q, absolute = [], 0
        for r in rows:
            k = r["ans"]
            a = len(r[f"opt{k}"])
            w = [len(r[f"opt{j}"]) for j in OPTS if j != k]
            if a > 1.3 * sum(w) / len(w):
                long_q.append(r.get("no"))
            wrong = [j for j in OPTS if (j != k) == (q_type(r) == "正")]
            absolute += sum(1 for j in wrong if re.search(ABSOLUTE, r[f"opt{j}"]))
        share = len(long_q) / len(rows)
        lines.append(f"{label}: 正解だけが長い問題 {len(long_q)}問（{share:.0%}）・誤りの記述の言い切り（{ABSOLUTE}）{absolute}件")
        if share > 0.15:
            errs.append(f"{label} で正解だけが目立って長い問題が {share:.0%} あります（目安 15%以下）: {long_q[:30]}")
        if absolute > len(rows) * 0.05:
            errs.append(f"{label} で誤りの記述の言い切りが {absolute}件あります（目安 問題数の5%以下）")

    length_bias("実践演習", prac_sorted(prac))
    length_bias(KAKO, kako_sorted(mock))
    for s in sorted({int(r["set"]) for r in mock}):
        one(f"{KAKO} {SET_NAME.get(s, s)}", sorted([r for r in mock if int(r["set"]) == s], key=lambda r: int(r["no"])))
    one("実践演習（全体）", prac_sorted(prac))
    o = sum(1 for r in ichi if r["answer"] == "○")
    lines.append(f"一問一答: {len(ichi)}問（○ {o}・× {len(ichi) - o}）")
    for fid in FIELD_ORDER:
        rs = [r for r in ichi if r["field"] == fid]
        if rs:
            o2 = sum(1 for r in rs if r["answer"] == "○")
            lines.append(f"  一問一答 {fid}: {len(rs)}問（○{o2}・×{len(rs) - o2}）")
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
.sr-level{{display:inline-block;padding:0 .6em;border-radius:999px;font-size:.85em;font-weight:600;border:1px solid currentColor}}
.sr-level--0{{color:#4a7a52}}.sr-level--1{{color:{ACCENT}}}.sr-level--2{{color:#9a4c4c}}
.sr-type{{display:inline-block;margin-left:.4em;padding:0 .5em;border-radius:4px;background:{ACCENT};color:#fff;font-size:.85em;font-weight:700}}
.q-source{{margin-top:1em;font-size:.92em;color:var(--text2,#555)}}
.sr-table{{width:100%;border-collapse:collapse;font-size:.9em}}.sr-table th,.sr-table td{{padding:.4em .4em;border-bottom:1px solid #e5e5e5;text-align:left;vertical-align:top}}
.sr-blank{{display:inline-block;min-width:2.6em;padding:0 .4em;margin:0 .15em;border:1px solid currentColor;border-radius:4px;text-align:center;font-weight:700;color:{ACCENT}}}
.sr-words{{display:grid;grid-template-columns:repeat(auto-fill,minmax(10.5em,1fr));gap:.3em 1em;padding:0;list-style:none}}
.sr-fmt{{display:flex;gap:.5em;margin:.6em 0 1em;flex-wrap:wrap}}.sr-fmt a,.sr-fmt span{{padding:.35em 1em;border-radius:999px;border:1px solid {ACCENT};font-weight:600;text-decoration:none}}
.sr-fmt span{{background:{ACCENT};color:#fff}}.sr-fmt a{{color:{ACCENT}}}
.sr-pending{{display:inline-block;margin-left:.4em;padding:0 .5em;border-radius:4px;border:1px dashed #9a6b00;color:#7a5500;font-size:.85em;font-weight:700}}
.sr-pending-note{{padding:.6em .8em;border-left:4px solid #c9a227;background:#fdf8e6;font-size:.92em}}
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
      <a href="{p}kakomon/hokaisei/index.html">法改正</a>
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


def fmt_tabs(depth: int, current: str, taku_href: str, sen_href: str | None) -> str:
    """選択式・択一式の切り替え（アンダーライティングの級の切り替えと同じ考え方）。"""
    p = rel(depth)
    out = []
    for key, label, href in (("sentaku", "選択式", sen_href), ("taku", "択一式", taku_href)):
        if key == current:
            out.append(f'<span aria-current="page">{label}</span>')
        elif href:
            out.append(f'<a href="{p}{href}">{label}</a>')
    return f'<nav class="sr-fmt" aria-label="出題形式">{"".join(out)}</nav>'


def kakomon_band(depth: int, field: str) -> str:
    p = rel(depth)
    fname = FIELD_NAME[field]
    return f"""<aside class="q-block" aria-label="過去問対策">
<h2 class="q-h2">{esc(EXAM)}の過去問対策</h2>
<p>本番と同じ選択式・択一式の<strong>過去問形式の問題</strong>を、全問解説・根拠つきで無料公開しています。</p>
<ul>
<li><a href="{p}{field_path(field)}">{esc(EXAM)}の過去問（{esc(fname)}）</a></li>
<li><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・過去問形式の問題・勉強法）</a></li>
<li><a href="{p}kakomon/hokaisei/index.html">2027年度試験の法改正</a></li>
</ul>
</aside>"""


PENDING_RE = re.compile(r"2027年4月1日施行|2027-04-01施行")
PENDING_NOTE = ("基準日の確認待ち：この問題は2027年4月1日施行の改正を前提にしています。第59回試験の法令の基準日"
                "（例年4月中旬）は2026年12月時点で未発表のため、受験案内で基準日が発表されたら確認し、"
                "基準日が4月1日より前であれば差し替えます。")


def is_pending(r: dict) -> bool:
    """2027年4月1日施行の改正を前提にした問題か（解説・根拠・照合の記録で判定）。"""
    return any(PENDING_RE.search(r.get(k, "") or "") for k in ("explanation", "source", "text", "statement"))


def pending_badge(r: dict) -> str:
    return f'<span class="sr-pending" title="{esc(PENDING_NOTE)}">基準日の確認待ち</span>' if is_pending(r) else ""


def pending_html(r: dict) -> str:
    return f'<p class="sr-pending-note">{esc(PENDING_NOTE)}</p>' if is_pending(r) else ""


def level_badge(r: dict) -> str:
    lv = r.get("level", "")
    return f'<span class="sr-level sr-level--{LEVELS.index(lv)}" title="{esc(LEVEL_NOTE[lv])}">{esc(lv)}</span>' if lv in LEVELS else ""


def type_badge(r: dict) -> str:
    return f'<span class="sr-type">{"正しいもの" if q_type(r) == "正" else "誤っているもの"}</span>'


def source_html(r: dict) -> str:
    return f'<section class="q-source" aria-label="根拠"><h2 class="q-h2">根拠</h2><p>{esc(r["source"])}</p></section>' if r.get("source") else ""


def nl2br(s: str) -> str:
    return esc(s).replace("\n", "<br>\n")


def exp_html(s: str) -> str:
    """解説の「A 正しい。…」「B 誤り。…」を選択肢ごとの段落に分けて表示する。"""
    parts = re.split(r"(?<=。)\s*(?=[A-E] (?:正しい|誤り)。)", s)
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
    return f'<section class="q-block q-similar" aria-labelledby="q-similar-h"><h2 id="q-similar-h" class="q-h2">同じ科目の問題</h2><ul class="q-similar-list">{lis}</ul></section>'


def write(path: str, text: str) -> None:
    out = DIST / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")


def topic(stem: str) -> str:
    """問題文から論点（「〜に関する」の前など）を取り出す。"""
    t = re.sub(r"\s+", "", stem)
    t = TYPE_RE.sub("", t)
    m = re.match(r"^(.+?)(?:に関する次の記述|について|に関する|として|の説明で|のうち)", t)
    t = m.group(1) if m else t
    t = re.sub(r"^(次の|)", "", t)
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
    rows = ichi_sorted(ichi)
    excerpt = unique_excerpts(rows)
    list_label = "一問一答一覧"
    for i, r in enumerate(rows):
        depth = 4
        fname = FIELD_NAME[r["field"]]
        title = f"{EXAM} 一問一答「{excerpt[r['id']]}」（{fname}）｜{BRAND}"
        desc = f"{EXAM}（{EXAM_FULL}）の一問一答（{fname}）。{short(r['statement'], 80)} ○か×かを答え、解説と根拠を確認できます。"
        prev = (ichi_path(rows[i - 1]), short(rows[i - 1]["statement"], 26)) if i > 0 else None
        nxt = (ichi_path(rows[i + 1]), short(rows[i + 1]["statement"], 26)) if i + 1 < len(rows) else None
        sims = [(prac_path(p), p["stem"]) for p in prac_sorted(prac) if p["field"] == r["field"]][:4]
        crumbs = [(list_label, "q/ichimon/index.html"), (short(r['statement'], 30), None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("ichimon")}
<p class="q-meta-line">一問一答 · {esc(fname)}{pending_badge(r)}</p>
<h1 class="q-h1">{esc(EXAM)} 一問一答（{esc(fname)}）</h1>
{pending_html(r)}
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
    for fid in FIELD_ORDER:
        items = [r for r in rows if r["field"] == fid]
        if not items:
            continue
        lis = "".join(
            f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{ichi_path(r)}"><span class="q-similar-text">{esc(r["statement"])}</span></a></li>'
            for r in items)
        secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（{len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
    title = fit_title(f"{EXAM} 一問一答 {len(rows)}問", "科目別・解説つき", BRAND)
    desc = (f"{EXAM}の過去問対策に使える一問一答{len(rows)}問を科目別に掲載。"
            "労働基準法・健康保険法などの定めを1文ずつ○×で確認できます。全問解説・根拠つき・無料。")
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
<p class="site-page-note">試験日程・受験資格・受験手数料は、<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">社会保険労務士試験オフィシャルサイト</a>の受験案内で必ず確認してください。</p>
</section>"""


# ---------------------------------------------------------------- 択一式（実践演習・過去問形式）
def choice_opts(r: dict) -> str:
    return "".join(f'<li class="q-opt"><span class="q-opt-num">{L}</span> {esc(r["opt" + k])}</li>' for L, k in zip(LETTERS, OPTS))


def answer_html(r: dict) -> str:
    return f'<p>正答は <strong>{letter(r)}</strong> です。</p>'


def choice_page(r: dict, *, path: str, depth: int, mode: str, mode_label: str, anchor: str, list_href: str,
                list_label: str, h1: str, title: str, desc: str, prev, nxt, sims, crumbs=None, meta_extra: str = "",
                fmt: str = "") -> str:
    crumbs = crumbs or [(list_label, list_href), (h1, None)]
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs(mode)}
{fmt}
<p class="q-meta-line">{mode_label}{meta_extra} · 択一式 · {esc(FIELD_NAME[r['field']])} · {level_badge(r)} {type_badge(r)}{pending_badge(r)}</p>
<h1 class="q-h1">{esc(h1)}</h1>
{pending_html(r)}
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


# ---------------------------------------------------------------- 選択式
def word_group(r: dict) -> list[str]:
    """語群（20の語句）の並び。問題ごとに決まった順に並べる（正解の位置が空欄の順にならないように）。"""
    words = [w for k in BLANK_KEYS for w in blank_words(r, k)]
    return sorted(words, key=lambda w: hashlib.md5((r["text"][:40] + w).encode("utf-8")).hexdigest())


def blank_answers(r: dict) -> dict[str, int]:
    g = word_group(r)
    return {k: g.index(blank_words(r, k)[0]) for k in BLANK_KEYS}


def sen_text_html(r: dict) -> str:
    t = esc(r["text"])
    t = re.sub(r"［([ＡＢＣＤＥ])］", lambda m: f'<span class="sr-blank">{m.group(1)}</span>', t)
    return "".join(f"<p>{p}</p>" for p in t.split("\\n"))


def sen_words_html(r: dict) -> str:
    return '<ol class="sr-words">' + "".join(f"<li>{CIRCLED[i]} {esc(w)}</li>" for i, w in enumerate(word_group(r))) + "</ol>"


def sen_answer_html(r: dict) -> str:
    g = word_group(r)
    a = blank_answers(r)
    rows = "".join(f"<tr><th>{BLANK_ZEN[k]}</th><td>{CIRCLED[a[k]]} {esc(g[a[k]])}</td></tr>" for k in BLANK_KEYS)
    return f'<table class="sr-table"><tbody>{rows}</tbody></table>'


def sen_label(r: dict) -> str:
    return f"{sentaku_subject(r['field'])}"


def sen_path(r: dict) -> str:
    s = int(r["set"])
    return f"q/sentaku/s{int(r['no'])}/index.html" if s == 0 else f"kakomon/{s}/s{int(r['no'])}/index.html"


def sen_inline(depth: int, r: dict, title: str) -> str:
    return f"""<section class="q-block">
<h3 class="q-h2">{esc(title)}　{level_badge(r)}{pending_badge(r)}　<a href="{rel(depth)}{sen_path(r)}">問題ページ</a></h3>
<p>次の文中の空欄を、語群の中の最も適切な語句で埋め、完全な文章とせよ。</p>
<div class="q-stem">{sen_text_html(r)}</div>
<h4 class="q-h2">語群</h4>{sen_words_html(r)}
<details class="q-answer-acc"><summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body">{sen_answer_html(r)}<p>{nl2br(r['explanation'])}</p>{source_html(r)}</div></details>
</section>"""


def sentaku_page(r: dict, *, depth: int, path: str, h1: str, title: str, desc: str, crumbs, prev, nxt, mode: str,
                 fmt: str = "") -> str:
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs(mode)}
{fmt}
<p class="q-meta-line">選択式 · {esc(sentaku_subject(r['field']))} · {level_badge(r)}{pending_badge(r)}</p>
<h1 class="q-h1">{esc(h1)}</h1>
{pending_html(r)}
<section class="q-block" aria-labelledby="q-stem-h">
<h2 id="q-stem-h" class="q-h2">問題</h2>
<p>次の文中の空欄A〜Eを、語群（①〜⑳）の中の最も適切な語句で埋め、完全な文章とせよ。</p>
<div class="q-stem">{sen_text_html(r)}</div>
</section>
<section class="q-block" aria-labelledby="q-words-h"><h2 id="q-words-h" class="q-h2">語群</h2>{sen_words_html(r)}</section>
<details class="q-block q-answer-acc">
<summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body">
<section class="q-answer" aria-labelledby="q-ans-h"><h2 id="q-ans-h" class="q-h2">正答</h2>{sen_answer_html(r)}</section>
<section aria-labelledby="q-exp-h"><h2 id="q-exp-h" class="q-h2">解説</h2><div class="q-exp"><p>{nl2br(r['explanation'])}</p></div></section>
{source_html(r)}
</div>
</details>
<p class="site-page-note">{esc(SEN_APP_DIFF)}</p>
<section class="q-block"><h2 class="q-h2">選択式の採点</h2><p>空欄1つが1点で、1問（1科目）5点満点です。本番の合格基準には総得点のほかに科目ごとの基準点（原則3点）があり、1科目でも基準点に届かないと不合格になります。詳しくは<a href="{rel(depth)}kakomon/gokaku-kijun/index.html">合格基準と補正</a>をご覧ください。</p></section>
{seq_nav(depth, prev, nxt)}
{kakomon_band(depth, r['field']) if mode != "kakomon" else ""}
</main>
"""
    return head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth)


def build_sentaku(sen: list[dict]) -> None:
    for s in sorted({int(r["set"]) for r in sen}):
        rows = sorted([r for r in sen if int(r["set"]) == s], key=lambda r: int(r["no"]))
        for i, r in enumerate(rows):
            path = sen_path(r)
            depth = path.count("/")
            subj = sentaku_subject(r["field"])
            prev = (sen_path(rows[i - 1]), sen_label(rows[i - 1])) if i > 0 else None
            nxt = (sen_path(rows[i + 1]), sen_label(rows[i + 1])) if i + 1 < len(rows) else None
            if s == 0:
                h1 = f"{EXAM} 選択式の実践演習 第{int(r['no'])}問（{subj}）"
                crumbs = [("実践演習一覧", "q/practice/index.html"), (f"選択式 第{int(r['no'])}問", None)]
                write(path, sentaku_page(r, depth=depth, path=path, h1=h1, crumbs=crumbs, prev=prev, nxt=nxt, mode="practice",
                                         title=f"{EXAM} 選択式の実践演習 第{int(r['no'])}問（{subj}）｜{BRAND}",
                                         desc=f"{EXAM}の選択式の実践演習（{subj}）。{short(r['text'], 60)} 空欄5つの正答・解説・根拠つき。"))
            else:
                h1 = f"{EXAM} {KAKO}（{SET_NAME[s]}）選択式 問{int(r['no'])}（{subj}）"
                crumbs = [("過去問対策", "kakomon/index.html"), (f"{KAKO}（{SET_NAME[s]}）選択式", sen_set_path(s)), (f"選択式 問{int(r['no'])}", None)]
                write(path, sentaku_page(r, depth=depth, path=path, h1=h1, crumbs=crumbs, prev=prev, nxt=nxt, mode="kakomon",
                                         fmt=fmt_tabs(depth, "sentaku", set_path(s), sen_set_path(s)),
                                         title=f"{EXAM}の過去問形式（{SET_NAME[s]}）選択式 問{int(r['no'])}（{subj}）｜{BRAND}",
                                         desc=f"{EXAM}（{EXAM_FULL}）の過去問形式（{SET_NAME[s]}）選択式・{subj}。{short(r['text'], 50)} 正答・解説・根拠つき。"))


def build_practice(prac: list[dict], sen: list[dict]) -> None:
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
            desc=f"{EXAM}の実践演習 第{k}問（{fname}・択一式）。{short(r['stem'], 70)} 5つの選択肢・正答・解説・根拠を掲載。",
            prev=prev, nxt=nxt, sims=sims))
    path = "q/practice/index.html"
    depth = 2
    secs = []
    sp = sorted([r for r in sen if r["set"] == "0"], key=lambda r: int(r["no"]))
    if sp:
        lis = "".join(
            f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{sen_path(r)}"><span class="q-similar-text">選択式 第{r["no"]}問　{level_badge(r)}　{esc(sentaku_subject(r["field"]))}：{esc(short(r["text"], 60))}</span></a></li>'
            for r in sp)
        secs.append(f'<section class="q-block" id="sentaku"><h2 class="q-h2">選択式（{len(sp)}問）</h2><p class="site-page-note">文中の空欄A〜Eに入る語句を語群から選ぶ問題です。{esc(SEN_APP_DIFF)}</p><ul class="q-similar-list">{lis}</ul></section>')
    for fid in FIELD_ORDER:
        items = [r for r in rows if r["field"] == fid]
        if not items:
            continue
        lis = "".join(
            f'<li class="q-similar-item"><a class="q-similar-card" href="{rel(depth)}{prac_path(r)}"><span class="q-similar-text">第{r["no"]}問　{level_badge(r)}　{esc(r["stem"])}</span></a></li>'
            for r in items)
        secs.append(f'<section class="q-block" id="{fid}"><h2 class="q-h2">{esc(FIELD_NAME[fid])}（択一式 {len(items)}問）</h2><ul class="q-similar-list">{lis}</ul></section>')
    title = fit_title(f"{EXAM} 実践演習 {len(rows) + len(sp)}問", "択一式・選択式・科目別・解説つき", BRAND)
    desc = (f"{EXAM}の過去問対策に使える実践演習を科目別に掲載。5つの選択肢から1つ選ぶ択一式{len(rows)}問と、"
            f"空欄に語句を選ぶ選択式{len(sp)}問。全問に解説と根拠（条文番号など）つき・無料。")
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


def sen_set_path(s: int) -> str:
    return f"kakomon/{s}/sentaku/index.html"


def kako_path(r: dict) -> str:
    return f"kakomon/{int(r['set'])}/q{int(r['no']):02d}/index.html"


def field_path(fid: str) -> str:
    return f"kakomon/{FIELD_SLUG[fid]}/index.html"


def kako_label(r: dict) -> str:
    _, b, k = block_of_no(int(r["no"]))
    return f"{SET_NAME[int(r['set'])]} 択一式 {b['short']} 問{k}"


def field_points() -> dict[str, list[str]]:
    p = DATA / "points.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def kako_items(depth: int, rows: list[dict], with_set: bool = False) -> str:
    p = rel(depth)
    return "".join(
        f'<li class="q-similar-item"><a class="q-similar-card" href="{p}{kako_path(r)}"><span class="q-similar-text">'
        f'{kako_label(r) if with_set else "問" + str(block_of_no(int(r["no"]))[2])}　{level_badge(r)}{pending_badge(r)}　{esc(r["stem"])}</span></a></li>'
        for r in rows)


def kako_inline(depth: int, r: dict) -> str:
    return f"""<section class="q-block">
<h3 class="q-h2">{esc(kako_label(r))}　{level_badge(r)} {type_badge(r)}{pending_badge(r)}　<a href="{rel(depth)}{kako_path(r)}">{esc(topic(r['stem']))}</a></h3>
<div class="q-stem"><p>{esc(r['stem'])}</p></div>
<ol class="q-opts" style="list-style:none;padding-left:0">{choice_opts(r)}</ol>
<details class="q-answer-acc"><summary class="q-answer-acc-summary">正答・解説を表示</summary>
<div class="q-answer-acc-body">{answer_html(r)}{exp_html(r['explanation'])}{source_html(r)}</div></details>
</section>"""


def build_kakomon_questions(mock: list[dict], prac: list[dict], sen: list[dict]) -> None:
    for s in sorted({int(r["set"]) for r in mock}):
        rows = kako_sorted([r for r in mock if int(r["set"]) == s])
        for i, r in enumerate(rows):
            fid = r["field"]
            fname = FIELD_NAME[fid]
            _, b, k = block_of_no(int(r["no"]))
            path = kako_path(r)
            depth = path.count("/")
            h1 = f"{EXAM} {KAKO}（{SET_NAME[s]}）択一式 {b['short']} 問{k}"
            prev = (kako_path(rows[i - 1]), f"問{block_of_no(int(rows[i - 1]['no']))[2]}") if i > 0 else None
            nxt = (kako_path(rows[i + 1]), f"問{block_of_no(int(rows[i + 1]['no']))[2]}") if i + 1 < len(rows) else None
            sims = [(kako_path(m), f"{kako_label(m)}　{m['stem']}") for m in kako_sorted(mock) if m["field"] == fid and m is not r][:3]
            sims += [(prac_path(m), f"実践演習　{m['stem']}") for m in prac_sorted(prac) if m["field"] == fid][:2]
            crumbs = [("過去問対策", "kakomon/index.html"), (f"{KAKO}（{SET_NAME[s]}）択一式", set_path(s)), (f"{b['short']} 問{k}", None)]
            has_sen = any(int(x["set"]) == s for x in sen)
            write(path, choice_page(
                r, path=path, depth=depth, mode="kakomon", mode_label=KAKO, anchor="past",
                list_href=set_path(s), list_label=f"{KAKO}（{SET_NAME[s]}）", h1=h1, meta_extra=f"（{SET_NAME[s]}）",
                fmt=fmt_tabs(depth, "taku", set_path(s), sen_set_path(s) if has_sen else None),
                title=f"{EXAM}の過去問形式（{SET_NAME[s]}）択一式 {b['short']} 問{k}：{topic(r['stem'])}｜{BRAND}",
                desc=f"{EXAM}（{EXAM_FULL}）の過去問形式（{SET_NAME[s]}）択一式・{fname}。{short(r['stem'], 60)} 正答・解説・根拠つき。",
                prev=prev, nxt=nxt, sims=sims, crumbs=crumbs))


def block_table(rows: list[dict]) -> str:
    trs = []
    for bi, b in enumerate(BLOCKS):
        rs = [r for r in rows if block_of_no(int(r["no"]))[0] == bi]
        if not rs:
            continue
        parts = "・".join(f"{FIELD_NAME[p['field']]}{p['count']}問" for p in b["parts"])
        trs.append(f"<tr><th>{esc(b['name'])}</th><td>{len(rs)}問</td><td>{esc(parts)}</td><td>10点中4点</td></tr>")
    return (f'<table class="sr-table"><thead><tr><th>科目</th><th>問題数</th><th>内訳</th><th>科目の基準点（原則）</th></tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table>')


def build_kakomon_sets(mock: list[dict], sen: list[dict]) -> None:
    sets = sorted({int(r["set"]) for r in mock})
    for s in sets:
        rows = kako_sorted([r for r in mock if int(r["set"]) == s])
        srows = sorted([r for r in sen if r["set"] == str(s)], key=lambda r: int(r["no"]))
        has_sen = bool(srows)
        # 択一式の一覧
        path = set_path(s)
        depth = path.count("/")
        p = rel(depth)
        typ = Counter(q_type(r) for r in rows)
        title = f"{EXAM}の過去問形式（{SET_NAME[s]}）択一式 全{len(rows)}問｜本番と同じ7科目×10問・解説つき｜{BRAND}"
        desc = (f"{EXAM}（{EXAM_FULL}）の過去問形式の問題（{SET_NAME[s]}）。本番と同じ7科目×10問の択一式{len(rows)}問を、"
                f"5つの選択肢から1つ選ぶ形式で掲載。正答・解説・根拠（条文番号）つき。")
        secs = []
        for bi, b in enumerate(BLOCKS):
            items = [r for r in rows if block_of_no(int(r["no"]))[0] == bi]
            secs.append(f'<section class="q-block"><h2 class="q-h2">{esc(b["name"])}（{len(items)}問）</h2><ul class="q-similar-list">{kako_items(depth, items)}</ul></section>')
        others = "".join(f'<li><a href="{p}{set_path(o)}">{KAKO}（{SET_NAME[o]}）</a></li>' for o in sets if o != s)
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{KAKO}（{SET_NAME[s]}）択一式", None)]
        item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問形式（{SET_NAME[s]}）択一式", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": f"{kako_label(r)} {topic(r['stem'])}",
             "url": f"{ORIGIN}/{kako_path(r)}".replace("/index.html", "/")} for i, r in enumerate(rows)]}
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
{fmt_tabs(depth, "taku", path, sen_set_path(s) if has_sen else None)}
<h1 class="q-h1">{esc(EXAM)}の過去問形式（{SET_NAME[s]}）択一式</h1>
<p>{esc(desc)} 問題は編集部が作成したオリジナル問題で、実際の試験問題（過去問）ではありません。</p>
<div class="q-solve-cta-actions" style="margin:16px 0 24px">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past">学習アプリで{SET_NAME[s]}を通して解く ▶</a>
</div>
<section class="q-block"><h2 class="q-h2">問題の構成と合格の目安</h2>
{block_table(rows)}
<p>「正しいものはどれか」が{typ['正']}問、「誤っているものはどれか」が{typ['誤']}問です。本番の択一式は1問1点・70点満点で、合格基準は総得点と科目ごとの基準点（原則10点中4点）の両方で判定されます（第58回は総得点47点以上かつ各科目4点以上）。<a href="{p}kakomon/gokaku-kijun/index.html">合格基準と補正のしくみ</a></p>
<p class="site-page-note">本番では、労災保険法・雇用保険法の科目の問8〜問10（計6問）が労働保険徴収法から出題されます。このサイトの回もこの並びにしています。学習アプリでは「回を選ぶ」で{SET_NAME[s]}（択一式）を選び、出題数「全問」・出題順「番号順」にすると本番と同じ順に解けます。</p>
</section>
{''.join(secs)}
<section class="q-block"><h2 class="q-h2">ほかの回</h2><ul>{others}<li><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（公開状況・勉強法）</a></li></ul></section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs, extra_ld=[item_ld]) + body + foot(depth))
        if not has_sen:
            continue
        # 選択式の一覧
        path = sen_set_path(s)
        depth = path.count("/")
        p = rel(depth)
        title = f"{EXAM}の過去問形式（{SET_NAME[s]}）選択式 全{len(srows)}問｜空欄補充・語群つき・解説つき｜{BRAND}"
        desc = (f"{EXAM}（{EXAM_FULL}）の過去問形式の問題（{SET_NAME[s]}）選択式。本番と同じ8科目×1問（空欄A〜Eの5つ・計40点）を、"
                f"語群（①〜⑳）から選ぶ形式で掲載。正答・解説・根拠つき。")
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{KAKO}（{SET_NAME[s]}）選択式", None)]
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
{fmt_tabs(depth, "sentaku", set_path(s), path)}
<h1 class="q-h1">{esc(EXAM)}の過去問形式（{SET_NAME[s]}）選択式</h1>
<p>{esc(desc)} 問題は編集部が作成したオリジナル問題で、実際の試験問題（過去問）ではありません。</p>
<section class="q-block"><h2 class="q-h2">選択式の採点と合格基準</h2>
<p>空欄1つが1点、1科目5点・8科目で40点満点です。合格基準は総得点と科目ごとの基準点（原則3点）の両方で判定され、1科目でも基準点に届かないと不合格になります（第58回は総得点25点以上かつ各科目3点以上、ただし雇用保険法は2点以上）。<a href="{p}kakomon/gokaku-kijun/index.html">合格基準と補正のしくみ</a></p>
<p class="site-page-note">選択式では労働保険徴収法からの出題はありません。労務管理その他の労働に関する一般常識と社会保険に関する一般常識は、選択式では別々の科目（各1問）です。学習アプリでは「回を選ぶ」で{SET_NAME[s]}（選択式）を選ぶと解けます。</p>
<p class="site-page-note">{esc(SEN_APP_DIFF)}</p>
</section>
{''.join(sen_inline(depth, r, f"問{int(r['no'])}　{sentaku_subject(r['field'])}") for r in srows)}
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


def build_kakomon_fields(mock: list[dict], prac: list[dict], ichi: list[dict], sen: list[dict]) -> None:
    points = field_points()
    for fid in FIELD_ORDER:
        fname = FIELD_NAME[fid]
        rows = kako_sorted([r for r in mock if r["field"] == fid])
        srows = [r for r in sen if r["set"] != "0" and r["field"] == fid]
        if not rows and not srows:
            continue
        path = field_path(fid)
        depth = path.count("/")
        p = rel(depth)
        n_p = sum(1 for r in prac if r["field"] == fid)
        n_i = sum(1 for r in ichi if r["field"] == fid)
        title = fit_title(f"{EXAM}の過去問（{fname}）", "問題と解説・要点まとめ", BRAND)
        desc = fit_desc(f"{EXAM}の過去問（{fname}）の対策。本番と同じ形式の択一式{len(rows)}問・選択式{len(srows)}問を"
                        "正答・解説・根拠（条文番号）つきで掲載し、要点もまとめています。",
                        f"{EXAM}の過去問（{fname}）の対策。択一式{len(rows)}問・選択式{len(srows)}問を"
                        "正答・解説・根拠つきで掲載し、要点もまとめています。")
        pts = "".join(f"<li>{esc(t)}</li>" for t in points.get(fid, []))
        pts_html = f'<section class="q-block" aria-labelledby="k-pt"><h2 id="k-pt" class="q-h2">{esc(fname)}の要点</h2><ul>{pts}</ul></section>' if pts else ""
        others = "".join(f'<li><a href="{p}{field_path(o)}">{esc(EXAM)}の過去問（{esc(FIELD_NAME[o])}）</a></li>'
                         for o in FIELD_ORDER if o != fid)
        crumbs = [("過去問対策", "kakomon/index.html"), (f"{fname}の過去問", None)]
        sen_html = "".join(sen_inline(depth, r, f"{SET_NAME[int(r['set'])]} 選択式 問{int(r['no'])}") for r in srows)
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の過去問（{esc(fname)}）</h1>
<p>{esc(EXAM_FULL)}の「{esc(fname)}」について、本番と同じ形式で作った<strong>過去問形式の問題</strong>と、押さえておきたい要点をまとめています。問題は編集部が作成したオリジナル問題です。実際の過去問の公開状況は<a href="{p}kakomon/index.html#k-ans">過去問対策のページ</a>にまとめています。</p>
{pts_html}
{f'<section aria-labelledby="k-s"><h2 id="k-s" class="q-h2">{esc(fname)}の選択式（{len(srows)}問）</h2>{sen_html}</section>' if srows else ''}
<section aria-labelledby="k-q">
<h2 id="k-q" class="q-h2">{esc(fname)}の択一式（{len(rows)}問）</h2>
{''.join(kako_inline(depth, r) for r in rows)}
</section>
<section class="q-block" aria-labelledby="k-more">
<h2 id="k-more" class="q-h2">この科目をさらに演習する</h2>
<ul>
<li><a href="{p}q/practice/index.html#{fid}">実践演習（{esc(fname)}・{n_p}問）</a></li>
<li><a href="{p}q/ichimon/index.html#{fid}">一問一答（{esc(fname)}・{n_i}問）</a></li>
<li><a href="{p}index.html#past">学習アプリで過去問形式の問題を続けて解く</a>（間違えた問題は「復習」で解き直せます）</li>
</ul>
</section>
<section class="q-block" aria-labelledby="k-oth">
<h2 id="k-oth" class="q-h2">ほかの科目の過去問</h2>
<ul>{others}</ul>
<p><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策（全科目・勉強法・よくある質問）</a>・<a href="{p}kakomon/hokaisei/index.html">2027年度試験の法改正</a></p>
</section>
</main>
"""
        write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 合格基準・法改正（一次資料にもとづく固定の内容）
KIJUN_ROWS = [
    # 回, 年度, 選択式総得点, 選択式の科目の例外, 択一式総得点, 択一式の科目の例外, 合格率
    ("第58回", "2026年度", "25点", "雇用保険法 2点", "47点", "なし（全科目4点）", "9.3％"),
    ("第57回", "2025年度", "22点", "労災保険法・労働に関する一般常識・社会保険に関する一般常識 2点", "42点", "雇用保険法 3点", "5.5％"),
    ("第56回", "2024年度", "25点", "労働に関する一般常識 2点", "44点", "なし（全科目4点）", "6.9％"),
]
KIJUN_SRC = ("厚生労働省「第57回社会保険労務士試験の合格者発表」（2025年10月）参考1「社会保険労務士試験の合格基準の考え方について」・"
             "参考2「第57回（令和７年度）社会保険労務士試験の合格基準について」（第56回の基準は同資料の「昨年度実績」欄）、"
             "試験センター「第58回（令和８年度）社会保険労務士試験の合格基準及び正答」（2026年10月1日）・"
             "厚生労働省「第58回社会保険労務士試験の合格者発表」（2026年10月1日）")


def build_kijun_page() -> None:
    path = "kakomon/gokaku-kijun/index.html"
    depth = path.count("/")
    p = rel(depth)
    title = f"{EXAM}の合格基準と補正｜選択式・択一式の基準点の推移（第56回〜第58回）｜{BRAND}"
    desc = (f"{EXAM}（{EXAM_FULL}）の合格基準を一次資料で解説。選択式・択一式それぞれの総得点と科目ごとの基準点、"
            f"毎年の補正のしくみ、第56回〜第58回の基準点と合格率をまとめています。")
    trs = "".join(f"<tr><th>{a}（{b}）</th><td>{c}以上</td><td>{esc(d)}</td><td>{e}以上</td><td>{esc(f)}</td><td>{g}</td></tr>"
                  for a, b, c, d, e, f, g in KIJUN_ROWS)
    crumbs = [("過去問対策", "kakomon/index.html"), ("合格基準と補正", None)]
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}の合格基準と補正</h1>
<section class="q-block"><h2 class="q-h2">結論：総得点と科目ごとの基準点の両方を満たす必要があります</h2>
<ul>
<li>選択式（40点満点）と択一式（70点満点）の<strong>それぞれ</strong>に、総得点の基準点と<strong>科目ごとの基準点</strong>があります。どれか1つでも届かないと不合格です。</li>
<li>本来の基準は、選択式が総得点28点以上かつ各科目3点以上、択一式が総得点49点以上かつ各科目4点以上（どちらも満点の7割）です。</li>
<li>試験の難易度に差が出るため、毎年、平均点や得点の分布をもとに<strong>補正</strong>されます。基準点は合格発表日に公表されます。</li>
</ul></section>
<section class="q-block"><h2 class="q-h2">最近の合格基準</h2>
<table class="sr-table"><thead><tr><th>回</th><th>選択式 総得点</th><th>選択式 科目の基準点の例外（ほかは3点）</th><th>択一式 総得点</th><th>択一式 科目の基準点の例外（ほかは4点）</th><th>合格率</th></tr></thead><tbody>{trs}</tbody></table>
<p class="site-page-note">出典：{esc(KIJUN_SRC)}</p></section>
<section class="q-block"><h2 class="q-h2">補正のしくみ（厚生労働省「合格基準の考え方」）</h2>
<ol>
<li><strong>総得点の補正</strong>：選択式・択一式それぞれの総得点の平均点と前年度の平均点との差（小数点第1位まで算出して四捨五入）に応じて、前年度の合格基準点を上げ下げします。</li>
<li><strong>科目の基準点の補正</strong>：科目ごとの基準点（選択式3点・択一式4点）以上の人の割合が5割に満たない科目は、基準点を引き下げます。ただし、引き下げた基準点以上の人の割合が7割以上になる場合や、引き下げた基準点が選択式で0点・択一式で2点以下になる場合は、原則として引き下げません。</li>
<li>科目の基準点の引き下げを2科目以上行い、合格率が例年より高くなるとき（おおむね10％が目安）は、総得点の基準点を1点足し上げます。</li>
</ol>
<p>たとえば第57回は、選択式の平均点が前年度より2.6点、択一式の平均点が2.2点下がり、総得点の基準点がそれぞれ22点・42点に下がりました。</p>
</section>
<section class="q-block"><h2 class="q-h2">対策のポイント</h2>
<ul>
<li>選択式は1科目5点しかないため、1つの科目で2問落とすと基準点（3点）に届きません。<strong>全科目で3点を確実に取る</strong>ことが合否を分けます。→ <a href="{p}q/practice/index.html#sentaku">選択式の実践演習</a></li>
<li>択一式は総得点の基準点が高く、科目の基準点（4点）も満たす必要があります。苦手科目をつくらないよう、<a href="{p}kakomon/index.html#k-field">科目別の過去問ページ</a>で偏りなく演習してください。</li>
</ul></section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# 2027年度試験の法改正（e-Gov 法令API の改正履歴と厚生労働省の資料で確認した内容）
HOKAISEI = [
    ("労災保険法・労働基準法・労働保険徴収法",
     "労働者災害補償保険法等の一部を改正する法律（令和8年法律第60号）",
     "2027年4月1日（一部は公布日の2026年7月17日、適用事業の暫定措置の廃止などは公布から5年以内の政令で定める日）",
     ["遺族補償年金などを受けられる遺族のうち、夫について課されていた「60歳以上又は一定の障害」の要件を削除（労災保険法第16条の2）",
      "遺族が1人の場合の遺族補償年金の額を、一律で給付基礎日額の175日分に（55歳以上の妻などの特例を廃止。労災保険法第16条の3・別表第1）",
      "業務災害かどうかの判断が難しい疾病として政令で定めるものについて、療養補償給付などの時効を2年から5年に（労災保険法第42条、労働基準法第115条）",
      "特別加入団体の承認の要件を法律で定め、改善命令の仕組みを設ける（労災保険法第35条）"],
     "厚生労働省 労働基準局長通知「労働者災害補償保険法等の一部を改正する法律の公布について」（基発0717第2号、2026年7月17日）"),
    ("労働安全衛生法",
     "労働安全衛生法及び作業環境測定法の一部を改正する法律（令和7年法律第33号）",
     "段階的に施行（2026年1月1日・4月1日・10月1日、2027年1月1日・4月1日など。2028年4月1日施行の部分は2027年度試験の範囲外）",
     ["作業に従事する役員等（作業従事役員等）も、労働者と同一の場所で特別の教育が必要な業務に就くときは、その教育を受けなければならない（第59条第4項。2027年4月1日施行）",
      "このほか、個人事業者などへの安全衛生対策の拡大、化学物質による健康障害の防止対策の強化など（施行日ごとの内容は、問題にするときに条文で確認します）",
      "ストレスチェックは、産業医の選任義務のない事業場（常時50人未満）では当分の間努力義務のまま（附則第4条。2027年4月15日時点）"],
     "e-Gov法令検索 労働安全衛生法の改正履歴"),
    ("労働施策総合推進法・男女雇用機会均等法・育児介護休業法など（一般常識）",
     "労働施策の総合的な推進並びに労働者の雇用の安定及び職業生活の充実等に関する法律等の一部を改正する法律（令和7年法律第63号）",
     "2026年10月1日（e-Gov の改正履歴による）",
     ["一般常識の範囲の複数の法律（労働施策総合推進法・均等法・育児介護休業法・女性活躍推進法・パートタイム・有期雇用労働法・障害者雇用促進法・社会保険労務士法）が改正"],
     "e-Gov法令検索 各法律の改正履歴"),
    ("健康保険法・国民健康保険法・高齢者医療確保法・船員保険法",
     "健康保険法等の一部を改正する法律（令和8年法律第31号）",
     "2027年4月1日（ただし、高額療養費の考慮事項は2026年8月1日、一部保険外療養は2027年3月1日、公布後2年・5年以内の政令で定める日の部分は範囲外）",
     ["OTC医薬品との代替性が特に高い薬剤を使う療養について、薬剤費の一部を保険給付の対象外とする「一部保険外療養」を創設し、保険外併用療養費の対象とする（第63条第2項第6号・第86条。2027年3月1日施行）",
      "高額療養費の支給要件などを定める際に、長期療養者の家計への影響を考慮することを法律で明確化（2026年8月施行）",
      "国民健康保険の子どもの均等割保険料の軽減を、未就学児から高校生年代までに拡充",
      "全国健康保険協会の保健事業に関する責務の明確化（公布日施行）"],
     "厚生労働省「健康保険法等の一部を改正する法律（令和８年法律第31号）の概要」"),
    ("厚生年金保険法・国民年金法・健康保険法（年金制度改正法）",
     "社会経済の変化を踏まえた年金制度の機能強化のための国民年金法等の一部を改正する等の法律（令和7年法律第74号）",
     "原則2026年4月1日。2026年10月1日・12月1日施行の部分あり（2027年4月15日時点の本文で確認）",
     ["在職老齢年金の支給停止調整額を、法律上の額で48万円から62万円に引き上げ（厚生年金保険法第46条第3項。2026年4月施行。物価変動率等による改定あり）",
      "短時間労働者の健康保険・厚生年金保険の適用要件のうち、報酬の月額8.8万円以上の要件（いわゆる賃金要件）を削除（健康保険法第3条第1項第9号・厚生年金保険法第12条第5号。2026年10月1日施行。e-Gov の時点指定の本文で確認）",
      "離婚時の年金分割（合意分割）の請求期限を、離婚等をしたときから2年から5年に延長（厚生年金保険法第78条の2。2026年4月1日施行。施行日前の離婚等は経過措置で従前の2年：同法律附則第10条）",
      "【2027年度試験の範囲外】標準報酬月額の上限の引き上げ（68万円は2027年9月）、短時間労働者の企業規模要件の段階的撤廃（2027年10月〜）、遺族年金の見直し（2028年4月）",
      "【2027年度試験の範囲外（基準日より後の改正）】遺族厚生年金の中高齢寡婦加算の段階的な見直し（縮小）。遺族年金の見直しの一部として2028年4月1日から（厚生年金保険法第62条の改正）。2027年度試験の問題は、改正前の第62条（遺族基礎年金の額の4分の3を加算）で解答します"],
     "厚生労働省年金局「社会経済の変化を踏まえた年金制度の機能強化のための国民年金法等の一部を改正する等の法律（令和７年法律第74号）の概要等」"),
    ("雇用保険法",
     "（2026年4月10日より後、2027年4月1日までに施行される改正は、船員法等の一部を改正する法律（令和7年法律第32号、2026年5月13日施行）のみ）",
     "週10時間以上の労働者への適用拡大（雇用保険法等の一部を改正する法律（令和6年法律第26号））は2028年10月1日施行で、2027年度試験の範囲外",
     [],
     "e-Gov法令検索 雇用保険法の改正履歴"),
]


def build_hokaisei_page() -> None:
    path = "kakomon/hokaisei/index.html"
    depth = path.count("/")
    p = rel(depth)
    title = f"{EXAM} 2027年度（第59回）試験の法改正｜出題範囲に入る改正と範囲外の改正｜{BRAND}"
    desc = (f"{EXAM}（{EXAM_FULL}）の2027年度試験に関係する法改正を、施行日とあわせて一覧にしました。"
            f"労災保険の遺族補償年金の見直し（2027年4月施行）、健康保険の一部保険外療養、年金制度改正法など。")
    secs = []
    for subj, law, when, items, src in HOKAISEI:
        lis = "".join(f"<li>{esc(x)}</li>" for x in items)
        secs.append(f"""<section class="q-block"><h3 class="q-h2">{esc(subj)}</h3>
<p><strong>{esc(law)}</strong></p><p>施行日：{esc(when)}</p>{f'<ul>{lis}</ul>' if lis else ''}
<p class="site-page-note">確認した資料：{esc(src)}</p></section>""")
    crumbs = [("過去問対策", "kakomon/index.html"), ("2027年度試験の法改正", None)]
    body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)} 2027年度（第59回）試験の法改正</h1>
<p class="q-meta-line">最終更新：{date.today().year}年{date.today().month}月{date.today().day}日</p>
<section class="q-block"><h2 class="q-h2">出題の基準になる日</h2>
<p>社労士試験の問題は、試験の実施について厚生労働大臣が官報で公示した日に施行されている法令で解答します（第57回は2025年4月11日、第58回は2026年4月10日）。第59回（2027年度）の基準日は2026年12月時点で発表されていません。例年どおり4月中旬であれば、<strong>2027年4月1日に施行される改正は出題の範囲に入ります</strong>。</p>
<p>このサイトの問題は、2027年4月15日時点で施行されている法令（e-Gov法令検索で時点を指定して取得した本文）で作っています。基準日が発表されたら、この前提を確認して必要な修正を行います。</p>
<p class="site-page-note">出典：厚生労働省告示「第57回社会保険労務士試験の実施について」（2025年4月11日）、試験センター「第58回（令和８年度）社会保険労務士試験 受験案内」・第58回試験問題の注意書き</p>
</section>
<section aria-labelledby="h-list"><h2 id="h-list" class="q-h2">科目ごとの主な改正</h2>
{''.join(secs)}
</section>
<section class="q-block"><h2 class="q-h2">注意</h2>
<ul>
<li>2026年12月より後に成立する法律で、基準日までに施行されるものは、この一覧に含まれていません。</li>
<li>年金額・保険料額・雇用保険の基本手当日額の上限などの毎年度改定される額は、このサイトでは原則として問題にしていません（2027年度の額は2026年12月時点で未確定のため）。</li>
</ul></section>
<section class="q-block"><h2 class="q-h2">関連ページ</h2><ul>
<li><a href="{p}kakomon/index.html">{esc(EXAM)}の過去問対策</a></li>
<li><a href="{p}kakomon/{FIELD_SLUG['r03']}/index.html">労災保険法の過去問（遺族補償年金の改正を反映）</a></li>
<li><a href="{p}kakomon/gokaku-kijun/index.html">合格基準と補正</a></li>
</ul></section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=crumbs) + body + foot(depth))


# ---------------------------------------------------------------- 過去問対策の入口（「過去問」で検索する人向け）
# ---------------------------------------------------------------- 年度別の過去問ページ（kakomon/r03/〜）
PAST = json.loads((DATA / "past_exams.json").read_text(encoding="utf-8"))
YEARS = PAST["years"]
SUBJ_FIELDS = [(["r01", "r02"], "労働基準法及び労働安全衛生法"), (["r03"], "労働者災害補償保険法"), (["r04"], "雇用保険法"),
               (["r05"], "労働保険徴収法"), (["r06"], "労務管理その他の労働に関する一般常識"),
               (["r07"], "社会保険に関する一般常識"), (["r08"], "健康保険法"), (["r09"], "厚生年金保険法"), (["r10"], "国民年金法")]


def year_path(y: dict) -> str:
    return f"kakomon/{y['slug']}/index.html"


def year_label(y: dict) -> str:
    return f"{y['nendo']}（{y['kai']}）"


def field_links(depth: int, fids: list[str], mock: list[dict], prac: list[dict], ichi: list[dict]) -> str:
    p = rel(depth)
    out = []
    for f in fids:
        out.append(f'<a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}の過去問形式（{sum(1 for r in mock if r["field"] == f)}問）</a>'
                   f'・<a href="{p}q/practice/index.html#{f}">実践演習（{sum(1 for r in prac if r["field"] == f)}問）</a>'
                   f'・<a href="{p}q/ichimon/index.html#{f}">一問一答（{sum(1 for r in ichi if r["field"] == f)}問）</a>')
    return "<br>".join(out)


def build_year_pages(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
    for y in YEARS:
        path = year_path(y)
        depth = path.count("/")
        p = rel(depth)
        lab = year_label(y)
        title = f"{EXAM} {lab}の過去問｜合格率・合格基準と出題の論点｜{BRAND}"
        desc = fit_desc(f"{EXAM}の過去問（{lab}・{y['date'][:5]}実施）。受験者{y['exam']}・合格率{y['rate']}、"
                        f"選択式{y['sentaku'][0]}・択一式{y['takuitsu'][0]}の合格基準と補正を厚生労働省の発表で確認。出題の論点と過去問形式の問題つき。",
                        f"{EXAM}の過去問（{lab}）。合格率{y['rate']}、選択式{y['sentaku'][0]}・択一式{y['takuitsu'][0]}の合格基準と補正、"
                        "出題の論点と過去問形式の問題をまとめました。")
        crumbs = [("過去問対策", "kakomon/index.html"), (lab, None)]
        pr = y["problems"]
        if pr["status"] == "listed":
            prob = ("<p>試験問題は、試験日の翌日に試験センターの「合格発表」のページに掲載され、合格基準と正答は合格発表日に掲載されました。</p><ul>"
                    + "".join(f'<li><a href="{u}" target="_blank" rel="noopener">{esc(t)}</a></li>' for t, u in pr["links"])
                    + f'<li><a href="{RESULTS_URL}" target="_blank" rel="noopener">合格発表のページ（試験センター）</a></li></ul>')
        elif pr["status"] == "server":
            prob = (f"<p>{esc(pr['note'])}</p><ul>"
                    + "".join(f'<li><a href="{u}" target="_blank" rel="noopener">{esc(t)}</a></li>' for t, u in pr["links"])
                    + "</ul><p class=\"site-page-note\">試験センターのページから案内されていないファイルのため、予告なく見られなくなることがあります。正答は公開されていません。</p>")
        else:
            prob = f"<p>{esc(pr['note'])}</p>"
        prob += "<p class=\"site-page-note\">試験センターのサイトには、試験問題の転載・二次利用の条件は書かれていません。このページには試験問題の本文は載せていません。</p>"
        if y["topics"]:
            rows = "".join(
                f'<section class="q-block"><h3 class="q-h2">{esc(name)}</h3><p>{esc(text)}</p>'
                f'<p class="site-page-note">この科目を練習する：{field_links(depth, fids, mock, prac, ichi)}</p></section>'
                for fids, name, text in y["topics"])
            topics = (f"<p>試験センターが公開した{esc(y['nendo'])}の試験問題を読み、科目ごとに問われた主な論点を編集部がまとめました（問題文・選択肢は転載していません）。"
                      f"解答は、{esc(y['law_date'])}現在で施行されていた法令によります。その後の法改正で結論が変わる論点があるため、"
                      f'今の法令は<a href="{p}kakomon/hokaisei/index.html">2027年度試験の法改正</a>で確認してください。</p>{rows}')
        else:
            subj = "".join(f"<li>{esc(name)}：{field_links(depth, fids, mock, prac, ichi)}</li>" for fids, name in SUBJ_FIELDS)
            topics = (f"<p>{esc(pr['note'])}</p>"
                      "<p>出題の傾向の手がかりになるのは、上の合格基準です。科目の基準点は、基準点以上の人の割合が5割に満たない科目で引き下げられます（厚生労働省「合格基準の考え方」）。"
                      "引き下げられた科目は、その年に多くの受験者が得点しにくかった科目です。</p>"
                      f"<p>科目ごとの練習は次のページからどうぞ。</p><ul>{subj}</ul>")
        srcs = "".join(f'<li><a href="{u}" target="_blank" rel="noopener">{esc(t)}</a></li>' for t, u in y["sources"])
        extra = f"<p>{esc(y['extra'])}</p>" if y.get("extra") else ""
        others = "".join(f'<li><a href="{p}{year_path(o)}">{esc(EXAM)} {esc(year_label(o))}の過去問</a>（合格率{esc(o["rate"])}）</li>'
                         for o in YEARS if o is not y)
        body = f"""<main class="q-static-main">
{crumb(depth, crumbs)}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)} {esc(lab)}の過去問</h1>
<section class="q-block" aria-labelledby="y-res">
<h2 id="y-res" class="q-h2">試験の結果（厚生労働省の発表）</h2>
<table class="seo-info-table"><tbody>
<tr><th>試験日</th><td>{esc(y['date'])}</td></tr>
<tr><th>出題の基準日</th><td>{esc(y['law_date'])}現在で施行されている法令（試験の実施の公示による）</td></tr>
<tr><th>受験申込者数</th><td>{esc(y['apply'])}</td></tr>
<tr><th>受験者数</th><td>{esc(y['exam'])}（受験率{esc(y['exam_rate'])}）</td></tr>
<tr><th>合格者数</th><td>{esc(y['pass'])}</td></tr>
<tr><th>合格率</th><td>{esc(y['rate'])}</td></tr>
</tbody></table>
</section>
<section class="q-block" aria-labelledby="y-kijun">
<h2 id="y-kijun" class="q-h2">合格基準と補正</h2>
<table class="sr-table"><thead><tr><th></th><th>総得点</th><th>科目ごとの基準点</th><th>平均点</th></tr></thead><tbody>
<tr><th>選択式（40点満点）</th><td>{esc(y['sentaku'][0])}</td><td>{esc(y['sentaku'][1])}</td><td>{esc(y['sentaku'][2])}</td></tr>
<tr><th>択一式（70点満点）</th><td>{esc(y['takuitsu'][0])}</td><td>{esc(y['takuitsu'][1])}</td><td>{esc(y['takuitsu'][2])}</td></tr>
</tbody></table>
<p><strong>補正</strong>：{esc(y['hosei'])}</p>
{extra}
<p>本来の基準は、選択式が総得点28点以上かつ各科目3点以上、択一式が総得点49点以上かつ各科目4点以上です。毎年の補正のしくみは<a href="{p}kakomon/gokaku-kijun/index.html">合格基準と補正</a>で説明しています。</p>
</section>
<section class="q-block" aria-labelledby="y-prob">
<h2 id="y-prob" class="q-h2">試験問題と正答</h2>
{prob}
</section>
<section aria-labelledby="y-pt">
<h2 id="y-pt" class="q-h2">出題の論点</h2>
{topics}
</section>
<section class="q-block" aria-labelledby="y-how">
<h2 id="y-how" class="q-h2">この年度の過去問の使い方</h2>
<ol>
<li>公開されている問題を、択一式210分・選択式80分で通して解き、科目ごとに基準点（択一式4点・選択式3点）に届いたかを確かめる。</li>
<li>間違えた論点を、このサイトの科目別の<a href="{p}kakomon/index.html#k-field">過去問形式の問題</a>・実践演習・一問一答で、今の法令で確認する。</li>
<li>本番と同じ構成で通して解くなら、<a href="{p}{set_path(1)}">過去問形式（{SET_NAME[1]}）択一式</a>を使う。</li>
</ol>
</section>
<section class="q-block" aria-labelledby="y-src">
<h2 id="y-src" class="q-h2">確かめた資料（{esc(PAST['checked'])}確認）</h2>
<ul>{srcs}</ul>
</section>
<section class="q-block">
<h2 class="q-h2">ほかの年度の過去問</h2>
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
        f'<td>選択式{esc(y["sentaku"][0])}・択一式{esc(y["takuitsu"][0])}</td></tr>' for y in YEARS)
    return (f'<table class="sr-table"><thead><tr><th>回</th><th>試験日</th><th>受験者</th><th>合格者</th><th>合格率</th><th>総得点の基準</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


KAKOMON_FAQ = [
    ("社労士試験の過去問はどこで見られますか？",
     "社会保険労務士試験オフィシャルサイト（全国社会保険労務士会連合会 試験センター）の「合格発表」のページに、最新の回（第58回・2026年度）の選択式・択一式の試験問題と、合格基準・正答が掲載されています。"
     "試験問題は試験日の翌日の正午すぎに掲載され、正答は合格発表日に公表されます。それより前の回の問題は、このページからは案内されていません（2026年12月時点）。"),
    ("過去問を教材に使ってもよいですか？",
     "試験センターのサイトには、試験問題の転載や二次利用の条件は書かれていません（2026年12月時点）。個人で解いて勉強するぶんには問題ありませんが、問題文を転載・配布する場合は試験センターに確認してください。"
     "このサイトでは本試験の問題文は転載せず、同じ形式のオリジナル問題を掲載しています。"),
    ("古い過去問はそのまま使えますか？",
     "注意が必要です。社労士試験は試験の年の4月中旬ごろに施行されている法令で出題され、労働・社会保険の法令は毎年のように改正されます。"
     "たとえば2027年4月1日からは、労災保険の遺族補償年金で夫に課されていた年齢などの要件がなくなり、遺族が1人の場合の額も一律175日分になります。"
     "古い年度の問題は、解説を最新の法令と照らし合わせて使ってください。"),
    ("このサイトの過去問形式の問題は、本番と同じ問題ですか？",
     "いいえ。掲載している問題はすべて編集部が作成したオリジナル問題です。"
     "本番と同じく、択一式は7科目×10問（5つの選択肢から1つ選ぶ）、選択式は8科目×1問（空欄A〜Eに語群から語句を選ぶ）にしています。"
     "全問に解説と根拠（条文番号・資料名）を付けています。"),
    ("合格点は何点ですか？",
     "選択式・択一式のそれぞれに総得点と科目ごとの基準点があり、毎年補正されます。"
     "第58回（2026年8月23日実施）は、選択式が総得点25点以上かつ各科目3点以上（雇用保険法は2点以上）、択一式が総得点47点以上かつ各科目4点以上でした。合格率は9.3％です。"),
    ("2027年度（第59回）の試験は、どの時点の法令で出題されますか？",
     "試験の実施について官報で公示された日に施行されている法令で出題されます（第58回は2026年4月10日）。第59回の基準日は2026年12月時点で発表されていません。"
     "このサイトでは2027年4月15日時点で施行されている法令で問題を作り、基準日の発表後に確認します。"),
    ("労働保険徴収法はどの科目で出題されますか？",
     "択一式の「労働者災害補償保険法」と「雇用保険法」の各10問のうち、問8〜問10の3問（計6問）が労働保険徴収法から出題されます。選択式では出題されません。"),
]


def build_kakomon_hub(ichi: list[dict], prac: list[dict], mock: list[dict], sen: list[dict]) -> None:
    depth = 1
    p = rel(depth)
    path = "kakomon/index.html"
    n_i, n_p, n_m = len(ichi), len(prac), len(mock)
    n_sp = sum(1 for r in sen if r["set"] == "0")
    n_sk = sum(1 for r in sen if r["set"] != "0")
    sets = sorted({int(r["set"]) for r in mock})
    title = fit_title(f"{EXAM} 過去問", f"選択式・択一式の過去問形式{n_m + n_sk}問・公開状況（無料）", BRAND)
    desc = (f"{EXAM}の過去問は試験センターが最新の回の問題と正答を公開しています。公開状況と、"
            f"過去問形式（択一式{n_m}問・選択式{n_sk}問）・一問一答{n_i}問、合格基準と法改正をまとめました。")
    facts = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in CFG["seoAbout"]["facts"])
    set_links = "".join(
        f'<li>{KAKO}（{SET_NAME[s]}）：<a href="{p}{set_path(s)}">択一式 全{sum(1 for r in mock if int(r["set"]) == s)}問</a>'
        + (f'・<a href="{p}{sen_set_path(s)}">選択式 全{sum(1 for r in sen if r["set"] == str(s))}問</a>' if any(r["set"] == str(s) for r in sen) else "")
        + "</li>" for s in sets)
    field_lis = "".join(
        f'<li><a href="{p}{field_path(f)}">{esc(FIELD_NAME[f])}の過去問</a>（択一式{sum(1 for r in mock if r["field"] == f)}問・'
        f'選択式{sum(1 for r in sen if r["set"] != "0" and r["field"] == f)}問・'
        f'実践演習{sum(1 for r in prac if r["field"] == f)}問・一問一答{sum(1 for r in ichi if r["field"] == f)}問）</li>'
        for f in FIELD_ORDER)
    faq_html = "".join(f'<section class="q-block"><h3 class="q-h2">{esc(q)}</h3><p>{esc(a)}</p></section>' for q, a in KAKOMON_FAQ)
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in KAKOMON_FAQ]}
    ld_items = [(f"{EXAM}の過去問形式（{SET_NAME[s]}）択一式", set_path(s)) for s in sets]
    ld_items += [(f"{EXAM}の過去問形式（{SET_NAME[s]}）選択式", sen_set_path(s)) for s in sets if any(r["set"] == str(s) for r in sen)]
    ld_items += [(f"{EXAM} {year_label(y)}の過去問", year_path(y)) for y in YEARS]
    ld_items += [(f"{EXAM}の過去問（{FIELD_NAME[f]}）", field_path(f)) for f in FIELD_ORDER
                 if any(r["field"] == f for r in mock) or any(r["set"] != "0" and r["field"] == f for r in sen)]
    item_ld = {"@type": "ItemList", "name": f"{EXAM}の過去問（回別・科目別）", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name,
         "url": f"{ORIGIN}/{u}".replace("/index.html", "/")} for i, (name, u) in enumerate(ld_items)]}
    t = date.today()
    body = f"""<main class="q-static-main">
{crumb(depth, [("過去問対策", None)])}
{tabs("kakomon")}
<h1 class="q-h1">{esc(EXAM)}（{esc(EXAM_FULL)}）の過去問対策</h1>
<p class="q-meta-line">最終更新：{t.year}年{t.month}月{t.day}日</p>

<section class="q-block" aria-labelledby="k-ans-h" id="k-ans">
<h2 id="k-ans-h" class="q-h2">結論：最新の回の過去問は試験センターが公開しています</h2>
<ul>
<li><strong>試験問題</strong>：<a href="{RESULTS_URL}" target="_blank" rel="noopener">社会保険労務士試験オフィシャルサイトの「合格発表」</a>に、第58回（2026年8月23日実施）の選択式・択一式の問題が掲載されています。問題は試験日の翌日の正午すぎに掲載されます。</li>
<li><strong>正答・合格基準</strong>：同じページに「合格基準及び正答」が掲載されます（合格発表日）。第58回は択一式の一般常識 問9が出題の誤りで、DとEの両方が正解とされました。</li>
<li><strong>それより前の回</strong>：オフィシャルサイトのページからは案内されていません（2026年12月時点）。</li>
</ul>
<p>このサイトでは、過去問を解いたあとの仕上げや、2027年度試験の法令での確認に使えるよう、本番と同じ形式・科目の配分で作った<strong>過去問形式の問題（択一式{n_m}問・選択式{n_sk}問）</strong>と、実践演習（択一式{n_p}問・選択式{n_sp}問）・一問一答{n_i}問を、全問解説・根拠つきで無料公開しています。</p>
<div class="q-solve-cta-actions">
<a class="q-solve-cta-btn q-solve-cta-btn--primary" href="{p}index.html#past">過去問形式の問題を解く ▶</a>
<a class="q-solve-cta-btn q-solve-cta-btn--ghost" href="#k-sets">回ごとの一覧を見る</a>
</div>
</section>

<section class="q-block" aria-labelledby="k-rule">
<h2 id="k-rule" class="q-h2">過去問を使うときの注意</h2>
<ul>
<li>試験センターのサイトには、試験問題の転載・二次利用の条件は書かれていません（2026年12月時点）。個人で解いて勉強するぶんには特別な手続きはいりませんが、問題文を転載・配布する場合は試験センターに確認してください。</li>
<li>社労士試験は、試験の年の4月中旬ごろに施行されている法令で出題されます。<strong>古い年度の問題は、その後の法改正で正解が変わっていることがあります</strong>（<a href="{p}kakomon/hokaisei/index.html">2027年度試験の法改正</a>）。</li>
</ul>
</section>

<section class="q-block" aria-labelledby="k-sets-h" id="k-sets">
<h2 id="k-sets-h" class="q-h2">過去問形式の問題（回ごと）</h2>
<p>1回分を本番と同じ構成（択一式70問＝7科目×10問、選択式8問＝8科目×空欄5つ）にしています。学習のための科目分けは10科目（労働基準法と労働安全衛生法を分け、労働保険徴収法を独立させています）ですが、過去問形式の回は本番どおりの並びで、労働保険徴収法は択一式の「労働者災害補償保険法」「雇用保険法」の各問8〜問10（計6問）として出題しています。</p>
<ul>{set_links}</ul>
</section>

<section class="q-block" aria-labelledby="k-years-h" id="k-years">
<h2 id="k-years-h" class="q-h2">年度別の過去問（合格率・合格基準・出題の論点）</h2>
<p>直近の回ごとに、試験日・受験者数・合格率・合格基準と補正（厚生労働省の発表で確認）、試験問題の公開状況と出題の論点をまとめています。</p>
{year_list_html(depth)}
</section>

<section class="q-block" aria-labelledby="k-field" id="k-field">
<h2 id="k-field" class="q-h2">科目別の過去問</h2>
<p>科目ごとに、過去問形式の問題・解説を1ページにまとめています。</p>
<ul>{field_lis}</ul>
</section>

<section class="q-block" aria-labelledby="k-exam">
<h2 id="k-exam" class="q-h2">{esc(EXAM)}の概要（2026年12月時点）</h2>
<table class="seo-info-table"><tbody>{facts}</tbody></table>
<p class="site-page-note">出典：試験センター「第58回（令和８年度）社会保険労務士試験 受験案内」・「受験資格について」、厚生労働省「第58回社会保険労務士試験の合格者発表」。試験日程・受験資格・受験手数料は<a href="{OFFICIAL_URL}" target="_blank" rel="noopener">社会保険労務士試験オフィシャルサイト</a>で必ず確認してください。</p>
<p><a href="{p}kakomon/gokaku-kijun/index.html">合格基準と補正のしくみ（第56回〜第58回の基準点）</a>・<a href="{p}kakomon/hokaisei/index.html">2027年度試験の法改正</a></p>
</section>

<section class="q-block" aria-labelledby="k-how">
<h2 id="k-how" class="q-h2">過去問を使った勉強法</h2>
<ol>
<li><strong>まず1回分を時間を計って解く</strong>：択一式70問を210分で通して解き、科目ごとに4点以上取れているかを確かめます。→ <a href="{p}{set_path(1)}">過去問形式（{SET_NAME[1]}）択一式</a></li>
<li><strong>選択式で科目ごとに3点を確保する</strong>：選択式は1科目5点しかなく、2つ落とすと基準点に届きません。条文の言葉を正確に覚えます。→ <a href="{p}q/practice/index.html#sentaku">選択式の実践演習</a></li>
<li><strong>間違えた科目を一問一答で固める</strong>：数字（日数・割合・年齢）、だれが行うか（政府・事業主・保険者）、いつまでか、といった正誤を分ける知識を1文ずつ確認します。→ <a href="{p}q/ichimon/index.html">一問一答（{n_i}問）</a></li>
<li><strong>公開されている過去問で出題の傾向を確かめる</strong>：試験センターが公開している最新の回の問題で、どの科目がどのような聞き方で出るかを確かめます。古い年度の問題は、法改正で正解が変わっていないかを確認します。</li>
<li><strong>法改正を確認する</strong>：2027年度試験では、労災保険の遺族補償年金の見直しなど、2027年4月1日施行の改正も範囲に入る見込みです。→ <a href="{p}kakomon/hokaisei/index.html">2027年度試験の法改正</a></li>
</ol>
</section>

<section aria-labelledby="k-faq">
<h2 id="k-faq" class="q-h2">{esc(EXAM)}の過去問に関するよくある質問</h2>
{faq_html}
</section>

<section class="q-block">
<h2 class="q-h2">関連ページ（資格マスター）</h2>
<ul>
<li><a href="https://shikaku-master.jp/articles/sharoshi-ni-naruniwa.html">社労士になるには？試験の取り方と仕事内容</a></li>
<li><a href="https://shikaku-master.jp/articles/gyoseishoshi-sharoshi-chigai.html">行政書士と社労士の違い</a></li>
<li><a href="https://shikaku-master.jp/c/c-2510.html">社会保険労務士の資格情報</a></li>
</ul>
</section>

<section class="q-block">
<h2 class="q-h2">このサイトの問題について</h2>
<p>掲載している問題は、労働基準法・健康保険法などの法令（e-Gov法令検索の本文）と厚生労働省の公表資料をもとに編集部が作成したオリジナル問題です。全国社会保険労務士会連合会・試験センター・厚生労働省とは関係がありません。詳しくは<a href="{p}about.html">このサイトについて</a>をご覧ください。</p>
</section>
</main>
"""
    write(path, head(depth, title, desc, path, crumbs=[("過去問対策", None)], extra_ld=[faq_ld, item_ld]) + with_related(body, depth) + foot(depth))


# ---------------------------------------------------------------- SPA データ
def app_exp(r: dict) -> str:
    body = r["explanation"][len(f"正解は{letter(r)}です。"):].strip()
    parts = [esc(t) for t in re.split(r"(?<=。)\s*(?=[A-E] (?:正しい|誤り)。)", body) if t.strip()]
    note = f"<br><em>※{esc(PENDING_NOTE)}</em>" if is_pending(r) else ""
    return f"<strong>正解 {letter(r)}</strong><br>" + "<br>".join(parts) + note


def sen_app_items(r: dict, base_id: int, year, num0: int) -> list[dict]:
    """選択式1問を、空欄ごとの問題（4つの候補から選ぶ）に分ける。候補には語群の番号を付ける。"""
    g = word_group(r)
    out = []
    subj = sentaku_subject(r["field"])
    for bi, k in enumerate(BLANK_KEYS):
        words = blank_words(r, k)
        cands = sorted(words, key=lambda w: g.index(w))
        text = re.sub(r"［([ＡＢＣＤＥ])］", lambda m: f"【{m.group(1)}】" if m.group(1) == BLANK_ZEN[k] else f"［{m.group(1)}］", r["text"])
        text = text.replace("\\n", "\n")
        exp = (f"<strong>正解 {CIRCLED[g.index(words[0])]} {esc(words[0])}</strong><br>{esc(r['explanation'])}<br>根拠：{esc(r['source'])}"
               "<br><em>※アプリでは空欄ごとに4つの候補から選びます。本番は20の語群（①〜⑳）から選ぶ形式です。</em>")
        out.append({"id": base_id + bi, "year": year, "num": num0 + bi, "field": r["field"],
                    "text": f"〔選択式・{subj}〕空欄【{BLANK_ZEN[k]}】に入る最も適切な語句はどれか。\n\n{text}",
                    "opts": cands, "labels": [CIRCLED[g.index(w)] for w in cands], "ans": cands.index(words[0]),
                    "exp": exp, "publicPath": sen_path(r)})
    return out


def build_data_js(ichi: list[dict], prac: list[dict], mock: list[dict], sen: list[dict]) -> tuple[int, int, int]:
    rows = [{
        "id": r["id"], "field": r["field"], "statement": r["statement"],
        "correctAnswer": r["answer"] == "○",
        "exp": r["explanation"] + (f"（※{PENDING_NOTE}）" if is_pending(r) else ""), "publicPath": ichi_path(r),
    } for r in ichi_sorted(ichi)]
    write("exam-site-data-ichimondou.js",
          "/* AUTO-GENERATED by tools/build.py — data/src を編集し tools/convert.py → tools/build.py の順に再実行 */\n"
          f"window.ICHIMONDOU_ROWS = {json.dumps(rows, ensure_ascii=False, indent=2)};\n")

    def q(r: dict, qid: int, year, num: int, path: str) -> dict:
        return {"id": qid, "year": year, "num": num, "field": r["field"], "text": r["stem"],
                "opts": [r[f"opt{k}"] for k in OPTS], "labels": list(LETTERS), "ans": int(r["ans"]) - 1,
                "exp": app_exp(r), "publicPath": path}

    pq = [q(r, 900000 + int(r["no"]), "orig", int(r["no"]), prac_path(r))
          for r in sorted(prac, key=lambda r: (FIELD_ORDER.index(r["field"]), int(r["no"])))]
    for r in sorted([x for x in sen if x["set"] == "0"], key=lambda x: int(x["no"])):
        pq += sen_app_items(r, 950000 + int(r["no"]) * 10, "orig", 500 + int(r["no"]) * 10)
    write("exam-site-data-practice.js",
          "/* AUTO-GENERATED by tools/build.py — data/src を編集して再実行 */\n"
          f"const CSV_IMPORTED_PRACTICE_QUESTION_COUNT = {len(pq)};\n"
          f"const PRACTICE_QUESTIONS = {json.dumps({'1': pq, '2': [], '3': []}, ensure_ascii=False, indent=2)};\n")

    mq = []
    labels = {}
    for r in kako_sorted(mock):
        s = int(r["set"])
        labels[str(s)] = f"{KAKO}（{SET_NAME[s]}）択一式"
        mq.append(q(r, s * 1000 + int(r["no"]), s, int(r["no"]), kako_path(r)))
    for r in sorted([x for x in sen if x["set"] != "0"], key=lambda x: (int(x["set"]), int(x["no"]))):
        s = int(r["set"])
        y = 10 + s
        labels[str(y)] = f"{KAKO}（{SET_NAME[s]}）選択式"
        mq += sen_app_items(r, y * 1000 + int(r["no"]) * 10, y, (int(r["no"]) - 1) * 5 + 1)
    write("exam-site-data-past.js",
          "// AUTO-GENERATED by tools/build.py — 過去問形式の問題。年度の代わりに回で管理（1〜3：択一式、11〜13：選択式）\n"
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
    ("登録販売者対策サイト", "社労士試験対策サイト"),
    ("登録販売者対策のトップへ", "社労士試験対策のトップへ"),
    ("登録販売者試験", EXAM),
    ("登録販売者", EXAM),
    ("#2E7D5B", ACCENT),
    ("#2e7d5b", ACCENT),
]


# 同じ shikaku-master.jp の中にある別のサイトと学習記録が混ざらないよう、ブラウザ保存の名前に「sr:」を付ける
STORAGE_SHIM = ("<script>(function(){try{var P='sr:',S=Storage.prototype,g=S.getItem,s=S.setItem,r=S.removeItem;"
                "S.getItem=function(k){return g.call(this,P+k)};S.setItem=function(k,v){return s.call(this,P+k,v)};"
                "S.removeItem=function(k){return r.call(this,P+k)};}catch(e){}})();</script>")

# 土台に残る元の仕組みの文言を置き換える。予想模試は有料で別に販売する予定のため、無料サイトでは使わない
APP_REPLACE = [
    ("で本番と同じ120問の時間配分を確かめませんか？", "で力試ししませんか？"),
    ("本番と同じ形式（4択", "本番と同じ形式（5つから1つ選ぶ"),
    ("本番と同じく分野（公式テキストの章）順に", "科目順に"),
    ("本番想定の予想模試3回分", "追加の問題"),
    ("予想模試3回分", "追加の問題"),
    ("本番形式の予想模試", "有料の問題集"),
    ("有料の予想模試（note）", "有料の問題集（note）"),
    ("予想模試＋分野別問題集", "科目別問題集のセット"),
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


LABEL_JS = r"""
/* sharoshi: 選択肢の表示名（択一式は A〜E、選択式は語群の番号 ①〜⑳）。q.labels が無い問題は 1, 2, 3… のまま。
   tools/build.py の patch_app_labels が差し込む */
function optLabel(q,i){return q&&q.labels&&q.labels[i]!=null?q.labels[i]:String(i+1);}
"""


def patch_app_labels(s: str) -> str:
    s = must_sub(s, "function pickOpt(i){", LABEL_JS + "\nfunction pickOpt(i){", "pickOpt の前")
    s = must_sub(s, '<div class="opt disabled" id="opt${j}"><span class="opt-num">${j+1}</span>',
                 '<div class="opt disabled" id="opt${j}"><span class="opt-num">${optLabel(q,j)}</span>', "見直し画面の番号")
    s = must_sub(s, '<div class="opt" id="opt${i}" onclick="pickOpt(${i})"><span class="opt-num">${i+1}</span>',
                 '<div class="opt" id="opt${i}" onclick="pickOpt(${i})"><span class="opt-num">${optLabel(q,i)}</span>', "出題画面の番号")
    s = must_sub(s, 'onclick="mtPick(${i})" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();mtPick(${i});}"><span class="opt-num">${i+1}</span>',
                 'onclick="mtPick(${i})" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();mtPick(${i});}"><span class="opt-num">${optLabel(q,i)}</span>', "通し演習の番号")
    s = must_sub(s, '<p class="mt-review-ans"><span>正解</span>${q.ans+1}. ${q.opts[q.ans]}</p>',
                 '<p class="mt-review-ans"><span>正解</span>${optLabel(q,q.ans)}. ${q.opts[q.ans]}</p>', "通し演習の正解")
    return s


def patch_app_sets(s: str) -> str:
    """過去問形式の「回」の切り替え。土台は回＝級として扱うため、回だけを切り替えるようにする（級はない）。"""
    s = must_sub(s, "  applyStudyGradeHash();\n  pastGrade=studyGrade;\n  if(pastGrade==null||!allYears.includes(pastGrade)) pastGrade=allYears[0];",
                 "  applyStudyGradeHash();\n  if(pastGrade==null||!allYears.includes(pastGrade)) pastGrade=allYears[0];", "回の既定値")
    s = must_sub(s, "function selectPastGrade(y){ setStudyGrade(y); }",
                 "function selectPastGrade(y){ pastGrade=y; buildYearGrid(); }", "回の切り替え")
    return s


def index_seo_head(n_ichi: int, n_prac: int, n_mock: int) -> tuple[str, str]:
    title = fit_title(f"{EXAM} 過去問", "選択式・択一式の過去問形式・一問一答（無料・解説つき）", BRAND)
    desc = (f"{EXAM}の過去問対策サイト（{EXAM_FULL}）。本番と同じ選択式・択一式の過去問形式・実践演習・一問一答{n_ichi}問を、"
            "根拠と解説つきで無料公開。2027年度（第59回）試験の法令に対応。")
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{ORIGIN}/#organization", "name": BRAND, "url": f"{ORIGIN}/",
         "description": CFG["organizationDescription"],
         "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/assets/brand/apple-touch-icon.png"}},
        {"@type": "WebSite", "@id": f"{ORIGIN}/#website", "url": f"{ORIGIN}/", "name": BRAND,
         "description": CFG["siteDescription"], "inLanguage": "ja", "publisher": {"@id": f"{ORIGIN}/#organization"}},
        {"@type": "EducationalApplication", "@id": f"{ORIGIN}/#app", "name": BRAND, "description": CFG["siteDescription"],
         "applicationCategory": "EducationApplication", "operatingSystem": "Web", "inLanguage": "ja",
         "teaches": "社会保険労務士試験（社労士試験）",
         "offers": [{"@type": "Offer", "name": "無料", "price": "0", "priceCurrency": "JPY"}]},
    ]}
    return f"""<!--SITE_VERIFICATION_META_INJECT-->
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="社労士試験,社会保険労務士試験,社労士,過去問,過去問形式,選択式,択一式,一問一答,法改正">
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
    fl = "".join(f"<li>{esc(FIELD_NAME[f])}</li>" for f in FIELD_ORDER)
    return f"""    <noscript>
      <div style="max-width:860px;margin:40px auto;padding:0 20px;font-family:sans-serif;line-height:1.8">
        <h1>{esc(BRAND)}｜{esc(EXAM)}（{esc(EXAM_FULL)}） 無料学習プラットフォーム</h1>
        <p>社労士試験の無料の学習プラットフォームです。本サービスをご利用いただくにはJavaScriptを有効にしてください。</p>
        <h2>主な機能</h2>
        <ul>
          <li><strong>一問一答</strong>：条文の数字・期限・だれが行うかを1文ずつ○×で確認する問題</li>
          <li><strong>実践演習</strong>：本番と同じく5つの選択肢から1つ選ぶ択一式と、空欄に語句を選ぶ選択式の科目別の問題（オリジナル問題）</li>
          <li><strong>過去問形式</strong>：本番と同じ構成（択一式70問・選択式8問）で作ったオリジナル問題（<a href="kakomon/index.html">過去問対策</a>）</li>
        </ul>
        <h2>対応科目</h2>
        <ul>{fl}</ul>
        <p style="margin-top:24px;font-size:14px;line-height:2"><a href="about.html">このサイトについて</a> ・ <a href="q/practice/index.html">実践演習一覧</a> ・ <a href="q/ichimon/index.html">一問一答一覧</a> ・ <a href="kakomon/index.html">過去問対策</a> ・ <a href="kakomon/hokaisei/index.html">法改正</a> ・ <a href="related-sites.html">関連リンク</a> ・ <a href="privacy.html">プライバシー</a></p>
      </div>
    </noscript>"""


def build_index(n_ichi: int, n_prac: int, n_mock: int, n_taku: int) -> None:
    s = (BASE / "index.html").read_text(encoding="utf-8")
    s = s.replace("（過去問）ではありません", "\0KEEP\0")
    s = s.replace("_pageSeo('過去問演習', '{exam}の過去問を年度別・分野別に絞り込んで学習。'",
                  "_pageSeo('過去問形式の問題', '{exam}の過去問形式の問題（選択式・択一式）を、回別・科目別に絞り込んで解けます。'")
    s = s.replace("過去問を年度別・分野別", "過去問形式の問題を回別・科目別")
    s = s.replace("過去問を味方につけましょう", "過去問形式の問題で力試ししましょう")
    s = s.replace("過去問を解く", "過去問形式の問題を解く")
    s = re.sub(r"過去問(?!形式)", "過去問形式", s)
    s = s.replace("\0KEEP\0", "（過去問）ではありません")
    s = s.replace("級を選ぶ", "回を選ぶ")
    seo, title = index_seo_head(n_ichi, n_prac, n_mock)
    s = replace_block(s, "<!--INDEX_SEO_HEAD-->", "<!--/INDEX_SEO_HEAD-->", seo)
    s = replace_block(s, "<!--INDEX_NOSCRIPT-->", "<!--/INDEX_NOSCRIPT-->", index_noscript())
    s = top_h1_fix(s, f"{EXAM}の過去問対策（{EXAM_FULL}・選択式・択一式）")
    fields_js = ",\n".join(
        f'      {{ id: "{f["id"]}", name: "{f["name"]}", aliases: {json.dumps(f["aliases"], ensure_ascii=False)}, legacyGlossaryCat: "{f["id"]}" }}'
        for f in FIELDS)
    s = must_re(s, r'      \{ id: "ch1".*?legacyGlossaryCat: "ch5" \}', lambda m: fields_js, "分野の既定値", flags=re.S)
    s = must_re(s, r'(<span class="exam-ready-tag"[^>]*>)手引き（令和8年4月一部改訂）対応(</span>)',
                lambda m: m.group(1) + esc(EDITION_LABEL) + m.group(2), "版表示")
    s = must_re(s, r"※ 掲載問題は、厚生労働省「試験問題の作成に関する手引き.*?</div>",
                lambda m: ("※ 掲載問題は、労働・社会保険の法令と厚生労働省の資料をもとに編集部が作成したオリジナル問題（過去問形式）で、"
                           "実際の試験問題（過去問）ではありません。全国社会保険労務士会連合会・試験センターとは関係がありません。"
                           f'試験日程・受験資格などは<a href="{OFFICIAL_URL}" target="_blank" rel="noopener" style="color:var(--text2);text-decoration:underline">社会保険労務士試験オフィシャルサイト</a>でご確認ください。'
                           f'過去問の公開状況と対策方法は<a href="kakomon/index.html" style="color:var(--text2);text-decoration:underline">{EXAM}の過去問対策</a>、'
                           f'2027年度試験の法改正は<a href="kakomon/hokaisei/index.html" style="color:var(--text2);text-decoration:underline">法改正のページ</a>にまとめています。\n      </div>'),
                "トップ下部の注意書き", flags=re.S)
    s = must_sub(s, "章を選び、本試験と同じ五肢択一（正誤の組み合わせ・正しいものの組み合わせ・誤っているもの）で演習できます。",
                 "科目を選び、本番と同じ択一式（5つの選択肢から1つ選ぶ）と選択式（空欄に入る語句を選ぶ）で演習できます。", "実践演習の説明")
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    s = must_sub(s, "'本番の出題傾向を押さえたい（' + years + '年分掲載）'",
                 f"'本番と同じ構成で解きたい（択一式{n_taku}問・選択式つき）'", "過去問形式の掲載数")
    s = s.replace("本番の出題傾向を押さえたい", "本番と同じ構成で解きたい")
    s = patch_app_labels(s)
    s = patch_app_sets(s)
    for old, new in APP_REPLACE:
        s = s.replace(old, new)
    s = s.replace("<head>", "<head>\n" + STORAGE_SHIM, 1)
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
        「<strong>{brand}</strong>」は、<strong>社会保険労務士試験（社労士試験）</strong>の学習を支援する無料のWebサイトです。過去問形式の問題・実践演習・一問一答をブラウザ上で利用できます。
      </p>

      <section class="site-page-section" aria-labelledby="sec-features">
        <h2 id="sec-features">主な内容</h2>
        <ul>
          <li><strong>一問一答</strong>：条文の数字・期限・だれが行うかなどを1文ずつ○×で確認する問題です（{n_ichi}問）。</li>
          <li><strong>実践演習</strong>：本番と同じく5つの選択肢から1つ選ぶ択一式と、文中の空欄に語句を選ぶ選択式の、科目別の問題です。</li>
          <li><strong>過去問形式</strong>：本番と同じ構成（択一式70問＝7科目×10問、選択式8問＝8科目×空欄5つ）で作ったオリジナル問題です。</li>
          <li><strong>問題ごとのページ</strong>：各問題に個別のURLがあり、解説と根拠をそのまま確認できます。</li>
          <li><strong>学習の記録</strong>：復習リストなどの記録は、お使いのブラウザ内にのみ保存されます。</li>
        </ul>
        <p>収録科目：{fields}</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-editorial">
        <h2 id="sec-editorial">編集・制作の方針</h2>
        <ul>
          <li><strong>過去問ではありません</strong>：掲載している問題はすべて編集部が作成したオリジナル問題です。実際の試験問題（過去問）は社会保険労務士試験オフィシャルサイトで公開されています（<a href="kakomon/index.html">過去問対策</a>）。</li>
          <li><strong>根拠</strong>：法令（e-Gov法令検索で時点を指定して取得した本文）と厚生労働省の公表資料をもとに作成し、全問に根拠（条文番号・資料名）を示しています。照合の結果は1問ごとに記録しています。問題文と解説の作成には生成AIを使っています。</li>
          <li><strong>法令の時点</strong>：2027年度（第59回）試験に合わせ、2027年4月15日時点で施行されている法令で作っています（2027年4月1日施行の労災保険法の改正などを含みます）。第59回の法令の基準日は2026年12月時点で未発表のため、発表後に確認します（<a href="kakomon/hokaisei/index.html">2027年度試験の法改正</a>）。</li>
          <li><strong>監修</strong>：現時点では、社会保険労務士による監修は受けていません。誤りに気づいた場合は修正します。</li>
          <li><strong>役割の明示</strong>：本サイトは学習支援を目的とする非公式サイトであり、全国社会保険労務士会連合会・試験センター・厚生労働省とは関係ありません。解説は編集部が独自に作成したものです。</li>
        </ul>
      </section>

      <section class="site-page-section" aria-labelledby="sec-data">
        <h2 id="sec-data">試験の公式情報</h2>
        <p class="site-page-note">試験日程・受験資格・受験手数料は<a href="{official}" target="_blank" rel="noopener">社会保険労務士試験オフィシャルサイト</a>で必ずご確認ください。法令の改正により、正しい内容が変わることがあります。</p>
      </section>

      <section class="site-page-section" aria-labelledby="sec-domain">
        <h2 id="sec-domain">運営</h2>
        <p>本サイトは資格情報サイト「資格マスター」（<a href="https://shikaku-master.jp/">shikaku-master.jp</a>）の分野別サイトです。公式URLは <strong>{domain}</strong> です。社労士の仕事やなり方は、資格マスターの<a href="https://shikaku-master.jp/articles/sharoshi-ni-naruniwa.html">社労士になるには</a>で紹介しています。</p>
      </section>

      <p class="site-page-note" style="margin-top:24px">最終更新：{today}</p>
    </main>"""


def build_static_pages(n_ichi: int, n_prac: int, n_mock: int) -> None:
    s = (BASE / "about.html").read_text(encoding="utf-8")
    i, j = s.find('    <main class="site-page-main">'), s.find("    </main>") + len("    </main>")
    t = date.today()
    fields = "・".join(FIELD_NAME[f] for f in FIELD_ORDER)
    s = s[:i] + ABOUT_MAIN.format(brand=BRAND, n_ichi=n_ichi, fields=fields,
                                  official=OFFICIAL_URL, domain=DOMAIN, today=f"{t.year}年{t.month}月{t.day}日") + s[j:]
    for old, new in GLOBAL_REPLACE:
        s = s.replace(old, new)
    s = s.replace("ケアマネ試験対策マスター", BRAND)
    write("about.html", s)

    s = (BASE / "related-sites.html").read_text(encoding="utf-8")
    links = "\n".join(
        f'          <li><a href="{l["url"]}" target="_blank" rel="noopener noreferrer">{esc(l["label"])}</a>\n            … {esc(l["description"])}</li>'
        for l in CFG["externalLinks"])
    links += ('\n          <li><a href="https://shikaku-master.jp/articles/sharoshi-ni-naruniwa.html">資格マスター「社労士になるには？試験の取り方と仕事内容」</a>\n            … 社労士の仕事となり方の解説です。</li>'
              '\n          <li><a href="https://shikaku-master.jp/c/c-2510.html">資格マスター「社会保険労務士」の資格情報</a>\n            … 受験料・合格率・難易度などのまとめです。</li>')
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
    write("site-q-index.js", STORAGE_SHIM[len("<script>"):-len("</script>")] + "\n" + (BASE / "site-q-index.js").read_text(encoding="utf-8"))
    theme = (BASE / "site-theme.css").read_text(encoding="utf-8")
    theme = theme.replace("#B5562F", ACCENT).replace("#b5562f", ACCENT).replace("#2B4C7E", ACCENT).replace("#2b4c7e", ACCENT)
    theme = theme.replace("アンダーライティング対策マスター", BRAND).replace("ケアマネ試験対策マスター", BRAND)
    for old, new in GLOBAL_REPLACE:
        theme = theme.replace(old, new)
    # 対策サイト共通の表示崩れの修正（subsites/_shared/fixes.css）。デザインはカードのまま、本体に揃えない
    theme += (BASE.parent.parent / "_shared" / "fixes.css").read_text(encoding="utf-8")
    write("site-theme.css", theme)

    sw = (BASE / "sw.js").read_text(encoding="utf-8")
    sw = re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'sr-pwa-{TODAY}';", sw)
    old = "keys.filter((k) => k !== CACHE)"
    if sw.count(old) != 1:
        raise SystemExit("sw.js の控えの削除の処理が見つかりません")
    sw = sw.replace(old, "keys.filter((k) => k !== CACHE && k.startsWith('sr-pwa-'))")
    write("sw.js", sw)

    man = json.loads((BASE / "manifest.webmanifest").read_text(encoding="utf-8"))
    man.update({"name": BRAND, "short_name": "社労士対策", "description": CFG["siteDescription"], "theme_color": ACCENT})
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
        if u.startswith("kakomon/") and not re.match(r"kakomon/\d+/[qs]\d+/", u):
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
    sw.write_text(re.sub(r"const CACHE = '[^']*';", f"const CACHE = 'sr-pwa-{key}';", t), encoding="utf-8")


def check_root_paths() -> None:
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
    robots = DIST.parent / "robots.txt"
    if not robots.exists():
        return
    line = f"Sitemap: {ORIGIN}/sitemap.xml"
    t = robots.read_text(encoding="utf-8")
    if line not in t:
        robots.write_text(t.rstrip("\n") + "\n" + line + "\n", encoding="utf-8")


# 土台（登録販売者サイト）・ほかのサイトの文言が残っていないか。「予想模試」は無料サイトでは使わない
LEFTOVER = ["登録販売", "手引き", "医薬品", "tohan", "登販", "五肢", "四肢", "4択", "四択", "予想模試", "過去問形式形式",
            "アンダーライティング", "日本アンダーライティング協会", "ケアマネ", "介護支援専門員", "初級", "中級", "上級", "caremane"]


def check_duplicates(ichi: list[dict], prac: list[dict], mock: list[dict]) -> None:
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
            if w in ("初級", "中級", "上級") and rel_p == "index.html":
                continue
            # 問題データ（健康保険の一部保険外療養などで医薬品・介護保険を扱う問題）から作るページは対象外
            if w in ("医薬品", "手引き", "介護支援専門員") and (rel_p.startswith(("kakomon/", "q/")) or p.name.startswith("exam-site-data-")):
                continue
            n = text.count(w)
            if n:
                bad.append(f"{rel_p}: 「{w}」{n}件")
    if bad:
        raise SystemExit("土台・ほかのサイトの文言が残っています:\n" + "\n".join("  " + b for b in bad[:40]))


def main() -> None:
    global DIST
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="出力先（既定: subsites/sharoshi/dist）")
    ap.add_argument("--stats", action="store_true", help="正解の偏りなどの集計だけを表示する")
    args = ap.parse_args()
    ichi, prac, mock, sen = load()
    errs = bias_report(prac, mock, ichi, strict=not args.stats)
    if args.stats:
        return
    if errs:
        raise SystemExit("正解の偏りが目安を外れています（上の【偏りの要確認】を直してください）")
    if args.out:
        DIST = Path(args.out).resolve()
    if DIST.exists():
        if any(DIST.iterdir()) and not (DIST / "exam-site-data-ichimondou.js").exists():
            raise SystemExit(f"{DIST} はこのサイトの出力先ではないようです（中身があるため中止）")
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    n_ichi, n_prac, n_mock = build_data_js(ichi, prac, mock, sen)
    build_ichimon(ichi, prac)
    build_practice(prac, sen)
    build_sentaku(sen)
    build_kakomon_questions(mock, prac, sen)
    build_kakomon_sets(mock, sen)
    build_kakomon_fields(mock, prac, ichi, sen)
    build_kakomon_hub(ichi, prac, mock, sen)
    build_kijun_page()
    build_year_pages(ichi, prac, mock)
    build_hokaisei_page()
    build_index(n_ichi, n_prac, n_mock, len(mock))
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
    print(f"一問一答 {n_ichi}問 / 実践演習（アプリの問題数）{n_prac}問 / 過去問形式（アプリの問題数）{n_mock}問 / 選択式 {len(sen)}問 → {DIST}（HTML {n_pages}ページ）")


if __name__ == "__main__":
    main()
