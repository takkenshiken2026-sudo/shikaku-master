"""資格名の読み（カタカナ）を作り data/readings.csv に書き出す。

サイト内検索で「ほいくし」「ぎょうせいしょし」のようにひらがなで入力しても
資格が見つかるようにするためのデータ。ビルド（build_pages.py）は CSV を読むだけなので、
この生成スクリプトは資格を追加したときに手元で実行する（CI では実行しない）。

    pip install pykakasi
    python3 tools/gen_readings.py

既存の読みは上書きしない（手で直した読みを守るため）。作り直すときは --all を付ける。
"""
import csv
import re
import sys
from pathlib import Path

import pykakasi

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "readings.csv"

# 変換ツールが資格名で誤読しやすい字・語を、先にかなへ置き換える
PRE = [
    ("技能士", "ぎのうし"), ("技士", "ぎし"), ("日本語", "にほんご"), ("日本", "にほん"),
    ("一級", "いっきゅう"), ("二級", "にきゅう"), ("三級", "さんきゅう"), ("弁理士", "べんりし"), ("博士", "はかせ"), ("書士", "しょし"),
    ("栄養士", "えいようし"), ("建築士", "けんちくし"), ("福祉士", "ふくしし"), ("療法士", "りょうほうし"),
    ("士", "し"), ("取扱者", "とりあつかいしゃ"), ("者", "しゃ"),
    ("主任", "しゅにん"), ("一種", "いっしゅ"), ("二種", "にしゅ"), ("三種", "さんしゅ"),
    ("甲種", "こうしゅ"), ("乙種", "おつしゅ"), ("丙種", "へいしゅ"), ("種", "しゅ"),
    ("１", "1"), ("２", "2"), ("３", "3"), ("準", "じゅん"), ("級", "きゅう"),
]


def reading(k, name):
    s = re.sub(r"[（()）:：旧]", " ", name)
    for a, b in PRE:
        s = s.replace(a, b)
    out = "".join(x["kana"] for x in k.convert(s))
    out = re.sub(r"[ぁ-ゖ]", lambda m: chr(ord(m.group(0)) + 0x60), out)
    return re.sub(r"[\s・･·]", "", out)


def main():
    rebuild = "--all" in sys.argv
    names = {}
    for fn in ("certifications.csv", "extra_certs.csv"):
        p = ROOT / "data" / fn
        if p.exists():
            with p.open(encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r.get("slug") and r.get("name"):
                        names[r["slug"]] = r["name"]
    old = {}
    if OUT.exists() and not rebuild:
        with OUT.open(encoding="utf-8") as f:
            old = {r["slug"]: r["reading"] for r in csv.DictReader(f)}
    k = pykakasi.kakasi()
    rows = []
    for slug, name in sorted(names.items()):
        rows.append({"slug": slug, "name": name,
                     "reading": old.get(slug) or reading(k, name)})
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["slug", "name", "reading"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} readings to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
