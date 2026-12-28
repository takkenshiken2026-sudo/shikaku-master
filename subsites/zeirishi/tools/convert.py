#!/usr/bin/env python3
"""問題の原稿（data/src/<分野>.txt）から CSV を作る。

  python3 tools/convert.py      # data/src → data/ichimon.csv・practice.csv・kakomon.csv・review_log.csv

原稿の書き方（1問は空行で区切る。行頭の記号で項目を表す）

  @P 標準          実践演習（水準：基礎／標準／応用）
  @K 応用          過去問形式
  @N               選択肢の並びを書いたとおりに固定する（金額を小さい順に並べた問題など）
  Q 問題文          2行目以降は行頭を全角空白か半角空白2つにして続ける
  + 正しい選択肢
  - 誤りの選択肢（3つ）
  E 解説（「正解は○です。」は自動で付ける。選択肢の番号は書かない）
  S 根拠（資料の名称・版・項番号。必須）
  R 判定|指摘の内容|直した内容|確認に使った資料     照合の記録（必須。判定は OK／修正／未確認）

  ○ 正しい文 | 解説 | 根拠                      一問一答
  × 誤りの文 | 解説 | 根拠
  R 判定|指摘の内容|直した内容|確認に使った資料     （一問一答の直後に書く）

正解の位置は、分野ごとに1〜4が均等になり、同じ番号が3問以上続かないよう割り振る（乱数の種は固定）。
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "src"
OUT = ROOT / "data"
CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
FIELD_ORDER = [f["id"] for f in CFG["fields"]]
FIELD_GRADE = {f["id"]: int(f.get("grade", 1)) for f in CFG["fields"]}
GRADE_NAME = {1: "簿記論", 2: "財務諸表論", 3: "法人税法", 4: "所得税法", 5: "相続税法", 6: "国税徴収法", 7: "住民税", 8: "事業税", 9: "固定資産税", 10: "酒税法"}
VERDICTS = ("OK", "修正", "未確認")


def blocks(text: str) -> list[list[str]]:
    out, cur = [], []
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        if not line.strip():
            if cur:
                out.append(cur)
                cur = []
            continue
        if line.startswith(("　", "  ")) and cur:
            cur[-1] += "\n" + line.strip()
        else:
            cur.append(line.rstrip())
    if cur:
        out.append(cur)
    return out


def parse(fid: str, text: str) -> tuple[list[dict], list[dict]]:
    choice, ichi = [], []
    for b in blocks(text):
        if b[0][0] in "○×":
            q = None
            for line in b:
                if line[0] in "○×":
                    parts = [x.strip() for x in line[1:].split("|")]
                    if len(parts) != 3 or not all(parts):
                        raise SystemExit(f"{fid}: 一問一答の書き方が不正: {line[:40]}")
                    q = {"field": fid, "answer": line[0], "statement": parts[0], "explanation": parts[1], "source": parts[2], "review": None}
                    ichi.append(q)
                elif line.startswith("R "):
                    q["review"] = line[2:]
                else:
                    raise SystemExit(f"{fid}: 一問一答の行が不正: {line[:40]}")
            continue
        q = {"field": fid, "fixed": False, "right": None, "wrong": [], "stem": "", "exp": "", "source": "", "review": None}
        for line in b:
            tag, body = line[:2], line[2:].strip()
            if line.startswith("@P") or line.startswith("@K"):
                q["kind"] = "P" if line[1] == "P" else "K"
                q["level"] = line[2:].strip()
            elif line.startswith("@N"):
                q["fixed"] = True
            elif tag == "Q ":
                q["stem"] = body
            elif tag == "+ ":
                q["right"] = body
                q.setdefault("order", []).append(("+", body))
            elif tag == "- ":
                q["wrong"].append(body)
                q.setdefault("order", []).append(("-", body))
            elif tag == "E ":
                q["exp"] = body
            elif tag == "S ":
                q["source"] = body
            elif tag == "R ":
                q["review"] = body
            else:
                raise SystemExit(f"{fid}: 行が不正: {line[:50]}")
        if "kind" not in q or not q["right"] or len(q["wrong"]) != 3 or not q["stem"] or not q["exp"] or not q["source"]:
            raise SystemExit(f"{fid}: 問題が不完全です: {q['stem'][:40]}")
        choice.append(q)
    return choice, ichi


def assign(qs: list[dict], seed: str) -> None:
    """正解の位置（1〜4）を割り振り、選択肢を並べる。"""
    rnd = random.Random(seed)
    cnt = {k: 0 for k in range(1, 5)}
    hist: list[int] = []
    for q in qs:
        if q["fixed"]:
            pos = [i for i, (m, _) in enumerate(q["order"], 1) if m == "+"][0]
        else:
            cands = [k for k in range(1, 5) if not (len(hist) >= 2 and hist[-1] == hist[-2] == k)]
            low = min(cnt[k] for k in cands)
            pool = [k for k in cands if cnt[k] == low]
            pos = rnd.choice(pool)
        cnt[pos] += 1
        hist.append(pos)
        if q["fixed"]:
            opts = [t for _, t in q["order"]]
        else:
            w = q["wrong"][:]
            rnd.shuffle(w)
            opts = w[: pos - 1] + [q["right"]] + w[pos - 1:]
        q["ans"] = pos
        q["opts"] = opts


def review_row(kind: str, key: str, r: str | None, fallback_src: str) -> list[str]:
    if not r:
        raise SystemExit(f"{kind} {key} に照合の記録（R 行）がありません")
    parts = [x.strip() for x in r.split("|")]
    while len(parts) > 4 and not parts[-1]:
        parts.pop()
    parts += [""] * (4 - len(parts))
    if len(parts) != 4 or parts[0] not in VERDICTS:
        raise SystemExit(f"{kind} {key} の R 行が不正です: {r[:60]}")
    v, note, fix, src = parts
    return [kind, key, v, note, fix, src or fallback_src]


def main() -> None:
    prac, mock, ichi = [], [], []
    for fid in FIELD_ORDER:
        f = SRC / f"{fid}.txt"
        if not f.exists():
            continue
        c, i = parse(fid, f.read_text(encoding="utf-8"))
        p = [q for q in c if q["kind"] == "P"]
        k = [q for q in c if q["kind"] == "K"]
        assign(p, f"{fid}-P")
        assign(k, f"{fid}-K")
        prac += p
        mock += k
        ichi += i
    log = []
    head = ["no", "field", "level", "stem", "a", "b", "c", "d", "opt1", "opt2", "opt3", "opt4", "ans", "explanation", "source"]
    rows = []
    n = {g: 0 for g in GRADE_NAME}
    for q in prac:
        g = FIELD_GRADE[q["field"]]
        n[g] += 1
        no = n[g] + 1000 * (g - 1)
        rows.append([no, q["field"], q["level"], q["stem"], "", "", "", "", *q["opts"], q["ans"], f"正解は{q['ans']}です。{q['exp']}", q["source"]])
        log.append(review_row(f"実践演習（{GRADE_NAME[g]}）", str(n[g]), q["review"], q["source"]))
    with open(OUT / "practice.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    rows = []
    n = {g: 0 for g in GRADE_NAME}
    for q in mock:
        g = FIELD_GRADE[q["field"]]
        n[g] += 1
        rows.append([g, n[g], q["field"], q["level"], q["stem"], "", "", "", "", *q["opts"], q["ans"], f"正解は{q['ans']}です。{q['exp']}", q["source"]])
        log.append(review_row(f"過去問形式（{GRADE_NAME[g]}）", str(n[g]), q["review"], q["source"]))
    with open(OUT / "kakomon.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["set"] + head)
        w.writerows(rows)
    rows = []
    seq: dict[str, int] = {}
    for q in ichi:
        seq[q["field"]] = seq.get(q["field"], 0) + 1
        qid = f"{q['field']}-{seq[q['field']]:03d}"
        rows.append([qid, q["field"], q["answer"], q["statement"], q["explanation"], q["source"]])
        log.append(review_row(f"一問一答（{GRADE_NAME[FIELD_GRADE[q['field']]]}）", qid, q["review"], q["source"]))
    with open(OUT / "ichimon.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "field", "answer", "statement", "explanation", "source"])
        w.writerows(rows)
    with open(OUT / "review_log.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["種別", "問題の番号またはid", "判定", "指摘の内容", "直した内容", "確認に使った資料"])
        w.writerows(log)
    v = {k: sum(1 for r in log if r[2] == k) for k in VERDICTS}
    print(f"一問一答 {len(ichi)} / 実践演習 {len(prac)} / 過去問形式 {len(mock)}　照合：OK {v['OK']}・修正 {v['修正']}・未確認 {v['未確認']}")


if __name__ == "__main__":
    main()
