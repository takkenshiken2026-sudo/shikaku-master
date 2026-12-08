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

    # 9) 弱点集中対策の番号も、過去問入口を隠したときに詰める。
    _sub(
        "index.html",
        "  const weakNum=(mtCard&&!mtCard.hidden)?'05':'04';",
        "  // exam-prep: 過去問入口が非表示なら1つ詰める\n"
        "  const _pastCard=document.getElementById('mode-past-card');\n"
        "  const _pastHidden=!!(_pastCard&&_pastCard.style.display==='none')||"
        "(typeof CSV_IMPORTED_PAST_YEAR_COUNT==='number'&&CSV_IMPORTED_PAST_YEAR_COUNT===0);\n"
        "  const _weakN=((mtCard&&!mtCard.hidden)?5:4)-(_pastHidden?1:0);\n"
        "  const weakNum=(_weakN<10?'0':'')+_weakN;",
        done_marker="exam-prep: 過去問入口が非表示なら1つ詰める",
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

    for w in _warnings:
        print("engine_patches 警告:", w)
    print(f"engine_patches: 適用完了（警告 {len(_warnings)} 件）")
    return 1 if _warnings else 0


if __name__ == "__main__":
    raise SystemExit(main())
