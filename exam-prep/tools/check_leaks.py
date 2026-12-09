#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ビルド結果に、複製元（メンタルヘルスマスター）の固有語が残っていないか検査する。

    python3 exam-prep/tools/check_leaks.py exam-prep/dist/<id>

メンタルヘルス系の試験サイトを作る場合など、正当に使う語は
sites/<id>/site-config.json の prepSite.leakAllow に列挙すると除外できる。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LEAK_WORDS = [
    "メンタルヘルス",
    "mentalhealth",
    "ラインケア",
    "セルフケアコース",
    "二種マスター",
    "大阪商工会議所",
    "G-KRCW0FBHM8",
    "zgaxqf7chk",
    "N4ZcNRjLyxRbSwsv5",
    "forms.gle/",
    "ca-pub-7927260139193410",
    "Sampleマスター",
    "YOUR-DOMAIN",
    "プレースホルダー",
    "mental-health.ne.jp",
    "__ABOUT_UPDATED__",
    "__TOP_BADGE__",
    "2026年11月24日",
    "（要記入）",
]
TEXT_SUFFIXES = {".html", ".js", ".json", ".xml", ".txt", ".css", ".webmanifest"}


def scan(root: Path, allow: list[str] | None = None) -> list[tuple[str, str, str]]:
    root = Path(root)
    if allow is None:
        cfg = root / "site-config.json"
        allow = []
        if cfg.is_file():
            try:
                allow = (json.loads(cfg.read_text(encoding="utf-8")).get("prepSite") or {}).get("leakAllow") or []
            except ValueError:
                pass
    words = [w for w in LEAK_WORDS if w not in allow]
    pat = re.compile("|".join(re.escape(w) for w in words))
    hits: list[tuple[str, str, str]] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix not in TEXT_SUFFIXES:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in pat.finditer(text):
            ctx = text[max(0, m.start() - 30): m.end() + 30].replace("\n", " ")
            hits.append((str(p.relative_to(root)), m.group(0), ctx))
    return hits


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    hits = scan(Path(sys.argv[1]))
    for path, word, ctx in hits:
        print(f"{path}: 「{word}」… {ctx}")
    print(f"合計 {len(hits)} 件")
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
