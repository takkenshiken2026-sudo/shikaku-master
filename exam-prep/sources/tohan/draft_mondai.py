#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""登録販売者：論点一覧（第2章以降）から、問題ファイル mondai_chN.tsv の下書きを作る（一度だけ使う道具）。

○の設問文の候補として、根拠本文（手引きの文）のうち本試験の記述らしい1文
（1文・述語で終わる・140字以内・前の文に依存しない）を自動で選ぶ。
選べない論点は空欄にするので、手で書く。下書きを作ったあとは mondai_chN.tsv を直接直す
（この道具を再実行すると上書きされるため、既存のファイルがあれば止まる）。

使い方:
  python3 exam-prep/sources/tohan/draft_mondai.py 2
"""
import csv, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
def style_ok(t):
    if "→" in t: return False
    if re.sub(r"（[^）]*）","",t).count("。")!=1: return False
    if not re.search(r"(る|い|た|ない|う|す|く|む|ぶ|つ|ぐ)。$",t): return False
    return 20<=len(t)<=140
def sents(body):
    body=re.sub(r"〔注\d+〕","",body)
    body=re.sub(r"^【[^】]+】","",body)
    out=[];depth=0;cur=''
    for ch in body:
        cur+=ch
        if ch in '「（(': depth+=1
        elif ch in '」）)': depth=max(0,depth-1)
        elif ch=='。' and depth==0:
            out.append(cur.strip());cur=''
    return out
BAD=re.compile(r"[：／｜\n]|\([a-z]\)|[①-⑳]|[ⅰⅱⅲⅳⅴ]）|^(このため|そのため|これは|これら|この|その|それ|こうした|そうした|上記|以上|同様|次の|下記)")
LEAD=re.compile(r"^(また|なお|さらに|一方|ただし|加えて|特に|しかし|したがって|よって)、")
def bigr(s): return {s[i:i+2] for i in range(len(s)-1)}
def pick(r):
    cands=[]
    for s in sents(r['根拠本文']):
        s2=LEAD.sub('',s)
        if s2.count('「')!=s2.count('」'): continue
        if BAD.search(s2): continue
        if style_ok(s2): cands.append(s2)
    if not cands: return None
    key=bigr(r['要点'][:80]+r['論点名'])
    return max(cands,key=lambda s: len(bigr(s)&key)/ (1+len(bigr(s))**0.5))
if __name__ == "__main__":
    n = int(sys.argv[1])
    out = HERE / f"mondai_ch{n}.tsv"
    if out.exists():
        sys.exit(f"{out.name} は既にあります（上書きしません）")
    rs = list(csv.DictReader((HERE / f"ronten_ch{n}.csv").open(encoding="utf-8")))
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["論点番号", "○の設問文", "置換前", "置換後", "正しくは"])
        for r in rs:
            o = pick(r) or (r["要点"] if style_ok(r["要点"]) else "")
            w.writerow([r["論点番号"], o, "", "", ""])
    print(out)
