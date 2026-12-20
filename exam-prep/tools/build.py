#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""試験別の対策サイトをビルドする（exam-prep/sites/<id>/ → exam-prep/dist/<id>/）。

仕組み（MH の build_grade.py と同じ「使い捨てステージ」方式）:
  1) engine/ を一時ディレクトリへ丸ごとコピー（エンジンのツールは ROOT=parents[1] 固定のため）
  2) sites/<id>/ の site-config.json・data/・grades.json・grades/・pages/ を上に重ねる
     - data/ に無い CSV はエンジンのスキーマ（ヘッダーのみ）が使われる＝空でもビルドできる
     - pages/ のファイルはサイトルートへ上書き配置（about.html 等を試験ごとに差し替えたいとき）
  3) EXAM_SKELETON=1 でエンジンの tools/build_site.py を実行（級が複数あれば副級も生成）
  4) 中身のない入口を隠す（prune_unavailable）：過去問・実践演習が0問、試験ガイド記事が0本、
     アクセス解析が未設定のときに、そのメニュー・案内文を出さない
  5) 試験ごとのページ文言の差し替え（apply_page_overrides）：sites/<id>/sections/ と page-overrides.json
  6) 公開前（prepSite.published=false）なら全ページ noindex・robots.txt で全拒否にする
     --as-published を付けると公開時と同じ出力を dist/<id>-published/ に作り、公開前検査を行う
     （止める理由があれば終了コード1。確認用で、これ自体は配信しない）
  7) 生成物 public_site/ を dist/<id>/ へ配置し、MH 固有語の混入を検査

使い方:
    python3 exam-prep/tools/build.py <site-id>        # 1サイト
    python3 exam-prep/tools/build.py --all            # sites/ 配下の全サイト（_ で始まるものは除く）
    python3 exam-prep/tools/build.py <id> --keep-stage
    python3 exam-prep/tools/build.py <id> --as-published   # 公開時の出力を確認する
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

PREP = Path(__file__).resolve().parents[1]
ENGINE = PREP / "engine"
SITES = PREP / "sites"
DIST = PREP / "dist"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_leaks import scan  # noqa: E402

NOINDEX_META = '<meta name="robots" content="noindex,nofollow">'


def load_config(site_dir: Path) -> dict:
    return json.loads((site_dir / "site-config.json").read_text(encoding="utf-8"))


def _default_grades(cfg: dict) -> dict:
    return {
        "_comment": "単一級サイト（build.py が自動生成）。級が複数ある試験は sites/<id>/grades.json を置く。",
        "grades": [{
            "id": "main",
            "label": cfg.get("examName", ""),
            "shortLabel": cfg.get("examGrade") or cfg.get("brandShortName") or "本試験",
            "examName": cfg.get("examName", ""),
            "root": ".",
            "basePath": "",
            "primary": True,
            "hasEssay": False,
            "published": True,
        }],
    }


def overlay(site_dir: Path, stage: Path) -> None:
    shutil.copy2(site_dir / "site-config.json", stage / "site-config.json")
    src_data = site_dir / "data"
    if src_data.is_dir():
        for p in src_data.rglob("*"):
            if p.is_file():
                dst = stage / "data" / p.relative_to(src_data)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)
    grades = site_dir / "grades.json"
    if grades.is_file():
        shutil.copy2(grades, stage / "grades.json")
    else:
        (stage / "grades.json").write_text(
            json.dumps(_default_grades(load_config(site_dir)), ensure_ascii=False, indent=2),
            encoding="utf-8")
    if (site_dir / "grades").is_dir():
        shutil.copytree(site_dir / "grades", stage / "grades", dirs_exist_ok=True)
        # 副級の data に無い CSV もエンジンのスキーマで補う
        for gdir in (stage / "grades").iterdir():
            if not gdir.is_dir():
                continue
            (gdir / "data").mkdir(exist_ok=True)
            for schema in (ENGINE / "data").glob("*"):
                if not (gdir / "data" / schema.name).exists():
                    shutil.copy2(schema, gdir / "data" / schema.name)
    if (site_dir / "pages").is_dir():
        shutil.copytree(site_dir / "pages", stage, dirs_exist_ok=True)
    # 「このサイトについて」の最終更新日（prepSite.aboutUpdated、未設定ならビルド日）
    about = stage / "about.html"
    if about.is_file():
        upd = (load_config(site_dir).get("prepSite") or {}).get("aboutUpdated") or date.today().isoformat()
        y, m, d = (int(x) for x in upd.split("-"))
        about.write_text(about.read_text(encoding="utf-8").replace(
            "__ABOUT_UPDATED__", f"{y}年{m}月{d}日"), encoding="utf-8")
    # トップの帯（例「2027年度試験対応」）。prepSite.topBadge が空なら帯ごと出さない。
    index = stage / "index.html"
    badge = (load_config(site_dir).get("prepSite") or {}).get("topBadge", "").strip()
    text = index.read_text(encoding="utf-8")
    if badge:
        text = text.replace("__TOP_BADGE__", html.escape(badge))
    else:
        text = re.sub(r'<p[^>]*><span class="exam-ready-tag"[^>]*>__TOP_BADGE__</span></p>\s*', "", text)
    index.write_text(text, encoding="utf-8")


