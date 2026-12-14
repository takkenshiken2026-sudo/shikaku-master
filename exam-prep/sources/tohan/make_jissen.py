#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""登録販売者：論点一覧と○×の設問文 → 実践演習（本試験と同じ五肢択一）の CSV を作る。

入力（make_ichimon.py と同じもの。章ごと）:
  ronten_chN.csv  … 論点一覧
  第1章は batsu_ch1.tsv・maru_ch1.tsv、第2章以降は mondai_chN.tsv（○と×の設問文）
出力:
  ../../sites/tohan/data/practice_questions.csv

作り方:
  - 新しい文は書かない。記述 a〜d（または選択肢1〜5）には、一問一答で使っている
    「手引きどおりの文（正）」と「手引きの一部を入れ替えた文（誤）」だけを使う。
    そのため正誤は機械的に決まり、正答も計算で出す（人が正答を選ばない）。
  - 1問は同じ中項目（できれば同じ小項目）の論点4〜5個でつくる。本試験と同じく、
    1問が1つのまとまり（例：サリドマイド訴訟、小児への配慮）を扱う。
  - 形式は本試験でよく出る3つ。
      正誤の組み合わせ   … 記述 a〜d の正誤の組み合わせとして正しいものを選ぶ（誤は1〜3個）
      正しいものの組み合わせ … 記述 a〜d のうち正しいもの2つの組み合わせを選ぶ
      誤っているもの     … 選択肢1〜5の記述のうち、誤っているもの1つを選ぶ
  - 問題番号は「章×1000＋章内の通し番号」（第1章は1001〜、第3章は3001〜）。
    URL（q/practice/p1001/）になるので、公開後に並びを変えないこと。

検査（1件でも外れたら終了コード1）:
  - 正答がちょうど1つであること、選択肢が重複しないこと
  - 1問の中で同じ論点を2回使わないこと
  - 全論点がどこかの問題で使われていること

使い方:
  python3 exam-prep/sources/tohan/make_jissen.py
