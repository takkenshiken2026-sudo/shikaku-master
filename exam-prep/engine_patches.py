#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取り込んだエンジン（exam-prep/engine/）に、資格マスター側の改修を当てる。

import_engine.py が取り込みの最後に自動で実行する。何度実行しても結果は同じ（冪等）。
エンジンを直接編集すると再取り込みで消えるため、改修は必ずここに書く。

各パッチは「置換前の文字列が見つからない」場合に警告を出す。
取り込み元（メンタルヘルスマスター）側の変更でパッチが当たらなくなったら、ここを直す。
"""

from __future__ import annotations

import re
from pathlib import Path

ENGINE = Path(__file__).resolve().parent / "engine"

_warnings: list[str] = []


def _sub(path: str, pattern: str, repl: str, *, regex: bool = False, count: int = 0,
         done_marker: str | None = None) -> None:
    p = ENGINE / path
    text = p.read_text(encoding="utf-8")
    if done_marker and done_marker in text:
        return
    if regex:
        new, n = re.subn(pattern, repl, text, count=count, flags=re.S)
    else:
        n = text.count(pattern)
        new = text.replace(pattern, repl) if n else text
    if n == 0 and not regex and repl and repl in text:
        return  # 適用済み
    if n == 0:
        _warnings.append(f"{path}: パッチ対象が見つかりません: {pattern[:60]}")
        return
    p.write_text(new, encoding="utf-8")


def main() -> int:
    # 1) 一問一答スタート画面の注意書き: MH の公式サイト・厚労省リンクを、
    #    各試験の site-config.json（externalLinks 先頭）由来のリンクへ。
    _sub(
        "index.html",
        r'<a href="https://www\.mental-health\.ne\.jp/about/"([^>]*)>試験のご紹介（公式）</a>'
        r'等の公式情報を、法令・通達の原文は<a href="https://www\.mhlw\.go\.jp/"[^>]*>厚生労働省</a>'
        r'等のウェブサイトをご確認ください。',
        r'<a href="https://example.com/"\1>試験実施団体（試験・登録の公式）</a>等の公式情報をご確認ください。',
        regex=True,
    )

    # 2) 応援メッセージ（学習のコツ）の MH 固有の一文を汎用化。
    _sub(
        "index.html",
        "安全配慮義務やストレスチェック制度など、法令や国の指針は正誤の決め手になりやすいですので、"
        "今日は法令・指針の問題を多めに触れ、得点の土台を一緒に太らせていきましょう。",
        "法令・制度・用語の定義など、正誤の決め手になる根拠は得点の土台になりやすいですので、"
        "今日は「なぜそうなるか」を言葉で説明できるかを確かめながら解いていきましょう。",
    )
    _sub("index.html", "法令と指針を味方にしましょう", "根拠を味方にしましょう")

    # 3) 404 と解答速報の画像生成JSも、設定値の差し込み対象にする。
    _sub(
        "tools/apply_site_config.py",
        '    ROOT / "site-analytics.js",\n]',
        '    ROOT / "site-analytics.js",\n'
        '    ROOT / "404.html",  # exam-prep: 404 も試験名・サイト名を差し込む\n'
        '    ROOT / "sokuhou-selfcheck.js",  # exam-prep: 速報画像の試験名・ドメイン\n]',
        done_marker="exam-prep: 404 も",
    )

    # 4) 404: MH の問題数（300問）と、試験日程ページ（MH専用・新サイトでは未生成）への案内を外す。
    _sub("404.html", "過去問一覧（Web無料・300問）", "過去問一覧（Web無料）")
    _sub(
        "404.html",
        r'\s*<li><a href="/articles/schedule/">試験日程と申込期間<span>[^<]*</span></a></li>',
        "",
        regex=True,
    )

    # 5) 「このサイトについて」の最終更新日は MH の日付なので、ビルド時に差し込む。
    _sub(
        "about.html",
        r"最終更新：\d{4}年\d{1,2}月\d{1,2}日",
        "最終更新：__ABOUT_UPDATED__",
        regex=True,
    )

    # 6) トップの「2027年版対応」帯は MH の版表記。ビルド時に prepSite.topBadge を差し込む（空なら帯ごと消す）。
    _sub(
        "index.html",
        r'(<span class="exam-ready-tag"[^>]*>)2027年版対応(</span>)',
        r"\1__TOP_BADGE__\2",
        regex=True,
    )

    # 7) トップの MH のお知らせ（2026年11月24日 リニューアル）は削除。
    #    お知らせは各試験の site-config.json の topNoticeLines で出す。
    _sub(
        "index.html",
        r'\s*<p class="site-notice-line"[^\n]*?（2026年11月24日）実践演習と一問一答の問題・解説をリニューアルしました。</p>',
        "",
        regex=True,
    )

    # 8) 過去問が0問の試験では、トップの「過去問」入口とヘッダーの「過去問」を隠し、番号を振り直す。
    #    （著作権の都合で過去問を載せられない試験が多いため）
    _sub(
        "index.html",
        """<div class="mode-card-v2" onclick="gotoPage('past-config')">""",
        """<div class="mode-card-v2" id="mode-past-card" onclick="gotoPage('past-config')">""",
        done_marker='id="mode-past-card"',
    )
    _sub(
        "index.html",
        "  if (origPurpose) {\n    origPurpose.textContent = practiceN > 0",
        "  // exam-prep: 過去問0問なら過去問の入口を隠し、モード番号を振り直す\n"
        "  (function () {\n"
        "    var hidePast = !(years > 0);\n"
        "    var card = document.getElementById('mode-past-card');\n"
        "    if (card) card.style.display = hidePast ? 'none' : '';\n"
        "    ['tnav-past', 'mnav-past'].forEach(function (id) {\n"
        "      var el = document.getElementById(id); if (el) el.style.display = hidePast ? 'none' : '';\n"
        "    });\n"
        "    if (card && card.parentNode) {\n"
        "      var n = 0;\n"
        "      card.parentNode.querySelectorAll('.mode-card-v2').forEach(function (c) {\n"
        "        if (c.style.display === 'none') return;\n"
        "        var num = c.querySelector('.mode-num-v2'); n += 1;\n"
        "        if (num) num.textContent = (n < 10 ? '0' : '') + n;\n"
        "      });\n"
        "    }\n"
        "  })();\n"
        "  if (origPurpose) {\n    origPurpose.textContent = practiceN > 0",
        done_marker="exam-prep: 過去問0問なら",
    )

    # 8b) 実践演習が0問の試験では、トップの「実践演習」入口とヘッダーの「実践演習」も隠す。
    _sub(
        "index.html",
        """<div class="mode-card-v2" onclick="gotoPage('orig')">""",
        """<div class="mode-card-v2" id="mode-orig-card" onclick="gotoPage('orig')">""",
        done_marker='id="mode-orig-card"',
    )
    _sub(
        "index.html",
        "    if (card) card.style.display = hidePast ? 'none' : '';\n",
        "    if (card) card.style.display = hidePast ? 'none' : '';\n"
        "    // exam-prep: 実践演習0問なら実践演習の入口も隠す\n"
        "    var hideOrig = !(practiceN > 0);\n"
        "    var origCard = document.getElementById('mode-orig-card');\n"
        "    if (origCard) origCard.style.display = hideOrig ? 'none' : '';\n"
        "    ['tnav-orig', 'mnav-orig'].forEach(function (id) {\n"
        "      var el = document.getElementById(id); if (el) el.style.display = hideOrig ? 'none' : '';\n"
        "    });\n",
        done_marker="exam-prep: 実践演習0問なら",
    )

    # 9) 弱点集中対策の番号を、表示中の入口の数から決める（隠した入口の分を詰める）。
    _sub(
        "index.html",
        "  const weakNum=(mtCard&&!mtCard.hidden)?'05':'04';",
        "  // exam-prep: 非表示の入口を除いて番号を詰める\n"
        "  const _weakN=[...modeList.querySelectorAll('.mode-card-v2')]"
        ".filter(c=>c.style.display!=='none'&&!c.hidden).length+1;\n"
        "  const weakNum=(_weakN<10?'0':'')+_weakN;",
        done_marker="exam-prep: 非表示の入口を除いて番号を詰める",
    )

    # 10) 問題一覧の分野ブロックの id。カタカナ・ひらがなを落としていたため、
    #     「ストラテジ系」「マネジメント系」がどれも group-系 になり id が重複していた。
    _sub(
        "tools/build_practice_ichimon_pages.py",
        r'    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", str(key)).strip("-")',
        r'    s = re.sub(r"[^0-9A-Za-z\u3040-\u30ff\u4e00-\u9fff]+", "-", str(key)).strip("-")'
        "  # exam-prep: かな対応",
        done_marker="exam-prep: かな対応",
    )

    # 11) スマホの問題一覧で、長い分野名（例「マネジメント系」）が列からはみ出して問題文に重なる。
    _sub(
        "site-pages.css",
        "  .q-index-page .q-year-table-cat {\n    font-size: 10px;\n    line-height: 1.35;\n"
        "    word-break: break-all;\n",
        "  .q-index-page .q-year-table-cat {\n    font-size: 10px;\n    line-height: 1.35;\n"
        "    word-break: break-all;\n    white-space: normal; /* exam-prep: 長い分野名を折り返す */\n",
        done_marker="exam-prep: 長い分野名を折り返す",
    )

    # 12) スマホの問題一覧で、2行に省略した問題文の3行目が下の余白にはみ出す（MH本番でも発生）。
    #     セル(td)に直接 line-clamp を掛けていたのが原因。内側の span に掛け直す。
    for tool in ("tools/build_past_question_pages.py", "tools/build_practice_ichimon_pages.py"):
        _sub(
            tool,
            '<td class="q-year-table-desc" data-label="問題文">{preview_cell}</td>',
            '<td class="q-year-table-desc" data-label="問題文">'
            '<span class="q-year-table-desc-clamp">{preview_cell}</span></td>',
            done_marker="q-year-table-desc-clamp",
        )
    _sub(
        "site-pages.css",
        "  .q-index-page .q-year-table-desc {\n    min-width: 0;\n    display: -webkit-box;\n"
        "    -webkit-line-clamp: 2;\n    -webkit-box-orient: vertical;\n    overflow: hidden;\n"
        "    line-height: 1.4;\n    word-break: break-word;\n  }\n",
        "  .q-index-page .q-year-table-desc {\n    min-width: 0;\n"
        "    line-height: 1.4;\n    word-break: break-word;\n  }\n"
        "  .q-index-page .q-year-table-desc-clamp { /* exam-prep: 3行目のはみ出し修正 */\n"
        "    display: -webkit-box;\n    -webkit-line-clamp: 2;\n    -webkit-box-orient: vertical;\n"
        "    overflow: hidden;\n  }\n",
        done_marker="exam-prep: 3行目のはみ出し修正",
    )

    # 13) 級が複数ある試験の「他の級」案内に MH の検定名が直書きされていた。
    _sub(
        "tools/course_nav.py",
        "メンタルヘルス・マネジメント検定の他の級（コース）も、同じ使い方で対策できます。",
        "同じ試験の他の級（コース）も、同じ使い方で対策できます。",
    )

    # 14) 整合性検査が「過去問一覧」という表示名と実践演習タブを決め打ちしていた。
    #     過去問が無い試験（一問一答だけ等）では表示名を変え、実践演習を持たないことがあるため、
    #     表示名は site-config の footer（key: "q"）から取り、実践演習タブは staticQuestionModes
    #     に practice があるときだけ求める。
    vsi = "tools/validate_site_integration.py"
    _sub(
        vsi,
        "@dataclass\nclass Issue:\n    message: str\n",
        "@dataclass\nclass Issue:\n    message: str\n\n\n"
        "def _q_list_label() -> str:\n"
        "    \"\"\"exam-prep: 問題一覧（q/index.html）のフッター表示名。既定は「過去問一覧」。\"\"\"\n"
        "    nav = load_config().get(\"navigation\") or {}\n"
        "    for item in (nav.get(\"footer\") or []) if isinstance(nav, dict) else []:\n"
        "        if isinstance(item, dict) and item.get(\"key\") == \"q\" and item.get(\"label\"):\n"
        "            return str(item[\"label\"]).strip()\n"
        "    return \"過去問一覧\"\n",
        done_marker="def _q_list_label",
    )
    _sub(vsi, 'str(item.get("label") or "").strip() == "過去問一覧"',
         'str(item.get("label") or "").strip() == _q_list_label()')
    _sub(vsi, 'if label == "過去問一覧" and "practice" in href:',
         'if label == _q_list_label() and "practice" in href:')
    _sub(vsi, 'if "過去問一覧" not in text:', 'if _q_list_label() not in text:')
    _sub(vsi, "r'<a\\s+[^>]*href=\"([^\"]+)\"[^>]*>\\s*過去問一覧\\s*</a>',",
         "r'<a\\s+[^>]*href=\"([^\"]+)\"[^>]*>\\s*' + re.escape(_q_list_label()) + r'\\s*</a>',")
    _sub(vsi, "r'<a\\s+[^>]*href=\"[^\"]*\"[^>]*aria-current=\"page\"[^>]*>\\s*過去問一覧\\s*</a>',",
         "r'<a\\s+[^>]*href=\"[^\"]*\"[^>]*aria-current=\"page\"[^>]*>\\s*' + re.escape(_q_list_label()) + r'\\s*</a>',")
    _sub(vsi, "    if (\n        \"/q/orig/index.html\" not in text\n",
         "    if \"practice\" in static_question_modes() and (  # exam-prep: 実践演習があるときだけ\n"
         "        \"/q/orig/index.html\" not in text\n",
         done_marker="exam-prep: 実践演習があるときだけ")
    _sub(vsi,
         '    for href in ("/q/index.html", "/q/practice/index.html", "/q/ichimon/index.html"):\n'
         '        if href not in text',
         '    for href in ("/q/index.html", "/q/practice/index.html", "/q/ichimon/index.html"):\n'
         '        if href.split("/")[2] in ("practice", "ichimon") and href.split("/")[2] not in static_question_modes():\n'
         '            continue  # exam-prep: 持たないモードのタブは求めない\n'
         '        if href not in text',
         done_marker="exam-prep: 持たないモードのタブは求めない")

    # 15) 一問一答の分野選択に、問題が1問もない分野を出さない（章を順に追加していく試験向け）。
    _sub(
        "index.html",
        "    +FIELDS.map(f=>`<button type=\"button\" class=\"chip\" data-field=\"${f.id}\" onclick=\"selectIchiField(this)\">${f.name}</button>`).join('');",
        "    +(/* exam-prep: 問題のない分野は出さない */(typeof ICHIMONDOU_ROWS!=='undefined'&&Array.isArray(ICHIMONDOU_ROWS)&&ICHIMONDOU_ROWS.length)"
        "?FIELDS.filter(f=>ICHIMONDOU_ROWS.some(r=>r.field===f.id)):FIELDS)"
        ".map(f=>`<button type=\"button\" class=\"chip\" data-field=\"${f.id}\" onclick=\"selectIchiField(this)\">${f.name}</button>`).join('');",
        done_marker="exam-prep: 問題のない分野は出さない",
    )

    # 16) 「今日のミッション」に、その試験では解けない課題（実践演習0問・過去問0問・問題のない分野）を出さない。
    _sub(
        "index.html",
        "function getTodayMissions(){\n",
        "// exam-prep: 解けない課題は出さない\n"
        "function _examPrepMissionAvailable(m){\n"
        "  var pc=(typeof CSV_IMPORTED_PRACTICE_QUESTION_COUNT==='number')?CSV_IMPORTED_PRACTICE_QUESTION_COUNT:1;\n"
        "  var yc=(typeof CSV_IMPORTED_PAST_YEAR_COUNT==='number')?CSV_IMPORTED_PAST_YEAR_COUNT:1;\n"
        "  if(m.type==='mode'&&m.mode==='orig') return pc>0;\n"
        "  if(m.type==='mode'&&m.mode==='past') return yc>0;\n"
        "  if(m.type==='field'&&pc===0&&yc===0&&typeof ICHIMONDOU_ROWS!=='undefined'&&Array.isArray(ICHIMONDOU_ROWS))\n"
        "    return ICHIMONDOU_ROWS.some(function(r){return r.field===m.field;});\n"
        "  return true;\n"
        "}\n"
        "function getTodayMissions(){\n",
        done_marker="exam-prep: 解けない課題は出さない",
    )
    _sub(
        "index.html",
        "    const pool=MISSION_POOL[cat];\n",
        "    const _all=MISSION_POOL[cat];\n"
        "    const _ok=_all.filter(_examPrepMissionAvailable);\n"
        "    const pool=_ok.length?_ok:_all;\n",
        done_marker="const _ok=_all.filter(_examPrepMissionAvailable)",
    )

    # 17) 過去問が0問の試験（著作権の都合で載せられない試験が多い）。
    #     ・モード切替タブから「過去問」を外す
    #     ・q/index.html（フッターの問題一覧）は、実践演習または一問一答の一覧へ転送するだけのページにする
    #     ・転送ページはサイトマップに載せず、整合性検査も転送ページとして扱う
    #     ・一問一答・実践演習の各問ページの関連リンクから「過去問一覧」を外す
    _sub(
        "tools/site_config.py",
        "def grade_portal_href() -> str:\n",
        "def has_past_questions() -> bool:\n"
        "    \"\"\"exam-prep: data/past_questions.csv に有効な問題が1問でもあるか。\"\"\"\n"
        "    import csv\n"
        "    path = resolve_site_root() / \"data\" / \"past_questions.csv\"\n"
        "    if not path.is_file():\n"
        "        return False\n"
        "    with path.open(encoding=\"utf-8\") as fh:\n"
        "        for row in csv.DictReader(fh):\n"
        "            if (row.get(\"question_no\") or \"\").strip() and "
        "(row.get(\"is_invalidated\") or \"\").strip().upper() != \"TRUE\":\n"
        "                return True\n"
        "    return False\n\n\n"
        "def grade_portal_href() -> str:\n",
        done_marker="def has_past_questions",
    )
    _sub(
        "tools/html_footer.py",
        "    items = [it for it in all_items if it[0] in static_modes]\n",
        "    from tools.site_config import has_past_questions  # exam-prep: 過去問0問ならタブを出さない\n"
        "    items = [it for it in all_items if it[0] in static_modes and (it[0] != \"past\" or has_past_questions())]\n",
        done_marker="exam-prep: 過去問0問ならタブを出さない",
    )
    _sub(
        "tools/build_past_question_pages.py",
        "    q_index = ROOT / \"q\" / \"index.html\"\n"
        "    q_index.parent.mkdir(parents=True, exist_ok=True)\n"
        "    q_index.write_text(build_q_index(pages, base), encoding=\"utf-8\")\n",
        "    q_index = ROOT / \"q\" / \"index.html\"\n"
        "    q_index.parent.mkdir(parents=True, exist_ok=True)\n"
        "    # exam-prep: 過去問0問なら、問題一覧は実践演習／一問一答の一覧へ転送する\n"
        "    from tools.site_config import static_question_modes as _sqm\n"
        "    _fwd = next((t for m, t in ((\"practice\", \"practice/index.html\"), (\"ichimon\", \"ichimon/index.html\"))\n"
        "                 if m in _sqm()), None) if not pages else None\n"
        "    if _fwd:\n"
        "        _canon = html.escape(public_url(base, \"q/\" + _fwd))\n"
        "        q_index.write_text(\n"
        "            '<!DOCTYPE html>\\n<html lang=\"ja\"><head><meta charset=\"utf-8\">\\n'\n"
        "            f'<meta http-equiv=\"refresh\" content=\"0;url={_fwd}\">\\n'\n"
        "            '<meta name=\"robots\" content=\"noindex,follow\">\\n'\n"
        "            f'<link rel=\"canonical\" href=\"{_canon}\">\\n<title>問題一覧</title></head>\\n'\n"
        "            f'<body><p><a href=\"{_fwd}\">問題一覧へ移動します</a></p></body></html>\\n',\n"
        "            encoding=\"utf-8\",\n"
        "        )\n"
        "        pages = None  # 下の過去問ハブも作らない\n"
        "    else:\n"
        "        q_index.write_text(build_q_index(pages, base), encoding=\"utf-8\")\n",
        done_marker="exam-prep: 過去問0問なら、問題一覧は",
    )
    _sub(
        "tools/build_past_question_pages.py",
        "        years = sorted({int(p[\"year\"]) for p in pages})\n",
        "        if pages is None:  # exam-prep: 転送ページにしたときは過去問ハブを作らない\n"
        "            raise ImportError\n"
        "        years = sorted({int(p[\"year\"]) for p in pages})\n",
        done_marker="exam-prep: 転送ページにしたときは過去問ハブを作らない",
    )
    _sub(
        "tools/build_past_question_pages.py",
        "    print(f\"Wrote {len(pages)} question pages under {past_root}\")\n",
        "    print(f\"Wrote {len(pages or [])} question pages under {past_root}\")\n",
    )
    _sub(
        "tools/build_sitemap.py",
        "        add_file(entries, base, \"q/index.html\", csv_dates=csv_dates)\n",
        "        _qi = (qroot / \"index.html\")  # exam-prep: 転送ページは載せない\n"
        "        if not (_qi.is_file() and \"0;url=\" in _qi.read_text(encoding=\"utf-8\", errors=\"replace\")[:600].lower()):\n"
        "            add_file(entries, base, \"q/index.html\", csv_dates=csv_dates)\n",
        done_marker="exam-prep: 転送ページは載せない",
    )
    _sub(
        vsi,
        "    text = q_index.read_text(encoding=\"utf-8\")\n    issues: list[Issue] = []\n"
        "    # 実践演習・一問一答が静的生成対象のときだけ",
        "    text = q_index.read_text(encoding=\"utf-8\")\n    issues: list[Issue] = []\n"
        "    if _is_redirect_stub(q_index):  # exam-prep: 過去問0問の転送ページ\n"
        "        return issues\n"
        "    # 実践演習・一問一答が静的生成対象のときだけ",
        done_marker="exam-prep: 過去問0問の転送ページ",
    )
    _sub(
        vsi,
        "    q_index = root / \"q\" / \"index.html\"\n    if q_index.is_file():\n",
        "    q_index = root / \"q\" / \"index.html\"\n"
        "    if q_index.is_file() and not _is_redirect_stub(q_index):  # exam-prep: 転送ページは除く\n",
        done_marker="exam-prep: 転送ページは除く",
    )
    _sub(
        "tools/build_practice_ichimon_pages.py",
        "    add(rel_href(rel_path, \"q/index.html\"), \"過去問一覧\")\n",
        "    if _has_past_q():  # exam-prep: 過去問0問なら出さない\n"
        "        add(rel_href(rel_path, \"q/index.html\"), \"過去問一覧\")\n",
        done_marker="exam-prep: 過去問0問なら出さない",
    )
    _sub(
        "tools/build_practice_ichimon_pages.py",
        "from tools.site_config import (",
        "from tools.site_config import has_past_questions as _has_past_q  # noqa: E402\n"
        "from tools.site_config import (",
        done_marker="has_past_questions as _has_past_q",
    )

    # 17b) 共通の見た目・ナビの検査でも、転送ページ（q/index.html）は対象外にする。
    _sub(vsi, "    for label, path in samples:\n        if not path.is_file():\n            continue\n",
         "    for label, path in samples:\n        if not path.is_file() or _is_redirect_stub(path):  # exam-prep: 転送ページ除外\n"
         "            continue\n",
         done_marker="for label, path in samples:\n        if not path.is_file() or _is_redirect_stub(path)")
    _sub(vsi, "        path = root / rel\n        if not path.is_file():\n            continue\n",
         "        path = root / rel\n        if not path.is_file() or _is_redirect_stub(path):  # exam-prep: 転送ページ除外\n"
         "            continue\n",
         done_marker="path = root / rel\n        if not path.is_file() or _is_redirect_stub(path)")

    _sub(vsi, "    for label, path, require_topnav in samples:\n        if not path.is_file():\n            continue\n",
         "    for label, path, require_topnav in samples:\n"
         "        if not path.is_file() or _is_redirect_stub(path):  # exam-prep: 転送ページ除外\n"
         "            continue\n",
         done_marker="require_topnav in samples:\n        if not path.is_file() or _is_redirect_stub(path)")
    # 過去問タブを外した結果タブが1つ以下なら、タブ自体を出さないので検査もしない。
    _sub(vsi,
         "    text = index_path.read_text(encoding=\"utf-8\")\n    issues: list[Issue] = []\n"
         "    if \"q-hub-links\" not in text:\n        issues.append(Issue(f\"q/{mode}/index.html: q_hub_links_html",
         "    text = index_path.read_text(encoding=\"utf-8\")\n    issues: list[Issue] = []\n"
         "    from tools.site_config import has_past_questions  # exam-prep: タブが1つ以下なら検査しない\n"
         "    if len([m for m in static_question_modes() if m != \"past\" or has_past_questions()]) <= 1:\n"
         "        return issues\n"
         "    if \"q-hub-links\" not in text:\n        issues.append(Issue(f\"q/{mode}/index.html: q_hub_links_html",
         done_marker="exam-prep: タブが1つ以下なら検査しない")

    # 18) 一問一答の各問ページの見出し・タイトル。id（例: 2025-1-ア）をそのまま出していたため、
    #     ichimon_questions.csv に任意の title 列があればそれを使う（空なら従来どおり id）。
    pip = "tools/build_practice_ichimon_pages.py"
    _sub(pip, '        "source": norm(row.get("source")),\n        "tags": parse_tags(norm(row.get("tags"))),\n'
              '        "rel_path": str(paths["rel_path"]),\n',
         '        "source": norm(row.get("source")),\n        "tags": parse_tags(norm(row.get("tags"))),\n'
         '        "title": norm(row.get("title")),  # exam-prep: 任意の見出し\n'
         '        "rel_path": str(paths["rel_path"]),\n',
         done_marker="exam-prep: 任意の見出し")
    _sub(pip, '"ichimon", question_id=page["id"]', '"ichimon", question_id=page.get("title") or page["id"]')
    _sub(pip, 'f"一問一答 {pg[\'id\']}"', 'f"一問一答 {pg.get(\'title\') or pg[\'id\']}"')

    # 19) スマホの問題一覧で、番号（id）欄が狭く長い id が隣の分野欄に重なる。折り返すようにする。
    _sub(
        "site-pages.css",
        "  .q-index-page .q-year-table-no a {\n    font-size: var(--fs-caption);\n    font-weight: 700;\n    white-space: nowrap;\n  }\n",
        "  .q-index-page .q-year-table-no a {\n    font-size: var(--fs-caption);\n    font-weight: 700;\n"
        "    white-space: normal; /* exam-prep: 長い id を折り返す */\n    word-break: break-all;\n  }\n"
        "  .q-index-page .q-year-table-no {\n    white-space: normal;\n  }\n",
        done_marker="exam-prep: 長い id を折り返す",
    )
    # 一問一答一覧の検索欄の例が MH の id 形式（2026-01-1）だった。
    _sub("tools/build_practice_ichimon_pages.py", '"searchPlaceholder": "例：2026-01-1、分野名、問題文…",',
         '"searchPlaceholder": "例：分野名、問題文…",')
    _sub("tools/q_page_seo.py", 'return "例：2026-01-1、分野、問題文…"', 'return "例：分野、問題文…"')

    # 20) 発行者（Organization）とサイト（WebSite）の説明文が「過去問演習・一問一答・用語解説・試験ガイド」
    #     「過去問・実践演習・一問一答を網羅」で固定だった。中身が一問一答だけの試験では事実と異なるため、
    #     site-config.json の organizationDescription / siteDescription があればそれを使う。
    _sub("tools/site_config.py",
         '        "description": (\n'
         '            f"{exam_name()}の学習を支援する無料Webサイト「{brand_name()}」の運営・編集主体。"\n'
         '            "過去問演習・一問一答・用語解説・試験ガイドを制作・公開しています。"\n'
         '        ),\n',
         '        "description": str(CONFIG.get("organizationDescription") or "").strip() or (  # exam-prep: 説明文\n'
         '            f"{exam_name()}の学習を支援する無料Webサイト「{brand_name()}」の運営・編集主体。"\n'
         '            "過去問演習・一問一答・用語解説・試験ガイドを制作・公開しています。"\n'
         '        ),\n',
         done_marker="exam-prep: 説明文")
    _sub("tools/index_seo_head.py",
         '    platform_desc = (\n        f"{exam_name()}の{net}を"\n        "網羅した無料学習プラットフォーム"\n    )\n',
         '    platform_desc = str(CONFIG.get("siteDescription") or "").strip() or (  # exam-prep: 説明文\n'
         '        f"{exam_name()}の{net}を"\n        "網羅した無料学習プラットフォーム"\n    )\n',
         done_marker="exam-prep: 説明文")
    _sub("tools/index_seo_head.py", "from tools.site_config import (\n    base_path,\n",
         "from tools.site_config import (\n    CONFIG,\n    base_path,\n")

    # 21) お問い合わせ先が未設定（https://example.com/contact のまま）だと、後続の
    #     「https://example.com/ → 公式サイトURL」の置換に巻き込まれ「…htmlcontact」という壊れたURLになる。
    #     未設定のまま残し、公開前検査（build.py --check-publish）で止める。
    asc = "tools/apply_site_config.py"
    _sub(asc, '        ("https://example.com/contact", contact_url()),\n',
         '        ("https://example.com/contact", contact_url().replace("https://example.com/", "\\x00EXAMPLE\\x00")),'
         '  # exam-prep: 未設定の問い合わせ先を守る\n',
         done_marker="exam-prep: 未設定の問い合わせ先を守る")
    _sub(asc, "    for src, dst in replacements:\n        text = text.replace(src, dst)\n    text = apply_ga4_measurement_ids(text)\n",
         "    for src, dst in replacements:\n        text = text.replace(src, dst)\n"
         "    text = text.replace(\"\\x00EXAMPLE\\x00\", \"https://example.com/\")  # exam-prep\n"
         "    text = apply_ga4_measurement_ids(text)\n")

    # 22) 一問一答の「前の問題/次の問題」が id（例 1-113-2）のままだった。title 列があればそれを出す。
    _sub("tools/q_nav_cta.py", '    return str(page.get("id") or "")\n',
         '    return str(page.get("title") or page.get("id") or "")  # exam-prep: 見出しを優先\n',
         done_marker="exam-prep: 見出しを優先")
    # 23) スマホで分野の選択肢（例「第1章 医薬品に共通する特性と基本的な知識」）が画面幅を超えて切れる。
    _sub("index.html",
         ".field-chip{padding:6px 13px;border-radius:20px;font-size:14px;",
         ".field-chip{max-width:100%;white-space:normal;text-align:left;/* exam-prep: 長い分野名を折り返す */"
         "padding:6px 13px;border-radius:20px;font-size:14px;",
         done_marker="exam-prep: 長い分野名を折り返す")
    _sub("index.html",
         ".chip{padding:6px 13px;border-radius:20px;font-size:14px;border:1.5px solid var(--border2);",
         ".chip{max-width:100%;white-space:normal;text-align:left;/* exam-prep: 一問一答の分野名を折り返す */"
         "padding:6px 13px;border-radius:20px;font-size:14px;border:1.5px solid var(--border2);",
         done_marker="exam-prep: 一問一答の分野名を折り返す")

    # 24) Microsoft Clarity の既定プロジェクトIDが MH のもの（zgaxqf7chk）で、未設定のサイトでも
    #     MH の Clarity へ計測が送られていた。既定を空にし、clarityProjectId を設定したときだけ動かす。
    _sub("site-analytics.js", '  var DEFAULT_PID = "zgaxqf7chk";\n',
         '  var DEFAULT_PID = "";  // exam-prep: 既定では計測しない（site-config.json の clarityProjectId で有効化）\n')

    # 25) トップの title・description・OGP・PWA の説明が「実践演習0問・一問一答267問」「過去問・一問一答・実践演習」
    #     「科目別（第1章…第4章）」のように、0問のモードや問題のない分野まで並べていた。
    #     問題のあるモード・分野だけを並べる。
    ish = "tools/index_seo_head.py"
    _sub(ish,
         'def _past_question_count() -> int:\n    return _data_rows("past_questions.csv")\n',
         'def _past_question_count() -> int:\n    return _data_rows("past_questions.csv")\n\n\n'
         'def _mode_counts_label(with_counts: bool = True) -> str:\n'
         '    """exam-prep: 問題のあるモードだけを「実践演習N問・一問一答M問」の形で並べる。"""\n'
         '    parts = []\n'
         '    for label, name in (("実践演習", "practice_questions.csv"), ("一問一答", "ichimon_questions.csv")):\n'
         '        n = _data_rows(name)\n'
         '        if n:\n'
         '            parts.append(f"{label}{n:,}問" if with_counts else label)\n'
         '    return "・".join(parts) or ("実践演習・一問一答" if not with_counts else "問題")\n\n\n'
         'def _fields_with_questions() -> list:\n'
         '    """exam-prep: 実践演習・一問一答に問題がある分野だけ（どれにも無ければ全分野）。"""\n'
         '    import csv\n    from pathlib import Path\n\n    from tools.site_config import ROOT as _SITE_ROOT\n\n'
         '    cats = set()\n'
         '    for name in ("practice_questions.csv", "ichimon_questions.csv"):\n'
         '        path = Path(_SITE_ROOT) / "data" / name\n'
         '        if path.is_file():\n'
         '            with path.open(encoding="utf-8-sig", newline="") as f:\n'
         '                cats |= {str(r.get("category") or r.get("field") or "").strip() for r in csv.DictReader(f)}\n'
         '    hit = [f for f in fields() if cats & {str(x) for x in (f.get("id"), f.get("name"), *(f.get("aliases") or [])) if x}]\n'
         '    return hit or list(fields())\n',
         done_marker="def _mode_counts_label(")
    _sub(ish,
         '    if np_ and ni:\n        return f"{exam_name()}の無料問題集【実践演習{np_:,}問・一問一答{ni:,}問】｜{brand_name()}"\n'
         '    return f"{exam_name()}の無料問題集【実践演習・一問一答】｜{brand_name()}"\n',
         '    if np_ and ni:\n        return f"{exam_name()}の無料問題集【実践演習{np_:,}問・一問一答{ni:,}問】｜{brand_name()}"\n'
         '    return f"{exam_name()}の無料問題集【{_mode_counts_label(False)}】｜{brand_name()}"  # exam-prep\n',
         done_marker="【{_mode_counts_label(False)}】")
    _sub(ish,
         '    head = f"{exam_name()}の実践演習{np_:,}問・一問一答{ni:,}問を全問解説付きでWeb無料公開。"\n',
         '    head = f"{exam_name()}の{_mode_counts_label()}を全問解説付きでWeb無料公開。"  # exam-prep\n')
    _sub(ish,
         '    field_names = "・".join(str(f.get("name") or f.get("id") or "") for f in fields()[:4])\n',
         '    field_names = "・".join(str(f.get("name") or f.get("id") or "") for f in _fields_with_questions()[:4])  # exam-prep\n')
    _sub(ish,
         '    parts = [exam_name(), "過去問", "一問一答"]\n',
         '    parts = [exam_name(), *([\"過去問\"] if _past_question_count() else []), "一問一答"]  # exam-prep\n')
    _sub("tools/build_pwa.py",
         '        "description": f"{exam_name()}の過去問・一問一答・実践演習を無料で学べる学習アプリ。",\n',
         '        "description": (str(CONFIG.get("siteDescription") or "").strip()  # exam-prep: 説明文\n'
         '                        or f"{exam_name()}の過去問・一問一答・実践演習を無料で学べる学習アプリ。"),\n',
         done_marker="exam-prep: 説明文")
    _sub("tools/build_pwa.py", "from tools.site_config import (  # noqa: E402\n",
         "from tools.site_config import (  # noqa: E402\n    CONFIG,\n")

    # 26) OGP画像の添え書きが「過去問・演習・用語解説」で固定だった。brandTagline で設定できるようにする。
    _sub("tools/brand_assets.py", '    tagline = "過去問・演習・用語解説"\n',
         '    from tools.site_config import CONFIG as _CFG  # exam-prep: 添え書き\n'
         '    tagline = str(_CFG.get("brandTagline") or "").strip() or "過去問・演習・用語解説"\n',
         done_marker="exam-prep: 添え書き")

    # 27) 一問一答の各問ページは MH の方針で一律 noindex（大量生成の薄いページを避けるため）。
    #     site-config.json の "ichimonIndex" で試験ごとに変えられるようにする。
    #       true      … 全問 index, follow（サイトマップにも載る）
    #       "correct" … 正答が○の問だけ index（同じ論点の○問と×問で解説がほぼ同じになる試験向け。
    #                   ×問は誤った文が検索結果に出るのも避けられる）。×問は noindex, follow
    _sub("tools/q_content_quality.py",
         "    del row_id  # 個別 URL はすべて noindex, follow\n    return NOINDEX_ROBOTS_META\n",
         "    from tools.site_config import CONFIG  # exam-prep: 試験ごとに index 可\n"
         "    from tools.seo_utils import INDEX_ROBOTS_META\n"
         "    mode = CONFIG.get(\"ichimonIndex\")\n"
         "    if mode == \"correct\":\n"
         "        return INDEX_ROBOTS_META if ichimon_is_primary_seo_row(row_id) else NOINDEX_ROBOTS_META\n"
         "    if mode:\n"
         "        return INDEX_ROBOTS_META\n"
         "    return NOINDEX_ROBOTS_META\n",
         done_marker="exam-prep: 試験ごとに index 可")
    _sub("tools/build_practice_ichimon_pages.py",
         "    set_ichimon_primary_ids(build_ichimon_primary_ids(ichimon_rows))\n",
         "    from tools.site_config import CONFIG as _CFG  # exam-prep: ○の問だけ index\n"
         "    if _CFG.get(\"ichimonIndex\") == \"correct\":\n"
         "        set_ichimon_primary_ids({norm(r.get(\"id\")) for r in ichimon_rows\n"
         "                                 if norm(r.get(\"answer\")) in (\"○\", \"◯\", \"〇\", \"o\", \"O\")})\n"
         "    else:\n"
         "        set_ichimon_primary_ids(build_ichimon_primary_ids(ichimon_rows))\n",
         done_marker="exam-prep: ○の問だけ index")

    # 28) 一問一答の各問ページの description の末尾（「模試・模擬試験前の確認に。過去問・実践演習・一問一答と
    #     併用できます。」）を seoCopy.ichimonTail で差し替えられるようにする（無いモードを宣伝しない）。
    _sub("tools/q_page_seo.py",
         "        tail = f\"{c['mockExam']}前の確認に。{c['studyModes']}と併用できます。正誤と解説を掲載。\"\n",
         "        _raw = CONFIG.get(\"seoCopy\") if isinstance(CONFIG.get(\"seoCopy\"), dict) else {}  # exam-prep: 末尾文\n"
         "        tail = str(_raw.get(\"ichimonTail\") or \"\").strip() or "
         "f\"{c['mockExam']}前の確認に。{c['studyModes']}と併用できます。正誤と解説を掲載。\"\n",
         done_marker="exam-prep: 末尾文")
    # 一問一答一覧の description（「年度・分野別に掲載」）も seoCopy.ichimonIndexDescription（{count} 可）で差し替え可能に。
    _sub("tools/q_page_seo.py",
         "    else:\n        base = (\n            f\"{ex}の一問一答{count}問を年度・分野別に掲載。\"\n",
         "    elif str((CONFIG.get(\"seoCopy\") or {}).get(\"ichimonIndexDescription\") or \"\").strip():  # exam-prep: 一覧説明\n"
         "        base = str(CONFIG[\"seoCopy\"][\"ichimonIndexDescription\"]).replace(\"{count}\", f\"{count:,}\")\n"
         "    else:\n        base = (\n            f\"{ex}の一問一答{count}問を年度・分野別に掲載。\"\n",
         done_marker="exam-prep: 一覧説明")

    # 29) 各問ページの description・OGP に「正答: ○」が入り、検索結果だけで答えが分かってしまう
    #     （ページ本文では正答は「正答・解説を表示」を押すまで隠れている）。seoCopy.hideAnswer で外す。
    _sub("tools/q_page_seo.py", '    ans_part = f" 正答: {ans}。" if ans else ""\n',
         '    ans_part = f" 正答: {ans}。" if ans else ""\n'
         '    if (CONFIG.get("seoCopy") or {}).get("hideAnswer"):  # exam-prep: 正答を伏せる\n'
         '        ans_part = ""\n',
         done_marker="exam-prep: 正答を伏せる")

    # 30) 組み合わせ問題の記述の記号が「ア〜エ」固定だった。登録販売者試験のように a〜d を使う試験向けに、
    #     site-config.json の statementLabels（例 ["a","b","c","d"]）で変えられるようにする。
    for f in ("tools/build_past_question_pages.py", "tools/csv_to_exam_site_past_js.py"):
        _sub(f, 'LABELS = [("ア", "statement_a"), ("イ", "statement_b"), ("ウ", "statement_c"), ("エ", "statement_d")]\n',
             'from tools.site_config import CONFIG as _LCFG  # noqa: E402  exam-prep: 記述の記号\n'
             'LABELS = list(zip((list(_LCFG.get("statementLabels") or []) or ["ア", "イ", "ウ", "エ"])[:4],\n'
             '                  ["statement_a", "statement_b", "statement_c", "statement_d"]))\n',
             done_marker="exam-prep: 記述の記号")

    # 31) 実践演習の各問ページの見出し・タイトルが「第101問（第1章）」だけで中身が分からない。
    #     practice_questions.csv の任意列 title（例「医薬品の本質」）があれば、見出しに入れる。
    pip = "tools/build_practice_ichimon_pages.py"
    _sub(pip, '        "rel_path": practice_rel_path(qno),\n',
         '        "title": norm(row.get("title")),  # exam-prep: 実践演習の見出し\n'
         '        "rel_path": practice_rel_path(qno),\n',
         done_marker="exam-prep: 実践演習の見出し")
    for fn in ("question_h1", "question_page_title"):
        _sub(pip, f'    {"heading" if fn == "question_h1" else "title"} = {fn}(\n'
                  '        "practice", qno=page["qno"], category=page["category"]\n    )\n',
             f'    {"heading" if fn == "question_h1" else "title"} = {fn}(\n'
             '        "practice", qno=page["qno"],\n'
             '        category=(f"{page[\'title\']}・{page[\'category\']}" if page.get("title") else page["category"]),\n    )\n')
    # 32) 実践演習の分野選択に、問題が1問もない分野を出さない（15 の実践演習版）。
    _sub("index.html",
         "function buildOrigFieldChips(){\n  const el=document.getElementById('orig-field-chips');\n  if(!el)return;\n"
         "  el.innerHTML=FIELDS.map(f=>\n",
         "function buildOrigFieldChips(){\n  const el=document.getElementById('orig-field-chips');\n  if(!el)return;\n"
         "  /* exam-prep: 問題のない分野は出さない */\n"
         "  const _pq=collectPracticeQuestionsFlat();\n"
         "  const _fs=_pq.length?FIELDS.filter(f=>_pq.some(q=>q.field===f.id)):FIELDS;\n"
         "  if(_pq.length){const _ids=_fs.map(f=>f.id);origState.fields=origState.fields.filter(x=>_ids.includes(x));"
         "if(!origState.fields.length)origState.fields=_ids;}\n"
         "  el.innerHTML=_fs.map(f=>\n",
         done_marker="exam-prep: 問題のない分野は出さない */\n  const _pq")

    # 33) 実践演習の各問ページも MH の方針で一律 noindex だった。"practiceIndex": true で index, follow にする
    #     （サイトマップは noindex でないページを自動で載せる）。
    _sub("tools/build_practice_ichimon_pages.py",
         '{ROBOTS_NOINDEX_FOLLOW}\n<link rel="canonical"',
         '{(\'<meta name="robots" content="index, follow">\' if __import__("tools.site_config", fromlist=["CONFIG"]).CONFIG.get("practiceIndex") else ROBOTS_NOINDEX_FOLLOW)}\n<link rel="canonical"')

    # 34) CSV を read_text().splitlines() で行に分けてから読むため、セル内の改行が消えていた
    #     （実践演習の解説が「a 正しい…b 誤り…」と一段落に詰まる）。改行を残して分割する。
    for py in sorted((ENGINE / "tools").glob("*.py")):
        t = py.read_text(encoding="utf-8")
        nt = re.sub(r"(csv\.DictReader\([^\n]*?)\.splitlines\(\)\)", r"\1.splitlines(True))", t)
        if nt != t:
            py.write_text(nt, encoding="utf-8")
    # 35) 問題画面の解説欄はセル内の改行をそのまま表示する（34 と対）。
    for sel, body in ((".exp-text", "color:var(--text);margin-bottom:10px"),
                      (".rich-reason-text", "font-size:var(--fs-body);line-height:1.85;color:var(--text)")):
        _sub("index.html", f"{sel}{{{body}}}", f"{sel}{{{body};white-space:pre-line}}")
    _sub("index.html", ".rich-detail-body{padding:10px 13px;",
         ".rich-detail-body{white-space:pre-line;padding:10px 13px;")

    for w in _warnings:
        print("engine_patches 警告:", w)
    print(f"engine_patches: 適用完了（警告 {len(_warnings)} 件）")
    return 1 if _warnings else 0


if __name__ == "__main__":
    raise SystemExit(main())