_HIDE = ' style="display:none"'


def _hide_topnav(text: str, key: str) -> str:
    # トップの学習アプリの JS が getElementById で参照するため、要素は消さずに隠す
    return re.sub(rf'(<a class="topnav-link" id="tnav-{key}")(?![^>]*display:none)', rf"\1{_HIDE}", text)


def prune_unavailable(out: Path, cfg: dict) -> list[str]:
    """中身のないモード・ページへの入口を出力から外す。行ったことを文字列で返す。"""
    done: list[str] = []
    q_index = out / "q" / "index.html"
    has_past = q_index.is_file() and 'http-equiv="refresh"' not in q_index.read_text(encoding="utf-8")
    has_practice = (out / "q" / "practice" / "index.html").is_file()
    has_articles = any((out / "articles").glob("*/index.html"))
    has_ga = bool(str(cfg.get("ga4MeasurementId") or "").strip())
    for p in out.rglob("*.html"):
        t = p.read_text(encoding="utf-8")
        t2 = t
        if not has_past:
            t2 = _hide_topnav(t2, "past")
            t2 = re.sub(r"\s*<li><strong>過去問演習</strong>：[^<]*</li>", "", t2)
            t2 = t2.replace('<a href="q/index.html">過去問一覧</a> ・ ', "")
            t2 = re.sub(r'\s*<li><a href="(?:\.\./)*/?q/index\.html">過去問一覧[^\n]*?</li>', "", t2)
        if not has_practice:
            t2 = _hide_topnav(t2, "orig")
            t2 = re.sub(r"\s*<li><strong>実践演習</strong>：[^<]*</li>", "", t2)
            t2 = t2.replace('<a href="q/practice/index.html">実践演習一覧</a> ・ ', "")
        if not has_articles:
            t2 = t2.replace(' ・ <a href="articles/index.html">試験ガイド</a>', "")
            t2 = re.sub(r'\s*<li><a href="(?:\.\./)*/?articles/index\.html">試験ガイド[^\n]*?</li>', "", t2)
        if not has_ga and p.name == "privacy.html":
            t2 = re.sub(r"<p><strong>2\. アクセス解析（任意）</strong></p>\s*<p>.*?</p>",
                        "<p><strong>2. アクセス解析</strong></p>\n        <p>\n          現在、アクセス解析ツールは使用していません。"
                        "導入する場合は、あらかじめ本ページを改訂してお知らせします。\n        </p>", t2, flags=re.S)
        if t2 != t:
            p.write_text(t2, encoding="utf-8")
    if not has_past:
        done.append("過去問の入口を非表示")
    if not has_practice:
        done.append("実践演習の入口を非表示")
    if not has_articles:
        # 記事0本の一覧ページは中身がないため検索対象から外し、サイトマップからも除く
        hub = out / "articles" / "index.html"
        if hub.is_file():
            t = hub.read_text(encoding="utf-8")
            t = re.sub(r'<meta name="robots" content="[^"]*">', '<meta name="robots" content="noindex, follow">', t)
            hub.write_text(t, encoding="utf-8")
        sm = out / "sitemap.xml"
        if sm.is_file():
            t = sm.read_text(encoding="utf-8")
            sm.write_text(re.sub(r"\s*<url>\s*<loc>[^<]*/articles/index\.html</loc>.*?</url>", "", t, flags=re.S),
                          encoding="utf-8")
        done.append("試験ガイド（0本）を案内から外し noindex")
    if not has_ga:
        done.append("プライバシーのアクセス解析を「未使用」表記に")
    # 発行者の説明文（about.html の構造化データは雛形に直書き）を site-config の説明文に揃える
    org_desc = str(cfg.get("organizationDescription") or "").strip()
    if org_desc:
        default = (f"{cfg.get('examName', '')}の学習を支援する無料Webサイト「{cfg.get('brandName', '')}」の運営・編集主体。"
                   "過去問演習・一問一答・用語解説・試験ガイドを制作・公開しています。")
        hit = 0
        for p in out.rglob("*.html"):
            t = p.read_text(encoding="utf-8")
            if default in t:
                p.write_text(t.replace(default, org_desc), encoding="utf-8")
                hit += 1
        if hit:
            done.append(f"発行者の説明文を差し替え（{hit} ページ）")
    return done