"""

from __future__ import annotations

import csv
import hashlib
import random
import re
import sys
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_ichimon import CHAPTERS, basis_label, clean, load_chapter, z2h  # noqa: E402

OUT = HERE.parents[1] / "sites" / "tohan" / "data" / "practice_questions.csv"
HEADER = ["question_no", "title", "type", "category", "tags", "stem", "preamble",
          "statement_a", "statement_b", "statement_c", "statement_d",
          "choice_1", "choice_2", "choice_3", "choice_4", "choice_5", "correct",
          "explanation", "explanation_summary", "explanation_correct",
          "explanation_choices", "explanation_point"]
LAB = ["a", "b", "c", "d"]
SEI, GO = "正", "誤"


def rng_for(key: str) -> random.Random:
    """並びを再現できるよう、乱数の種を問題の中身から決める。"""
    return random.Random(int(hashlib.sha1(key.encode("utf-8")).hexdigest()[:12], 16))


def heading(s: str, fallback: str = "") -> str:
    """見出しから番号・記号を除いて、問題文に使える語にする。"""
    s = clean(s)
    s = s.split("／")[-1]
    m = re.match(r"^【([^】]+)】\s*(.*)$", s)
    if m:
        s = m.group(2) or m.group(1)
    s = re.sub(r"\([a-z]\)|[①-⑳]|⚫", " ", s)
    s = re.sub(r"^[０-９0-9]+(－[０-９0-9]+)?[）．\s]+", "", s.strip())
    s = re.sub(r"^[ⅠⅡⅢⅣⅤⅥ]+\s*", "", s)
    s = re.sub(r"（[^）]*(冒頭|導入|見出し)[^）]*）", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if " " in s:
        s = s.split(" ")[-1]
    if s in ("表", "図") and m:
        s = m.group(1)
    return s or fallback


def topic_name(rows: list[dict]) -> str:
    subs = {clean(r["小項目"]) for r in rows}
    if len(subs) == 1 and next(iter(subs)):
        h = heading(next(iter(subs)))
        if h:
            return h
    mids = []
    for r in rows:
        m = heading(r["中項目"]) or heading(r["大項目"])
        if m not in mids:
            mids.append(m)
    return "及び".join(mids)


def load(n: int) -> tuple[list[dict], dict[str, dict], dict[str, str]]:
    ronten, maru, batsu = load_chapter(n)
    return ronten, {b["論点番号"]: b for b in batsu}, maru


def groups(ronten: list[dict]) -> list[list[dict]]:
    """中項目ごと。4論点に満たない中項目は、同じ大項目の隣の中項目とまとめる。"""
    out: list[list[dict]] = []
    cur_key = None
    for r in ronten:
        key = (r["大項目"], r["中項目"])
        if key != cur_key:
            out.append([])
            cur_key = key
        out[-1].append(r)
    merged: list[list[dict]] = []
    for g in out:
        if merged and (len(g) < 4 or len(merged[-1]) < 4) and g[0]["大項目"] == merged[-1][0]["大項目"]:
            merged[-1].extend(g)
        else:
            merged.append(g)
    return merged


def chunks(g: list[dict]) -> list[list[dict]]:
    """中項目の論点を、小項目がなるべく揃うよう順に4個ずつに分ける。端数は前の論点を再利用して4個にする。"""
    n = len(g)
    k = max(1, (n + 3) // 4)
    out = [g[i * 4:(i + 1) * 4] for i in range(k)]
    last = out[-1]
    if len(last) < 4:
        used = {r["論点番号"] for r in last}
        for r in reversed(g[: n - len(last)]):
            if len(last) == 4:
                break
            if r["論点番号"] not in used:
                last.insert(0, r)
                used.add(r["論点番号"])
    return out


def statement(r: dict, truth: bool, batsu: dict, maru: dict) -> str:
    rid = r["論点番号"]
    return batsu[rid]["誤文（×の設問文）"] if not truth else (maru.get(rid) or r["要点"])


def why(r: dict, truth: bool, batsu: dict) -> str:
    """記述1つの解説（正：手引きの該当箇所／誤：正しくは）。"""
    label = basis_label(r)
    if truth:
        return f"正しい。{label}の記述どおりです。"
    return f"誤り。{batsu[r['論点番号']]['正しくは']}（{label}）"


# 正答番号の偏りを防ぐ：これまでの正答番号の出現数を数え、少ない番号に正答を置く
POS_COUNT = {n: 0 for n in range(1, 6)}


def least_used(rnd: random.Random, allowed=range(1, 6)) -> int:
    allowed = list(allowed)
    low = min(POS_COUNT[n] for n in allowed)
    return rnd.choice([n for n in allowed if POS_COUNT[n] == low])


def make_seigo(qno: int, rows: list[dict], batsu: dict, maru: dict, rnd: random.Random) -> dict:
    can_false = [i for i, r in enumerate(rows) if r["論点番号"] in batsu]
    n_false = min(len(can_false), rnd.choice([1, 2, 2, 3]))
    false_idx = set(rnd.sample(can_false, n_false)) if n_false else set()
    truth = [i not in false_idx for i in range(4)]
    ans = tuple(truth)
    # 紛らわしい組み合わせ: 正答から1〜2か所だけ変えたもの
    pool = []
    for flips in list(combinations(range(4), 1)) + list(combinations(range(4), 2)):
        p = list(ans)
        for f in flips:
            p[f] = not p[f]
        pool.append(tuple(p))
    rnd.shuffle(pool)
    distract = []
    for p in pool:
        if p != ans and p not in distract:
            distract.append(p)
        if len(distract) == 4:
            break
    t = least_used(rnd)
    opts = distract[: t - 1] + [ans] + distract[t - 1 :]
    correct = t
    fmt = lambda p: "　".join(f"{LAB[i]} {SEI if p[i] else GO}" for i in range(4))  # noqa: E731
    stmts = [statement(r, truth[i], batsu, maru) for i, r in enumerate(rows)]
    exp_choices = []
    for n, p in enumerate(opts, start=1):
        if n == correct:
            continue
        bad = [f"{LAB[i]}を「{SEI if p[i] else GO}」としていますが、{LAB[i]}は{'正しい記述' if truth[i] else '誤った記述'}です"
               for i in range(4) if p[i] != truth[i]]
        exp_choices.append(f"{n}:" + "。".join(bad) + "。")
    return {
        "stem": f"{topic_name(rows)}に関する次の記述の正誤について、正しい組み合わせはどれか。",
        "statements": stmts,
        "choices": [fmt(p) for p in opts],
        "correct": correct,
        "truth": truth,
        "summary": f"正答は{correct}（{fmt(ans)}）。",
        "exp_choices": exp_choices,
    }


PAIRS = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]


def make_pair(qno: int, rows: list[dict], batsu: dict, maru: dict, rnd: random.Random) -> dict | None:
    can_false = [i for i, r in enumerate(rows) if r["論点番号"] in batsu]
    if len(can_false) < 2:
        return None
    false_idx = set(rnd.sample(can_false, 2))
    truth = [i not in false_idx for i in range(4)]
    ans = tuple(i for i in range(4) if truth[i])
    # 6通りのうち、正答以外の1つを外して5択にする（本試験と同じく a,b → c,d の順）
    k = PAIRS.index(ans)
    pos_of = {d: (k if PAIRS.index(d) < k else k + 1) for d in PAIRS if d != ans}
    t = least_used(rnd, sorted(set(pos_of.values())))
    drop = rnd.choice([d for d, v in pos_of.items() if v == t])
    opts = [p for p in PAIRS if p != drop]
    correct = opts.index(ans) + 1
    fmt = lambda p: f"（{LAB[p[0]]}、{LAB[p[1]]}）"  # noqa: E731
    stmts = [statement(r, truth[i], batsu, maru) for i, r in enumerate(rows)]
    exp_choices = []
    for n, p in enumerate(opts, start=1):
        if n == correct:
            continue
        wrong = [LAB[i] for i in p if not truth[i]]
        exp_choices.append(f"{n}:{'と'.join(wrong)}は誤った記述です。")
    return {
        "stem": f"{topic_name(rows)}に関する次の記述のうち、正しいものの組み合わせはどれか。",
        "statements": stmts,
        "choices": [fmt(p) for p in opts],
        "correct": correct,
        "truth": truth,
        "summary": f"正答は{correct}{fmt(ans)}。正しい記述は{LAB[ans[0]]}と{LAB[ans[1]]}です。",
        "exp_choices": exp_choices,
    }


def make_ayamari(qno: int, rows: list[dict], batsu: dict, maru: dict, rnd: random.Random) -> dict | None:
    """選択肢1〜5がそれぞれ記述。誤りは1つだけ。"""
    if len(rows) != 5:
        return None
    can_false = [i for i, r in enumerate(rows) if r["論点番号"] in batsu]
    if not can_false:
        return None
    f = rnd.choice(can_false)
    order = list(range(5))
    rnd.shuffle(order)
    t = least_used(rnd)
    j = order.index(f)
    order[j], order[t - 1] = order[t - 1], order[j]
    rows_o = [rows[i] for i in order]
    truth = [order[k] != f for k in range(5)]
    choices = [statement(r, truth[k], batsu, maru) for k, r in enumerate(rows_o)]
    correct = truth.index(False) + 1
    exp_choices = [f"{k + 1}:正しい記述です（{basis_label(r)}）。" for k, r in enumerate(rows_o) if truth[k]]
    return {
        "stem": f"{topic_name(rows)}に関する次の記述のうち、誤っているものはどれか。",
        "statements": [],
        "choices": choices,
        "correct": correct,
        "truth": truth,
        "rows": rows_o,
        "summary": f"正答は（{correct}）。（{correct}）の記述が誤りです。",
        "exp_choices": exp_choices,
    }


def main() -> int:
    errors: list[str] = []
    out_rows: list[dict] = []
    for n in CHAPTERS:
        out_rows += build_chapter(n, errors)
    finish(out_rows, errors)
    return 1 if errors else 0


def build_chapter(n: int, errors: list[str]) -> list[dict]:
    ronten, batsu, maru = load(n)
    out_rows: list[dict] = []
    used: set[str] = set()
    seq = 0
    for g in groups(ronten):
        for ch in chunks(g):
            seq += 1
            qno = n * 1000 + seq
            rnd = rng_for("|".join(r["論点番号"] for r in ch))
            kind = ["seigo", "seigo", "pair", "seigo", "ayamari"][seq % 5]
            q = None
            rows = ch
            if kind == "ayamari":
                extra = [r for r in g if r not in ch]
                if extra:
                    rows = ch + [rnd.choice(extra)]
                    q = make_ayamari(qno, rows, batsu, maru, rnd)
                    if q:
                        rows = q["rows"]
            if q is None and kind == "pair":
                q = make_pair(qno, ch, batsu, maru, rnd)
            if q is None:
                rows = ch
                q = make_seigo(qno, ch, batsu, maru, rnd)
                kind = "seigo"

            POS_COUNT[q["correct"]] += 1
            ids = [r["論点番号"] for r in rows]
            if len(set(ids)) != len(ids):
                errors.append(f"問{qno}: 同じ論点を2回使っている {ids}")
            if len(set(q["choices"])) != len(q["choices"]):
                errors.append(f"問{qno}: 選択肢が重複")
            used |= set(ids)

            # 正答の再計算（作り方と独立に、記述の正誤から数え直す）
            truth = q["truth"]
            if kind == "seigo":
                pats = [tuple(x.split(" ")[1] == SEI for x in c.split("　")) for c in q["choices"]]
                hits = [n + 1 for n, p in enumerate(pats) if list(p) == truth]
            elif kind == "pair":
                hits = [n + 1 for n, c in enumerate(q["choices"])
                        if {LAB.index(x) for x in re.findall(r"[abcd]", c)} == {i for i in range(4) if truth[i]}]
            else:
                hits = [n + 1 for n in range(5) if not truth[n]]
            if hits != [q["correct"]]:
                errors.append(f"問{qno}: 正答が1つに決まらない {hits}")

            # 解説
            if kind == "ayamari":
                lines = [f"（{k + 1}）{why(r, truth[k], batsu)}" for k, r in enumerate(rows)]
            else:
                lines = [f"{LAB[i]}　{why(r, truth[i], batsu)}" for i, r in enumerate(rows)]
            points = []
            for k, r in enumerate(rows):
                p = clean(r["出題の着眼点"])
                if not truth[k] and p and p not in points:
                    points.append(p)
            tags = ";".join(x for x in [rows[0]["章"], topic_name(rows)] if x)
            st = q["statements"] + [""] * (4 - len(q["statements"]))
            ch5 = q["choices"] + [""] * (5 - len(q["choices"]))
            out_rows.append({
                "question_no": str(qno),
                "title": topic_name(rows),
                "type": "single",
                "category": rows[0]["章"],
                "tags": tags,
                "stem": q["stem"],
                "preamble": "",
                "statement_a": st[0], "statement_b": st[1], "statement_c": st[2], "statement_d": st[3],
                "choice_1": ch5[0], "choice_2": ch5[1], "choice_3": ch5[2], "choice_4": ch5[3], "choice_5": ch5[4],
                "correct": str(q["correct"]),
                "explanation": "\n\n".join(lines),
                "explanation_summary": q["summary"],
                "explanation_correct": q["summary"] + "\n\n" + "\n\n".join(lines),
                "explanation_choices": ";".join(q["exp_choices"]),
                "explanation_point": "注意点：" + "／".join(points) if points else "",
            })

    missing = [r["論点番号"] for r in ronten if r["論点番号"] not in used]
    if missing:
        errors.append(f"使われていない論点: {missing}")
    return out_rows


def finish(out_rows: list[dict], errors: list[str]) -> None:
    for e in errors:
        print("NG", e)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER)
        w.writeheader()
        w.writerows({k: z2h(v) for k, v in row.items()} for row in out_rows)
    kinds = {}
    for row in out_rows:
        k = row["stem"].rsplit("、", 1)[-1]
        kinds[k] = kinds.get(k, 0) + 1
    print(f"書き出し: {OUT}（{len(out_rows)}問）", kinds)


if __name__ == "__main__":
    sys.exit(main())
