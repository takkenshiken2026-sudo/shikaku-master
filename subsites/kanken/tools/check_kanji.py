#!/usr/bin/env python3
"""問題データの検査（公開前に実行する）。

tools/make_refs.py で作った参照データ（tools/ref/*.json）を使い、data/*.csv を次の点で検査する。

1. 範囲：問題に出てくる漢字が、その級までの漢字（級別漢字表）に入っているか
2. 読み：読み・書き取りの問題の「語」と「読み」が、常用漢字表の音訓の組み合わせで説明できるか
   （連濁・促音化は許す。熟字訓など1字ずつに分けられない語は reading_ok.txt に書いて除外する）
3. 段階：使っている読みが、文部科学省の割り振り表で「高等学校」の段階になっていないか（3級以下）
4. 正解の偏り：分野ごとに正解番号が偏っていないか、同じ番号が4問以上続いていないか

  python3 tools/check_kanji.py
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "tools" / "ref"
DATA = ROOT / "data"
CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
FIELD_GRADE = {f["id"]: int(f["grade"]) for f in CFG["fields"]}
FIELD_SLUG = {f["id"]: f["slug"] for f in CFG["fields"]}

GRADE_KEYS = ["10級", "9級", "8級", "7級", "6級", "5級", "4級", "3級", "準2級", "2級"]
GRADE_POS = {10: 0, 9: 1, 8: 2, 7: 3, 6: 4, 5: 5, 4: 6, 3: 7, 25: 8, 2: 9}


def kata2hira(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def load_refs():
    if not (REF / "joyo.json").exists():
        raise SystemExit("参照データがありません。先に python3 tools/make_refs.py を実行してください。")
    joyo = json.loads((REF / "joyo.json").read_text(encoding="utf-8"))
    onkun = json.loads((REF / "onkun.json").read_text(encoding="utf-8"))
    kyu = json.loads((REF / "kyubetsu.json").read_text(encoding="utf-8"))
    return joyo, onkun, kyu


JOYO, ONKUN, KYU = load_refs()
# 常用漢字表から取り出せなかった字（2級の字。字体の注記が特殊なため）
for c, rs in {"升": ["ショウ", "ます"], "朕": ["チン"], "叱": ["シツ", "しかる"], "填": ["テン"], "頬": ["ほお"], "剥": ["ハク", "はがす", "はぐ", "はがれる", "はげる"]}.items():
    JOYO.setdefault(c, {"r": rs, "ex": []})


def allowed_chars(grade: int) -> set[str]:
    """その級までに出題される漢字。"""
    return set("".join(KYU[g] for g in GRADE_KEYS[: GRADE_POS[grade] + 1]))


def grade_of(c: str) -> str | None:
    for g in GRADE_KEYS:
        if c in KYU[g]:
            return g
    return None


VOICE = str.maketrans("かきくけこさしすせそたちつてとはひふへほ", "がぎぐげござじずぜぞだぢづでどばびぶべぼ")
SEMI = str.maketrans("はひふへほ", "ぱぴぷぺぽ")


def variants(r: str, first: bool, last: bool) -> set[str]:
    out = {r}
    if not first:
        out.add(r[0].translate(VOICE) + r[1:])
        out.add(r[0].translate(SEMI) + r[1:])
        if r[0] == "ち":
            out.add("じ" + r[1:])
        if r[0] == "つ":
            out.add("ず" + r[1:])
    if not last and r[-1] in "つちくき" and len(r) >= 2:
        out.add(r[:-1] + "っ")
    return out


def readings(c: str) -> list[tuple[str, str]]:
    """（ひらがなの読み, 元の表記）の一覧。訓読みは語幹（送り仮名を除いた部分）も候補にする。"""
    if c == "々":
        return []
    out = []
    for r in JOYO.get(c, {}).get("r", []):
        h = kata2hira(r)
        out.append((h, r))
        if r == h:  # 訓読み
            for n in range(1, len(h)):
                out.append((h[:n], r))
    return out


def segment(word: str, reading: str) -> list[list[tuple[str, str, str]]]:
    """語を1字ずつの読みに分ける（候補をすべて返す）。各要素は（字, 使った読み, 元の音訓）。"""
    word = word.replace("々", "")  # 踊り字は前の字の繰り返しとして別に扱う
    res: list[list[tuple[str, str, str]]] = []

    def rec(i: int, j: int, acc: list):
        if i == len(word):
            if j == len(reading):
                res.append(list(acc))
            return
        c = word[i]
        if not re.match(r"[\u4e00-\u9fff]", c):
            if reading[j:j + 1] == c:
                rec(i + 1, j + 1, acc)
            return
        for h, orig in readings(c):
            for v in variants(h, i == 0, i == len(word) - 1):
                if reading.startswith(v, j):
                    acc.append((c, v, orig))
                    rec(i + 1, j + len(v), acc)
                    acc.pop()

    rec(0, 0, [])
    return res


def stage(c: str, orig: str) -> str:
    return ONKUN.get(c, {}).get(orig, "?")


def check_reading(word: str, reading: str, grade: int) -> tuple[bool, str]:
    """語の読みを確かめる。（よいか, 説明）"""
    segs = segment(word, reading)
    if not segs:
        return False, "常用漢字表の音訓の組み合わせで説明できません"
    if 3 <= grade <= 10:  # 3級以下（id 3〜10）。準1級(15)・準2級(25)・2級(2)・1級(1)は高校の読みも範囲
        ok = [s for s in segs if all(stage(c, o) != "高" for c, _, o in s)]
        if not ok:
            s = segs[0]
            return False, "高等学校の段階の読みを含みます: " + "・".join(f"{c}={o}({stage(c, o)})" for c, _, o in s)
        segs = ok
    if 5 <= grade <= 10:  # 5級以下は、小学校で習う字の小学校の段階の読みに限る（このサイトの方針）
        # 「?」は参照データ（音訓表のPDFから作った onkun.json）に段階が載っていない読み。確かめられないので通す
        ok = [s for s in segs if all(stage(c, o) in ("小", "?") for c, _, o in s)]
        if not ok:
            s = segs[0]
            return False, "中学校の段階の読みを含みます（5級以下は小学校の段階の読みだけ）: " + "・".join(f"{c}={o}({stage(c, o)})" for c, _, o in s)
        segs = ok
    s = segs[0]
    return True, "・".join(f"{c}={o}({stage(c, o)})" for c, _, o in s)


def read_csv(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def kanji_in(s: str) -> list[str]:
    return re.findall(r"[\u4e00-\u9fff]", s)


def load_ok() -> set[str]:
    p = DATA / "reading_ok.txt"
    if not p.exists():
        return set()
    return {l.split("#")[0].strip() for l in p.read_text(encoding="utf-8").splitlines() if l.split("#")[0].strip()}


def main() -> None:
    ichi, prac, mock = read_csv("ichimon.csv"), read_csv("practice.csv"), read_csv("kakomon.csv")
    reading_ok = load_ok()
    errs, warns = [], []
    # 1. 範囲
    for kind, rows, cols in (("一問一答", ichi, ["statement"]), ("実践演習", prac, ["stem", "opt1", "opt2", "opt3", "opt4"]),
                             (KAKO := "過去問形式", mock, ["stem", "opt1", "opt2", "opt3", "opt4"])):
        for r in rows:
            g = FIELD_GRADE[r["field"]]
            allow = allowed_chars(g)
            lab = f"{kind} {r.get('id') or r.get('no')}"
            for col in cols:
                text = r[col]
                if FIELD_SLUG[r["field"]] in ("bushu", "hitsujun-kakusu"):
                    # 部首や筆画の形（亻・广・乚など）は漢字としては検査しない。問題文は、問う字（key、一問一答は「漢字「X」」）だけを検査する
                    if col.startswith("opt"):
                        continue
                    m = re.search(r"漢字「(.)」", text)
                    text = r.get("key") or (m.group(1) if m else "")
                    strict = True
                else:
                    # エラーにする部分：問題文・正解の選択肢・一問一答の○の文・×の文の最後の「」（誤りとして示す部分）以外
                    strict = col == "stem" or (col.startswith("opt") and col == "opt" + r.get("ans", ""))
                    if col == "statement":
                        if r.get("answer") == "○":
                            strict = True
                        else:
                            i = text.rfind("「")
                            body = text[:i] if i >= 0 else text
                            for c in kanji_in(body):
                                if c in JOYO and c not in allow:
                                    errs.append(f"{lab}: 「{c}」は{grade_of(c)}の字です（×の文の、誤りとして示す部分以外）")
                for c in kanji_in(text):
                    if c not in JOYO:
                        errs.append(f"{lab}: 「{c}」は常用漢字ではありません（{col}）")
                    elif c not in allow:
                        # 問題文・正解に上の級の字があればエラー。誤りの選択肢・誤りとして示す字は警告にとどめる
                        (errs if strict else warns).append(
                            f"{lab}: 「{c}」は{grade_of(c)}の字です（{col}）")
    # 2・3. 読み（読み・書き取り・同音同訓異字の問題は reading 列で照合する）
    for kind, rows in (("実践演習", prac), ("過去問形式", mock)):
        for r in rows:
            if not r.get("reading"):
                continue
            g = FIELD_GRADE[r["field"]]
            word = r["opt" + r["ans"]] if FIELD_SLUG[r["field"]] in ("kakitori", "okurigana") else r["key"]
            lab = f"{kind} {r['no']}（{word}＝{r['reading']}）"
            if f"{word}={r['reading']}" in reading_ok:
                continue
            ok, msg = check_reading(word, r["reading"], g)
            if not ok:
                errs.append(f"{lab}: {msg}")
    # 4. 正解番号の偏り
    for kind, rows in (("実践演習", prac), ("過去問形式", mock)):
        for fid in FIELD_GRADE:
            seq = [r["ans"] for r in sorted((r for r in rows if r["field"] == fid), key=lambda r: int(r["no"]))]
            if not seq:
                continue
            cnt = Counter(seq)
            lo, hi = min(cnt.get(str(k), 0) for k in range(1, 5)), max(cnt.values())
            if len(seq) >= 8 and hi - lo > max(2, len(seq) // 8):
                errs.append(f"{kind} {fid}: 正解番号が偏っています {dict(sorted(cnt.items()))}")
            run = 1
            for a, b in zip(seq, seq[1:]):
                run = run + 1 if a == b else 1
                if run >= 4:
                    errs.append(f"{kind} {fid}: 正解番号 {a} が4問以上続いています")
                    break
    for r in ichi:
        pass
    by_f = Counter((r["field"], r["answer"]) for r in ichi)
    for fid in FIELD_GRADE:
        o, x = by_f.get((fid, "○"), 0), by_f.get((fid, "×"), 0)
        if o + x and abs(o - x) > 2:
            warns.append(f"一問一答 {fid}: ○{o}・×{x} で偏っています")
    if warns:
        print("【警告】")
        print("\n".join("  " + w for w in warns))
    if errs:
        print("【エラー】")
        print("\n".join("  " + e for e in errs))
        sys.exit(1)
    print(f"検査OK：一問一答 {len(ichi)}問・実践演習 {len(prac)}問・過去問形式 {len(mock)}問")


if __name__ == "__main__":
    main()
