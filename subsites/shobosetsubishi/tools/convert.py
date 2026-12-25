#!/usr/bin/env python3
"""問題の原稿（data/src/*.py）から data/*.csv を作る。

  python3 tools/convert.py

- data/src/<区分>_kai<回>.py … 過去問形式（1回分。並びは本番と同じ）
- data/src/<区分>_practice.py … 実践演習
- data/src/<区分>_ichimon.py … 一問一答
- data/src/<区分>_kanbetsu.py … 実技（鑑別等）の記述問題（図は figures/*.svg）
区分の id は site.json の grades（乙種第6類＝16、slug otsu6）。

照合の記録（data/review_log.csv）は手で書く（このスクリプトは問題の一覧との突き合わせだけを行い、記録のない問題・記録が余っている問題を知らせる）。
CSV の本文には半角カンマ・半角の二重引用符を使わない（使っていればエラー）。
"""
from __future__ import annotations

import csv
import importlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "src"
DATA = ROOT / "data"
CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
SLUG2ID = {g["slug"]: int(g["id"]) for g in CFG["grades"]}

sys.path.insert(0, str(SRC))


def check_text(where: str, *texts: str) -> None:
    for t in texts:
        if "," in t or '"' in t:
            raise SystemExit(f"{where}: 半角カンマか半角の二重引用符があります: {t[:40]}")


def main() -> None:
    kako, prac, ichi, kanb = [], [], [], []
    for slug, gid in SLUG2ID.items():
        for p in sorted(SRC.glob(f"{slug}_kai*.py")):
            kai = int(re.search(r"_kai(\d+)\.py$", p.name).group(1))
            mod = importlib.import_module(p.stem)
            for no, (field, level, key, stem, opts, ans, exp, src) in enumerate(mod.Q, 1):
                check_text(f"{p.name} 問{no}", key, stem, *opts, exp, src)
                kako.append([gid, kai, no, field, level, key, stem, *opts, ans, exp, src])
        p = SRC / f"{slug}_practice.py"
        if p.exists():
            mod = importlib.import_module(p.stem)
            base = len([r for r in prac if r[0] == gid])
            for i, (field, level, key, stem, opts, ans, exp, src) in enumerate(mod.Q, 1):
                check_text(f"{p.name} 第{i}問", key, stem, *opts, exp, src)
                prac.append([gid, base + i, field, level, key, stem, *opts, ans, exp, src])
        p = SRC / f"{slug}_ichimon.py"
        if p.exists():
            mod = importlib.import_module(p.stem)
            for (qid, field, answer, st, exp, src) in mod.Q:
                check_text(f"{p.name} {qid}", st, exp, src)
                ichi.append([qid, field, answer, st, exp, src])
        p = SRC / f"{slug}_kanbetsu.py"
        if p.exists():
            mod = importlib.import_module(p.stem)
            for no, (qid, key, fig, q, ans, pts, src) in enumerate(mod.Q, 1):
                check_text(f"{p.name} {qid}", key, q, ans, pts, src)
                if fig and not (ROOT / "figures" / fig).exists():
                    raise SystemExit(f"{p.name} {qid}: 図 figures/{fig} がありません")
                kanb.append([gid, no, qid, key, fig, q, ans, pts, src])

    def write(name: str, head: list[str], rows: list[list]) -> None:
        with open(DATA / name, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head)
            w.writerows(rows)

    write("kakomon.csv", ["set", "kai", "no", "field", "level", "key", "stem", "opt1", "opt2", "opt3", "opt4", "ans", "explanation", "source"], kako)
    write("practice.csv", ["no", "field", "level", "key", "stem", "opt1", "opt2", "opt3", "opt4", "ans", "explanation", "source"],
          [r[1:] for r in prac])
    write("ichimon.csv", ["id", "field", "answer", "statement", "explanation", "source"], ichi)
    write("kanbetsu.csv", ["set", "no", "id", "key", "figure", "question", "answers", "points", "source"], kanb)

    # 照合の記録との突き合わせ
    names = {g["id"]: g["name"] for g in CFG["grades"]}
    want = {("過去問形式", f"{names[r[0]]} 第{r[1]}回 問{r[2]}") for r in kako}
    want |= {("実践演習", f"{names[r[0]]} 第{r[1]}問") for r in prac}
    want |= {("一問一答", r[0]) for r in ichi}
    want |= {("鑑別", r[2]) for r in kanb}
    log = DATA / "review_log.csv"
    have = set()
    if log.exists():
        with open(log, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                have.add((r["種別"], r["問題の番号又はid"]))
                if r["判定"] not in ("OK", "修正", "未確認"):
                    raise SystemExit(f"review_log.csv の判定が OK・修正・未確認 ではありません: {r}")
    miss, extra = sorted(want - have), sorted(have - want)
    print(f"過去問形式 {len(kako)}問 / 実践演習 {len(prac)}問 / 一問一答 {len(ichi)}問 / 鑑別 {len(kanb)}問 を data/ に書き出しました")
    if miss:
        print(f"【要対応】照合の記録がない問題 {len(miss)}件:", "、".join(" ".join(m) for m in miss[:10]))
    if extra:
        print(f"【要確認】問題の一覧にない照合の記録 {len(extra)}件:", "、".join(" ".join(m) for m in extra[:10]))


if __name__ == "__main__":
    main()
