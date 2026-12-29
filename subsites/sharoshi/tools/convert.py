#!/usr/bin/env python3
"""原稿（data/src/<分野>.txt）から CSV（data/kakomon.csv・practice.csv・ichimon.csv・sentaku.csv）を作る。

  python3 tools/convert.py

原稿の書き方（README.md も参照）:

  @K1 標準                      択一式・過去問形式その1（K2・K3 はその2・その3）。水準は 基礎／標準／応用
  @P 標準                       択一式・実践演習
  Q 問題文（「正しいものはどれか。」か「誤っているものはどれか。」で終える）
  + 正しい記述 | 解説
  - 誤りの記述 | 解説
  S 根拠（条文番号・資料名と版。必須）

  @S1 標準                      選択式・過去問形式その1（@SP は選択式の実践演習）
  T 本文（空欄は［Ａ］〜［Ｅ］）
  A 正解の語句 / 誤りの語句 / 誤りの語句 / 誤りの語句     （B〜E も同じ）
  X 解説
  S 根拠

  ○ 正しい文 | 解説 | 根拠       一問一答
  × 誤りの文 | 解説 | 根拠

  R 判定 | 指摘の内容 | 直した内容 | 確認に使った資料     直前の問題の照合結果（判定は OK・修正・未確認）。
                                                          data/review_log.csv に1問1行で書き出す。R がない問題は「未確認」

択一式は「正しいもの」の問題なら + が1つ・- が4つ、「誤っているもの」の問題なら - が1つ・+ が4つ。
正解の位置（A〜E）は、回・一覧の中で偏らないよう、少ない位置から順に割り当てる（同じ位置が3問続かない）。
誤りの選択肢の並びは問題文から求めた値で決めるので、原稿を変えない限り毎回同じになる。
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "src"
DATA = ROOT / "data"
CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
FIELD_ORDER = [f["id"] for f in CFG["fields"]]
LETTERS = "ABCDE"
BLANKS = "ＡＢＣＤＥ"
LEVELS = ("基礎", "標準", "応用")


def h(s: str) -> int:
    return int(hashlib.md5(s.encode("utf-8")).hexdigest()[:8], 16)


def fail(msg: str) -> None:
    raise SystemExit(msg)


def parse(path: Path) -> dict:
    fid = path.stem
    if fid not in FIELD_ORDER:
        fail(f"{path.name}: ファイル名が site.json の分野 id ではありません")
    out = {"taku": [], "sentaku": [], "ichi": []}
    cur = None
    last = None
    for ln, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip()
        if not line or line.startswith("#"):
            continue
        where = f"{path.name}:{ln}"
        m = re.match(r"^@(K[1-3]|P|S[1-3]|SP)\s+(\S+)$", line)
        if m:
            kind, level = m.groups()
            if level not in LEVELS:
                fail(f"{where}: 水準は 基礎／標準／応用 のどれか")
            cur = {"kind": kind, "level": level, "field": fid, "where": where, "opts": [], "blanks": {}}
            (out["sentaku"] if kind.startswith("S") else out["taku"]).append(cur)
            last = cur
            continue
        tag, rest = line[0], line[1:].strip()
        if tag in "○×":
            parts = [p.strip() for p in rest.split("|")]
            if len(parts) != 3 or not all(parts):
                fail(f"{where}: 一問一答は「○ 文 | 解説 | 根拠」の形にしてください")
            out["ichi"].append({"field": fid, "answer": tag, "statement": parts[0], "exp": parts[1], "source": parts[2], "where": where})
            last = out["ichi"][-1]
            cur = None
            continue
        if tag == "R":
            parts = [p.strip() for p in rest.split("|")]
            if len(parts) != 4 or parts[0] not in ("OK", "修正", "未確認") or not parts[3]:
                fail(f"{where}: 照合結果は「R 判定（OK・修正・未確認） | 指摘の内容 | 直した内容 | 確認に使った資料」の形にしてください")
            if parts[0] == "修正" and not (parts[1] and parts[2]):
                fail(f"{where}: 判定が「修正」のときは、指摘の内容と直した内容を書いてください")
            if last is None or "review" in last:
                fail(f"{where}: R は問題1つにつき1行、問題のすぐあとに書いてください")
            last["review"] = parts
            continue
        if cur is None:
            fail(f"{where}: @K1・@P・@S1 などの行のあとに書いてください: {line[:30]}")
        if tag == "Q":
            cur["stem"] = rest
        elif tag in "+-" and not cur["kind"].startswith("S"):
            parts = [p.strip() for p in rest.split("|")]
            if len(parts) != 2 or not all(parts):
                fail(f"{where}: 選択肢は「+ 記述 | 解説」の形にしてください")
            cur["opts"].append((tag == "+", parts[0], parts[1]))
        elif tag == "S":
            cur["source"] = rest
        elif tag == "T":
            cur["text"] = rest
        elif tag == "X" and cur["kind"].startswith("S"):
            cur["exp"] = rest
        elif tag in "ABCDE" and cur["kind"].startswith("S"):
            words = [w.strip() for w in rest.split("/")]
            if len(words) != 4 or not all(words):
                fail(f"{where}: 空欄の語句は「{tag} 正解 / 誤り / 誤り / 誤り」の4つにしてください")
            cur["blanks"][tag] = words
        else:
            fail(f"{where}: 読めない行です: {line[:40]}")
    return out


def check_taku(q: dict) -> None:
    w = q["where"]
    if not q.get("stem") or not q.get("source"):
        fail(f"{w}: 問題文（Q）と根拠（S）が必要です")
    if len(q["opts"]) != 5:
        fail(f"{w}: 選択肢は5つにしてください（{len(q['opts'])}つ）")
    n_true = sum(1 for t, _, _ in q["opts"] if t)
    if q["stem"].endswith("正しいものはどれか。"):
        q["type"] = "正"
        if n_true != 1:
            fail(f"{w}: 「正しいもの」の問題は + を1つにしてください（{n_true}つ）")
    elif q["stem"].endswith("誤っているものはどれか。"):
        q["type"] = "誤"
        if n_true != 4:
            fail(f"{w}: 「誤っているもの」の問題は - を1つにしてください（+ が{n_true}つ）")
    else:
        fail(f"{w}: 問題文は「正しいものはどれか。」か「誤っているものはどれか。」で終えてください")


def check_sentaku(q: dict) -> None:
    w = q["where"]
    if not q.get("text") or not q.get("exp") or not q.get("source"):
        fail(f"{w}: 本文（T）・解説（X）・根拠（S）が必要です")
    marks = re.findall(r"［([ＡＢＣＤＥ])］", q["text"])
    if marks != list(BLANKS):
        fail(f"{w}: 本文の空欄は［Ａ］〜［Ｅ］を1つずつ順に置いてください（{''.join(marks)}）")
    if sorted(q["blanks"]) != list(LETTERS):
        fail(f"{w}: 空欄A〜Eの語句をすべて書いてください")
    words = [x for v in q["blanks"].values() for x in v]
    dup = [x for x, c in Counter(words).items() if c > 1]
    if dup:
        fail(f"{w}: 語群の中で同じ語句が重なっています: {dup}")


def place(qs: list[dict], label: str) -> None:
    """正解の位置を割り当てる。少ない位置から順に使い、同じ位置が3問続かないようにする。"""
    cnt = Counter()
    hist: list[int] = []
    for q in qs:
        cands = [i for i in range(5) if not (len(hist) >= 2 and hist[-1] == hist[-2] == i)]
        low = min(cnt[i] for i in cands)
        cands = [i for i in cands if cnt[i] == low]
        pos = cands[h(q.get("stem", "") + q["field"]) % len(cands)]
        cnt[pos] += 1
        hist.append(pos)
        key = [x for x in q["opts"] if x[0] == (q["type"] == "正")][0]
        others = sorted([x for x in q["opts"] if x is not key], key=lambda x: h(x[1]))
        others.insert(pos, key)
        q["placed"] = others
        q["ans"] = pos + 1


def taku_row(q: dict) -> dict:
    opts = q["placed"]
    exp = [f"正解は{LETTERS[q['ans'] - 1]}です。"]
    for i, (t, text, e) in enumerate(opts):
        exp.append(f"{LETTERS[i]} {'正しい' if t else '誤り'}。{e}")
    row = {"field": q["field"], "level": q["level"], "stem": q["stem"]}
    for i, (_, text, _) in enumerate(opts):
        row[f"opt{i + 1}"] = text
    row.update({"ans": str(q["ans"]), "explanation": " ".join(exp), "source": q["source"]})
    return row


def main() -> None:
    files = sorted(SRC.glob("*.txt"), key=lambda p: FIELD_ORDER.index(p.stem) if p.stem in FIELD_ORDER else 99)
    taku, sentaku, ichi = [], [], []
    for p in files:
        d = parse(p)
        taku += d["taku"]; sentaku += d["sentaku"]; ichi += d["ichi"]
    for q in taku:
        check_taku(q)
    for q in sentaku:
        check_sentaku(q)

    # 過去問形式（択一式）：本番と同じ科目の並び・問題数に組み立てる
    blocks = CFG["takuitsuBlocks"]
    kako_rows = []
    for s in (1, 2, 3):
        qs = [q for q in taku if q["kind"] == f"K{s}"]
        if not qs:
            continue
        pool = {f: [q for q in qs if q["field"] == f] for f in FIELD_ORDER}
        ordered = []
        for b in blocks:
            for part in b["parts"]:
                f, n = part["field"], part["count"]
                take, pool[f] = pool[f][:n], pool[f][n:]
                if len(take) < n:
                    print(f"【未完成】その{s} {b['name']}：{f} が {len(take)}/{n}問", file=sys.stderr)
                ordered += take
        left = [q for v in pool.values() for q in v]
        if left:
            fail(f"その{s}：配分より多い問題があります: {[q['where'] for q in left]}")
        place(ordered, f"その{s}")
        for no, q in enumerate(ordered, 1):
            kako_rows.append({"set": str(s), "no": str(no), **taku_row(q)})
            q["key"] = (f"過去問形式（択一式）", f"その{s} 問{no}（{q['field']}）")

    prac = [q for q in taku if q["kind"] == "P"]
    prac.sort(key=lambda q: FIELD_ORDER.index(q["field"]))
    place(prac, "実践演習")
    prac_rows = [{"no": str(i), **taku_row(q)} for i, q in enumerate(prac, 1)]
    for i, q in enumerate(prac, 1):
        q["key"] = ("実践演習（択一式）", f"第{i}問（{q['field']}）")

    s_rows = []
    for s, kind in ((0, "SP"), (1, "S1"), (2, "S2"), (3, "S3")):
        qs = [q for q in sentaku if q["kind"] == kind]
        order = CFG["sentakuOrder"]
        qs.sort(key=lambda q: order.index(q["field"]) if q["field"] in order else 99)
        for no, q in enumerate(qs, 1):
            row = {"set": str(s), "no": str(no), "field": q["field"], "level": q["level"], "text": q["text"]}
            for L in LETTERS:
                row[L] = " / ".join(q["blanks"][L])
            row.update({"explanation": q["exp"], "source": q["source"]})
            s_rows.append(row)
            q["key"] = ("実践演習（選択式）" if s == 0 else "過去問形式（選択式）",
                        f"第{no}問（{q['field']}）" if s == 0 else f"その{s} 問{no}（{q['field']}）")

    review = []

    def rv(kind: str, key: str, q: dict) -> None:
        r = q.get("review") or ["未確認", "", "", ""]
        review.append({"種別": kind, "問題の番号またはid": key, "判定": r[0], "指摘の内容": r[1],
                       "直した内容": r[2], "確認に使った資料": r[3]})

    i_rows = []
    seen = Counter()
    for q in ichi:
        seen[q["field"]] += 1
        exp = q["exp"]
        want = "正しい記述です。" if q["answer"] == "○" else "誤りです。"
        if not exp.startswith(want):
            exp = want + exp
        i_rows.append({"id": f"{q['field']}-{seen[q['field']]:03d}", "field": q["field"], "answer": q["answer"],
                       "statement": q["statement"], "explanation": exp, "source": q["source"]})
        q["key"] = ("一問一答", i_rows[-1]["id"])
    for q in taku:
        if "key" in q:
            rv(*q["key"], q)
    for q in sentaku:
        if "key" in q:
            rv(*q["key"], q)
    for q in ichi:
        rv(*q["key"], q)

    def dump(name: str, rows: list[dict], cols: list[str]) -> None:
        with open(DATA / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    opt_cols = [f"opt{i}" for i in range(1, 6)]
    dump("kakomon.csv", kako_rows, ["set", "no", "field", "level", "stem", *opt_cols, "ans", "explanation", "source"])
    dump("practice.csv", prac_rows, ["no", "field", "level", "stem", *opt_cols, "ans", "explanation", "source"])
    dump("sentaku.csv", s_rows, ["set", "no", "field", "level", "text", *LETTERS, "explanation", "source"])
    dump("ichimon.csv", i_rows, ["id", "field", "answer", "statement", "explanation", "source"])
    # 年度別の過去問ページ（data/past_exams.json）の数値・論点の照合の記録も1ページ1行で残す
    past = json.loads((DATA / "past_exams.json").read_text(encoding="utf-8"))
    for y in past["years"]:
        what = "試験日・法令の基準日・受験申込者数・受験者数・受験率・合格者数・合格率・合格基準（総得点・科目の基準点・平均点）・補正の有無を照合"
        if y["topics"]:
            what += "。出題の論点は公開された試験問題を読んで要約（問題文・選択肢は転載しない）"
        review.append({"種別": "年度別の過去問ページ", "問題の番号またはid": f"kakomon/{y['slug']}/（{y['nendo']}・{y['kai']}）",
                       "判定": "OK", "指摘の内容": f"{what}（{past['checked']}確認）", "直した内容": "",
                       "確認に使った資料": "／".join(f"{t} {u}" for t, u in y["sources"])})
    dump("review_log.csv", review, ["種別", "問題の番号またはid", "判定", "指摘の内容", "直した内容", "確認に使った資料"])
    c = Counter(r["判定"] for r in review)
    print(f"照合：OK {c['OK']}・修正 {c['修正']}・未確認 {c['未確認']}")
    print(f"過去問形式（択一式）{len(kako_rows)}問・実践演習 {len(prac_rows)}問・選択式 {len(s_rows)}問・一問一答 {len(i_rows)}問")


if __name__ == "__main__":
    main()
