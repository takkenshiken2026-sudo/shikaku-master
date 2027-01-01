#!/usr/bin/env python3
"""certifications.csv から静的サイト(prototype/site/)を生成する。

- site/index.html        : ファセット検索トップ(大分類・type・フリーワード)
- site/c/<slug>.html     : 資格詳細ページ
- site/data/certifications.json : クライアント検索用データ
- site/assets/app.css, search.js

掲載対象(indexable): is_bucket=0 かつ is_duplicate=0 かつ scope=domestic。
プロトタイプのため全ページ <meta name="robots" content="noindex"> で出力。
事実値(受験料/合格率/公式URL)は未検証なら「公式で確認」を促す。
"""
import colorsys
import csv
import hashlib
import html
import json
import math
import re
import shutil
from collections import Counter
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "certifications.csv"
CAREERS_CSV = ROOT / "data" / "careers.csv"
EXAM_CSV = ROOT / "data" / "exam_details.csv"
STUDY_CSV = ROOT / "data" / "study_time.csv"
DIFFICULTY_CSV = ROOT / "data" / "difficulty.csv"
SITE = ROOT / "site"
BRAND = ROOT / "brand"
ASSET_V = ""


def fit_desc(lead: str, facts: str = "", filler: str = "", limit: int = 120) -> str:
    """検索結果の説明文を作る。文の途中で切らず「。」の区切りで limit 字以内に収め、
    facts（受験料・合格率など）は必ず残す。短すぎる場合は filler を足す。"""
    lead = re.sub(r"\s+", " ", lead or "").strip()
    sents = [x for x in re.split(r"(?<=。)", lead) if x.strip()]
    room = limit - len(facts)
    out = ""
    for x in sents:
        if len(out) + len(x) > room:
            break
        out += x
    if not out and sents:
        first = sents[0]
        out = first[:max(room - 1, 20)].rstrip("、・") + "…"
    out = (out + facts).strip()
    if len(out) < 80 and filler and len(out) + len(filler) <= limit + 20:
        out += filler
    return out.strip()


def asset_url(base: str, path: str) -> str:
    href = f"{base}{path}"
    return f"{href}?v={ASSET_V}" if ASSET_V else href

# 厚労省 職業情報提供サイト（job tag）— 関連職業の公式ディスカバリ導線
JOBTAG_URL = "https://shigoto.mhlw.go.jp/User/Search/Top"

SITE_NAME = "資格マスター"
# ヘッダーの一言。「国内最大級」のような根拠を示せない表現は使わず、掲載数の事実で書く（main() で掲載数から決める）
SITE_TAGLINE = "資格の情報サイト"
SITE_DESC = "日本の資格を「探せる・絞れる・比べられる」資格データベース。受験料・試験形式・受験資格・合格率・実施団体・公式サイトを公式の一次情報に基づき掲載。"
BASE_URL = "https://shikaku-master.jp"
CUSTOM_DOMAIN = "shikaku-master.jp"
GA4_MEASUREMENT_ID = "G-KERDMXDPSR"

# 問い合わせ先（AdSense審査の必須要件）。独自ドメインのメールを推奨。
CONTACT_EMAIL = "info@shikaku-master.jp"
# ポリシー類の制定日・最終改定日（表示用）。
POLICY_ESTABLISHED = "2026年1月1日"
POLICY_UPDATED = "2026年7月25日"

# Google AdSense サイト運営者ID（例: "pub-1234567890123456"）。
# 設定すると ads.txt・広告スクリプト・確認用メタタグをビルド時に出力する。
# 空にすると一切出力しない（誤った ads.txt は「不明」判定の原因になるため）。
ADSENSE_PUB_ID = "pub-7927260139193410"

# 運営者が制作する資格別の対策サイト（「おすすめの資格対策サイト」導線）。
# 通常リンク（dofollow）・別タブ。certs に該当資格 slug を持つものは、その詳細ページにも出し分ける。
PARTNER_SITES = [
    {"name": "宅建対策サイト", "url": "https://takken-master.jp/",
     "tagline": "宅地建物取引士（不動産）", "certs": ["c-3207"]},
    {"name": "マンション管理士対策サイト", "url": "https://mankan-master.jp/",
     "tagline": "不動産・マンション管理", "certs": ["c-3209"]},
    {"name": "管理業務主任者対策サイト", "url": "https://kangyou-master.jp/",
     "tagline": "不動産・マンション管理", "certs": ["c-3210"]},
    {"name": "賃貸不動産経営管理士対策サイト", "url": "https://chintaikanrishi-master.jp/",
     "tagline": "不動産・賃貸管理", "certs": []},
    {"name": "FP対策サイト", "url": "https://fp-master.jp/",
     "tagline": "FP技能士 1〜3級・CFP/AFP",
     "certs": ["c-2505", "c-2515", "c-2516", "c-2517"]},
    {"name": "証券外務員対策サイト", "url": "https://gaimuin-master.jp/",
     "tagline": "一種・二種外務員資格", "certs": ["c-4201"]},
    {"name": "危険物取扱者対策サイト", "url": "https://kikenbutsu-master.jp/",
     "tagline": "甲種・乙種・丙種",
     "certs": ["c-5206", "c-5207", "c-5208"]},
    {"name": "ボイラー技士対策サイト", "url": "https://boiler-master.jp/",
     "tagline": "特級・1級・2級", "certs": ["c-6701", "c-6702", "c-6703"]},
    {"name": "第一種衛生管理者対策サイト", "url": "https://eisei1shu-master.jp/",
     "tagline": "労働衛生管理", "certs": ["c-2202"]},
    {"name": "第二種衛生管理者対策サイト", "url": "https://eisei2shu-master.jp/",
     "tagline": "労働衛生管理", "certs": ["c-2203"]},
    {"name": "運行管理者対策サイト", "url": "https://unkan-master.jp/",
     "tagline": "旅客・貨物", "certs": ["c-3705", "c-3706"]},
    {"name": "メンタルヘルス・マネジメント検定対策サイト", "url": "https://mentalhealth-master.jp/",
     "tagline": "II種ほか", "certs": []},
    {"name": "AI資格対策サイト", "url": "https://ai-master.jp/",
     "tagline": "AI・データサイエンス系", "certs": []},
    # 本体のディレクトリ（site/underwriting/）として公開。subsites/underwriting で生成する。
    {"name": "アンダーライティング過去問対策サイト", "url": "https://shikaku-master.jp/underwriting/",
     "tagline": "生命保険の危険選択（過去問形式・一問一答）", "certs": []},
    # 本体のディレクトリ（site/shoken-analyst/）として公開。subsites/shoken-analyst で生成する。
    {"name": "証券アナリスト過去問対策サイト", "url": "https://shikaku-master.jp/shoken-analyst/",
     "tagline": "1次試験 科目Ⅰ・Ⅱ・Ⅲ（過去問形式・一問一答）", "certs": ["c-2504"]},
    # 本体のディレクトリ（site/boki/）として公開。subsites/boki で生成する（3級・2級）
    {"name": "日商簿記 過去問対策サイト（3級・2級）", "url": "https://shikaku-master.jp/boki/",
     "tagline": "過去問形式・実践演習・一問一答（2027年度対応）", "certs": ["c-3625", "c-3624"]},
    # 本体のディレクトリ（site/kanken/）として公開。subsites/kanken で生成する。いまは5級・4級・3級・準2級・2級
    # （本体の資格データは1級 c-3511・2級 c-3512 だけ。2級に対応したので c-3512 を結び付ける）
    {"name": "漢字対策マスター（漢検5級・4級・3級・準2級・2級の過去問対策）", "url": "https://shikaku-master.jp/kanken/",
     "tagline": "日本漢字能力検定（漢検）5級・4級・3級・準2級・2級の過去問形式・実践演習・一問一答", "certs": ["c-3512"]},
    # 本体のディレクトリ（site/hoikushi/）として公開。subsites/hoikushi で生成する。
    {"name": "保育士試験 過去問対策サイト", "url": "https://shikaku-master.jp/hoikushi/",
     "tagline": "筆記9科目（過去問形式・実践演習・一問一答）", "certs": ["c-2303"]},
    # 本体のディレクトリ（site/caremane/）として公開。subsites/caremane で生成する。
    {"name": "ケアマネ試験 過去問対策サイト", "url": "https://shikaku-master.jp/caremane/",
     "tagline": "介護支援専門員実務研修受講試験（過去問形式・実践演習・一問一答）", "certs": ["c-2308"]},
    # 本体のディレクトリ（site/shobosetsubishi/）として公開。subsites/shobosetsubishi で生成する。いまは乙種第6類・乙種第4類・甲種第4類・甲種第1類・乙種第1類・乙種第7類・乙種第5類・甲種第5類・乙種第2類・甲種第2類・乙種第3類・甲種第3類・甲種特類
    {"name": "消防設備士試験 過去問対策サイト", "url": "https://shikaku-master.jp/shobosetsubishi/",
     "tagline": "乙種第6類・乙種第4類・甲種第4類・甲種第1類・乙種第1類・乙種第7類・乙種第5類・甲種第5類・乙種第2類・甲種第2類・乙種第3類・甲種第3類・甲種特類（過去問形式・実践演習・一問一答）", "certs": ["c-4501", "c-4502"]},
    # 本体のディレクトリ（site/zeirishi/）として公開。subsites/zeirishi で生成する。簿記論・財務諸表論と税法8科目の全10科目
    {"name": "税理士試験 過去問対策サイト（全10科目）", "url": "https://shikaku-master.jp/zeirishi/",
     "tagline": "簿記論・財務諸表論・法人税法など全10科目（過去問形式・実践演習・一問一答）", "certs": ["c-2503"]},
    # 本体のディレクトリ（site/sharoshi/）として公開。subsites/sharoshi で生成する。
    {"name": "社労士試験 過去問対策サイト", "url": "https://shikaku-master.jp/sharoshi/",
     "tagline": "選択式・択一式（過去問形式・実践演習・一問一答）", "certs": ["c-2510"]},
]
PARTNER_BY_CERT = {}
for _p in PARTNER_SITES:
    for _c in _p["certs"]:
        PARTNER_BY_CERT.setdefault(_c, []).append(_p)

# 本体のディレクトリとして公開している分野サイト（site/<dir>/）の過去問の入口。
# 分野別ページ（bunya/<slug>.html）と資格詳細ページ（c/<slug>.html）から、同じサイト内のリンクとして張る。
# bunya: 載せる分野別ページの slug（MAJOR_SLUGS の値）。certs: 資格 slug → (過去問の入口のパス, リンク文の試験名)。
SUBSITE_KAKOMON = [
    {"dir": "zeirishi", "exam": "税理士試験", "note": "全10科目の年度別の出題と過去問形式の問題",
     "bunya": ["finance"], "certs": {"c-2503": ("kakomon/", "税理士試験")}},
    {"dir": "boki", "exam": "日商簿記（3級・2級）", "note": "2027年度の出題区分表に対応した過去問形式の問題",
     "bunya": ["finance"], "certs": {"c-3625": ("kakomon/", "日商簿記3級"), "c-3624": ("kakomon/2kyu/", "日商簿記2級")}},
    {"dir": "shoken-analyst", "exam": "証券アナリスト1次試験", "note": "科目Ⅰ・Ⅱ・Ⅲの過去問形式の問題",
     "bunya": ["finance"], "certs": {"c-2504": ("kakomon/", "証券アナリスト1次試験")}},
    {"dir": "sharoshi", "exam": "社労士試験", "note": "選択式・択一式の過去問形式の問題と合格基準",
     "bunya": ["law", "finance"], "certs": {"c-2510": ("kakomon/", "社労士試験")}},
    {"dir": "underwriting", "exam": "アンダーライティング", "note": "生命保険の危険選択（初級・中級・上級）の過去問形式の問題",
     "bunya": ["finance"], "certs": {}},
    {"dir": "caremane", "exam": "ケアマネ試験", "note": "介護支援専門員実務研修受講試験の過去問形式の問題",
     "bunya": ["welfare"], "certs": {"c-2308": ("kakomon/", "ケアマネ試験")}},
    {"dir": "hoikushi", "exam": "保育士試験", "note": "筆記9科目の過去問形式の問題",
     "bunya": ["welfare", "education"], "certs": {"c-2303": ("kakomon/", "保育士試験")}},
    {"dir": "shobosetsubishi", "exam": "消防設備士", "note": "乙種・甲種 全13区分の過去問形式の問題",
     "bunya": ["safety"], "certs": {"c-4501": ("kakomon/", "消防設備士（甲種）"), "c-4502": ("kakomon/", "消防設備士（乙種）")}},
    {"dir": "kanken", "exam": "漢検", "note": "日本漢字能力検定 5級〜2級の過去問形式の問題",
     "bunya": ["language"], "certs": {"c-3512": ("kakomon/2kyu/", "漢検2級")}},
]


def bunya_kakomon_html(bslug):
    """分野別ページに、その分野の分野サイトの過去問の入口を並べる（同じサイト内のリンク）。"""
    subs = [s for s in SUBSITE_KAKOMON if bslug in s["bunya"]]
    if not subs:
        return ""
    items = "".join(
        f'<li><a href="../{s["dir"]}/kakomon/">{esc(s["exam"])}の過去問（無料・解説つき）</a>'
        f'<span class="muted">：{esc(s["note"])}</span></li>' for s in subs)
    return ('<section class="bunya-kakomon" aria-labelledby="bk-h">'
            '<h2 id="bk-h">この分野の過去問対策（無料・解説つき）</h2>'
            f'<ul class="bunya-kakomon-list">{items}</ul></section>')


def cert_kakomon_links(slug):
    """資格詳細ページから、対応する分野サイトの過去問の入口へのリンク（同じサイト内）。"""
    return [(f'../{s["dir"]}/{s["certs"][slug][0]}', s["certs"][slug][1])
            for s in SUBSITE_KAKOMON if slug in s["certs"]]


def partner_cards_html():
    """おすすめ対策サイトのカード一覧（トップ・aboutで使用）。"""
    return "".join(
        f'<a class="partner-card" href="{esc(p["url"])}" target="_blank" rel="noopener">'
        f'<span class="partner-card-name">{esc(p["name"])}<span class="partner-ext" aria-hidden="true">↗</span></span>'
        f'<span class="partner-card-tag">{esc(p["tagline"])}</span></a>'
        for p in PARTNER_SITES)


def partner_menu_html():
    """ヘッダーの「資格対策サイト」メニュー（パソコンの開閉パネル・スマホのメニュー内）用のリンク一覧。"""
    return "".join(
        f'<li><a href="{esc(p["url"])}" target="_blank" rel="noopener">'
        f'<span class="pm-name">{esc(p["name"])}<span class="partner-ext" aria-hidden="true">↗</span></span>'
        f'<span class="pm-tag">{esc(p["tagline"])}</span></a></li>'
        for p in PARTNER_SITES)


def partner_detail_html(slug):
    """資格詳細ページに、その資格の対策サイトがあれば出し分けるボックス。"""
    ps = PARTNER_BY_CERT.get(slug)
    if not ps:
        return ""
    items = "".join(
        f'<a class="partner-detail-card" href="{esc(p["url"])}" target="_blank" rel="noopener">'
        f'<span class="pd-name">{esc(p["name"])}<span class="partner-ext" aria-hidden="true">↗</span></span>'
        f'<span class="pd-tag">{esc(p["tagline"])}</span></a>' for p in ps)
    kako = "".join(f'<li><a href="{esc(u)}">{esc(lb)}の過去問（無料・解説つき）</a></li>'
                   for u, lb in cert_kakomon_links(slug))
    kako = f'<ul class="partner-kakomon-links">{kako}</ul>' if kako else ""
    return ('<section class="detail-section detail-section--partner" aria-labelledby="pd-h">'
            '<h2 class="detail-section-title" id="pd-h">この資格の対策サイト</h2>'
            f'<div class="partner-detail-grid">{items}</div>{kako}'
            '<p class="detail-footnote">当サイト運営者が制作している学習・対策サイトです。</p>'
            '</section>')


TYPE_BADGE = {
    "国家": ("国家資格", "badge-national"),
    "公的": ("公的資格", "badge-public"),
    "民間": ("民間資格", "badge-private"),
    "要確認": ("区分要確認", "badge-unknown"),
    "海外": ("海外資格", "badge-overseas"),
}


def type_reason_note(cert_type, badge_label, reason):
    """バッジと重複する接頭辞を除き、補足理由だけを返す。"""
    if not reason:
        return ""
    r = reason.strip()
    prefixes = (
        badge_label,
        f"{cert_type}資格",
        cert_type,
        "民間資格",
        "国家資格",
        "公的資格",
        "区分要確認",
    )
    for prefix in prefixes:
        if r.startswith(prefix):
            r = r[len(prefix):].strip()
            break
    if r.startswith("(") and r.endswith(")"):
        r = r[1:-1].strip()
    if not r or r in {badge_label, cert_type, f"{cert_type}資格"}:
        return ""
    return f' <span class="muted">（{esc(r)}）</span>'


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def load_rows():
    with CSV.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_careers():
    """slug → {careers, source} の辞書。出典付きで個別キュレーションした関連職業。"""
    if not CAREERS_CSV.exists():
        return {}
    out = {}
    with CAREERS_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            careers = (r.get("careers") or "").strip()
            if s and careers:
                out[s] = {"careers": careers, "source": (r.get("source") or "").strip()}
    return out


CAREERS = load_careers()


def load_exam_details():
    """slug → {exam_subjects, applicants, source}。公式の一次情報に基づく試験科目・受験者数。"""
    if not EXAM_CSV.exists():
        return {}
    out = {}
    with EXAM_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            if not s:
                continue
            out[s] = {
                "exam_subjects": (r.get("exam_subjects") or "").strip(),
                "applicants": (r.get("applicants") or "").strip(),
                "source": (r.get("source") or "").strip(),
            }
    return out


EXAM = load_exam_details()


def load_descriptions():
    """slug → 手書きの独自解説文（編集部によるユニーク概要）。"""
    path = ROOT / "data" / "descriptions.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            d = (r.get("description") or "").strip()
            if s and d:
                out[s] = d
    return out


DESC = load_descriptions()


def load_triage():
    """slug → {kind, note, successor_slug, source}。廃止・名称変更・補足の沿革注記
    （一次情報で確認した編集情報）。薄い seed ページに正確な案内を表示する。"""
    path = ROOT / "data" / "seed_triage.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            if s and (r.get("note") or "").strip():
                out[s] = {k: (r.get(k) or "").strip()
                          for k in ("kind", "note", "successor_slug", "source")}
    return out


TRIAGE = load_triage()


def load_guides():
    """slug → {suited, study, career} 主要資格の編集ガイダンス（手書き・定性的）。

    勉強法の考え方・向いている人・取得後の活かし方など、データ生成では書けない
    読者価値の高い解説。具体的な数値（年収・合格点等）は扱わず一般知識の範囲で記述。
    """
    path = ROOT / "data" / "guides.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            if not s:
                continue
            g = {k: (r.get(k) or "").strip()
                 for k in ("suited", "difficulty", "study", "steps",
                           "pitfalls", "career")}
            if any(g.values()):
                out[s] = g
    return out


GUIDES = load_guides()


def load_articles():
    """data/articles.json → SEO記事（コラム）のリスト。検索意図の高い情報系記事を
    独立ページとして生成し、関連する資格詳細・特集ページへ送客する。"""
    path = ROOT / "data" / "articles.json"
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"  WARN articles.json 読み込み失敗: {e}", file=sys.stderr)
        return []


ARTICLES = load_articles()


def load_study_time():
    """slug → {study_hours, source}。学習時間の目安（編集値・公式の一次情報ではない）。"""
    if not STUDY_CSV.exists():
        return {}
    out = {}
    with STUDY_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            h = (r.get("study_hours") or "").strip()
            if s and h:
                out[s] = {"study_hours": h, "source": (r.get("source") or "").strip()}
    return out


STUDY = load_study_time()


def load_aliases():
    """slug → [alias, ...]。検索用の略称・かな・表記ゆれ（表示には使わない）。"""
    path = ROOT / "data" / "aliases.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            a = [x.strip() for x in (r.get("aliases") or "").split(";") if x.strip()]
            if s and a:
                out.setdefault(s, []).extend(a)
    return out


ALIASES = load_aliases()


def load_readings():
    """slug → 資格名の読み（カタカナ）。ひらがな検索用。tools/gen_readings.py で生成。"""
    path = ROOT / "data" / "readings.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["slug"]: r["reading"] for r in csv.DictReader(f) if r.get("reading")}


READINGS = load_readings()


def load_provisional():
    """slug → {pass_rate, applicants, source, note}。暫定・非公式の参考値。

    公式の一次情報が未取得の資格について、第三者集計等に基づく暫定値を保持する。
    正本（overrides.csv / exam_details.csv）とは分離し、公式値が空のときだけ
    フォールバック表示する。表示時は必ず「暫定（非公式）」と明示する。
    ランキング・検索・難易度スコアには一切用いない（公式値のみ）。
    """
    path = ROOT / "data" / "provisional.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            if not s:
                continue
            out[s] = {
                "pass_rate": (r.get("pass_rate") or "").strip(),
                "applicants": (r.get("applicants") or "").strip(),
                "source": (r.get("source") or "").strip(),
                "note": (r.get("note") or "").strip(),
            }
    return out


PROVISIONAL = load_provisional()


def load_difficulty_data():
    """slug → {value, source}。編集部が出典付きで投入する難易度データ（0-100、高いほど難）。
    総合難易度スコアの第3軸。空でも可（その場合は合格率・学習時間のみで算出）。"""
    if not DIFFICULTY_CSV.exists():
        return {}
    out = {}
    with DIFFICULTY_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            v = (r.get("difficulty") or "").strip()
            if not s or not v:
                continue
            try:
                val = float(v)
            except ValueError:
                continue
            out[s] = {"value": val, "source": (r.get("source") or "").strip()}
    return out


DIFFICULTY_DATA = load_difficulty_data()


# ── 職種データベース（occupations.csv / cert_occupations.csv）──
import build_occupations as occlib  # 正規化ロジック（split_name_note / canonical）を共有

OCC_CSV = ROOT / "data" / "occupations.csv"
MAP_CSV = ROOT / "data" / "cert_occupations.csv"
OCC_DESC_CSV = ROOT / "data" / "occupation_descriptions.csv"


def load_occupations():
    """occ_id → {name, major_category, cert_count}。職種マスタ。"""
    if not OCC_CSV.exists():
        return {}
    out = {}
    with OCC_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            oid = (r.get("occ_id") or "").strip()
            nm = (r.get("name") or "").strip()
            if not oid or not nm:
                continue
            try:
                cc = int(r.get("cert_count") or 0)
            except ValueError:
                cc = 0
            out[oid] = {"name": nm, "major_category": (r.get("major_category") or "").strip(),
                        "cert_count": cc}
    return out


OCC = load_occupations()
OCC_ID_BY_NAME = {v["name"]: k for k, v in OCC.items()}


def load_cert_occ():
    """occ_id → [slug]（逆引き）と slug → set(occ_id) を返す。"""
    occ_certs, slug_occs = {}, {}
    if not MAP_CSV.exists():
        return occ_certs, slug_occs
    with MAP_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            oid = (r.get("occ_id") or "").strip()
            if not s or not oid:
                continue
            occ_certs.setdefault(oid, []).append(s)
            slug_occs.setdefault(s, set()).add(oid)
    return occ_certs, slug_occs


OCC_CERTS, SLUG_OCC_IDS = load_cert_occ()


def load_occupation_descriptions():
    """occ_id → {summary, work, skills}（手書きのキュレーション。work/skillsは任意）。"""
    if not OCC_DESC_CSV.exists():
        return {}
    out = {}
    with OCC_DESC_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            oid = (r.get("occ_id") or "").strip()
            d = (r.get("summary") or "").strip()
            if oid and d:
                out[oid] = {"summary": d,
                            "work": (r.get("work") or "").strip(),
                            "skills": (r.get("skills") or "").strip()}
    return out


OCC_DESC = load_occupation_descriptions()


def load_occupation_salary():
    """occ_id → 想定年収レンジ（目安・編集値）。公式値ではない。"""
    path = ROOT / "data" / "occupation_salary.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            oid = (r.get("occ_id") or "").strip()
            sal = (r.get("salary") or "").strip()
            if oid and sal:
                out[oid] = sal
    return out


OCC_SALARY = load_occupation_salary()


def load_salary_by_age():
    """occ_id → [(年代ラベル, 下限万円, 上限万円), ...]。年代別の想定年収（編集値・非公式）。"""
    path = ROOT / "data" / "occupation_salary_by_age.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            oid = (r.get("occ_id") or "").strip()
            if not oid:
                continue
            try:
                bands = [("20代", int(r["lo20"]), int(r["hi20"])),
                         ("30代", int(r["lo30"]), int(r["hi30"])),
                         ("40代", int(r["lo40"]), int(r["hi40"])),
                         ("50代", int(r["lo50"]), int(r["hi50"]))]
            except (ValueError, KeyError):
                continue
            out[oid] = bands
    return out


SALARY_BY_AGE = load_salary_by_age()


def _salary_age_block(occ_id):
    """年代別の想定年収（目安）を表＋横棒で表示。データのある職種のみ。"""
    bands = SALARY_BY_AGE.get(occ_id)
    if not bands:
        return ""
    mn = min(lo for _, lo, _ in bands)
    mx = max(hi for _, _, hi in bands)
    span = (mx - mn) or 1
    rows = []
    for label, lo, hi in bands:
        x0 = (lo - mn) / span * 100
        w = max(4.0, (hi - lo) / span * 100)
        rows.append(
            f'<tr><th scope="row">{esc(label)}</th>'
            f'<td class="sage-range">{lo:,}〜{hi:,}<span class="sage-unit">万円</span></td>'
            f'<td class="sage-barcell"><span class="sage-bar" style="margin-left:{x0:.1f}%;width:{w:.1f}%"></span></td></tr>')
    return (
        '<section class="occ-salary occ-salary-age"><h2>年代別の想定年収（目安）</h2>'
        '<div class="sage-wrap"><table class="sage-table">'
        '<thead><tr><th scope="col">年代</th><th scope="col">想定年収</th>'
        '<th scope="col" class="sage-barhead">水準の目安</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        '<p class="muted occ-salary-note">※年代別の金額は公開の賃金統計・求人情報を参考にした'
        '<strong>編集部の目安（非公式）</strong>です。実際は地域・経験・勤務先・雇用形態により'
        '大きく異なります。公的な年齢階級別の賃金データは'
        f'<a href="{JOBTAG_URL}" rel="nofollow noopener" target="_blank">厚生労働省 job tag</a>'
        '・賃金構造基本統計調査等でご確認ください。</p></section>')


def load_cert_diff():
    """slug → 資格あり/なしの差（区分・独占業務・資格手当の目安など。編集値・非公式）。"""
    path = ROOT / "data" / "cert_diff.csv"
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            s = (r.get("slug") or "").strip()
            if s:
                out[s] = {k: (r.get(k) or "").strip()
                          for k in ("kind", "without", "with_role", "allowance", "note")}
    return out


CERT_DIFF = load_cert_diff()


def _salary_quantitative(sal):
    """『約480〜560万円』等のレンジを schema.org の QuantitativeValue(円・年額) に変換。"""
    if not sal:
        return None
    m = re.search(r"([0-9,]+)\s*[〜~～]\s*([0-9,]+)\s*万", sal)
    if not m:
        return None
    lo = int(m.group(1).replace(",", "")) * 10000
    hi = int(m.group(2).replace(",", "")) * 10000
    return {"@type": "QuantitativeValue", "minValue": lo, "maxValue": hi,
            "unitText": "YEAR"}


def _salary_upper_man(sal):
    """『約400〜560万円』等から上限（万円・整数）を取り出す。無ければ None。"""
    nums = re.findall(r"([0-9,]+)\s*万", sal or "")
    if not nums:
        return None
    return max(int(n.replace(",", "")) for n in nums)


def cert_salary(slug):
    """資格slugが活かせる職業のうち、想定年収（編集部目安）の上限が最も高いものを返す。
    (上限万円, 職業名, 年収レンジ表記) または None。職業ベースの目安で公式値ではない。"""
    best = None
    # occ_id 昇順で走査し、同額時は最初（最小 occ_id）を採用してビルドを決定的にする
    for oid in sorted(SLUG_OCC_IDS.get(slug, ())):
        sal = OCC_SALARY.get(oid)
        if not sal:
            continue
        up = _salary_upper_man(sal)
        if up is None:
            continue
        if best is None or up > best[0]:
            best = (up, (OCC.get(oid, {}) or {}).get("name", ""), sal)
    return best


# ── おすすめ教材・講座（アフィリエイト対応。本体DBとは分離）──
MATERIALS_CSV = ROOT / "data" / "materials.csv"


def load_materials():
    """slug → [教材dict]。編集部選定の学習教材・講座。affiliate列があれば収益リンク。"""
    if not MATERIALS_CSV.exists():
        return {}
    out = {}
    with MATERIALS_CSV.open(encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f)):
            s = (r.get("slug") or "").strip()
            title = (r.get("title") or "").strip()
            if not s or not title:
                continue
            out.setdefault(s, []).append({
                "kind": (r.get("kind") or "教材").strip(),
                "title": title,
                "provider": (r.get("provider") or "").strip(),
                "url": (r.get("url") or "").strip(),
                "affiliate": (r.get("affiliate") or "").strip(),
                "note": (r.get("note") or "").strip(),
                "sort": (r.get("sort") or "").strip(),
                "_order": i,
            })
    return out


MATERIALS = load_materials()

AFFILIATE_TRACKING_PIXELS = {
    "https://t.afi-b.com/visit.php?a=y7404W-o7355559_7&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/o7355559_7",
    "https://t.afi-b.com/visit.php?a=y7404W-47355627_b&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/47355627_b",
    "https://t.afi-b.com/visit.php?a=y7404W-G7355628_0&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/G7355628_0",
    "https://t.afi-b.com/visit.php?a=y7404W-Q7355629_f&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/Q7355629_f",
    "https://t.afi-b.com/visit.php?a=y7404W-f7355630_4&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/f7355630_4",
    "https://t.afi-b.com/visit.php?a=y7404W-a7355632_c&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/a7355632_c",
    "https://t.afi-b.com/visit.php?a=y7404W-z7355633_s&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/z7355633_s",
    "https://t.afi-b.com/visit.php?a=y7404W-D7355634_J&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/D7355634_J",
    "https://t.afi-b.com/visit.php?a=y7404W-t7355635_4&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/t7355635_4",
    "https://t.afi-b.com/visit.php?a=y7404W-T288086j&p=b984781I":
        "https://t.afi-b.com/lead/y7404W/b984781I/T288086j",
}

# afi-b 画像バナー（資格詳細の教材セクション用）
# src: 外部/ローカル画像URL。cover_slug 指定時はサイトの資格カバー見た目を使う。
AFFILIATE_BANNER_IMAGES = {
    "https://t.afi-b.com/visit.php?a=y7404W-T288086j&p=b984781I": {
        "src": "https://www.afi-b.com/upload_image/7404-1488711346-3.jpg",
        "width": 250,
        "height": 250,
        "alt": "宅建",
    },
}

# 同一アフィ講座を複数資格に紐づける場合、一覧では代表資格だけ出す
COURSE_LIST_PRIMARY_BY_TITLE = {
    "スタディング 技術士講座": "c-1317",   # 建設部門
    "スタディング 販売士講座": "c-4103",   # 3級
    "メンタルヘルス・マネジメント®検定": "c-9022",  # III種
    "スタディング 建築士講座": "c-1302",   # 二級
    "マンション管理士／管理業務主任者": "c-3209",  # マンション管理士
}


# ── 転職・就職サービス（アフィリエイト。職種の分野別/職種別/資格別に出し分け）──
JOBCHANGE_CSV = ROOT / "data" / "jobchange.csv"


def load_jobchange():
    """(key_type, key) → [service dict]。転職・就職アフィリの掲載データ。
    key_type は occ_category（職種の分野）/ occ_id（特定職種）/ slug（特定資格）。"""
    out = {}
    if not JOBCHANGE_CSV.exists():
        return out
    with JOBCHANGE_CSV.open(encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f)):
            kt = (r.get("key_type") or "").strip()
            k = (r.get("key") or "").strip()
            svc = (r.get("service") or "").strip()
            aff = (r.get("affiliate") or "").strip()
            if not kt or not k or not svc or not aff:
                continue
            out.setdefault((kt, k), []).append({
                "service": svc,
                "provider": (r.get("provider") or "").strip(),
                "affiliate": aff,
                "note": (r.get("note") or "").strip(),
                "sort": (r.get("sort") or "").strip(),
                "_order": i,
            })
    for v in out.values():
        v.sort(key=lambda m: (int(m["sort"]) if m["sort"].isdigit() else 999, m["_order"]))
    return out


JOBCHANGE = load_jobchange()


def jobchange_services(major_category=None, occ_id=None, slug=None):
    """優先度順（資格個別→職種個別→分野）に転職サービスを集約（重複除去）。"""
    seen, out = set(), []
    for kt, k in (("slug", slug), ("occ_id", occ_id), ("occ_category", major_category)):
        if not k:
            continue
        for s in JOBCHANGE.get((kt, k), []):
            key = s["affiliate"] or s["service"]
            if key in seen:
                continue
            seen.add(key)
            out.append(s)
    return out


def render_jobchange_block(services, lead_html):
    """転職・就職CTAブロック（広告開示つき）。servicesが空なら空文字。"""
    if not services:
        return ""
    cards = []
    for s in services:
        note = f'<span class="jc-note">{esc(s["note"])}</span>' if s.get("note") else ""
        cards.append(
            f'<li class="jc-card"><div class="jc-name">{esc(s["service"])}</div>{note}'
            f'<a class="btn-jobchange" href="{esc(s["affiliate"])}" '
            f'rel="sponsored nofollow noopener" target="_blank">無料で相談・登録する ↗</a></li>')
    return (
        '<section class="jobchange"><h2>転職・就職を考えている方へ</h2>'
        f'<p class="jc-lead">{lead_html}</p>'
        f'<ul class="jc-list">{"".join(cards)}</ul>'
        '<p class="jc-disclosure muted">※広告（アフィリエイト）を含みます。登録・相談は無料の'
        '場合が多いですが、対象地域・条件は各サービスの公式ページで必ずご確認ください。</p>'
        '</section>')


def _material_sort_key(m):
    """同一資格内の表示順（sort列 → CSV登録順 → 提供元 → タイトル）。"""
    raw = m.get("sort", "")
    try:
        sort_n = int(raw) if raw not in ("", None) else 10_000
    except ValueError:
        sort_n = 10_000
    return (sort_n, m.get("_order", 0), m.get("provider", ""), m.get("title", ""))


def courses_for_slug(slug):
    """1資格に紐づく講座のみを表示順で返す。"""
    courses = [m for m in (MATERIALS.get(slug) or []) if m["kind"] == "講座"]
    courses.sort(key=_material_sort_key)
    return courses


# ── 資格間の関係（ステップアップ・免除/受験資格・ダブルライセンス）──
RELATIONS_CSV = ROOT / "data" / "cert_relations.csv"


def load_cert_relations():
    """slug → {up, down, exempt_to, exempt_from, combo}（各 (相手slug, note) のリスト）。"""
    rel = {}

    def b(s):
        return rel.setdefault(s, {"up": [], "down": [], "exempt_to": [],
                                  "exempt_from": [], "combo": []})
    if not RELATIONS_CSV.exists():
        return rel
    with RELATIONS_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            a = (r.get("slug_a") or "").strip()
            c = (r.get("slug_b") or "").strip()
            t = (r.get("relation") or "").strip()
            note = (r.get("note") or "").strip()
            if not a or not c:
                continue
            if t == "step_up":
                b(a)["up"].append((c, note))
                b(c)["down"].append((a, note))
            elif t == "exemption":
                b(a)["exempt_to"].append((c, note))
                b(c)["exempt_from"].append((a, note))
            elif t == "combo":
                b(a)["combo"].append((c, note))
                b(c)["combo"].append((a, note))
    return rel


CERT_RELATIONS = load_cert_relations()


def _rel_name(s):
    """関連資格・ロードマップ用の短縮名。級・種別・スコア目安など識別に必要な括弧書きは残す。"""
    n = NAME_BY_SLUG.get(s, s)
    qualifiers = re.findall(r"[（(]([^）)]+)[）)]", n)
    base = re.sub(r"[（(][^）)]+[）)]", "", n).strip() or n
    for q in reversed(qualifiers):
        q = q.strip()
        if not q or len(q) > 14:
            continue
        if re.search(r"旧|廃止|所管|法律|国家資格|検定の|誰でも|一次情報", q):
            continue
        if re.search(r"種|級|類|号|部門|上級|中級|下級|全経|日商|\d+点", q):
            return f"{base}({q})"
    return base


def step_up_chain(slug):
    """step_up 関係をたどり、この資格を含む級・上位資格の直線チェーンを返す。
    前段階(down)を遡り、上位(up)を辿る。分岐は最初の枝のみを背骨に採用。"""
    seen = {slug}
    preds, cur = [], slug
    while True:
        nxt = next((s for s, _ in CERT_RELATIONS.get(cur, {}).get("down", []) if s not in seen), None)
        if not nxt:
            break
        preds.append(nxt); seen.add(nxt); cur = nxt
    preds.reverse()
    succs, cur = [], slug
    while True:
        nxt = next((s for s, _ in CERT_RELATIONS.get(cur, {}).get("up", []) if s not in seen), None)
        if not nxt:
            break
        succs.append(nxt); seen.add(nxt); cur = nxt
    return preds + [slug] + succs


def roadmap_html(slug, chain):
    """step_up チェーンを取得ロードマップとして横並び表示。2段未満なら空文字。"""
    if len(chain) < 2:
        return ""
    steps = []
    for i, s in enumerate(chain, 1):
        num = f'<span class="rm-num">{i}</span>'
        if s == slug:
            steps.append(f'<li class="rm-step rm-cur">{num}'
                         f'<span class="rm-name">{esc(_rel_name(s))}</span>'
                         f'<span class="rm-badge">いま見ている資格</span></li>')
        else:
            steps.append(f'<li class="rm-step">{num}'
                         f'<a class="rm-name" href="{esc(s)}.html">{esc(_rel_name(s))}</a></li>')
    return '<ol class="rm-track">' + "".join(steps) + "</ol>"


def _detail_link_item(slug, note=""):
    desc = f'<span class="detail-link-desc">{esc(note)}</span>' if note else ""
    return (f'<li class="detail-link-item"><a href="{esc(slug)}.html">'
            f'{esc(_rel_name(slug))}</a>{desc}</li>')


def detail_nav_html(slug, cat, rel_links, vs_pairs):
    """UI spec v2.8: detail-nav（ステップアップ + ほかの資格を見る）。"""
    rel = CERT_RELATIONS.get(slug)
    subs = []
    if rel:
        chain = step_up_chain(slug)
        chain_set = set(chain)
        branch_up = [(s, n) for s, n in rel["up"] if s not in chain_set]
        branch_down = [(s, n) for s, n in rel["down"] if s not in chain_set]
        if branch_up:
            subs.append(
                '<h3 class="detail-nav-subhead">そのほか上位として目指せる資格</h3>'
                '<ul class="detail-link-list">'
                + "".join(_detail_link_item(s, n) for s, n in branch_up)
                + "</ul>")
        if branch_down:
            subs.append(
                '<h3 class="detail-nav-subhead">そのほか前段階となる資格</h3>'
                '<ul class="detail-link-list">'
                + "".join(_detail_link_item(s, n) for s, n in branch_down)
                + "</ul>")
        if rel["exempt_to"] or rel["exempt_from"]:
            items = rel["exempt_to"] + rel["exempt_from"]
            subs.append(
                '<h3 class="detail-nav-subhead">試験の免除・受験資格の優遇</h3>'
                '<ul class="detail-link-list">'
                + "".join(_detail_link_item(s, n) for s, n in items)
                + "</ul>")
        if rel["combo"]:
            subs.append(
                '<h3 class="detail-nav-subhead detail-nav-subhead-title">あわせて取りたい資格</h3>'
                '<ul class="detail-link-list">'
                + "".join(_detail_link_item(s, n) for s, n in rel["combo"])
                + "</ul>")

    compare_row = ""
    if vs_pairs:
        links = "".join(
            f'<a href="../vs/{esc(ps)}.html">{esc(on)}との違い</a>'
            for ps, on in vs_pairs[:5])
        compare_row = (
            '<h3 class="detail-nav-subhead detail-nav-subhead-title">よく比較される資格</h3>'
            f'<div class="detail-compare-row">{links}</div>')
        subs.append(compare_row)

    block1 = ""
    if subs:
        note = ('<p class="detail-footnote">※免除・受験資格の要件は変更されることがあります。'
                '出願前に必ず各資格の公式情報でご確認ください。</p>' if rel else "")
        block1 = (
            '<div class="detail-nav-block">'
            + "".join(subs)
            + note
            + '</div>')

    more_grid = (
        '<h3 class="detail-nav-subhead">もっと探す</h3>'
        '<ul class="detail-link-grid">'
        + "".join(
            f'<li class="detail-link-item"><a href="{u}">{esc(t)}</a></li>'
            for u, t in rel_links)
        + "</ul>")

    # 同分野の関連資格はビルド時に静的生成（787KBのJSON fetchを排除し、クローラビリティとLCPを改善）
    related_peers = [(s, n) for s, n in CERTS_BY_CATEGORY.get(cat, []) if s != slug][:8]
    if related_peers:
        related_items = "".join(
            f'<li class="detail-link-item"><a href="{esc(s)}.html">{esc(n)}</a></li>'
            for s, n in related_peers)
    else:
        related_items = '<li class="detail-link-item muted">なし</li>'

    block2 = (
        '<div class="detail-nav-block">'
        '<h2 class="detail-nav-head">ほかの資格を見る・比較する</h2>'
        '<h3 class="detail-nav-subhead">同じ分野の他の資格</h3>'
        f'<ul class="detail-link-grid">{related_items}</ul>'
        + more_grid
        + '</div>')

    return f'<nav class="detail-nav" aria-label="関連する資格への導線">{block1}{block2}</nav>'


def materials_cell_html(slug):
    """おすすめ教材・講座（表セル用）。教材が無ければ空文字。"""
    mats = sorted(MATERIALS.get(slug) or [], key=_material_sort_key)
    if not mats:
        return ""
    items = []
    for m in mats:
        link = m["affiliate"] or m["url"]
        rel = "sponsored nofollow noopener" if m["affiliate"] else "nofollow noopener"
        if link:
            items.append(
                f'<li><a href="{esc(link)}" rel="{rel}" target="_blank">{esc(m["title"])}</a></li>')
        else:
            items.append(f'<li>{esc(m["title"])}</li>')
    return f'<ul class="materials">{"".join(items)}</ul>'


AMAZON_TAG = "ue083093-22"


def amazon_search_url(name):
    """資格名でAmazon（本カテゴリ）を検索する正規のアソシエイトリンクを返す。
    特定商品を捏造せず、実在の検索結果ページへ誘導する。括弧書きは除いて検索精度を上げる。"""
    kw = re.sub(r"[（(].*?[）)]", "", name).strip() or name
    q = quote(f"{kw} テキスト 問題集")
    return f"https://www.amazon.co.jp/s?k={q}&i=stripbooks&tag={AMAZON_TAG}"


def render_materials_block(slug, name):
    """資格詳細ページの「講座・教材」CTAセクション（広告開示つき）。
    編集部が個別選定した講座（高単価）・テキストがあればカード表示。
    無い資格でも、Amazon検索（実在の検索結果への正規アソシエイトリンク）で
    教材を探せる導線を出し、全資格ページに収益・利便の導線を確保する。"""
    mats = sorted(MATERIALS.get(slug) or [], key=_material_sort_key)
    banners = [m for m in mats if m["kind"] == "バナー"]
    courses = [m for m in mats if m["kind"] == "講座"]
    books = [m for m in mats if m["kind"] not in ("講座", "バナー")]
    search_url = amazon_search_url(name)
    _nm = re.sub(r"[（(].*?[）)]", "", name).strip() or name

    def card(m, kind_label, cta):
        link = m["affiliate"] or m["url"]
        if not link:
            return ""
        rel = "sponsored nofollow noopener" if m["affiliate"] else "nofollow noopener"
        mod = "course" if kind_label == "講座" else "book"
        prov = f'<span class="mat-prov">{esc(m["provider"])}</span>' if m.get("provider") else ""
        note = f'<p class="mat-note">{esc(m["note"])}</p>' if m.get("note") else ""
        pixel = ""
        pixel_url = AFFILIATE_TRACKING_PIXELS.get(link)
        if pixel_url:
            pixel = (f'<img src="{esc(pixel_url)}" width="1" height="1" '
                     f'style="border:none;" alt="">')
        return (f'<li class="mat-card mat-card--{mod}">'
                f'<div class="mat-head"><span class="mat-badge mat-badge--{mod}">{kind_label}</span>{prov}</div>'
                f'<a class="mat-title" href="{esc(link)}" rel="{rel}" target="_blank">{esc(m["title"])}</a>'
                f'{note}'
                f'<a class="mat-cta mat-cta--{mod}" href="{esc(link)}" rel="{rel}" '
                f'target="_blank">{cta}<span class="mat-ext" aria-hidden="true"> ↗</span></a>{pixel}</li>')

    def banner_card(m):
        link = m["affiliate"] or m["url"]
        info = AFFILIATE_BANNER_IMAGES.get(link)
        if not link or not info:
            return ""
        rel = "sponsored nofollow noopener" if m["affiliate"] else "nofollow noopener"
        alt = info.get("alt") or m.get("title") or ""
        pixel = ""
        pixel_url = AFFILIATE_TRACKING_PIXELS.get(link)
        if pixel_url:
            pixel = (f'<img src="{esc(pixel_url)}" width="1" height="1" '
                     f'style="border:none;" alt="">')
        w, h = int(info.get("width", 250)), int(info.get("height", 250))
        cover_slug = info.get("cover_slug")
        if cover_slug:
            visual = _affiliate_cover_banner_html(cover_slug, alt=alt, width=w, height=h)
        elif info.get("src"):
            visual = (f'<img src="{esc(info["src"])}" width="{w}" height="{h}" '
                      f'style="border:none;" alt="{esc(alt)}">')
        else:
            return ""
        return (f'<li class="mat-card mat-card--banner">'
                f'<a class="mat-banner" href="{esc(link)}" rel="{rel}" target="_blank">'
                f'{visual}</a>{pixel}</li>')

    cards = [banner_card(m) for m in banners]
    cards += [card(m, "講座", "講座の詳細を見る") for m in courses]
    cards += [card(m, "テキスト", "Amazonで見る") for m in books[:4]]
    cards = [c for c in cards if c]

    # 個別選定した教材が無い資格: Amazon検索の導線のみ（編集部おすすめとは明確に区別）
    if not cards:
        return (
            '<section class="detail-section detail-section--materials" aria-labelledby="mat-h">'
            '<h2 class="detail-section-title" id="mat-h">教材を探す</h2>'
            f'<p class="mat-lead">{esc(_nm)}の教材は編集部でまだ個別に選定していません。'
            'Amazonで市販のテキスト・問題集を探せます。</p>'
            f'<p class="mat-search"><a class="mat-cta mat-cta--book" href="{esc(search_url)}" '
            f'rel="sponsored nofollow noopener" target="_blank">Amazonで「{esc(_nm)}」の教材を探す'
            '<span class="mat-ext" aria-hidden="true"> ↗</span></a></p>'
            '<p class="mat-disclosure muted">※上記はAmazonアソシエイト（検索結果ページ）への'
            'リンクで、広告を含みます。特定の教材を推奨するものではありません。</p></section>')

    lead = ("独学が不安なら通信講座、まず1冊ならテキストから。編集部が選んだ定番を紹介します。"
            if courses else
            "編集部が選んだ定番テキストです。独学の一冊目の目安にどうぞ。")
    # フッター導線: この資格をAmazonでさらに探す＋他資格の講座一覧（内部リンク送客）
    more = ('<p class="mat-more">'
            f'<a class="mat-more-link" href="{esc(search_url)}" rel="sponsored nofollow noopener" '
            f'target="_blank">Amazonで「{esc(_nm)}」の教材をもっと探す ↗</a>'
            '<a class="mat-more-link" href="../courses.html">通信講座の一覧を見る →</a></p>')
    return ('<section class="detail-section detail-section--materials" aria-labelledby="mat-h">'
            '<h2 class="detail-section-title" id="mat-h">合格を目指す講座・教材</h2>'
            f'<p class="mat-lead">{lead}</p>'
            f'<ul class="mat-list">{"".join(cards)}</ul>'
            f'{more}'
            '<p class="mat-disclosure muted">※本セクションには広告（Amazonアソシエイト等の'
            'アフィリエイト）を含みます。価格・内容は各販売ページで最新をご確認ください。'
            '掲載は編集部の選定で、合格を保証するものではありません。</p></section>')


CTA_BAR_JS = (
    '<script>(function(){var b=document.getElementById("ctaBar");if(!b)return;'
    'try{if(sessionStorage.getItem("ctaBarClosed")){return;}}catch(e){}'
    'b.hidden=false;document.body.classList.add("has-cta-bar");'
    'var c=document.getElementById("ctaBarClose");if(c){c.addEventListener("click",'
    'function(){b.hidden=true;document.body.classList.remove("has-cta-bar");'
    'try{sessionStorage.setItem("ctaBarClosed","1");}catch(e){}});}})();</script>')


def _sticky_cta(row, name):
    """スマホ用の固定CTAバー（1件・開閉可）。優先度: 自社対策サイト＞講座＞教材＞Amazon検索。
    アフィリンク（講座・教材・検索）には rel=sponsored と PR 表示を付す。自社サイトは通常リンク。"""
    slug = row["slug"]
    ps = PARTNER_BY_CERT.get(slug)
    courses = courses_for_slug(slug)
    books = [m for m in (MATERIALS.get(slug) or [])
             if m["kind"] not in ("講座", "バナー") and (m["affiliate"] or m["url"])]
    if ps:
        p = ps[0]
        url, rel = p["url"], "noopener"
        label, text = "サイトを見る", re.sub(r"[（(].*?[）)]", "", p["name"]).strip()
    elif courses:
        m = courses[0]
        url, rel = (m["affiliate"] or m["url"]), "sponsored nofollow noopener"
        label, text = "通信講座を見る", "独学が不安なら通信講座"
    elif books:
        m = books[0]
        url, rel = (m["affiliate"] or m["url"]), "sponsored nofollow noopener"
        label, text = "おすすめ教材を見る", "まずは定番テキストから"
    else:
        url, rel = amazon_search_url(name), "sponsored nofollow noopener"
        label, text = "教材を探す", "Amazonで教材を探す"
    if not url:
        return ""
    pr = '<span class="cta-bar-pr">PR</span>' if "sponsored" in rel else ""
    return (
        '<div class="cta-bar" id="ctaBar" hidden><div class="cta-bar-inner">'
        f'<span class="cta-bar-text">{pr}<span class="cta-bar-name">{esc(text)}</span></span>'
        f'<a class="cta-bar-btn" href="{esc(url)}" rel="{rel}" target="_blank">'
        f'{esc(label)}<span aria-hidden="true"> ↗</span></a>'
        '<button type="button" class="cta-bar-close" id="ctaBarClose" '
        'aria-label="CTAを閉じる">×</button></div></div>' + CTA_BAR_JS)


def applicants_num(r):
    """受験者数の文字列から代表数（最初の「N人/N名」）を整数で。なければ None。"""
    ed = EXAM.get(r.get("slug", ""))
    if not ed or not ed.get("applicants"):
        return None
    m = re.search(r"([0-9][0-9,]*)\s*[人名]", ed["applicants"])
    return int(m.group(1).replace(",", "")) if m else None


def fmt_nums_in_text(s: str) -> str:
    """文字列内の4桁以上の整数に3桁カンマを付与（小数部・年数は除外）。"""
    if not s:
        return s

    def repl(m: re.Match[str]) -> str:
        n = m.group(0)
        if len(n) < 4:
            return n
        start, end = m.start(), m.end()
        if start > 0 and s[start - 1] == ".":
            return n
        if end < len(s) and s[end] == "年":
            return n
        return f"{int(n):,}"

    return re.sub(r"\d+", repl, s)


def ga4_head_snippet() -> str:
    mid = GA4_MEASUREMENT_ID
    return f"""<link rel="preconnect" href="https://www.googletagmanager.com">
<script async src="https://www.googletagmanager.com/gtag/js?id={mid}"></script>
<script>
window.dataLayer=window.dataLayer||[];
function gtag(){{dataLayer.push(arguments);}}
gtag('js',new Date());
gtag('config','{mid}');
</script>
"""


def adsense_head_snippet() -> str:
    """AdSense 広告スクリプトと確認用メタタグ。ADSENSE_PUB_ID 未設定なら空。"""
    if not ADSENSE_PUB_ID:
        return ""
    ca = ADSENSE_PUB_ID if ADSENSE_PUB_ID.startswith("ca-") else f"ca-{ADSENSE_PUB_ID}"
    return (f'<meta name="google-adsense-account" content="{ca}">\n'
            f'<script async src="https://pagead2.googlesyndication.com/pagead/js/'
            f'adsbygoogle.js?client={ca}" crossorigin="anonymous"></script>\n')


def page_shell(title: str, body: str, depth: int, noindex: bool = True,
               desc: str = "", path: str = "", jsonld=None, og_image: str = "") -> str:
    base = "../" * depth
    robots = ('<meta name="robots" content="noindex">\n' if noindex else "")
    desc = desc or SITE_DESC
    canon = BASE_URL + "/" + path
    og_img = og_image or (BASE_URL + "/assets/og.png")
    og = (f'<link rel="canonical" href="{esc(canon)}">\n'
          f'<meta property="og:type" content="website">\n'
          f'<meta property="og:site_name" content="{esc(SITE_NAME)}">\n'
          f'<meta property="og:title" content="{esc(title)}">\n'
          f'<meta property="og:description" content="{esc(desc)}">\n'
          f'<meta property="og:url" content="{esc(canon)}">\n'
          f'<meta property="og:locale" content="ja_JP">\n'
          f'<meta property="og:image" content="{esc(og_img)}">\n'
          f'<meta property="og:image:width" content="1200">\n'
          f'<meta property="og:image:height" content="630">\n'
          f'<meta name="twitter:card" content="summary_large_image">\n'
          f'<meta name="twitter:image" content="{esc(og_img)}">\n')
    ld = ""
    if jsonld:
        for obj in (jsonld if isinstance(jsonld, list) else [jsonld]):
            ld += f'<script type="application/ld+json">{json.dumps(obj, ensure_ascii=False)}</script>\n'
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#ffffff">
{ga4_head_snippet()}{adsense_head_snippet()}{robots}<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{og}<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="preload" as="style" href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;700;800&display=swap" onload="this.onload=null;this.rel='stylesheet'">
<noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;700;800&display=swap"></noscript>
<link rel="icon" href="{base}assets/favicon.ico" sizes="32x32">
<link rel="icon" href="{base}assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{base}assets/apple-touch-icon.png">
<link rel="stylesheet" href="{asset_url(base, 'assets/app.css')}">
{ld}</head>
<body>
<a class="skip-link" href="#main">本文へスキップ</a>
<header class="site-header" id="siteHeader">
  <div class="header-inner">
    <div class="header-brand"><a class="logo" href="{base}index.html" aria-label="{esc(SITE_NAME)}、トップへ"><span class="logo-mark" aria-hidden="true"><span class="logo-mark-line">資格</span><span class="logo-mark-line logo-mark-line--sub">マスター</span></span><span class="logo-stack"><span class="logo-text">{esc(SITE_NAME)}</span><span class="logo-sub">{esc(SITE_TAGLINE)}</span></span></a></div>
    <nav class="header-nav" aria-label="サイトメニュー">
      <a href="{base}index.html#fields">分野から探す</a><span class="header-nav-sep" aria-hidden="true">｜</span>
      <a href="{base}index.html#all-certs">資格一覧</a>
      <a href="{base}courses.html" class="header-nav-cta header-nav-cta--course">試験対策講座</a>
      <button type="button" class="header-nav-cta header-nav-cta--menu" data-toggle="partners" aria-controls="hPartners" aria-expanded="false">資格対策サイト<svg class="hn-caret" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></button>
    </nav>
    <div class="header-actions">
      <button type="button" class="header-icon-btn" data-toggle="search" aria-label="資格名で検索" aria-controls="hSearch" aria-expanded="false"><svg class="ico-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/></svg></button>
      <button type="button" class="header-icon-btn" data-toggle="menu" aria-label="メニューを開く" aria-controls="hMenu" aria-expanded="false"><svg class="ico-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
    </div>
  </div>
  <div class="header-search-panel" id="hSearch" hidden>
    <form class="header-search-form" role="search" action="{base}index.html" method="get">
      <input type="search" name="q" placeholder="資格名で検索（例: 簿記、宅建、ITパスポート）" aria-label="資格名で検索">
      <button type="submit">検索</button>
    </form>
  </div>
  <nav class="header-partners-panel" id="hPartners" aria-label="資格対策サイト" hidden>
    <div class="hp-inner">
      <p class="hp-lead">当サイト運営者が制作している資格別の学習・対策サイト（別タブで開きます）</p>
      <ul class="pm-list">{partner_menu_html()}</ul>
    </div>
  </nav>
  <nav class="header-menu-panel" id="hMenu" aria-label="サイトメニュー" hidden>
    <div class="hm-inner">
      <div class="hm-group"><p class="hm-h">資格を探す</p>
        <a href="{base}index.html#fields">分野から探す</a>
        <a href="{base}index.html#all-certs">資格一覧</a>
        <a href="{base}shoku/index.html">職種から探す</a>
        <a href="{base}index.html#compare">よく比較される資格</a>
      </div>
      <div class="hm-group"><p class="hm-h">調べる・学ぶ</p>
        <a href="{base}feature/index.html">特集・ランキング</a>
        <a href="{base}articles/index.html">記事・コラム</a>
        <a href="{base}toukei.html">資格データ統計</a>
        <a href="{base}calendar.html">試験月カレンダー</a>
        <a href="{base}courses.html">試験対策講座</a>
      </div>
      <details class="hm-partners"><summary>資格対策サイト<span class="hm-count">{len(PARTNER_SITES)}</span></summary>
        <ul class="pm-list">{partner_menu_html()}</ul>
      </details>
    </div>
  </nav>
</header>
<main class="container" id="main">
{body}
</main>
<div id="cmpbar" class="cmpbar" data-base="{base}" aria-live="polite"></div>
<script src="{asset_url(base, 'assets/compare-bar.js')}"></script>
<footer class="site-footer">
  <div class="site-footer-inner">
    <div class="footer-recent" id="recentBlock" data-base="{base}" hidden>
      <span class="footer-recent-label">最近見た資格</span>
      <ul class="footer-recent-list" id="recentGrid"></ul>
    </div>
    <div class="footer-bar">
      <p class="site-footer-brand">{esc(SITE_NAME)}</p>
      <nav class="footer-links" aria-label="運営情報">
        <a href="{base}about.html">サイトについて</a>
        <a href="{base}privacy.html">プライバシーポリシー</a>
        <a href="{base}contact.html">お問い合わせ</a>
      </nav>
    </div>
    <p class="site-footer-copy">© {esc(SITE_NAME)}　一覧データ出典: 厚生労働省 ハローワーク「免許・資格コード一覧」ほか</p>
  </div>
</footer>
<script>(function(){{var h=document.getElementById('siteHeader');if(!h)return;var P={{search:'hSearch',menu:'hMenu',partners:'hPartners'}};function close(){{Object.keys(P).forEach(function(k){{h.classList.remove('site-header--'+k+'-open');}});h.querySelectorAll('[data-toggle]').forEach(function(b){{b.setAttribute('aria-expanded','false');}});}}h.querySelectorAll('[data-toggle]').forEach(function(b){{b.addEventListener('click',function(){{var k=b.getAttribute('data-toggle');var cls='site-header--'+k+'-open';var open=h.classList.contains(cls);close();if(!open){{h.classList.add(cls);b.setAttribute('aria-expanded','true');var p=document.getElementById(P[k]);if(p){{p.hidden=false;var inp=p.querySelector('input');if(inp)setTimeout(function(){{inp.focus();}},30);}}}}}});}});document.addEventListener('keydown',function(e){{if(e.key==='Escape')close();}});document.addEventListener('click',function(e){{if(!h.contains(e.target))close();}});}})();</script>
<script>(function(){{function init(el){{if(el.dataset.hs)return;el.dataset.hs='1';var w=document.createElement('div');w.className='hscroll';el.parentNode.insertBefore(w,el);w.appendChild(el);var f=document.createElement('span');f.className='hscroll-fade';f.setAttribute('aria-hidden','true');w.appendChild(f);function u(){{var m=el.scrollWidth-el.clientWidth;w.classList.toggle('can-right',m>2&&el.scrollLeft<m-2);}}el.addEventListener('scroll',u,{{passive:true}});window.addEventListener('resize',u);if(window.ResizeObserver){{new ResizeObserver(u).observe(el);}}u();}}function run(){{document.querySelectorAll('.all-certs-table-wrap,.cmp-wrap').forEach(init);}}if(document.readyState!=='loading')run();else document.addEventListener('DOMContentLoaded',run);}})();</script>
<script>(function(){{try{{var blk=document.getElementById('recentBlock'),grid=document.getElementById('recentGrid');if(!blk||!grid)return;var a=JSON.parse(localStorage.getItem('recent')||'[]');if(!a.length)return;var base=blk.getAttribute('data-base')||'';var cur=(location.pathname.match(/\\/c\\/([^\\/]+)\\.html/)||[])[1]||'';function esc(s){{return (s||'').replace(/[&<>"]/g,function(c){{return {{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c];}});}}var items=a.filter(function(x){{return x.s!==cur;}}).slice(0,8);if(!items.length)return;grid.innerHTML=items.map(function(x){{return '<li><a href="'+base+'c/'+esc(x.s)+'.html">'+esc(x.n)+'</a></li>';}}).join('');blk.hidden=false;}}catch(e){{}}}})();</script>
</body>
</html>
"""


# 分野（大分類）ごとの基調カラー（HSL の色相）。分野アイコン＋分野名の
# 自前カバー画像に使う。外部依存なし・高速・必ず分野に関連した見た目になる。
MAJOR_HUE = {
    "IT・情報処理": 215, "法律・法務・知財": 262, "会計・金融・経営": 158,
    "不動産": 24, "建築・設備": 204, "設備・プラント・機械運転": 197,
    "土木・測量・建設": 36, "電気・通信": 188, "機械・電気・ものづくり": 224,
    "食品・調理・栄養": 12, "医療・看護・薬": 176, "福祉・介護・心理": 334,
    "教育・保育・学術": 44, "語学・コミュニケーション": 248,
    "デザイン・美術・文化": 300, "美容・サービス・スポーツ": 322,
    "商業・販売・事務": 234, "安全・環境・危険物": 28,
    "運輸・運転・航空": 210, "農林水産・動物": 122, "海外資格": 268,
}

# 個別に写真を指定したい資格の上書き（任意）。無料素材や自前ホスティングを想定。
# 例: "c-1538": {"url": "assets/certs/it-passport.jpg"}
# affiliate を付けると見出し横画像がアフィリンク（計測ピクセル付き）になる。
CERT_IMAGES = {
    "c-3207": {
        "url": "https://www.afi-b.com/upload_image/7404-1488711346-3.jpg",
        "affiliate": "https://t.afi-b.com/visit.php?a=y7404W-T288086j&p=b984781I",
        "alt": "宅建",
        "width": 250,
        "height": 250,
    },
}


def _hsl(h, s, l):
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"


def _rel_lum(h, s, l):
    """相対輝度（WCAG）。白文字の読みやすさ判定に使う。"""
    def f(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    r, g, b = f(r), f(g), f(b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _readable_l(h, s, l_start, max_lum=0.16):
    """白文字のコントラストが確保できるよう、輝度が上限を超えない明度まで下げる。"""
    l = l_start
    while l > 0.14 and _rel_lum(h, s, l) > max_lum:
        l -= 0.01
    return round(l, 3)


def _cover_deco(seed):
    """シード由来の抽象パターン（重なる円）。資格ごとに違う模様になる。"""
    shapes = []
    for i in range(4):
        s = seed >> (i * 8)
        cx = 8 + (s % 264)
        cy = 6 + ((s // 17) % 176)
        r = 26 + ((s // 131) % 62)
        op = 0.06 + ((s // 7) % 6) * 0.014
        if (s // 3) % 3 == 0:               # 一部はリング（線）にして変化を出す
            shapes.append(
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
                f'stroke="#fff" stroke-width="2" opacity="{op:.2f}"/>')
        else:
            shapes.append(
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#fff" '
                f'opacity="{op:.2f}"/>')
    return "".join(shapes)


def _cover_name_size(name):
    """資格名の文字数に応じてカバー内フォントサイズ(px)を決める。"""
    n = len(name)
    if n <= 6:
        return 25
    if n <= 9:
        return 22
    if n <= 13:
        return 18
    if n <= 18:
        return 16
    if n <= 26:
        return 14
    return 12


def _cert_cover_html(row, name):
    """資格名を主役にした自前カバー画像。色は分野で統一、名前で資格ごとに識別。"""
    major = row["major_category"]
    base = MAJOR_HUE.get(major, 214)
    # 色・グラデーションは分野で統一（同じ分野は同じ配色）。
    # 明るい色相でも白文字が読めるよう、輝度上限まで明度を自動で下げる。
    l1 = _readable_l(base, 0.54, 0.45, max_lum=0.16)
    c1 = _hsl(base, 0.54, l1)
    c2 = _hsl(base + 22, 0.62, max(0.16, l1 - 0.14))
    # 模様だけ資格ごとのシードで少し変えて単調さを避ける
    seed = int(hashlib.md5(row["slug"].encode("utf-8")).hexdigest()[:12], 16)
    icon = FIELD_ICONS.get(major, "")
    fs = _cover_name_size(name)
    style = f"background:linear-gradient(130deg,{c1},{c2})"
    return (
        f'<figure class="detail-intro-media">'
        f'<div class="cert-cover" style="{style}" role="img" '
        f'aria-label="{esc(name)}">'
        f'<svg class="cert-cover-deco" viewBox="0 0 280 188" '
        f'preserveAspectRatio="xMidYMid slice" aria-hidden="true">'
        f'{_cover_deco(seed)}</svg>'
        f'<span class="cert-cover-inner">'
        f'<span class="cert-cover-icon">{icon}</span>'
        f'<span class="cert-cover-name" style="font-size:{fs}px">'
        f'{esc(name)}</span>'
        f'<span class="cert-cover-label">{esc(major)}</span>'
        f'</span></div></figure>')


_ROW_BY_SLUG_CACHE = None


def _row_by_slug(slug):
    global _ROW_BY_SLUG_CACHE
    if _ROW_BY_SLUG_CACHE is None:
        _ROW_BY_SLUG_CACHE = {r["slug"]: r for r in load_rows()}
    return _ROW_BY_SLUG_CACHE.get(slug)


def _affiliate_cover_banner_html(slug, *, alt="", width=250, height=250):
    """アフィバナー用の正方形資格カバー（詳細ページと同じ配色・アイコン）。"""
    row = _row_by_slug(slug)
    if not row:
        return ""
    name = (row.get("name") or alt or slug).strip()
    major = row.get("major_category") or ""
    base = MAJOR_HUE.get(major, 214)
    l1 = _readable_l(base, 0.54, 0.45, max_lum=0.16)
    c1 = _hsl(base, 0.54, l1)
    c2 = _hsl(base + 22, 0.62, max(0.16, l1 - 0.14))
    seed = int(hashlib.md5(slug.encode("utf-8")).hexdigest()[:12], 16)
    icon = FIELD_ICONS.get(major, "")
    fs = _cover_name_size(name)
    style = (f"background:linear-gradient(130deg,{c1},{c2});"
             f"width:{width}px;height:{height}px;min-height:{height}px")
    return (
        f'<span class="cert-cover cert-cover--banner" style="{style}" role="img" '
        f'aria-label="{esc(alt or name)}">'
        f'<svg class="cert-cover-deco" viewBox="0 0 {width} {height}" '
        f'preserveAspectRatio="xMidYMid slice" aria-hidden="true">'
        f'{_cover_deco(seed)}</svg>'
        f'<span class="cert-cover-inner">'
        f'<span class="cert-cover-icon">{icon}</span>'
        f'<span class="cert-cover-name" style="font-size:{fs}px">'
        f'{esc(name)}</span>'
        f'<span class="cert-cover-label">{esc(major)}</span>'
        f'</span></span>')


def detail_media_html(row, name):
    """詳細ページ見出し横のイメージ。手動写真指定があればそれを、無ければ自前カバー。"""
    img = CERT_IMAGES.get(row["slug"])
    if not img:
        return _cert_cover_html(row, name)
    w = int(img.get("width") or 280)
    h = int(img.get("height") or 188)
    alt = img.get("alt") or f"{name}のイメージ写真"
    aff = (img.get("affiliate") or "").strip()
    if aff:
        rel = "sponsored nofollow noopener"
        pixel = ""
        pixel_url = AFFILIATE_TRACKING_PIXELS.get(aff)
        if pixel_url:
            pixel = (f'<img class="aff-pixel" src="{esc(pixel_url)}" '
                     f'width="1" height="1" alt="">')
        return (
            f'<figure class="detail-intro-media detail-intro-media--affiliate">'
            f'<a class="detail-intro-aff" href="{esc(aff)}" rel="{rel}" target="_blank">'
            f'<img class="detail-intro-aff-img" src="{esc(img["url"])}" alt="{esc(alt)}" '
            f'loading="lazy" decoding="async" width="250" height="250">'
            f'{pixel}</a><figcaption class="detail-intro-pr">PR</figcaption></figure>')
    credit = ""
    if img.get("credit_name"):
        credit = (
            f'<figcaption class="detail-intro-credit">Photo: '
            f'<a href="{esc(img["credit_url"])}" rel="nofollow noopener" '
            f'target="_blank">{esc(img["credit_name"])}</a> / '
            f'{esc(img.get("source", "Unsplash"))}</figcaption>')
    onerr = "this.closest('.detail-intro-media').style.display='none'"
    return (
        f'<figure class="detail-intro-media">'
        f'<img src="{esc(img["url"])}" alt="{esc(alt)}" '
        f'loading="lazy" decoding="async" width="{w}" height="{h}" '
        f'onerror="{onerr}">'
        f'{credit}</figure>')


def _short_frequency(freq):
    """要点のまとめに出す「試験の時期」。長い記載は最初の区切りまでを使い「ほか」を付ける。"""
    f = (freq or "").strip()
    if not f:
        return ""
    if len(f) <= 22:
        return f
    head = re.split(r"[/／、。]", f, maxsplit=1)[0].strip()
    if head and len(head) <= 20 and re.search(r"\d|随時|通年", head):
        return head + "ほか"
    return ""


# 詳細ページのページ内目次（見出しの id → 目次での短い名前）
_DETAIL_TOC = {
    "ds-h": "資格情報", "mat-h": "講座・教材", "radar-h": "この資格の特性",
    "diff-h": "資格あり／なし", "pd-h": "対策サイト", "guide-h": "受験・活用ガイド",
    "faq-h": "よくある質問",
}


def _detail_toc_html(body):
    found = []
    for m in re.finditer(r'<h2 class="detail-section-title" id="([a-z]+-h)"', body):
        sid = m.group(1)
        if sid in _DETAIL_TOC and sid not in found:
            found.append(sid)
    if len(found) < 3:
        return ""
    lis = "".join(f'<li><a href="#{sid}">{_DETAIL_TOC[sid]}</a></li>' for sid in found)
    return ('<nav class="detail-toc" aria-label="このページの目次">'
            f'<span class="detail-toc-label">目次</span><ul>{lis}</ul></nav>')


def build_detail(row, popular_slugs=None) -> str:
    name = row["name"]
    label, cls = TYPE_BADGE.get(row["type"], ("区分要確認", "badge-unknown"))
    major = row["major_category"]
    cat = row["category"]

    def field(v, fallback="公式情報で確認"):
        return esc(fmt_nums_in_text(v)) if v else f'<span class="muted">{fallback}</span>'

    prov = PROVISIONAL.get(row["slug"], {})

    def prov_field(official_val, key, fallback="公式情報で確認"):
        """公式値があればそれを、無ければ暫定値を『暫定』明示で、それも無ければ促し文。"""
        if official_val:
            return esc(fmt_nums_in_text(official_val))
        pv = prov.get(key, "")
        if pv:
            src = prov.get("source", "")
            note = ('（暫定・非公式の参考値。'
                    + (f'出典: {esc(src)}。' if src else '')
                    + '公式の一次情報で確認でき次第、正式値に差し替えます）')
            return (f'{esc(fmt_nums_in_text(pv))} <span class="prov-tag">暫定</span>'
                    f' <span class="note-muted prov-note">{note}</span>')
        return f'<span class="muted">{fallback}</span>'

    official = ""
    if row["official_url"]:
        u = esc(row["official_url"])
        official = f'<a href="{u}" rel="nofollow noopener" target="_blank">公式サイト</a>'
    else:
        official = '<span class="muted">未登録（一次情報で確認予定）</span>'

    spec_basic = [
        ("資格区分", f'<span class="badge {cls}">{esc(label)}</span>'
                    + type_reason_note(row["type"], label, row["type_reason"])),
        ("分野（大分類）", esc(major)),
        ("カテゴリ", esc(cat)),
        ("実施団体", field(row["authority"])),
        ("公式サイト", official),
        ("ハローワークコード", esc(row["hellowork_code"])),
    ]
    spec_exam = [
        ("受験資格", field(row["eligibility"])),
        ("試験形式", field(row["exam_format"])),
        ("受験料", field(row["fee"])),
        ("合格率", prov_field(pass_rate_display(row["pass_rate"]) or row["pass_rate"], "pass_rate")
                   + _pass_rate_basis(row["pass_rate"])),
        ("実施頻度", field(row["frequency"])),
    ]
    ed = EXAM.get(row["slug"], {})
    if ed.get("applicants"):
        spec_exam.append(("受験者数", esc(fmt_nums_in_text(ed["applicants"]))))
    elif prov.get("applicants"):
        spec_exam.append(("受験者数", prov_field("", "applicants")))
    diff = difficulty(row)
    if diff:
        spec_exam.append(("難易度の目安",
                          _diff_badge_html(row)
                          + f' <span class="note-muted">（公表合格率 {esc(pass_rate_display(row["pass_rate"]))} に基づく簡易目安）</span>'))
    dr = DIFFICULTY_RANK.get(row["slug"])
    if dr:
        rank_parts = []
        if dr.get("hensa"):
            rank_parts.append(f'難易度偏差値 {dr["hensa"]}')
        rank_parts.append(f'掲載資格中 上位{dr["pct"]}%')
        if dr.get("fpct"):
            rank_parts.append(f'{dr["fname"]}分野内 上位{dr["fpct"]}%')
        conf_note = {"高": "高（主要指標2つ以上で算出）",
                     "中": "中（単一指標ベースの参考値）"}.get(dr["conf"], dr["conf"])
        meta = (f'信頼度: {conf_note}／スコア算出{dr["total"]}件中{dr["rank"]}位相当。'
                f'{"・".join(dr["srcs"])}から算出した編集部の総合スコアで、'
                f'難易度の絶対指標ではありません。')
        spec_exam.append(("総合難易度（目安）",
                          esc(" / ".join(rank_parts))
                          + f'<div class="note-muted">{esc(meta)}</div>'))
    if ed.get("exam_subjects"):
        spec_exam.append(("試験科目・出題範囲", esc(ed["exam_subjects"])))
    st = STUDY.get(row["slug"], {})
    if st.get("study_hours"):
        spec_exam.append(("学習時間の目安",
                          esc(fmt_nums_in_text(st["study_hours"]))
                          + ' <span class="note-muted">（編集部調べの目安。個人差があり、公式の数値ではありません）</span>'))

    spec_use = []
    inds = industry_tags(row)
    if inds:
        chips = "".join(
            f'<a class="tag-chip tag-ind" href="../index.html?industry={quote(t)}#all-certs"'
            f' title="「{esc(t)}」で活かせる資格を探す">{esc(t)}</a>' for t in inds)
        spec_use.append(("活かせる業界", chips))
    tags = cert_tags(row)
    if tags:
        chips = "".join(
            f'<a class="tag-chip" href="../index.html?tag={quote(t)}#all-certs"'
            f' title="「{esc(t)}」の資格を探す">{esc(t)}</a>' for t in tags)
        spec_use.append(("特徴・目的タグ", chips))
    src = row.get("source_checked_at", "")

    # この資格のポイント
    pts = []
    if is_noreq(row):
        pts.append("受験資格の制限がなく、誰でも受験できます")
    if is_cbt(row):
        pts.append("CBT・ネット試験に対応し、比較的受けやすい試験です")
    _d = difficulty(row)
    if _d:
        pts.append(f"難易度の目安は「{_d[0]}」です（公表合格率に基づく簡易目安）")
    _tg = cert_tags(row)
    _tagmsg = [("就職・転職", "就職・転職でアピールしやすい資格です"),
               ("独立・開業", "独立・開業につながる資格です"),
               ("在宅ワーク", "在宅・リモートワークに活かせます"),
               ("手に職", "手に職をつけられる実務的な資格です"),
               ("未経験からIT", "未経験からITを目指す入口になります"),
               ("定年後・シニア", "定年後・シニアの活動にも役立ちます")]
    for _k, _m in _tagmsg:
        if _k in _tg:
            pts.append(_m)
    _inds = industry_tags(row)
    if _inds:
        pts.append(f"主に{'・'.join(_inds[:2])}の分野で活かせます")
    pts = pts[:5]
    if pts:
        _lis = "".join(f"<li>{esc(p)}</li>" for p in pts)
        spec_use.append(("この資格のポイント",
                         f'<ul class="spec-list">{_lis}</ul>'))

    # 活かせる仕事・キャリア
    cur = CAREERS.get(row["slug"])
    if cur:
        items = []
        for tok in cur["careers"].split("、"):
            tok = tok.strip()
            if not tok:
                continue
            nm, note = occlib.split_name_note(tok)
            nm = occlib.canonical(nm)
            note_html = f'<span class="muted">（{esc(note)}）</span>' if note else ""
            oid = OCC_ID_BY_NAME.get(nm)
            if oid:
                items.append(f'<li><a href="../shoku/{oid}.html">{esc(nm)}</a>{note_html}</li>')
            else:
                items.append(f'<li>{esc(nm)}{note_html}</li>')
        careers_cell = f'<ul class="spec-list careers">{"".join(items)}</ul>'
        if cur["source"]:
            careers_cell += (f'<p class="muted careers-src">出典: '
                             f'<a href="{esc(cur["source"])}" rel="nofollow noopener" target="_blank">'
                             f'公式・job tag 等</a>（職種名から各職種ページへ：'
                             f'その職種に活かせる資格を逆引きできます）</p>')
    else:
        careers_cell = (f'<p class="muted">{esc(name)}（{esc(major)}分野）を要件・推奨とする'
                        '職業は個別に精査中です。関連する職業は、厚生労働省の職業情報提供'
                        'サイト（job tag）で資格名から検索できます。</p>')
    careers_cell += (f'<p class="jobtag"><a href="{JOBTAG_URL}" rel="nofollow noopener" '
                     f'target="_blank">厚生労働省 job tag で関連職業を調べる ↗</a></p>')
    spec_use.append(("活かせる仕事・キャリア", careers_cell))

    spec_ref = []
    # おすすめ教材・講座は独立CTAセクション（render_materials_block）に集約したため、
    # 参考テーブルには重複掲載しない。

    jd = jp_date(src)
    if row["official_url"]:
        u = esc(row["official_url"])
        official_src = f'<a href="{u}" rel="nofollow noopener" target="_blank">公式サイト</a>'
        if row["authority"]:
            official_src += f'（{esc(row["authority"])}）'
    elif row["authority"]:
        official_src = esc(row["authority"])
    else:
        official_src = "各資格の公式情報"
    if jd:
        spec_ref.append(("最終確認日", esc(jd)))
    elif src:
        spec_ref.append(("最終確認日", esc(src)))
    spec_ref.append(("情報源", official_src))
    if row["official_url"]:
        u = esc(row["official_url"])
        spec_ref.append(("最新情報の確認",
                         f'<a href="{u}" rel="nofollow noopener" target="_blank">'
                         f'公式サイトで最新情報を確認 ↗</a>'))
    spec_ref.append(("データの注記",
                     '<p class="detail-source-note">受験料・受験資格・試験形式・合格率・実施団体は公式の一次情報に基づきます。'
                     '学習時間・難易度・総合スコアは編集部による目安で、公式の数値ではありません。'
                     '制度・金額・日程は改定されることがあるため、出願前に必ず公式サイトでご確認ください。</p>'))

    spec_html = spec_sections_html([
        ("試験・学習", "spec-exam", spec_exam),
        ("基本情報", "spec-basic", spec_basic),
        ("活かし方", "spec-use", spec_use),
        ("参考・出典", "spec-ref", spec_ref),
    ], row.get("official_url") or "")

    # ユニーク本文（概要）— 手書きの独自解説があれば優先、なければテンプレート生成
    hand_desc = DESC.get(row["slug"], "")
    if hand_desc:
        lead = esc(hand_desc)
    else:
        lead = f"{esc(name)}は、{esc(major)}分野の{esc(label)}です。"
        if row["authority"]:
            lead += f"実施団体は{esc(row['authority'])}。"
        lead += "このページでは受験料・試験形式・受験資格・合格率・実施頻度・公式サイトをまとめています。"
    fact = []
    if row["fee"]:
        fact.append(f"受験料は{esc(fmt_nums_in_text(row['fee']))}")
    if row["pass_rate"]:
        fact.append(f"合格率は{esc(pass_rate_display(row['pass_rate']))}")
    if row["exam_format"]:
        fact.append(f"試験形式は{esc(row['exam_format'])}")
    if row["frequency"]:
        fact.append(f"実施頻度は{esc(row['frequency'])}")
    fact_p = (f"<p>{name}の概要: " + "、".join(fact)
              + "。最新の金額・日程・合格率は公式サイトで必ずご確認ください。</p>") if fact else ""

    # 関連内部リンク
    bslug = MAJOR_SLUGS.get(major, "other")
    rel = [(f"../bunya/{bslug}.html", f"{major}の資格一覧")]
    # 総称ハブ（級・種目に分断された検定の集約ページ）への逆リンク
    if row["slug"] in SERIES_OF:
        _ss, _st = SERIES_OF[row["slug"]]
        rel.append((f"../series/{_ss}.html", _st))
    tslug = {"国家": "national", "公的": "public"}.get(row["type"])
    if tslug:
        rel.append((f"../feature/{tslug}.html", f"{label}の一覧"))
    if is_noreq(row):
        rel.append(("../feature/no-requirement.html", "受験資格なしで受けられる資格"))
    if is_cbt(row):
        rel.append(("../feature/cbt.html", "在宅・CBTで受けられる資格"))
    # 意図ハブへの相互リンク（属するガイドのみ）
    s = row["slug"]
    if s in HUB_INDEPENDENCE_SET:
        rel.append(("../feature/independence.html", "独立・開業を目指せる資格"))
    if s in HUB_JOB_SET:
        rel.append(("../feature/job-hunting.html", "就職・転職に役立つ資格"))
    if s in HUB_REMOTE_SET:
        rel.append(("../feature/remote-work.html", "在宅・リモートワークに活かせる資格"))
    if s in HUB_TRADE_SET:
        rel.append(("../feature/skilled-trade.html", "手に職をつけられる資格"))
    if s in HUB_IT_BEGINNER_SET:
        rel.append(("../feature/it-beginner.html", "未経験からITエンジニアを目指す資格"))
    if s in HUB_SENIOR_SET:
        rel.append(("../feature/senior.html", "定年後・シニアに役立つ資格"))
    if is_working_adult(row):
        rel.append(("../feature/working-adults.html", "働きながら取りやすい資格"))
    # 比較ペアは下の「よく比較される資格」で扱うため、ここでは一覧・特集への導線のみ
    rel += [("../feature/cheap.html", "受験料が安い資格ランキング"),
            ("../feature/high-pass.html", "合格率が高い資格")]

    vs_pairs = []
    for ps, other in COMPARE_INDEX.get(row["slug"], []):
        if other in INDEXABLE_SLUGS:
            on = _rel_name(other)
            vs_pairs.append((ps, on))

    # FAQ 構造化データ（表示は表に統合、JSON-LD のみ出力）
    qa = []
    if row["fee"]:
        qa.append((f"{name}の受験料はいくらですか？", fmt_nums_in_text(row["fee"])))
    if row["eligibility"]:
        qa.append((f"{name}に受験資格はありますか？", row["eligibility"]))
    if row["exam_format"]:
        qa.append((f"{name}の試験はどのような形式ですか？", row["exam_format"]))
    if row["pass_rate"]:
        qa.append((f"{name}の合格率はどのくらいですか？", pass_rate_display(row["pass_rate"])))
    if ed.get("exam_subjects"):
        qa.append((f"{name}の試験科目・出題範囲は？", ed["exam_subjects"]))
    if ed.get("applicants"):
        qa.append((f"{name}の受験者数はどのくらいですか？", fmt_nums_in_text(ed["applicants"])))
    if row["frequency"]:
        qa.append((f"{name}はいつ実施されますか？", row["frequency"]))
    if row["authority"]:
        qa.append((f"{name}の実施団体はどこですか？", row["authority"]))
    # 派生Q&A（保有データに基づく事実回答。ロングテール検索を狙う）
    _sth = (STUDY.get(row["slug"], {}) or {}).get("study_hours", "")
    if is_noreq(row):
        qa.append((f"{name}は誰でも受験できますか？",
                   "受験資格の制限はなく、誰でも受験できます。"))
    if is_cbt(row):
        qa.append((f"{name}は在宅・CBTで受けられますか？",
                   "CBT（テストセンターやネット試験）方式に対応しています。会場や日程は公式サイトでご確認ください。"))
    if _sth:
        qa.append((f"{name}の合格に必要な学習時間の目安は？",
                   f"編集部調べでは{_sth}が目安です（個人差があり、公式の数値ではありません）。"))
    _dq = difficulty(row)
    if _dq and row["pass_rate"]:
        qa.append((f"{name}の難易度はどのくらいですか？",
                   f"公表合格率（{pass_rate_display(row['pass_rate'])}）に基づく簡易的な目安では「{_dq[0]}」です。"
                   "合格率は受験者層により変わるため、難易度の絶対指標ではありません。"))
    faq = ({"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q,
                            "acceptedAnswer": {"@type": "Answer", "text": a}}
                           for q, a in qa]} if qa else None)
    # 可視FAQ（読者の可読性＋FAQリッチリザルト適格化：JSON-LDと同内容をHTMLでも表示）
    if qa:
        faq_items = "".join(
            f'<details class="faq-item"><summary>{esc(q)}</summary>'
            f'<div class="faq-a">{esc(fmt_nums_in_text(a))}</div></details>'
            for q, a in qa)
        faq_html = (f'<section class="detail-section detail-section--faq detail-section--alt" aria-labelledby="faq-h">'
                    f'<h2 class="detail-section-title" id="faq-h">{esc(name)}のよくある質問</h2>'
                    f'<div class="faq-list">{faq_items}</div></section>')
    else:
        faq_html = ""

    # 編集ガイダンス（主要資格のみ・手書き）。各資格固有の踏み込んだ解説。
    # プロース欄は改行で段落分割できる。steps は「|」区切りの番号リスト。
    _g = GUIDES.get(row["slug"])
    if _g:
        def _guide_paras(text):
            return "".join(f"<p>{esc(p.strip())}</p>"
                           for p in text.split("\n") if p.strip())
        _blocks = []
        _guide_order = (
            ("suited", f"{name}はこんな人に向いている"),
            ("difficulty", "難易度と学習のリアル"),
            ("study", "学習の進め方・勉強法"),
            ("__steps__", "学習ステップの目安"),
            ("pitfalls", "つまずきやすいポイント"),
            ("career", "取得後の活かし方・キャリア"),
        )
        for key, head in _guide_order:
            if key == "__steps__":
                if _g.get("steps"):
                    _steps = [s.strip() for s in _g["steps"].split("|") if s.strip()]
                    if _steps:
                        _li = "".join(f"<li>{esc(s)}</li>" for s in _steps)
                        _blocks.append(
                            '<div class="guide-block">'
                            '<h3 class="guide-h">学習ステップの目安</h3>'
                            f'<ol class="guide-steps">{_li}</ol></div>')
                continue
            if _g.get(key):
                _blocks.append(
                    f'<div class="guide-block">'
                    f'<h3 class="guide-h">{esc(head)}</h3>'
                    f'{_guide_paras(_g[key])}</div>')
        guide_html = (f'<section class="detail-section detail-section--guide detail-section--alt" aria-labelledby="guide-h">'
                      f'<h2 class="detail-section-title" id="guide-h">{esc(name)}の受験・活用ガイド</h2>'
                      f'<div class="guide-body">{"".join(_blocks)}</div>'
                      f'<p class="detail-footnote">※学習の進め方や向き・不向きは一般的な傾向の解説です。'
                      f'最新の制度・出題内容は公式サイトでご確認ください。</p></section>')
    else:
        guide_html = ""

    detail_nav = detail_nav_html(row["slug"], cat, rel, vs_pairs)

    # 「最近見た資格」記録（localStorage）
    _rn = esc(_rel_name(row["slug"]))
    recent_js = ("<script>(function(){try{var k='recent',a=JSON.parse(localStorage.getItem(k)||'[]');"
                 f"a=a.filter(function(x){{return x.s!=='{esc(row['slug'])}';}});"
                 f"a.unshift({{s:'{esc(row['slug'])}',n:'{_rn}'}});a=a.slice(0,8);"
                 "localStorage.setItem(k,JSON.stringify(a));}catch(e){}})();</script>")
    partner_detail = partner_detail_html(row["slug"])
    _rm_chain = step_up_chain(row["slug"])
    _roadmap_track = roadmap_html(row["slug"], _rm_chain)
    if _roadmap_track:
        _roadmap_block = (
            '<section class="detail-section detail-section--roadmap">'
            '<h2 class="detail-section-title">取得ロードマップ</h2>'
            f'<div class="roadmap">{_roadmap_track}</div></section>')
    else:
        _roadmap_block = ""
    # 廃止・名称変更・補足の沿革注記（一次情報で確認済み）。薄い seed ページに
    # 正確な案内（後継資格への内部リンク・出典）を表示し、誤誘導を防ぐ。
    notice = ""
    tri = TRIAGE.get(row["slug"])
    if tri:
        succ = ""
        ss = tri.get("successor_slug")
        if ss and ss in NAME_BY_SLUG:
            succ = (f' 後継・関連資格: <a href="../c/{esc(ss)}.html">'
                    f'{esc(NAME_BY_SLUG[ss])}</a>。')
        src = ""
        if tri.get("source"):
            src = (f' <a href="{esc(tri["source"])}" rel="nofollow noopener" '
                   f'target="_blank">出典</a>')
        notice = (f'<div class="notice-defunct"><strong>【{esc(tri.get("kind") or "注記")}】'
                  f'</strong>{esc(tri["note"])}{succ}{src}</div>')
    # 主要数値のファクトカード（h1直下）: 短い値のみタイル化し、詳細はスペック表に委ねる
    fact_tiles = []
    _fee = fmt_nums_in_text(row["fee"]) if row["fee"] else ""
    if _fee and len(_fee) <= 22:
        fact_tiles.append(("受験料", esc(_fee)))
    _pr = pass_rate_display(row["pass_rate"]) if row["pass_rate"] else ""
    if _pr and len(_pr) <= 22:
        fact_tiles.append(("合格率", esc(_pr)))
    _diff = difficulty(row)
    if _diff:
        fact_tiles.append(("難易度の目安", _diff_meter_html(row)))
    _study = (STUDY.get(row["slug"], {}) or {}).get("study_hours", "")
    if _study and len(_study) <= 22:
        fact_tiles.append(("学習時間の目安", esc(fmt_nums_in_text(_study))))
    _when = _short_frequency(row.get("frequency", ""))
    if _when:
        fact_tiles.append(("試験の時期", esc(_when)))
    _elig = row["eligibility"]
    if _elig and len(_elig) <= 18:
        fact_tiles.append(("受験資格", esc(_elig)))
    facts_html = ""
    if len(fact_tiles) >= 2:
        _tiles = "".join(f'<div class="fact"><div class="l">{l}</div>'
                         f'<div class="v">{v}</div></div>' for l, v in fact_tiles)
        facts_html = f'<div class="detail-facts"><div class="facts">{_tiles}</div></div>'
    _radar = _cert_radar_svg(row)
    radar_block = (
        '<section class="detail-section detail-section--radar" aria-labelledby="radar-h">'
        '<h2 class="detail-section-title" id="radar-h">この資格の特性</h2>'
        '<div class="radar-flex">' + _radar
        + '<p class="radar-desc muted">難易度・学習量・合格率・受験しやすさ・年収期待の5軸で'
          f'{esc(name)}の特性を可視化しました。各軸は掲載資格全体の中での相対的な位置づけで、'
          '難易度・学習時間・想定年収は編集部の目安（非公式）です。</p>'
        '</div></section>') if _radar else ""
    diff_block = _cert_diff_block(row)
    # 収益導線: おすすめ講座・教材（資格情報の直後）と、分野に強い転職・就職CTA
    # （あり/なし・年収の議論のあと）。データのある資格・分野のみ表示。
    materials_block = render_materials_block(row["slug"], name)
    sticky_cta = _sticky_cta(row, name)
    jobs_block = render_jobchange_block(
        jobchange_services(major_category=major),
        f'{esc(name)}を活かして{esc(major)}分野で転職・就職を考えているなら、'
        f'分野に強いサービスの無料相談・登録から始めるのが近道です。')

    _short_name = re.sub(r"[（(].*?[）)]", "", name).strip() or name
    body = f"""<div class="page-detail">
<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> ›
<a href="../bunya/{esc(bslug)}.html">{esc(major)}</a> › {esc(name)}</nav>
<header class="detail-intro">
<div class="detail-intro-row">
<div class="detail-intro-main">
{detail_title_html(name, row["slug"], popular_slugs)}
<p class="detail-audience">{lead}</p>
<p class="detail-cmp"><button type="button" class="cmp-add-btn" data-slug="{esc(row["slug"])}" data-name="{esc(_short_name)}" aria-pressed="false">＋ 比較</button><span class="detail-cmp-note">ほかの資格と並べて比べられます（最大4件）</span></p>
{facts_html}
</div>
{detail_media_html(row, name)}
</div>
</header>
__DETAIL_TOC__
{notice}
{_roadmap_block}
<section class="detail-section detail-section--spec" aria-labelledby="ds-h">
<h2 class="detail-section-title" id="ds-h">資格情報</h2>
<div class="spec-sections">{spec_html}</div>{SPEC_TABLE_JS}</section>
{materials_block}
{radar_block}
{diff_block}
{jobs_block}
{partner_detail}
{guide_html}
{faq_html}
{detail_nav}
{recent_js}
</div>{sticky_cta}"""
    body = body.replace("__DETAIL_TOC__", _detail_toc_html(body), 1)
    # meta description は各ページで一意になるよう、必ず固有の資格名で始め、
    # 固有の事実（受験料・合格率・実施団体）を添える（家族で共通の説明文の重複を回避）。
    _short = re.sub(r"[（(].*?[）)]", "", name).strip() or name
    lead_txt = hand_desc or (f"{name}は{major}分野の{label}です。" if row["type"] != "要確認"
                             else f"{name}は{major}分野の資格です。")
    if _short not in lead_txt:
        lead_txt = (f"{_short}は{label}。" if row["type"] != "要確認" else f"{_short}：") + lead_txt
    _facts = []
    if row["fee"]:
        _facts.append("受験料" + fmt_nums_in_text(row["fee"]))
    if row["pass_rate"]:
        _facts.append("合格率" + pass_rate_display(row["pass_rate"]))
    if not _facts and row["authority"]:
        _facts.append("実施団体は" + row["authority"])
    _facts_txt = ("／".join(_facts) + "。") if _facts else ""
    desc = fit_desc(lead_txt, _facts_txt, " 受験資格・試験形式・公式サイトも掲載。")
    breadcrumb = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": major,
             "item": f"{BASE_URL}/bunya/{bslug}.html"},
            {"@type": "ListItem", "position": 3, "name": name},
        ],
    }
    # schema.org/EducationalOccupationalCredential（資格＝資格証明）
    credential = {
        "@context": "https://schema.org",
        "@type": "EducationalOccupationalCredential",
        "name": name,
        "url": f'{BASE_URL}/c/{row["slug"]}.html',
        "credentialCategory": label,
    }
    cred_desc = hand_desc or f"{name}は、{major}分野の{label}です。"
    credential["description"] = cred_desc[:300]
    if row["authority"]:
        credential["recognizedBy"] = {"@type": "Organization",
                                      "name": row["authority"]}
    if ed.get("exam_subjects"):
        credential["competencyRequired"] = ed["exam_subjects"][:300]
    ld = [breadcrumb, credential] + ([faq] if faq else [])
    # 情報の鮮度シグナル（最終確認日）をWebPageとして明示
    _checked = (row.get("source_checked_at") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", _checked):
        ld.append({"@context": "https://schema.org", "@type": "WebPage",
                   "url": f"{BASE_URL}/c/{row['slug']}.html",
                   "name": f"{name}｜{SITE_NAME}",
                   "dateModified": _checked,
                   "isPartOf": {"@type": "WebSite", "name": SITE_NAME,
                                "url": BASE_URL + "/"}})
    indexable = is_indexable_detail(row)
    # index対象の詳細ページは資格ごとの個別OG画像を使う（build_og.pyがCIで生成）
    og_image = (f"{BASE_URL}/assets/ogp/{row['slug']}.png" if indexable else "")
    # SEO: タイトルに高検索意図のキーワード（受験料・合格率・難易度等）を付与し、
    # ロングテール検索のCTRを改善する。実データがある語のみを採用し、資格名の
    # 長さに応じて語数を絞って過長・SERP切れを防ぐ。
    title_mods = []
    if row.get("fee", "").strip():
        title_mods.append("受験料")
    if row.get("pass_rate", "").strip():
        title_mods.append("合格率")
    if difficulty(row):
        title_mods.append("難易度")
    if not title_mods:
        if row.get("eligibility", "").strip():
            title_mods.append("受験資格")
        if row.get("frequency", "").strip():
            title_mods.append("試験日")
    # 名前の長さに応じて語数を絞る。19〜24字の長名でも、SERPで語が見える範囲で
    # キーワードを1つは残す（「情報処理技能検定試験…」など長名の高表示ページが
    # フックを失いCTR0%になるのを防ぐ）。25字以上は名前自体が切れるため付与しない。
    _nlen = len(name)
    _k = 3 if _nlen <= 12 else 2 if _nlen <= 18 else 1 if _nlen <= 24 else 0
    title_mods = title_mods[:_k]
    page_title = (f"{name}の{'・'.join(title_mods)}｜{SITE_NAME}"
                  if title_mods else f"{name}｜{SITE_NAME}")
    return page_shell(page_title, body, depth=1,
                      noindex=(not indexable),
                      desc=desc, path=f'c/{row["slug"]}.html', jsonld=ld,
                      og_image=og_image)


def fee_yen(r):
    """受験料文字列から代表額（最初の「N円」）を整数で。なければ None。"""
    m = re.search(r"([0-9][0-9,]*)\s*円", r.get("fee", ""))
    return int(m.group(1).replace(",", "")) if m else None


def pass_pct(r):
    """合格率文字列から最初の「N%」を float で。なければ None。"""
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%", r.get("pass_rate", ""))
    return float(m.group(1)) if m else None


def pass_rate_short(val):
    """表示用: 数値と%のみ（年度・回次などの括弧書きは省略）。"""
    if not val:
        return ""
    s = str(val).replace(",", "")
    s = re.sub(r"[（(][^）)]*(?:年度|令和|平成|昭和|第\d+回|\d{4}年)[^）)]*[）)]", "", s)
    s = s.strip()
    parts = re.findall(
        r"((?:一次|二次|筆記|口頭|学科|実技|実地|最終|全体|上期|下期|ベーシック|エキスパート)?[0-9]+(?:\.[0-9]+)?%)",
        s)
    if len(parts) > 1:
        return "/".join(parts)
    if parts:
        return parts[0]
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%", s)
    return f"{m.group(1)}%" if m else ""


def _pass_rate_basis(val):
    """合格率の対象年度・集計の範囲（括弧書き）を、表の中で小さく添える。"""
    m = re.search(r"[（(]([^（）()]+)[）)]\s*$", str(val or ""))
    if not m:
        return ""
    return f' <span class="note-muted">（{esc(fmt_nums_in_text(m.group(1)))}）</span>'


def pass_rate_display(val):
    """合格率の画面表示用文字列（カンマ整形＋年度省略）。"""
    s = pass_rate_short(val)
    return fmt_nums_in_text(s) if s else ""


def spec_row_html(label, value, href=""):
    """資格情報表の1行（クリック・ホバー対応）。"""
    href_attr = f' data-href="{esc(href)}"' if href else ""
    # 値が長い行・一覧を含む行は、スマホで項目名の下に全幅で出す（短い行だけ横並び）
    _plain = re.sub(r"<[^>]+>", "", value or "")
    long_cls = " spec-row--long" if (len(_plain) > 36 or "<ul" in (value or "")
                                     or "<br" in (value or "")) else ""
    return (
        f'<tr class="spec-row{long_cls}" tabindex="0"{href_attr}>'
        f"<th>{spec_label_html(label)}</th><td>{value}</td></tr>")


_SPEC_LINK_LABELS = frozenset({"公式サイト", "最新情報の確認"})


def spec_table_html(rows, official_url=""):
    """行リストから spec 表の tbody 相当 HTML を生成。"""
    return "".join(
        spec_row_html(
            k, v,
            official_url if k in _SPEC_LINK_LABELS and official_url else "",
        )
        for k, v in rows
    )


def spec_sections_html(section_rows, official_url=""):
    """セクション見出し付きの資格情報表ブロックを生成。"""
    parts = []
    for title, sid, rows in section_rows:
        if not rows:
            continue
        if sid == "spec-ref":
            # 参考・出典は最初は閉じておく（中身はページ内に残す）
            parts.append(
                f'<details class="spec-section spec-section--ref" id="{esc(sid)}">'
                f'<summary class="spec-section-title">{esc(title)}</summary>'
                f'<div class="spec-wrap"><table class="spec">'
                f'<colgroup><col class="spec-col-label"><col class="spec-col-value"></colgroup>'
                f'{spec_table_html(rows, official_url)}'
                f'</table></div></details>'
            )
            continue
        parts.append(
            f'<div class="spec-section" id="{esc(sid)}">'
            f'<h3 class="spec-section-title">{esc(title)}</h3>'
            f'<div class="spec-wrap"><table class="spec">'
            f'<colgroup><col class="spec-col-label"><col class="spec-col-value"></colgroup>'
            f'{spec_table_html(rows, official_url)}'
            f'</table></div></div>'
        )
    return "".join(parts)


SPEC_TABLE_JS = """<script>
(function(){
  document.querySelectorAll(".page-detail table.spec").forEach(function(tbl){
    tbl.querySelectorAll("tr.spec-row").forEach(function(tr){
      tr.addEventListener("click",function(e){
        if(e.target.closest("a"))return;
        var href=tr.getAttribute("data-href");
        if(href){window.open(href,"_blank","noopener");return;}
        tbl.querySelectorAll("tr.spec-row.is-active").forEach(function(r){
          if(r!==tr)r.classList.remove("is-active");
        });
        tr.classList.toggle("is-active");
      });
      tr.addEventListener("keydown",function(e){
        if(e.key==="Enter"||e.key===" "){e.preventDefault();tr.click();}
      });
    });
  });
})();
</script>"""


def difficulty(r):
    """公表合格率から難易度バンドを推定。(ラベル, CSSクラス) を返す。なければ None。

    合格率は資格ごとに母集団（受験者層）が大きく異なるため厳密な難易度ではなく、
    あくまで公表合格率に基づく簡易的な目安。確証のため pass_rate がある時のみ表示。
    """
    p = pass_pct(r)
    if p is None:
        return None
    if p < 10:
        return ("難関", "diff-veryhard")
    if p < 30:
        return ("やや難関", "diff-hard")
    if p < 60:
        return ("標準", "diff-mid")
    if p < 80:
        return ("比較的やさしい", "diff-easy")
    return ("入門〜標準", "diff-veryeasy")


def _diff_badge_html(r):
    d = difficulty(r)
    if not d:
        return ""
    label, cls = d
    return f'<span class="diff-badge {cls}">{esc(label)}</span>'


# 難易度バンド → メーターの段階（易 1 〜 難 5）
DIFF_LEVEL = {"diff-veryeasy": 1, "diff-easy": 2, "diff-mid": 3,
              "diff-hard": 4, "diff-veryhard": 5}


def _diff_meter_html(r):
    """難易度を5段階セグメントメーター＋バッジで可視化。難易度が無ければ空文字。"""
    d = difficulty(r)
    if not d:
        return ""
    label, cls = d
    lvl = DIFF_LEVEL.get(cls, 0)
    segs = "".join(
        (f'<span class="seg {cls} on"></span>' if i <= lvl
         else '<span class="seg"></span>')
        for i in range(1, 6))
    return (f'<span class="diff-meter" aria-hidden="true">{segs}</span>'
            f'<span class="diff-badge {cls}">{esc(label)}</span>')


def study_hours_max(slug):
    """学習時間文字列から代表値（範囲なら上限）を時間で。なければ None。"""
    s = (STUDY.get(slug, {}) or {}).get("study_hours", "")
    nums = [int(x.replace(",", "")) for x in re.findall(r"([0-9][0-9,]*)", s)]
    return max(nums) if nums else None


def eff_pass_pct(r):
    """合格率文字列の全%を段階（一次/二次・学科/実地）の積として合成した実効合格率(%)。
    例: 一次36.7%/二次49.6% → 0.367×0.496 = 18.2%。なければ None。"""
    nums = [float(x) for x in re.findall(r"([0-9]+(?:\.[0-9]+)?)\s*%", r.get("pass_rate", ""))]
    if not nums:
        return None
    p = 1.0
    for n in nums:
        p *= min(max(n, 0.0), 100.0) / 100.0
    return p * 100.0


_ELIG_NEG = re.compile(r"(受験資格.{0,4}(なし|不問)|制限なし|どなたでも|誰でも|だれでも"
                       r"|学歴.{0,3}不問|年齢.{0,3}不問|実務.{0,3}不問)")


def elig_strictness(r):
    """受験資格テキストから受験ハードルを 0-1 で粗く推定。判別不能・空は None。

    注: 受験資格の厳しさは試験そのものの難しさとは別物。総合スコアでは低い重みの
    「補助シグナル」として、主要シグナル（合格率・学習時間・難易度データ）がある資格の
    位置を微調整する用途に限って使う（単独では極端な順位を作らない）。"""
    t = (r.get("eligibility") or "").strip()
    if not t:
        return None
    if _ELIG_NEG.search(t):
        return 0.10
    m = re.search(r"実務.{0,4}(?:経験|従事).{0,8}?(\d+)\s*年", t)
    if m:
        y = int(m.group(1))
        return 0.85 if y >= 5 else 0.70 if y >= 3 else 0.60
    if re.search(r"実務.{0,4}経験|業務.{0,4}経験|従事.{0,3}経験", t):
        return 0.60
    if re.search(r"(大学|短大|高専|専門学校|高校|学校).{0,8}(卒|修了|在学|課程|履修)", t):
        return 0.50
    if re.search(r"(資格.{0,5}保有|合格者|級.{0,5}(取得|保持)|上位.{0,3}資格"
                 r"|指定.{0,5}講習|登録.{0,4}(必要|要)|養成.{0,3}課程)", t):
        return 0.55
    return None


# 総合難易度ランキング（合格率・学習時間・難易度データ・受験資格からの編集部スコア）。
# main() で build_difficulty_rank() が算出。
DIFFICULTY_RANK = {}  # slug -> {pct,rank,total,conf,fpct,frank,ftotal,fname,...}

# 各シグナルの重み（主要3軸＋補助1軸）と信頼度補正の強さ。
_W_PASS, _W_HOUR, _W_DIFF, _W_ELIG = 1.0, 0.8, 1.0, 0.35
_SHRINK_K0 = 0.9   # 大きいほど主要シグナルが少ない資格を中央値へ強く収縮
_FIELD_MIN = 8     # 分野内ランキングを出す最小母数


def build_difficulty_rank(rows):
    """合格率(実効)・学習時間・編集部難易度データを全体内パーセンタイルに正規化し、
    受験資格の厳しさを補助シグナルとして加重平均。主要シグナルの数に応じて中央値へ
    収縮(shrinkage)させ、過信を抑える。全体および分野内のランキングを DIFFICULTY_RANK に格納。"""
    import bisect
    from collections import defaultdict

    items = []  # (row, eff_pass, hours, diff_value, elig)
    pass_vals, hour_vals, diff_vals = [], [], []
    for r in rows:
        ep = eff_pass_pct(r)
        hr = study_hours_max(r["slug"])
        dv = (DIFFICULTY_DATA.get(r["slug"], {}) or {}).get("value")
        es = elig_strictness(r)
        if ep is None and hr is None and dv is None:
            continue  # 主要シグナルが1つも無ければ対象外（受験資格のみでは順位化しない）
        items.append((r, ep, hr, dv, es))
        if ep is not None:
            pass_vals.append(ep)
        if hr is not None:
            hour_vals.append(hr)
        if dv is not None:
            diff_vals.append(dv)
    pass_sorted, hour_sorted, diff_sorted = sorted(pass_vals), sorted(hour_vals), sorted(diff_vals)

    def pctl(sorted_vals, v):
        n = len(sorted_vals)
        return (bisect.bisect_left(sorted_vals, v) + 0.5) / n if n else None

    records = []  # (slug, major, hardness, conf, sources)
    for r, ep, hr, dv, es in items:
        sig = []  # (hardness0-1, weight, is_primary)
        if ep is not None:
            sig.append((1.0 - pctl(pass_sorted, ep), _W_PASS, True))   # 低合格率=難
        if hr is not None:
            sig.append((pctl(hour_sorted, hr), _W_HOUR, True))         # 長時間=難
        if dv is not None:
            sig.append((pctl(diff_sorted, dv), _W_DIFF, True))         # 難易度データ
        if es is not None:
            sig.append((es, _W_ELIG, False))                           # 受験資格(補助)
        wsum = sum(w for _, w, _ in sig)
        h_raw = sum(h * w for h, w, _ in sig) / wsum
        prim_w = sum(w for _, w, p in sig if p)
        nprim = sum(1 for _, _, p in sig if p)
        # 主要シグナルの重み総和が小さいほど中央値(0.5)へ収縮 → 単一指標の過信を抑制
        k = prim_w / (prim_w + _SHRINK_K0)
        h = 0.5 + (h_raw - 0.5) * k
        conf = "高" if nprim >= 2 else "中"
        srcs = []
        if ep is not None:
            srcs.append("合格率(実効)")
        if hr is not None:
            srcs.append("学習時間")
        if dv is not None:
            srcs.append("編集部難易度データ")
        if es is not None:
            srcs.append("受験資格の要件")
        records.append((r["slug"], r.get("major_category", ""), h, conf, srcs))

    records.sort(key=lambda x: (-x[2], x[0]))  # 難しい順、slug で安定化
    total = len(records)
    # 難易度偏差値（T得点）: hardness を全体分布で標準化し 50+10z に変換（25〜75にクランプ）
    _hs = [h for _, _, h, _, _ in records]
    _mean = sum(_hs) / len(_hs) if _hs else 0.5
    _var = sum((h - _mean) ** 2 for h in _hs) / len(_hs) if _hs else 0.0
    _std = math.sqrt(_var) or 1e-9
    DIFFICULTY_RANK.clear()
    for i, (s, mj, h, conf, srcs) in enumerate(records):
        hensa = max(25, min(75, round(50 + 10 * (h - _mean) / _std)))
        DIFFICULTY_RANK[s] = {"pct": max(1, math.ceil((i + 1) / total * 100)),
                              "rank": i + 1, "total": total, "conf": conf, "srcs": srcs,
                              "hensa": hensa}

    # 分野内ランキング（母集団差の補正）。母数が十分な分野のみ。
    groups = defaultdict(list)
    for s, mj, h, conf, srcs in records:
        groups[mj].append((s, h))
    for mj, lst in groups.items():
        if not mj or len(lst) < _FIELD_MIN:
            continue
        lst.sort(key=lambda x: (-x[1], x[0]))
        ft = len(lst)
        for j, (s, _h) in enumerate(lst):
            DIFFICULTY_RANK[s].update({"fpct": max(1, math.ceil((j + 1) / ft * 100)),
                                       "frank": j + 1, "ftotal": ft, "fname": mj})


def n_facts(r):
    """受験料・合格率・受験資格・試験形式・実施頻度のうち、値が入っている数。"""
    return sum(1 for k in ("fee", "pass_rate", "eligibility", "exam_format", "frequency")
               if r.get(k, "").strip())


def is_indexable_detail(r):
    """SEOインデックス対象の詳細ページか（インデックス衛生）。

    published かつ実データが十分なページのみインデックスし、薄いページ
    （廃止・旧制度・データほぼ無し）は noindex にしてサイト全体の評価希釈を防ぐ。
    条件: published かつ 受験料/合格率/受験資格のいずれかがあり、実データ2項目以上。
    """
    if r.get("status") != "published":
        return False
    has_key = bool(r.get("fee", "").strip() or r.get("pass_rate", "").strip()
                   or r.get("eligibility", "").strip())
    return has_key and n_facts(r) >= 2


def jp_date(iso):
    """'2026-06-18' → '2026年6月18日'。不正・空なら空文字。"""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", iso or "")
    return f"{int(m.group(1))}年{int(m.group(2))}月{int(m.group(3))}日" if m else ""


def is_cbt(r):
    return bool(re.search(r"CBT|ネット試験|IBT", r.get("exam_format", "")))


def is_noreq(r):
    e = r.get("eligibility", "")
    pat = r"受験資格なし|受検資格なし|制限なし|誰でも"
    # 「会計科目=受験資格なし/税法科目=…の要件」のように、一部の科目にだけ要件があるものは含めない
    parts = e.split("/")
    if len(parts) > 1 and all("=" in x for x in parts) and any("要件" in x and not re.search(pat, x) for x in parts):
        return False
    return bool(re.search(pat, e))


def _badge(t):
    label, cls = TYPE_BADGE.get(t, ("区分要確認", "badge-unknown"))
    return f'<span class="badge {cls}">{esc(label)}</span>'


def _list_items(items, depth, ranked=False):
    """資格の一覧／ランキングのリストHTML。
    2段組（資格名＋メタ情報）のカードで、ranked=True のとき順位番号を表示する。"""
    base = "../" * depth
    out = []
    for i, r in enumerate(items, 1):
        pub = r.get("status") == "published"
        meta = [_badge(r["type"]),
                f'<span class="cl-major">{esc(r["major_category"])}</span>']
        if pub:
            bits = [b for b in (fmt_nums_in_text(r.get("fee") or ""),
                                (("合格率" + pass_rate_display(r["pass_rate"])) if r.get("pass_rate") else "")) if b]
            meta.append('<span class="cl-data">'
                        + (esc(" / ".join(bits)) if bits else "データ掲載") + "</span>")
        else:
            meta.append(f'<span class="cl-cat">{esc(r["category"])}</span>')
        rank = ""
        if ranked:
            rank = (f'<span class="cl-rank{" cl-rank--top" if i <= 3 else ""}">'
                    f'{i}</span>')
        out.append(
            f'<li class="cl-item">{rank}'
            f'<a class="cl-link" href="{base}c/{esc(r["slug"])}.html">'
            f'<span class="cl-name">{esc(r["name"])}</span>'
            f'<span class="cl-meta">{"".join(meta)}</span></a></li>')
    cls = "cert-list" + (" cert-list--ranked" if ranked else "")
    return f'<ul class="{cls}">' + "".join(out) + "</ul>"


_CERTS_TABLE_SCRIPT = """<script>
(function(){
  document.querySelectorAll('.all-certs-table tbody').forEach(function(tb){
    function go(tr){var h=tr.getAttribute('data-href');if(h)location.href=h;}
    tb.addEventListener('click',function(e){var tr=e.target.closest('tr.cert-row');if(tr)go(tr);});
    tb.addEventListener('keydown',function(e){
      if(e.key!=='Enter'&&e.key!==' ')return;
      var tr=e.target.closest('tr.cert-row');if(!tr)return;
      e.preventDefault();go(tr);
    });
  });
})();
</script>"""


def _certs_name_cell(r, popular_slugs=None):
    trophy = ""
    if popular_slugs and r["slug"] in popular_slugs:
        trophy = f'<span class="all-certs-trophy" aria-hidden="true">{ICON_TROPHY}</span>'
    return (
        f'<td class="all-certs-name"><span class="all-certs-name-inner">'
        f'{trophy}<span class="all-certs-name-text">{esc(r["name"])}</span></span></td>')


def _all_certs_colgroup(show_major=False, ranked=False):
    cols = []
    if ranked:
        cols.append('<col class="all-certs-col-rank">')
    cols.append('<col class="all-certs-col-name">')
    if show_major:
        cols.append('<col class="all-certs-col-major">')
    cols.extend([
        '<col class="all-certs-col-study">',
        '<col class="all-certs-col-pass">',
        '<col class="all-certs-col-freq">',
    ])
    return "".join(cols)


def _list_filter_bar(items, ranked=False):
    """分野別・特集ページの一覧表の上に置く絞り込み・並び替え欄（list-filter.js が動かす）。
    判定はトップの資格一覧（search.js）と同じ区分を使う。"""
    majors = sorted({r["major_category"] for r in items if r.get("major_category")})
    major_html = ""
    if len(majors) > 1:
        opts = "".join(f'<option value="{esc(m)}">{esc(m)}</option>' for m in majors)
        major_html = (
            '<div class="filter-field"><label for="lf-major">分野</label>'
            f'<select id="lf-major" data-lf="major"><option value="">すべて</option>{opts}</select></div>')
    default_label = "ランキング順" if ranked else "標準の並び"
    cols = " all-certs-filters--5" if not major_html else ""
    return (
        f'<div class="list-filter" data-total="{len(items)}">'
        f'<div class="all-certs-filters{cols}">'
        '<div class="filter-field"><label for="lf-q">資格名</label>'
        '<input type="search" id="lf-q" data-lf="q" placeholder="例: 簿記、宅建" autocomplete="off"></div>'
        + major_html +
        '<div class="filter-field"><label for="lf-study">学習時間</label><select id="lf-study" data-lf="study">'
        '<option value="">すべて</option><option value="0-50">〜50時間</option>'
        '<option value="50-100">50〜100時間</option><option value="100-300">100〜300時間</option>'
        '<option value="300-1000">300〜1000時間</option><option value="1000-">1000時間以上</option></select></div>'
        '<div class="filter-field"><label for="lf-pass">合格率</label><select id="lf-pass" data-lf="pass">'
        '<option value="">すべて</option><option value="80-">80%以上</option>'
        '<option value="60-80">60〜80%</option><option value="40-60">40〜60%</option>'
        '<option value="20-40">20〜40%</option><option value="0-20">20%未満</option>'
        '<option value="unknown">データなし</option></select></div>'
        '<div class="filter-field"><label for="lf-freq">実施頻度</label><select id="lf-freq" data-lf="freq">'
        '<option value="">すべて</option><option value="anytime">通年・随時</option>'
        '<option value="once">年1回</option><option value="twice">年2回</option>'
        '<option value="3plus">年3回以上</option><option value="other">その他</option>'
        '<option value="unknown">データなし</option></select></div>'
        '<div class="filter-field"><label for="lf-sort">並び順</label><select id="lf-sort" data-lf="sort">'
        f'<option value="" selected>{default_label}</option>'
        '<option value="app-desc">受験者数が多い順</option>'
        '<option value="study-asc">学習時間が短い順</option><option value="study-desc">学習時間が長い順</option>'
        '<option value="pass-desc">合格率が高い順</option><option value="pass-asc">合格率が低い順</option>'
        '</select></div></div>'
        '<div class="results-bar"><p class="all-certs-count" data-lf="count" aria-live="polite"></p>'
        '<button type="button" class="clear-filters" data-lf="clear" hidden>× 条件をクリア</button></div>'
        '</div>')


def _certs_table(items, depth=1, *, show_major=False,
                 with_script=True, popular_slugs=None, ranked=False,
                 filterable=False):
    """資格一覧の表形式HTML（分野・目的別ガイド・特集ランキングなどで共用）。
    ranked=True のとき先頭に順位列を表示する。
    filterable=True かつ10件以上のとき、表の上に絞り込み・並び替え欄を出す。"""
    base = "../" * depth
    filterable = filterable and len(items) >= 10
    col_mod = "all-certs-table--5col" if show_major else "all-certs-table--4col"
    if ranked:
        col_mod += " all-certs-table--ranked"
    headers = []
    if ranked:
        headers.append('<th scope="col" class="all-certs-th-rank">順位</th>')
    headers.append('<th scope="col">資格名</th>')
    if show_major:
        headers.append('<th scope="col">分野</th>')
    headers.extend([
        '<th scope="col">学習時間</th>',
        '<th scope="col">合格率</th>',
        '<th scope="col">実施頻度</th>',
    ])
    rows = []
    for i, r in enumerate(items, 1):
        pr = pass_rate_display(r.get("pass_rate", "")) or "—"
        study = fmt_nums_in_text((STUDY.get(r["slug"], {}) or {}).get("study_hours", "")) or "—"
        freq_raw = (r.get("frequency") or "").strip()
        freq = esc(freq_raw) if freq_raw else "—"
        cells = []
        if ranked:
            cells.append(
                f'<td class="all-certs-cell all-certs-rank'
                f'{" all-certs-rank--top" if i <= 3 else ""}">{i}</td>')
        cells.append(_certs_name_cell(r, popular_slugs))
        if show_major:
            cells.append(
                f'<td class="all-certs-cell all-certs-cell--major">{esc(r["major_category"])}</td>')
        def _emp(v):
            return " is-empty" if v == "—" else ""
        cells.extend([
            f'<td class="all-certs-cell all-certs-num all-certs-cell--study{_emp(study)}">{esc(study)}</td>',
            f'<td class="all-certs-cell all-certs-num all-certs-cell--pass{_emp(pr)}">{esc(pr)}</td>',
            f'<td class="all-certs-cell all-certs-cell--freq{_emp(freq)}">{freq}</td>',
        ])
        data_attrs = ""
        if filterable:
            kw = " ".join([r["name"], _rel_name(r["slug"]) or ""]
                          + list(ALIASES.get(r["slug"], [])))
            app = fmt_nums_in_text((EXAM.get(r["slug"], {}) or {}).get("applicants", ""))
            data_attrs = (
                f' data-kw="{esc(kw)}" data-yomi="{esc(READINGS.get(r["slug"], ""))}"'
                f' data-major="{esc(r.get("major_category", ""))}"'
                f' data-study="{esc(study if study != "—" else "")}"'
                f' data-pass="{esc(pr if pr != "—" else "")}"'
                f' data-freq="{esc(freq_raw)}" data-app="{esc(app)}"')
        rows.append(
            f'<tr class="cert-row" tabindex="0" data-href="{base}c/{esc(r["slug"])}.html"{data_attrs}>'
            + "".join(cells) + "</tr>")
    table = (
        '<div class="all-certs-table-wrap">'
        f'<table class="all-certs-table {col_mod}">'
        f'<colgroup>{_all_certs_colgroup(show_major, ranked)}</colgroup>'
        f'<thead><tr>{"".join(headers)}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>')
    if filterable:
        table = (_list_filter_bar(items, ranked) + table
                 + '<p class="list-filter-empty empty-state" hidden>条件に一致する資格が見つかりませんでした。'
                   '条件をゆるめるか、「× 条件をクリア」で絞り込みを解除してください。</p>'
                 + f'<script src="{asset_url(base, "assets/list-filter.js")}" defer></script>')
    return table + (_CERTS_TABLE_SCRIPT if with_script else "")


def _category_table(items, depth=1, popular_slugs=None):
    """分野別一覧ページ用の表形式HTML（トップの資格一覧と同じ列構成）。"""
    return _certs_table(items, depth, show_major=True, popular_slugs=popular_slugs,
                        filterable=True)


# 大分類のページslug（安定・ローマ字キー）
MAJOR_SLUGS = {
    "IT・情報処理": "it", "法律・法務・知財": "law", "会計・金融・経営": "finance",
    "不動産": "realestate", "建築・設備": "architecture", "設備・プラント・機械運転": "plant",
    "土木・測量・建設": "civil", "電気・通信": "electric", "機械・電気・ものづくり": "manufacturing",
    "食品・調理・栄養": "food", "医療・看護・薬": "medical", "福祉・介護・心理": "welfare",
    "教育・保育・学術": "education", "語学・コミュニケーション": "language",
    "デザイン・美術・文化": "design", "美容・サービス・スポーツ": "service",
    "商業・販売・事務": "business", "安全・環境・危険物": "safety",
    "運輸・運転・航空": "transport", "農林水産・動物": "agriculture", "海外資格": "overseas",
}

_SVG = ('<svg class="icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
        ' stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>')

def _icon_svg(paths):
    return _SVG.format(paths)

ICON_TROPHY = _icon_svg(
    '<path d="M8 21h8"/><path d="M12 17v4"/>'
    '<path d="M7 4h10v5a5 5 0 0 1-10 0V4z"/>'
    '<path d="M5 5H3v2a3 3 0 0 0 3 3"/>'
    '<path d="M19 5h2v2a3 3 0 0 1-3 3"/>')


def detail_title_html(name, slug, popular_slugs=None):
    """詳細ページ h1。人気資格（受験者数上位）にはトロフィーを付ける。"""
    text = esc(name)
    if popular_slugs and slug in popular_slugs:
        return (
            f'<h1 class="detail-title">'
            f'<span class="detail-title-inner">'
            f'<span class="detail-title-trophy" aria-hidden="true">{ICON_TROPHY}</span>'
            f'<span>{text}</span></span></h1>'
        )
    return f'<h1 class="detail-title">{text}</h1>'

FIELD_ICONS = {
    "IT・情報処理": _icon_svg(
        '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/>'),
    "法律・法務・知財": _icon_svg(
        '<path d="M12 3v18"/><path d="M5 7h14"/>'
        '<path d="M7 10l-2 7h4l-2-7z"/><path d="M17 10l-2 7h4l-2-7z"/>'),
    "会計・金融・経営": _icon_svg(
        '<rect x="4" y="2" width="16" height="20" rx="2"/>'
        '<path d="M8 6h8M8 10h2M12 10h2M8 14h2M12 14h2M8 18h8"/>'),
    "不動産": _icon_svg(
        '<path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>'),
    "建築・設備": _icon_svg(
        '<path d="M3 21h18"/><path d="M5 21V9l7-5 7 5v12"/>'
        '<path d="M9 21v-6h6v6"/>'),
    "設備・プラント・機械運転": _icon_svg(
        '<path d="M12 2v4"/><path d="M12 18v4"/>'
        '<path d="M4.93 4.93l2.83 2.83"/><path d="M16.24 16.24l2.83 2.83"/>'
        '<path d="M2 12h4"/><path d="M18 12h4"/>'
        '<path d="M4.93 19.07l2.83-2.83"/><path d="M16.24 7.76l2.83-2.83"/>'
        '<circle cx="12" cy="12" r="3"/>'),
    "土木・測量・建設": _icon_svg(
        '<path d="M2 20h20"/><path d="M6 20V8l6-4 6 4v12"/>'
        '<path d="M10 12h4"/><path d="M12 10v4"/>'),
    "電気・通信": _icon_svg('<path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>'),
    "機械・電気・ものづくり": _icon_svg(
        '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>'),
    "食品・調理・栄養": _icon_svg(
        '<path d="M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2"/>'
        '<path d="M7 2v20"/><path d="M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3z"/>'),
    "医療・看護・薬": _icon_svg(
        '<path d="M12 8v8"/><path d="M8 12h8"/>'
        '<circle cx="12" cy="12" r="9"/>'),
    "福祉・介護・心理": _icon_svg(
        '<path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>'),
    "教育・保育・学術": _icon_svg(
        '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/>'
        '<path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'),
    "語学・コミュニケーション": _icon_svg(
        '<circle cx="12" cy="12" r="10"/>'
        '<path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>'),
    "デザイン・美術・文化": _icon_svg(
        '<path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z"/>'
        '<path d="M12 2a10 10 0 0 1 0 20"/><path d="M2 12h20"/>'),
    "美容・サービス・スポーツ": _icon_svg(
        '<circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/>'
        '<path d="M9 6h6"/><path d="M6 9v3a6 6 0 0 0 12 0V9"/>'),
    "商業・販売・事務": _icon_svg(
        '<rect x="2" y="7" width="20" height="14" rx="2"/>'
        '<path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/>'),
    "安全・環境・危険物": _icon_svg(
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'),
    "運輸・運転・航空": _icon_svg(
        '<path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/>'
        '<path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/>'
        '<circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/>'),
    "農林水産・動物": _icon_svg(
        '<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10z"/>'
        '<path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/>'),
    "海外資格": _icon_svg(
        '<path d="M17.8 19.2L16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H8l-1 1 1 1h1l5-2 3.2 3.2c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z"/>'),
}

_FIELD_ICON_DEFAULT = _icon_svg(
    '<path d="M4 7a2 2 0 0 1 2-2h3l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/>')


def field_icon(major):
    return FIELD_ICONS.get(major, _FIELD_ICON_DEFAULT)


SPEC_ICONS = {
    "資格区分": _icon_svg('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'),
    "分野（大分類）": _icon_svg(
        '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>'
        '<rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>'),
    "カテゴリ": _icon_svg(
        '<path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/>'
        '<circle cx="7" cy="7" r="1.5"/>'),
    "実施団体": _icon_svg(
        '<path d="M3 21h18"/><path d="M5 21V7l7-4 7 4v14"/>'
        '<path d="M9 21v-6h6v6"/>'),
    "公式サイト": _icon_svg(
        '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'
        '<path d="M15 3h6v6"/><path d="M10 14L21 3"/>'),
    "受験資格": _icon_svg(
        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/>'
        '<path d="M16 3.13a4 4 0 0 1 0 7.75"/>'),
    "試験形式": _icon_svg(
        '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>'),
    "受験料": _icon_svg(
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M8.5 7.5h7M8.5 11h5.5M10 15c1.2 1 2.5 1.5 4 1.5s2.8-.5 4-1.5"/>'),
    "合格率": _icon_svg(
        '<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>'),
    "実施頻度": _icon_svg(
        '<rect x="3" y="4" width="18" height="18" rx="2"/>'
        '<path d="M16 2v4M8 2v4M3 10h18"/>'),
    "ハローワークコード": _icon_svg('<path d="M4 9h16M4 15h16"/>'),
    "受験者数": _icon_svg(
        '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/>'
        '<path d="M16 3.13a4 4 0 0 1 0 7.75"/>'),
    "難易度の目安": _icon_svg(
        '<path d="M3 3v18h18"/><path d="M7 16l4-5 4 3 5-7"/>'),
    "総合難易度（目安）": _icon_svg('<path d="M3 3v18h18"/><path d="M7 14l3-3 3 2 5-6"/>'),
    "試験科目・出題範囲": _icon_svg(
        '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/>'
        '<path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'),
    "学習時間の目安": _icon_svg('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
    "活かせる業界": _icon_svg(
        '<rect x="2" y="7" width="20" height="14" rx="2"/>'
        '<path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/>'),
    "特徴・目的タグ": _icon_svg(
        '<path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/>'
        '<circle cx="7" cy="7" r="1.5"/>'),
    "この資格のポイント": _icon_svg(
        '<path d="M9 18h6"/><path d="M10 22h4"/>'
        '<path d="M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/>'),
    "活かせる仕事・キャリア": _icon_svg(
        '<rect x="2" y="7" width="20" height="14" rx="2"/>'
        '<path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/>'),
    "おすすめテキスト・講座": _icon_svg(
        '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/>'
        '<path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>'),
    "最終確認日": _icon_svg(
        '<rect x="3" y="4" width="18" height="18" rx="2"/>'
        '<path d="M16 2v4M8 2v4M3 10h18"/><path d="M9 16l2 2 4-4"/>'),
    "情報源": _icon_svg('<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>'
                      '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>'),
    "最新情報の確認": _icon_svg(
        '<path d="M23 4v6h-6"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>'),
    "データの注記": _icon_svg(
        '<circle cx="12" cy="12" r="9"/><path d="M12 8v4"/><path d="M12 16h.01"/>'),
}


def _spec_label_key(label):
    """PRバッジ等のHTML付きラベルから照合用の純テキストを取り出す。"""
    return re.sub(r"<.*", "", label, flags=re.DOTALL).strip()


def spec_label_html(label):
    key = _spec_label_key(label)
    suffix = label[len(key):] if len(label) > len(key) else ""
    text = esc(key) + suffix
    icon = SPEC_ICONS.get(key)
    if not icon:
        return text
    return (
        f'<span class="spec-th-inner">'
        f'<span class="spec-th-icon" aria-hidden="true">{icon}</span>'
        f'<span class="spec-th-text">{text}</span></span>')

MAJOR_INDUSTRY = {
    "IT・情報処理": "IT・通信", "法律・法務・知財": "法律・士業",
    "会計・金融・経営": "金融・会計", "不動産": "不動産",
    "建築・設備": "建設・不動産", "設備・プラント・機械運転": "建設・設備",
    "土木・測量・建設": "建設・土木", "電気・通信": "電気・通信",
    "機械・電気・ものづくり": "製造・ものづくり", "食品・調理・栄養": "食品・飲食",
    "医療・看護・薬": "医療・ヘルスケア", "福祉・介護・心理": "福祉・介護",
    "教育・保育・学術": "教育・保育", "語学・コミュニケーション": "語学・国際",
    "デザイン・美術・文化": "デザイン・クリエイティブ", "美容・サービス・スポーツ": "美容・サービス",
    "商業・販売・事務": "商業・販売・事務", "安全・環境・危険物": "安全・環境",
    "運輸・運転・航空": "運輸・物流", "農林水産・動物": "農林水産", "海外資格": "海外",
}
# 業種を問わず通用する汎用資格（事務・会計・労務・PC・語学・法務など）→「全業界で活かせる」
GENERIC_INDUSTRY_SLUGS = {
    "c-3623", "c-3624", "c-3625", "c-3626", "c-3627", "c-3628", "c-3629",  # 簿記
    "c-2515", "c-2516", "c-2517",  # FP
    "c-2510", "c-2202", "c-2203", "c-2204",  # 社労士・衛生管理者
    "c-2511", "c-3112",  # 中小企業診断士・キャリコン
    "c-2406", "c-2407", "c-2408", "c-2409",  # ビジ法務・知財管理
    "c-1538", "c-3815", "c-3816", "c-3817", "c-3818", "c-3838", "c-3839", "c-3840",  # ITパスポート・MOS
    "c-3841", "c-3842", "c-3843", "c-3844", "c-3845", "c-3846", "c-3879", "c-3880", "c-3881",  # 日商PC
    "c-3322", "c-3323", "c-3324", "c-3307", "c-3308", "c-3309",  # TOEIC・英検
    "c-3401", "c-3402", "c-3403", "c-3513", "c-3514", "c-3515",  # 秘書・ビジネス文書
    "c-4001", "c-4002", "c-4003", "c-4004", "c-4005", "c-4007", "c-4011", "c-4012",  # ビジキャリ
}


def industry_tags(r):
    """業界タグ（分野→業界の対応＋汎用資格の『全業界で活かせる』）。"""
    out = []
    ind = MAJOR_INDUSTRY.get(r["major_category"])
    if ind:
        out.append(ind)
    if r["slug"] in GENERIC_INDUSTRY_SLUGS:
        out.append("全業界で活かせる")
    return out


def build_category_pages(indexable, popular_slugs=None):
    """大分類ごとの一覧ページ（site/bunya/<slug>.html）。"""
    pages = {}
    by_major = {}
    for r in indexable:
        by_major.setdefault(r["major_category"], []).append(r)
    for major, items in by_major.items():
        slug = MAJOR_SLUGS.get(major, "other")
        items.sort(key=lambda r: (r["status"] != "published", r["category"], r["name"]))
        npub = sum(1 for r in items if r["status"] == "published")
        from collections import Counter
        tc = Counter(r["type"] for r in items)
        tparts = "・".join(f"{t} {tc[t]}件" for t in ("国家", "公的", "民間", "要確認")
                          if tc.get(t))
        cats = sorted({r["category"] for r in items})
        body = (
            f'<div class="page-bunya">'
            f'<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › {esc(major)}</nav>'
            f"<h1>{esc(major)}の資格一覧</h1>"
            f'<p class="lead">「{esc(major)}」分野の資格 {len(items)} 件'
            f"（うち公式データ掲載 {npub} 件）。各資格の受験料・試験形式・受験資格・"
            f"合格率・実施団体・公式サイトを詳細ページで確認できます。</p>"
            f'<p class="muted">区分の内訳: {esc(tparts)}。'
            f"主なカテゴリ: {esc('、'.join(cats[:12]))}{'ほか' if len(cats) > 12 else ''}。</p>"
            + bunya_kakomon_html(slug)
            + _category_table(items, depth=1, popular_slugs=popular_slugs)
            + "</div>"
        )
        ld = [
            {"@context": "https://schema.org", "@type": "BreadcrumbList",
             "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "トップ",
                  "item": BASE_URL + "/"},
                 {"@type": "ListItem", "position": 2, "name": f"{major}の資格一覧"}]},
            {"@context": "https://schema.org", "@type": "ItemList",
             "name": f"{major}の資格一覧",
             "numberOfItems": len(items),
             "itemListElement": [
                 {"@type": "ListItem", "position": i,
                  "url": f'{BASE_URL}/c/{r["slug"]}.html', "name": r["name"]}
                 for i, r in enumerate(items[:50], 1)
                 if is_indexable_detail(r)]},
        ]
        pages[slug] = page_shell(
            f"{major}の資格一覧｜{SITE_NAME}", body, depth=1, noindex=False,
            desc=f"「{major}」分野の資格 {len(items)} 件（うち公式データ掲載 {npub} 件）。"
                 f"受験料・試験形式・受験資格・合格率を一覧・比較できます。",
            path=f"bunya/{slug}.html", jsonld=ld)
    return pages


# 特集・ランキングページの定義（トップのナビとも共有）
FEATURE_NAV = [
    ("popular", "受験者数が多い人気資格ランキング"),
    ("cheap", "受験料が安い資格ランキング"),
    ("high-pass", "合格率が高い資格"),
    ("hard", "合格率が低い難関資格"),
    ("high-salary", "年収が高い職業につながる資格ランキング"),
    ("study-short", "勉強時間が短い資格ランキング"),
    ("study-long", "勉強時間が長い難関資格ランキング"),
    ("cbt", "在宅・CBTで受けられる資格"),
    ("no-requirement", "受験資格なしで受けられる資格"),
    ("no-requirement-national", "受験資格なしで取れる国家資格"),
    ("national", "国家資格の一覧"),
    ("public", "公的資格の一覧"),
    ("data-available", "公式データ掲載資格の一覧"),
]

# 意図ベースのハブ（検索意図に当てる集約ページ）。掲載 slug は資格の性質に基づく編集上の選定。
HUB_INDEPENDENCE = [
    "c-3701", "c-2510", "c-2503", "c-2501", "c-2402", "c-2403", "c-2511", "c-3201",
    "c-3203", "c-2405", "c-3207", "c-3209", "c-1301", "c-1302", "c-4303", "c-4301",
    "c-4401", "c-6004", "c-2104", "c-2101", "c-2102", "c-2103", "c-2515",
]
HUB_JOB = [
    "c-3207", "c-2517", "c-3625", "c-3624", "c-1505", "c-1538", "c-4115", "c-2302",
    "c-3710", "c-3815", "c-3816", "c-3322", "c-2510", "c-3701", "c-1803", "c-2001",
    "c-2405", "c-2202",
]
HUB_REMOTE = [
    "c-1505", "c-1504", "c-1502", "c-1565", "c-1555", "c-3815", "c-3816", "c-3817",
    "c-3818", "c-3625", "c-3624", "c-2517", "c-3322", "c-2813", "c-1538",
]
HUB_TRADE = [
    "c-6809", "c-6808", "c-5818", "c-4401", "c-4303", "c-4301", "c-6004", "c-5206",
    "c-5207", "c-6702", "c-6703", "c-1315", "c-1404", "c-4115", "c-2302", "c-1907",
    "c-7110", "c-1313",
]
HUB_IT_BEGINNER = [
    "c-1538", "c-1505", "c-1504", "c-1565", "c-1502", "c-1510", "c-1503", "c-1555",
]
HUB_SENIOR = [
    "c-3207", "c-3209", "c-3210", "c-5207", "c-6703", "c-6809", "c-4401", "c-2517",
    "c-3701", "c-2510", "c-1622",
]
HUB_INDEPENDENCE_SET = set(HUB_INDEPENDENCE)
HUB_JOB_SET = set(HUB_JOB)
HUB_REMOTE_SET = set(HUB_REMOTE)
HUB_TRADE_SET = set(HUB_TRADE)
HUB_IT_BEGINNER_SET = set(HUB_IT_BEGINNER)
HUB_SENIOR_SET = set(HUB_SENIOR)

# 意図ハブのナビ（トップ・各ハブの相互リンク用）
INTENT_HUB_NAV = [
    ("independence", "独立・開業を目指せる資格"),
    ("job-hunting", "就職・転職に役立つ資格"),
    ("remote-work", "在宅・リモートワークに活かせる資格"),
    ("skilled-trade", "手に職をつけられる資格"),
    ("working-adults", "働きながら取りやすい資格"),
    ("it-beginner", "未経験からITエンジニアを目指す資格"),
    ("senior", "定年後・シニアに役立つ資格"),
]


def is_working_adult(r):
    """働きながら取りやすい資格の目安: 受験資格なし かつ（CBT/ネット試験 または 合格率40%以上）。"""
    if r.get("status") != "published" or not is_noreq(r):
        return False
    p = pass_pct(r)
    return is_cbt(r) or (p is not None and p >= 40)


def cert_tags(r):
    """目的別検索のための構造化タグ（クライアント検索JSONに搭載）。
    既存のキュレーション（意図ハブ）や客観データから機械的に導出する。"""
    s = r["slug"]
    tags = []
    # 目的（意図ハブのキュレーション集合から）
    if s in HUB_INDEPENDENCE_SET:
        tags.append("独立・開業")
    if s in HUB_JOB_SET or s in CAREERS:
        # 「活かせる仕事」が整備済み＝就職・転職に直結する資格
        tags.append("就職・転職")
    if s in HUB_REMOTE_SET:
        tags.append("在宅ワーク")
    if s in HUB_TRADE_SET:
        tags.append("手に職")
    if s in HUB_IT_BEGINNER_SET:
        tags.append("未経験からIT")
    if s in HUB_SENIOR_SET:
        tags.append("定年後・シニア")
    # 働き方・受験のしやすさ（客観データから）
    if is_noreq(r):
        tags.append("受験資格なし")
    if is_cbt(r):
        tags.append("CBT・ネット試験")
    if is_working_adult(r):
        tags.append("働きながら")
    return tags


# 比較ページの人気ペア（「A vs B」「A B どっち」「違い」系クエリに当てる）。
# (pair_slug, certA_slug, certB_slug, 固有の比較・選び方の導入文HTML)
COMPARE_PAIRS = [
    ("takken-gyoseishoshi", "c-3207", "c-3701",
     "どちらも受験資格のない人気の国家資格ですが、活かす分野が異なります。"
     "宅地建物取引士は<strong>不動産取引</strong>に特化し求人も多いのが強み、"
     "行政書士は<strong>官公庁への許認可申請など幅広い書類業務</strong>を扱い"
     "独立開業を見据えやすい資格です。難易度は一般に行政書士の方が高めです。"),
    ("gyoseishoshi-sharoshi", "c-3701", "c-2510",
     "ともに独立開業を狙える法律系国家資格です。行政書士は"
     "<strong>許認可・各種書類作成</strong>と業務範囲が広く、社会保険労務士は"
     "<strong>労働・社会保険・人事労務</strong>に専門特化します。"
     "社労士は受験資格があり、行政書士は誰でも受験できます。"),
    ("boki-2-3", "c-3624", "c-3625",
     "日商簿記の2級と3級の比較です。3級は<strong>商業簿記の基礎</strong>で"
     "経理の入門に、2級は<strong>商業簿記＋工業簿記</strong>まで広がり"
     "就職・転職で評価されやすくなります。まず3級から段階的に狙うのが定番です。"),
    ("kihonjoho-ojoho", "c-1505", "c-1504",
     "情報処理技術者試験の基本情報と応用情報の比較です。基本情報は"
     "<strong>IT基礎・開発の登竜門</strong>、応用情報は"
     "<strong>応用力・管理寄りの知識</strong>まで問う中級者向けで、"
     "難易度・評価ともに応用情報が一段上です。"),
    ("fp-2-3", "c-2516", "c-2517",
     "FP技能士の2級と3級の比較です。3級は<strong>家計・お金の基礎</strong>を"
     "学ぶ入門、2級は<strong>実務・相談業務で評価される</strong>水準で、"
     "金融・保険・不動産の仕事で活かすなら2級が目安です。"),
    ("takken-mankanshi", "c-3207", "c-3209",
     "不動産系国家資格同士の比較です。宅地建物取引士は"
     "<strong>不動産の売買・仲介</strong>に必須で求人が豊富、"
     "マンション管理士は<strong>マンション管理組合へのコンサル</strong>が中心です。"
     "求人数・汎用性では宅建が優勢です。"),
    ("mankanshi-kanrigyomu", "c-3209", "c-3210",
     "マンション管理士と管理業務主任者は試験範囲が近く同時受験も多い資格です。"
     "管理業務主任者は<strong>管理会社側で必置</strong>の実務資格、"
     "マンション管理士は<strong>管理組合側を支援</strong>するコンサル資格という違いがあります。"),
    ("shihoshoshi-gyoseishoshi", "c-2402", "c-3701",
     "司法書士と行政書士はどちらも独立できる法律系国家資格ですが、"
     "司法書士は<strong>登記・供託や簡裁訴訟代理</strong>が独占業務で難易度が高く、"
     "行政書士は<strong>許認可など官公庁書類</strong>が中心です。"),
    ("zeirishi-koninkaikeishi", "c-2503", "c-2501",
     "税理士と公認会計士はともに会計系の最高峰資格です。税理士は"
     "<strong>税務</strong>に特化し科目合格制で働きながら目指しやすく、"
     "公認会計士は<strong>監査</strong>が独占業務で大企業・監査法人が主戦場です。"),
    ("denki-2shu-1shu", "c-6809", "c-6808",
     "電気工事士の第二種と第一種の比較です。第二種は"
     "<strong>一般住宅・小規模設備</strong>、第一種は"
     "<strong>大規模なビル・工場の高圧設備</strong>まで扱えます。"
     "まず第二種から取得するのが一般的です。"),
    ("kaigofukushishi-caremane", "c-2302", "c-2308",
     "介護福祉士とケアマネジャー（介護支援専門員）の比較です。介護福祉士は"
     "<strong>現場の介護のプロ</strong>、ケアマネは"
     "<strong>ケアプラン作成・調整</strong>を担います。"
     "ケアマネは介護福祉士など実務経験を経て受験するのが一般的です。"),
    ("shakaifukushi-seishinhoken", "c-2301", "c-2307",
     "社会福祉士と精神保健福祉士はともに相談援助の国家資格です。社会福祉士は"
     "<strong>福祉全般</strong>を幅広く、精神保健福祉士は"
     "<strong>精神保健・精神障害分野</strong>に特化します。共通科目もあり"
     "ダブル取得を目指す人もいます。"),
    ("kanrieiyoshi-eiyoshi", "c-2001", "c-2002",
     "管理栄養士と栄養士の比較です。栄養士は<strong>養成施設の卒業</strong>で"
     "取得でき、管理栄養士は<strong>国家試験合格</strong>が必要な上位資格で、"
     "病院・行政・特定保健指導など活躍の幅が広がります。"),
    ("itpassport-kihonjoho", "c-1538", "c-1505",
     "ITパスポートと基本情報技術者の比較です。ITパスポートは"
     "<strong>社会人全般のITリテラシー</strong>を問う入門、基本情報は"
     "<strong>IT技術者の登竜門</strong>でより専門的です。"
     "IT職を目指すなら基本情報が目標になります。"),
    ("torokuhanbai-yakuzaishi", "c-4115", "c-1704",
     "登録販売者と薬剤師の比較です。登録販売者は"
     "<strong>第2類・第3類医薬品</strong>を扱える実務資格で受験資格がなく挑戦しやすい一方、"
     "薬剤師は<strong>6年制大学＋国家試験</strong>が必要ですべての医薬品を扱えます。"),
    ("shindanshi-sharoshi", "c-2511", "c-2510",
     "中小企業診断士と社会保険労務士の比較です。診断士は"
     "<strong>経営全般のコンサル</strong>、社労士は"
     "<strong>労務・社会保険の専門</strong>です。"
     "独占業務がある社労士に対し、診断士は名称独占で活かし方の自由度が高いのが特徴です。"),
    ("boki2-fp2", "c-3624", "c-2516",
     "就職・転職で人気の簿記2級とFP2級の比較です。簿記2級は"
     "<strong>企業の経理・会計</strong>に直結、FP2級は"
     "<strong>個人のお金・金融商品</strong>に強くなります。"
     "目指す職種（経理系か金融・保険系か）で選ぶのがおすすめです。"),
    ("sokuryoshi-sokuryoshiho", "c-1408", "c-1409",
     "測量士と測量士補の比較です。測量士補は<strong>測量の補助</strong>を行う入門、"
     "測量士は<strong>測量計画の作成</strong>まで担える上位資格です。"
     "測量士補は土地家屋調査士試験の一部免除にもつながります。"),
    ("denken3-denkikoji", "c-1205", "c-6808",
     "第三種電気主任技術者（電験三種）と第一種電気工事士の比較です。電験三種は"
     "<strong>電気設備の保安・監督</strong>、電気工事士は"
     "<strong>電気工事の施工</strong>と役割が異なります。"
     "電験三種の方が難易度は高めで、設備管理・ビルメンテで重宝されます。"),
    ("toeic-eiken", "c-3322", "c-3308",
     "TOEICと実用英語技能検定（英検）の比較です。TOEICは"
     "<strong>ビジネス英語のスコア</strong>で就職・昇進の指標に、"
     "英検は<strong>4技能の級認定</strong>で進学・教育分野に強いのが特徴です。"
     "用途に合わせて使い分けましょう。"),
    ("kangoshi-junkangoshi", "c-1803", "c-1804",
     "看護師と准看護師の比較です。看護師は<strong>国家資格</strong>、"
     "准看護師は<strong>都道府県知事免許</strong>で、養成期間や業務上の位置づけが"
     "異なります。准看護師から看護師を目指すルートもあります。"),
    ("biyoshi-riyoshi", "c-4303", "c-4301",
     "美容師と理容師の比較です。理容師は<strong>カット・顔そり（シェービング）</strong>、"
     "美容師は<strong>パーマ・カラー・セット</strong>を中心に扱います。"
     "どちらも養成施設での課程修了と国家試験合格が必要です。"),
    ("ri1gaku-sagyo", "c-1904", "c-1905",
     "理学療法士（PT）と作業療法士（OT）の比較です。理学療法士は"
     "<strong>立つ・歩くなどの基本動作の回復</strong>を、作業療法士は"
     "<strong>食事・着替えや手の作業、精神面まで含めた応用動作</strong>を支援します。"
     "対象や活躍の場が一部異なります。"),
    ("shakaifukushi-kaigofukushi", "c-2301", "c-2302",
     "社会福祉士と介護福祉士の比較です。社会福祉士は"
     "<strong>相談援助（ソーシャルワーク）</strong>の専門職、介護福祉士は"
     "<strong>現場の介護（ケアワーク）</strong>の専門職です。"
     "相談業務か直接ケアか、目指す役割で選びます。"),
    ("hoikushi-yochien", "c-2303", "c-2601",
     "保育士と幼稚園教諭の比較です。保育士は<strong>0歳〜就学前の保育</strong>"
     "（児童福祉施設など）、幼稚園教諭は<strong>3歳〜就学前の教育</strong>を担います。"
     "認定こども園では両方の資格（保育教諭）が求められる傾向です。"),
    ("kikenbutsu-ko-otsu", "c-5206", "c-5207",
     "危険物取扱者の甲種と乙種の比較です。乙種は<strong>指定の類のみ</strong>"
     "（乙4＝ガソリン等が人気）、甲種は<strong>全種類の危険物</strong>を扱え、"
     "受験には一定の要件があります。まず乙4から取得するのが定番です。"),
    ("eisei-1shu-2shu", "c-2202", "c-2203",
     "衛生管理者の第一種と第二種の比較です。第一種は<strong>全業種</strong>"
     "（製造業・建設業など有害業務を含む）、第二種は<strong>有害業務の少ない"
     "業種に限定</strong>されます。製造業などを想定するなら第一種が必要です。"),
    ("kenchiku-sekan-1-2", "c-1315", "c-1316",
     "建築施工管理技士の1級と2級の比較です。1級は<strong>大規模工事の"
     "監理技術者</strong>になれ、2級は<strong>中小規模の主任技術者</strong>が"
     "対象です。担当できる現場の規模と将来性で1級が有利です。"),
    ("doboku-sekan-1-2", "c-1404", "c-1405",
     "土木施工管理技士の1級と2級の比較です。1級は<strong>大規模な"
     "土木工事の監理技術者</strong>、2級は<strong>中小規模の主任技術者</strong>"
     "に対応します。公共工事の評価でも1級が高く扱われます。"),
    ("shindanshi-gyoseishoshi", "c-2511", "c-3701",
     "中小企業診断士と行政書士の比較です。診断士は<strong>経営コンサルティング</strong>"
     "（名称独占）、行政書士は<strong>官公庁への許認可・書類作成</strong>（独占業務）"
     "が中心です。コンサル志向か、書類・許認可業務かで選びます。"),
    ("denken3-enekan", "c-1205", "c-1603",
     "第三種電気主任技術者（電験三種）とエネルギー管理士の比較です。電験三種は"
     "<strong>電気設備の保安・監督</strong>、エネルギー管理士は"
     "<strong>工場などの省エネ・エネルギー使用の合理化</strong>が役割です。"
     "設備管理ではどちらも重宝され、両方持つ人もいます。"),
    ("boki1-zeirishi", "c-3623", "c-2503",
     "日商簿記1級と税理士の比較です。簿記1級は<strong>高度な会計知識の証明</strong>"
     "（税理士試験の税法科目の受験資格にもなる）、税理士は<strong>税務の独占業務を持つ国家資格</strong>"
     "です。経理のステップアップか、独立できる士業かで方向性が分かれます。"),
    ("itpassport-mos", "c-1538", "c-3816",
     "ITパスポートとMOS（Excel等）の比較です。ITパスポートは"
     "<strong>IT全般の基礎知識</strong>を証明する国家試験、MOSは"
     "<strong>Office製品の操作スキル</strong>を証明する民間資格です。"
     "知識の証明か、実務操作スキルかで使い分けます。"),
    ("anma-judo", "c-2101", "c-2104",
     "あん摩マッサージ指圧師と柔道整復師の比較です。あん摩マッサージ指圧師は"
     "<strong>手技による施術</strong>、柔道整復師は<strong>骨折・脱臼・打撲・"
     "捻挫などへの施術（接骨院）</strong>を行います。いずれも養成課程と国家試験が必要です。"),
    ("kanrigyomu-takken", "c-3210", "c-3207",
     "管理業務主任者と宅地建物取引士の比較です。管理業務主任者は"
     "<strong>マンション管理会社で必置</strong>、宅建士は"
     "<strong>不動産取引（売買・仲介）で必置</strong>です。"
     "試験範囲に重なりがあり、ダブル取得を狙う人もいます。"),
    ("takken-fp2", "c-3207", "c-2516",
     "就職・転職で人気の宅地建物取引士とFP2級の比較です。宅建は"
     "<strong>不動産取引</strong>に必須で求人が多く、FP2級は"
     "<strong>金融・保険・不動産・税の幅広いお金の知識</strong>が強みです。"
     "不動産業界なら宅建、金融・相談業務ならFPが目安です。"),
    ("takken-boki2", "c-3207", "c-3624",
     "人気資格の宅地建物取引士と簿記2級の比較です。宅建は"
     "<strong>不動産分野の必置資格</strong>、簿記2級は"
     "<strong>経理・会計の実務スキル</strong>です。"
     "目指す業界（不動産か経理・事務か）で選ぶのがおすすめです。"),
    ("denko2-kikenbutsu", "c-6809", "c-5207",
     "設備・ビルメンテ系で人気の第二種電気工事士と危険物取扱者（乙種）の比較です。"
     "電気工事士は<strong>電気設備の工事</strong>、危険物は"
     "<strong>ガソリンなど危険物の取扱い</strong>が対象です。"
     "ビル管理では両方を揃えると業務の幅が広がります。"),
    ("denko-denken3", "c-6809", "c-1205",
     "第二種電気工事士と第三種電気主任技術者（電験三種）の比較です。電気工事士は"
     "<strong>電気工事の施工</strong>、電験三種は<strong>電気設備の保安・監督</strong>"
     "が役割で、電験三種の方が難易度は高めです。工事から保安へとステップアップする人もいます。"),
    ("sokuryoshi-chosashi", "c-1408", "c-3203",
     "測量士と土地家屋調査士の比較です。測量士は<strong>各種測量の計画・実施</strong>、"
     "土地家屋調査士は<strong>不動産の表示登記に関する調査・測量と申請代理</strong>"
     "が独占業務です。調査士は独立開業、測量士は測量会社での活躍が中心です。"),
    ("shihoshoshi-chosashi", "c-2402", "c-3203",
     "司法書士と土地家屋調査士の比較です。どちらも不動産登記に関わりますが、"
     "司法書士は<strong>権利に関する登記（所有権・抵当権など）</strong>、"
     "土地家屋調査士は<strong>表示に関する登記（土地・建物の形状や面積）</strong>"
     "を扱います。両方取得して連携する人もいます。"),
    ("shika-eisei-gikou", "c-1907", "c-1906",
     "歯科衛生士と歯科技工士の比較です。歯科衛生士は<strong>予防処置・診療補助・"
     "保健指導</strong>で患者と接し、歯科技工士は<strong>入れ歯・被せ物などの製作</strong>"
     "を行います。人と接する仕事かものづくりかで方向性が分かれます。"),
    ("rinsho-hoshasen", "c-1901", "c-1908",
     "臨床検査技師と診療放射線技師の比較です。臨床検査技師は<strong>血液・尿などの"
     "検体検査や生理機能検査</strong>、診療放射線技師は<strong>X線・CT・MRIなどの"
     "画像検査</strong>を担当します。扱う検査領域が異なります。"),
    ("chorishi-seika", "c-4401", "c-6004",
     "調理師と製菓衛生師の比較です。調理師は<strong>飲食店・給食などの料理全般</strong>、"
     "製菓衛生師は<strong>洋菓子・和菓子・パンの製造（製菓・製パン）</strong>の専門資格です。"
     "料理人かパティシエ・製菓職人かで選びます。"),
    ("shisho-gakugeiin", "c-2701", "c-2703",
     "司書と学芸員の比較です。司書は<strong>図書館</strong>で資料の収集・整理・"
     "提供を、学芸員は<strong>博物館・美術館</strong>で資料の収集・保存・展示・研究を"
     "担います。働く施設と扱う対象が異なります。"),
    ("nesupe-sc", "c-1502", "c-1565",
     "ネットワークスペシャリストと情報処理安全確保支援士（登録セキスペ）の比較です。"
     "ネスペは<strong>ネットワーク設計・構築の専門</strong>、支援士は"
     "<strong>情報セキュリティの専門（唯一の士業系IT国家資格）</strong>です。"
     "インフラ志向かセキュリティ志向かで選びます。"),
    ("kangoshi-kaigofukushi", "c-1803", "c-2302",
     "看護師と介護福祉士の比較です。看護師は<strong>医療行為・診療の補助</strong>"
     "が中心、介護福祉士は<strong>日常生活の介護・自立支援</strong>が中心です。"
     "医療寄りか生活支援寄りか、目指すケアの方向で選びます。"),
    ("career-sharoshi", "c-3112", "c-2510",
     "キャリアコンサルタントと社会保険労務士の比較です。キャリコンは"
     "<strong>個人のキャリア相談・支援</strong>、社労士は"
     "<strong>企業の労務・社会保険の手続きと相談（独占業務あり）</strong>が中心です。"
     "人材・就職支援か、労務の専門家かで方向性が分かれます。"),
    ("boiler-1-2", "c-6702", "c-6703",
     "ボイラー技士の1級と2級の比較です。2級は<strong>小規模ボイラーの取扱い</strong>"
     "から始められ、1級は<strong>より大規模なボイラーの取扱作業主任者</strong>に"
     "なれます。ビル設備管理ではまず2級から取得するのが一般的です。"),
    ("ikkyu-kenchikushi-sekan", "c-1301", "c-1315",
     "一級建築士と1級建築施工管理技士の比較です。建築士は<strong>建物の設計・"
     "工事監理</strong>、施工管理技士は<strong>工事現場の施工管理（工程・品質・安全）</strong>"
     "が役割です。設計側か現場の管理側かで選びます。"),
    ("boki3-fp3", "c-3625", "c-2517",
     "入門人気の簿記3級とFP3級の比較です。簿記3級は<strong>経理・会計の基礎</strong>、"
     "FP3級は<strong>家計・お金の基礎知識</strong>が身につきます。"
     "経理・事務を目指すなら簿記、保険・金融や生活のお金ならFPが入口です。"),
]

# slug → [(pair_slug, 相手slug)]（詳細ページから比較ページへの相互リンク用）
COMPARE_INDEX = {}
for _ps, _a, _b, _ in COMPARE_PAIRS:
    COMPARE_INDEX.setdefault(_a, []).append((_ps, _b))
    COMPARE_INDEX.setdefault(_b, []).append((_ps, _a))

# main() で設定（詳細→比較リンクの表示名・存在判定に使用）
NAME_BY_SLUG = {}
INDEXABLE_SLUGS = set()
# category → [(slug, name), ...]（同分野の関連資格を静的生成するための索引。main()で投入）
CERTS_BY_CATEGORY = {}


# 散布図・バブルで既定ラベルを出す代表資格（slug → 短い表示名）
CHART_LABEL_SLUGS = {
    "c-1538": "ITパスポート", "c-3207": "宅建", "c-3625": "簿記3級",
    "c-1505": "基本情報", "c-3701": "行政書士", "c-2510": "社労士",
    "c-2501": "公認会計士", "c-1803": "看護師", "c-5207": "危険物乙",
    "c-2511": "中小企業診断士", "c-1701": "医師", "c-2516": "FP2級",
}


def _chart_point(r, x, y, radius, cls, tip, fill=None):
    """散布図の1点をリンク＋ツールチップ付きで描く。代表資格には名前ラベルの座標も返す。
    戻り値: (点のSVG, ラベル座標 (x, y, 名前) または None)。ラベルは _place_labels で
    重なりを避けて最前面に配置する。"""
    fill_attr = f' fill="{fill}"' if fill else ""
    tip_txt = f'{r["name"]}{tip}'
    dot = (f'<a href="c/{esc(r["slug"])}.html" class="chart-pt" aria-label="{esc(r["name"])}"'
           f' data-tip="{esc(tip_txt)}">'
           f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" class="{cls}"{fill_attr}/>'
           f'<title>{esc(tip_txt)}</title></a>')
    short = CHART_LABEL_SLUGS.get(r["slug"])
    return dot, ((x, y, short) if short else None)


def _place_labels(label_pts, px0, px1):
    """代表資格の名前ラベルを、描画域に収めつつ互いの重なりを避けて配置する。
    右端に近い点はラベルを点の左側（text-anchor:end）に、左端に寄り過ぎる場合は
    右へずらしてクリップを防ぐ。重なる場合は後発ラベルを間引く。
    label_pts: [(x, y, 名前), ...]（描きたい優先度の高い順）。戻り値: SVG文字列のリスト。"""
    CH = 12.5  # 全角1文字あたりの推定幅(px)
    LH = 15    # ラベルの推定高さ(px)
    out, placed = [], []
    for x, y, text in label_pts:
        w = len(text) * CH
        # 右端に収まらなければ点の左側に描く
        if x + 6 + w > px1:
            anc, lx = "end", x - 7
            box_l, box_r = lx - w, lx
        else:
            anc, lx = "start", x + 7
            box_l, box_r = lx, lx + w
        # 左端クリップ防止
        if box_l < px0:
            shift = px0 - box_l
            lx += shift
            box_l += shift
            box_r += shift
        ly = y - 6
        box = (box_l, box_r, ly - LH, ly)
        if any(not (box[1] < b[0] or box[0] > b[1] or box[3] < b[2] or box[2] > b[3])
               for b in placed):
            continue
        placed.append(box)
        out.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anc}" '
                   f'class="chart-plabel">{esc(text)}</text>')
    return out


def _difficulty_matrix_svg(pub, popular_slugs):
    """学習時間 × 合格率 の散布図（難易度マトリクス）をインラインSVGで描く。
    外部ライブラリなし。X=学習時間(対数)・Y=合格率。データのある公開資格のみ。"""
    pts = []
    for r in pub:
        hr = study_hours_max(r["slug"])
        pp = pass_pct(r)
        if hr is None or pp is None or hr <= 0:
            continue
        pts.append((r, float(hr), float(pp), r["slug"] in (popular_slugs or set())))
    if len(pts) < 10:
        return ""
    W, H = 1000, 580
    ML, MR, MT, MB = 62, 24, 24, 52
    px0, px1 = ML, W - MR
    py0, py1 = MT, H - MB
    x_ticks = [10, 30, 100, 300, 1000]
    lo_l, hi_l = math.log10(10), math.log10(1200)

    def xpos(hr):
        v = max(lo_l, min(hi_l, math.log10(hr)))
        return px0 + (v - lo_l) / (hi_l - lo_l) * (px1 - px0)

    def ypos(pp):
        v = max(0.0, min(100.0, pp))
        return py1 - v / 100.0 * (py1 - py0)

    parts = [f'<svg class="diff-matrix" viewBox="0 0 {W} {H}" role="group" '
             f'aria-label="学習時間と合格率による資格難易度の散布図">']
    # 象限の目安ガイド（学習時間100h・合格率50%）
    gx, gy = xpos(100), ypos(50)
    parts.append(f'<line x1="{gx:.0f}" y1="{py0}" x2="{gx:.0f}" y2="{py1}" class="dm-guide"/>')
    parts.append(f'<line x1="{px0}" y1="{gy:.0f}" x2="{px1}" y2="{gy:.0f}" class="dm-guide"/>')
    # Y軸グリッド＋ラベル（合格率）
    for pv in (0, 20, 40, 60, 80, 100):
        yy = ypos(pv)
        parts.append(f'<line x1="{px0}" y1="{yy:.0f}" x2="{px1}" y2="{yy:.0f}" class="dm-grid"/>')
        parts.append(f'<text x="{px0-8}" y="{yy+4:.0f}" class="dm-axis dm-axis--y">{pv}</text>')
    # X軸グリッド＋ラベル（学習時間・対数）
    for xv in x_ticks:
        xx = xpos(xv)
        parts.append(f'<line x1="{xx:.0f}" y1="{py0}" x2="{xx:.0f}" y2="{py1}" class="dm-grid"/>')
        parts.append(f'<text x="{xx:.0f}" y="{py1+18}" class="dm-axis dm-axis--x">{xv}h</text>')
    # 象限ラベル
    quad = [(px0+6, py0+16, 'start', '狙い目（短時間・受かりやすい）'),
            (px1-6, py0+16, 'end', '王道（時間はかかるが受かる）'),
            (px0+6, py1-8, 'start', '一発勝負（短時間・低合格率）'),
            (px1-6, py1-8, 'end', '難関（長時間・低合格率）')]
    for qx, qy, anc, label in quad:
        parts.append(f'<text x="{qx:.0f}" y="{qy:.0f}" text-anchor="{anc}" class="dm-quad">{esc(label)}</text>')
    # 点（人気資格は強調）。各点はリンク＋ツールチップ、代表資格は名前ラベル。
    labels = []
    for r, hr, pp, is_pop in sorted(pts, key=lambda t: t[3]):
        x, y = xpos(hr), ypos(pp)
        cls = "dm-dot dm-dot--pop" if is_pop else "dm-dot"
        rad = 4.5 if is_pop else 3
        tip = f'（学習{int(hr)}時間・合格率{pp:.0f}%）'
        dot, lab = _chart_point(r, x, y, rad, cls, tip)
        parts.append(dot)
        if lab:
            labels.append(lab)
    parts.extend(_place_labels(labels, px0, px1))
    # 軸タイトル
    parts.append(f'<text x="{(px0+px1)/2:.0f}" y="{H-6}" text-anchor="middle" class="dm-title">学習時間（時間・対数目盛）</text>')
    parts.append(f'<text x="14" y="{(py0+py1)/2:.0f}" text-anchor="middle" class="dm-title" '
                 f'transform="rotate(-90 14 {(py0+py1)/2:.0f})">合格率（％）</text>')
    parts.append('</svg>')
    return (f'<div class="diff-matrix-wrap" tabindex="0">{"".join(parts)}</div>'
            f'<p class="dm-legend"><span class="dm-key dm-key--pop"></span>受験者数の多い資格'
            f'　<span class="dm-key"></span>その他　'
            f'<span class="muted">／ 点をタップ・クリックすると資格ページへ。学習時間は編集部調べの目安（非公式）、'
            f'合格率は公表値。点は両データのある公開資格 {len(pts):,} 件。</span>'
            f'<span class="scroll-hint">← 横スクロールで全体を表示 →</span></p>')


def _cospa_scatter_svg(pub, popular_slugs):
    """コスパ散布図: X=難易度偏差値・Y=想定年収上限。左上（低難易度×高年収）が狙い目。"""
    pts = []
    for r in pub:
        hn = (DIFFICULTY_RANK.get(r["slug"], {}) or {}).get("hensa")
        cs = cert_salary(r["slug"])
        if hn is None or not cs:
            continue
        pts.append((r, hn, cs[0], r["slug"] in (popular_slugs or set())))
    if len(pts) < 10:
        return ""
    W, H = 1000, 580
    ML, MR, MT, MB = 66, 24, 24, 52
    px0, px1, py0, py1 = ML, W - MR, MT, H - MB
    xlo, xhi, ylo, yhi = 25, 75, 300, 2000

    def xpos(v):
        return px0 + (max(xlo, min(xhi, v)) - xlo) / (xhi - xlo) * (px1 - px0)

    def ypos(v):
        return py1 - (max(ylo, min(yhi, v)) - ylo) / (yhi - ylo) * (py1 - py0)

    parts = [f'<svg class="chart-svg" viewBox="0 0 {W} {H}" role="group" '
             'aria-label="難易度偏差値と想定年収の散布図（コスパ）">']
    zx, zy = xpos(50), ypos(800)
    parts.append(f'<rect x="{px0}" y="{py0}" width="{zx-px0:.0f}" height="{zy-py0:.0f}" class="chart-zone"/>')
    parts.append(f'<text x="{px0+8}" y="{py0+16}" class="chart-zone-label">狙い目（低難易度・高年収）</text>')
    for yv in (300, 600, 900, 1200, 1500, 1800):
        yy = ypos(yv)
        parts.append(f'<line x1="{px0}" y1="{yy:.0f}" x2="{px1}" y2="{yy:.0f}" class="dm-grid"/>')
        parts.append(f'<text x="{px0-8}" y="{yy+4:.0f}" class="dm-axis dm-axis--y">{yv}</text>')
    for xv in (30, 40, 50, 60, 70):
        xx = xpos(xv)
        parts.append(f'<line x1="{xx:.0f}" y1="{py0}" x2="{xx:.0f}" y2="{py1}" class="dm-grid"/>')
        parts.append(f'<text x="{xx:.0f}" y="{py1+18}" class="dm-axis dm-axis--x">{xv}</text>')
    labels = []
    for r, hn, sal, ip in sorted(pts, key=lambda t: t[3]):
        x, y = xpos(hn), ypos(sal)
        cls = "dm-dot dm-dot--pop" if ip else "dm-dot"
        rad = 4.5 if ip else 3
        tip = f'（難易度偏差値{hn}・想定年収{sal:,}万円）'
        dot, lab = _chart_point(r, x, y, rad, cls, tip)
        parts.append(dot)
        if lab:
            labels.append(lab)
    parts.extend(_place_labels(labels, px0, px1))
    parts.append(f'<text x="{(px0+px1)/2:.0f}" y="{H-6}" text-anchor="middle" class="dm-title">難易度偏差値（右ほど難関）</text>')
    parts.append(f'<text x="16" y="{(py0+py1)/2:.0f}" text-anchor="middle" class="dm-title" '
                 f'transform="rotate(-90 16 {(py0+py1)/2:.0f})">想定年収の上限（万円）</text>')
    parts.append('</svg>')
    return (f'<div class="diff-matrix-wrap" tabindex="0">{"".join(parts)}</div>'
            f'<p class="dm-legend"><span class="dm-key dm-key--pop"></span>受験者数の多い資格'
            f'　<span class="dm-key"></span>その他　'
            f'<span class="muted">／ 点をタップ・クリックで資格ページへ。想定年収・難易度偏差値はいずれも編集部の目安（非公式）。'
            f'点は両データのある公開資格 {len(pts):,} 件。</span>'
            f'<span class="scroll-hint">← 横スクロールで全体を表示 →</span></p>')


def _field_range_svg(pub, min_n=6):
    """分野別の難易度偏差値レンジ（最小〜最大＋中央値）を横棒で表示。"""
    from collections import defaultdict
    groups = defaultdict(list)
    for r in pub:
        hn = (DIFFICULTY_RANK.get(r["slug"], {}) or {}).get("hensa")
        if hn is not None:
            groups[r["major_category"]].append(hn)
    rows = []
    for mj, vals in groups.items():
        if not mj or len(vals) < min_n:
            continue
        vals.sort()
        med = vals[len(vals) // 2]
        rows.append((mj, vals[0], vals[-1], med, len(vals)))
    if not rows:
        return ""
    rows.sort(key=lambda t: -t[3])
    W = 1000
    ML, MR, MT = 210, 56, 10
    row_h = 28
    H = MT + len(rows) * row_h + 26
    px0, px1 = ML, W - MR
    lo, hi = 25, 75

    def xpos(v):
        return px0 + (max(lo, min(hi, v)) - lo) / (hi - lo) * (px1 - px0)

    parts = [f'<svg class="chart-svg chart-range" viewBox="0 0 {W} {H}" role="img" '
             'aria-label="分野別の難易度偏差値レンジ">']
    for xv in (30, 40, 50, 60, 70):
        xx = xpos(xv)
        parts.append(f'<line x1="{xx:.0f}" y1="{MT}" x2="{xx:.0f}" y2="{MT+len(rows)*row_h}" class="dm-grid"/>')
        parts.append(f'<text x="{xx:.0f}" y="{MT+len(rows)*row_h+16}" class="dm-axis dm-axis--x">{xv}</text>')
    for i, (mj, vmin, vmax, med, n) in enumerate(rows):
        y = MT + i * row_h + row_h / 2
        parts.append(f'<text x="{ML-10}" y="{y+4:.0f}" class="range-label">{esc(mj)}</text>')
        parts.append(f'<line x1="{xpos(vmin):.1f}" y1="{y:.0f}" x2="{xpos(vmax):.1f}" y2="{y:.0f}" class="range-bar"/>')
        parts.append(f'<circle cx="{xpos(med):.1f}" cy="{y:.0f}" r="4" class="range-med"/>')
        parts.append(f'<text x="{px1+6}" y="{y+4:.0f}" class="range-n">{n}件</text>')
    parts.append('</svg>')
    return (f'<div class="diff-matrix-wrap" tabindex="0">{"".join(parts)}</div>'
            '<p class="dm-legend"><span class="dm-key dm-key--line"></span>最小〜最大　'
            '<span class="dm-key dm-key--med"></span>中央値　'
            '<span class="muted">／ 難易度偏差値は編集部の目安。掲載数が一定以上の分野のみ表示。</span>'
            '<span class="scroll-hint">← 横スクロールで全体を表示 →</span></p>')


def _bar_chart_svg(cats, title, x_title, aria):
    """(ラベル, 件数) の縦棒グラフ。"""
    if not cats:
        return ""
    W, H = 1000, 360
    ML, MR, MT, MB = 50, 18, 18, 56
    px0, px1, py0, py1 = ML, W - MR, MT, H - MB
    mx = max(c for _, c in cats) or 1
    n = len(cats)
    slot = (px1 - px0) / n
    bw = slot * 0.62
    parts = [f'<svg class="chart-svg" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}">']
    for g in (0, 0.25, 0.5, 0.75, 1.0):
        yy = py1 - g * (py1 - py0)
        parts.append(f'<line x1="{px0}" y1="{yy:.0f}" x2="{px1}" y2="{yy:.0f}" class="dm-grid"/>')
        parts.append(f'<text x="{px0-6}" y="{yy+4:.0f}" class="dm-axis dm-axis--y">{int(mx*g)}</text>')
    for i, (label, c) in enumerate(cats):
        x = px0 + i * slot + (slot - bw) / 2
        h = (c / mx) * (py1 - py0)
        parts.append(f'<rect x="{x:.1f}" y="{py1-h:.1f}" width="{bw:.1f}" height="{h:.1f}" class="bar-rect"/>')
        parts.append(f'<text x="{x+bw/2:.1f}" y="{py1-h-5:.1f}" text-anchor="middle" class="bar-val">{c}</text>')
        parts.append(f'<text x="{x+bw/2:.1f}" y="{py1+16:.0f}" text-anchor="middle" class="dm-axis dm-axis--x">{esc(label)}</text>')
    parts.append(f'<text x="{(px0+px1)/2:.0f}" y="{H-6}" text-anchor="middle" class="dm-title">{esc(x_title)}</text>')
    parts.append('</svg>')
    return f'<div class="diff-matrix-wrap" tabindex="0">{"".join(parts)}</div>'


def _bubble_svg(pub):
    """バブルチャート: X=学習時間(対数)・Y=想定年収・径=受験者数・色=区分。"""
    pts = []
    for r in pub:
        hr = study_hours_max(r["slug"])
        cs = cert_salary(r["slug"])
        ap = applicants_num(r)
        if hr is None or not cs or ap is None or hr <= 0:
            continue
        pts.append((r, float(hr), cs[0], ap))
    if len(pts) < 8:
        return ""
    W, H = 1000, 580
    ML, MR, MT, MB = 66, 24, 24, 52
    px0, px1, py0, py1 = ML, W - MR, MT, H - MB
    lo_l, hi_l = math.log10(10), math.log10(1200)
    ylo, yhi = 300, 2000
    color = {"国家": "var(--accent)", "公的": "#0b7a3b", "民間": "#b8860b"}

    def xpos(hr):
        return px0 + (max(lo_l, min(hi_l, math.log10(hr))) - lo_l) / (hi_l - lo_l) * (px1 - px0)

    def ypos(v):
        return py1 - (max(ylo, min(yhi, v)) - ylo) / (yhi - ylo) * (py1 - py0)

    def rad(ap):
        return 4 + min(18, (ap / 100000.0) ** 0.5 * 18)

    parts = [f'<svg class="chart-svg" viewBox="0 0 {W} {H}" role="group" '
             'aria-label="学習時間・想定年収・受験者数のバブルチャート">']
    for yv in (300, 600, 900, 1200, 1500, 1800):
        yy = ypos(yv)
        parts.append(f'<line x1="{px0}" y1="{yy:.0f}" x2="{px1}" y2="{yy:.0f}" class="dm-grid"/>')
        parts.append(f'<text x="{px0-8}" y="{yy+4:.0f}" class="dm-axis dm-axis--y">{yv}</text>')
    for xv in (10, 30, 100, 300, 1000):
        xx = xpos(xv)
        parts.append(f'<line x1="{xx:.0f}" y1="{py0}" x2="{xx:.0f}" y2="{py1}" class="dm-grid"/>')
        parts.append(f'<text x="{xx:.0f}" y="{py1+18}" class="dm-axis dm-axis--x">{xv}h</text>')
    labels = []
    for r, hr, sal, ap in sorted(pts, key=lambda t: -t[3]):
        c = color.get(r["type"], "var(--muted)")
        tip = f'（学習{int(hr)}時間・想定年収{sal:,}万円・受験者数{ap:,}）'
        dot, lab = _chart_point(r, xpos(hr), ypos(sal), f"{rad(ap):.1f}", "bubble-dot", tip, fill=c)
        parts.append(dot)
        if lab:
            labels.append(lab)
    parts.extend(_place_labels(labels, px0, px1))
    parts.append(f'<text x="{(px0+px1)/2:.0f}" y="{H-6}" text-anchor="middle" class="dm-title">学習時間（時間・対数目盛）</text>')
    parts.append(f'<text x="16" y="{(py0+py1)/2:.0f}" text-anchor="middle" class="dm-title" '
                 f'transform="rotate(-90 16 {(py0+py1)/2:.0f})">想定年収の上限（万円）</text>')
    parts.append('</svg>')
    return (f'<div class="diff-matrix-wrap" tabindex="0">{"".join(parts)}</div>'
            '<p class="dm-legend"><span class="dm-key" style="background:var(--accent);opacity:.55"></span>国家'
            '　<span class="dm-key" style="background:#0b7a3b;opacity:.55"></span>公的'
            '　<span class="dm-key" style="background:#b8860b;opacity:.55"></span>民間'
            f'　<span class="muted">／ 円をタップ・クリックで資格ページへ。円の大きさ＝受験者数。学習時間・想定年収は編集部の目安。'
            f'点は3データの揃う公開資格 {len(pts):,} 件。</span>'
            f'<span class="scroll-hint">← 横スクロールで全体を表示 →</span></p>')


def _ease_score(row):
    """受験しやすさスコア（0〜100）: 受験資格なし・CBT・実施頻度から算出。常に計算可能。"""
    tags = set(cert_tags(row) or [])
    s = 35
    if "受験資格なし" in tags or re.search(r"(なし|不問|制限なし)", row.get("eligibility", "") or ""):
        s += 35
    if "CBT・ネット試験" in tags or re.search(r"CBT|ネット", row.get("exam_format", "") or ""):
        s += 20
    if re.search(r"通年|随時|年[3-9]回|年複数", row.get("frequency", "") or ""):
        s += 10
    return max(0, min(100, s))


def _radar_values(row):
    """資格の特性レーダー5軸（各0〜100、データ無しは None）。"""
    hn = (DIFFICULTY_RANK.get(row["slug"], {}) or {}).get("hensa")
    hr = study_hours_max(row["slug"])
    pp = pass_pct(row)
    cs = cert_salary(row["slug"])
    v_diff = None if hn is None else max(0, min(100, (hn - 25) / 50 * 100))
    v_study = None if not hr else max(0, min(100, (math.log10(hr) - 1) / (math.log10(1200) - 1) * 100))
    v_pass = None if pp is None else max(0, min(100, pp))
    v_sal = None if not cs else max(0, min(100, (cs[0] - 300) / (1500 - 300) * 100))
    return [("難易度", v_diff), ("学習量", v_study), ("合格率", v_pass),
            ("受験しやすさ", _ease_score(row)), ("年収期待", v_sal)]


def _cert_radar_svg(row):
    """個別資格の特性レーダーチャート（5軸）。データが4軸以上揃う場合のみ描画。"""
    axes = _radar_values(row)
    have = sum(1 for _, v in axes if v is not None)
    if have < 4:
        return ""
    W = H = 300
    cx, cy, R, n = W / 2, H / 2 + 4, 100, len(axes)

    def pt(i, frac):
        ang = -math.pi / 2 + i * 2 * math.pi / n
        return (cx + R * frac * math.cos(ang), cy + R * frac * math.sin(ang))

    parts = [f'<svg class="radar-svg" viewBox="-36 0 {W + 72} {H}" role="img" '
             f'aria-label="{esc(row["name"])}の特性レーダーチャート">']
    for g in (0.25, 0.5, 0.75, 1.0):
        pp = " ".join(f"{pt(i, g)[0]:.1f},{pt(i, g)[1]:.1f}" for i in range(n))
        parts.append(f'<polygon points="{pp}" class="radar-ring"/>')
    for i, (label, _v) in enumerate(axes):
        ex, ey = pt(i, 1.0)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{ex:.1f}" y2="{ey:.1f}" class="radar-spoke"/>')
        lx, ly = pt(i, 1.16)
        anc = "middle"
        if lx > cx + 8:
            anc = "start"
        elif lx < cx - 8:
            anc = "end"
        parts.append(f'<text x="{lx:.1f}" y="{ly+4:.1f}" text-anchor="{anc}" class="radar-label">{esc(label)}</text>')
    dpts = " ".join(f"{pt(i, (v or 0)/100)[0]:.1f},{pt(i, (v or 0)/100)[1]:.1f}"
                    for i, (_l, v) in enumerate(axes))
    parts.append(f'<polygon points="{dpts}" class="radar-area"/>')
    for i, (_l, v) in enumerate(axes):
        x, y = pt(i, (v or 0) / 100)
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" class="radar-dot"/>')
    parts.append('</svg>')
    note = ('' if have == n else
            '<p class="radar-note muted">※データのある指標のみで作図（不足指標は0）。</p>')
    return (f'<div class="radar-wrap">{"".join(parts)}</div>{note}')


def _cert_diff_block(row):
    """資格あり／なしで仕事内容・給与がどう変わるかの比較ブロック（cert_diff.csv 掲載資格のみ）。"""
    d = CERT_DIFF.get(row["slug"])
    if not d:
        return ""
    without_items = [f'<li class="diff-x">{esc(d["without"])}</li>']
    with_items = [f'<li class="diff-o">{esc(d["with_role"])}</li>']
    if d["allowance"]:
        without_items.append('<li class="diff-x">この資格による資格手当は付かない</li>')
        with_items.append(f'<li class="diff-o">資格手当の目安：<strong>{esc(d["allowance"])}</strong></li>')
    cs = cert_salary(row["slug"])
    if cs:
        with_items.append('<li class="diff-o">想定年収の目安：<strong>'
                          f'{esc(cs[2])}</strong>（{esc(cs[1])}）</li>')
    kind = d["kind"]
    note = d["note"]
    return (
        '<section class="detail-section detail-section--diff" aria-labelledby="diff-h">'
        '<h2 class="detail-section-title" id="diff-h">資格あり／なしでどう変わる？</h2>'
        f'<p class="diff-kind"><span class="diff-kind-badge">{esc(kind)}</span></p>'
        '<div class="diff-cols">'
        '<div class="diff-col diff-col--without"><div class="diff-col-head">資格なしの場合</div>'
        f'<ul class="diff-list">{"".join(without_items)}</ul></div>'
        '<div class="diff-col diff-col--with"><div class="diff-col-head">資格ありの場合</div>'
        f'<ul class="diff-list">{"".join(with_items)}</ul></div>'
        '</div>'
        f'<p class="muted diff-note">{esc(note)} '
        '資格手当・想定年収は公開情報をもとにした編集部の目安（非公式）で、企業・地域・経験・雇用形態により'
        '大きく異なります。独占業務・必置などの制度は各根拠法令・公式情報をご確認ください。</p>'
        '</section>')


CHART_TOOLTIP_JS = """<script>
(function(){
  var tip=document.createElement('div');tip.className='chart-tooltip';tip.setAttribute('role','status');tip.style.display='none';document.body.appendChild(tip);
  function place(cx,cy){
    tip.style.display='block';
    var w=tip.offsetWidth,h=tip.offsetHeight,pad=14,x=cx+pad,y=cy+pad;
    if(x+w>window.innerWidth-6)x=cx-w-pad; if(x<6)x=6;
    if(y+h>window.innerHeight-6)y=cy-h-pad; if(y<6)y=6;
    tip.style.left=x+'px';tip.style.top=y+'px';
  }
  function hide(){tip.style.display='none';}
  document.addEventListener('mousemove',function(e){
    var a=e.target.closest?e.target.closest('.chart-pt'):null;
    if(!a){hide();return;}
    var t=a.getAttribute('data-tip'); if(!t){hide();return;}
    tip.textContent=t; place(e.clientX,e.clientY);
  });
  document.addEventListener('mouseleave',hide);
  // タッチ端末: 点をタップした瞬間に名称を表示（その後リンク遷移）
  document.addEventListener('touchstart',function(e){
    var a=e.target.closest?e.target.closest('.chart-pt'):null;
    if(!a)return;
    var t=a.getAttribute('data-tip'); if(!t)return;
    var to=e.touches&&e.touches[0]; if(!to)return;
    tip.textContent=t; place(to.clientX,to.clientY);
    setTimeout(hide,1600);
  },{passive:true});
})();
</script>"""


def build_stats_page(indexable, popular_slugs=None):
    """資格データの集計・統計ページ（被リンク資産＋内部リンクハブ）。

    公開資格の実データのみを集計（捏造なし）。受験料・合格率・受験者数の
    平均/中央値/分布や、分野・区分別の件数をまとめる。引用されやすい一次集計。
    """
    import statistics as _st
    pub = [r for r in indexable if r["status"] == "published"]
    n_pub = len(pub)
    n_idx = sum(1 for r in pub if is_indexable_detail(r))

    def _median(xs):
        return int(_st.median(xs)) if xs else None

    fees = [fee_yen(r) for r in pub if fee_yen(r) is not None]
    rates = [pass_pct(r) for r in pub if pass_pct(r) is not None]
    apps = [(r["name"], r["slug"], applicants_num(r)) for r in pub
            if applicants_num(r) is not None]

    # 区分別・分野別の件数
    from collections import Counter
    by_type = Counter(r["type"] for r in pub)
    by_major = Counter(r["major_category"] for r in pub)
    n_national = by_type.get("国家", 0)
    n_noreq = sum(1 for r in pub if is_noreq(r))
    n_cbt = sum(1 for r in pub if is_cbt(r))

    def stat_card(label, value, note=""):
        note_h = f'<span class="stat-note">{esc(note)}</span>' if note else ""
        return (f'<div class="stat-card"><span class="stat-val">{esc(str(value))}</span>'
                f'<span class="stat-label">{esc(label)}</span>{note_h}</div>')

    cards = [
        stat_card("掲載資格数", f"{len(indexable):,}件", "国内の資格を横断収録"),
        stat_card("情報整備済み", f"{n_pub:,}件", "公式一次情報で整備"),
    ]
    if fees:
        cards.append(stat_card("受験料の中央値", f"{_median(fees):,}円",
                               f"最安{min(fees):,}円〜最高{max(fees):,}円"))
    if rates:
        cards.append(stat_card("公表合格率の平均", f"{round(_st.mean(rates),1)}%",
                               f"{len(rates)}件の公表値より"))
    cards.append(stat_card("受験資格なしの資格", f"{n_noreq:,}件", "誰でも受験できる"))
    cards.append(stat_card("CBT・ネット試験対応", f"{n_cbt:,}件", "在宅・テストセンター受験"))

    # 区分別テーブル
    type_rows = "".join(
        f"<tr><th>{esc(t)}資格</th><td>{by_type.get(t,0):,}件</td></tr>"
        for t in ("国家", "公的", "民間") if by_type.get(t))
    # 分野別テーブル（多い順）
    major_rows = "".join(
        f'<tr><th><a href="bunya/{esc(MAJOR_SLUGS.get(m, "other"))}.html">{esc(m)}</a></th>'
        f"<td>{c:,}件</td></tr>"
        for m, c in by_major.most_common())

    # 難易度マトリクス（散布図）と難易度偏差値ランキング
    matrix_svg = _difficulty_matrix_svg(pub, popular_slugs)
    hensa_ranked = sorted(
        (r for r in pub if (DIFFICULTY_RANK.get(r["slug"], {}) or {}).get("hensa")),
        key=lambda r: (-DIFFICULTY_RANK[r["slug"]]["hensa"], r["name"]))[:15]
    hensa_rows = "".join(
        f'<tr><td class="stat-hensa">{DIFFICULTY_RANK[r["slug"]]["hensa"]}</td>'
        f'<th><a href="c/{esc(r["slug"])}.html">{esc(r["name"])}</a></th>'
        f'<td>{esc(pass_rate_display(r["pass_rate"]) or "—")}</td></tr>'
        for r in hensa_ranked)
    matrix_section = (
        '<h2>難易度マトリクス（学習時間 × 合格率）</h2>'
        '<p class="stats-sec-lead">合格に必要な学習時間の目安（横軸・対数）と公表合格率（縦軸）で'
        '資格を配置した散布図です。左上ほど「短時間で受かりやすい」、右下ほど「時間がかかり合格率も'
        '低い難関」の傾向を表します。</p>'
        + matrix_svg) if matrix_svg else ""

    # コスパ散布図（難易度偏差値 × 想定年収）
    cospa_svg = _cospa_scatter_svg(pub, popular_slugs)
    cospa_section = (
        '<h2>コスパ散布図（難易度 × 想定年収）</h2>'
        '<p class="stats-sec-lead">難易度偏差値（横軸）と、その資格が活かせる職業の想定年収の上限（縦軸）で'
        '資格を配置しました。左上の色つきゾーンは「難易度が低いのに想定年収が高い」＝コスパの良い狙い目の'
        '傾向を示します。いずれも編集部の目安（非公式）です。</p>'
        + cospa_svg) if cospa_svg else ""

    # 分野別 難易度偏差値レンジ
    range_svg = _field_range_svg(pub)
    range_section = (
        '<h2>分野別の難易度レンジ</h2>'
        '<p class="stats-sec-lead">分野ごとの難易度偏差値の最小〜最大と中央値です。'
        '同じ分野でも入門級から難関まで幅があることが分かります。</p>'
        + range_svg) if range_svg else ""

    # 合格率・学習時間のヒストグラム
    pass_bins = [(0, 20, "〜20"), (20, 40, "20-40"), (40, 60, "40-60"),
                 (60, 80, "60-80"), (80, 101, "80〜")]
    pc = [0] * len(pass_bins)
    for r in pub:
        v = pass_pct(r)
        if v is None:
            continue
        for i, (lo, hi, _l) in enumerate(pass_bins):
            if lo <= v < hi:
                pc[i] += 1
                break
    pass_hist = _bar_chart_svg([(l, pc[i]) for i, (_a, _b, l) in enumerate(pass_bins)],
                               "", "公表合格率（％）の分布", "公表合格率の分布")
    study_bins = [(0, 50, "〜50"), (50, 100, "50-100"), (100, 300, "100-300"),
                  (300, 1000, "300-1000"), (1000, 10 ** 9, "1000〜")]
    sc = [0] * len(study_bins)
    for r in pub:
        v = study_hours_max(r["slug"])
        if v is None:
            continue
        for i, (lo, hi, _l) in enumerate(study_bins):
            if lo <= v < hi:
                sc[i] += 1
                break
    study_hist = _bar_chart_svg([(l, sc[i]) for i, (_a, _b, l) in enumerate(study_bins)],
                                "", "学習時間の目安（時間）の分布", "学習時間の分布")
    hist_section = (
        '<h2>合格率・学習時間の分布</h2>'
        '<p class="stats-sec-lead">掲載資格の公表合格率と、学習時間の目安の分布です。相場観の目安に。</p>'
        '<h3 class="stats-sub">公表合格率の分布（％）</h3>' + pass_hist
        + '<h3 class="stats-sub">学習時間の目安の分布（時間）</h3>' + study_hist
    ) if (pass_hist or study_hist) else ""

    # バブルチャート（学習時間 × 年収 × 受験者数 × 区分）
    bubble_svg = _bubble_svg(pub)
    bubble_section = (
        '<h2>学習時間 × 年収 × 人気（バブルチャート）</h2>'
        '<p class="stats-sec-lead">横軸＝学習時間（対数）、縦軸＝想定年収の上限、円の大きさ＝受験者数、'
        '色＝資格区分。学習コストと年収・人気を一枚で見比べられます。</p>'
        + bubble_svg) if bubble_svg else ""
    hensa_section = (
        '<h2>難易度偏差値が高い資格</h2>'
        '<p class="stats-sec-lead">合格率（実効）・学習時間・受験資格などを掲載資格全体で標準化した'
        '「難易度偏差値」（平均50・高いほど難しい）の上位です。編集部の総合スコアで、難易度の絶対指標'
        'ではありません。</p>'
        '<div class="stats-hensa-wrap"><table class="stats-hensa-table"><thead><tr>'
        '<th>偏差値</th><th>資格名</th><th>公表合格率</th></tr></thead>'
        f'<tbody>{hensa_rows}</tbody></table></div>') if hensa_rows else ""

    body = f"""<nav class="crumbs" aria-label="パンくずリスト"><a href="index.html">トップ</a> › 資格データ統計</nav>
<h1>資格データ統計・ランキングまとめ</h1>
<p class="lead">国内の資格 {len(indexable):,} 件を横断収録する「{esc(SITE_NAME)}」のデータを集計しました。
受験料・合格率・受験者数などの一次集計と、用途別ランキングへの早見表です。
数値は公式の一次情報に基づく公開分の集計で、制度・金額・日程は各資格の公式サイトでご確認ください。</p>
<section class="stats-grid">{''.join(cards)}</section>

<h2>資格区分別の件数</h2>
<table class="spec stats-table"><tbody>{type_rows}</tbody></table>

<h2>分野別の資格件数</h2>
<table class="spec stats-table"><tbody>{major_rows}</tbody></table>

{matrix_section}

{cospa_section}

{bubble_section}

{range_section}

{hist_section}

{hensa_section}

<h2>データから探す（ランキング）</h2>
<ul class="detail-link-list">
<li><a href="feature/popular.html">受験者数が多い人気資格ランキング</a></li>
<li><a href="feature/cheap.html">受験料が安い資格ランキング</a></li>
<li><a href="feature/high-pass.html">合格率が高い資格</a></li>
<li><a href="feature/hard.html">合格率が低い難関資格</a></li>
<li><a href="feature/high-salary.html">年収が高い職業につながる資格</a></li>
<li><a href="feature/no-requirement.html">受験資格なしで受けられる資格</a></li>
<li><a href="feature/cbt.html">在宅・CBTで受けられる資格</a></li>
</ul>
<p class="muted" style="margin-top:14px">※本ページの集計値は公開・整備済みデータに基づく参考値です。
出典として引用される場合は「{esc(SITE_NAME)}（{BASE_URL}）」とご記載ください。</p>"""
    body += CHART_TOOLTIP_JS

    ld = [
        {"@context": "https://schema.org", "@type": "BreadcrumbList",
         "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE_URL + "/"},
             {"@type": "ListItem", "position": 2, "name": "資格データ統計"}]},
        {"@context": "https://schema.org", "@type": "Dataset",
         "name": "資格データ統計（資格マスター）",
         "description": f"国内の資格{len(indexable)}件の受験料・合格率・受験者数・分野・区分の集計データ。",
         "creator": {"@type": "Organization", "name": SITE_NAME},
         "url": BASE_URL + "/toukei.html"},
    ]
    return page_shell(f"資格データ統計・ランキングまとめ｜{SITE_NAME}", body, depth=0,
                      noindex=False,
                      desc=f"国内の資格{len(indexable)}件を集計。受験料の中央値・平均合格率・"
                           "分野別/区分別件数・用途別ランキングをまとめた資格データ統計。",
                      path="toukei.html", jsonld=ld)


def build_calendar_page(indexable):
    """試験月カレンダー：実施頻度の記載から月を抽出し、月別に資格を一覧する。

    抽出元は frequency テキストで、試験・申込・口述などの月が混在しうるため
    「目安」と明示し、正確な日程は各資格ページ／公式で確認する導線にする。
    """
    pub = [r for r in indexable if r["status"] == "published"
           and is_indexable_detail(r) and r.get("frequency", "").strip()]

    def months(s):
        return sorted(set(int(m) for m in re.findall(r"(\d{1,2})月", s)
                          if 1 <= int(m) <= 12))

    by_month = {m: [] for m in range(1, 13)}
    for r in pub:
        for m in months(r["frequency"]):
            by_month[m].append(r)

    sections = []
    _ms = [m for m in range(1, 13) if by_month[m]]
    for m in range(1, 13):
        certs = sorted(by_month[m], key=lambda r: (r["major_category"], r["name"]))
        if not certs:
            continue
        _nx = _ms[(_ms.index(m) + 1) % len(_ms)]
        items = "".join(
            f'<li class="detail-link-item"><a href="c/{esc(r["slug"])}.html">'
            f'{esc(r["name"])}</a> <span class="muted">（{esc(r["frequency"][:28])}）</span></li>'
            for r in certs)
        sections.append(
            f'<section class="cal-month" data-m="{m}"><h2 id="m{m}">{m}月に試験・申込がある資格'
            f'（{len(certs)}件）</h2><ul class="detail-link-list">{items}</ul>'
            f'<p class="cal-back"><a href="#m{_nx}" data-m="{_nx}">{_nx}月の資格を見る →</a>'
            '<a href="#top">↑ 月の一覧に戻る</a></p></section>')

    nav = '<nav class="cal-nav" aria-label="月を選ぶ">' + "".join(
        f'<a href="#m{m}" data-m="{m}">{m}月</a>' for m in range(1, 13) if by_month[m]) + "</nav>"

    body = f"""<nav class="crumbs" aria-label="パンくずリスト"><a href="index.html">トップ</a> › 試験月カレンダー</nav>
<h1>資格試験 月別カレンダー</h1>
<p class="lead">資格試験を「実施・申込の月」から探せるカレンダーです。各資格の実施頻度の記載から
月を抽出した目安で、試験日・申込・口述などの月が含まれます。正確な日程・申込期限は
各資格ページおよび公式サイトで必ずご確認ください。</p>
<div id="top"></div>
<div class="cal" id="cal">
{nav}
{''.join(sections)}
</div>
<script>(function(){{
  var cal=document.getElementById('cal');if(!cal)return;
  var secs=[].slice.call(cal.querySelectorAll('.cal-month')),links=[].slice.call(cal.querySelectorAll('.cal-nav a'));
  if(!secs.length)return;
  var have={{}};secs.forEach(function(s){{have[s.getAttribute('data-m')]=1;}});
  function pick(m){{
    if(!have[m]){{for(var i=1;i<=12;i++){{var k=((+m-1+i)%12)+1;if(have[k]){{m=String(k);break;}}}}}}
    secs.forEach(function(s){{s.classList.toggle('is-on',s.getAttribute('data-m')==m);}});
    links.forEach(function(a){{var on=a.getAttribute('data-m')==m;a.classList.toggle('is-on',on);if(on)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current');}});
    return m;
  }}
  cal.classList.add('cal-js');
  function fromHash(){{return (location.hash.match(/^#m(\d{{1,2}})$/)||[])[1];}}
  pick(fromHash()||String(new Date().getMonth()+1));
  window.addEventListener('hashchange',function(){{var h=fromHash();if(h)pick(h);}});
  cal.addEventListener('click',function(e){{
    var a=e.target.closest&&e.target.closest('a[data-m]');if(!a)return;
    e.preventDefault();var m=pick(a.getAttribute('data-m'));
    try{{history.replaceState(null,'','#m'+m);}}catch(_){{}}
    var nav=cal.querySelector('.cal-nav');var y=nav.getBoundingClientRect().top+window.scrollY-70;
    if(window.scrollY>y)window.scrollTo(0,y);
  }});
}})();</script>
<p class="muted" style="margin-top:14px">※月は実施頻度の記載からの抽出による目安です。
年度により変動するため、出願前に各資格の公式情報をご確認ください。</p>"""

    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList",
          "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE_URL + "/"},
              {"@type": "ListItem", "position": 2, "name": "試験月カレンダー"}]}
    return page_shell(f"資格試験 月別カレンダー｜{SITE_NAME}", body, depth=0,
                      noindex=False,
                      desc="資格試験を実施・申込の月から探せる月別カレンダー。"
                           "何月に試験がある資格かを一覧。正確な日程は公式でご確認ください。",
                      path="calendar.html", jsonld=ld)


def build_feature_pages(indexable, popular_slugs=None):
    """特集・ランキングページ（site/feature/<slug>.html）。"""
    pub = [r for r in indexable if r["status"] == "published"]
    pages = {}

    def page(slug, title, h1, intro, items, desc, ranked=False):
        body = (
            f'<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › 特集</nav>'
            f"<h1>{esc(h1)}</h1>"
            f'<p class="lead">{intro}</p>'
            + _certs_table(items, depth=1, show_major=True, ranked=ranked,
                           popular_slugs=popular_slugs, filterable=True)
            + '<p class="muted" style="margin-top:14px">※受験料・合格率は公式の一次情報に基づきますが、'
              '最新の金額・制度・日程は各資格の公式サイトで必ずご確認ください。</p>'
        )
        _ld = [
            {"@context": "https://schema.org", "@type": "BreadcrumbList",
             "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "トップ",
                  "item": BASE_URL + "/"},
                 {"@type": "ListItem", "position": 2, "name": h1}]},
            {"@context": "https://schema.org", "@type": "ItemList",
             "name": h1, "numberOfItems": len(items),
             "itemListElement": [
                 {"@type": "ListItem", "position": i,
                  "url": f'{BASE_URL}/c/{r["slug"]}.html', "name": r["name"]}
                 for i, r in enumerate(items[:50], 1)
                 if is_indexable_detail(r)]},
        ]
        pages[slug] = page_shell(f"{title}｜{SITE_NAME}", body, depth=1,
                                 noindex=False, desc=desc,
                                 path=f"feature/{slug}.html", jsonld=_ld)

    # 受験者数が多い順（公式統計のある資格）
    popular = sorted((r for r in pub if applicants_num(r) is not None),
                     key=lambda r: (-applicants_num(r), r["name"]))[:120]
    if popular:
        page("popular", "受験者数が多い人気資格ランキング", "受験者数が多い人気資格ランキング",
             f"公式が公表する直近の受験者数が多い順に並べた資格ランキング（データ掲載分の"
             f"上位 {len(popular)} 件）。受験者数は実施回・年度により変動します。",
             popular, "受験者数が多い人気資格を受験者数の多い順にランキング。"
             "受験料・合格率・受験者数・公式情報を掲載。", ranked=True)

    # 受験料が安い順（代表額のあるものを昇順・上位120）
    cheap = sorted((r for r in pub if fee_yen(r) is not None),
                   key=lambda r: (fee_yen(r), r["name"]))[:120]
    page("cheap", "受験料が安い資格ランキング", "受験料が安い資格ランキング",
         f"受験料（代表額）が安い順に並べた資格ランキング。データ掲載分の上位 {len(cheap)} 件。"
         "受験料は級・方式で異なる場合があります。",
         cheap, "受験料が安い資格を安い順にランキング。受験料・合格率・公式情報を掲載。",
         ranked=True)

    # 合格率が高い順
    hi = sorted((r for r in pub if pass_pct(r) is not None),
                key=lambda r: (-pass_pct(r), r["name"]))[:120]
    page("high-pass", "合格率が高い資格", "合格率が高い資格",
         f"公表されている合格率が高い順に並べた資格一覧（上位 {len(hi)} 件）。"
         "合格率は実施回・年度により変動します。",
         hi, "合格率が高い資格を高い順に一覧。受験料・合格率・公式情報を掲載。",
         ranked=True)

    # 合格率が低い順（難関）
    lo = sorted((r for r in pub if pass_pct(r) is not None),
                key=lambda r: (pass_pct(r), r["name"]))[:120]
    page("hard", "合格率が低い難関資格", "合格率が低い難関資格",
         f"公表されている合格率が低い（難易度が高い）順に並べた資格一覧（上位 {len(lo)} 件）。",
         lo, "合格率が低い難関資格を一覧。受験料・合格率・公式情報を掲載。",
         ranked=True)

    # 年収が高い職業につながる資格（職業ベースの想定年収・編集部目安）
    salaried = []
    for r in pub:
        cs = cert_salary(r["slug"])
        if cs:
            salaried.append((r, cs))
    salaried.sort(key=lambda t: (-t[1][0], t[0]["name"]))
    top_sal = salaried[:120]
    if top_sal:
        sal_rows = []
        for i, (r, (up, occ_name, sal_str)) in enumerate(top_sal, 1):
            rank_cls = " all-certs-rank--top" if i <= 3 else ""
            sal_rows.append(
                f'<tr class="cert-row" tabindex="0" data-href="../c/{esc(r["slug"])}.html">'
                f'<td class="all-certs-cell all-certs-rank{rank_cls}">{i}</td>'
                + _certs_name_cell(r, popular_slugs)
                + f'<td class="all-certs-cell all-certs-cell--major">{esc(r["major_category"])}</td>'
                f'<td class="all-certs-cell all-certs-num sal-cell">{esc(sal_str)}</td>'
                f'<td class="all-certs-cell sal-occ">{esc(occ_name)}</td></tr>')
        sal_table = (
            '<div class="all-certs-table-wrap"><table class="all-certs-table all-certs-table--5col all-certs-table--ranked sal-table">'
            '<colgroup><col class="all-certs-col-rank"><col class="all-certs-col-name">'
            '<col class="all-certs-col-major"><col class="sal-col-salary"><col class="sal-col-occ"></colgroup>'
            '<thead><tr><th scope="col" class="all-certs-th-rank">順位</th><th scope="col">資格名</th>'
            '<th scope="col">分野</th><th scope="col">想定年収（目安）</th><th scope="col">代表的な職業</th></tr></thead>'
            f'<tbody>{"".join(sal_rows)}</tbody></table></div>'
            + _CERTS_TABLE_SCRIPT)
        sal_body = (
            '<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › 特集</nav>'
            '<h1>年収が高い職業につながる資格ランキング</h1>'
            '<p class="lead">その資格が活かせる職業の<strong>想定年収の目安</strong>が高い順に並べた資格ランキング'
            f'（データ掲載分の上位 {len(top_sal)} 件）。各資格に結びつく職業のうち、最も年収レンジの上限が高い'
            '職業の目安を表示しています。</p>'
            '<p class="muted" style="margin:-6px 0 14px">※想定年収は公開の賃金統計・求人情報を参考にした'
            '<strong>職業ベースの編集部の目安（非公式）</strong>で、その資格を取得すれば年収が上がることを'
            '保証するものではありません。実際の年収は勤務先・地域・経験・雇用形態で大きく異なります。</p>'
            + sal_table
            + '<p class="muted" style="margin-top:14px">出典: 職業別の想定年収は公開の賃金統計・求人情報を'
              'もとにした編集部の目安です。資格・試験の詳細は各公式サイトでご確認ください。</p>')
        sal_ld = [
            {"@context": "https://schema.org", "@type": "BreadcrumbList",
             "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE_URL + "/"},
                 {"@type": "ListItem", "position": 2, "name": "年収が高い職業につながる資格ランキング"}]},
            {"@context": "https://schema.org", "@type": "ItemList",
             "name": "年収が高い職業につながる資格ランキング", "numberOfItems": len(top_sal),
             "itemListElement": [
                 {"@type": "ListItem", "position": i,
                  "url": f'{BASE_URL}/c/{r["slug"]}.html', "name": r["name"]}
                 for i, (r, _cs) in enumerate(top_sal[:50], 1)
                 if is_indexable_detail(r)]},
        ]
        pages["high-salary"] = page_shell(
            f"年収が高い職業につながる資格ランキング｜{SITE_NAME}", sal_body, depth=1,
            noindex=False,
            desc="資格が活かせる職業の想定年収（編集部目安）が高い順にランキング。"
                 "高年収の職業につながる資格を分野・想定年収つきで一覧。",
            path="feature/high-salary.html", jsonld=sal_ld)

    # 勉強時間が短い順（学習時間データのある資格）
    with_study = [r for r in pub if study_hours_max(r["slug"]) is not None]
    study_short = sorted(with_study,
                         key=lambda r: (study_hours_max(r["slug"]), r["name"]))[:120]
    page("study-short", "勉強時間が短い資格ランキング",
         "勉強時間が短い資格ランキング【短期間で取れる】",
         f"合格に必要な勉強時間の目安が短い順に並べた資格ランキング（データ掲載分の"
         f"上位 {len(study_short)} 件）。まず1つ短期間で取りたい人の目安に。"
         "学習時間は編集部調べの一般的な目安（非公式）で、もともとの知識により変わります。",
         study_short, "勉強時間の目安が短い資格を短い順にランキング。"
         "短期間で取れる資格を勉強時間の目安つきで一覧。", ranked=True)

    # 勉強時間が長い順（難関・じっくり取り組む資格）
    study_long = sorted(with_study,
                        key=lambda r: (-study_hours_max(r["slug"]), r["name"]))[:120]
    page("study-long", "勉強時間が長い難関資格ランキング",
         "勉強時間が長い資格ランキング【難関・腰を据えて】",
         f"合格に必要な勉強時間の目安が長い順に並べた資格ランキング（データ掲載分の"
         f"上位 {len(study_long)} 件）。腰を据えて挑む難関資格の学習量の目安に。"
         "学習時間は編集部調べの一般的な目安（非公式）です。",
         study_long, "勉強時間の目安が長い難関資格を長い順にランキング。"
         "取得に時間のかかる資格を勉強時間の目安つきで一覧。", ranked=True)

    # 在宅・CBT
    cbt = sorted((r for r in pub if is_cbt(r)),
                 key=lambda r: (r["major_category"], r["name"]))
    page("cbt", "在宅・CBTで受けられる資格", "在宅・CBT（ネット試験）で受けられる資格",
         f"CBT・ネット試験など、テストセンターや在宅で受験できる資格 {len(cbt)} 件。",
         cbt, "CBT・ネット試験で受けられる資格の一覧。受験料・試験形式・公式情報を掲載。")

    # 受験資格なし（全区分）
    noreq = sorted((r for r in pub if is_noreq(r)),
                   key=lambda r: (r["major_category"], r["name"]))
    page("no-requirement", "受験資格なしで受けられる資格", "受験資格なしで受けられる資格",
         f"学歴・実務経験を問わず誰でも受験できる資格 {len(noreq)} 件（全区分）。"
         "受験資格は出願時に必ず公式でご確認ください。",
         noreq, "学歴・実務経験を問わず誰でも受験できる資格の一覧（全区分）。")

    # 受験資格なし × 国家資格
    noreq_n = [r for r in noreq if r["type"] == "国家"]
    page("no-requirement-national", "受験資格なしで取れる国家資格",
         "受験資格なしで取れる国家資格",
         f"誰でも受験できる国家資格 {len(noreq_n)} 件。"
         "受験資格は出願時に必ず公式で確認してください。",
         noreq_n, "学歴・実務経験を問わず誰でも受験できる国家資格の一覧。")

    # 国家資格・公的資格の一覧（全件・名称リンク）
    for typ, slug, label in (("国家", "national", "国家資格"),
                             ("公的", "public", "公的資格")):
        items = sorted((r for r in indexable if r["type"] == typ),
                       key=lambda r: (r["major_category"], r["status"] != "published",
                                      r["category"], r["name"]))
        npub = sum(1 for r in items if r["status"] == "published")
        page(slug, f"{label}の一覧", f"{label}の一覧",
             f"日本の{label} {len(items)} 件（うち公式データ掲載 {npub} 件）。"
             "分野・カテゴリ別に名称から詳細（受験料・合格率・公式情報）を確認できます。",
             items, f"日本の{label}の一覧（{len(items)}件）。受験料・合格率・公式情報を掲載。")

    # データ掲載一覧
    page("data-available", "公式データ掲載資格の一覧", "公式データ掲載資格の一覧",
         f"受験料・合格率・公式情報などを公式の一次情報で整備済みの {len(pub)} 件。",
         sorted(pub, key=lambda r: (r["major_category"], r["name"])),
         f"受験料・試験形式・受験資格・合格率を整備済みの資格 {len(pub)} 件の一覧。")

    # ── 意図ベースのハブページ（検索意図に当てる集約） ──
    by_slug = {r["slug"]: r for r in indexable}

    def curated(slugs):
        out = []
        for s in slugs:
            r = by_slug.get(s)
            if r and is_indexable_detail(r) and r not in out:
                out.append(r)
        return out

    def hub_nav(current):
        lis = "".join(
            f'<li><a href="{s}.html">{esc(l)}</a></li>'
            for s, l in INTENT_HUB_NAV if s != current)
        return ('<nav class="rel-links" aria-label="関連ガイド"><h2>関連ガイド</h2><ul>' + lis + "</ul></nav>")

    def hub(slug, title, h1, intro_html, items, desc, group=False):
        if group:
            from collections import OrderedDict
            by_major = OrderedDict()
            for r in sorted(items, key=lambda r: (r["major_category"], r["name"])):
                by_major.setdefault(r["major_category"], []).append(r)
            listing = ""
            for major, its in by_major.items():
                listing += (f'<h2 class="hub-grp">{esc(major)}</h2>'
                            + _certs_table(its, depth=1, with_script=False,
                                           popular_slugs=popular_slugs))
            listing += _CERTS_TABLE_SCRIPT
        else:
            listing = _certs_table(items, depth=1, show_major=True,
                                   popular_slugs=popular_slugs)
        body = (
            f'<div class="page-feature">'
            f'<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › ガイド</nav>'
            f"<h1>{esc(h1)}</h1>"
            f'<div class="lead">{intro_html}</div>'
            + listing
            + '<p class="muted" style="margin-top:14px">※掲載は各資格の性質に基づく編集上の選定です。'
              '個々の制度・受験料・合格率・独立開業や就職の条件は、各資格の公式サイトで'
              '必ずご確認ください。</p>'
            + hub_nav(slug)
            + "</div>"
        )
        _ld = [
            {"@context": "https://schema.org", "@type": "BreadcrumbList",
             "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "トップ",
                  "item": BASE_URL + "/"},
                 {"@type": "ListItem", "position": 2, "name": h1}]},
            {"@context": "https://schema.org", "@type": "ItemList",
             "name": h1, "numberOfItems": len(items),
             "itemListElement": [
                 {"@type": "ListItem", "position": i,
                  "url": f'{BASE_URL}/c/{r["slug"]}.html', "name": r["name"]}
                 for i, r in enumerate(items[:50], 1)
                 if is_indexable_detail(r)]},
        ]
        pages[slug] = page_shell(f"{title}｜{SITE_NAME}", body, depth=1,
                                 noindex=False, desc=desc,
                                 path=f"feature/{slug}.html", jsonld=_ld)

    ind = curated(HUB_INDEPENDENCE)
    hub("independence", "独立・開業を目指せる資格", "独立・開業を目指せる資格",
        "<p>将来の独立や開業を視野に入れて資格を選びたい人向けのガイドです。"
        "ここでは、<strong>業務独占の士業</strong>（行政書士・社会保険労務士・税理士・"
        "司法書士など）や、<strong>施術所・店舗を構えて開業できる資格</strong>"
        "（美容師・調理師・柔道整復師・あん摩マッサージ指圧師など）を中心に取り上げます。</p>"
        "<p>独立のしやすさは、資格そのものに加えて実務経験・顧客基盤・初期投資によって"
        "大きく変わります。まずは各資格の受験資格・難易度・受験料を比較し、現実的な"
        "ロードマップを描く出発点にしてください。</p>",
        ind, "独立・開業を目指せる資格の一覧。士業や手に職系を中心に、受験資格・難易度・"
        "受験料・公式情報を比較できます。", group=True)

    job = curated(HUB_JOB)
    hub("job-hunting", "就職・転職に役立つ資格", "就職・転職に役立つ資格",
        "<p>就職・転職で評価されやすい、実務に直結する定番資格をまとめたガイドです。"
        "事務・経理（簿記）、IT（基本情報技術者・ITパスポート）、不動産（宅地建物取引士）、"
        "金融（FP）、医療・介護・販売など、<strong>求人で歓迎・必須にされやすい資格</strong>"
        "を中心に取り上げます。</p>"
        "<p>資格は「持っているだけ」より、応募職種との関連が明確なときに効きます。"
        "志望業界を決めてから、関連の深い資格を選ぶのがおすすめです。各ページの"
        "「活かせる仕事」も参考にしてください。</p>",
        job, "就職・転職に役立つ定番資格の一覧。事務・IT・不動産・金融・医療など、"
        "求人で評価されやすい資格を比較できます。", group=True)

    rem = curated(HUB_REMOTE)
    hub("remote-work", "在宅・リモートワークに活かせる資格", "在宅・リモートワークに活かせる資格",
        "<p>在宅・リモートワークやフリーランスで働く際に役立つスキル系の資格をまとめました。"
        "IT・Web（基本情報技術者・ウェブデザイン技能士）、オフィス（MOS）、会計（簿記）、"
        "金融（FP）、語学（TOEIC・日本語教育）など、<strong>パソコンとネット環境で"
        "完結しやすい仕事</strong>に結びつく資格を中心に取り上げます。</p>"
        "<p>多くがCBT・ネット試験に対応し、独学やオンライン学習でも取得を目指せます。"
        "在宅案件は実績やポートフォリオも重視されるため、資格取得と並行した実務経験の"
        "積み上げが近道です。</p>",
        rem, "在宅・リモートワークに活かせる資格の一覧。IT・Web・会計・語学など、"
        "パソコン中心の仕事に役立つ資格を比較できます。", group=True)

    trade = curated(HUB_TRADE)
    hub("skilled-trade", "手に職をつけられる資格", "手に職をつけられる資格",
        "<p>景気や年齢に左右されにくい「手に職」を身につけたい人向けの技術・技能系資格の"
        "ガイドです。電気工事士・自動車整備士・調理師・美容師・施工管理技士・登録販売者・"
        "介護福祉士など、<strong>専門スキルが現場で長く活きる資格</strong>を中心に"
        "取り上げます。</p>"
        "<p>これらは実務に直結し、慢性的な人手不足の分野も多いのが特徴です。"
        "受験資格や実務経験の要件がある資格も含まれるため、各ページで取得ルートを"
        "確認してください。</p>",
        trade, "手に職をつけられる技術・技能系資格の一覧。電気・整備・調理・美容・"
        "建設・医療など、専門スキルが長く活きる資格を比較できます。", group=True)

    wa = sorted((r for r in pub if is_working_adult(r)),
                key=lambda r: (r["major_category"], r["name"]))
    hub("working-adults", "働きながら取りやすい資格", "社会人が働きながら取りやすい資格",
        "<p>仕事を続けながら無理なく挑戦しやすい資格をまとめたガイドです。"
        "<strong>受験資格がなく</strong>（学歴・実務経験を問わない）、かつ"
        "<strong>CBT・ネット試験で受けやすい、または合格率が比較的高め（目安40%以上）</strong>"
        f"の資格 {len(wa)} 件を、公式データから自動的に抽出しています。</p>"
        "<p>通年・随時実施やネット試験対応の資格は、自分のペースで受験日を選びやすいのが"
        "利点です。合格率は受験者層によって変わるため、難易度の目安としてご覧ください。</p>",
        wa, "社会人が働きながら取りやすい資格の一覧。受験資格なし＋CBTまたは高めの合格率で"
        "抽出。受験料・合格率・公式情報を掲載。", group=True)

    itb = curated(HUB_IT_BEGINNER)
    hub("it-beginner", "未経験からITエンジニアを目指す資格", "未経験からITエンジニアを目指す資格",
        "<p>プログラミングやインフラの実務未経験から、IT業界への就職・転職を目指す人向けの"
        "資格ガイドです。<strong>ITパスポート</strong>でIT全般の基礎を押さえ、"
        "<strong>基本情報技術者</strong>で開発・アルゴリズムの土台を作り、"
        "<strong>応用情報技術者</strong>や各高度区分（ネットワーク・データベース・"
        "情報処理安全確保支援士など）で専門性を深める、という段階設計が王道です。</p>"
        "<p>資格は「採用で足切りされない・学習の指針になる」点で有効ですが、IT職は"
        "成果物やスキルそのものも重視されます。資格学習と並行して、手を動かす学習を"
        "進めるのが近道です。</p>",
        itb, "未経験からITエンジニアを目指すための資格の一覧。ITパスポート・基本情報・"
        "応用情報・高度区分まで段階的に比較できます。", group=False)

    sen = curated(HUB_SENIOR)
    hub("senior", "定年後・シニアに役立つ資格", "定年後・シニアに再就職・独立で役立つ資格",
        "<p>定年後の再就職・再雇用や、セカンドキャリアでの独立を見据えて取りたい資格を"
        "まとめたガイドです。<strong>年齢に関係なく働きやすい分野</strong>"
        "（マンション管理・ビル設備・不動産・危険物・電気工事など）や、"
        "<strong>経験を活かして独立しやすい資格</strong>（行政書士・社会保険労務士・"
        "ファイナンシャルプランナーなど）を中心に取り上げます。</p>"
        "<p>受験に年齢制限のない資格がほとんどで、これまでの職務経験と組み合わせると"
        "強みになります。需要のある分野・働き方から逆算して選ぶのがおすすめです。</p>",
        sen, "定年後・シニアの再就職や独立に役立つ資格の一覧。マンション管理・設備・"
        "不動産・士業など、経験を活かせる資格を比較できます。", group=True)

    # 特集・ランキングの一覧（ヘッダーから参照する index ページ）
    feat_li = "".join(f'<li><a href="{s}.html">{esc(l)}</a></li>'
                      for s, l in FEATURE_NAV if s in pages)
    hub_li = "".join(f'<li><a href="{s}.html">{esc(l)}</a></li>'
                     for s, l in INTENT_HUB_NAV if s in pages)
    fidx_body = (
        '<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › 特集・ランキング</nav>'
        '<h1>特集・ランキングから探す</h1>'
        '<p class="lead">人気・受験料・合格率などの切り口で資格を一覧できる特集・ランキングと、'
        '目的別のガイドをまとめています。</p>'
        f'<h2 class="hub-grp">ランキング・特集</h2><ul class="feat-list">{feat_li}</ul>'
        + (f'<h2 class="hub-grp">目的別ガイド</h2><ul class="feat-list">{hub_li}</ul>'
           if hub_li else ""))
    fidx_ld = {"@context": "https://schema.org", "@type": "BreadcrumbList",
               "itemListElement": [
                   {"@type": "ListItem", "position": 1, "name": "トップ",
                    "item": BASE_URL + "/"},
                   {"@type": "ListItem", "position": 2, "name": "特集・ランキング"}]}
    pages["index"] = page_shell(
        f"特集・ランキングから探す｜{SITE_NAME}", fidx_body, depth=1, noindex=False,
        desc="人気・受験料・合格率などの切り口で資格を一覧できる特集・ランキングと、"
             "目的別ガイドの一覧。",
        path="feature/index.html", jsonld=fidx_ld)

    return pages


# 級・種目に分断された検定を1枚に集約する「総称ハブ」。
# 総称クエリ（例:「情報処理技能検定」）は個別の級ページしか無いと検索意図に
# 答えられずCTR0%になりがち。カタログ内の同系列を横断し、級・種目・受験料を
# 一覧化した集約ページを用意する（分断ページの重複＝ドアウェイではなく、逆に
# 統合してユーザーの比較検討を助けるページ）。掲載は検索需要のある系列に限定。
SERIES = [
    {
        "slug": "joho-shori-ginou-kentei",
        "prefix": "情報処理技能検定",
        "title": "情報処理技能検定の級・受験料一覧",
        "h1": "情報処理技能検定とは？｜表計算・データベースの級と受験料",
        "lead": (
            "<p><strong>情報処理技能検定</strong>は、日本情報処理検定協会（日検）が"
            "実施する、表計算ソフト・データベースソフトを使ったデータ処理技能を"
            "認定する検定です。<strong>「表計算」</strong>と<strong>「データベース」</strong>"
            "の2種目があり、それぞれ級ごとに実施されます（年複数回）。一般事務・"
            "データ管理など実務的なPC操作スキルの証明に使えます。</p>"
            "<p>このページでは、当サイトに掲載している情報処理技能検定の各級・種目を"
            "受験料つきで一覧にしています。級ごとの試験科目・受験資格などの詳細は、"
            "各級のページでご確認ください。金額・日程・制度は改定されることがあるため、"
            "出願前に必ず公式サイトで最新情報をご確認ください。</p>"),
        "desc": ("情報処理技能検定（日本情報処理検定協会）の表計算・データベース各級を"
                 "受験料つきで一覧。級の構成・実施頻度・各級の詳細ページへのリンクを"
                 "まとめています。"),
        "faqs": [
            ("情報処理技能検定とはどんな検定ですか？",
             "日本情報処理検定協会（日検）が実施する、表計算・データベースソフトによる"
             "データ処理技能を認定する検定です。表計算・データベースの2種目があり、"
             "級ごとに実施されます。"),
            ("情報処理技能検定にはどんな級・種目がありますか？",
             "「表計算」と「データベース」の2種目があり、それぞれ4級から上位級まで"
             "段階的に設定されています。各級の詳細はページ内の一覧・各級ページを"
             "ご確認ください。"),
            ("情報処理技能検定の受験料はいくらですか？",
             "級・種目によって異なります。詳しい金額は本ページの一覧および各級の"
             "詳細ページに掲載しています。最新の金額は公式サイトでご確認ください。"),
        ],
    },
    {
        "slug": "nissho-boki",
        "prefix": "日商簿記",
        "title": "日商簿記検定 1〜3級の受験料・合格率一覧",
        "h1": "日商簿記検定とは？｜1級・2級・3級の受験料・合格率・違い",
        "lead": (
            "<p><strong>日商簿記検定</strong>は、日本商工会議所・各地商工会議所が"
            "実施する簿記の検定です。企業のお金の流れを記録・集計する簿記の知識を"
            "測り、就職・転職や経理実務で広く評価されます。<strong>3級</strong>"
            "（商業簿記の基礎）、<strong>2級</strong>（商業簿記＋工業簿記）、"
            "<strong>1級</strong>（会計のプロレベル）の3段階が中心です。</p>"
            "<p>下表で各級の受験料・合格率・実施頻度を比較できます。級ごとの試験科目・"
            "勉強時間の目安・受験資格などは各級の詳細ページをご覧ください。金額・日程は"
            "改定されることがあるため、出願前に必ず公式サイトでご確認ください。</p>"
            "<p>2027年4月以降の試験には、新しい出題区分表（紙の手形・小切手の廃止、"
            "新しいリース会計基準の適用など）が適用されます。2級・3級の過去問は公式には"
            "公開されていないため、資格マスターでは"
            '<a href="../boki/kakomon/index.html">日商簿記3級の過去問対策</a>と'
            '<a href="../boki/kakomon/2kyu/index.html">日商簿記2級の過去問対策</a>'
            "（過去問形式の問題・一問一答・実践演習）を無料で公開しています。</p>"),
        "desc": ("日商簿記検定1級・2級・3級の受験料・合格率・実施頻度を一覧で比較。"
                 "級ごとの違いや各級の詳細ページへのリンクをまとめています。"),
        "faqs": [
            ("日商簿記の3級・2級・1級はどう違いますか？",
             "3級は商業簿記の基礎、2級は商業簿記に工業簿記・原価計算が加わり、"
             "1級は会計基準や会計学まで含む最上位級です。就職では2級以上が"
             "評価されやすいとされます。"),
            ("日商簿記の受験料はいくらですか？",
             "統一試験の受験料は級により異なります（3級・2級・1級で段階的に高くなります）。"
             "正確な金額は本ページの一覧および各級の詳細ページをご確認ください。"),
            ("日商簿記はいつ受けられますか？",
             "2級・3級は統一試験が年3回のほか、テストセンターでのネット試験（CBT）も"
             "随時実施されています。1級は年2回です。最新の日程は公式サイトでご確認ください。"),
        ],
    },
    {
        "slug": "lettering-ginou-kentei",
        "prefix": "レタリング技能検定",
        "title": "レタリング技能検定（レタリング検定）の級・受験料一覧",
        "h1": "レタリング技能検定とは？｜1〜4級の受験料・難易度",
        "lead": (
            "<p><strong>レタリング技能検定</strong>（レタリング検定）は、公益財団法人"
            "国際文化カレッジが実施する（文部科学省後援）、文字のデザイン＝レタリングの"
            "技能を測る検定です。<strong>4級から1級</strong>まであり、"
            "デザイン・広告・印刷などの分野で文字表現の基礎力を証明できます。</p>"
            "<p>下表で各級の受験料・実施頻度を比較できます。級ごとの試験内容・受験資格"
            "などは各級の詳細ページをご覧ください。金額・日程は改定されることがあるため、"
            "出願前に必ず公式サイトでご確認ください。</p>"),
        "desc": ("レタリング技能検定（レタリング検定）1〜4級の受験料・実施頻度を"
                 "一覧で比較。級の構成と各級の詳細ページへのリンクをまとめています。"),
        "faqs": [
            ("レタリング技能検定にはどんな級がありますか？",
             "4級・3級・2級・1級の4段階があり、数字が小さい級ほど高度な文字デザインの"
             "技能が求められます。"),
            ("レタリング技能検定の受験料はいくらですか？",
             "級によって異なり、上位級ほど高くなります。正確な金額は本ページの一覧および"
             "各級の詳細ページをご確認ください。"),
        ],
    },
    {
        "slug": "kensaku-gijutsusha-kentei",
        "prefix": "検索技術者検定",
        "title": "検索技術者検定 1〜3級の受験料一覧",
        "h1": "検索技術者検定とは？｜1級・2級・3級の受験料・難易度",
        "lead": (
            "<p><strong>検索技術者検定</strong>は、情報科学技術協会（INFOSTA）が"
            "実施する、情報検索（データベース検索・情報調査）の知識と技能を測る検定です。"
            "<strong>3級から1級</strong>まであり、図書館・調査・研究開発などの分野で"
            "情報を的確に探し出すスキルを証明できます。</p>"
            "<p>下表で各級の受験料・実施頻度を比較できます。級ごとの試験内容・受験資格"
            "などは各級の詳細ページをご覧ください。金額・日程は改定されることがあるため、"
            "出願前に必ず公式サイトでご確認ください。</p>"),
        "desc": ("検索技術者検定1級・2級・3級の受験料・実施頻度を一覧で比較。"
                 "級の構成と各級の詳細ページへのリンクをまとめています。"),
        "faqs": [
            ("検索技術者検定にはどんな級がありますか？",
             "3級・2級・1級の3段階があり、3級は入門的な内容、上位級ほど高度な"
             "情報検索・調査の技能が求められます。"),
            ("検索技術者検定の受験料はいくらですか？",
             "級によって異なります。正確な金額は本ページの一覧および各級の詳細ページを"
             "ご確認ください。"),
        ],
    },
]

# slug → (series_slug, series_title)。build_detail からの逆リンクに使用。
SERIES_OF = {}


def _series_members(series, pool):
    """系列に属する資格行を返す（名前が prefix で始まる published 行）。"""
    ms = [r for r in pool if r["name"].startswith(series["prefix"])]
    return sorted(ms, key=lambda r: r["slug"])


def build_series_pages(indexable):
    """総称ハブ（site/series/<slug>.html）。級・種目に分断された検定を集約。"""
    pages = {}
    SERIES_OF.clear()
    for s in SERIES:
        members = _series_members(s, indexable)
        if len(members) < 3:
            continue  # 集約する意味があるのは複数の級・種目がある系列のみ
        # 種目（(表計算) 等の丸括弧内）でグルーピングして表を作る
        from collections import OrderedDict
        groups = OrderedDict()
        for r in members:
            m = re.search(r"[（(]([^（(）)]+)[）)]", r["name"])
            key = m.group(1) if m else ""
            groups.setdefault(key, []).append(r)
        single = len(groups) == 1
        # 合格率が1件でもある系列だけ合格率列を出す（無い系列は列自体を省く）
        show_pass = any(pass_rate_display(r["pass_rate"]) for r in members)
        head = ('<thead><tr><th scope="col">級・区分</th>'
                '<th scope="col">受験料</th>'
                + ('<th scope="col">合格率</th>' if show_pass else "")
                + '<th scope="col">実施頻度</th></tr></thead>')
        listing = ""
        for gname, rs in groups.items():
            body_rows = ""
            for r in rs:
                fee = fmt_nums_in_text(r["fee"]) if r["fee"].strip() else "—"
                freq = esc(r["frequency"]) if r["frequency"].strip() else "—"
                pr = pass_rate_display(r["pass_rate"]) or "—"
                pcell = f'<td>{esc(pr)}</td>' if show_pass else ""
                body_rows += (
                    f'<tr><th scope="row"><a href="../c/{r["slug"]}.html">'
                    f'{esc(r["name"])}</a></th>'
                    f'<td>{esc(fee)}</td>{pcell}<td>{freq}</td></tr>')
            head_html = (f'<h2 class="hub-grp">{esc(gname)}</h2>'
                         if gname and not single else "")
            listing += (
                f'{head_html}<table class="spec series-table">{head}'
                f'<tbody>{body_rows}</tbody></table>')
            for r in rs:
                SERIES_OF[r["slug"]] = (s["slug"], s["title"])
        faq_html = ""
        if s.get("faqs"):
            items = "".join(
                f'<details class="faq-item"><summary>{esc(q)}</summary>'
                f'<div class="faq-a">{esc(a)}</div></details>' for q, a in s["faqs"])
            faq_html = ('<section class="faq-block"><h2>よくある質問</h2>'
                        f'<div class="faq-list">{items}</div></section>')
        body = (
            f'<div class="page-feature">'
            f'<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › '
            f'{esc(s["h1"].split("｜")[0].split("？")[0])}</nav>'
            f'<h1>{esc(s["h1"])}</h1>'
            f'<div class="lead">{s["lead"]}</div>'
            + listing
            + '<p class="muted" style="margin-top:14px">※受験料・実施頻度・制度は'
              '改定されることがあります。出願前に各資格の公式サイトで必ず最新情報を'
              'ご確認ください。</p>'
            + faq_html
            + "</div>")
        idx_members = [r for r in members if is_indexable_detail(r)]
        ld = [
            {"@context": "https://schema.org", "@type": "BreadcrumbList",
             "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "トップ",
                  "item": BASE_URL + "/"},
                 {"@type": "ListItem", "position": 2, "name": s["title"]}]},
            {"@context": "https://schema.org", "@type": "ItemList",
             "name": s["title"], "numberOfItems": len(idx_members),
             "itemListElement": [
                 {"@type": "ListItem", "position": i,
                  "url": f'{BASE_URL}/c/{r["slug"]}.html', "name": r["name"]}
                 for i, r in enumerate(idx_members, 1)]},
        ]
        if s.get("faqs"):
            ld.append({"@context": "https://schema.org", "@type": "FAQPage",
                       "mainEntity": [
                           {"@type": "Question", "name": q,
                            "acceptedAnswer": {"@type": "Answer", "text": a}}
                           for q, a in s["faqs"]]})
        pages[s["slug"]] = page_shell(
            f'{s["title"]}｜{SITE_NAME}', body, depth=1, noindex=False,
            desc=s["desc"], path=f'series/{s["slug"]}.html', jsonld=ld)
    return pages


def build_comparison_pages(indexable):
    """人気ペアの比較ページ（site/vs/<pair>.html）。「A vs B」「違い」系クエリ向け。"""
    by_slug = {r["slug"]: r for r in indexable}
    pages = {}

    def shortname(r):
        # 区分や旧称の括弧書きを落として比較表を読みやすく
        return re.sub(r"[（(].*?[）)]", "", r["name"]).strip() or r["name"]

    def cell(r, key, fallback="公式情報で確認"):
        v = r.get(key, "")
        if key == "pass_rate" and v:
            v = pass_rate_display(v) or v
        return esc(v) if v else f'<span class="muted">{fallback}</span>'

    def diff_cell(r):
        html = _diff_badge_html(r)
        return html if html else '<span class="muted">―</span>'

    for pslug, sa, sb, intro in COMPARE_PAIRS:
        ra, rb = by_slug.get(sa), by_slug.get(sb)
        if not (ra and rb and is_indexable_detail(ra) and is_indexable_detail(rb)):
            continue
        na, nb = shortname(ra), shortname(rb)

        rows_spec = [
            ("資格区分", _badge(ra["type"]), _badge(rb["type"])),
            ("分野", esc(ra["major_category"]), esc(rb["major_category"])),
            ("受験料", cell(ra, "fee"), cell(rb, "fee")),
            ("合格率", cell(ra, "pass_rate"), cell(rb, "pass_rate")),
            ("難易度の目安", diff_cell(ra), diff_cell(rb)),
            ("受験資格", cell(ra, "eligibility"), cell(rb, "eligibility")),
            ("試験形式", cell(ra, "exam_format"), cell(rb, "exam_format")),
            ("実施頻度", cell(ra, "frequency"), cell(rb, "frequency")),
            ("実施団体", cell(ra, "authority"), cell(rb, "authority")),
        ]
        tbody = "".join(
            f"<tr><th>{esc(k)}</th><td>{va}</td><td>{vb}</td></tr>"
            for k, va, vb in rows_spec)
        table = (f'<table class="vs-table"><colgroup><col class="vs-col-label">'
                 f'<col class="vs-col-cert"><col class="vs-col-cert"></colgroup>'
                 f'<thead><tr><th><span class="sr-only">項目</span></th>'
                 f'<th>{esc(na)}</th><th>{esc(nb)}</th></tr></thead>'
                 f"<tbody>{tbody}</tbody></table>")

        cards = (
            '<div class="vs-cta">'
            f'<a class="btn-official" href="../c/{esc(ra["slug"])}.html">{esc(na)}の詳細</a> '
            f'<a class="btn-official" href="../c/{esc(rb["slug"])}.html">{esc(nb)}の詳細</a>'
            "</div>")

        # 比較 FAQ（違い・難易度）
        qa = [(f"{na}と{nb}の違いは何ですか？",
               re.sub("<[^>]+>", "", intro))]
        if ra.get("pass_rate") and rb.get("pass_rate"):
            qa.append((f"{na}と{nb}はどちらが難しいですか？",
                       f"公表合格率は{na}が{pass_rate_display(ra['pass_rate'])}、{nb}が{pass_rate_display(rb['pass_rate'])}です。"
                       "合格率は受験者層により変わるため難易度の目安としてご覧ください。"))
        faq = {"@context": "https://schema.org", "@type": "FAQPage",
               "mainEntity": [{"@type": "Question", "name": q,
                               "acceptedAnswer": {"@type": "Answer", "text": a}}
                              for q, a in qa]}
        breadcrumb = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "トップ",
                 "item": BASE_URL + "/"},
                {"@type": "ListItem", "position": 2, "name": "比較",
                 "item": BASE_URL + "/compare.html"},
                {"@type": "ListItem", "position": 3, "name": f"{na}と{nb}"},
            ]}

        h1 = f"{na}と{nb}の違い・比較"
        body = (
            f'<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › 比較</nav>'
            f"<h1>{esc(h1)}</h1>"
            f'<div class="lead"><p>{intro}</p></div>'
            f"{table}{cards}"
            '<p class="muted" style="margin-top:14px">※受験料・合格率・受験資格は公式の'
            '一次情報に基づきますが、最新の制度・金額・日程は各資格の公式サイトで必ず'
            'ご確認ください。難易度は公表合格率に基づく簡易目安です。</p>'
            '<nav class="rel-links" aria-label="関連リンク"><h2>関連リンク</h2><ul>'
            f'<li><a href="../bunya/{esc(MAJOR_SLUGS.get(ra["major_category"], "other"))}.html">'
            f'{esc(ra["major_category"])}の資格一覧</a></li>'
            + (f'<li><a href="../bunya/{esc(MAJOR_SLUGS.get(rb["major_category"], "other"))}.html">'
               f'{esc(rb["major_category"])}の資格一覧</a></li>'
               if rb["major_category"] != ra["major_category"] else "")
            + "".join(f'<li><a href="{esc(p["url"])}">{esc(p["name"])}</a></li>'
                      for p in {id(p): p for p in PARTNER_BY_CERT.get(sa, []) + PARTNER_BY_CERT.get(sb, [])}.values()
                      if p["url"].startswith(BASE_URL + "/"))
            + '<li><a href="../index.html#compare">よく比較される資格の一覧</a></li>'
            '<li><a href="../feature/index.html">特集・ランキングから探す</a></li>'
            "</ul></nav>")
        desc = (f"{na}と{nb}の違いを比較。受験料・合格率・難易度の目安・受験資格・"
                f"試験形式を一覧で比べ、どちらを取るべきか選ぶ参考にできます。")
        pages[pslug] = page_shell(
            f"{na}と{nb}の違い・比較｜どっちを取る？｜{SITE_NAME}", body, depth=1,
            noindex=False, desc=desc, path=f"vs/{pslug}.html",
            jsonld=[breadcrumb, faq])
    return pages


def _occ_short(name):
    return re.sub(r"[（(].*?[）)]", "", name).strip() or name


def occ_is_indexable(occ_id, shown_count):
    """職種ページをSEOインデックス対象にするか（インデックス衛生）。
    逆引きで十分な内部リンク（2資格以上）があるか、独自解説があるpage のみインデックス。"""
    return shown_count >= 2 or bool(OCC_DESC.get(occ_id))


def related_occupations(occ_id):
    """同じ資格に共起する職種を関連度（共起資格数）順に最大8件返す。"""
    from collections import Counter
    c = Counter()
    for s in OCC_CERTS.get(occ_id, []):
        for oid in SLUG_OCC_IDS.get(s, ()):
            if oid != occ_id:
                c[oid] += 1
    # 同点時は occ_id を最終キーにして決定的に（set反復順に依存させない）
    ranked = sorted(c.items(),
                    key=lambda kv: (-kv[1], -OCC.get(kv[0], {}).get("cert_count", 0), kv[0]))
    return [(oid, n) for oid, n in ranked[:8]]


def build_occupation_pages(indexable):
    """職種ページ（site/shoku/<occ_id>.html）と職種インデックスを生成する。

    各ページの主役は「この職種に活かせる資格」の逆引き一覧。資格→職種の自由記述
    （careers）を正規化した occupations / cert_occupations をデータ源とする。
    """
    by_slug = {r["slug"]: r for r in indexable}
    pages = {}
    index_items = []  # (occ_id, name, major, shown) — インデックス対象のみ

    for occ_id, info in OCC.items():
        name = info["name"]
        major = info["major_category"]
        certs = [by_slug[s] for s in OCC_CERTS.get(occ_id, []) if s in by_slug]
        certs.sort(key=lambda r: (r["status"] != "published", r["major_category"], r["name"]))
        shown = len(certs)

        dinfo = OCC_DESC.get(occ_id) or {}
        desc_txt = dinfo.get("summary", "")
        if desc_txt:
            lead = esc(desc_txt)
        else:
            lead = (f"{esc(name)}は、関連資格の取得が役立つ職種です。"
                    f"このページでは{esc(name)}に活かせる資格を{shown}件まとめ、"
                    "各資格の受験料・合格率・受験資格・公式情報を確認できます。")

        # 仕事内容・活かせるスキル（あれば。事実ベースの編集コンテンツ）
        work_html = ""
        if dinfo.get("work"):
            work_html = ('<section class="occ-work"><h2>仕事内容</h2>'
                         f'<p>{esc(dinfo["work"])}</p></section>')
        if dinfo.get("skills"):
            chips = "".join(
                f'<span class="tag-chip">{esc(s.strip())}</span>'
                for s in dinfo["skills"].split("、") if s.strip())
            work_html += ('<section class="occ-work"><h2>活かせるスキル・知識</h2>'
                          f'<p class="occ-skills">{chips}</p></section>')
        sal = OCC_SALARY.get(occ_id)
        if sal:
            work_html += (
                '<section class="occ-salary"><h2>想定年収（目安）</h2>'
                f'<p class="salary-range">{esc(sal)} <span class="muted">／目安</span></p>'
                '<p class="muted occ-salary-note">※年収は地域・経験・雇用形態・勤務先により'
                '大きく異なります。公開の賃金統計・求人情報を参考にした<strong>目安</strong>で、'
                '公式の統計値ではありません。公的な賃金データは'
                f'<a href="{JOBTAG_URL}" rel="nofollow noopener" target="_blank">'
                '厚生労働省 job tag</a> 等でご確認ください。</p></section>')
        work_html += _salary_age_block(occ_id)

        listing = (_certs_table(certs, depth=1, show_major=True) if certs
                   else '<p class="muted">この職種に直接ひも付く掲載資格は精査中です。</p>')

        # 資格区分の内訳（国家/公的/民間/要確認）＋関連分野チップ（既存データから機械生成）
        from collections import Counter
        type_cnt = Counter(r["type"] for r in certs)
        stat_html = ""
        if certs:
            parts = [f'<span class="occ-stat">{esc(t)} {type_cnt[t]}</span>'
                     for t in ("国家", "公的", "民間", "要確認") if type_cnt.get(t)]
            major_cnt = Counter(r["major_category"] for r in certs)
            chips = "".join(
                f'<a class="chip" href="../bunya/{MAJOR_SLUGS.get(m, "other")}.html">'
                f'{esc(m)}<span class="muted"> {n}</span></a>'
                for m, n in major_cnt.most_common(6))
            stat_html = (
                '<div class="occ-meta">'
                f'<p class="occ-stats"><span class="occ-stats-label">資格区分の内訳：</span>'
                f'{"".join(parts)}</p>'
                f'<div class="occ-fields"><span class="occ-stats-label">関連する分野：</span>'
                f'<span class="chips">{chips}</span></div></div>')

        # 逆引き資格の ItemList 構造化データ
        itemlist = None
        if certs:
            itemlist = {
                "@context": "https://schema.org", "@type": "ItemList",
                "name": f"{name}に活かせる資格",
                "numberOfItems": len(certs),
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": r["name"],
                     "url": f'{BASE_URL}/c/{r["slug"]}.html'}
                    for i, r in enumerate(certs)],
            }

        # 関連職種（共起）
        rels = related_occupations(occ_id)
        rel_html = ""
        if rels:
            lis = "".join(
                f'<li><a href="{oid}.html">{esc(_occ_short(OCC[oid]["name"]))}</a>'
                f' <span class="muted">（{OCC[oid]["cert_count"]}資格）</span></li>'
                for oid, _ in rels if oid in OCC)
            rel_html = ('<nav class="rel-links" aria-label="関連する職種"><h2>関連する職種</h2>'
                        '<p class="muted">同じ資格から目指せる近い職種です。</p>'
                        f'<ul>{lis}</ul></nav>')

        # 分野一覧・職種トップへの導線
        bslug = MAJOR_SLUGS.get(major, "other")
        nav_links = ['<li><a href="index.html">職種の一覧から探す</a></li>']
        if major:
            nav_links.append(f'<li><a href="../bunya/{bslug}.html">{esc(major)}の資格一覧</a></li>')
        nav_links.append(f'<li><a href="{JOBTAG_URL}" rel="nofollow noopener" target="_blank">'
                         '厚生労働省 job tag でこの職業を調べる ↗</a></li>')
        more_nav = ('<nav class="rel-links" aria-label="関連リンク"><h2>関連リンク</h2><ul>'
                    + "".join(nav_links) + "</ul></nav>")

        jobs_html = render_jobchange_block(
            jobchange_services(major_category=major, occ_id=occ_id),
            f'{esc(name)}として転職・就職を考えているなら、'
            f'{esc(major)}分野に強い転職・就職サービスの活用が近道です。'
            'まずは無料の登録・相談から始められます。')

        body = (
            f'<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › '
            f'<a href="index.html">職種から探す</a> › {esc(name)}</nav>'
            f"<h1>{esc(name)}に活かせる資格</h1>"
            f'<p class="lead">{lead}</p>'
            f"{work_html}{stat_html}{jobs_html}"
            f'<section class="careers-sec"><h2>この職種に活かせる資格（{shown}件）</h2>'
            f"{listing}</section>"
            f"{rel_html}{more_nav}"
            '<p class="muted" style="margin-top:14px">※「活かせる資格」は厚生労働省の職業情報'
            '提供サイト（job tag）等を出所に各資格の関連職業を整理したものです。資格が必須・'
            '推奨かは職種・求人により異なります。詳細は各資格・求人の公式情報でご確認ください。</p>'
        )
        noindex = not occ_is_indexable(occ_id, shown)
        if desc_txt:
            desc = fit_desc(desc_txt, "",
                            f" {name}に活かせる資格{shown}件の受験料・合格率を一覧で確認できます。")
        else:
            desc = (f"{name}に活かせる資格を{shown}件まとめました。"
                    f"{name}を目指すうえで役立つ資格の受験料・合格率・受験資格・公式情報を一覧で確認できます。")
        breadcrumb = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE_URL + "/"},
                {"@type": "ListItem", "position": 2, "name": "職種から探す",
                 "item": f"{BASE_URL}/shoku/index.html"},
                {"@type": "ListItem", "position": 3, "name": name},
            ]}
        # schema.org/Occupation 構造化データ（保有データを活用）
        occ_ld = {"@context": "https://schema.org", "@type": "Occupation",
                  "name": name, "url": f"{BASE_URL}/shoku/{occ_id}.html"}
        if major:
            occ_ld["occupationalCategory"] = major
        if desc_txt:
            occ_ld["description"] = desc_txt
        if dinfo.get("work"):
            occ_ld["responsibilities"] = dinfo["work"]
        if dinfo.get("skills"):
            occ_ld["skills"] = dinfo["skills"]
        qv = _salary_quantitative(OCC_SALARY.get(occ_id, ""))
        if qv:
            occ_ld["estimatedSalary"] = {"@type": "MonetaryAmount",
                                         "currency": "JPY", "value": qv}
        ld = [breadcrumb, occ_ld] + ([itemlist] if itemlist else [])
        pages[occ_id] = page_shell(f"{name}に活かせる資格｜{SITE_NAME}", body, depth=1,
                                   noindex=noindex, desc=desc,
                                   path=f"shoku/{occ_id}.html", jsonld=ld)
        if not noindex:
            index_items.append((occ_id, name, major, shown))

    # 職種インデックス（site/shoku/index.html）— 分野別に逆引きの太い職種から
    from collections import OrderedDict
    index_items.sort(key=lambda t: (t[2], -t[3], t[1]))
    by_major = OrderedDict()
    for occ_id, name, major, shown in index_items:
        by_major.setdefault(major or "その他", []).append((occ_id, name, shown))
    blocks = ""
    toc = []
    OCC_TOP = 10
    for gi, (major, lst) in enumerate(by_major.items(), 1):
        def _li(t):
            oid, nm, sh = t
            return (f'<li><a href="{oid}.html">{esc(_occ_short(nm))}</a>'
                    f' <span class="muted">（{sh}資格）</span></li>')
        head = "".join(_li(t) for t in lst[:OCC_TOP])
        rest = lst[OCC_TOP:]
        more = (f'<details class="occ-more"><summary>残り{len(rest)}職種を表示</summary>'
                f'<ul class="results occ-list">{"".join(_li(t) for t in rest)}</ul></details>'
                if rest else "")
        toc.append(f'<a href="#og{gi}">{esc(major)}<span class="muted">{len(lst)}</span></a>')
        blocks += (f'<section class="occ-grp"><h2 class="hub-grp" id="og{gi}">{esc(major)}'
                   f'<span class="occ-grp-n">{len(lst)}職種</span></h2>'
                   f'<ul class="results occ-list">{head}</ul>{more}</section>')
    blocks = f'<nav class="occ-toc" aria-label="分野から選ぶ">{"".join(toc)}</nav>' + blocks
    total_occ = len(OCC)
    idx_body = (
        f'<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › 職種から探す</nav>'
        f"<h1>職種から資格を探す</h1>"
        f'<p class="lead">資格を取得して目指せる職種から、その職種に<strong>活かせる資格を逆引き</strong>'
        f'できます。資格ごとの「活かせる仕事」を正規化した職種データベース（全{total_occ}職種）。'
        f'検索・分野で絞り込めます（下の一覧は関連資格が複数ある{len(index_items)}職種）。</p>'
        '<div class="controls">'
        '<input id="occ-q" type="search" placeholder="職種名で検索（例: エンジニア, 整備, 事務）">'
        '<select id="occ-major" aria-label="分野で絞り込み"><option value="">分野（すべて）</option></select>'
        '</div>'
        '<p id="occ-status" class="muted"></p>'
        '<ul id="occ-results" class="results occ-list" hidden></ul>'
        f'<div id="occ-static">{blocks}</div>'
        '<p class="muted" style="margin-top:14px">※職種データは厚生労働省の職業情報提供サイト'
        '（job tag）等を出所に各資格の関連職業を整理・正規化したものです。'
        '検索は全職種が対象です（関連資格1件のみの職種も含みます）。</p>'
        '<script src="' + asset_url("../", "assets/occ-search.js") + '"></script>'
    )
    index_html = page_shell(f"職種から資格を探す｜{SITE_NAME}", idx_body, depth=1,
                            noindex=False,
                            desc="資格を取得して目指せる職種から、その職種に活かせる資格を逆引きできます。"
                                 "分野別に職種を一覧。",
                            path="shoku/index.html")
    return pages, index_html, index_items


def build_index(rows) -> str:
    pub = sum(1 for r in rows if r.get("status") == "published")
    majors = sorted({r["major_category"] for r in rows})
    by_slug = {r["slug"]: r for r in rows}

    def _short(r):
        return _rel_name(r["slug"])
    vs_links = ""
    for pslug, sa, sb, _ in COMPARE_PAIRS:
        ra, rb = by_slug.get(sa), by_slug.get(sb)
        if ra and rb and is_indexable_detail(ra) and is_indexable_detail(rb):
            vs_links += (f'<li><a href="vs/{pslug}.html">'
                         f'{esc(_short(ra))} と {esc(_short(rb))} の違い</a></li>')
    # --- 人気の資格（受験者数の多い順 上位8） ---
    ranked = sorted((r for r in rows
                     if applicants_num(r) is not None and is_indexable_detail(r)),
                    key=lambda r: -(applicants_num(r) or 0))
    pop = ranked[:8]
    pop_html = ""
    for i, r in enumerate(pop):
        more = " pop-card--more" if i >= 4 else ""
        facts = ""
        d = difficulty(r)
        if d:
            facts += (f'<li class="pop-card-diff"><span class="k">難易度</span>'
                      f'<span class="v">{_diff_badge_html(r)}</span></li>')
        sh = (STUDY.get(r["slug"], {}) or {}).get("study_hours", "")
        if sh:
            facts += f'<li><span class="k">学習目安</span><span class="v">{esc(fmt_nums_in_text(sh))}</span></li>'
        pop_html += (f'<a class="pop-card card-link{more}" href="c/{r["slug"]}.html">'
                     f'<div class="pop-card-head">'
                     f'<span class="pop-card-trophy" aria-hidden="true">{ICON_TROPHY}</span>'
                     f'<div class="pop-card-name">{esc(_short(r))}</div></div>'
                     f'<ul class="pop-card-facts">{facts}</ul></a>')

    # --- 分野から探す（収録数の多い順 上位8） ---
    mcount = Counter(r["major_category"] for r in rows)
    by_major = {}
    for r in rows:
        by_major.setdefault(r["major_category"], []).append(r)

    def _examples(m):
        cs = sorted(by_major[m], key=lambda r: -(applicants_num(r) or 0))
        return "・".join(_short(r) for r in cs[:3]) + "など"
    fld_html = ""
    for m in sorted(mcount, key=lambda m: -mcount[m])[:8]:
        fld_html += (f'<a class="field-card" href="bunya/{MAJOR_SLUGS.get(m, "other")}.html">'
                     f'<div class="icon">{field_icon(m)}</div>'
                     f'<div class="field-card-body">'
                     f'<div class="field-card-top"><h3>{esc(m).replace("・", "・<wbr>")}</h3>'
                     f'<span class="field-count">{mcount[m]}件</span></div>'
                     f'<p class="field-examples">{esc(_examples(m))}</p></div></a>')

    # --- よく比較される資格（COMPARE_PAIRS 先頭6） ---
    def _cmpname(r):
        return (_short(r).replace("ファイナンシャル・プランニング", "FP")
                .replace("ファイナンシャルプランニング", "FP"))
    cmp_html = ""
    _n = 0
    for pslug, sa, sb, intro in COMPARE_PAIRS:
        ra, rb = by_slug.get(sa), by_slug.get(sb)
        if not (ra and rb and is_indexable_detail(ra) and is_indexable_detail(rb)):
            continue
        cmp_html += (f'<a class="compare-card" href="vs/{pslug}.html">'
                     f'<span class="compare-tag">{esc(ra["major_category"])}</span>'
                     f'<div class="compare-names">{esc(_cmpname(ra))} <span class="compare-sep" aria-hidden="true">⇄</span> {esc(_cmpname(rb))}</div>'
                     f'<span class="compare-go" aria-hidden="true">→</span></a>')
        _n += 1
        if _n >= 6:
            break

    PURPOSE_ICON_JOB = ('<svg class="icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
                        ' stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                        '<path d="M12 3L2 8l10 5 10-5-10-5z"/><path d="M5 11v5c0 2.5 3.5 5 7 5s7-2.5 7-5v-5"/><path d="M22 8v6"/></svg>')
    PURPOSE_ICON_CHANGE = ('<svg class="icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
                           ' stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                           '<path d="M4 9h12l-3-3"/><path d="M20 9V5"/><path d="M20 15H8l3 3"/><path d="M4 15v4"/></svg>')
    PURPOSE_ICON_SKILL = ('<svg class="icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
                          ' stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                          '<path d="M4 18h16"/><path d="M7 15l4-6 3 3 5-7"/></svg>')

    suggest = ranked[:8]
    suggest_items = "".join(
        f'<li><button type="button" class="hero-suggest-item" role="option" '
        f'data-q="{esc(_short(r))}">{esc(_short(r))}'
        f'<span class="hero-suggest-meta">{esc(r["major_category"])}</span></button></li>'
        for r in suggest)

    body = f"""<section class="hero">
  <div class="hero-inner">
  <h1><span class="hero-h1-line">就職・転職・スキルアップの</span><span class="hero-h1-line">資格情報サイト</span></h1>
  <p class="hero-sub">日本国内の資格を <strong id="count">{len(rows):,}</strong> 件以上掲載。受験料・受験資格・試験形式・合格率・公式サイトを、公式の一次情報に基づいて整理しています。</p>
  <div class="hero-search">
    <span class="ico"><svg class="ico-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/></svg></span>
    <input id="q" type="search" role="combobox" placeholder="資格名で検索（例: 簿記, 宅建, ITパスポート）" aria-label="資格名で検索" autocomplete="off" aria-controls="heroSuggest" aria-expanded="false" aria-autocomplete="list">
    <div class="hero-suggest" id="heroSuggest" role="listbox" aria-label="よく探される資格" hidden>
      <p class="hero-suggest-label">よく探される資格</p>
      <ul class="hero-suggest-list">{suggest_items}</ul>
    </div>
  </div>
  <div class="hero-adv">
    <button type="button" class="hero-adv-toggle" id="heroAdvToggle" aria-expanded="false" aria-controls="heroAdvPanel">
      <svg class="ico-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M6 12h12"/><path d="M10 18h4"/></svg>
      <span>詳細検索</span>
      <svg class="hero-adv-caret" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>
    </button>
    <div class="hero-adv-panel" id="heroAdvPanel" hidden>
      <div class="hero-adv-grid">
        <div class="hero-adv-field"><label for="hero-major">分野</label><select id="hero-major" aria-label="分野で絞り込み"><option value="">すべて</option></select></div>
        <div class="hero-adv-field"><label for="hero-study">学習時間</label><select id="hero-study" aria-label="学習時間で絞り込み">
          <option value="">すべて</option>
          <option value="0-50">〜50時間</option>
          <option value="50-100">50〜100時間</option>
          <option value="100-300">100〜300時間</option>
          <option value="300-1000">300〜1000時間</option>
          <option value="1000-">1000時間以上</option>
        </select></div>
        <div class="hero-adv-field"><label for="hero-pass">合格率</label><select id="hero-pass" aria-label="合格率で絞り込み">
          <option value="">すべて</option>
          <option value="80-">80%以上</option>
          <option value="60-80">60〜80%</option>
          <option value="40-60">40〜60%</option>
          <option value="20-40">20〜40%</option>
          <option value="0-20">20%未満</option>
          <option value="unknown">データなし</option>
        </select></div>
        <div class="hero-adv-field"><label for="hero-frequency">実施頻度</label><select id="hero-frequency" aria-label="実施頻度で絞り込み">
          <option value="">すべて</option>
          <option value="anytime">通年・随時</option>
          <option value="once">年1回</option>
          <option value="twice">年2回</option>
          <option value="3plus">年3回以上</option>
          <option value="other">その他</option>
          <option value="unknown">データなし</option>
        </select></div>
        <div class="hero-adv-field"><label for="hero-sort">並び順</label><select id="hero-sort" aria-label="並び順">
          <option value="app-desc" selected>受験者数が多い順</option>
          <option value="study-asc">学習時間が短い順</option>
          <option value="study-desc">学習時間が長い順</option>
          <option value="pass-desc">合格率が高い順</option>
          <option value="pass-asc">合格率が低い順</option>
        </select></div>
      </div>
      <div class="hero-adv-foot">
        <label class="hero-adv-check"><input type="checkbox" id="hero-pub"> データ掲載のみ</label>
        <button type="button" class="hero-adv-apply" id="heroAdvApply">この条件で一覧を見る</button>
      </div>
    </div>
  </div>
  <p class="hero-result" id="heroResult" hidden></p>
  </div>
</section>

<section class="block block-band block-band--gray">
  <div class="block-head"><h2>人気の資格</h2><p>受験者数の多い順</p></div>
  <div class="popular-grid">{pop_html}</div>
  <p class="popular-more"><a href="feature/popular.html">人気資格をすべて見る →</a></p>
</section>

<section class="block block-band block-band--white" id="fields">
  <div class="block-head"><h2>分野から探す</h2></div>
  <div class="field-grid">{fld_html}</div>
  <p class="field-more"><a href="#all-certs">すべての分野・条件で絞り込む →</a></p>
</section>

<section class="block block-band block-band--gray block-compare" id="compare">
  <div class="block-head"><h2>よく比較される資格</h2><p>2つ以上を並べて違いを確認</p></div>
  <div class="compare-grid">{cmp_html}</div>
</section>

<section class="block block-band block-band--white block-all-certs" id="all-certs">
  <div class="block-head"><h2>すべての資格から探す</h2><p>資格名・分野・学習時間・合格率・実施頻度で絞り込み</p></div>
  <div class="all-certs-filters">
    <div class="filter-field"><label for="list-q">資格名</label><input type="search" id="list-q" placeholder="例: 簿記、宅建" aria-label="資格名で絞り込み"></div>
    <div class="filter-field"><label for="major">分野</label><select id="major" aria-label="分野で絞り込み"><option value="">すべて</option></select></div>
    <div class="filter-field"><label for="study">学習時間</label><select id="study" aria-label="学習時間で絞り込み">
      <option value="">すべて</option>
      <option value="0-50">〜50時間</option>
      <option value="50-100">50〜100時間</option>
      <option value="100-300">100〜300時間</option>
      <option value="300-1000">300〜1000時間</option>
      <option value="1000-">1000時間以上</option>
    </select></div>
    <div class="filter-field"><label for="pass">合格率</label><select id="pass" aria-label="合格率で絞り込み">
      <option value="">すべて</option>
      <option value="80-">80%以上</option>
      <option value="60-80">60〜80%</option>
      <option value="40-60">40〜60%</option>
      <option value="20-40">20〜40%</option>
      <option value="0-20">20%未満</option>
      <option value="unknown">データなし</option>
    </select></div>
    <div class="filter-field"><label for="frequency">実施頻度</label><select id="frequency" aria-label="実施頻度で絞り込み">
      <option value="">すべて</option>
      <option value="anytime">通年・随時</option>
      <option value="once">年1回</option>
      <option value="twice">年2回</option>
      <option value="3plus">年3回以上</option>
      <option value="other">その他</option>
      <option value="unknown">データなし</option>
    </select></div>
    <div class="filter-field"><label for="sort">並び順</label><select id="sort" aria-label="並び順">
      <option value="app-desc" selected>受験者数が多い順</option>
      <option value="study-asc">学習時間が短い順</option>
      <option value="study-desc">学習時間が長い順</option>
      <option value="pass-desc">合格率が高い順</option>
      <option value="pass-asc">合格率が低い順</option>
    </select></div>
  </div>
  <label class="all-certs-check"><input type="checkbox" id="f-pub"> データ掲載のみ</label>
  <span class="muted" id="studynote" style="display:none">学習時間は編集部調べの目安（非公式）</span>
  <div class="results-bar"><button type="button" id="clearFilters" class="clear-filters" hidden>× 条件をクリア</button></div>
  <p class="all-certs-count" id="allCertsCount"></p>
  <div class="all-certs-table-wrap">
    <table class="all-certs-table all-certs-table--5col">
      <colgroup><col class="all-certs-col-name"><col class="all-certs-col-major"><col class="all-certs-col-study"><col class="all-certs-col-pass"><col class="all-certs-col-freq"></colgroup>
      <thead>
        <tr>
          <th scope="col">資格名</th>
          <th scope="col">分野</th>
          <th scope="col">学習時間</th>
          <th scope="col">合格率</th>
          <th scope="col">実施頻度</th>
        </tr>
      </thead>
      <tbody id="results"><tr><td colspan="5" class="muted">読み込み中…</td></tr></tbody>
    </table>
  </div>
  <nav class="pagination" id="pagination" aria-label="資格一覧のページ送り" hidden></nav>
</section>

<script src="{asset_url('', 'assets/search.js')}"></script>
"""
    site_ld = [
        {"@context": "https://schema.org", "@type": "WebSite",
         "name": SITE_NAME, "url": BASE_URL + "/",
         "potentialAction": {"@type": "SearchAction",
                             "target": {"@type": "EntryPoint",
                                        "urlTemplate": BASE_URL + "/?q={search_term_string}"},
                             "query-input": "required name=search_term_string"}},
        {"@context": "https://schema.org", "@type": "Organization",
         "name": SITE_NAME, "url": BASE_URL + "/",
         "logo": BASE_URL + "/assets/favicon.svg",
         "image": BASE_URL + "/assets/og.png",
         "description": "日本国内の資格を、各資格の公式の一次情報に基づいて整理・"
                        "掲載する資格情報サイト。受験料・受験資格・試験形式・合格率・"
                        "実施団体・公式サイトを横断的に検索・比較できます。"},
    ]
    return page_shell(
        f"{SITE_NAME}｜就職・転職・スキルアップの資格を検索・比較（{len(rows)}件以上）",
        body, depth=0, noindex=False,
        desc=SITE_DESC, path="", jsonld=site_ld)


def build_compare() -> str:
    body = f"""<nav class="crumbs" aria-label="パンくずリスト"><a href="index.html">トップ</a> › 比較</nav>
<h1>資格を比較</h1>
<p class="lead">選択した資格を並べて比較します（最大4件）。数値・制度は各資格の公式情報で必ずご確認ください。</p>
<div id="cmpVerdict"></div>
<div id="cmpRadar"></div>
<div id="cmp" class="cmp-wrap"><p class="muted">読み込み中…</p></div>
<div id="cmpPicker"></div>
<p style="margin-top:18px"><a href="index.html">← 検索に戻って選び直す</a></p>
<script src="{asset_url('', 'assets/compare.js')}"></script>
"""
    return page_shell(f"資格を比較｜{SITE_NAME}", body, depth=0, noindex=False,
                      desc="選んだ資格を受験料・試験形式・受験資格・合格率などで横並びに比較できます。",
                      path="compare.html")


def build_courses_page(indexable):
    """おすすめの試験対策講座一覧。表形式・キーワードで絞り込み。"""
    cert_info = {r["slug"]: r for r in indexable}
    table_rows = []
    has_aff = False
    for slug in sorted(MATERIALS, key=lambda s: cert_info.get(s, {}).get("name", s)):
        if slug not in cert_info:
            continue
        courses = courses_for_slug(slug)
        if not courses:
            continue
        cert = cert_info[slug]
        for m in courses:
            # 同一アフィ講座を複数資格に出している場合、一覧は代表資格のみ
            primary = COURSE_LIST_PRIMARY_BY_TITLE.get(m.get("title", ""))
            if primary and slug != primary:
                continue
            if m["affiliate"]:
                has_aff = True
            link = m["affiliate"] or m["url"]
            rel = "sponsored nofollow noopener" if m["affiliate"] else "nofollow noopener"
            if link:
                title_cell = (
                    f'<a href="{esc(link)}" rel="{rel}" target="_blank">'
                    f'{esc(m["title"])} <span class="course-ext" aria-hidden="true">↗</span></a>')
            else:
                title_cell = esc(m["title"])
            table_rows.append(
                f'<tr>'
                f'<td class="courses-cell-name">'
                f'<a href="c/{esc(slug)}.html">{esc(cert["name"])}</a></td>'
                f'<td class="courses-cell-title">{title_cell}</td>'
                f'</tr>')

    n = len(table_rows)
    pr = '<span class="pr-badge">PR</span>' if has_aff else ""

    if table_rows:
        tbody = "".join(table_rows) + (
            '<tr id="course-empty" hidden>'
            '<td colspan="2" class="empty-state">'
            '条件に一致する講座が見つかりませんでした。キーワードを短くしてみてください。</td></tr>')
    else:
        tbody = (
            '<tr><td colspan="2" class="empty-state">'
            '現在、掲載中の講座はありません。</td></tr>')

    body = f"""<nav class="crumbs" aria-label="パンくずリスト"><a href="index.html">トップ</a> › おすすめの試験対策講座</nav>
<h1>おすすめの試験対策講座{pr}</h1>
<p class="lead">資格別の通信講座・オンライン講座を一覧表で掲載しています。
キーワードで絞り込み、1つの資格に複数ある講座も横並びで比較できます。</p>
<section class="courses-partner">
<h2>運営者の資格別 対策サイト</h2>
<p class="muted courses-partner-lead">宅建・FP・危険物などは、当サイト運営者が制作する対策サイトで
体系的に学べます（無料で読めるコンテンツ中心）。</p>
<div class="partner-grid">{partner_cards_html()}</div>
</section>
<h2 class="courses-list-h">資格別の通信講座一覧</h2>
<div class="controls course-controls">
<label class="course-filter-field">
<span class="course-filter-label">キーワード</span>
<input id="course-q" type="search" placeholder="資格名・講座名で検索" aria-controls="course-table">
</label>
</div>
<p id="course-count" class="courses-count muted" aria-live="polite">{n}件</p>
<div class="all-certs-table-wrap courses-table-wrap">
<table class="all-certs-table courses-table" id="course-table">
<colgroup>
<col class="courses-col-name"><col class="courses-col-title">
</colgroup>
<thead><tr>
<th>資格名</th><th>講座名</th>
</tr></thead>
<tbody>{tbody}</tbody>
</table>
</div>
<p class="muted courses-foot">最新の価格・開講状況・カリキュラムは各提供元の公式情報で必ずご確認ください。
各資格の詳細ページにも、テキスト・講座の例を掲載しています。</p>
<script src="{asset_url('', 'assets/courses-search.js')}"></script>"""

    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList",
          "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE_URL + "/"},
              {"@type": "ListItem", "position": 2, "name": "おすすめの試験対策講座"}]}
    return page_shell(f"おすすめの試験対策講座｜{SITE_NAME}", body, depth=0, noindex=False,
                      desc="資格別におすすめの通信講座・オンライン講座を紹介。"
                           "簿記・宅建・ITパスポートなど人気資格の試験対策講座を編集部が選定。",
                      path="courses.html", jsonld=ld)


SEARCH_JS = """(function(){
  var q=document.getElementById('q'),listQ=document.getElementById('list-q'),
      majorSel=document.getElementById('major'),sortSel=document.getElementById('sort'),
      studySel=document.getElementById('study'),passSel=document.getElementById('pass'),
      freqSel=document.getElementById('frequency'),
      fPub=document.getElementById('f-pub'),
      studyNote=document.getElementById('studynote'),
      results=document.getElementById('results'),
      countEl=document.getElementById('allCertsCount'),
      pagination=document.getElementById('pagination'),
      count=document.getElementById('count'),
      heroResult=document.getElementById('heroResult'),
      heroSuggest=document.getElementById('heroSuggest'),
      clearBtn=document.getElementById('clearFilters'),
      heroMajorSel=document.getElementById('hero-major'),
      heroStudySel=document.getElementById('hero-study'),
      heroPassSel=document.getElementById('hero-pass'),
      heroFreqSel=document.getElementById('hero-frequency'),
      heroSortSel=document.getElementById('hero-sort'),
      heroPub=document.getElementById('hero-pub'),
      heroAdvToggle=document.getElementById('heroAdvToggle'),
      heroAdvPanel=document.getElementById('heroAdvPanel'),
      heroAdvApply=document.getElementById('heroAdvApply');
  var DATA=[], activeTags=new Set(), currentPage=1, PAGE_SIZE=20, resetPage=true,TROPHY=__TROPHY_HTML__;
  var legacyType='',legacyIndustry='';
  function esc(s){return (s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function fmtN(n){return Number(n).toLocaleString('ja-JP');}
  function certDisplayName(x){return (x&&(x.display_name||x.name))||'';}
  // 検索用正規化: 小文字化・全角英数→半角・ひらがな→カタカナ・空白/中点/括弧の除去
  function norm(s){
    s=(s||'').toLowerCase();
    s=s.replace(/[Ａ-Ｚａ-ｚ０-９]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-0xFEE0);});
    s=s.replace(/[ぁ-ゖ]/g,function(c){return String.fromCharCode(c.charCodeAt(0)+0x60);});
    s=s.replace(/[\s・･·()（）　]/g,'');
    // 「〜試験」「〜資格」を付けて入力しても見つかるよう、両側から除く
    return s.replace(/試験|資格/g,'');
  }
  function searchText(x){
    if(!x._st)x._st=norm([x.name,x.display_name||''].concat(x.aliases||[]).join(' '))+'|'+norm(x.reading||'');
    return x._st;
  }
  function opt(sel,v){var o=document.createElement('option');o.value=v;o.textContent=v;sel.appendChild(o);}
  function passNum(x){var m=(x.pass_rate||'').replace(/,/g,'').match(/([0-9]+(?:\\.[0-9]+)?)\\s*%/);return m?parseFloat(m[1]):null;}
  function studyLow(x){var m=(x.study_hours||'').replace(/,/g,'').match(/([0-9]+)/);return m?parseInt(m[1],10):null;}
  function appNum(x){var m=(x.applicants||'').replace(/,/g,'').match(/([0-9]+)\\s*[人名]/);return m?parseInt(m[1],10):null;}
  function queryText(){return ((q&&q.value)||(listQ&&listQ.value)||'').trim().toLowerCase();}
  function syncQueryInputs(src){
    var v=src?src.value:'';
    if(q&&src!==q)q.value=v;
    if(listQ&&src!==listQ)listQ.value=v;
  }
  function freqBucket(f){
    f=(f||'').trim();
    if(!f)return 'unknown';
    if(/休止/.test(f))return 'other';
    if(/通年|随時|CBT|ネット/i.test(f))return 'anytime';
    if(/年5回|年6回|年複数|年[34]回/.test(f))return '3plus';
    if(/年2回/.test(f))return 'twice';
    if(/年1回/.test(f))return 'once';
    return 'other';
  }
  function passHit(x,band){
    var v=passNum(x);
    if(band==='unknown')return v===null;
    if(v===null)return false;
    if(band==='80-')return v>=80;
    var p=band.split('-'),lo=parseFloat(p[0],10),hi=p[1]===''?Infinity:parseFloat(p[1],10);
    return v>=lo&&v<hi;
  }
  function syncURL(){
    try{
      var p=new URLSearchParams();
      var qt=queryText();
      if(qt)p.set('q',qt);
      if(majorSel.value)p.set('major',majorSel.value);
      if(studySel.value)p.set('study',studySel.value);
      if(passSel&&passSel.value)p.set('pass',passSel.value);
      if(freqSel&&freqSel.value)p.set('frequency',freqSel.value);
      if(sortSel.value&&sortSel.value!=='app-desc')p.set('sort',sortSel.value);
      if(fPub.checked)p.set('pub','1');
      if(activeTags.size)p.set('tag',[].slice.call(activeTags).join(','));
      if(legacyType)p.set('type',legacyType);
      if(legacyIndustry)p.set('industry',legacyIndustry);
      if(currentPage>1)p.set('page',String(currentPage));
      var qs=p.toString();
      history.replaceState(null,'',qs?('?'+qs):location.pathname);
    }catch(e){}
  }
  function studyHit(x,band){
    var v=studyLow(x); if(v===null)return false;
    var p=band.split('-'),lo=parseInt(p[0],10),hi=p[1]===''?Infinity:parseInt(p[1],10);
    return v>=lo&&v<hi;
  }
  function renderPagination(total){
    if(!pagination)return;
    var pages=Math.max(1,Math.ceil(total/PAGE_SIZE));
    if(total<=PAGE_SIZE){pagination.innerHTML='';pagination.hidden=true;return;}
    pagination.hidden=false;
    if(currentPage>pages)currentPage=pages;
    var start=(currentPage-1)*PAGE_SIZE+1;
    var end=Math.min(currentPage*PAGE_SIZE,total);
    var links='';
    links+='<button type="button" class="pagination-btn'+(currentPage<=1?' is-disabled':'')+'" data-page="'+(currentPage-1)+'"'+(currentPage<=1?' aria-disabled="true"':'')+'>← 前へ</button>';
    var nums=[];
    for(var i=1;i<=pages;i++){
      if(i===1||i===pages||Math.abs(i-currentPage)<=1)nums.push(i);
      else if(nums[nums.length-1]!=='…')nums.push('…');
    }
    nums.forEach(function(n){
      if(n==='…')links+='<span class="pagination-ellipsis" aria-hidden="true">…</span>';
      else links+='<button type="button" class="pagination-num'+(n===currentPage?' is-current':'')+'" data-page="'+n+'"'+(n===currentPage?' aria-current="page"':'')+'>'+n+'</button>';
    });
    links+='<button type="button" class="pagination-btn'+(currentPage>=pages?' is-disabled':'')+'" data-page="'+(currentPage+1)+'"'+(currentPage>=pages?' aria-disabled="true"':'')+'>次へ →</button>';
    pagination.innerHTML='<span class="pagination-status">'+fmtN(start)+'–'+fmtN(end)+'件 / 全'+fmtN(total)+'件</span><div class="pagination-links">'+links+'</div>';
  }
  function render(){
    if(resetPage){currentPage=1;resetPage=false;}
    var t=queryText(),mj=majorSel.value,sk=sortSel.value||'app-desc',
        band=studySel.value,pBand=passSel?passSel.value:'',fBand=freqSel?freqSel.value:'';
    if(studyNote)studyNote.style.display=band?'inline':'none';
    var tn=norm(t);
    var out=DATA.filter(function(x){
      if(mj&&x.major!==mj)return false;
      if(legacyType&&x.type!==legacyType)return false;
      if(tn&&searchText(x).indexOf(tn)<0)return false;
      if(fPub.checked&&x.status!=='published')return false;
      if(legacyIndustry&&(x.industries||[]).indexOf(legacyIndustry)<0)return false;
      if(band&&!studyHit(x,band))return false;
      if(pBand&&!passHit(x,pBand))return false;
      if(fBand&&freqBucket(x.frequency)!==fBand)return false;
      if(activeTags.size){
        var tg=x.tags||[],ok=true;
        activeTags.forEach(function(a){if(tg.indexOf(a)<0)ok=false;});
        if(!ok)return false;
      }
      return true;
    });
    var key=sk.indexOf('app')===0?appNum:(sk.indexOf('study')===0?studyLow:(sk.indexOf('pass')===0?passNum:appNum)), asc=sk.indexOf('asc')>=0;
    out=out.slice().sort(function(a,b){
      var va=key(a),vb=key(b);
      if(va===null&&vb===null)return 0;
      if(va===null)return 1; if(vb===null)return -1;
      return asc?va-vb:vb-va;
    });
    var pages=Math.max(1,Math.ceil(out.length/PAGE_SIZE));
    if(currentPage>pages)currentPage=pages;
    var sliceStart=(currentPage-1)*PAGE_SIZE;
    var pageItems=out.slice(sliceStart,sliceStart+PAGE_SIZE);
    var anyFilter=t||mj||band||pBand||fBand||activeTags.size||fPub.checked||legacyType||legacyIndustry;
    if(clearBtn)clearBtn.hidden=!anyFilter;
    if(countEl){
      if(out.length){
        countEl.innerHTML='全 <strong>'+fmtN(out.length)+'</strong> 件 · '+fmtN(sliceStart+1)+'–'+fmtN(sliceStart+pageItems.length)+'件を表示';
      } else countEl.textContent='該当する資格はありません';
    }
    if(heroResult){
      if(anyFilter){
        heroResult.hidden=false;
        heroResult.innerHTML=(t?'「<strong>'+esc(t)+'</strong>」を含む資格 ':'絞り込み結果 ')+
          '<strong>'+fmtN(out.length)+'</strong> 件 <a href="#all-certs">一覧へ ↓</a>';
      } else { heroResult.hidden=true; heroResult.innerHTML=''; }
    }
    results.innerHTML=pageItems.map(function(x){
      var study=x.study_hours?esc(x.study_hours):'—';
      var pass=x.pass_rate?esc(x.pass_rate):'—';
      var freq=x.frequency?esc(x.frequency):'—';
      return '<tr class="cert-row" tabindex="0" data-href="c/'+esc(x.slug)+'.html">'+
        '<td class="all-certs-name"><span class="all-certs-name-inner">'+
        (x.popular?TROPHY:'')+
        '<span class="all-certs-name-text">'+esc(certDisplayName(x))+'</span></span></td>'+
        '<td class="all-certs-cell all-certs-cell--major">'+esc(x.major)+'</td>'+
        '<td class="all-certs-cell all-certs-num all-certs-cell--study'+(x.study_hours?'':' is-empty')+'">'+study+'</td>'+
        '<td class="all-certs-cell all-certs-num all-certs-cell--pass'+(x.pass_rate?'':' is-empty')+'">'+pass+'</td>'+
        '<td class="all-certs-cell all-certs-cell--freq'+(x.frequency?'':' is-empty')+'">'+freq+'</td></tr>';
    }).join('')||'<tr><td colspan="5" class="empty-state">条件に一致する資格が見つかりませんでした。<br>キーワードを短くするか、上の「× 条件をクリア」で絞り込みを解除してください。</td></tr>';
    renderPagination(out.length);
    syncURL();
  }
  if(pagination)pagination.addEventListener('click',function(e){
    var btn=e.target.closest('[data-page]');
    if(!btn||btn.classList.contains('is-disabled'))return;
    var p=parseInt(btn.getAttribute('data-page'),10);
    if(!p||p===currentPage)return;
    currentPage=p; render();
    var sec=document.getElementById('all-certs'); if(sec)sec.scrollIntoView({behavior:'smooth',block:'start'});
  });
  if(results){
    results.addEventListener('click',function(e){
      var tr=e.target.closest('tr.cert-row');
      if(!tr)return;
      var href=tr.getAttribute('data-href');
      if(href)location.href=href;
    });
    results.addEventListener('keydown',function(e){
      if(e.key!=='Enter'&&e.key!==' ')return;
      var tr=e.target.closest('tr.cert-row');
      if(!tr)return;
      e.preventDefault();
      var href=tr.getAttribute('data-href');
      if(href)location.href=href;
    });
  }
  fetch('data/certifications.json').then(function(r){return r.json();}).then(function(all){
    DATA=all; if(count)count.textContent=fmtN(all.length);
    var majors={};
    all.forEach(function(x){majors[x.major]=1;});
    Object.keys(majors).sort().forEach(function(v){opt(majorSel,v);if(heroMajorSel)opt(heroMajorSel,v);});
    var p=new URLSearchParams(location.search);
    if(p.get('q')){syncQueryInputs({value:p.get('q')});}
    if(p.get('major'))majorSel.value=p.get('major');
    if(p.get('study'))studySel.value=p.get('study');
    if(passSel&&p.get('pass'))passSel.value=p.get('pass');
    if(freqSel&&p.get('frequency'))freqSel.value=p.get('frequency');
    sortSel.value=p.get('sort')||'app-desc';
    if(p.get('pub')==='1')fPub.checked=true;
    if(p.get('page'))currentPage=Math.max(1,parseInt(p.get('page'),10)||1);
    if(p.get('tag')){p.get('tag').split(',').forEach(function(tg){activeTags.add(tg);});}
    if(p.get('type'))legacyType=p.get('type');
    if(p.get('industry'))legacyIndustry=p.get('industry');
    if(location.hash==='#all')location.hash='#all-certs';
    syncAdvFromMain();
    if(advActive())setAdvOpen(true);
    render();
  });
  function onFilter(){resetPage=true;render();}
  function onQueryInput(e){syncQueryInputs(e.target);onFilter();}
  var suggestList=heroSuggest?heroSuggest.querySelector('.hero-suggest-list'):null;
  var suggestLabel=heroSuggest?heroSuggest.querySelector('.hero-suggest-label'):null;
  var staticSuggest=suggestList?suggestList.innerHTML:'';
  function showHeroSuggest(filter){
    if(!heroSuggest||!q||!suggestList)return;
    var t=norm((filter||'').trim());
    if(!t){
      suggestList.innerHTML=staticSuggest;
      if(suggestLabel)suggestLabel.textContent='よく探される資格';
      heroSuggest.hidden=false;q.setAttribute('aria-expanded','true');return;
    }
    if(!DATA.length){heroSuggest.hidden=true;q.setAttribute('aria-expanded','false');return;}
    var hits=DATA.filter(function(x){return searchText(x).indexOf(t)>=0;});
    hits.sort(function(a,b){
      var pa=a.popular?1:0,pb=b.popular?1:0;
      if(pa!==pb)return pb-pa;
      return (appNum(b)||0)-(appNum(a)||0);
    });
    hits=hits.slice(0,8);
    if(!hits.length){heroSuggest.hidden=true;q.setAttribute('aria-expanded','false');return;}
    if(suggestLabel)suggestLabel.textContent='候補の資格';
    suggestList.innerHTML=hits.map(function(x){
      return '<li><a class="hero-suggest-item" href="c/'+esc(x.slug)+'.html">'+esc(certDisplayName(x))+
        '<span class="hero-suggest-meta">'+esc(x.major)+'</span></a></li>';
    }).join('');
    heroSuggest.hidden=false;q.setAttribute('aria-expanded','true');
  }
  function hideHeroSuggest(){
    if(!heroSuggest)return;
    heroSuggest.hidden=true;
    if(q)q.setAttribute('aria-expanded','false');
  }
  if(q)q.addEventListener('input',function(e){showHeroSuggest(e.target.value);onQueryInput(e);});
  if(listQ)listQ.addEventListener('input',onQueryInput);
  [majorSel,sortSel,studySel,passSel,freqSel].forEach(function(el){if(el)el.addEventListener('input',onFilter);});
  fPub.addEventListener('change',onFilter);
  // 詳細検索（ヒーロー内パネル）— 本体フィルタと双方向同期
  var advPairs=[[heroMajorSel,majorSel],[heroStudySel,studySel],[heroPassSel,passSel],[heroFreqSel,freqSel],[heroSortSel,sortSel]];
  function syncAdvFromMain(){
    advPairs.forEach(function(p){if(p[0]&&p[1]&&p[0].value!==p[1].value)p[0].value=p[1].value;});
    if(heroPub)heroPub.checked=fPub.checked;
  }
  function advActive(){
    return !!(majorSel.value||studySel.value||(passSel&&passSel.value)||(freqSel&&freqSel.value)||
      (sortSel.value&&sortSel.value!=='app-desc')||fPub.checked);
  }
  function setAdvOpen(open){
    if(!heroAdvPanel||!heroAdvToggle)return;
    heroAdvPanel.hidden=!open;
    heroAdvToggle.setAttribute('aria-expanded',open?'true':'false');
    heroAdvToggle.classList.toggle('is-open',open);
  }
  advPairs.forEach(function(p){
    var hero=p[0],main=p[1];if(!hero||!main)return;
    hero.addEventListener('input',function(){main.value=hero.value;onFilter();});
    main.addEventListener('input',function(){if(hero.value!==main.value)hero.value=main.value;});
  });
  if(heroPub){
    heroPub.addEventListener('change',function(){fPub.checked=heroPub.checked;onFilter();});
    fPub.addEventListener('change',function(){heroPub.checked=fPub.checked;});
  }
  if(heroAdvToggle&&heroAdvPanel)heroAdvToggle.addEventListener('click',function(){setAdvOpen(heroAdvPanel.hidden);});
  if(heroAdvApply)heroAdvApply.addEventListener('click',function(){
    onFilter();
    var sec=document.getElementById('all-certs');
    if(sec)sec.scrollIntoView({behavior:'smooth',block:'start'});
  });
  if(q){
    q.addEventListener('focus',function(){showHeroSuggest(q.value);});
    q.addEventListener('blur',function(){setTimeout(hideHeroSuggest,150);});
    q.addEventListener('keydown',function(e){
      if(e.key==='Escape'){hideHeroSuggest();return;}
      if(e.key==='Enter'){hideHeroSuggest();var a=document.getElementById('all-certs');if(a){e.preventDefault();a.scrollIntoView();}}
    });
  }
  if(heroSuggest){
    heroSuggest.addEventListener('mousedown',function(e){e.preventDefault();});
    heroSuggest.addEventListener('click',function(e){
      var btn=e.target.closest('.hero-suggest-item');
      if(!btn)return;
      if(btn.tagName==='A')return; // 動的候補は詳細ページへそのまま遷移
      var val=btn.getAttribute('data-q')||'';
      syncQueryInputs({value:val});
      hideHeroSuggest();
      onFilter();
      var sec=document.getElementById('all-certs');
      if(sec)sec.scrollIntoView({behavior:'smooth',block:'start'});
    });
  }
  if(listQ)listQ.addEventListener('keydown',function(e){
    if(e.key==='Enter'){e.preventDefault();onFilter();}
  });
  if(clearBtn)clearBtn.addEventListener('click',function(){
    syncQueryInputs({value:''});
    majorSel.value='';studySel.value='';
    if(passSel)passSel.value='';
    if(freqSel)freqSel.value='';
    sortSel.value='app-desc';fPub.checked=false;
    legacyType='';legacyIndustry='';
    syncAdvFromMain();
    activeTags.clear();resetPage=true;render();
  });
})();
"""

SEARCH_JS = SEARCH_JS.replace(
    "__TROPHY_HTML__",
    json.dumps(f'<span class="all-certs-trophy" aria-hidden="true">{ICON_TROPHY}</span>'))


COMPARE_BAR_JS = """(function(){
  var MAX=4;
  function load(){try{return JSON.parse(localStorage.getItem('cmp')||'[]');}catch(e){return [];}}
  function names(){try{return JSON.parse(localStorage.getItem('cmpNames')||'{}');}catch(e){return {};}}
  function save(a,nm){try{localStorage.setItem('cmp',JSON.stringify(a));localStorage.setItem('cmpNames',JSON.stringify(nm));}catch(e){}}
  function esc(s){return (s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function toggle(slug,name){
    var a=load(),nm=names(),i=a.indexOf(slug);
    if(i>=0){a.splice(i,1);delete nm[slug];}
    else{if(a.length>=MAX){alert('比較は最大'+MAX+'件までです');return;}a.push(slug);if(name)nm[slug]=name;}
    save(a,nm);refresh();
  }
  function remove(slug){var a=load(),nm=names(),i=a.indexOf(slug);if(i>=0){a.splice(i,1);delete nm[slug];save(a,nm);refresh();}}
  function clear(){save([],{});refresh();}
  function refresh(){
    var a=load(),nm=names();
    var sel={};a.forEach(function(s){sel[s]=1;});
    var btns=document.querySelectorAll('.cmp-add-btn[data-slug]');
    for(var i=0;i<btns.length;i++){
      var b=btns[i],on=!!sel[b.getAttribute('data-slug')];
      b.classList.toggle('is-active',on);
      b.textContent=on?'✓ 比較中':'＋ 比較';
      b.setAttribute('aria-pressed',on?'true':'false');
    }
    var bar=document.getElementById('cmpbar');
    if(!bar)return;
    if(!a.length){bar.className='cmpbar';bar.innerHTML='';document.body.classList.remove('cmp-open');return;}
    var base=bar.getAttribute('data-base')||'';
    var pills=a.map(function(s){return '<span class="pill"><span class="pill-n">'+esc(nm[s]||s)+'</span> <button type="button" data-rm="'+esc(s)+'" aria-label="比較から外す">×</button></span>';}).join('');
    bar.className='cmpbar on';
    bar.innerHTML='<div class="cmpbar-inner"><span class="cmpbar-lbl">比較リスト</span><div class="cmpbar-pills">'+pills+'</div>'+
      '<a class="btn btn-sm" href="'+base+'compare.html?ids='+a.join(',')+'">'+a.length+'件を比較する →</a>'+
      '<button type="button" class="btn-ghost" data-cmpclear>クリア</button></div>';
    document.body.classList.add('cmp-open');
  }
  document.addEventListener('click',function(e){
    var t=e.target;
    var add=t.closest?t.closest('.cmp-add-btn[data-slug]'):null;
    if(add){e.preventDefault();toggle(add.getAttribute('data-slug'),add.getAttribute('data-name'));return;}
    var rm=t.closest?t.closest('[data-rm]'):null;
    if(rm){e.preventDefault();remove(rm.getAttribute('data-rm'));return;}
    if(t.closest&&t.closest('[data-cmpclear]')){clear();return;}
  });
  window.CmpBar={refresh:refresh,toggle:toggle,get:load};
  if(document.readyState!=='loading')refresh();
  else document.addEventListener('DOMContentLoaded',refresh);
})();
"""


COMPARE_JS = """(function(){
  var p=new URLSearchParams(location.search);
  var ids=(p.get('ids')||'').split(',').filter(Boolean);
  var root=document.getElementById('cmp');
  function esc(s){return (s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  var MAX=4,MAP={},CUR=[];
  // この画面では下の「資格を追加・入れ替える」で選び直せるので、画面下の比較リストの帯は出さない（表に重なるため）
  document.documentElement.classList.add('is-compare-page');
  function nrm(s){s=(s||'').toLowerCase();
    s=s.replace(/[Ａ-Ｚａ-ｚ０-９]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-0xFEE0);});
    s=s.replace(/[ぁ-ゖ]/g,function(c){return String.fromCharCode(c.charCodeAt(0)+0x60);});
    return s.replace(/[\\s・･·()（）　]/g,'');}
  function label(x){return x.display_name||x.name;}
  function appN(x){var m=(x.applicants||'').replace(/,/g,'').match(/([0-9]+)\\s*[人名]/);return m?parseInt(m[1],10):0;}
  // 比較する資格を選び直したら、比較リスト（画面下の帯）にも同じ内容を入れて、選んだ資格で表示し直す
  function go(list){
    var nm={};try{nm=JSON.parse(localStorage.getItem('cmpNames')||'{}');}catch(e){}
    var keep={};list.forEach(function(s){keep[s]=1;if(MAP[s])nm[s]=label(MAP[s]);});
    Object.keys(nm).forEach(function(k){if(!keep[k])delete nm[k];});
    try{localStorage.setItem('cmp',JSON.stringify(list));localStorage.setItem('cmpNames',JSON.stringify(nm));}catch(e){}
    location.href='compare.html'+(list.length?'?ids='+list.join(','):'');
  }
  function addBtn(x){return '<button type="button" class="cmp-pick-add" data-cmp-add="'+esc(x.slug)+'">＋ '+esc(label(x))+'</button>';}
  function picker(all,cur,empty){
    var h='<section class="cmp-picker" aria-labelledby="cmpPickerH"><h2 class="cmp-verdict-title" id="cmpPickerH">'+(empty?'比較する資格を選ぶ':'資格を追加・入れ替える')+'</h2>';
    if(empty)h+='<p class="muted cmp-pick-note">資格名を入れて選ぶと、この画面で並べて比べられます（最大'+MAX+'件）。各資格のページの「＋ 比較」からも選べます。</p>';
    if(cur.length){
      h+='<ul class="cmp-picked">'+cur.map(function(x){return '<li><span>'+esc(label(x))+'</span><button type="button" data-cmp-del="'+esc(x.slug)+'" aria-label="'+esc(label(x))+'を比較から外す">×</button></li>';}).join('')+'</ul>';
      if(empty)h+='<p><a class="btn btn-sm" href="compare.html?ids='+cur.map(function(x){return x.slug;}).join(',')+'">比較リストの'+cur.length+'件を比べる →</a></p>';
      else if(cur.length===1)h+='<p class="muted cmp-pick-note">もう1件以上選ぶと、並べて比べられます。</p>';
    }
    if(cur.length>=MAX)h+='<p class="muted cmp-pick-note">比較できるのは'+MAX+'件までです。入れ替えるときは、×で外してから選んでください。</p>';
    else{
      h+='<div class="cmp-pick-box"><label for="cmpPickQ" class="sr-only">比較に追加する資格名</label>'+
        '<input id="cmpPickQ" class="cmp-pick-q" type="search" placeholder="資格名で探す（例: 宅建、簿記、FP）" autocomplete="off" enterkeyhint="search">'+
        '<div class="cmp-pick-list" id="cmpPickList" hidden></div></div>';
      if(empty){
        var sel={};cur.forEach(function(x){sel[x.slug]=1;});
        var pop=all.filter(function(x){return x.popular&&!sel[x.slug];}).sort(function(a,b){return appN(b)-appN(a);}).slice(0,12);
        if(pop.length)h+='<p class="cmp-pick-pop-lbl">受験者の多い資格から選ぶ</p><div class="cmp-pick-pop">'+pop.map(addBtn).join('')+'</div>';
      }
    }
    return h+'</section>';
  }
  function suggest(all,q){
    var n=nrm(q);if(!n)return [];
    var sel={};CUR.forEach(function(s){sel[s]=1;});
    var hit=[];
    all.forEach(function(x){
      if(sel[x.slug])return;
      var keys=[x.name,x.display_name,x.reading].concat(x.aliases||[]).map(nrm),best=-1;
      keys.forEach(function(k){if(!k)return;var i=k.indexOf(n);if(i<0)return;var sc=i===0?2:1;if(sc>best)best=sc;});
      if(best>=0)hit.push([best+(x.popular?1:0),appN(x),x]);
    });
    hit.sort(function(a,b){return b[0]-a[0]||b[1]-a[1];});
    return hit.slice(0,8).map(function(h){return h[2];});
  }
  function bindPicker(all){
    var q=document.getElementById('cmpPickQ'),list=document.getElementById('cmpPickList');
    if(q&&list){
      q.addEventListener('input',function(){
        var r=suggest(all,q.value);
        if(!q.value.trim()){list.hidden=true;list.innerHTML='';return;}
        list.innerHTML=r.length?r.map(addBtn).join(''):'<p class="muted cmp-pick-none">該当する資格が見つかりません。別の言い方でお試しください。</p>';
        list.hidden=false;
      });
      q.addEventListener('keydown',function(e){
        if(e.key!=='Enter')return;e.preventDefault();
        var b=list.querySelector('[data-cmp-add]');if(b)b.click();
      });
    }
  }
  document.addEventListener('click',function(e){
    var t=e.target.closest?e.target:null;if(!t)return;
    var a=t.closest('[data-cmp-add]');
    if(a){e.preventDefault();var s=a.getAttribute('data-cmp-add');if(CUR.indexOf(s)<0&&CUR.length<MAX)go(CUR.concat([s]));return;}
    var d=t.closest('[data-cmp-del]');
    if(d){e.preventDefault();var s2=d.getAttribute('data-cmp-del');go(CUR.filter(function(x){return x!==s2;}));}
  });
  function feeNum(x){var m=(x.fee||'').replace(/,/g,'').match(/([0-9]+)\\s*円/);return m?parseInt(m[1],10):null;}
  function passNum(x){var m=(x.pass_rate||'').replace(/,/g,'').match(/([0-9]+(?:\\.[0-9]+)?)\\s*%/);return m?parseFloat(m[1]):null;}
  function studyNum(x){var a=(x.study_hours||'').replace(/,/g,'').match(/[0-9]+/g);if(!a)return null;var m=0;a.forEach(function(n){n=parseInt(n,10);if(n>m)m=n;});return m||null;}
  function clamp(v){return Math.max(0,Math.min(100,v));}
  function easeScore(x){var t=x.tags||[],s=35;
    if(t.indexOf('受験資格なし')>=0||/(なし|不問|制限なし)/.test(x.eligibility||''))s+=35;
    if(t.indexOf('CBT・ネット試験')>=0||/CBT|ネット/.test(x.exam_format||''))s+=20;
    if(/通年|随時|年[3-9]回|年複数/.test(x.frequency||''))s+=10;
    return clamp(s);}
  var RADAR_AXES=['難易度','学習量','合格率','受験しやすさ','年収期待'];
  function radarVals(x){
    var hn=(typeof x.hensa==='number')?x.hensa:null;
    var hr=studyNum(x),pp=passNum(x),su=(typeof x.salary_upper==='number')?x.salary_upper:null;
    return [
      hn===null?null:clamp((hn-25)/50*100),
      hr===null?null:clamp((Math.log(hr)/Math.LN10-1)/(Math.log(1200)/Math.LN10-1)*100),
      pp===null?null:clamp(pp),
      easeScore(x),
      su===null?null:clamp((su-300)/1200*100)
    ];
  }
  var RADAR_COLORS=['#0b57d0','#b8860b','#0b7a3b','#c0392b'];
  function buildRadar(items){
    var elig=items.map(radarVals);
    var usable=items.filter(function(_x,i){return elig[i].filter(function(v){return v!==null;}).length>=3;});
    if(usable.length<2)return '';
    var W=380,H=340,cx=W/2,cy=H/2+2,R=118,n=RADAR_AXES.length;
    function pt(i,frac){var a=-Math.PI/2+i*2*Math.PI/n;return [cx+R*frac*Math.cos(a),cy+R*frac*Math.sin(a)];}
    var s='<svg class="radar-svg" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="選択した資格の特性レーダー比較">';
    [0.25,0.5,0.75,1].forEach(function(g){
      var pts=[];for(var i=0;i<n;i++){var p=pt(i,g);pts.push(p[0].toFixed(1)+','+p[1].toFixed(1));}
      s+='<polygon points="'+pts.join(' ')+'" class="radar-ring"/>';});
    for(var i=0;i<n;i++){var e=pt(i,1);s+='<line x1="'+cx+'" y1="'+cy+'" x2="'+e[0].toFixed(1)+'" y2="'+e[1].toFixed(1)+'" class="radar-spoke"/>';
      var l=pt(i,1.14),anc='middle';if(l[0]>cx+8)anc='start';else if(l[0]<cx-8)anc='end';
      s+='<text x="'+l[0].toFixed(1)+'" y="'+(l[1]+4).toFixed(1)+'" text-anchor="'+anc+'" class="radar-label">'+esc(RADAR_AXES[i])+'</text>';}
    items.forEach(function(x,idx){
      var v=elig[idx];if(v.filter(function(z){return z!==null;}).length<3)return;
      var c=RADAR_COLORS[idx%RADAR_COLORS.length],pts=[];
      for(var i=0;i<n;i++){var p=pt(i,(v[i]||0)/100);pts.push(p[0].toFixed(1)+','+p[1].toFixed(1));}
      s+='<polygon points="'+pts.join(' ')+'" fill="'+c+'" fill-opacity="0.14" stroke="'+c+'" stroke-width="2"/>';
    });
    s+='</svg>';
    var leg=items.map(function(x,idx){var v=elig[idx];if(v.filter(function(z){return z!==null;}).length<3)return '';
      var c=RADAR_COLORS[idx%RADAR_COLORS.length];
      return '<span class="radar-leg"><span class="radar-leg-key" style="background:'+c+'"></span>'+esc(x.display_name||x.name)+'</span>';}).join('');
    return '<section class="cmp-radar"><h2 class="cmp-verdict-title">特性レーダー比較</h2>'+
      '<div class="radar-wrap radar-wrap--cmp">'+s+'</div><p class="radar-leg-row">'+leg+'</p>'+
      '<p class="muted radar-note">難易度・学習量・合格率・受験しやすさ・年収期待の5軸。難易度・学習時間・想定年収は編集部の目安（非公式）。3軸以上のデータがある資格のみ表示。</p></section>';
  }
  var FIELDS=[['区分','type'],['分野','major'],['カテゴリ','category'],
    ['実施団体','authority'],['受験資格','eligibility'],['試験形式','exam_format'],
    ['受験料','fee'],['合格率','pass_rate'],['実施頻度','frequency']];
  var TYPE_BADGE={国家:['国家資格','badge-national'],公的:['公的資格','badge-public'],
    民間:['民間資格','badge-private'],要確認:['区分要確認','badge-unknown'],
    海外:['海外資格','badge-overseas']};
  function typeBadge(t){
    var b=TYPE_BADGE[t]||['区分要確認','badge-unknown'];
    return '<span class="badge '+b[1]+'">'+esc(b[0])+'</span>';
  }
  fetch('data/certifications.json').then(function(r){return r.json();}).then(function(all){
    var map=MAP;all.forEach(function(x){map[x.slug]=x;});
    all=all.filter(function(x){return x.status==='published';});
    var seenId={};
    var items=ids.map(function(s){return map[s];}).filter(function(x){if(!x||seenId[x.slug])return false;seenId[x.slug]=1;return true;}).slice(0,MAX);
    if(!items.length){
      // 比較する資格がまだ無いときは、この画面で選べるようにする（比較リストに入っている資格があれば、それも出す）
      var stored=[];try{stored=JSON.parse(localStorage.getItem('cmp')||'[]');}catch(e){}
      var cur=stored.map(function(s){return map[s];}).filter(Boolean).slice(0,MAX);
      CUR=cur.map(function(x){return x.slug;});
      root.innerHTML=(ids.length?'<p class="muted">指定された資格が見つかりませんでした。</p>':'')+picker(all,cur,true);
      bindPicker(all);
      return;
    }
    CUR=items.map(function(x){return x.slug;});
    var below=document.getElementById('cmpPicker');
    if(below){below.innerHTML=picker(all,items,false);bindPicker(all);}
    var v=[],seen={};
    function card(label,x,why){if(!x||seen[label+x.slug])return;seen[label+x.slug]=1;
      v.push('<div class="cmp-verdict-card"><div class="pick">'+label+'</div>'+
        '<div class="pickname"><a href="c/'+x.slug+'.html">'+esc(x.name)+'</a></div>'+
        '<div class="why">'+why+'</div></div>');}
    if(items.length>=2){
      var cheap=items.filter(function(x){return feeNum(x)!==null;}).sort(function(a,b){return feeNum(a)-feeNum(b);})[0];
      if(cheap)card('費用を抑えたいなら',cheap,'受験料が最も安い：'+esc(cheap.fee));
      var hp=items.filter(function(x){return passNum(x)!==null;}).sort(function(a,b){return passNum(b)-passNum(a);})[0];
      if(hp)card('合格しやすさなら',hp,'公表合格率が最も高い：'+esc(hp.pass_rate));
      var nr=items.filter(function(x){return /(なし|不問|制限なし)/.test(x.eligibility||'');})[0];
      if(nr)card('誰でも受けたいなら',nr,'受験資格の制限なし');
    }
    var vhtml=v.length?('<section class="cmp-verdict"><h2 class="cmp-verdict-title">選び方の目安（掲載データに基づく簡易判定）</h2><div class="cmp-verdict-grid">'+v.join('')+'</div></section>'):'';
    var vroot=document.getElementById('cmpVerdict'); if(vroot)vroot.innerHTML=vhtml;
    var rroot=document.getElementById('cmpRadar'); if(rroot)rroot.innerHTML=buildRadar(items);
    var h='<table class="cmp" style="min-width:'+(88+items.length*135)+'px"><colgroup><col class="cmp-col-label">';
    items.forEach(function(){h+='<col class="cmp-col-cert">';});
    h+='</colgroup><thead><tr><th><span class="sr-only">項目</span></th>';
    items.forEach(function(x){h+='<th><a href="c/'+x.slug+'.html">'+esc(x.display_name||x.name)+'</a></th>';});
    h+='</tr></thead><tbody>';
    FIELDS.forEach(function(f){
      h+='<tr><th>'+f[0]+'</th>';
      items.forEach(function(x){
        var v;
        if(f[1]==='type')v=typeBadge(x.type);
        else v=x[f[1]]?esc(x[f[1]]):'<span class="muted">公式で確認</span>';
        h+='<td>'+v+'</td>';
      });
      h+='</tr>';
    });
    h+='<tr><th>公式サイト</th>';
    items.forEach(function(x){
      h+='<td>'+(x.official_url?'<a href="'+esc(x.official_url)+'" target="_blank" rel="nofollow noopener">公式サイト</a>':'<span class="muted">未登録</span>')+'</td>';
    });
    h+='</tr></tbody></table>';
    root.innerHTML=h;
  });
})();
"""


LIST_FILTER_JS = r"""(function(){
  // 分野別・特集ページの一覧表の絞り込み・並び替え（判定はトップの search.js と同じ区分）
  function norm(s){
    s=(s||'').toLowerCase();
    s=s.replace(/[Ａ-Ｚａ-ｚ０-９]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-0xFEE0);});
    s=s.replace(/[ぁ-ゖ]/g,function(c){return String.fromCharCode(c.charCodeAt(0)+0x60);});
    s=s.replace(/[\s・･·()（）　]/g,'');
    return s.replace(/試験|資格/g,'');
  }
  function passNum(v){var m=(v||'').replace(/,/g,'').match(/([0-9]+(?:\.[0-9]+)?)\s*%/);return m?parseFloat(m[1]):null;}
  function studyLow(v){var m=(v||'').replace(/,/g,'').match(/([0-9]+)/);return m?parseInt(m[1],10):null;}
  function appNum(v){var m=(v||'').replace(/,/g,'').match(/([0-9]+)\s*[人名]/);return m?parseInt(m[1],10):null;}
  function freqBucket(f){
    f=(f||'').trim();
    if(!f)return 'unknown';
    if(/休止/.test(f))return 'other';
    if(/通年|随時|CBT|ネット/i.test(f))return 'anytime';
    if(/年5回|年6回|年複数|年[34]回/.test(f))return '3plus';
    if(/年2回/.test(f))return 'twice';
    if(/年1回/.test(f))return 'once';
    return 'other';
  }
  function bandHit(v,band){
    if(v===null)return false;
    if(band==='80-')return v>=80;
    var p=band.split('-'),lo=parseFloat(p[0]),hi=p[1]===''?Infinity:parseFloat(p[1]);
    return v>=lo&&v<hi;
  }
  function fmtN(n){return Number(n).toLocaleString('ja-JP');}
  document.querySelectorAll('.list-filter').forEach(function(box){
    var wrap=box.nextElementSibling;
    var tb=wrap&&wrap.querySelector('tbody');if(!tb)return;
    var empty=wrap.nextElementSibling;
    if(!empty||!empty.classList.contains('list-filter-empty'))empty=null;
    function el(k){return box.querySelector('[data-lf="'+k+'"]');}
    var q=el('q'),major=el('major'),study=el('study'),pass=el('pass'),freq=el('freq'),
        sort=el('sort'),count=el('count'),clear=el('clear');
    var rows=[].slice.call(tb.querySelectorAll('tr.cert-row')).map(function(tr,i){
      var d=tr.dataset;
      return {tr:tr,i:i,kw:norm(d.kw)+'|'+norm(d.yomi),major:d.major||'',
        study:studyLow(d.study),pass:passNum(d.pass),freq:freqBucket(d.freq),app:appNum(d.app)};
    });
    var total=rows.length;
    function render(){
      var t=norm((q&&q.value||'').trim()),mj=major?major.value:'',sb=study.value,pb=pass.value,
          fb=freq.value,sk=sort.value;
      var shown=0;
      rows.forEach(function(r){
        var ok=true;
        if(t&&r.kw.indexOf(t)<0)ok=false;
        else if(mj&&r.major!==mj)ok=false;
        else if(sb&&!bandHit(r.study,sb))ok=false;
        else if(pb&&(pb==='unknown'?r.pass!==null:!bandHit(r.pass,pb)))ok=false;
        else if(fb&&r.freq!==fb)ok=false;
        r.tr.classList.toggle('is-filtered-out',!ok);
        if(ok)shown++;
      });
      var order=rows.slice();
      if(sk){
        var key=sk.split('-')[0],asc=/-asc$/.test(sk);
        order.sort(function(a,b){
          var va=a[key],vb=b[key];
          if(va===null&&vb===null)return a.i-b.i;
          if(va===null)return 1;if(vb===null)return -1;
          return (asc?va-vb:vb-va)||(a.i-b.i);
        });
      }
      var frag=document.createDocumentFragment();
      order.forEach(function(r){frag.appendChild(r.tr);});
      tb.appendChild(frag);
      var any=t||mj||sb||pb||fb||sk;
      if(count)count.innerHTML=any?('全 '+fmtN(total)+' 件中 <strong>'+fmtN(shown)+'</strong> 件を表示'):('全 <strong>'+fmtN(total)+'</strong> 件');
      if(clear)clear.hidden=!any;
      if(empty)empty.hidden=shown>0;
      wrap.classList.toggle('is-filtered-out',shown===0);
    }
    [q,major,study,pass,freq,sort].forEach(function(c){
      if(!c)return;
      c.addEventListener(c===q?'input':'change',render);
    });
    if(q)q.addEventListener('keydown',function(e){if(e.key==='Enter')e.preventDefault();});
    if(clear)clear.addEventListener('click',function(){
      [q,major,study,pass,freq,sort].forEach(function(c){if(c)c.value='';});
      render();if(q)q.focus();
    });
    render();
  });
})();
"""


OCC_SEARCH_JS = """(function(){
  var q=document.getElementById('occ-q'),mj=document.getElementById('occ-major'),
      res=document.getElementById('occ-results'),stat=document.getElementById('occ-status'),
      stat0=document.getElementById('occ-static');
  if(!q)return;
  var DATA=[];
  function esc(s){return (s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function norm(s){
    s=(s||'').toLowerCase();
    s=s.replace(/[Ａ-Ｚａ-ｚ０-９]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-0xFEE0);});
    s=s.replace(/[ぁ-ゖ]/g,function(c){return String.fromCharCode(c.charCodeAt(0)+0x60);});
    return s.replace(/[\s・･·()（）　]/g,'');
  }
  function render(){
    var t=norm((q.value||'').trim()),m=mj.value;
    if(!t&&!m){res.hidden=true;stat0.hidden=false;stat.textContent='';return;}
    var out=DATA.filter(function(x){
      if(m&&x.m!==m)return false;
      if(t&&norm(x.n).indexOf(t)<0)return false;
      return true;
    });
    stat0.hidden=true;res.hidden=false;
    stat.textContent=out.length+' 件';
    res.innerHTML=out.slice(0,400).map(function(x){
      return '<li><a href="'+x.id+'.html">'+esc(x.n)+'</a> <span class="muted">（'+x.c+'資格）</span></li>';
    }).join('')||'<li class="empty-state">条件に一致する職種が見つかりませんでした。キーワードを短くするか、分野を「すべて」に戻してみてください。</li>';
    if(out.length>400)res.innerHTML+='<li class="muted">…他 '+(out.length-400)+' 件（絞り込んでください）</li>';
  }
  fetch('../data/occupations.json').then(function(r){return r.json();}).then(function(all){
    DATA=all.slice().sort(function(a,b){return b.c-a.c||(a.n<b.n?-1:1);});
    var mset={};all.forEach(function(x){if(x.m)mset[x.m]=1;});
    Object.keys(mset).sort().forEach(function(v){var o=document.createElement('option');o.value=v;o.textContent=v;mj.appendChild(o);});
    render();
  });
  q.addEventListener('input',render);mj.addEventListener('change',render);
})();
"""

COURSES_SEARCH_JS = """(function(){
  var q=document.getElementById('course-q'),
      tb=document.querySelector('#course-table tbody'),
      cnt=document.getElementById('course-count'),
      empty=document.getElementById('course-empty');
  if(!tb)return;
  var rows=[].slice.call(tb.querySelectorAll('tr:not(#course-empty)'));
  function render(){
    var t=(q&&q.value||'').trim().toLowerCase();
    var vis=0;
    rows.forEach(function(tr){
      var ok=!t||tr.textContent.toLowerCase().indexOf(t)>=0;
      tr.hidden=!ok;
      if(ok)vis++;
    });
    if(empty)empty.hidden=vis>0||!rows.length;
    if(cnt)cnt.textContent=vis+'件';
  }
  if(q)q.addEventListener('input',render);
})();
"""

APP_CSS = """:root{
--ink-deep:#1a1a1a;--ink:#1a1a1a;--muted:#666666;
--header-bg:#ffffff;
--on-dark:#c4c4c4;--on-dark-muted:#888888;
--gray-300:#c4c4c4;--gray-200:#dcdcdc;--gray-100:#f0f0f0;--gray-50:#f7f7f7;
--table-head-bg:#edf2f8;--table-border:#b3c4da;--table-hover-bg:#e9f1fa;
--gray-800:#434343;--gray-700:#525252;--gray-400:#7f7f7f;--white:#fff;--page-bg:#ffffff;
--accent:#0b57d0;--accent-hover:#0847ad;--accent-light:#e8f1fd;--accent-ring:rgba(11,87,208,.25);
--radius:2px;--zebra:#f5f7fa;
/* テキスト色: ink-deep=見出し / ink=本文・表・通常リンク / muted=補足。on-dark*=ヘッダー等 */
/* タイプスケール: xl=大見出し / lg=セクション見出し(20px) / md=本文 / sm=補助・メタ / table=表(15px) */
--text-xl:clamp(1.375rem,4vw,2.25rem);--text-lg:1.25rem;--text-md:1.0625rem;--text-sm:0.875rem;--text-table:0.9375rem;
/* フォントウェイト: regular=本文 / semibold=ラベル・カード名・h3 / bold=見出し・強調 */
--fw-regular:400;--fw-semibold:600;--fw-bold:700;--page-gutter:36px}
*{box-sizing:border-box}
html{font-size:16px}
body{margin:0;min-height:100vh;display:flex;flex-direction:column;font-family:"Noto Sans JP",system-ui,-apple-system,"Hiragino Kaku Gothic ProN",Meiryo,sans-serif;font-size:var(--text-md);font-weight:var(--fw-regular);color:var(--ink);background:var(--page-bg);line-height:1.7;-webkit-font-smoothing:antialiased;overflow-wrap:break-word;overflow-x:clip}
h2{font-size:var(--text-lg);font-weight:var(--fw-bold);color:var(--ink-deep)}
h3{font-size:var(--text-lg);font-weight:var(--fw-semibold);color:var(--ink-deep)}
a{color:var(--accent)}a:hover{text-decoration:underline;color:var(--accent-hover)}
img{max-width:100%}
:focus-visible{outline:3px solid var(--accent-ring);outline-offset:2px}
.skip-link{position:absolute;left:-9999px}.skip-link:focus{left:8px;top:8px;background:#fff;padding:8px 12px;z-index:50;border-radius:var(--radius)}

/* Header */
.site-header{background:var(--header-bg);color:var(--ink);border-bottom:1px solid var(--gray-200);position:sticky;top:0;z-index:30;box-shadow:0 1px 0 rgba(0,0,0,.04)}
@media(prefers-reduced-motion:no-preference){html{scroll-behavior:smooth}}
html{scroll-padding-top:64px}
.header-inner{max-width:1200px;margin:0 auto;padding:12px var(--page-gutter);display:flex;align-items:center;gap:16px;min-width:0}
.header-brand{flex-shrink:0;display:flex;align-items:center}
.logo{display:flex;align-items:center;gap:9px;text-decoration:none;color:var(--ink-deep);flex-shrink:0}
.logo-mark{min-width:54px;min-height:36px;padding:6px 10px 5px;border-radius:var(--radius);background:linear-gradient(120deg,#0b57d0,#28a3e6);display:inline-flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;flex-shrink:0;color:#fff;box-sizing:border-box;transition:opacity .15s}
.logo-mark-line{display:block;font-size:12px;font-weight:700;line-height:1.05;text-align:center;white-space:nowrap;letter-spacing:.02em}
.logo-mark-line--sub{font-size:11px;letter-spacing:.04em}
.logo-stack{display:flex;flex-direction:column;align-items:flex-start;gap:1px;line-height:1.15;min-width:0}
.logo-text{font-size:16px;font-weight:700;letter-spacing:-0.01em;white-space:nowrap;color:var(--ink-deep)}
.logo-sub{font-size:11.5px;font-weight:600;color:var(--muted);letter-spacing:0;line-height:1.25;white-space:normal;max-width:min(240px,52vw)}
.logo:hover{text-decoration:none;color:var(--ink-deep)}
.logo:hover .logo-mark{opacity:.88}
.site-tagline{color:var(--muted);font-size:var(--text-sm);font-weight:400;line-height:1.3}
.ico-svg{width:18px;height:18px;display:block;flex-shrink:0}
.header-nav{display:flex;align-items:center;flex-wrap:wrap;margin-left:auto;min-width:0}
.header-nav a:not(.header-nav-cta){color:var(--ink);font-size:var(--text-sm);text-decoration:none;padding:6px 8px;white-space:nowrap;border-radius:var(--radius)}
.header-nav a:not(.header-nav-cta):hover{color:var(--ink-deep);background:var(--gray-50);text-decoration:none}
.header-nav a.is-current{color:var(--ink-deep);font-weight:600}
.header-nav-cta{margin-left:8px;padding:7px 12px;background:var(--accent);color:#fff !important;font-size:var(--text-sm);font-weight:600;border-radius:var(--radius);line-height:1.2;text-decoration:none}
.header-nav a.header-nav-cta:hover,.header-nav a.header-nav-cta:focus-visible{background:var(--accent-hover);color:#fff !important;text-decoration:none}
.header-nav-cta--course{background:#127a3e}
.header-nav-cta--menu{display:inline-flex;align-items:center;gap:4px;border:none;cursor:pointer;font-family:inherit}
.header-nav-cta--menu:hover,.header-nav-cta--menu:focus-visible{background:var(--accent-hover)}
.hn-caret{width:14px;height:14px;transition:transform .15s}
.site-header--partners-open .hn-caret{transform:rotate(180deg)}
.header-partners-panel{display:none;background:var(--header-bg);box-shadow:0 10px 24px rgba(0,0,0,.08)}
.site-header--partners-open .header-partners-panel{display:block}
.hp-inner{max-width:1200px;margin:0 auto;padding:16px var(--page-gutter) 22px}
.hp-lead{font-size:var(--text-sm);color:var(--muted);margin:0 0 10px}
.pm-list{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:2px 20px}
.pm-list a{display:flex;flex-direction:column;padding:8px;border-radius:var(--radius);text-decoration:none;color:var(--ink)}
.pm-list a:hover{background:var(--accent-light);text-decoration:none}
.pm-name{font-size:var(--text-sm);font-weight:var(--fw-semibold);color:var(--ink-deep);line-height:1.4}
.pm-tag{font-size:12px;color:var(--muted);line-height:1.4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hm-partners summary{list-style:none;cursor:pointer;padding:11px 4px;font-size:var(--text-md);color:var(--ink);display:flex;align-items:center;gap:8px}
.hm-partners summary::-webkit-details-marker{display:none}
.hm-partners summary::after{content:"＋";margin-left:auto;color:var(--accent);font-weight:700}
.hm-partners[open] summary::after{content:"−"}
.hm-count{font-size:12px;color:var(--muted)}
.hm-partners .pm-list{grid-template-columns:1fr;gap:0;padding:0 0 8px}
.hm-partners .pm-list a{padding:7px 4px 7px 12px}
.header-nav a.header-nav-cta--course:hover,.header-nav a.header-nav-cta--course:focus-visible{background:#0e6231}
.header-nav-sep{color:var(--gray-400);font-size:var(--text-sm);user-select:none;padding:0 1px}
.header-actions{display:flex;align-items:center;gap:2px;margin-left:6px;flex-shrink:0}
.header-actions [data-toggle="search"]{display:none}
.header-icon-btn{display:inline-flex;align-items:center;justify-content:center;background:transparent;border:none;color:var(--ink);cursor:pointer;padding:8px;border-radius:var(--radius);line-height:0;font-family:inherit}
.header-icon-btn:hover{color:var(--ink-deep);background:var(--gray-100)}
.header-search-panel,.header-menu-panel{display:none;background:var(--header-bg)}
.header-menu-panel{max-height:calc(100vh - 60px);overflow-y:auto}
.site-header--search-open .header-search-panel{display:block}
.site-header--menu-open .header-menu-panel{display:block}
.header-search-panel{padding:12px var(--page-gutter) 14px}
.header-search-form{max-width:1200px;margin:0 auto;display:flex;gap:8px;min-width:0}
.header-search-form input{flex:1;min-width:0;padding:10px 14px;border:1px solid var(--gray-300);border-radius:var(--radius);background:#fff;color:var(--ink);font-size:var(--text-md);font-family:inherit}
.header-search-form input::placeholder{color:var(--muted)}
.header-search-form button{padding:10px 16px;background:var(--accent);color:#fff;border:none;border-radius:var(--radius);font-family:inherit;font-weight:600;cursor:pointer;white-space:nowrap}
.header-search-form button:hover{background:var(--accent-hover)}
.header-menu-panel{box-shadow:0 10px 24px rgba(0,0,0,.08)}
.hm-inner{max-width:1200px;margin:0 auto;padding:16px var(--page-gutter) 20px;width:100%;display:grid;grid-template-columns:repeat(2,minmax(0,240px));gap:8px 48px}
.hm-group{display:flex;flex-direction:column}
.hm-h{font-size:12px;font-weight:700;color:var(--muted);margin:0 0 4px;padding:0 4px}
.hm-group a{color:var(--ink);text-decoration:none;padding:8px 4px;font-size:var(--text-sm);border-radius:var(--radius)}
.hm-group a:hover{background:var(--gray-50);color:var(--ink-deep);text-decoration:none}
@media(min-width:769px){.hm-partners{display:none}}
@media(max-width:768px){.hm-inner{grid-template-columns:1fr;gap:14px;padding:12px var(--page-gutter) 16px}.hm-group a{font-size:var(--text-md);padding:9px 4px}.hm-partners summary{padding:9px 4px}}
@media(max-width:768px){:root{--page-gutter:20px}.header-nav{display:none}.header-actions{display:flex;margin-left:auto}.header-actions [data-toggle="search"]{display:inline-flex}.header-inner{padding:10px var(--page-gutter)}.logo-mark{min-width:48px;min-height:32px;padding:5px 8px 4px}.logo-mark-line{font-size:11px}.logo-mark-line--sub{font-size:10px}.logo-text{font-size:15px}.logo-sub{font-size:11px;max-width:min(210px,60vw)}.site-tagline{display:none}.container{padding:20px var(--page-gutter) 36px}.block-band{margin-left:calc(-1*var(--page-gutter));margin-right:calc(-1*var(--page-gutter));padding:32px var(--page-gutter)}.block-all-certs{padding:40px var(--page-gutter)}}

.container{max-width:1200px;margin:0 auto;padding:28px var(--page-gutter) 36px;width:100%;flex:1 0 auto;min-width:0;background:#fff}
.container:has(.page-detail){padding-top:36px;padding-bottom:56px}

/* Hero（濃紺グラデーション＋白文字。検索ボックスを主役に） */
.hero{margin-top:-28px;margin-bottom:0;margin-left:calc(50% - 50vw);margin-right:calc(50% - 50vw);padding:64px var(--page-gutter) 48px;text-align:center;background:linear-gradient(120deg,#0b57d0 0%,#1877e0 55%,#28a3e6 100%)}
.hero-inner{max-width:1200px;margin:0 auto}
.hero h1{font-weight:800;line-height:1.4;margin:0 0 16px;letter-spacing:.02em}
.hero-h1-line{display:block;font-size:var(--text-xl);font-weight:800;color:#fff;letter-spacing:.02em}
.hero-h1-line+.hero-h1-line{margin-top:2px}
@media(max-width:600px){.hero-h1-line{font-size:min(var(--text-xl),6.2vw);white-space:nowrap;letter-spacing:0}}
.hero-sub{font-size:1.125rem;color:#d9e4f2;line-height:1.75;max-width:40em;margin:0 auto}
.hero-sub #count{color:#fff;font-weight:700;text-decoration:underline;text-decoration-color:rgba(255,255,255,.6);text-underline-offset:3px}
.hero-search{margin:24px auto 0;max-width:680px;position:relative;text-align:left}
.hero-search input{width:100%;padding:15px 18px 15px 46px;border:none;border-radius:var(--radius);font-size:var(--text-table);background:#fff;color:var(--ink);font-family:inherit;box-shadow:0 8px 28px rgba(6,20,40,.35)}
.hero-search input::placeholder{color:var(--muted)}
.hero-search input:focus,.hero-search input:focus-visible{outline:3px solid #fff;outline-offset:2px}
.hero-search .ico{position:absolute;left:16px;top:50%;transform:translateY(-50%);color:#5a7ba6;display:flex;pointer-events:none;z-index:1}
.hero-suggest{position:absolute;left:0;right:0;top:calc(100% + 6px);background:#fff;border:1px solid var(--gray-200);border-radius:var(--radius);box-shadow:0 8px 24px rgba(0,0,0,.1);z-index:25;padding:10px 0 6px;text-align:left}
.hero-suggest-label{margin:0 0 6px;padding:0 16px;font-size:var(--text-sm);font-weight:var(--fw-semibold);color:var(--muted)}
.hero-suggest-list{list-style:none;margin:0;padding:0;max-height:min(320px,50vh);overflow-y:auto}
.hero-suggest-item{display:flex;align-items:baseline;justify-content:space-between;gap:12px;width:100%;text-align:left;padding:10px 16px;border:none;background:transparent;font:inherit;font-size:var(--text-md);font-weight:var(--fw-semibold);color:var(--ink-deep);cursor:pointer;line-height:1.4}
.hero-suggest-item:hover,.hero-suggest-item:focus-visible{background:var(--accent-light);outline:none}
a.hero-suggest-item{text-decoration:none}a.hero-suggest-item:hover{text-decoration:none}
.hero-suggest-meta{font-size:var(--text-sm);font-weight:var(--fw-regular);color:var(--muted);white-space:nowrap;flex-shrink:0}
.hero-result{margin-top:12px;font-size:var(--text-sm);color:#c7d5e8}
.hero-result a{color:#fff;font-weight:600;text-decoration:underline;text-underline-offset:2px}
.hero-result strong{color:#fff}
.hero-adv{max-width:680px;margin:12px auto 0;text-align:left}
.hero-adv-toggle{display:inline-flex;align-items:center;gap:7px;padding:8px 14px;background:rgba(255,255,255,.14);color:#fff;border:1px solid rgba(255,255,255,.55);border-radius:var(--radius);font-family:inherit;font-size:var(--text-sm);font-weight:600;cursor:pointer;transition:.12s}
.hero-adv-toggle:hover{background:rgba(255,255,255,.26)}
.hero-adv-toggle .ico-svg{width:16px;height:16px}
.hero-adv-caret{width:15px;height:15px;transition:transform .15s ease}
.hero-adv-toggle.is-open .hero-adv-caret{transform:rotate(180deg)}
.hero-adv-panel{margin-top:10px;background:#fff;border-radius:var(--radius);box-shadow:0 8px 28px rgba(6,20,40,.28);padding:18px 18px 16px}
.hero-adv-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px 14px}
.hero-adv-field label{display:block;font-size:var(--text-sm);color:var(--muted);margin-bottom:6px;font-weight:600}
.hero-adv-field select{width:100%;padding:9px 10px;border:1px solid var(--gray-300);border-radius:var(--radius);font-size:var(--text-table);font-family:inherit;background:#fff;color:var(--ink)}
.hero-adv-foot{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;margin-top:14px}
.hero-adv-check{display:inline-flex;align-items:center;gap:6px;font-size:var(--text-sm);color:var(--ink);cursor:pointer}
.hero-adv-check input{width:17px;height:17px;accent-color:var(--accent)}
.hero-adv-apply{padding:10px 18px;background:var(--accent);color:#fff;border:none;border-radius:var(--radius);font-family:inherit;font-weight:600;font-size:var(--text-sm);cursor:pointer;transition:.12s}
.hero-adv-apply:hover{background:var(--accent-hover)}
@media(max-width:600px){.hero-adv-grid{grid-template-columns:1fr 1fr}.hero-adv-apply{flex:1}}
@media(max-width:768px){.hero{margin-top:-20px}}

/* Blocks */
.block{margin-bottom:0}
.block-primary{margin-bottom:40px}.block-secondary{margin-bottom:34px}
.block-band{margin-left:calc(-1*var(--page-gutter));margin-right:calc(-1*var(--page-gutter));padding:40px var(--page-gutter);margin-bottom:0}
.hero+.block-band{border-top:none}
.container>.block-band:last-of-type{margin-bottom:-36px}
.block-band--gray{background:#f4f7fb}
.block-band--white{background:#fff}
.recent-inset{margin-top:32px;padding-top:32px}
.recent-inset .block-head{margin-bottom:14px}
.block-head{display:flex;align-items:baseline;justify-content:space-between;margin-bottom:18px;gap:8px;flex-wrap:wrap}
.block-head h2{font-size:1.375rem;font-weight:700;color:var(--ink-deep);margin:0;line-height:1.4}
.block-head p{font-size:var(--text-sm);color:var(--muted);margin:0}
.block-all-certs{padding:48px var(--page-gutter);margin-bottom:0}
.block-all-certs .block-head{margin-bottom:24px}
.card-link{position:relative}
.card-link::after{content:"→";position:absolute;right:12px;top:14px;font-size:var(--text-sm);font-weight:600;color:var(--muted);opacity:0;transition:opacity .15s,color .15s;pointer-events:none}
.card-link:hover::after,.card-link:focus-visible::after{opacity:1;color:var(--accent)}
.card-link:hover,.card-link:focus-visible{background:var(--accent-light);text-decoration:none}

/* Popular */
.popular-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.pop-card{display:flex;flex-direction:column;background:#fff;color:var(--ink);border-radius:var(--radius);padding:14px 32px 12px 13px;text-decoration:none;border:1px solid var(--gray-200);transition:border-color .15s,background .15s}
.pop-card:hover{border-color:var(--accent);text-decoration:none}
.pop-card-head{display:flex;align-items:center;gap:10px;margin-bottom:10px}
.pop-card-trophy{flex-shrink:0;width:36px;height:36px;display:flex;align-items:center;justify-content:center;background:#f7f3e8;border-radius:var(--radius);color:#b8860b}
.pop-card-trophy .icon-svg{width:20px;height:20px}
.pop-card-name{font-size:1rem;font-weight:var(--fw-semibold);line-height:1.35;color:var(--ink-deep);margin:0;flex:1;min-width:0}
.pop-card-facts{list-style:none;margin:auto 0 0;padding:6px 0 0;display:flex;flex-direction:column;gap:5px}
.pop-card-facts li{display:grid;grid-template-columns:4.8em 1fr;gap:4px;font-size:var(--text-sm);line-height:1.45}
.pop-card-facts .k{color:#5a6570}.pop-card-facts .v{color:var(--ink);font-weight:600}
.pop-card-facts li.pop-card-diff .v{font-weight:400}
.pop-card-facts .diff-badge{font-size:var(--text-sm);vertical-align:middle}
@media(max-width:720px){.popular-grid{grid-template-columns:repeat(2,1fr);gap:10px}.pop-card--more{display:none}.popular-more{display:block}}
.popular-more,.field-more,.compare-more{margin:16px 0 0;text-align:right;display:none}
.popular-more a,.field-more a,.compare-more a{font-size:var(--text-sm);font-weight:var(--fw-semibold);color:var(--ink);text-decoration:underline;text-underline-offset:2px}
@media(max-width:720px){.popular-more{display:block}}
.purpose-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
@media(max-width:640px){.purpose-grid{grid-template-columns:1fr}}
.purpose-card{display:flex;align-items:flex-start;gap:12px;background:transparent;border:none;border-radius:var(--radius);padding:12px 36px 12px 8px;text-decoration:none;color:inherit;transition:border-color .15s,background .15s;position:relative}
.purpose-card .icon{flex-shrink:0;width:44px;height:44px;display:flex;align-items:center;justify-content:center;background:var(--accent-light);border-radius:var(--radius);color:var(--accent-hover)}
.purpose-card .icon-svg{width:26px;height:26px}
.purpose-card-body{min-width:0;flex:1}
.purpose-card h3{font-size:1rem;font-weight:var(--fw-semibold);line-height:1.35;margin:0 0 4px;color:var(--ink-deep)}
.purpose-card-for{font-size:var(--text-sm);color:#5a6570;line-height:1.5;margin:0}
.purpose-card::after{content:"→";position:absolute;right:12px;top:14px;font-size:var(--text-sm);font-weight:600;color:var(--muted);opacity:0;transition:opacity .15s,color .15s;pointer-events:none}
.purpose-card:hover::after,.purpose-card:focus-visible::after{opacity:1;color:var(--accent)}
.purpose-card:hover,.purpose-card:focus-visible{background:var(--accent-light);text-decoration:none}
.recent-list{list-style:none;display:flex;flex-wrap:wrap;gap:8px;margin:0;padding:0}
.recent-list a{display:inline-block;padding:8px 12px;border:1px solid var(--gray-200);border-radius:var(--radius);font-size:var(--text-sm);font-weight:600;color:var(--ink-deep);text-decoration:none;background:#fff}
.recent-list a:hover{border-color:var(--muted);text-decoration:none}
.all-certs-filters{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:14px 12px;margin-bottom:16px}
.all-certs-filters--5{grid-template-columns:repeat(5,minmax(0,1fr))}
.list-filter .filter-field label,.block-all-certs .filter-field label{display:block;font-size:var(--text-table);color:var(--muted);margin-bottom:6px;font-weight:600}
.list-filter .filter-field select,.list-filter .filter-field input[type=search],.block-all-certs .filter-field select,.block-all-certs .filter-field input[type=search]{width:100%;padding:8px 10px;border:1px solid var(--gray-300);border-radius:var(--radius);font-size:var(--text-sm);font-family:inherit;background:#fff;color:var(--ink)}
.block-all-certs .all-certs-check{display:inline-flex;align-items:center;gap:6px;font-size:var(--text-sm);color:var(--ink);margin-bottom:20px;cursor:pointer}
.all-certs-check input{width:17px;height:17px;accent-color:var(--accent)}
.block-all-certs .all-certs-count{font-size:var(--text-sm);color:var(--muted);margin-bottom:12px}
/* 分野別・特集ページの一覧の絞り込み */
.list-filter{margin:18px 0 12px}
.list-filter .all-certs-filters{margin-bottom:8px}
.list-filter .all-certs-count{font-size:var(--text-sm);color:var(--muted);margin:0}
.list-filter .all-certs-count strong{color:var(--ink-deep)}
.is-filtered-out{display:none!important}
.list-filter-empty{text-align:center;color:var(--muted);background:var(--gray-50);padding:22px 16px;line-height:1.75;font-size:var(--text-sm);margin:8px 0}
.list-filter-empty[hidden]{display:none}
.all-certs-table-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;background:#fff}
.hscroll{position:relative}
.hscroll-fade{position:absolute;top:1px;right:1px;bottom:1px;width:30px;pointer-events:none;border-radius:0 var(--radius) var(--radius) 0;background:linear-gradient(to left,rgba(15,30,60,.15),rgba(15,30,60,0));opacity:0;transition:opacity .18s}
.hscroll.can-right .hscroll-fade{opacity:1}
@media(hover:none){.hscroll.can-right .hscroll-fade{opacity:1}}
.all-certs-table{width:100%;border-collapse:collapse;background:#fff;border:none;border-radius:0;font-size:var(--text-table);color:var(--ink);table-layout:fixed}
.all-certs-table--4col{min-width:640px}
.all-certs-table--5col{min-width:760px}
.all-certs-table--4col col.all-certs-col-name{width:32%}
.all-certs-table--4col col.all-certs-col-study{width:14%}
.all-certs-table--4col col.all-certs-col-pass{width:16%}
.all-certs-table--4col col.all-certs-col-freq{width:38%}
.all-certs-table--5col col.all-certs-col-name{width:23%}
.all-certs-table--5col col.all-certs-col-major{width:17%}
.all-certs-table--5col col.all-certs-col-study{width:14%}
.all-certs-table--5col col.all-certs-col-pass{width:13%}
.all-certs-table--5col col.all-certs-col-freq{width:33%}
.all-certs-table--ranked{min-width:780px}
.all-certs-table--ranked col.all-certs-col-rank{width:56px}
.all-certs-table--ranked.all-certs-table--5col col.all-certs-col-name{width:22%}
.all-certs-table--ranked.all-certs-table--5col col.all-certs-col-major{width:15%}
.all-certs-table--ranked.all-certs-table--5col col.all-certs-col-study{width:17%}
.all-certs-table--ranked.all-certs-table--5col col.all-certs-col-pass{width:12%}
.all-certs-table--ranked.all-certs-table--5col col.all-certs-col-freq{width:29%}
.all-certs-table--4col thead th:nth-child(2),
.all-certs-table--4col thead th:nth-child(3),
.all-certs-table--5col thead th:nth-child(3),
.all-certs-table--5col thead th:nth-child(4){text-align:right}
.all-certs-table--ranked.all-certs-table--5col thead th:nth-child(3){text-align:left}
.all-certs-table--ranked.all-certs-table--5col thead th:nth-child(5){text-align:right}
.all-certs-th-rank{text-align:center}
.all-certs-rank{text-align:center;color:var(--muted);font-weight:700;font-variant-numeric:tabular-nums}
.all-certs-rank--top{color:var(--accent)}
.all-certs-table thead th{text-align:left;padding:11px 14px;background:#edf2f8;color:var(--ink);font-weight:var(--fw-semibold);font-size:1rem;border:none;white-space:nowrap}
.all-certs-table tbody td{padding:11px 14px;border:none;vertical-align:middle;line-height:1.5;font-size:var(--text-table);color:var(--ink);overflow-wrap:break-word;word-break:break-word;overflow:hidden}
.all-certs-table tbody tr:nth-child(even) td{background:var(--zebra)}
.all-certs-table tbody tr.cert-row{cursor:pointer;transition:background-color .12s ease}
.all-certs-table tbody tr.cert-row:hover td{background:var(--accent-light)}
.all-certs-table tbody tr.cert-row:focus-visible{outline:2px solid var(--accent-ring);outline-offset:-2px}
.all-certs-table tbody tr:last-child td{border-bottom:none}
.all-certs-name{min-width:12em;max-width:0}
.all-certs-name-inner{display:inline-flex;align-items:center;gap:6px;max-width:100%;min-width:0}
.all-certs-trophy{flex-shrink:0;display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;color:#b8860b;background:#f7f3e8;border-radius:var(--radius)}
.all-certs-trophy .icon-svg{width:14px;height:14px}
.all-certs-name-text{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;font-weight:var(--fw-semibold);color:var(--ink-deep)}
.all-certs-table tbody tr.cert-row:hover .all-certs-name-text{color:var(--accent)}
.all-certs-cell{font-weight:400;color:var(--ink)}
.all-certs-cell--major,.all-certs-cell--pass,.all-certs-cell--freq{white-space:normal}
.all-certs-cell--study{white-space:nowrap;text-align:right}
.all-certs-cell--pass{text-align:right}
.all-certs-num{font-variant-numeric:tabular-nums;color:var(--ink)}
.all-certs-table .empty-state{white-space:normal;text-align:center;color:var(--muted);background:var(--gray-50);padding:22px 16px;line-height:1.75;font-size:var(--text-sm)}
.pagination{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;margin-top:28px;padding-top:4px}
.block-all-certs .pagination-status{font-size:var(--text-sm);color:var(--muted)}
.pagination-links{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.block-all-certs .pagination-btn,.block-all-certs .pagination-num{font-size:var(--text-sm);color:var(--ink)}
.pagination-btn,.pagination-num{display:inline-flex;align-items:center;justify-content:center;min-width:34px;min-height:34px;padding:0 9px;font-size:var(--text-sm);font-weight:600;border:1px solid var(--gray-200);border-radius:var(--radius);background:#fff;color:var(--ink-deep);text-decoration:none;line-height:1;cursor:pointer;font-family:inherit}
.pagination-btn:hover,.pagination-num:hover{border-color:var(--muted);text-decoration:none}
.pagination-num.is-current{background:var(--ink-deep);color:#fff;border-color:var(--ink-deep)}
.pagination-btn.is-disabled,.pagination-num.is-disabled{opacity:.4;pointer-events:none}
.pagination-ellipsis{font-size:var(--text-sm);color:var(--muted);padding:0 2px}
@media(max-width:1024px){.all-certs-filters{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:720px){.all-certs-filters{grid-template-columns:repeat(2,minmax(0,1fr))}.pagination{flex-direction:column;align-items:stretch}.pagination-links{justify-content:center}}

/* 分野別・目的別ガイド（トップの資格一覧表と同じデザイン） */
.page-bunya .all-certs-table-wrap,
.page-feature .all-certs-table-wrap{margin-top:8px}
.page-feature .hub-grp + .all-certs-table-wrap{margin-top:4px}
.page-bunya .all-certs-cell--cat,
.page-feature .all-certs-cell--cat{white-space:normal;min-width:8em;max-width:14em}
.bunya-kakomon{margin:14px 0 18px;padding:14px 18px;background:var(--gray-50);border:none;border-radius:var(--radius)}
.bunya-kakomon h2{font-size:1.05rem;margin:0 0 .4em}
.bunya-kakomon-list{margin:0;padding-left:1.2em;line-height:1.9}
.partner-kakomon-links{margin:12px 0 0;padding-left:1.2em;line-height:1.9}

/* Stats page */
.stats-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0}
.stat-card{display:flex;flex-direction:column;gap:2px;background:var(--gray-50);border:none;border-radius:var(--radius);padding:14px 16px}
.stat-val{font-size:1.5rem;font-weight:700;color:var(--accent,#1a4f8f)}
.stat-label{font-size:var(--text-sm);font-weight:600;color:var(--ink-deep)}
.stat-note{font-size:.8125rem;color:var(--muted)}
.stats-table th{text-align:left;font-size:1rem}.stats-table td{text-align:right;white-space:nowrap}
@media(max-width:640px){.stats-grid{grid-template-columns:repeat(2,1fr)}}
.stats-sec-lead{color:var(--muted);font-size:var(--text-sm);margin:.2em 0 .8em}
.diff-matrix-wrap{position:relative;overflow-x:auto;-webkit-overflow-scrolling:touch;background:#fff;padding:8px;background-image:linear-gradient(to right,#fff,#fff),linear-gradient(to right,rgba(0,0,0,.10),rgba(255,255,255,0));background-position:right center;background-repeat:no-repeat;background-size:24px 100%,14px 100%;background-attachment:local,scroll}
.diff-matrix,.chart-svg{display:block;width:100%;min-width:660px;height:auto}
.dm-grid{stroke:var(--gray-100);stroke-width:1}
.dm-guide{stroke:var(--gray-300);stroke-width:1;stroke-dasharray:4 4}
.dm-axis{fill:var(--muted);font-size:12px}
.dm-axis--y{text-anchor:end}
.dm-axis--x{text-anchor:middle}
.dm-title{fill:var(--ink-deep);font-size:12.5px;font-weight:600}
.dm-quad{fill:var(--muted);font-size:11.5px;font-weight:600;opacity:.85}
.dm-dot{fill:var(--accent);opacity:.42}
.dm-dot--pop{fill:#b8860b;opacity:.9}
.chart-pt{cursor:pointer}
.chart-pt:hover .dm-dot{opacity:.85}
.chart-pt:hover .bubble-dot{opacity:.85}
.chart-pt:focus-visible circle{outline:2px solid var(--accent-ring);outline-offset:1px}
.chart-plabel{fill:var(--ink-deep);font-size:11px;font-weight:700;paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round;pointer-events:none}
.dm-legend{font-size:var(--text-sm);color:var(--ink);margin:8px 0 0}
.dm-key{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--accent);opacity:.42;vertical-align:middle;margin-right:4px}
.dm-key--pop{background:#b8860b;opacity:.9}
.dm-key--line{width:16px;height:0;border-radius:0;border-top:3px solid var(--accent);opacity:.6}
.dm-key--med{background:var(--accent);opacity:1}
.scroll-hint{display:none}
.chart-tooltip{position:fixed;z-index:60;pointer-events:none;background:var(--ink-deep);color:#fff;font-size:var(--text-sm);font-weight:600;padding:6px 10px;border-radius:var(--radius);max-width:min(280px,80vw);box-shadow:0 4px 14px rgba(0,0,0,.28);line-height:1.45}
.chart-svg .bar-rect{fill:var(--accent);opacity:.78}
.chart-svg .bar-val{fill:var(--ink-deep);font-size:12px;font-weight:600}
.chart-zone{fill:#0b7a3b;opacity:.08}
.chart-zone-label{fill:#0b7a3b;font-size:11.5px;font-weight:600;opacity:.9}
.chart-range{min-width:660px}
.chart-range .range-label{fill:var(--ink);font-size:12px;text-anchor:end}
.chart-range .range-bar{stroke:var(--accent);stroke-width:4;stroke-linecap:round;opacity:.55}
.chart-range .range-med{fill:var(--accent)}
.chart-range .range-n{fill:var(--muted);font-size:11px}
.bubble-dot{opacity:.5;stroke:#fff;stroke-width:.5}
@media(max-width:560px){.scroll-hint{display:block;font-size:var(--text-sm);color:var(--accent);font-weight:600;margin-top:4px}
.dm-axis{font-size:16px}.dm-title{font-size:17px}.dm-quad{font-size:15px}.chart-zone-label{font-size:15px}.chart-range .range-label{font-size:16px}.chart-plabel{font-size:15px}}
.stats-sub{font-size:var(--text-md);margin:1.1em 0 .2em;color:var(--ink-deep)}
.radar-wrap{max-width:340px;margin:0 auto}
.radar-svg{display:block;width:100%;height:auto}
.radar-svg .radar-ring{fill:none;stroke:var(--gray-200);stroke-width:1}
.radar-svg .radar-spoke{stroke:var(--gray-200);stroke-width:1}
.radar-svg .radar-label{fill:var(--muted);font-size:13px;font-weight:600}
.radar-svg .radar-area{fill:var(--accent);fill-opacity:.22;stroke:var(--accent);stroke-width:2}
.radar-svg .radar-dot{fill:var(--accent)}
.radar-note{font-size:var(--text-sm);margin:.2em 0 0;text-align:center}
.radar-flex{display:flex;flex-wrap:wrap;gap:18px 24px;align-items:center}
.radar-flex .radar-wrap{flex:0 0 300px;max-width:300px;margin:0}
.radar-desc{flex:1 1 240px;font-size:var(--text-sm);line-height:1.7}
@media(max-width:560px){.radar-flex .radar-wrap{flex-basis:100%}}
.detail-section--diff .diff-kind{margin:0 0 12px}
.diff-kind-badge{display:inline-block;background:var(--accent-light);color:var(--accent-hover);border:1px solid #cfe0fb;border-radius:var(--radius);padding:3px 12px;font-size:var(--text-sm);font-weight:700}
.diff-cols{display:flex;flex-wrap:wrap;gap:14px}
.diff-col{flex:1 1 260px;min-width:0;border:1px solid var(--gray-200);border-radius:var(--radius);overflow:hidden;background:#fff}
.diff-col-head{padding:8px 14px;font-weight:700;font-size:var(--text-md);color:#fff}
.diff-col--without .diff-col-head{background:var(--muted)}
.diff-col--with .diff-col-head{background:var(--accent)}
.diff-list{list-style:none;margin:0;padding:12px 14px;display:flex;flex-direction:column;gap:9px}
.diff-list li{position:relative;padding-left:24px;font-size:var(--text-table);line-height:1.65}
.diff-list li::before{position:absolute;left:0;top:0;font-weight:700}
.diff-x::before{content:"×";color:#c0392b}
.diff-o::before{content:"○";color:#0b7a3b}
.diff-note{font-size:var(--text-sm);margin:12px 0 0}
.cmp-radar{margin:14px 0 6px}
.radar-wrap--cmp{max-width:420px}
.radar-leg-row{display:flex;flex-wrap:wrap;gap:6px 16px;justify-content:center;margin:6px 0 0}
.radar-leg{display:inline-flex;align-items:center;gap:6px;font-size:var(--text-sm);color:var(--ink)}
.radar-leg-key{display:inline-block;width:12px;height:12px;border-radius:3px}
.stats-hensa-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch}
.stats-hensa-table{width:100%;border-collapse:collapse;background:#fff;border:none;font-size:var(--text-table);table-layout:auto}
.stats-hensa-table th,.stats-hensa-table td{padding:9px 12px;border:none;text-align:left;vertical-align:middle;line-height:1.5}
.stats-hensa-table tr:last-child th,.stats-hensa-table tr:last-child td{border-bottom:none}
.stats-hensa-table tbody tr:nth-child(even) th,.stats-hensa-table tbody tr:nth-child(even) td{background:var(--zebra)}
.stats-hensa-table thead th{background:#edf2f8;font-weight:600;white-space:nowrap;color:var(--ink)}
.stats-hensa-table td.stat-hensa{text-align:center;font-weight:700;color:var(--accent);font-variant-numeric:tabular-nums;width:3.2em;white-space:nowrap}
.stats-hensa-table tbody th{font-weight:600;word-break:break-word;color:var(--ink)}
.stats-hensa-table td:last-child{text-align:right;color:var(--muted);white-space:nowrap;width:5.5em}
.sal-table col.sal-col-salary{width:20%}.sal-table col.sal-col-occ{width:26%}
.sal-table .sal-cell{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}
.sal-table .sal-occ{color:var(--muted);white-space:normal}
.cal-nav{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}
.cal-nav a{font-size:var(--text-sm);padding:5px 11px;background:var(--gray-50);border:1px solid var(--gray-200);border-radius:var(--radius);text-decoration:none;color:var(--ink-deep)}
.cal-month{margin:18px 0}.cal-month h2{font-size:1.1rem}
.cal-back{font-size:var(--text-sm);margin:10px 0 0}.cal-back a{color:var(--muted)}
.detail-faq{margin:32px 0}
.faq-item{border:none;border-radius:var(--radius);margin:8px 0;background:transparent}
.faq-item summary{cursor:pointer;padding:12px 15px;font-weight:600;color:var(--ink-deep);list-style-position:inside}
.faq-item summary:hover{color:var(--accent,#1a4f8f)}
.faq-item .faq-a{padding:0 15px 13px;color:var(--ink,#333);line-height:1.7}

/* 転職・就職CTA（職種ページ） */
.jobchange{margin:20px 0 0;border:1px solid #cfe3d6;background:#f2faf5;border-radius:var(--radius);padding:16px 18px}
.jobchange h2{font-size:1.08rem;margin:.1em 0 .4em;color:#0e6231;border:none;padding:0}
.jc-lead{margin:.2em 0 .8em;color:#33404f;font-size:.95rem}
.jc-list{list-style:none;padding:0;margin:0;display:grid;gap:10px}
.jc-card{background:#fff;border:none;border-radius:var(--radius);padding:12px 14px}
.jc-name{font-weight:700;color:#1b2430}
.jc-note{display:block;color:#5a6b60;font-size:.85rem;margin:2px 0 9px}
.btn-jobchange{display:inline-block;background:#127a3e;color:#fff;font-weight:700;padding:9px 18px;border-radius:var(--radius)}
.btn-jobchange:hover{background:#0e6231;text-decoration:none;color:#fff}
.jc-disclosure{font-size:.8125rem;margin:.7em 0 0}

/* 詳細ページ: おすすめ講座・教材CTA */
.detail-section--materials .mat-lead{margin:.1em 0 .9em;color:var(--ink);font-size:.98rem}
.mat-list{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.mat-card{display:flex;flex-direction:column;background:#fff;border:1px solid var(--table-border);border-radius:var(--radius);padding:13px 15px}
.mat-card--course{border-color:#bcd3f5;background:#f6faff}
.mat-card--banner{align-items:center;justify-content:center;padding:12px}
.mat-banner{display:block;line-height:0;text-decoration:none}
.mat-banner:hover{text-decoration:none}
.mat-banner img,.mat-banner .cert-cover--banner{display:block;max-width:100%;height:auto}
.mat-banner .cert-cover--banner{width:250px;max-width:100%}
.mat-head{display:flex;align-items:center;gap:8px;margin-bottom:7px;flex-wrap:wrap}
.mat-badge{display:inline-block;font-size:.75rem;font-weight:700;padding:2px 9px;border-radius:var(--radius);line-height:1.5}
.mat-badge--course{background:var(--accent);color:#fff}
.mat-badge--book{background:#f0ead6;color:#6b5310}
.mat-prov{font-size:.8rem;color:var(--muted)}
.mat-title{font-weight:var(--fw-semibold);color:var(--ink-deep);text-decoration:none;line-height:1.5}
.mat-title:hover{color:var(--accent);text-decoration:underline;text-underline-offset:2px}
.mat-note{color:var(--muted);font-size:.85rem;margin:5px 0 0;line-height:1.55}
.mat-cta{margin-top:12px;align-self:flex-start;font-weight:700;font-size:.9rem;padding:8px 16px;border-radius:var(--radius);text-decoration:none;transition:background .15s,border-color .15s}
.mat-cta--course{background:var(--accent);color:#fff}
.mat-cta--course:hover{background:var(--accent-hover);color:#fff;text-decoration:none}
.mat-cta--book{background:#fff;color:var(--accent);border:1px solid var(--accent)}
.mat-cta--book:hover{background:var(--accent-light);color:var(--accent-hover);text-decoration:none}
.mat-more{display:flex;flex-wrap:wrap;gap:8px 22px;margin:14px 0 0}
.mat-more-link{font-weight:var(--fw-semibold);font-size:.9rem;color:var(--accent);text-decoration:none}
.mat-more-link:hover{color:var(--accent-hover);text-decoration:underline;text-underline-offset:2px}
.mat-search{margin:.2em 0 0}
.mat-disclosure{font-size:.8125rem;margin:1em 0 0}
@media(max-width:600px){.mat-list{grid-template-columns:1fr}}

/* スマホ用 固定CTAバー（詳細ページ・開閉可） */
.cta-bar{display:none}
@media(max-width:600px){
.cta-bar{display:block;position:fixed;left:0;right:0;bottom:0;z-index:55;background:#fff;border-top:1px solid var(--table-border);box-shadow:0 -4px 14px rgba(0,0,0,.12);padding:8px 12px calc(8px + env(safe-area-inset-bottom,0px))}
.cta-bar[hidden]{display:none}
.cta-bar-inner{display:flex;align-items:center;gap:10px;max-width:640px;margin:0 auto}
.cta-bar-text{flex:1 1 auto;display:flex;align-items:center;font-size:.875rem;font-weight:600;color:var(--ink);line-height:1.35;min-width:0}
.cta-bar-name{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;min-width:0}
.cta-bar-pr{flex:0 0 auto;display:inline-block;font-size:.6875rem;font-weight:700;color:var(--muted);border:1px solid var(--gray-300);border-radius:3px;padding:0 4px;margin-right:5px;vertical-align:middle}
.cta-bar-btn{flex:0 0 auto;max-width:55%;overflow:hidden;text-overflow:ellipsis;background:var(--accent);color:#fff;font-weight:700;font-size:.9rem;padding:10px 14px;border-radius:var(--radius);text-decoration:none;white-space:nowrap}
.cta-bar-btn:hover{background:var(--accent-hover);color:#fff;text-decoration:none}
.cta-bar-close{flex:0 0 auto;background:none;border:none;color:var(--muted);font-size:1.35rem;line-height:1;min-width:40px;min-height:40px;padding:0;cursor:pointer}
.has-cta-bar .site-footer{padding-bottom:76px}}

/* Courses (おすすめ試験対策講座) */
.course-controls{align-items:flex-end;margin-top:20px}
.course-filter-field{display:flex;flex-direction:column;gap:6px;flex:1 1 260px;min-width:0}
.course-filter-field input,.course-filter-field select{width:100%;flex:0 0 auto}
.course-filter-label{font-size:var(--text-sm);font-weight:600;color:var(--muted)}
.courses-partner{margin:6px 0 26px;padding:16px 18px;background:var(--gray-50);border:none;border-radius:var(--radius)}
.courses-partner h2{font-size:1.1rem;margin:0 0 .3em}
.courses-partner-lead{margin:0 0 12px;font-size:var(--text-sm)}
.courses-list-h{font-size:1.15rem;margin:0 0 .5em}
.courses-count{margin:-4px 0 12px}
.courses-table-wrap{margin-bottom:20px}
.courses-table{min-width:480px}
.courses-col-name{width:38%}
.courses-col-title{width:62%}
.courses-table .courses-cell-name a{font-weight:var(--fw-semibold);color:var(--ink-deep);text-decoration:none}
.courses-table .courses-cell-name a:hover{color:var(--accent);text-decoration:underline;text-underline-offset:2px}
.courses-table .courses-cell-title a{color:var(--accent);font-weight:var(--fw-semibold);text-decoration:none}
.courses-table .courses-cell-title a:hover{text-decoration:underline;text-underline-offset:2px}
.course-ext{font-size:.85em;margin-left:2px;font-weight:700}
.courses-foot{margin-top:18px}

/* Fields */
.field-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
@media(max-width:900px){.field-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:520px){.field-grid{grid-template-columns:1fr}}
.field-card{display:flex;align-items:flex-start;gap:12px;background:transparent;border:none;border-radius:var(--radius);padding:12px 8px;text-decoration:none;color:inherit;transition:border-color .15s,background .15s}
.field-card:hover,.field-card:focus-visible{background:var(--accent-light);text-decoration:none}
.field-card .icon{flex-shrink:0;width:40px;height:40px;display:flex;align-items:center;justify-content:center;background:var(--accent-light);border-radius:var(--radius);color:var(--accent-hover)}
.field-card .icon-svg{width:22px;height:22px}
.field-card-body{min-width:0;flex:1}
.field-card-top{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;margin:0 0 4px}
.field-card h3{font-size:1rem;font-weight:var(--fw-semibold);line-height:1.35;color:var(--ink-deep);margin:0;word-break:keep-all;overflow-wrap:anywhere}
.field-count{flex-shrink:0;margin-top:1px;padding:3px 7px;border-radius:var(--radius);font-size:var(--text-sm);font-weight:600;color:var(--muted);background:transparent;border:none;line-height:1.2;white-space:nowrap}
.field-examples{font-size:var(--text-sm);color:#5a6570;line-height:1.45;margin:0}

/* Compare cards */
.compare-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
@media(max-width:900px){.compare-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:560px){.compare-grid{grid-template-columns:1fr}}
.compare-card{display:flex;flex-direction:column;position:relative;background:transparent;border:none;border-radius:var(--radius);padding:12px 40px 12px 8px;text-decoration:none;color:inherit;transition:border-color .15s,background .15s}
.compare-card:hover,.compare-card:focus-visible{background:var(--accent-light);text-decoration:none}
.compare-tag{font-size:var(--text-sm);font-weight:600;color:var(--accent-hover);letter-spacing:.04em;margin-bottom:6px}
.compare-names{font-size:1rem;font-weight:var(--fw-semibold);line-height:1.45;color:var(--ink-deep);margin:0;flex:1}
.compare-names .compare-sep{color:var(--muted);font-weight:400;font-size:var(--text-sm);margin:0 .2em}
.compare-go{position:absolute;right:14px;top:50%;transform:translateY(-50%);font-size:var(--text-md);font-weight:600;color:var(--accent);line-height:1}
.compare-card:hover .compare-go,.compare-card:focus-visible .compare-go{color:var(--accent-hover)}

/* Buttons */
.btn{display:inline-flex;align-items:center;justify-content:center;background:var(--accent);color:#fff;padding:9px 18px;border-radius:var(--radius);font-size:var(--text-md);font-weight:600;text-decoration:none;border:none;cursor:pointer;font-family:inherit}
.btn:hover{background:var(--accent-hover);text-decoration:none}
.btn-outline{background:#fff;color:var(--accent);border:1px solid var(--accent)}
.btn-outline:hover{background:var(--gray-100)}

/* Lists / search */
h1{font-size:var(--text-xl);margin:.1em 0 .35em;color:var(--ink-deep);font-weight:var(--fw-bold)}
h2{color:var(--ink-deep)}
.lead{color:var(--ink);font-size:var(--text-md);margin:0 0 14px;line-height:1.75}
.lead p{margin:0 0 .75em;color:inherit}
.lead p:last-child{margin-bottom:0}
.lead strong{color:var(--accent);font-weight:var(--fw-semibold);text-decoration:underline;text-underline-offset:2px}
.controls{display:flex;gap:10px 14px;flex-wrap:wrap;margin:16px 0;align-items:flex-end}
.controls input,.controls select{padding:10px 12px;border:1px solid var(--gray-300);border-radius:var(--radius);font-size:var(--text-md);font-family:inherit;background:#fff;color:var(--ink)}
.controls > input{flex:1 1 260px}.controls select{cursor:pointer}
.ctl{display:inline-flex;flex-direction:column;gap:3px;min-width:0}
.ctl-l{font-size:var(--text-sm);font-weight:600;color:var(--muted);letter-spacing:.02em}
.ctl select{width:100%;min-width:130px}
@media(max-width:560px){.ctl{flex:1 1 44%}}
.filters{display:flex;flex-wrap:wrap;gap:14px;margin:-6px 0 6px;font-size:var(--text-sm);color:var(--muted)}
.filters label{display:inline-flex;align-items:center;gap:5px;cursor:pointer}
.results{list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:2px}
.results li{background:transparent;border:none;border-radius:var(--radius);padding:10px 8px}
.results li:hover{background:var(--zebra)}
.results li a{font-weight:600}
/* 資格の一覧・ランキングリスト */
.cert-list{list-style:none;padding:0;margin:.5em 0 0;display:flex;flex-direction:column;gap:2px}
.cl-item{display:flex;align-items:stretch;gap:10px}
.cl-rank{flex-shrink:0;display:flex;align-items:center;justify-content:center;min-width:30px;font-weight:700;font-size:var(--text-lg);color:var(--muted);font-variant-numeric:tabular-nums;line-height:1}
.cl-rank--top{color:var(--accent)}
.cl-link{flex:1;min-width:0;display:flex;flex-direction:column;gap:5px;background:transparent;border:none;border-radius:var(--radius);padding:10px 8px;text-decoration:none;color:inherit;transition:background .15s}
.cl-link:hover,.cl-link:focus-visible{background:var(--accent-light);text-decoration:none}
.cl-name{font-size:var(--text-md);font-weight:var(--fw-semibold);color:var(--ink);line-height:1.4}
.cl-link:hover .cl-name{color:var(--accent-hover)}
.cl-meta{display:flex;flex-wrap:wrap;align-items:center;gap:5px 9px;font-size:var(--text-sm);color:var(--muted);line-height:1.4}
.cl-major,.cl-cat{color:var(--muted)}
.cl-data{color:var(--muted);font-weight:600}
.cert-list--ranked .cl-rank{min-width:34px}
@media(max-width:480px){.cl-rank{min-width:22px;font-size:var(--text-md)}.cert-list--ranked .cl-rank{min-width:26px}}
.results .meta{display:block;color:var(--muted);font-size:var(--text-sm);margin-top:3px}
.hint{font-size:var(--text-sm);margin:4px 0 10px;color:var(--muted)}
.results-bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:2px 0 2px}
.results-bar #status{margin:0}
.clear-filters{background:none;border:none;color:var(--accent);font-family:inherit;font-size:var(--text-sm);font-weight:600;cursor:pointer;padding:0;text-decoration:underline;text-underline-offset:2px}
.clear-filters:hover{color:var(--accent-hover)}
.muted,.note-muted{color:var(--muted)}
.prov-tag{display:inline-block;background:#fff3e0;color:#e65100;border:1px solid #ffcc80;border-radius:var(--radius);padding:0 6px;font-size:.75rem;font-weight:700;margin-left:2px;vertical-align:middle}
.prov-note{font-size:.8125rem}

.crumbs{font-size:var(--text-sm);color:var(--muted);margin-bottom:10px}
.crumbs a{color:var(--ink)}

/* Badges (subtle) */
.badge{display:inline-block;padding:1px 8px;border-radius:var(--radius);font-size:var(--text-sm);font-weight:600;border:1px solid var(--gray-300);color:var(--muted);background:var(--gray-100);vertical-align:middle}
.badge-national,.b-国家{color:#9a3b32;background:#fbeeec;border-color:#eccfca}
.badge-public,.b-公的{color:var(--accent-hover);background:var(--accent-light);border-color:rgba(26,79,143,.22)}
.badge-private,.b-民間{color:#3a6b46;background:#eef5f0;border-color:#cfe2d5}
.badge-unknown,.b-要確認{color:var(--muted);background:var(--gray-100);border-color:var(--gray-300)}
.badge-overseas{color:#6a4a8a;background:#f3eef8;border-color:#ddd0ea}

/* Spec table (detail) */
table.spec{width:100%;border-collapse:collapse;background:#fff;border:none;font-size:var(--text-table);font-weight:var(--fw-regular);color:var(--ink)}
.spec-wrap{overflow:hidden;background:#fff}
.spec-wrap table.spec{border:none;border-radius:0}
table.spec tr:last-child th,table.spec tr:last-child td{border-bottom:none}
table.spec th,table.spec td{text-align:left;padding:10px 14px;border:none;vertical-align:middle;line-height:1.55}
table.spec th{width:34%;background:transparent;color:var(--muted);font-weight:var(--fw-regular);font-size:1rem;white-space:nowrap}
@media(max-width:600px){table.spec,table.spec tbody,table.spec tr,table.spec th,table.spec td{display:block;width:auto}.page-detail .spec-sections table.spec{table-layout:auto}table.spec th{white-space:normal;border-bottom:none;padding:9px 14px 1px}table.spec td{padding:1px 14px 11px}}
.related{margin-top:24px}.related ul{padding-left:1.1em}
.official-cta{margin:16px 0 6px}
.btn-official{display:inline-block;background:var(--accent);color:#fff;font-size:var(--text-table);font-weight:var(--fw-semibold);padding:11px 20px;border-radius:var(--radius);text-decoration:none}
.btn-official:hover{background:var(--accent-hover);color:#fff;text-decoration:none}
.provenance{font-size:var(--text-sm);color:var(--muted);margin:10px 0 0}
.feat-list{margin:.2em 0 .6em;padding-left:1.1em}.feat-list li{margin:2px 0}
.notice-defunct{font-size:var(--text-sm);color:#7a4f00;background:#fff7e6;border:none;border-radius:var(--radius);padding:11px 14px;margin:18px 0 0;line-height:1.7}
.notice-defunct a{color:#9a3412}
.container:has(.page-article){max-width:880px}
.page-article{max-width:100%;margin:0 auto}
.page-article .article-section{margin:26px 0}
.page-article .article-section p{line-height:1.85;margin:.6em 0}
.page-article .article-section strong{font-weight:700}
.page-article .article-section .em-accent{color:var(--accent);font-weight:700;text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:2px}
.article-meta{display:flex;gap:14px;flex-wrap:wrap;font-size:var(--text-sm);color:var(--muted);margin:.3em 0 1.1em}
.article-cat{font-size:var(--text-sm);color:var(--accent,#1a4f8f);font-weight:600}
.article-toc{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 6px}
.article-toc-link{display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border:1px solid var(--gray-200);border-radius:var(--radius);background:#fff;color:var(--ink);font-size:var(--text-sm);font-weight:600;text-decoration:none}
.article-toc-link:hover{border-color:var(--accent);color:var(--accent);background:var(--accent-light);text-decoration:none}
.article-toc-count{display:inline-flex;align-items:center;justify-content:center;min-width:1.5em;height:1.5em;padding:0 .35em;border-radius:var(--radius);background:var(--gray-100);color:var(--muted);font-size:.75rem;font-weight:700}
.article-group{margin-top:28px;scroll-margin-top:84px}
.article-group-title{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;font-size:var(--text-lg);padding-bottom:0}
.article-group-count{font-size:var(--text-sm);font-weight:var(--fw-regular);color:var(--muted)}
.article-list{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:6px 28px;margin-top:8px}
.article-card{display:flex;flex-direction:column;border:none;border-radius:var(--radius);padding:12px 8px;background:transparent;transition:background .15s ease}
.article-card:hover{background:var(--zebra)}
.article-card-title{font-size:1.0625rem;font-weight:var(--fw-bold);line-height:1.5;margin:0}
.article-card-title a{color:var(--ink-deep);text-decoration:none}
.article-card:hover .article-card-title a{text-decoration:underline}
.article-card-desc{font-size:var(--text-sm);color:var(--muted);line-height:1.7;margin:.5em 0 0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.article-card-more{margin-top:auto;padding-top:.7em;color:var(--accent);font-size:var(--text-sm);font-weight:var(--fw-bold)}
.article-cert-links{margin:12px 0}
.article-related{margin-top:26px}
.article-inline-link{margin:8px 0}
.article-foot-note{font-size:var(--text-sm);color:var(--muted);margin-top:28px;line-height:1.7}
.article-answer{background:#eef4fb;border:none;border-radius:var(--radius);padding:14px 16px;margin:18px 0}
.article-answer-h{font-weight:700;color:var(--accent,#1a4f8f);font-size:var(--text-sm);margin:0 0 4px}
.article-answer p{margin:0;line-height:1.8}
.article-toc{background:var(--gray-50);border:none;border-radius:var(--radius);padding:14px 18px;margin:18px 0}
.article-toc-h{font-weight:700;font-size:var(--text-sm);margin:0 0 6px}
.article-toc ol{margin:0;padding-left:1.4em}.article-toc li{margin:3px 0}
.article-table-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:14px 0;background:#fff}
.article-table{border-collapse:collapse;width:100%;font-size:var(--text-table);color:var(--ink);background:#fff}
.article-table th,.article-table td{padding:11px 14px;text-align:left;vertical-align:top;line-height:1.6;border:none}
.article-table tbody tr:last-child th,.article-table tbody tr:last-child td{border-bottom:none}
.article-table thead th{background:#edf2f8;color:var(--ink);font-weight:var(--fw-semibold);white-space:nowrap;font-size:1rem}
.article-table tbody tr:nth-child(even) th,.article-table tbody tr:nth-child(even) td{background:var(--zebra)}
.article-table tbody td:first-child{font-weight:var(--fw-semibold);color:var(--ink-deep)}
/* 記事本文をサイト共通のカード/見出し流儀に合わせる（左アクセントバー・カード余白） */
.page-article .article-section{margin:32px 0}
.page-article .detail-section-title{line-height:1.4}
.page-article .article-answer{margin:20px 0 22px}
.page-article .article-toc{margin:20px 0 26px}
.page-article .article-cert-links{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:16px 0}
.page-article .article-cert-links li{margin:0;padding:12px 14px;gap:8px;transition:border-color .12s,box-shadow .12s}
.page-article .article-cert-links li::before{content:"›";color:var(--accent);font-weight:700;font-size:1.2em;line-height:1}
.page-article .article-cert-links li a{flex:1;min-width:0}
.page-article .article-cert-links li:hover{background:var(--zebra)}
.page-article .article-related{border-top:none;padding-top:0}
.page-article .article-related ul{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:1fr 1fr;gap:8px}
.page-article .article-related li a{display:block;padding:9px 8px;background:transparent;border:none;border-radius:var(--radius);color:var(--ink);text-decoration:none;transition:border-color .12s,background .12s}
.page-article .article-related li a::before{content:"▶";color:var(--accent);font-size:.75em;margin-right:8px;vertical-align:middle}
.page-article .article-related li a:hover{background:var(--accent-light);text-decoration:none}
@media(max-width:560px){.page-article .article-cert-links,.page-article .article-related ul{grid-template-columns:1fr}}
.feat-list a,.rel-links a,.careers a,.feature-nav a,.detail-related a,.results li a{color:var(--accent);text-decoration:none}
.feat-list a:hover,.rel-links a:hover,.careers a:hover,.feature-nav a:hover,.detail-related a:hover,.results li a:hover{text-decoration:underline;text-underline-offset:2px}
.updated{font-size:var(--text-sm);color:var(--muted);margin:.1em 0 .6em}.updated .muted{margin-left:.4em}
.tag-chip{display:inline-block;background:var(--gray-100);color:var(--muted);border:1px solid var(--gray-200);border-radius:var(--radius);padding:2px 10px;margin:2px 4px 2px 0;font-size:var(--text-sm)}
.tag-ind{background:var(--accent-light);color:var(--accent-hover);border-color:rgba(26,79,143,.18)}
a.tag-chip{text-decoration:none;cursor:pointer;transition:border-color .12s,background .12s}
a.tag-chip:hover{border-color:var(--accent);background:var(--accent-light);text-decoration:none}
.diff-badge{display:inline-block;font-weight:var(--fw-semibold);font-size:var(--text-sm);padding:2px 9px;border-radius:var(--radius);border:1px solid;vertical-align:middle;line-height:1.35}
.diff-veryeasy{color:var(--accent-hover);background:var(--accent-light);border-color:rgba(26,79,143,.22)}
.diff-easy{color:#3a6b46;background:#eef5f0;border-color:#cfe2d5}
.diff-mid{color:var(--gray-700);background:var(--gray-100);border-color:var(--gray-300)}
.diff-hard{color:#8a5a2a;background:#f7f0e8;border-color:#e8dcc8}
.diff-veryhard{color:#9a3b32;background:#fbeeec;border-color:#eccfca}
.diff-meter{display:inline-flex;gap:3px;vertical-align:middle;margin-right:8px}
.diff-meter .seg{width:13px;height:7px;border-radius:2px;background:var(--gray-200)}
.diff-meter .seg.on.diff-veryeasy{background:#4a90d9}
.diff-meter .seg.on.diff-easy{background:#4a9e6b}
.diff-meter .seg.on.diff-mid{background:#c9a227}
.diff-meter .seg.on.diff-hard{background:#cc7a33}
.diff-meter .seg.on.diff-veryhard{background:#c0453b}
.diff-rank{display:inline-block;font-weight:700;font-size:var(--text-sm);padding:2px 10px;border-radius:var(--radius);background:var(--gray-700);color:#fff;margin:1px 2px 1px 0}
.diff-rank-field{background:var(--accent-hover)}
.diff-meta{font-size:var(--text-sm);margin-top:3px}
.roadmap{margin:.4em 0 .8em}.roadmap h3{font-size:var(--text-lg);font-weight:var(--fw-bold);margin:.7em 0 .5em;color:var(--ink-deep)}
.rm-track{list-style:none;display:flex;flex-wrap:wrap;align-items:stretch;gap:12px 20px;padding:0;margin:.2em 0}
.rm-step{display:flex;align-items:center;gap:10px;background:#fff;border:1px solid var(--gray-300);border-radius:var(--radius);padding:10px 14px;position:relative}
.rm-num{flex-shrink:0;display:flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:50%;background:var(--gray-200);color:var(--muted);font-size:var(--text-sm);font-weight:700;font-variant-numeric:tabular-nums}
.rm-name{font-weight:600;line-height:1.3}
a.rm-name{color:var(--accent);text-decoration:none}
a.rm-name:hover{text-decoration:underline}
.rm-step:not(:last-child)::after{content:"›";position:absolute;right:-14px;top:50%;transform:translateY(-50%);color:var(--muted);font-weight:700;font-size:1.3rem;line-height:1}
.rm-cur{background:var(--accent-light);border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset}
.rm-cur .rm-num{background:var(--accent);color:#fff}
.rm-cur .rm-name{color:var(--ink-deep);font-weight:700}
.rm-badge{flex-shrink:0;font-size:var(--text-sm);font-weight:700;color:#fff;background:var(--accent);border-radius:var(--radius);padding:2px 7px;white-space:nowrap}
@media(max-width:560px){.rm-track{flex-direction:column;gap:18px 0}.rm-step{width:100%}.rm-step:not(:last-child)::after{content:"▾";right:auto;left:25px;top:auto;bottom:-15px;transform:translateX(-50%)}}
.careers-sec,.rel-links{margin:32px 0 0;padding-top:0}
.careers-sec h2,.rel-links h2,.occ-work h2,.occ-salary h2{font-size:var(--text-lg);font-weight:var(--fw-bold);margin:.2em 0 .4em}
.careers,.rel-links ul{margin:.2em 0;padding-left:1.1em}.careers li{margin:2px 0}
.careers-src{font-size:var(--text-sm);margin:.3em 0 0}
.occ-list{columns:2;column-gap:22px}.occ-list li{break-inside:avoid;padding:4px 0;margin-bottom:4px}
@media(max-width:560px){.occ-list{columns:1}}
.jobtag{margin:.5em 0 0;font-size:var(--text-sm)}
.pr-badge{display:inline-block;background:var(--gray-600,#5f6368);color:#fff;font-size:var(--text-sm);font-weight:700;padding:1px 6px;border-radius:var(--radius);margin-left:8px;vertical-align:middle;letter-spacing:.05em}
.ad-disclosure{font-size:var(--text-sm);color:var(--muted);margin:0 0 10px}
.materials{list-style:none;padding:0;margin:.2em 0}
.materials li{display:flex;gap:10px;align-items:flex-start;padding:6px 0;margin-bottom:4px}
.mat-kind{flex:0 0 auto;background:var(--accent-light);color:var(--accent-hover);border:1px solid rgba(26,79,143,.18);border-radius:var(--radius);font-size:var(--text-sm);font-weight:var(--fw-semibold);padding:2px 8px;margin-top:2px}
.mat-body{flex:1}.mat-note{display:block;color:var(--muted);font-size:var(--text-sm);margin-top:2px}
.materials a{color:var(--accent);font-weight:var(--fw-semibold);text-decoration:underline;text-underline-offset:2px}
.materials a:hover{color:var(--accent-hover)}
.mat-foot{font-size:var(--text-sm);margin:.4em 0 0}
.occ-meta{background:var(--gray-50);border:none;border-radius:var(--radius);padding:10px 13px;margin:10px 0}
.occ-stats{margin:0 0 6px}.occ-fields{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px}
.occ-stats-label{font-size:var(--text-sm);color:var(--muted);font-weight:600;margin-right:4px}
.occ-stat{display:inline-block;background:var(--accent-light);color:var(--accent-hover);border:1px solid rgba(26,79,143,.18);border-radius:var(--radius);font-size:var(--text-sm);padding:1px 8px;margin-right:6px}
.occ-work{margin:14px 0 0}.occ-work p{margin:.2em 0}
.occ-salary{margin:14px 0 0}
.salary-range{font-size:var(--text-lg);font-weight:700;color:var(--accent);margin:.1em 0}
.occ-salary-note{font-size:var(--text-sm)}
.occ-salary-age{margin-top:16px}
.sage-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch}
.sage-table{width:100%;border-collapse:collapse;background:#fff;border:none;font-size:var(--text-table)}
.sage-table th,.sage-table td{padding:8px 12px;border:none;text-align:left;vertical-align:middle}
.sage-table tr:last-child th,.sage-table tr:last-child td{border-bottom:none}
.sage-table tbody tr:nth-child(even) th,.sage-table tbody tr:nth-child(even) td{background:var(--zebra)}
.sage-table thead th{background:#edf2f8;font-weight:600;white-space:nowrap;color:var(--ink)}
.sage-table tbody th{font-weight:700;color:var(--accent);white-space:nowrap;width:3.5em}
.sage-range{white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}
.sage-unit{font-size:var(--text-sm);font-weight:400;color:var(--muted);margin-left:2px}
.sage-barcell{width:46%;min-width:120px}
.sage-bar{display:block;height:12px;background:var(--accent);opacity:.5;border-radius:var(--radius)}
.sage-barhead{width:46%}
@media(max-width:520px){.sage-barcell,.sage-barhead{display:none}}
.occ-skills{display:flex;flex-wrap:wrap;gap:2px 0}
.hub-grp{font-size:var(--text-lg);font-weight:var(--fw-bold);margin:1.1em 0 .3em;color:var(--ink-deep)}
.vs-table{width:100%;border-collapse:collapse;margin:14px 0;font-size:var(--text-table);color:var(--ink);table-layout:fixed;--vs-label-w:9rem}
.vs-table col.vs-col-label{width:var(--vs-label-w)}
.vs-table th,.vs-table td{border:none;padding:10px 14px;text-align:left;vertical-align:top;overflow-wrap:break-word;font-size:var(--text-table);line-height:1.5}
.vs-table thead th{background:#edf2f8;color:var(--ink-deep);text-align:center;font-size:1rem}
.vs-table tbody tr:nth-child(even) th,.vs-table tbody tr:nth-child(even) td{background:var(--zebra)}
.vs-table tbody th{color:var(--muted);white-space:nowrap;width:var(--vs-label-w);font-size:1rem}
.vs-cta{margin:14px 0;display:flex;gap:10px;flex-wrap:wrap}
.feature-nav{margin-top:0;padding-top:0}
.feature-nav h2{font-size:var(--text-lg);margin:.6em 0 .3em}
.feature-nav h3{font-size:var(--text-lg);font-weight:600;color:var(--ink);margin:.9em 0 .3em}
.feature-nav ul{margin:.2em 0 .6em;padding-left:1.1em}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip{display:inline-block;padding:5px 11px;border:1px solid var(--gray-300);background:#fff;border-radius:var(--radius);font-size:var(--text-sm);color:var(--ink)}
.chip:hover{background:var(--accent-light);border-color:var(--accent);text-decoration:none}

/* Compare bar + table */
.cmp-add{margin-right:9px;cursor:pointer}.cmp-add input{width:16px;height:16px;vertical-align:middle;cursor:pointer}
.cmpbar{position:fixed;left:0;right:0;bottom:0;background:var(--ink-deep);color:#fff;display:none;z-index:20;border-top:1px solid var(--gray-800)}
.cmpbar.on{display:block}
.cmpbar-inner{max-width:1200px;margin:0 auto;padding:10px var(--page-gutter);display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.cmpbar-lbl{font-size:var(--text-sm);color:var(--on-dark-muted)}
.cmpbar .pill{display:inline-flex;align-items:center;gap:5px;background:var(--gray-800);padding:4px 10px;border-radius:var(--radius);font-size:var(--text-sm);border:1px solid var(--gray-700);color:#fff}
.cmpbar .pill button{background:none;border:none;color:var(--on-dark-muted);cursor:pointer;font:inherit;padding:0 0 0 2px;line-height:1}
.cmpbar .pill button:hover{color:#fff}
.cmpbar .btn{margin-left:auto}
.cmpbar-pills{display:flex;flex-wrap:wrap;gap:8px}
@media(min-width:601px){.rm-track{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:12px 24px}}
body.cmp-open{padding-bottom:76px}
.cmpbar .btn{background:var(--accent);color:#fff;font-weight:var(--fw-semibold);padding:7px 16px;border-radius:var(--radius)}
.cmpbar .btn:hover{background:var(--accent-hover)}
.cmpbar .btn-ghost{background:transparent;color:var(--on-dark);border:1px solid var(--gray-700);padding:6px 13px;border-radius:var(--radius);cursor:pointer;font:inherit;font-size:var(--text-sm)}
.cmpbar .btn-ghost:hover{background:rgba(255,255,255,.08)}
.cmp-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch}
table.cmp{width:100%;border-collapse:collapse;background:#fff;border:none;table-layout:fixed;--cmp-label-w:9rem;font-size:var(--text-table);color:var(--ink)}
table.cmp col.cmp-col-label{width:var(--cmp-label-w)}
table.cmp th,table.cmp td{text-align:left;padding:10px 14px;border:none;vertical-align:top;font-size:var(--text-table);color:var(--ink);line-height:1.5;overflow-wrap:break-word}
table.cmp thead th{background:#edf2f8;color:var(--ink-deep);font-weight:700;font-size:1rem}
table.cmp tbody tr:nth-child(even) th,table.cmp tbody tr:nth-child(even) td{background:var(--zebra)}
table.cmp tbody th{background:#fff;color:var(--muted);white-space:nowrap;width:var(--cmp-label-w);font-size:1rem}
table.cmp tbody th,table.cmp thead th:first-child{position:sticky;left:0;z-index:1}
table.cmp thead th:first-child{background:#edf2f8;z-index:2}

/* Footer */
.site-footer{background:var(--gray-50);margin-top:auto;color:var(--muted)}
.site-footer-inner{max-width:1200px;margin:0 auto;padding:20px var(--page-gutter) 18px}
.footer-recent{margin:0 0 28px}
.footer-recent-label{display:block;font-size:var(--text-sm);color:var(--muted);font-weight:600;margin-bottom:9px}
.footer-recent-list{list-style:none;display:flex;flex-wrap:wrap;gap:7px;margin:0;padding:0}
.footer-recent-list a{display:inline-block;max-width:220px;padding:5px 12px;border:1px solid var(--gray-200);border-radius:var(--radius);font-size:var(--text-sm);color:var(--muted);text-decoration:none;background:#fff;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;vertical-align:middle}
.footer-recent-list a:hover{color:var(--ink);border-color:var(--gray-300);text-decoration:none}
.site-footer-brand{font-size:var(--text-md);font-weight:700;color:var(--ink-deep);margin:0 0 6px}
.footer-bar{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 24px;margin-bottom:8px}
.footer-bar .site-footer-brand{margin:0}
.footer-links{display:flex;flex-wrap:wrap;gap:4px 16px}
.footer-links a{font-size:var(--text-sm);color:var(--muted);text-decoration:none}
.footer-links a:hover{color:var(--ink);text-decoration:underline;text-underline-offset:2px}
.site-footer-copy{font-size:.8125rem;color:var(--muted);line-height:1.6;margin:0}
.policy-date{margin-top:24px;color:var(--muted);font-size:var(--text-sm)}
.contact-mail{font-size:var(--text-md);font-weight:700}
/* Partner sites (おすすめ対策サイト) */
.partner-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
@media(max-width:720px){.partner-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:460px){.partner-grid{grid-template-columns:1fr}}
.partner-card{display:flex;flex-direction:column;gap:2px;min-width:0;overflow:hidden;background:transparent;border:none;border-radius:var(--radius);padding:10px 8px;text-decoration:none;color:inherit;transition:background .15s}
.partner-card:hover{background:var(--accent-light);text-decoration:none}
.partner-card-name,.partner-card-tag{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.partner-card-name{font-size:1rem;font-weight:var(--fw-semibold);color:var(--ink-deep);line-height:1.35}
.partner-card-tag{font-size:var(--text-sm);color:var(--muted);line-height:1.45}
.partner-ext{font-size:.78em;color:var(--accent);margin-left:5px;font-weight:700}
.partner-detail-grid{display:flex;flex-wrap:wrap;gap:10px}
.partner-detail-card{display:flex;flex-direction:column;gap:2px;flex:1 1 220px;background:var(--gray-50);border:none;border-radius:var(--radius);padding:14px 16px;text-decoration:none;color:inherit;transition:background .15s}
.partner-detail-card:hover{background:var(--accent-light);text-decoration:none}
.pd-name{font-size:1rem;font-weight:var(--fw-semibold);color:var(--accent-hover)}
.pd-tag{font-size:var(--text-sm);color:var(--muted);line-height:1.45}
.partner-note{font-size:var(--text-sm);margin:8px 0 0}
/* Detail */
.detail-title-inner{display:inline-flex;align-items:center;gap:10px}
.detail-title-trophy{flex-shrink:0;display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;color:#b8860b;background:#f7f3e8;border-radius:var(--radius)}
.detail-title-trophy .icon-svg{width:20px;height:20px}
.detail-official{margin-top:36px}
.detail-official .btn{padding:10px 18px;font-size:var(--text-sm)}
.page-detail{--detail-body:1rem;--detail-body-lh:1.85;--detail-h1:clamp(1.625rem,3vw,2rem);--detail-h2:1.25rem;--detail-h3:1.125rem;--detail-section-y:52px;--detail-block-gap:32px;max-width:none;width:100%;font-size:var(--detail-body);line-height:var(--detail-body-lh);color:var(--ink)}
.page-detail .crumbs{margin-bottom:28px}
.page-detail .detail-intro{padding:0;margin:0;border:none;background:transparent}
.page-detail .detail-intro::after{content:"";display:block;margin-top:24px}
.detail-intro-row{display:flex;gap:28px;align-items:stretch}
.detail-intro-main{flex:1 1 auto;min-width:0}
.detail-intro-media{flex:0 0 auto;width:280px;margin:0}
.detail-intro-media img{display:block;width:280px;height:100%;min-height:188px;object-fit:cover;border-radius:var(--radius);border:1px solid var(--gray-200);background:var(--gray-100)}
.detail-intro-media--affiliate{position:relative;align-self:flex-start;width:250px;overflow:visible;border-radius:var(--radius);min-height:0}
.detail-intro-media--affiliate .detail-intro-aff{position:relative;display:block;line-height:0}
.detail-intro-media--affiliate .detail-intro-aff-img{display:block;width:250px;height:auto;min-height:0;aspect-ratio:1/1;object-fit:contain;border:none;border-radius:var(--radius);background:transparent}
.detail-intro-media--affiliate .aff-pixel{position:absolute;left:0;top:0;width:1px!important;height:1px!important;min-height:0!important;opacity:0;pointer-events:none;border:none;border-radius:0}
.cert-cover{position:relative;overflow:hidden;width:280px;height:100%;min-height:188px;border-radius:var(--radius);color:#fff;box-sizing:border-box}
.cert-cover-deco{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.cert-cover-inner{position:absolute;inset:0;z-index:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;text-align:center;padding:16px}
.cert-cover-icon{display:flex;align-items:center;justify-content:center;width:48px;height:48px;border-radius:50%;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.28);margin-bottom:4px;flex-shrink:0}
.cert-cover-icon .icon-svg{width:26px;height:26px;stroke-width:1.6;color:#fff}
.cert-cover-name{font-weight:700;line-height:1.32;letter-spacing:.01em;text-shadow:0 1px 4px rgba(0,0,0,.32);display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;max-width:100%}
.cert-cover-label{font-size:11.5px;font-weight:600;color:rgba(255,255,255,.88);line-height:1.3;letter-spacing:.04em;text-shadow:0 1px 2px rgba(0,0,0,.22);margin-top:3px}
.detail-intro-pr{font-size:12px;color:var(--muted);line-height:1.4;margin-top:4px;text-align:right}
.detail-intro-credit{font-size:11px;color:var(--muted);line-height:1.4;margin-top:6px}
.detail-intro-credit a{color:var(--muted);text-decoration:underline}
@media(max-width:720px){.detail-intro-row{flex-direction:column;gap:16px}.detail-intro-media,.detail-intro-media img,.cert-cover{width:100%}.detail-intro-media img,.cert-cover{height:190px}.detail-intro-media--affiliate{width:min(250px,100%);height:auto;min-height:0;margin:0 auto}.detail-intro-media--affiliate .detail-intro-aff-img{width:100%;height:auto;aspect-ratio:1/1;object-fit:contain}}
.page-detail .detail-title{font-size:var(--detail-h1);font-weight:700;color:var(--ink-deep);line-height:1.28;margin:0 0 24px;letter-spacing:-.01em}
.page-detail .detail-audience{font-size:var(--detail-body);color:var(--ink);line-height:var(--detail-body-lh);margin:0}
.page-detail .detail-section{padding:var(--detail-section-y) 0 0;border:none}
.page-detail .detail-section--alt{margin:0;padding:var(--detail-section-y) 0 0;background:transparent}
.page-detail .detail-section-title{font-size:var(--detail-h2);font-weight:var(--fw-bold);color:var(--ink-deep);margin:0 0 28px;line-height:1.35;padding:0;border:none;letter-spacing:-.01em}
.page-detail .detail-footnote{font-size:var(--text-sm);color:var(--muted);margin:28px 0 0;line-height:1.75}
.page-detail .guide-body{display:flex;flex-direction:column;gap:0}
.page-detail .guide-block{padding:0 0 var(--detail-block-gap);border:none}
.page-detail .guide-block:last-child{padding-bottom:0}
.page-detail .guide-block+.guide-block{padding-top:var(--detail-block-gap)}
.page-detail .guide-h{font-size:var(--detail-h3);font-weight:var(--fw-bold);color:var(--ink-deep);margin:0 0 16px;line-height:1.45}
.page-detail .guide-block p{margin:0;line-height:var(--detail-body-lh);color:var(--ink)}
.page-detail .guide-steps{list-style:none;margin:6px 0 0;padding:0;display:flex;flex-direction:column;gap:16px;counter-reset:guide-step}
.page-detail .guide-steps li{position:relative;margin:0;padding:3px 0 3px 44px;background:none;border:none;border-radius:0;line-height:var(--detail-body-lh);color:var(--ink);counter-increment:guide-step}
.page-detail .guide-steps li::before{content:counter(guide-step);position:absolute;left:0;top:3px;width:30px;height:30px;display:flex;align-items:center;justify-content:center;background:var(--accent);color:#fff;font-size:var(--text-sm);font-weight:700;border-radius:50%;line-height:1}
.page-detail .faq-list{display:flex;flex-direction:column;gap:12px;margin-top:0;border:none;background:transparent}
.page-detail .faq-item{border:none;border-radius:var(--radius);margin:0;background:var(--gray-50)}
.page-detail .faq-item summary{cursor:pointer;padding:18px 48px 18px 20px;font-size:var(--detail-body);font-weight:var(--fw-semibold);color:var(--ink-deep);line-height:1.55;list-style:none;position:relative}
.page-detail .faq-item .faq-a{color:var(--ink);font-size:var(--detail-body);line-height:var(--detail-body-lh);padding:0 20px 18px}
.page-detail .detail-nav{margin:var(--detail-section-y) 0 0;padding:24px 0 8px;background:transparent;font-size:1rem;line-height:1.75}
.page-detail .detail-nav-block+.detail-nav-block{margin-top:56px}
.page-detail .detail-nav-head{font-size:var(--detail-h2);font-weight:var(--fw-bold);color:var(--ink-deep);margin:0 0 22px;line-height:1.35;padding:0;border:none}
.page-detail .detail-nav-subhead{font-size:1rem;font-weight:var(--fw-semibold);color:var(--ink-deep);margin:0 0 10px;line-height:1.45}
.page-detail .detail-nav-subhead-title{font-size:1rem;font-weight:var(--fw-bold);color:var(--ink-deep);margin:0 0 12px;line-height:1.45}
.page-detail .detail-nav-subhead+.detail-nav-subhead,.page-detail .detail-link-list+.detail-nav-subhead,.page-detail .detail-link-grid+.detail-nav-subhead,.page-detail .detail-compare-row+.detail-nav-subhead{margin-top:28px}
.page-detail .detail-link-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:10px}
.page-detail .detail-link-item{font-size:.9375rem;line-height:1.7;color:var(--ink)}
.page-detail .detail-link-grid{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 24px}
.page-detail .detail-link-grid a{display:block;font-size:.9375rem;font-weight:600;color:var(--accent);text-decoration:none;line-height:1.7;padding:2px 0}
.page-detail .detail-compare-row{font-size:.9375rem;color:var(--ink);line-height:1.7;margin:0;display:flex;flex-direction:column;gap:9px}
.page-detail .detail-link-desc{display:block;margin-top:1px;line-height:1.5}
.page-detail .spec-sections{gap:44px}
.page-detail .spec-section-title{font-size:var(--detail-h3);font-weight:var(--fw-bold);color:var(--ink-deep);margin:0 0 18px;line-height:1.45}
.page-detail .rm-track{gap:14px 24px;margin-top:0}
.page-detail .rm-step{padding:12px 16px;font-size:.9375rem;line-height:1.5;border-radius:var(--radius);box-shadow:none}
.page-detail .partner-detail-grid{margin-top:0}
.spec-section-title{font-size:var(--text-md);font-weight:var(--fw-bold);color:var(--ink-deep);margin:0 0 12px;line-height:1.4}
.page-detail .faq-item summary::-webkit-details-marker{display:none}
.page-detail .faq-item summary::after{content:"＋";position:absolute;right:20px;top:18px;color:var(--accent);font-weight:700}
.page-detail .faq-item[open] summary::after{content:"−"}
.page-detail .faq-item summary:hover{background:var(--gray-100)}
.page-detail .detail-link-item a{color:var(--accent);font-weight:600;text-decoration:none}
.page-detail .detail-link-item a:hover{text-decoration:underline;text-underline-offset:2px}
.page-detail .detail-link-grid a:hover{text-decoration:underline;text-underline-offset:2px}
.page-detail .detail-compare-row a{display:inline-flex;align-items:baseline;width:fit-content;max-width:100%;color:var(--accent);font-weight:600;text-decoration:none}
.page-detail .detail-compare-row a::before{content:"⇄";margin-right:7px;color:var(--muted);font-weight:400}
.page-detail .detail-compare-row a:hover{text-decoration:underline;text-underline-offset:2px}
.page-detail .detail-footnote,.page-detail .detail-nav-note{font-size:var(--text-sm);color:var(--muted)}
.detail-compare-label{color:var(--muted);font-weight:400}
.detail-nav-note{font-size:var(--text-sm);color:var(--muted);margin-top:16px;line-height:1.7}
@media(max-width:560px){.page-detail .detail-link-grid{grid-template-columns:1fr}}
.detail-facts{margin-bottom:18px}
.page-detail .detail-intro .detail-facts{margin:24px 0 0}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px}
.fact{background:var(--gray-50);border-radius:var(--radius);padding:9px 11px;border:none}
.fact .l{font-size:var(--text-sm);color:var(--muted)}
.fact .v{font-size:var(--text-md);font-weight:var(--fw-semibold);color:var(--ink-deep)}
.detail-actions{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:22px;align-items:center}
.detail-actions .official-cta{margin:0}
.detail-section-title{font-size:var(--text-lg);font-weight:var(--fw-bold);color:var(--ink-deep);margin:0 0 16px}
.detail-related{margin:32px 0 0}
.detail-related h3{font-size:var(--text-lg);font-weight:var(--fw-semibold);margin:.9em 0 .35em;color:var(--ink-deep)}
.detail-related h3:first-of-type{margin-top:.2em}
.detail-related ul{margin:.2em 0;padding-left:1.1em}
.detail-related .more-compare p{margin:.2em 0;line-height:1.55;color:var(--muted);font-size:var(--text-md)}
.detail-related .more-compare a{color:var(--accent);font-weight:600}
.detail-related .more-same ul{columns:2;column-gap:22px}
.detail-related .more-same li{break-inside:avoid;margin:2px 0}
@media(max-width:560px){.detail-related .more-same ul{columns:1}}
.detail-spec{margin-bottom:8px}
.spec-sections{display:flex;flex-direction:column;gap:36px;--spec-label-w:14.5rem}
.spec-section{margin:0}
.page-detail .spec-sections table.spec{table-layout:fixed;width:100%}
.page-detail .spec-sections table.spec col.spec-col-label{width:var(--spec-label-w)}
.page-detail .spec-sections table.spec col.spec-col-value{width:auto}
.page-detail .spec-sections table.spec th{width:var(--spec-label-w);box-sizing:border-box}
.page-detail .spec-sections table.spec td{box-sizing:border-box;width:auto}
@media(max-width:600px){.page-detail .spec-sections table.spec,.page-detail .spec-sections table.spec th,.page-detail .spec-sections table.spec td{width:auto;display:block}}
.page-detail .spec-wrap,.page-detail table.spec{border-radius:0}
.detail-source{margin-top:32px;padding:0;font-size:var(--text-sm);color:var(--muted);line-height:1.65}
.detail-source p{margin:0 0 5px}.detail-source .k{font-weight:600;color:var(--muted)}
.detail-source a{color:var(--ink);text-decoration:underline;text-underline-offset:2px}
.detail-source-note{margin-top:8px;color:var(--muted);font-size:var(--text-sm)}
.detail-points{margin:0 0 22px}
.point-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}
.point-list li{position:relative;padding:4px 0 4px 26px;background:none;border:none;border-radius:var(--radius);font-size:var(--text-md);color:var(--ink);line-height:1.55}
.point-list li::before{content:"✓";position:absolute;left:2px;top:4px;color:var(--accent);font-weight:700}
.detail-faq{margin:0 0 22px}
.faq-item{border:none;border-radius:var(--radius);margin-bottom:8px;background:var(--gray-50);overflow:hidden}
.faq-item summary{cursor:pointer;padding:12px 14px;font-weight:600;color:var(--ink-deep);font-size:var(--text-md);list-style:none;position:relative;padding-right:36px}
.faq-item summary::-webkit-details-marker{display:none}
.faq-item summary::after{content:"＋";position:absolute;right:14px;top:12px;color:var(--accent);font-weight:700}
.faq-item[open] summary::after{content:"−"}
.faq-item summary:hover{background:var(--gray-100)}
.faq-a{padding:0 14px 13px;color:var(--ink);line-height:1.7;font-size:var(--text-md)}
.btn-sm{padding:7px 14px;font-size:var(--text-sm)}
/* 一覧の行＋比較ボタン */
.results li{display:flex;gap:12px;align-items:center}
.results li.empty-state{display:block;text-align:center;color:var(--muted);background:var(--gray-50);border:1px dashed var(--gray-300);padding:22px 16px;line-height:1.75}
.result-main{flex:1;min-width:0}
.result-label{display:inline-block;font-size:var(--text-sm);font-weight:600;color:var(--muted);background:var(--gray-100);border:1px solid var(--gray-300);border-radius:var(--radius);padding:1px 6px;margin-left:6px;vertical-align:middle}
.cmp-add-btn{flex-shrink:0;min-width:78px;padding:8px 10px;font-size:var(--text-sm);font-weight:600;line-height:1.2;border:1px solid var(--accent);border-radius:var(--radius);background:var(--white);color:var(--accent);cursor:pointer;font-family:inherit;text-align:center;transition:border-color .15s,background .15s,color .15s}
.cmp-add-btn:hover{background:var(--gray-50)}
.cmp-add-btn.is-active{background:var(--accent);border-color:var(--accent);color:#fff}
.occ-toc{display:flex;flex-wrap:wrap;gap:6px 8px;margin:18px 0 6px}
.occ-toc a{display:inline-flex;align-items:center;gap:6px;padding:7px 10px;background:var(--zebra);color:var(--ink);font-size:.875rem;border-radius:var(--radius);text-decoration:none}
.occ-toc a:hover{background:var(--accent-light);text-decoration:none}
.occ-toc .muted{font-size:.75rem}
.occ-grp-n{margin-left:10px;font-size:.8125rem;font-weight:400;color:var(--muted)}
.occ-more{margin:4px 0 8px}
.occ-more>summary{cursor:pointer;list-style:none;display:inline-block;padding:10px 8px;color:var(--accent);font-weight:600;font-size:.9375rem}
.occ-more>summary::-webkit-details-marker{display:none}
.occ-more>summary::after{content:" ＋"}
.occ-more[open]>summary::after{content:" －"}
.cal-js .cal-month{display:none}
.cal-js .cal-month.is-on{display:block}
.cal-nav a.is-on{background:var(--accent);border-color:var(--accent);color:#fff}
.cal-back{display:flex;flex-wrap:wrap;gap:8px 20px;margin-top:14px}
.cal-back a{display:inline-block;padding:8px 0}
.cal-js .cal-back a[href="#top"]{display:none}
.detail-cmp{display:flex;align-items:center;gap:12px;margin:16px 0 0;flex-wrap:wrap}
.detail-cmp .cmp-add-btn{min-height:40px;padding:8px 16px}
.detail-cmp-note{font-size:.8125rem;color:var(--muted)}
/* 比較リスト表示中は、下部の対策サイトバナーを隠して重ならないようにする */
body.cmp-open .cta-bar{display:none}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
/* 比較ページの結論カード */
.cmp-verdict{margin:2px 0 18px}
/* 小さな文字リンク（パンくず・資格情報の中のリンク）を指で押しやすく。見た目は変えず、押せる範囲だけ広げる */
.crumbs a{padding:8px 0}
.spec-list a,.page-detail table.spec td a:not(.tag-chip){padding:4px 0}
.is-compare-page #cmpbar{display:none!important}
.is-compare-page body.cmp-open{padding-bottom:0}
.cmp-picker{margin:24px 0 8px}
.cmp-pick-note{margin:0 0 12px}
.cmp-picked{list-style:none;display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px;padding:0}
.cmp-picked li{display:inline-flex;align-items:center;gap:2px;border:1px solid var(--gray-300);border-radius:2px;padding:0 0 0 10px;font-size:14px;min-height:40px;background:#fff}
.cmp-picked button{min-width:40px;min-height:40px;border:0;background:none;font-size:18px;cursor:pointer;color:inherit}
.cmp-pick-box{position:relative;max-width:560px}
.cmp-pick-q{width:100%;box-sizing:border-box;min-height:44px;font-size:16px;padding:8px 12px;border:1px solid var(--gray-300);border-radius:2px}
.cmp-pick-list{display:flex;flex-direction:column;border:1px solid var(--gray-300);border-top:0;background:#fff}
.cmp-pick-list[hidden]{display:none}
.cmp-pick-list .cmp-pick-add{text-align:left;border:0;border-bottom:1px solid var(--gray-200);border-radius:0;min-height:44px}
.cmp-pick-none{margin:0;padding:10px 12px}
.cmp-pick-pop-lbl{margin:16px 0 8px;font-size:14px;font-weight:600}
.cmp-pick-pop{display:flex;flex-wrap:wrap;gap:8px}
.cmp-pick-add{min-height:40px;padding:6px 12px;font-size:14px;border:1px solid var(--gray-300);border-radius:2px;background:#fff;color:inherit;cursor:pointer;font-family:inherit}
.cmp-pick-add:hover,.cmp-pick-add:focus-visible{background:#f1f3f4}
.cmp-verdict-title{font-size:var(--text-sm);font-weight:600;color:var(--ink-deep);margin:0 0 10px}
.cmp-verdict-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
.cmp-verdict-card{border:1px solid var(--gray-200);border-radius:var(--radius);padding:12px 14px;background:var(--white)}
.cmp-verdict-card .pick{font-size:var(--text-sm);font-weight:700;color:var(--accent-hover);margin-bottom:4px}
.cmp-verdict-card .pickname{font-size:1rem;font-weight:var(--fw-semibold);color:var(--ink-deep);line-height:1.4}
.cmp-verdict-card .pickname a{color:var(--ink-deep);text-decoration:underline;text-underline-offset:2px}
.cmp-verdict-card .why{font-size:var(--text-sm);color:var(--muted);margin-top:3px;line-height:1.5}
/* Detail page typography（表・タグ等の詳細調整） */
.page-detail{color:var(--ink);font-weight:var(--fw-regular)}
.page-detail .crumbs{font-size:var(--text-sm);color:var(--muted);line-height:1.6}
.page-detail .crumbs a{color:var(--ink)}
.page-detail .note-muted,.page-detail .muted{font-size:inherit;color:var(--muted);font-weight:400}
.page-detail .roadmap{margin:0}
.page-detail .rm-step{border-radius:var(--radius);box-shadow:none;border:1px solid var(--gray-200)}
.page-detail .rm-cur{box-shadow:none}
.page-detail .fact .l{font-size:var(--text-sm);color:var(--muted)}
.page-detail .fact .v{font-size:var(--detail-body);font-weight:600;color:var(--ink)}
.page-detail table.spec{font-size:1rem;color:var(--ink);line-height:1.65}
.page-detail table.spec th,.page-detail table.spec td{padding:13px 18px}
table.spec tr:nth-child(odd) th,table.spec tr:nth-child(odd) td{background:var(--zebra)}
.page-detail table.spec th{background:transparent;color:var(--muted);font-weight:var(--fw-regular);font-size:1rem}
.page-detail table.spec th .spec-th-inner{display:inline-flex;align-items:center;gap:7px}
.page-detail table.spec th .spec-th-icon{flex-shrink:0;display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;color:var(--ink);opacity:.55}
.page-detail table.spec th .spec-th-icon .icon-svg{width:15px;height:15px}
.page-detail table.spec th .spec-th-text{font-weight:inherit;line-height:inherit}
.page-detail table.spec td{color:var(--ink);font-size:1rem;font-weight:var(--fw-regular);vertical-align:middle;line-height:1.65}
.page-detail table.spec tr.spec-row{cursor:pointer;transition:background-color .12s ease}
.page-detail table.spec tr.spec-row:hover th,.page-detail table.spec tr.spec-row:hover td{background:var(--table-hover-bg)}
.page-detail table.spec tr.spec-row.is-active th,.page-detail table.spec tr.spec-row.is-active td{background:var(--accent-light)}
.page-detail table.spec tr.spec-row:focus-visible{outline:2px solid var(--accent-ring);outline-offset:-2px}
.page-detail table.spec .badge{font-size:var(--text-sm);font-weight:600;vertical-align:middle}
.page-detail table.spec .diff-badge{vertical-align:middle}
.page-detail table.spec .tag-chip,.page-detail table.spec .tag-ind{font-size:inherit;font-weight:var(--fw-regular);color:var(--ink);background:var(--gray-100);border-color:var(--table-border)}
.page-detail table.spec a.tag-chip:hover{background:var(--table-hover-bg);border-color:var(--table-border);color:var(--ink)}
.page-detail table.spec .spec-list{list-style:disc;margin:.15em 0 .3em;padding-left:1.25em;font-size:inherit}
.page-detail table.spec .spec-list li{margin:2px 0;line-height:inherit;font-size:inherit;color:var(--ink)}
.page-detail table.spec .materials{margin:.15em 0 .25em;font-size:inherit}
.page-detail table.spec .materials li{display:block;background:none;border:none;border-radius:0;padding:2px 0;margin:0 0 4px;line-height:inherit;font-size:inherit;font-weight:var(--fw-regular);color:var(--ink)}
.page-detail table.spec .materials a{color:var(--accent);font-weight:var(--fw-semibold);font-size:inherit;text-decoration:underline;text-underline-offset:2px}
.page-detail table.spec .spec-list a,.page-detail table.spec .jobtag a{color:var(--ink);font-weight:var(--fw-regular);font-size:inherit;text-decoration:underline;text-underline-offset:2px}
.page-detail table.spec .materials a:hover{color:var(--accent-hover);opacity:1}
.page-detail table.spec .spec-list a:hover,.page-detail table.spec .jobtag a:hover{color:var(--ink);opacity:.85}
.page-detail table.spec .mat-kind{display:inline;background:none;border:none;padding:0;margin:0;font-weight:var(--fw-regular);font-size:inherit;color:var(--ink)}
.page-detail table.spec a{font-weight:var(--fw-regular);color:var(--ink)}
.page-detail table.spec .mat-kind::after{content:"："}
.page-detail table.spec .muted,.page-detail table.spec .note-muted{font-size:inherit;font-weight:var(--fw-regular);color:var(--muted)}
.page-detail table.spec .materials .muted,.page-detail table.spec .materials .note-muted{font-size:inherit;font-weight:var(--fw-regular);color:var(--muted)}
.page-detail table.spec .mat-foot,.page-detail table.spec .careers-src,.page-detail table.spec .jobtag,.page-detail table.spec .detail-source-note{margin-top:6px;font-size:inherit;font-weight:var(--fw-regular);color:var(--muted);line-height:inherit}
.page-detail table.spec .ad-disclosure{margin:0 0 6px;padding:0;font-size:inherit;font-weight:var(--fw-regular);color:var(--muted);line-height:inherit;background:none;border:none}
.page-detail .tag-chip{font-size:var(--text-sm);background:var(--gray-50);color:var(--ink);border-color:var(--gray-200)}
.page-detail .tag-ind{background:var(--gray-50);color:var(--ink);border-color:var(--gray-200)}
.page-detail a.tag-chip:hover{background:var(--gray-100);border-color:var(--gray-300)}
.page-detail .point-list li{font-size:var(--text-md);color:var(--ink)}
.page-detail .point-list li::before{color:var(--muted)}
.page-detail .detail-link-desc,.page-detail .detail-nav-note,.page-detail .detail-source-note{font-size:var(--text-sm);color:var(--muted)}
.page-detail .detail-source{font-size:var(--text-sm);color:var(--muted)}
.page-detail .careers-sec{margin-top:20px;padding-top:14px}
.page-detail .careers-sec h2{margin:.2em 0 .5em}
.page-detail .careers li,.page-detail .jobtag{font-size:var(--text-md);color:var(--ink)}
.page-detail table.spec .careers li,.page-detail table.spec .jobtag{font-size:inherit;color:var(--ink)}
.page-detail .careers-src,.page-detail .mat-foot{font-size:var(--text-sm);color:var(--muted)}
.page-detail .mat-kind{background:var(--gray-100);color:var(--muted);border-color:var(--gray-200);font-size:var(--text-sm)}
.page-detail .mat-body{font-size:var(--text-md)}
.page-detail .mat-note{font-size:var(--text-sm);color:var(--muted)}
.page-detail .ad-disclosure{font-size:var(--text-sm);color:var(--muted)}
.page-detail .pd-name{font-size:1rem;font-weight:var(--fw-semibold);color:var(--ink)}
.page-detail .pd-tag{font-size:var(--text-sm);color:var(--muted)}
.page-detail .detail-related .more-compare p{font-size:var(--text-sm);color:var(--muted)}
.page-detail .provenance{font-size:var(--text-sm);color:var(--muted)}
.page-detail .updated{font-size:var(--text-sm);color:var(--muted)}
/* ===== モバイル最適化（可読性・余白・タップ領域） ===== */
@media(max-width:600px){
  /* タイプスケールを引き締めて1画面の情報量を増やす（本文17→16px・見出し20→18px・行間も圧縮） */
  :root{--text-md:1rem;--text-lg:1.125rem;--text-table:0.875rem;--page-gutter:16px}
  body{line-height:1.6}
  h2,h3{line-height:1.35}
  /* ヒーロー：余白を圧縮 */
  .hero{padding:28px var(--page-gutter) 24px}
  .hero h1{margin-bottom:10px}
  .hero-sub{font-size:var(--text-md);line-height:1.6}
  .hero-search{margin-top:16px;max-width:min(680px,100%)}
  /* セクション間隔を圧縮 */
  .block-primary{margin-bottom:22px}.block-secondary{margin-bottom:20px}
  .recent-inset{margin-top:18px;padding-top:18px}
  .recent-inset .block-head{margin-bottom:10px}
  .block-head{margin-bottom:10px}
  /* コンテナ余白を圧縮 */
  .container{padding:16px var(--page-gutter) 28px}
  /* 人気の資格は2列の小さい表示に */
  .popular-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
  .pop-card{padding:10px 10px 9px}
  .pop-card-head{margin-bottom:6px;gap:0}
  .pop-card-trophy{display:none}
  .pop-card-name{font-size:.9375rem}
  .pop-card-facts{gap:3px;padding-top:2px}
  .pop-card-facts li{grid-template-columns:auto 1fr;gap:5px;font-size:.75rem}
  .pop-card-facts .k{white-space:nowrap}
  .pop-card-facts .diff-badge{font-size:.75rem;padding:1px 6px}
  /* 比較表は見出し列を細くして資格の列を広く */
  table.cmp{--cmp-label-w:5.5rem}
  .vs-table{--vs-label-w:5.5rem}
  table.cmp th,table.cmp td,.vs-table th,.vs-table td{padding:9px 8px}
  table.cmp tbody th,.vs-table tbody th{white-space:normal;font-size:.875rem}
  table.cmp thead th,.vs-table thead th{font-size:.9375rem}
  /* 資格詳細: 見出しと同じ資格名を繰り返す画像は省略 */
  .detail-intro-media:has(.cert-cover){display:none}
  /* 分野は2列で、分野名と件数だけ */
  .field-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:2px 8px}
  .field-card{padding:9px 4px;gap:8px;align-items:center}
  .field-card .icon{width:30px;height:30px}
  .field-card .icon-svg{width:17px;height:17px}
  .field-card-top{flex-direction:column;gap:0;margin:0}
  .field-card h3{font-size:.875rem}
  .field-count{padding:0;font-size:12px}
  .field-examples{display:none}
  /* よく比較される資格 */
  .compare-grid{gap:0}
  .compare-card{padding:9px 32px 9px 4px}
  .compare-tag{font-size:12px;margin-bottom:2px}
  .compare-names{font-size:.9375rem}
  /* 記事一覧は「続きを読む」を省いて詰める */
  .article-list{gap:0}
  .article-card{padding:10px 4px}
  .article-card-title{font-size:1rem}
  .article-card-more{display:none}
  .article-toc{gap:6px}
  /* 講座・教材カード */
  .mat-list{gap:8px}
  .mat-card{padding:11px 12px}
  .mat-cta{margin-top:8px;padding:7px 12px;font-size:.875rem}
  /* 比較リスト: 選んだ資格は横に並べて動かせるようにし、2行に収める */
  .cmpbar-inner{gap:6px 8px;padding:8px 12px}
  .cmpbar-lbl{display:none}
  .cmpbar-pills{flex:1 0 100%;flex-wrap:nowrap;overflow-x:auto;gap:6px;scrollbar-width:none}
  .cmpbar .pill{flex:0 0 auto;max-width:62vw;white-space:nowrap}
  .cmpbar .pill-n{min-width:0;overflow:hidden;text-overflow:ellipsis}
  .cmpbar .pill button{flex-shrink:0;padding:4px 2px 4px 6px}
  .cmpbar .btn{margin-left:0;flex:1 1 auto;text-align:center}
  /* 取得ロードマップ */
  .rm-track{gap:14px 0}
  .page-detail .rm-step{padding:8px 12px}
  /* 比較カードのタイトルが詰まらないように */
  .compare-names{font-size:1rem}
  /* 一覧・ランキングのタップ領域と余白 */
  .cl-link{padding:13px 14px}
  /* 詳細ページ（読みやすさ優先） */
  .container:has(.page-detail){padding-top:24px;padding-bottom:40px}
  .page-detail{--detail-content:100%;max-width:none;margin:0;--detail-body:1rem;--detail-body-lh:1.8;--detail-h1:1.375rem;--detail-h2:1.1875rem;--detail-h3:1.0625rem;--detail-section-y:36px;--detail-block-gap:24px}
  .page-detail .detail-intro::after{margin-top:28px}
  .page-detail .detail-section-title{margin-bottom:22px}
  .page-detail .faq-list{gap:6px}
  .page-detail .faq-item summary{padding:11px 38px 11px 12px;font-size:.9375rem;line-height:1.5}
  .page-detail .faq-item summary::after{right:12px;top:11px}
  .page-detail .faq-item .faq-a{padding:0 12px 12px;font-size:.9375rem}

  .page-detail .detail-nav{padding-top:32px;padding-bottom:4px}
  .page-detail table.spec th{padding:12px 14px 2px}.page-detail table.spec td{padding:2px 14px 12px;font-size:0.9375rem}
  .page-detail .point-list li{font-size:var(--detail-body)}
  /* リンクの並びは行の高さを確保して押しやすく */
  .feat-list li,.rel-links li,.careers li,.feature-nav li{margin:0;padding:5px 0}
  .page-detail .detail-link-grid{gap:0 16px}
  .page-detail .detail-link-grid a{padding:7px 0}
  .page-detail .detail-link-list{gap:4px}
  .page-detail .detail-link-item a,.page-detail .detail-compare-row a{padding:4px 0}
  .footer-links{gap:0 18px}
  .footer-links a{display:inline-block;padding:8px 0}
  .results li{position:relative;padding:11px 8px}
  .results li:not(:has(button,input,label))>a:first-child::after{content:"";position:absolute;inset:0}
  /* 資格一覧の表は、横に動かさず読めるよう1件ずつ縦に並べる */
  .all-certs-table-wrap{overflow:visible}
  .all-certs-table,.all-certs-table tbody{display:block;min-width:0!important;width:100%}
  .all-certs-table colgroup,.all-certs-table thead{display:none}
  .all-certs-table tbody tr.cert-row,.all-certs-table tbody tr{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 14px;padding:11px 8px;position:relative}
  .all-certs-table tbody td{display:block;padding:0;background:none!important;border:none;overflow:visible;font-size:.8125rem;color:var(--muted);text-align:left!important;white-space:normal}
  .all-certs-table tbody tr:nth-child(even){background:var(--zebra)}
  .all-certs-table tbody tr.cert-row:hover{background:var(--accent-light)}
  .all-certs-table tbody td.all-certs-name{flex:1 0 100%;min-width:0;max-width:none;font-size:1rem}
  .all-certs-table .all-certs-name-text{white-space:normal;overflow:visible;color:var(--accent)}
  .all-certs-table .all-certs-trophy{width:20px;height:20px}
  .all-certs-table--ranked tbody tr.cert-row{padding-left:44px}
  .all-certs-table tbody td.all-certs-rank{position:absolute;left:6px;top:11px;width:30px;font-size:1rem;color:var(--muted)}
  .all-certs-table tbody td.all-certs-rank--top{color:var(--accent)}
  .all-certs-cell--study::before{content:"学習時間 "}
  .all-certs-cell--pass::before{content:"合格率 "}
  .sal-cell::before{content:"想定年収 "}
  .all-certs-cell--study::before,.all-certs-cell--pass::before,.sal-cell::before{color:var(--muted);font-weight:400}
  .all-certs-cell--study,.all-certs-cell--pass,.sal-cell{color:var(--ink)!important;font-weight:600}
  .all-certs-cell--freq{flex:1 0 100%}
  .all-certs-table td.is-empty{display:none}
  .all-certs-table tbody td.empty-state{flex:1 0 100%;text-align:center!important}
  .hscroll-fade{display:none}
  /* 比較バーが内容に被らないよう余白を増やす */
  body.cmp-open{padding-bottom:96px}
}
/* 資格詳細: 参考・出典は開閉式 */
.page-detail details.spec-section--ref>summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:8px;min-height:44px;margin:0}
.page-detail details.spec-section--ref>summary::-webkit-details-marker{display:none}
.page-detail details.spec-section--ref>summary::after{content:"＋";font-weight:var(--fw-bold);color:var(--muted)}
.page-detail details.spec-section--ref[open]>summary::after{content:"－"}
.page-detail details.spec-section--ref[open]>summary{margin-bottom:12px}
/* 資格詳細: ページ内の目次 */
.detail-toc{display:flex;align-items:flex-start;gap:10px 14px;margin:24px 0 8px;padding:12px 14px;background:var(--gray-50);border-radius:var(--radius)}
.detail-toc-label{flex-shrink:0;font-size:var(--text-sm);font-weight:var(--fw-bold);color:var(--muted);line-height:36px}
.detail-toc ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:6px 8px}
.detail-toc a{display:inline-flex;align-items:center;min-height:36px;padding:0 12px;background:#fff;border:1px solid var(--gray-200);border-radius:var(--radius);color:var(--ink-deep);font-size:var(--text-sm);font-weight:var(--fw-semibold);text-decoration:none}
.detail-toc a:hover{border-color:var(--accent);color:var(--accent);text-decoration:none}
@media(max-width:600px){
  .detail-toc{flex-direction:column;gap:6px;padding:12px}
  .detail-toc-label{line-height:1.4}
  /* 資格情報: 項目名と値を横に並べて縦の長さを詰める */
  .page-detail .spec-sections table.spec tr{display:grid;grid-template-columns:7.5em minmax(0,1fr);align-items:baseline}
  .page-detail .spec-sections table.spec th{padding:11px 6px 11px 12px;font-size:.875rem;white-space:normal;line-height:1.45}
  .page-detail .spec-sections table.spec td{padding:11px 12px 11px 6px;font-size:.9375rem;line-height:1.6}
  .page-detail .spec-sections table.spec th .spec-th-icon{display:none}
  .page-detail .spec-sections table.spec tr.spec-row--long{display:block}
  .page-detail .spec-sections table.spec tr.spec-row--long th{padding:11px 12px 2px}
  .page-detail .spec-sections table.spec tr.spec-row--long td{padding:2px 12px 12px}
  .page-detail .spec-sections{gap:32px}
}

"""


def _article_table_html(tbl):
    """{headers:[...], rows:[[...],...]} → 比較表HTML。"""
    if not tbl or not tbl.get("rows"):
        return ""
    thead = ""
    if tbl.get("headers"):
        thead = ("<thead><tr>"
                 + "".join(f"<th>{esc(h)}</th>" for h in tbl["headers"])
                 + "</tr></thead>")
    trs = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in row) + "</tr>"
                  for row in tbl["rows"])
    return f'<div class="article-table-wrap"><table class="article-table">{thead}<tbody>{trs}</tbody></table></div>'


def _article_inline(text: str) -> str:
    """記事本文のインライン強調。まずHTMLエスケープした上で、
    **…** を太字（<strong>）、%%…%% を太字青文字（<strong class="em-accent">）に変換する。"""
    s = esc(text)
    s = re.sub(r"%%(.+?)%%", r'<strong class="em-accent">\1</strong>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return s


def _article_sections_html(a, base):
    out = []
    for i, s in enumerate(a.get("sections", []), 1):
        sid = f"sec-{i}"
        h = f'<h2 id="{sid}" class="detail-section-title">{esc(s.get("h2",""))}</h2>'
        ps = "".join(f"<p>{_article_inline(p)}</p>" for p in s.get("paras", []))
        tb = _article_table_html(s.get("table"))
        ul = ""
        if s.get("list"):
            ul = ('<ul class="point-list">'
                  + "".join(f"<li>{_article_inline(x)}</li>" for x in s["list"]) + "</ul>")
        cl = ""
        items = []
        for slug in s.get("cert_links", []):
            nm = NAME_BY_SLUG.get(slug)
            if nm:
                items.append(f'<li><a href="{base}c/{esc(slug)}.html">{esc(nm)}</a></li>')
        if items:
            cl = ('<ul class="results article-cert-links">' + "".join(items) + "</ul>")
        fi = ""
        if s.get("feature_inline"):
            href, txt = s["feature_inline"]
            fi = f'<p class="article-inline-link"><a href="{base}{esc(href)}">▶ {esc(txt)}</a></p>'
        out.append(f'<section class="article-section">{h}{ps}{tb}{ul}{cl}{fi}</section>')
    return "".join(out)


def _article_toc_html(a):
    """セクション見出しから目次を生成（4見出し以上で表示）。"""
    secs = a.get("sections", [])
    if len(secs) < 4:
        return ""
    lis = "".join(f'<li><a href="#sec-{i}">{esc(s.get("h2",""))}</a></li>'
                  for i, s in enumerate(secs, 1))
    return (f'<nav class="article-toc" aria-label="目次"><p class="article-toc-h">目次</p>'
            f'<ol>{lis}</ol></nav>')


def build_articles():
    """SEO記事（コラム）を個別ページ + 一覧ページとして生成する。
    返り値: (index_html, {slug: html})。記事は関連する資格詳細・特集へ送客する。"""
    if not ARTICLES:
        return "", {}
    base = "../"
    pages = {}
    for a in ARTICLES:
        slug = a["slug"]
        canon = f"{BASE_URL}/articles/{slug}.html"
        sections_html = _article_sections_html(a, base)
        # 関連リンク（特集・ハブ）
        feat = a.get("feature_links", [])
        rel_html = ""
        if feat:
            lis = "".join(f'<li><a href="{base}{esc(h)}">{esc(t)}</a></li>' for h, t in feat)
            rel_html = (f'<nav class="rel-links article-related"><h2 class="detail-section-title">'
                        f'関連する特集・一覧</h2><ul>{lis}</ul></nav>')
        # FAQ
        faq = a.get("faq", [])
        faq_html = ""
        faq_ld = None
        if faq:
            qa = "".join(
                f'<details class="faq-item"><summary>{esc(q)}</summary>'
                f'<div class="faq-a">{esc(ans)}</div></details>' for q, ans in faq)
            faq_html = (f'<section class="article-section detail-section--faq">'
                        f'<h2 class="detail-section-title">よくある質問</h2>{qa}</section>')
            faq_ld = {"@context": "https://schema.org", "@type": "FAQPage",
                      "mainEntity": [{"@type": "Question", "name": q,
                                      "acceptedAnswer": {"@type": "Answer", "text": ans}}
                                     for q, ans in faq]}
        updated = a.get("updated", a.get("date", ""))
        meta_line = ""
        if a.get("date"):
            meta_line = (f'<p class="article-meta"><span>公開: {esc(a["date"])}</span>'
                         + (f'<span>更新: {esc(updated)}</span>' if updated else "")
                         + f'<span class="article-cat">{esc(a.get("category",""))}</span></p>')
        # 結論先出し（検索意図に即答。スニペット獲得＆読み手の離脱防止）
        answer_html = ""
        if a.get("answer"):
            answer_html = (f'<div class="article-answer"><p class="article-answer-h">結論</p>'
                           f'<p>{esc(a["answer"])}</p></div>')
        toc_html = _article_toc_html(a)
        body = f"""<div class="page-article">
<nav class="crumbs" aria-label="パンくずリスト"><a href="{base}index.html">トップ</a> ›
<a href="{base}articles/index.html">記事・コラム</a> › {esc(a["h1"])}</nav>
<article>
<header class="article-head">
<h1>{esc(a["h1"])}</h1>
{meta_line}
<p class="lead">{esc(a.get("lead",""))}</p>
</header>
{answer_html}
{toc_html}
{sections_html}
{rel_html}
{faq_html}
<p class="article-foot-note">本記事は一般的な情報をまとめたものです。受験料・合格率・日程など個別の条件は各資格の公式サイト・詳細ページで必ずご確認ください。</p>
</article>
</div>"""
        blogposting = {
            "@context": "https://schema.org", "@type": "BlogPosting",
            "headline": a.get("title") or a["h1"],
            "description": a.get("description", ""),
            "datePublished": a.get("date", ""),
            "dateModified": updated or a.get("date", ""),
            "author": {"@type": "Organization", "name": SITE_NAME},
            "publisher": {"@type": "Organization", "name": SITE_NAME,
                          "logo": {"@type": "ImageObject",
                                   "url": BASE_URL + "/assets/favicon.svg"}},
            "mainEntityOfPage": {"@type": "WebPage", "@id": canon},
            "image": BASE_URL + "/assets/og.png",
        }
        breadcrumb = {
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE_URL + "/"},
                {"@type": "ListItem", "position": 2, "name": "記事・コラム",
                 "item": BASE_URL + "/articles/index.html"},
                {"@type": "ListItem", "position": 3, "name": a["h1"]},
            ]}
        ld = [blogposting, breadcrumb] + ([faq_ld] if faq_ld else [])
        pages[slug] = page_shell(f'{a.get("title") or a["h1"]}｜{SITE_NAME}', body,
                                 depth=1, noindex=False, desc=a.get("description", ""),
                                 path=f"articles/{slug}.html", jsonld=ld)
    # 一覧ページ: 109本をフラットに並べると一覧しにくいため、カテゴリ別の
    # セクション（初出順を保持）に分割し、上部にカテゴリ目次を置いて回遊しやすくする。
    groups = {}
    for a in ARTICLES:
        groups.setdefault(a.get("category") or "その他", []).append(a)
    grouped = list(groups.items())

    def _article_card(a):
        return (
            f'<article class="article-card">'
            f'<h3 class="article-card-title">'
            f'<a href="{base}articles/{esc(a["slug"])}.html">{esc(a["h1"])}</a></h3>'
            f'<p class="article-card-desc">{esc(a.get("description",""))}</p>'
            f'<span class="article-card-more" aria-hidden="true">続きを読む →</span>'
            f'</article>')

    toc = "".join(
        f'<a class="article-toc-link" href="#g{i}">{esc(cat)}'
        f'<span class="article-toc-count">{len(items)}</span></a>'
        for i, (cat, items) in enumerate(grouped, 1))

    sections = "".join(
        f'<section class="article-group" id="g{i}">'
        f'<h2 class="article-group-title">{esc(cat)}'
        f'<span class="article-group-count">{len(items)}記事</span></h2>'
        f'<div class="article-list">'
        + "".join(_article_card(a) for a in items)
        + '</div></section>'
        for i, (cat, items) in enumerate(grouped, 1))

    idx_body = f"""<div class="page-article">
<nav class="crumbs" aria-label="パンくずリスト"><a href="{base}index.html">トップ</a> › 記事・コラム</nav>
<h1>記事・コラム</h1>
<p class="lead">資格選び・勉強法・転職に役立つ情報をまとめた記事一覧です。気になるテーマから、関連する資格や特集ページもあわせてご覧ください。</p>
<nav class="article-toc" aria-label="記事カテゴリ">{toc}</nav>
{sections}
</div>"""
    ordered = [a for _, items in grouped for a in items]
    idx_ld = [
        {"@context": "https://schema.org", "@type": "BreadcrumbList",
         "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": "トップ", "item": BASE_URL + "/"},
             {"@type": "ListItem", "position": 2, "name": "記事・コラム"}]},
        {"@context": "https://schema.org", "@type": "ItemList",
         "name": "記事・コラム", "numberOfItems": len(ordered),
         "itemListElement": [
             {"@type": "ListItem", "position": i, "name": a["h1"],
              "url": f'{BASE_URL}/articles/{a["slug"]}.html'}
             for i, a in enumerate(ordered, 1)]},
    ]
    index_html = page_shell(f"記事・コラム｜{SITE_NAME}", idx_body, depth=1, noindex=False,
                            desc="資格選び・勉強法・転職に役立つ記事一覧。目的別の資格ガイドや国家資格・民間資格の違い、働きながらの勉強法などを掲載。",
                            path="articles/index.html", jsonld=idx_ld)
    return index_html, pages


def main() -> int:
    global ASSET_V, SITE_TAGLINE
    rows = load_rows()
    indexable = [r for r in rows
                 if r["is_bucket"] == "0" and r["is_duplicate"] == "0"
                 and r["scope"] == "domestic"]
    # 掲載数を百の位で切り捨てて「1,000以上」のように書く（掲載数が減っても事実と食い違わない）
    if len(indexable) >= 100:
        SITE_TAGLINE = f"{len(indexable) // 100 * 100:,}以上の資格を掲載"

    # 同分野の関連資格を静的生成するための索引（787KB JSONのfetchを詳細ページから排除）
    CERTS_BY_CATEGORY.clear()
    for r in sorted(indexable, key=lambda x: (x["major_category"], x["category"], x["name"])):
        CERTS_BY_CATEGORY.setdefault(r["category"], []).append((r["slug"], r["name"]))

    # 詳細→比較ページの相互リンク用グローバルを設定
    NAME_BY_SLUG.update({r["slug"]: r["name"] for r in rows})
    INDEXABLE_SLUGS.update(r["slug"] for r in indexable if is_indexable_detail(r))
    # 総合難易度ランキング（合格率・学習時間ベース）を算出
    build_difficulty_rank(indexable)

    ASSET_V = hashlib.sha256(
        (APP_CSS + SEARCH_JS + COMPARE_JS + COMPARE_BAR_JS + OCC_SEARCH_JS
         + COURSES_SEARCH_JS + LIST_FILTER_JS).encode()
    ).hexdigest()[:10]

    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "c").mkdir(parents=True)
    (SITE / "data").mkdir()
    (SITE / "assets").mkdir()

    # JSON（検索＋比較用。比較で使う事実値＋目的別検索のタグ等も含める）
    def _diff_label(r):
        d = difficulty(r)
        return d[0] if d else ""
    _pop_ranked = sorted((r for r in indexable if applicants_num(r) is not None),
                         key=lambda r: (-(applicants_num(r) or 0), r["name"]))
    popular_set = {r["slug"] for r in _pop_ranked[:80]}
    payload = [{
        "popular": (r["slug"] in popular_set),
        "slug": r["slug"], "name": r["name"],
        "display_name": _rel_name(r["slug"]),
        "major": r["major_category"],
        "category": r["category"], "type": r["type"],
        "authority": r["authority"], "official_url": r["official_url"],
        "eligibility": r["eligibility"], "exam_format": r["exam_format"],
        "fee": fmt_nums_in_text(r["fee"]), "pass_rate": pass_rate_display(r["pass_rate"]),
        "frequency": r["frequency"],
        "status": r.get("status", ""),
        "tags": cert_tags(r),
        "industries": industry_tags(r),
        "difficulty": _diff_label(r),
        "applicants": fmt_nums_in_text((EXAM.get(r["slug"], {}) or {}).get("applicants", "")),
        "study_hours": fmt_nums_in_text((STUDY.get(r["slug"], {}) or {}).get("study_hours", "")),
        "hensa": (DIFFICULTY_RANK.get(r["slug"], {}) or {}).get("hensa"),
        "salary_upper": (cert_salary(r["slug"]) or [None])[0],
        "aliases": ALIASES.get(r["slug"], []),
        "reading": READINGS.get(r["slug"], ""),
    } for r in indexable]
    payload.sort(key=lambda x: (x["major"], x["category"], x["name"]))
    (SITE / "data" / "certifications.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    (SITE / "assets" / "app.css").write_text(APP_CSS, encoding="utf-8")
    (SITE / "assets" / "search.js").write_text(SEARCH_JS, encoding="utf-8")
    (SITE / "assets" / "compare.js").write_text(COMPARE_JS, encoding="utf-8")
    (SITE / "assets" / "compare-bar.js").write_text(COMPARE_BAR_JS, encoding="utf-8")
    (SITE / "assets" / "courses-search.js").write_text(COURSES_SEARCH_JS, encoding="utf-8")
    (SITE / "assets" / "list-filter.js").write_text(LIST_FILTER_JS, encoding="utf-8")
    for name in ("favicon.svg", "favicon.ico", "favicon-16.png", "favicon-32.png", "apple-touch-icon.png"):
        src = BRAND / name
        if src.exists():
            shutil.copy2(src, SITE / "assets" / name)
    if (BRAND / "favicon.ico").exists():
        shutil.copy2(BRAND / "favicon.ico", SITE / "favicon.ico")
    (SITE / "index.html").write_text(build_index(indexable), encoding="utf-8")
    (SITE / "compare.html").write_text(build_compare(), encoding="utf-8")
    (SITE / "courses.html").write_text(build_courses_page(indexable), encoding="utf-8")
    (SITE / "toukei.html").write_text(build_stats_page(indexable, popular_set), encoding="utf-8")
    (SITE / "calendar.html").write_text(build_calendar_page(indexable), encoding="utf-8")

    # 総称ハブ（級・種目に分断された検定の集約）は詳細ページより先に生成して
    # SERIES_OF を確定させ、各詳細ページからハブへ逆リンクできるようにする。
    series_pages = build_series_pages(indexable)
    if series_pages:
        (SITE / "series").mkdir()
        for slug, htmlc in series_pages.items():
            (SITE / "series" / f"{slug}.html").write_text(htmlc, encoding="utf-8")

    for r in indexable:
        (SITE / "c" / f'{r["slug"]}.html').write_text(build_detail(r, popular_set), encoding="utf-8")

    # 集約: 分野別一覧
    (SITE / "bunya").mkdir()
    cat_pages = build_category_pages(indexable, popular_set)
    for slug, htmlc in cat_pages.items():
        (SITE / "bunya" / f"{slug}.html").write_text(htmlc, encoding="utf-8")

    # 特集
    (SITE / "feature").mkdir()
    feat_pages = build_feature_pages(indexable, popular_set)
    for slug, htmlc in feat_pages.items():
        (SITE / "feature" / f"{slug}.html").write_text(htmlc, encoding="utf-8")

    # SEO記事（コラム）
    article_index_html, article_pages = build_articles()
    if article_index_html:
        (SITE / "articles").mkdir()
        (SITE / "articles" / "index.html").write_text(article_index_html, encoding="utf-8")
        for slug, htmlc in article_pages.items():
            (SITE / "articles" / f"{slug}.html").write_text(htmlc, encoding="utf-8")

    # 比較（人気ペア）
    (SITE / "vs").mkdir()
    vs_pages = build_comparison_pages(indexable)
    for slug, htmlc in vs_pages.items():
        (SITE / "vs" / f"{slug}.html").write_text(htmlc, encoding="utf-8")

    # 職種DB（職種ページ＋「活かせる仕事」からの逆引きインデックス）
    occ_index_items = []
    if OCC:
        (SITE / "shoku").mkdir()
        occ_pages, occ_index_html, occ_index_items = build_occupation_pages(indexable)
        for oid, htmlc in occ_pages.items():
            (SITE / "shoku" / f"{oid}.html").write_text(htmlc, encoding="utf-8")
        (SITE / "shoku" / "index.html").write_text(occ_index_html, encoding="utf-8")
        # 職種の検索用JSON（全職種。索引ページのクライアント検索・分野フィルタで使用）
        occ_payload = sorted(
            ({"id": oid, "n": info["name"], "m": info["major_category"],
              "c": info["cert_count"]} for oid, info in OCC.items()),
            key=lambda x: (-x["c"], x["n"]))
        (SITE / "data" / "occupations.json").write_text(
            json.dumps(occ_payload, ensure_ascii=False), encoding="utf-8")
        (SITE / "assets" / "occ-search.js").write_text(OCC_SEARCH_JS, encoding="utf-8")

    # sitemap.xml（index対象 = トップ・比較・分野別・特集・インデックス対象の詳細のみ）
    # noindex のページは sitemap に入れない（インデックス衛生・整合性）。
    from datetime import date
    today = date.today().isoformat()
    # (path, lastmod, priority)
    entries = [("", today, "1.0"), ("compare.html", today, "0.7"),
               ("courses.html", today, "0.8"),
               ("toukei.html", today, "0.7"), ("calendar.html", today, "0.7"),
               ("about.html", today, "0.5"),
               ("privacy.html", today, "0.3"), ("contact.html", today, "0.3")]
    entries += [(f"bunya/{s}.html", today, "0.8") for s in cat_pages]
    entries += [(f"feature/{s}.html", today, "0.8") for s in feat_pages]
    entries += [(f"series/{s}.html", today, "0.8") for s in series_pages]
    if article_index_html:
        entries.append(("articles/index.html", today, "0.7"))
        entries += [(f'articles/{a["slug"]}.html',
                     (a.get("updated") or a.get("date") or today), "0.7")
                    for a in ARTICLES]
    entries += [(f"vs/{s}.html", today, "0.7") for s in vs_pages]
    if OCC:
        entries.append(("shoku/index.html", today, "0.7"))
        entries += [(f"shoku/{oid}.html", today, "0.6")
                    for oid, _, _, _ in occ_index_items]
    idx_details = [r for r in indexable if is_indexable_detail(r)]
    entries += [(f'c/{r["slug"]}.html',
                 (r.get("source_checked_at") or today), "0.6") for r in idx_details]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, lm, pr in entries:
        loc = esc(BASE_URL + "/" + u)
        sm.append(f"<url><loc>{loc}</loc><lastmod>{esc(lm)}</lastmod>"
                  f"<priority>{pr}</priority></url>")
    sm.append("</urlset>")
    (SITE / "sitemap.xml").write_text("\n".join(sm), encoding="utf-8")
    (SITE / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n", encoding="utf-8")

    # GitHub Pages 独自ドメイン（毎回 site/ を作り直すため、ビルドで必ず出力）
    if CUSTOM_DOMAIN:
        (SITE / "CNAME").write_text(CUSTOM_DOMAIN + "\n", encoding="utf-8")

    # サイトについて・編集方針（E-E-A-T: 出典・信頼性の明示）
    _n_total = len(indexable)
    _n_checked = sum(1 for r in indexable if (r.get("source_checked_at") or "").strip())
    about_body = f"""<nav class="crumbs" aria-label="パンくずリスト"><a href="index.html">トップ</a> › サイトについて</nav>
<h1>サイトについて・編集方針</h1>
<p class="lead">{esc(SITE_NAME)}は、日本国内の資格を「探せる・絞れる・比べられる」ことを目的に、
各資格の<strong>公式の一次情報</strong>に基づいて情報を整理・掲載する資格情報サイトです。
就職・転職・スキルアップに役立つ資格選びを支援します。</p>

<section class="detail-spec"><h2 class="detail-section-title">掲載範囲</h2>
<p>国内の資格 <strong>{_n_total}件</strong> を収録し、各資格について受験料・受験資格・試験形式・
合格率・実施頻度・実施団体・公式サイトを掲載しています。資格は国家・公的・民間・要確認に区分し、
区分の判定基準は編集方針として明文化しています。</p></section>

<section class="detail-spec"><h2 class="detail-section-title">編集方針・情報源</h2>
<ul class="point-list">
<li>掲載値は各資格の<strong>実施団体公式・所管省庁などの一次情報</strong>に基づいて整備しています。</li>
<li>各詳細ページに<strong>最終確認日</strong>と<strong>情報源</strong>を表示し、確認状況を追跡できるようにしています（確認済み {_n_checked}/{_n_total}件）。</li>
<li>一次情報で確認できない項目は推測で埋めず、「公式で確認」と表示しています。</li>
<li>資格名・区分は厚生労働省 ハローワーク「免許・資格コード一覧」を出発点に、各実施団体の公式情報で精査しています。</li>
<li>学習時間・難易度・総合スコアは編集部による<strong>目安</strong>であり、公式の数値ではありません。</li>
</ul></section>

<section class="detail-spec"><h2 class="detail-section-title">ご利用にあたっての注意</h2>
<p>掲載内容は参考情報です。受験料・合格率・制度・日程等は変更される場合があるため、出願前に各資格の公式情報で必ずご確認ください。各詳細ページに最終確認日と情報源を表示しています。本サイトの情報の利用により生じたいかなる損害についても責任を負いかねます。</p></section>

<section class="detail-spec"><h2 class="detail-section-title">運営者の資格対策サイト</h2>
<p>当サイトの運営者は、個別資格の学習・対策に特化した以下のサイトも制作・運営しています。
各資格の試験対策には、あわせてご活用ください。</p>
<div class="partner-grid">{partner_cards_html()}</div></section>

<aside class="detail-source"><p class="detail-source-note">
一覧データ出典: 厚生労働省 ハローワーク「免許・資格コード一覧」ほか、各資格の公式の一次情報。
関連: 厚生労働省 職業情報提供サイト（job tag）等。</p></aside>"""
    about_ld = {"@context": "https://schema.org", "@type": "AboutPage",
                "name": f"サイトについて・編集方針｜{SITE_NAME}",
                "url": BASE_URL + "/about.html",
                "publisher": {"@type": "Organization", "name": SITE_NAME,
                              "url": BASE_URL + "/"}}
    (SITE / "about.html").write_text(
        page_shell(f"サイトについて・編集方針｜{SITE_NAME}", about_body, depth=0,
                   noindex=False,
                   desc=f"{SITE_NAME}の編集方針・情報源・免責。各資格の公式の一次情報に基づき"
                        f"国内の資格{_n_total}件を整理。最終確認日と情報源を明示しています。",
                   path="about.html", jsonld=about_ld),
        encoding="utf-8")

    # プライバシーポリシー（Cookie・広告配信=Google AdSense の開示。AdSense必須要件）
    _mail = esc(CONTACT_EMAIL)
    privacy_body = f"""<nav class="crumbs" aria-label="パンくずリスト"><a href="index.html">トップ</a> › プライバシーポリシー</nav>
<h1>プライバシーポリシー</h1>
<p class="lead">{esc(SITE_NAME)}（{esc(BASE_URL)}、以下「当サイト」）における個人情報および
Cookie等の取り扱い方針です。</p>

<section class="detail-spec"><h2 class="detail-section-title">1. 個人情報の取得と利用</h2>
<p>当サイトは、原則として氏名・住所・電話番号などの個人を特定できる情報を取得しません。
お問い合わせをいただいた場合に限り、返信に必要な範囲でメールアドレス等をご提供いただくことがあります。
取得した情報はお問い合わせへの対応のみに利用し、ご本人の同意なく第三者へ開示・提供することはありません。</p></section>

<section class="detail-spec"><h2 class="detail-section-title">2. アクセス解析ツールについて</h2>
<p>当サイトでは、サービス向上のためGoogleアナリティクス（Google LLC提供）を利用しています。
Googleアナリティクスはトラフィックデータの収集にCookieを使用しますが、このデータは匿名で収集されており、
個人を特定するものではありません。ブラウザの設定からCookieを無効にすることで収集を拒否できます。
詳しくは<a href="https://policies.google.com/technologies/partner-sites" target="_blank" rel="noopener nofollow">「Googleのサービスを使用するサイトやアプリから収集した情報のGoogleによる使用」</a>をご確認ください。</p></section>

<section class="detail-spec"><h2 class="detail-section-title">3. 広告配信について（Google AdSense）</h2>
<p>当サイトでは、第三者配信の広告サービス「Google AdSense」を利用する場合があります。
Googleなどの第三者配信事業者は、ユーザーの興味に応じた広告を表示するためにCookieを使用することがあります。
Cookieを使用することで、当サイトや他サイトへの過去のアクセス情報に基づいて広告が配信されます。</p>
<p>ユーザーは、<a href="https://myadcenter.google.com/" target="_blank" rel="noopener nofollow">Googleの広告設定</a>で
パーソナライズ広告を無効にできます。また、<a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener nofollow">www.aboutads.info</a>（英語）にアクセスすれば、第三者配信事業者のCookieを無効にできます。</p>
<p>Googleによる広告Cookieの使用とデータの取り扱いの詳細は、
<a href="https://policies.google.com/technologies/ads" target="_blank" rel="noopener nofollow">「広告 – ポリシーと規約 – Google」</a>をご確認ください。</p></section>

<section class="detail-spec"><h2 class="detail-section-title">4. 免責事項</h2>
<p>当サイトの掲載内容の正確性には努めていますが、その完全性・正確性・有用性を保証するものではありません。
受験料・合格率・制度・日程等は変更される場合があるため、出願前に各資格の公式情報で必ずご確認ください。
掲載情報の利用により生じたいかなる損害についても責任を負いかねます。
詳しくは<a href="about.html">サイトについて・編集方針</a>をご覧ください。</p></section>

<section class="detail-spec"><h2 class="detail-section-title">5. プライバシーポリシーの変更</h2>
<p>当サイトは、法令の変更等に応じて本ポリシーの内容を予告なく変更することがあります。
変更後のプライバシーポリシーは、本ページに掲載した時点から効力を生じます。</p></section>

<section class="detail-spec"><h2 class="detail-section-title">6. お問い合わせ</h2>
<p>本ポリシーに関するお問い合わせは、<a href="contact.html">お問い合わせページ</a>よりご連絡ください。</p></section>

<p class="policy-date">制定日: {esc(POLICY_ESTABLISHED)}／最終改定日: {esc(POLICY_UPDATED)}</p>"""
    (SITE / "privacy.html").write_text(
        page_shell(f"プライバシーポリシー｜{SITE_NAME}", privacy_body, depth=0,
                   noindex=False,
                   desc=f"{SITE_NAME}における個人情報・Cookie・広告配信（Google AdSense）の"
                        f"取り扱い方針です。",
                   path="privacy.html"),
        encoding="utf-8")

    # お問い合わせ
    contact_body = f"""<nav class="crumbs" aria-label="パンくずリスト"><a href="index.html">トップ</a> › お問い合わせ</nav>
<h1>お問い合わせ</h1>
<p class="lead">掲載データの誤りのご指摘、掲載内容に関するご依頼、その他のお問い合わせは、
以下のメールアドレスまでご連絡ください。</p>

<section class="detail-spec"><h2 class="detail-section-title">連絡先</h2>
<p class="contact-mail"><a href="mailto:{_mail}">{_mail}</a></p>
<p>いただいたお問い合わせは内容を確認のうえ順次返信いたします。
返信までにお時間をいただく場合があります。</p></section>

<section class="detail-spec"><h2 class="detail-section-title">ご連絡の際のお願い</h2>
<ul class="point-list">
<li>データの誤りのご指摘は、対象の資格名・該当ページのURL・根拠となる公式情報のリンクを
添えていただけると確認がスムーズです。</li>
<li>いただいた個人情報は、お問い合わせへの返信以外の目的には利用しません
（<a href="privacy.html">プライバシーポリシー</a>）。</li>
</ul></section>

<p class="policy-date">最終改定日: {esc(POLICY_UPDATED)}</p>"""
    (SITE / "contact.html").write_text(
        page_shell(f"お問い合わせ｜{SITE_NAME}", contact_body, depth=0,
                   noindex=False,
                   desc=f"{SITE_NAME}へのお問い合わせ・データの誤りのご指摘はこちら。",
                   path="contact.html"),
        encoding="utf-8")

    # ads.txt（AdSense運営者ID設定時のみ出力）。未設定なら生成しない。
    if ADSENSE_PUB_ID:
        _pub = ADSENSE_PUB_ID if ADSENSE_PUB_ID.startswith("pub-") else f"pub-{ADSENSE_PUB_ID}"
        (SITE / "ads.txt").write_text(
            f"google.com, {_pub}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")

    # カスタム 404（GitHub Pages が未検出時に配信）
    _nf_pop = "".join(
        f'<li><a href="/c/{r["slug"]}.html">'
        f'{esc(re.sub(r"[（(].*?[）)]", "", r["name"]).strip() or r["name"])}</a></li>'
        for r in _pop_ranked[:8])
    nf_body = (
        '<h1>ページが見つかりません（404）</h1>'
        '<p class="lead">お探しのページは移動または削除された可能性があります。'
        '資格名で検索するか、人気の資格・分野からお探しください。</p>'
        '<form class="hero-search" action="/index.html" method="get" style="max-width:480px;margin:20px 0 8px">'
        '<span class="ico"><svg class="ico-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.75" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/>'
        '<path d="M15.5 15.5L21 21"/></svg></span>'
        '<input type="search" name="q" placeholder="資格名で検索（例: 簿記, 宅建）" aria-label="資格名で検索">'
        '</form>'
        '<section class="block block-secondary" style="margin-top:22px">'
        '<div class="block-head"><h2>人気の資格</h2></div>'
        f'<ul class="feat-list">{_nf_pop}</ul></section>'
        '<p><a href="/">▶ トップページへ</a>　・　<a href="/index.html#fields">分野から探す</a>'
        '　・　<a href="/shoku/index.html">職種から探す</a></p>')
    # 404 は存在しない任意の階層で配信されるため、相対パスをサイト直下基準に置き換える
    _nf_html = page_shell(f"404 ページが見つかりません｜{SITE_NAME}", nf_body, depth=0,
                          noindex=True, desc="ページが見つかりません。", path="404.html")
    _nf_html = re.sub(r"""(\b(?:href|src|action|data-base)=")(?![a-zA-Z][a-zA-Z0-9+.-]*:|/|#|')""",
                      r"\1/", _nf_html)
    (SITE / "404.html").write_text(_nf_html, encoding="utf-8")

    print(f"built site at {SITE.relative_to(ROOT)}")
    print(f"  index + {len(indexable)} detail pages")
    print(f"  sitemap urls: {len(entries)} (index対象詳細: {len(idx_details)})")
    print(f"  分野別一覧: {len(cat_pages)}  特集: {len(feat_pages)}")
    if OCC:
        print(f"  職種ページ: {len(OCC)}（うちindex対象 {len(occ_index_items)}）")
    print(f"  excluded: bucket/duplicate/overseas = {len(rows)-len(indexable)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
