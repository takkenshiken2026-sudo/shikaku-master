#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""登録販売者：論点一覧（手引きから抽出）→ 一問一答 CSV を作る。

入力（章ごと。N=1〜5）:
  ronten_chN.csv   … 論点一覧（Claude Sheets「登録販売者 論点一覧」の各章のシートの書き出し）
  第1章:
    batsu_ch1.tsv  … ×問題（誤文と「正しくは」、任意で参照論点）。重要度A・Bの論点ごとに1問、手書き
    maru_ch1.tsv   … ○問題の書き直し（任意）。要点のままでは単独の設問文として読めない論点だけ
  第2章以降:
    mondai_chN.tsv … 論点ごとに ○の設問文（手引きの1文。下書きは draft_mondai.py）と、
                     ×の作り方（○の文の「置換前」を「置換後」に置き換える。「|」区切りで複数可・同時に置換）。
                     「正しくは」が空なら置換の内容から作る
出力:
  ../../sites/tohan/data/ichimon_questions.csv

作り方:
  ○問題 … 論点の「要点」をそのまま設問文にする（全論点）。maru_ch1.tsv にある論点はその文を使う
  ×問題 … batsu_ch1.tsv の誤文を設問文にする
  解説   … 手引きの根拠本文（または脚注）を行番号つきで引用する

検査（1件でも引っかかれば終了コード1）:
  - ×問題の論点番号が論点一覧にあり、重要度A・Bの論点をすべて覆っていること
  - 「正しくは」（手書きのもの）に出てくる数字・かぎ括弧内の語句が、根拠本文・脚注にあること
  - 誤文が根拠本文・○の設問文と同一でないこと
  - 置換前の語句が○の文にちょうど1回あること（第2章以降）
  - ○問題の書き直しに出てくる数字・かぎ括弧内の語句が、根拠本文・脚注・要点にあること

使い方:
  python3 exam-prep/sources/tohan/make_ichimon.py
