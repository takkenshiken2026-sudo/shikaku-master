#!/usr/bin/env python3
"""正解番号の偏りをならす（実践演習・過去問形式の CSV を書き換える）。

科目ごと（過去問形式は回ごと・科目ごと）に、正解番号の数をそろえ、同じ番号が3問以上続かないように、
正解の選択肢を目標の位置の選択肢と入れ替える。解説の先頭の「正解は{n}」も合わせて直す。

- 選択肢がすべて数字で始まるもの（数値・年齢・人数など）は、小さい順の並びを崩さないため動かさない。
- 解説の中では、ほかの選択肢を番号で指さないこと（入れ替えると合わなくなるため）。
  番号で指している解説（「選択肢3は」「1は誤り」など）が見つかった場合は中止する。

  python3 tools/rebalance.py data/kakomon_h01.csv data/practice_h01.csv
"""
from __future__ import annotations

import csv
import random
import re
import sys
from pathlib import Path

KEYS = "12345"


def fixed(r: dict) -> bool:
    return all(re.match(r"^[0-9０-９]", r[f"opt{k}"]) for k in KEYS)


def plan(rows: list[dict], seed: str) -> list[str]:
    rnd = random.Random(seed)
    n = len(rows)
    for _ in range(20000):
        seq = []
        cnt = {k: 0 for k in KEYS}
        ok = True
        for i, r in enumerate(rows):
            if fixed(r):
                a = r["ans"]
            else:
                cap = -(-n // 5)
                cands = [k for k in KEYS if cnt[k] < cap and not (len(seq) >= 2 and seq[-1] == seq[-2] == k)]
                if not cands:
                    ok = False
                    break
                a = rnd.choice(cands)
            if len(seq) >= 2 and seq[-1] == seq[-2] == a:
                ok = False
                break
            seq.append(a)
            cnt[a] += 1
        if ok and max(cnt.values()) - min(cnt.values()) <= 1:
            return seq
    raise SystemExit(f"{seed}: 配置が見つかりません")


def main() -> None:
    for name in sys.argv[1:]:
        path = Path(name)
        with open(path, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fields = reader.fieldnames
            rows = list(reader)
        for r in rows:
            if re.search(r"(選択肢[1-5１-５]|(?<![0-9])[1-5]は(?:誤|正|適|不))", r["explanation"]):
                raise SystemExit(f"{path.name} {r['no']}: 解説がほかの選択肢を番号で指しています")
        groups: dict[tuple, list[dict]] = {}
        for r in rows:
            groups.setdefault((r.get("set", ""), r["field"]), []).append(r)
        for key, rs in groups.items():
            rs.sort(key=lambda r: int(r["no"]))
            seq = plan(rs, f"{path.name}-{key}")
            for r, t in zip(rs, seq):
                a = r["ans"]
                if a == t:
                    continue
                r[f"opt{a}"], r[f"opt{t}"] = r[f"opt{t}"], r[f"opt{a}"]
                if not r["explanation"].startswith(f"正解は{a}"):
                    raise SystemExit(f"{path.name} {r['no']}: 解説が「正解は{a}」で始まっていません")
                r["explanation"] = f"正解は{t}" + r["explanation"][len(f"正解は{a}"):]
                r["ans"] = t
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"{path.name}: 書き換えました")


if __name__ == "__main__":
    main()