def publish_blockers(out: Path, cfg: dict) -> tuple[list[str], list[str]]:
    """公開してよいかの検査。(止める理由, 注意) を返す。"""
    prep = cfg.get("prepSite") or {}
    stop: list[str] = []
    warn: list[str] = []
    if contact_disabled(cfg):
        warn.append("お問い合わせ先なし（contactUrl が空。リンク・連絡先の行・お問い合わせの節を外して公開）")
    elif "example.com" in str(cfg.get("contactUrl")):
        stop.append("お問い合わせ先（contactUrl）が仮の値（example.com）のままです。置かない場合は空にする")
    if not prep.get("contentReviewed"):
        stop.append("問題の確認・監修が済んでいません（prepSite.contentReviewed を true にするのは確認後）")
    if not prep.get("subdomain"):
        stop.append("配信先のドメイン（prepSite.subdomain）が未設定です")
    n_example = sum(1 for p in out.rglob("*.html") if "https://example.com/" in p.read_text(encoding="utf-8"))
    if n_example:
        stop.append(f"仮のURL（https://example.com/）が {n_example} ページに残っています")
    leaks = scan(out)
    if leaks:
        stop.append(f"複製元の固有語・未記入が {len(leaks)} 箇所あります")
    if not str(cfg.get("ga4MeasurementId") or "").strip():
        warn.append("アクセス解析（GA4）が未設定です（公開は可能。プライバシーは「未使用」表記）")
    if not (out / "CNAME").is_file():
        warn.append("CNAME がありません（GitHub Pages で独自ドメインを使う場合は必要）")
    return stop, warn


def _section_inner_re(section_id: str) -> re.Pattern:
    return re.compile(
        rf'(<section\b[^>]*aria-labelledby="{re.escape(section_id)}"[^>]*>)(.*?)(</section>)', re.S)


def _fill(text: str, cfg: dict) -> str:
    """差し替え文の {{brandName}} {{examName}} {{contactUrl}} {{domain}} を site-config の値にする。"""
    domain = (cfg.get("prepSite") or {}).get("subdomain") or ""
    for k, v in (("brandName", cfg.get("brandName", "")), ("examName", cfg.get("examName", "")),
                 ("contactUrl", cfg.get("contactUrl", "")), ("domain", domain)):
        text = text.replace("{{" + k + "}}", html.escape(str(v)))
    if "{{" in text:
        raise SystemExit(f"差し替え文に未知の置換記号があります: {text[text.index('{{'):][:40]}")
    return text


def apply_page_overrides(out: Path, site_dir: Path, cfg: dict) -> int:
    """試験ごとのページ文言を差し替える。見つからなければ止める（黙って古い文言を残さない）。

    - sites/<id>/sections/<ページ>/<見出しid>.html … そのページの
      <section aria-labelledby="見出しid"> の中身を丸ごと置き換える。
      ファイル名が main.html なら <main> の中身を置き換える（404.html など）。
    - 差し替え文の {{brandName}} {{examName}} {{contactUrl}} {{domain}} は site-config の値になる。
    - sites/<id>/page-overrides.json … {"replace": [{"file": "index.html", "find": "…", "replace": "…"}]}
      find は出力（site-config 適用後）の文字列。1回以上あることを必須とする。
    """
    n = 0
    sec_root = site_dir / "sections"
    if sec_root.is_dir():
        for frag in sorted(f for f in sec_root.rglob("*.html") if f.is_file()):
            page = frag.parent.relative_to(sec_root)
            target = out / page
            if not target.is_file():
                raise SystemExit(f"差し替え先がありません: {page}（{frag}）")
            body = _fill(frag.read_text(encoding="utf-8").strip("\n"), cfg)
            t = target.read_text(encoding="utf-8")
            if frag.stem == "main":
                pat = re.compile(r"(<main\b[^>]*>)(.*?)(</main>)", re.S)
            else:
                pat = _section_inner_re(frag.stem)
            if not pat.search(t):
                raise SystemExit(f"{page} に差し替え対象 {frag.stem} が見つかりません")
            t = pat.sub(lambda m: m.group(1) + "\n" + body + "\n" + m.group(3), t, count=1)
            target.write_text(t, encoding="utf-8")
            n += 1
    ov = site_dir / "page-overrides.json"
    if ov.is_file():
        for r in json.loads(ov.read_text(encoding="utf-8")).get("replace", []):
            target = out / r["file"]
            t = target.read_text(encoding="utf-8")
            if r["find"] not in t:
                raise SystemExit(f"{r['file']} に置換対象が見つかりません: {r['find'][:60]}")
            target.write_text(t.replace(r["find"], _fill(r["replace"], cfg)), encoding="utf-8")
            n += 1
    return n


