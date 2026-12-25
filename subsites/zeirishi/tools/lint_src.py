#!/usr/bin/env python3
"""原稿（data/src/*.txt）の選択肢の長さを点検する（正解だけが明らかに長い問題を一覧）。
  python3 tools/lint_src.py z01
"""
import sys
from pathlib import Path
SRC = Path(__file__).resolve().parents[1] / "data" / "src"
for name in sys.argv[1:] or [p.stem for p in sorted(SRC.glob("*.txt"))]:
    q = None
    for line in (SRC / f"{name}.txt").read_text(encoding="utf-8").splitlines() + [""]:
        if line.startswith("Q "):
            q = {"stem": line[2:20], "r": None, "w": []}
        elif q and line.startswith("+ "):
            q["r"] = line[2:]
        elif q and line.startswith("- "):
            q["w"].append(line[2:])
        elif q and not line.strip():
            if q["r"] and len(q["w"]) == 3:
                lr, lw = len(q["r"]), max(len(x) for x in q["w"])
                if max(lr, lw) >= 15 and lr > 1.3 * lw:
                    print(f"{name}: 正解{lr}字・誤り最長{lw}字　{q['stem']}…\n   + {q['r']}")
            q = None
