#!/usr/bin/env python3
"""問題の検査（tools/check_kanji.py）に使う参照データを作る。

公開資料を取得し、tools/ref/（Git 管理外）に JSON で保存する。協会の資料（級別漢字表）はリポジトリに入れない。

- 常用漢字表（平成22年内閣告示・文化庁）→ joyo.json（漢字 → 音訓・例）
- 音訓の小・中・高等学校段階別割り振り表（文部科学省）→ onkun.json（漢字 → 読み → 小/中/高）
- 級別漢字表（日本漢字能力検定協会・2020年2月発表）→ kyubetsu.json（級 → 配当漢字）

必要なもの: curl、pdftotext（poppler-utils）、日本語の対応表（poppler-data）。
  python3 tools/make_refs.py
"""
from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from pathlib import Path

REF = Path(__file__).resolve().parent / "ref"
SRC = {
    "joyo.pdf": "https://www.bunka.go.jp/kokugo_nihongo/sisaku/joho/joho/kijun/naikaku/pdf/joyokanjihyo_20101130.pdf",
    "onkun.pdf": "https://www.mext.go.jp/a_menu/shotou/new-cs/__icsFiles/afieldfile/2017/05/15/1385768.pdf",
    "kyubetsu.pdf": "https://www.kanken.or.jp/kanken/outline/data/outline_degree_national_list20200217.pdf",
}
K = r"[\u4e00-\u9fff\uf900-\ufaff々]"


def fetch() -> None:
    REF.mkdir(exist_ok=True)
    for name, url in SRC.items():
        p = REF / name
        if not p.exists():
            subprocess.run(["curl", "-sSL", "--max-time", "120", "-o", str(p), url], check=True)


def pdftext(name: str, *opts: str) -> str:
    out = REF / (Path(name).stem + (".html" if "-bbox" in opts else ".txt"))
    subprocess.run(["pdftotext", *opts, str(REF / name), str(out)], check=True, stderr=subprocess.DEVNULL)
    return out.read_text(encoding="utf-8")


def joyo() -> dict:
    lines = pdftext("joyo.pdf", "-layout").split("\n")
    ent = re.compile(r"^\s{5,20}(" + K + r")[^ァ-ヶぁ-ゖ]{0,20}?\s*([ァ-ヶー]+|[ぁ-ゖー]+)\s+(\S.*)$")
    cont = re.compile(r"^\s{20,40}([ァ-ヶー]+|[ぁ-ゖー]+)\s+(\S.*)$")
    d: dict = {}
    cur = None
    started = False
    for line in lines:
        if "本       表" in line:
            started = True
        if not started:
            continue
        m = ent.match(line)
        if m:
            cur = m.group(1)
            d.setdefault(cur, {"r": [], "ex": []})
            rd, rest = m.group(2), m.group(3)
        else:
            m = cont.match(line)
            if not (m and cur):
                continue
            rd, rest = m.group(1), m.group(2)
        exs = re.split(r"\s{2,}", rest.strip())
        d[cur]["r"].append(rd)
        d[cur]["ex"].append(exs[0])
        if len(exs) > 1:
            d[cur].setdefault("note", []).append(" ".join(exs[1:]))
    return d


def onkun() -> dict:
    s = pdftext("onkun.pdf", "-bbox")
    kj = re.compile(r"^[\u4e00-\u9fff\uf900-\ufaff]$")
    out: dict = {}
    for p in s.split("<page ")[1:]:
        ws = [(float(a), float(b), w) for a, b, c, d, w in
              re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>', p)]
        for off in (0, 240.24, 480.48):
            rows = sorted([(x - off, y, w) for x, y, w in ws if off + 40 <= x < off + 290], key=lambda t: (round(t[1]), t[0]))
            marks = [(x, y) for x, y, w in rows if w == "○"]
            kan = [(y, w) for x, y, w in rows if x < 90 and kj.match(w)]
            for x, y, w in rows:
                if not (110 <= x < 180 and re.fullmatch(r"[ぁ-ゖァ-ヶー]+", w)):
                    continue
                ks = [kw for ky, kw in kan if ky <= y + 3]
                if not ks:
                    continue
                mk = [mx for mx, my in marks if abs(my - y) < 4]
                if mk:
                    out.setdefault(ks[-1], {})[w] = "小" if mk[0] < 215 else ("中" if mk[0] < 255 else "高")
    return out


def kyubetsu() -> dict:
    lines = pdftext("kyubetsu.pdf", "-layout").split("\n")
    res: dict = {}
    cur = None
    for line in lines:
        n = unicodedata.normalize("NFKC", line).strip()
        m = re.match(r"^(準?\d+級)( その\d)?$", n)
        if m:
            cur = m.group(1)
            continue
        if "級別漢字表" in n or "協会" in n or cur is None:
            continue
        line = re.sub(r"[〔\[][^〕\]]*[〕\]]", "", line)
        res.setdefault(cur, []).extend(c for c in line if "\u4e00" <= c <= "\u9fff" or "\uf900" <= c <= "\ufaff")
    return {g: "".join(dict.fromkeys(c)) for g, c in res.items()}


def main() -> None:
    fetch()
    j, o, k = joyo(), onkun(), kyubetsu()
    expect = {"10級": 80, "9級": 160, "8級": 200, "7級": 202, "6級": 193, "5級": 191, "4級": 313, "3級": 284, "準2級": 328, "2級": 185}
    bad = {g: (len(k.get(g, "")), n) for g, n in expect.items() if len(k.get(g, "")) != n}
    if bad:
        raise SystemExit(f"級別漢字表の字数が合いません（取り出した字数, 公式の字数）: {bad}")
    for name, data in (("joyo.json", j), ("onkun.json", o), ("kyubetsu.json", k)):
        (REF / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"常用漢字表 {len(j)}字 / 割り振り表 {len(o)}字 / 級別漢字表 {sum(len(v) for v in k.values())}字 → {REF}")


if __name__ == "__main__":
    main()