def mark_unpublished(out: Path) -> int:
    n = 0
    for p in out.rglob("*.html"):
        t = p.read_text(encoding="utf-8")
        t2 = re.sub(r'<meta name="robots" content="[^"]*">\s*', "", t)
        t2 = t2.replace("<head>", "<head>\n" + NOINDEX_META, 1) if "<head>" in t2 else t2
        if t2 != t:
            p.write_text(t2, encoding="utf-8")
            n += 1
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    for junk in ("CNAME", "ads.txt"):
        if (out / junk).is_file():
            (out / junk).unlink()
    return n


# お問い合わせ先を置かない（contactUrl が空）サイト用。ビルド中だけ仮の住所を入れ、
# 出力からリンク・連絡先の行・お問い合わせの節を取り除く。1つでも残ればビルドを止める。
NO_CONTACT = "https://contact.invalid/"


def contact_disabled(cfg: dict) -> bool:
    return not str(cfg.get("contactUrl") or "").strip()


def strip_contact(out: Path) -> int:
    u = re.escape(NO_CONTACT)
    a = rf'<a href="{u}"[^>]*>[^<]*</a>'
    pats = [
        # このサイトについて: お問い合わせの節ごと
        (re.compile(rf'\n[ \t]*<section\b[^>]*aria-labelledby="sec-contact"[^>]*>(?:(?!</section>).)*?{u}.*?</section>[ \t]*\n', re.S), "\n"),
        # プライバシー: 「N. お問い合わせ」の見出しと本文
        (re.compile(rf'\n[ \t]*<p><strong>\d+\. お問い合わせ</strong></p>\s*<p>(?:(?!</p>).)*?{a}(?:(?!</p>).)*?</p>', re.S), ""),
        # 運営者の表の「連絡先」の行
        (re.compile(rf'\n[ \t]*<tr><th>連絡先</th><td>{a}</td></tr>'), ""),
        # フッターの「 ・ お問い合わせ」と、行単位のリンク
        (re.compile(rf' ・ {a}'), ""),
        (re.compile(rf'\n[ \t]*{a}(?=[ \t]*\n)'), ""),
        # 構造化データの contactPoint
        (re.compile(rf',\s*"contactPoint":\s*\{{[^{{}}]*"url":\s*"{u}"[^{{}}]*\}}'), ""),
        # ナビゲーション設定の「お問い合わせ」
        (re.compile(rf',\s*\{{\s*"label":\s*"お問い合わせ",\s*"href":\s*"{u}",\s*"key":\s*"contact"\s*\}}'), ""),
        (re.compile(rf'"contactUrl":\s*"{u}"'), '"contactUrl": ""'),
    ]
    changed = 0
    left = []
    for p in out.rglob("*"):
        if not p.is_file() or p.suffix not in (".html", ".js", ".json", ".xml", ".webmanifest", ".txt"):
            continue
        t = p.read_text(encoding="utf-8")
        if NO_CONTACT not in t:
            continue
        for rx, rep in pats:
            t = rx.sub(rep, t)
        p.write_text(t, encoding="utf-8")
        changed += 1
        if NO_CONTACT in t:
            i = t.index(NO_CONTACT)
            left.append(f"{p.relative_to(out)}: …{t[max(0, i - 80):i + 40]}…")
    if left:
        raise SystemExit("お問い合わせ先の取り除き漏れ（build.py の strip_contact に型を足す）:\n  " + "\n  ".join(left[:10]))
    return changed