"""

from __future__ import annotations

import csv
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "sites" / "tohan" / "data" / "ichimon_questions.csv"
EDITION = "令和8年4月一部改訂"
HEADER = ["id", "title", "question", "answer", "explanation", "explanation_summary",
          "explanation_correct", "explanation_opposite", "explanation_point",
          "category", "tags", "source", "note"]

_Z2H = str.maketrans({chr(0xFF10 + i): chr(0x30 + i) for i in range(10)}
                     | {chr(0xFF21 + i): chr(0x41 + i) for i in range(26)}
                     | {chr(0xFF41 + i): chr(0x61 + i) for i in range(26)})


def z2h(s: str) -> str:
    """全角の英数字を半角にする（画面で読みやすくするため。照合は NFKC で行うので影響しない）。"""
    return s.translate(_Z2H)


def q_order(ronten_id: str) -> tuple[str, str]:
    """○問題・×問題に付ける「問1・問2」。番号から正誤が推測できないよう、論点番号のハッシュで入れ替える。"""
    import hashlib
    flip = hashlib.sha1(ronten_id.encode("utf-8")).digest()[0] % 2 == 1
    return ("問2", "問1") if flip else ("問1", "問2")


def clean(s: str) -> str:
    s = (s or "").strip()
    return s[1:] if s.startswith("'") else s


def make_id(chapter_no: str, seq: int, n: str) -> str:
    """id は「章-論点の通し番号-問番号」（例: 1-005-2）。○×が id から分からないよう、
    問番号は q_order() のハッシュ順（問1/問2）に合わせる。URL にもなるため、公開後は変えないこと。"""
    return f"{chapter_no}-{seq:03d}-{n}"


def basis_text(r: dict) -> str:
    body = clean(r["根拠本文"])
    foot = clean(r["脚注"])
    return body or foot


def basis_label(r: dict) -> str:
    lines = clean(r["根拠行"])
    page = clean(r["根拠ページ"])
    where = "脚注" if lines == "脚注のみ" else f"本文{lines}行"
    return f"手引き（{EDITION}）{r['章']} {where}（p.{page}）"


def is_trap_note(note: str) -> bool:
    return any(k in note for k in ("誤り", "入替", "取り違え", "混同", "順序"))


def nfkc(s: str) -> str:
    # 脚注参照〔注N〕は照合から外す
    return unicodedata.normalize("NFKC", re.sub(r"〔注\d+〕", "", s))


def check_terms(fix: str, src: str) -> list[str]:
    """「正しくは」の数字・かぎ括弧の語句が根拠にあるか。"""
    missing = []
    s = nfkc(src)
    for q in re.findall(r"「([^」]+)」", fix):
        if nfkc(q) not in s:
            missing.append(f"「{q}」")
    for n in re.findall(r"\d+", nfkc(fix)):
        if n not in s:
            missing.append(n)
    return missing


# 問題を書き終えてサイトに載せる章（書きかけの章は入れない）
CHAPTERS = [1, 2, 3, 4, 5]


def substitute(text: str, before: str, after: str) -> tuple[str, list[str]]:
    """○の文の語句を置き換えて×の文を作る。「|」区切りの複数の組は同時に置き換える。"""
    bs = [x for x in before.split("|")]
    afs = [x for x in after.split("|")]
    errs = []
    if len(bs) != len(afs):
        return text, ["置換前と置換後の数が合わない"]
    out = text
    for i, b in enumerate(bs):
        if not b:
            errs.append("置換前が空")
            continue
        c = out.count(b)
        if c != 1:
            errs.append(f"置換前「{b}」が○の文に{c}回ある（1回でなければならない）")
            continue
        out = out.replace(b, f"\0{i}\0")
    for i, a in enumerate(afs):
        out = out.replace(f"\0{i}\0", a)
    return out, errs


def load_chapter(n: int, errors: list[str] | None = None) -> tuple[list[dict], dict[str, str], list[dict]]:
    """章ごとの論点一覧・○の設問文（論点番号→文）・×問題（論点番号・誤文・正しくは・参照論点）。"""
    errors = errors if errors is not None else []
    with (HERE / f"ronten_ch{n}.csv").open(encoding="utf-8") as fh:
        ronten = list(csv.DictReader(fh))
    maru: dict[str, str] = {}
    batsu: list[dict] = []
    mp = HERE / f"mondai_ch{n}.tsv"
    if mp.exists():
        with mp.open(encoding="utf-8") as fh:
            for m in csv.DictReader(fh, delimiter="\t"):
                rid = m["論点番号"]
                o = (m["○の設問文"] or "").strip()
                if not o:
                    errors.append(f"{rid}: ○の設問文が空")
                    continue
                maru[rid] = o
                before, after = (m["置換前"] or "").strip(), (m["置換後"] or "").strip()
                if not before and not after:
                    continue
                x, errs = substitute(o, before, after)
                errors.extend(f"{rid}: {e}" for e in errs)
                fix = (m.get("正しくは") or "").strip()
                if not fix:
                    pairs = list(zip(before.split("|"), after.split("|")))
                    fix = "設問文の" + "、".join(f"「{a}」" for _, a in pairs) + "が誤りで、正しくは" + \
                        "、".join(f"「{b}」" for b, _ in pairs) + "です。"
                    fix = fix.replace("「」", "（なし）")
                batsu.append({"論点番号": rid, "誤文（×の設問文）": x, "正しくは": fix, "参照論点": "", "_auto": "1"})
    else:
        with (HERE / f"batsu_ch{n}.tsv").open(encoding="utf-8") as fh:
            batsu = list(csv.DictReader(fh, delimiter="\t"))
        maru_path = HERE / f"maru_ch{n}.tsv"
        if maru_path.exists():
            with maru_path.open(encoding="utf-8") as fh:
                for m in csv.DictReader(fh, delimiter="\t"):
                    maru[m["論点番号"]] = m["○の設問文"].strip()
    return ronten, maru, batsu


def main() -> int:
    errors: list[str] = []
    rows = []
    for n in CHAPTERS:
        rows += build_chapter(n, errors)
    finish(rows, errors)
    return 1 if errors else 0


def build_chapter(n: int, errors: list[str]) -> list[dict]:
    ronten, maru, batsu = load_chapter(n, errors)
    by_id = {r["論点番号"]: r for r in ronten}
    for rid, text in maru.items():
        if rid not in by_id:
            errors.append(f"{rid}: ○書き直しの論点が論点一覧にない")
            continue
        r = by_id[rid]
        miss = check_terms(text, basis_text(r) + clean(r["脚注"]) + r["要点"])
        if miss:
            errors.append(f"{rid}: ○書き直しに根拠にない語句 {miss}")
    seen = set()
    for b in batsu:
        rid = b["論点番号"]
        if rid not in by_id:
            errors.append(f"{rid}: 論点一覧にない")
            continue
        if rid in seen:
            errors.append(f"{rid}: ×問題が重複")
        seen.add(rid)
        r = by_id[rid]
        src = basis_text(r) + clean(r["脚注"]) + r["要点"]
        # 別の論点の年号などを引く場合は「参照論点」に論点番号を書く（空白区切り）
        for ref in (b.get("参照論点") or "").split():
            if ref not in by_id:
                errors.append(f"{rid}: 参照論点 {ref} が論点一覧にない")
                continue
            src += basis_text(by_id[ref]) + by_id[ref]["要点"]
        if not b.get("_auto"):
            miss = check_terms(b["正しくは"], src)
            if miss:
                errors.append(f"{rid}: 根拠に見当たらない語句 {miss}")
        if b["誤文（×の設問文）"] == maru.get(rid) or nfkc(b["誤文（×の設問文）"]) in nfkc(src):
            errors.append(f"{rid}: 誤文が根拠本文と同一")
    need = {r["論点番号"] for r in ronten if r["重要度（案）"] in ("A", "B")}
    for rid in sorted(need - seen):
        errors.append(f"{rid}: 重要度A・Bだが×問題がない")

    rows = []
    batsu_by = {b["論点番号"]: b for b in batsu}
    for seq, r in enumerate(ronten, start=1):
        rid = r["論点番号"]
        chapter_no = rid.split("-", 1)[0]
        imp = r["重要度（案）"]
        label = basis_label(r)
        quote = basis_text(r)
        note_point = clean(r["出題の着眼点"])
        tags = " / ".join(x for x in (clean(r["大項目"]), clean(r["中項目"]), clean(r["小項目"])) if x)
        common = {
            "category": r["章"],
            "tags": tags,
            "source": label,
            "note": f"論点{rid}・重要度{imp}（案）・AI作成・要監修",
        }
        no_o, no_x = q_order(rid) if rid in batsu_by else ("問1", "")
        name = clean(r["論点名"])
        # ○問題
        if is_trap_note(note_point):
            opp = (f"この論点では、次のような入れ替えに注意が必要です：{note_point}。"
                   "この設問文は手引きの記述どおりで、入れ替えられた箇所はありません。")
        else:
            opp = ("設問文が長く、一部が入れ替えられていないか疑いたくなりますが、"
                   "この設問文は手引きの記述どおりです。")
        rows.append({
            "id": make_id(chapter_no, seq, no_o[-1]),
            "title": f"{name}（{no_o}）" if rid in batsu_by else name,
            "question": maru.get(rid) or r["要点"],
            "answer": "○",
            "explanation": f"正しい記述です。{label}に書かれている内容です。",
            "explanation_summary": "",
            "explanation_correct": f"{label}には次のとおり書かれています。\n\n「{quote}」",
            "explanation_opposite": opp,
            "explanation_point": "",
            **common,
        })
        # ×問題
        b = batsu_by.get(rid)
        if b:
            fix = b["正しくは"]
            if is_trap_note(note_point):
                opp = (f"この設問文は、手引きの記述を入れ替えたものです（注意点：{note_point}）。"
                       "前後の語句が手引きどおりでも、入れ替えられた箇所を見落とすと○を選んでしまいます。")
            else:
                opp = "前後の語句が手引きどおりでも、一部が入れ替えられている箇所を見落とすと○を選んでしまいます。"
            rows.append({
                "id": make_id(chapter_no, seq, no_x[-1]),
                "title": f"{name}（{no_x}）",
                "question": b["誤文（×の設問文）"],
                "answer": "×",
                "explanation": f"誤りです。{fix}",
                "explanation_summary": "",
                "explanation_correct": f"誤りです。{fix}\n\n{label}：「{quote}」",
                "explanation_opposite": opp,
                "explanation_point": "",
                **common,
            })

    return rows


def finish(rows: list[dict], errors: list[str]) -> None:
    # 設問文の書き方の検査（本試験の記述らしさ）：矢印の略記・複数の文・体言止め・長すぎる文は不可。
    # 要点のままでは引っかかる論点は maru_ch1.tsv で書き直す。
    for x in rows:
        t = x["question"]
        bad = []
        if "→" in t:
            bad.append("矢印の略記")
        if re.sub(r"（[^）]*）", "", t).count("。") != 1:
            bad.append("1文になっていない")
        if not re.search(r"(る|い|た|ない|う|す|く|む|ぶ|つ|ぐ)。$", t):
            bad.append("文末が述語で終わっていない")
        if len(t) > 140:
            bad.append(f"長すぎる（{len(t)}字）")
        if bad:
            errors.append(f"{x['id']}（{x['answer']}）: {'・'.join(bad)}: {t[:40]}…")

    rows.sort(key=lambda x: (int(x["id"].split("-")[0]), x["id"]))
    ids = [x["id"] for x in rows]
    if len(ids) != len(set(ids)):
        errors.append("id が重複しています")
    for e in errors:
        print("NG", e)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER)
        w.writeheader()
        w.writerows({k: z2h(v) for k, v in row.items()} for row in rows)
    n_o = sum(1 for x in rows if x["answer"] == "○")
    print(f"書き出し: {OUT}（○{n_o}問・×{len(rows) - n_o}問）")


if __name__ == "__main__":
    sys.exit(main())