def build(site_id: str, keep_stage: bool = False, as_published: bool = False) -> Path:
    site_dir = SITES / site_id
    if not (site_dir / "site-config.json").is_file():
        raise SystemExit(f"サイト設定がありません: {site_dir}/site-config.json")
    cfg = load_config(site_dir)
    prep = cfg.get("prepSite") or {}
    published = bool(prep.get("published", False)) or as_published

    stage_root = Path(tempfile.mkdtemp(prefix=f"prepbuild-{site_id}-"))
    stage = stage_root / "site"
    try:
        shutil.copytree(ENGINE, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        overlay(site_dir, stage)
        no_contact = contact_disabled(cfg)
        bcfg = {**cfg, "contactUrl": NO_CONTACT} if no_contact else cfg  # ビルド中だけ使う設定
        if no_contact:
            (stage / "site-config.json").write_text(
                json.dumps(bcfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        env = {**os.environ, "EXAM_SITE_ROOT": str(stage), "EXAM_SKELETON": "1",
               "PYTHONDONTWRITEBYTECODE": "1"}
        print(f"[{site_id}] build (stage: {stage})")
        subprocess.run([sys.executable, "tools/build_site.py"], cwd=stage, check=True, env=env)
        out_src = stage / "public_site"
        if not (out_src / "index.html").is_file():
            raise SystemExit(f"[{site_id}] public_site/index.html が生成されませんでした")
        for msg in prune_unavailable(out_src, cfg):
            print(f"[{site_id}] {msg}")
        n_ov = apply_page_overrides(out_src, site_dir, bcfg)
        if n_ov:
            print(f"[{site_id}] ページ文言の差し替え: {n_ov} 件")
        if no_contact:
            n_c = strip_contact(out_src)
            print(f"[{site_id}] お問い合わせ先なし: {n_c} ファイルからリンク等を除去")
        # 公開される site-config.json から運用メモ（prepSite）を外す（ページの表示には使わない）
        pub_cfg = out_src / "site-config.json"
        if pub_cfg.is_file():
            d = json.loads(pub_cfg.read_text(encoding="utf-8"))
            if d.pop("prepSite", None) is not None:
                pub_cfg.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if not published:
            n = mark_unpublished(out_src)
            print(f"[{site_id}] 公開前: {n} ページに noindex、robots.txt で全拒否、CNAME 除去")
        dst = DIST / (f"{site_id}-published" if as_published else site_id)
        if dst.exists():
            shutil.rmtree(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(out_src, dst)
    finally:
        if keep_stage:
            print(f"[{site_id}] stage を保持: {stage_root}")
        else:
            shutil.rmtree(stage_root, ignore_errors=True)

    leaks = scan(dst)
    if leaks:
        print(f"[{site_id}] 警告: 複製元の固有語・未記入が {len(leaks)} 箇所あります（先頭10件）")
        for path, word, ctx in leaks[:10]:
            print(f"   {path}: 「{word}」… {ctx}")
    else:
        print(f"[{site_id}] 固有語チェック: OK")
    if as_published:
        stop, warn = publish_blockers(dst, cfg)
        for m in stop:
            print(f"[{site_id}] 公開不可: {m}")
        for m in warn:
            print(f"[{site_id}] 注意: {m}")
        if not stop:
            print(f"[{site_id}] 公開前検査: 止める理由なし")
        build.blocked = bool(stop)  # type: ignore[attr-defined]
    files = sum(1 for _ in dst.rglob("*") if _.is_file())
    print(f"[{site_id}] -> {dst.relative_to(PREP.parent)}（{files} ファイル）")
    return dst


def main() -> int:
    ap = argparse.ArgumentParser(description="試験別の対策サイトをビルド")
    ap.add_argument("site", nargs="?", help="サイトID（exam-prep/sites/<id>）")
    ap.add_argument("--all", action="store_true", help="全サイトをビルド")
    ap.add_argument("--keep-stage", action="store_true")
    ap.add_argument("--as-published", action="store_true",
                    help="公開時と同じ出力（noindex なし・CNAME あり）を dist/<id>-published/ に作る。確認用で配信はしない")
    a = ap.parse_args()
    if a.all:
        ids = sorted(p.name for p in SITES.iterdir()
                     if p.is_dir() and not p.name.startswith("_") and (p / "site-config.json").is_file())
    elif a.site:
        ids = [a.site]
    else:
        ap.error("サイトIDか --all を指定してください")
    blocked = False
    for sid in ids:
        build(sid, keep_stage=a.keep_stage, as_published=a.as_published)
        blocked = blocked or bool(getattr(build, "blocked", False))
    return 1 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
