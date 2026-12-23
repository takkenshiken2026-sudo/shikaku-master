#!/usr/bin/env python3
"""問題の原稿（src/*.txt）から data/*.csv を作る。正解の番号の位置は偏らないように割り当てる。

原稿の書式:
  @P 基礎            実践演習（水準）
  @K2 標準           過去問形式その2（水準）
  Q 問題文（「2つ選べ。」「3つ選べ。」は自動で付ける）
  + 正しい記述 | その解説
  - 誤りの記述 | その解説
  S 根拠
  ○ 一問一答の文 | 解説 | 根拠
  × 一問一答の文 | 解説 | 根拠
"""
import csv, itertools, json, random, re, sys
from pathlib import Path

SRC = Path(sys.argv[1]); OUT = Path(sys.argv[2])
CFG = json.loads((OUT.parent / "site.json").read_text(encoding="utf-8"))
FIELDS = [f["id"] for f in CFG["fields"]]
AREA = {f["id"]: f["area"] for f in CFG["fields"]}
rng = random.Random(20261223)

multi, ichi = [], []
for fid in FIELDS:
    p = SRC / f"{fid}.txt"
    if not p.exists():
        continue
    cur = None
    n_i = 0
    for ln, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        tag, _, rest = line.partition(" ")
        rest = rest.strip()
        if tag.startswith("@"):
            kind = tag[1:]
            cur = {"field": fid, "kind": kind, "level": rest, "pos": [], "neg": [], "stem": "", "source": "", "where": f"{p.name}:{ln}"}
            multi.append(cur)
        elif tag == "Q":
            cur["stem"] = rest
        elif tag in "+-":
            s, _, e = rest.partition(" | ")
            if not e:
                sys.exit(f"{p.name}:{ln} 解説がありません")
            (cur["pos"] if tag == "+" else cur["neg"]).append((s.strip(), e.strip()))
        elif tag == "S":
            cur["source"] = rest
        elif tag in ("○", "×"):
            parts = [x.strip() for x in rest.split(" | ")]
            if len(parts) != 3:
                sys.exit(f"{p.name}:{ln} 一問一答は「文 | 解説 | 根拠」の3つにしてください")
            n_i += 1
            ichi.append({"id": f"{fid}-{n_i:03d}", "field": fid, "answer": tag, "statement": parts[0],
                         "explanation": ("正しい記述です。" if tag == "○" else "誤りです。") + parts[1], "source": parts[2]})
        else:
            sys.exit(f"{p.name}:{ln} 不明な行: {line[:30]}")

errs = []
for q in multi:
    k = len(q["pos"])
    if k not in (2, 3) or len(q["pos"]) + len(q["neg"]) != 5:
        errs.append(f"{q['where']} 正しい記述{len(q['pos'])}・誤り{len(q['neg'])}（合計5で、正しいものは2か3）")
    if not q["stem"] or not q["source"] or q["level"] not in ("基礎", "標準", "応用"):
        errs.append(f"{q['where']} 問題文・根拠・水準のどれかがありません")
    for s, e in q["pos"] + q["neg"]:
        if re.search(r"選択肢\s*[1-5]|[1-5]と同様", e):
            errs.append(f"{q['where']} 解説でほかの選択肢の番号を参照しています: {e[:20]}")
if errs:
    sys.exit("\n".join(errs))


def assign(rows):
    """正解に含まれる番号が均等になり、同じ正解が続かないように並びを決める。"""
    cnt = {i: 0 for i in range(1, 6)}
    combo_cnt = {}
    prev = []
    for q in rows:
        k = len(q["pos"])
        cands = ["".join(map(str, c)) for c in itertools.combinations(range(1, 6), k)]
        rng.shuffle(cands)
        def score(c):
            s = sum(cnt[int(x)] for x in c) + 3 * combo_cnt.get(c, 0)
            if c in prev[-2:]:
                s += 1000
            return s
        best = min(cands, key=score)
        for x in best:
            cnt[int(x)] += 1
        combo_cnt[best] = combo_cnt.get(best, 0) + 1
        prev.append(best)
        pos, neg = q["pos"][:], q["neg"][:]
        rng.shuffle(pos); rng.shuffle(neg)
        opts = []
        for i in range(1, 6):
            opts.append(("+", *pos.pop(0)) if str(i) in best else ("-", *neg.pop(0)))
        q["ans"] = best
        q["opts"] = opts


def finish(q):
    tekisetsu = "適切な" in q["stem"] and "不適切" not in q["stem"]
    lab_ok, lab_ng = ("適切", "適切でない") if tekisetsu else ("正しい", "誤り")
    k = len(q["pos"])
    stem = q["stem"].rstrip("。") + f"。{k}つ選べ。"
    exp = f"正解は{'・'.join(q['ans'])}です。" + " ".join(
        f"{i} {lab_ok if t == '+' else lab_ng}。{e}" for i, (t, s, e) in enumerate(q["opts"], 1))
    r = {"field": q["field"], "level": q["level"], "stem": stem}
    for i, (t, s, e) in enumerate(q["opts"], 1):
        r[f"opt{i}"] = s
    r.update({"ans": q["ans"], "explanation": exp, "source": q["source"]})
    return r


# 実践演習：分野順に番号を振る
prac = [q for q in multi if q["kind"] == "P"]
prac.sort(key=lambda q: FIELDS.index(q["field"]))
assign(prac)
prows = []
for no, q in enumerate(prac, 1):
    r = finish(q); r = {"no": no, **r}; prows.append(r)

# 過去問形式：回ごとに、本番と同じ分野の順に並べる
krows = []
for s in (1, 2, 3):
    qs = [q for q in multi if q["kind"] == f"K{s}"]
    qs.sort(key=lambda q: FIELDS.index(q["field"]))
    assign(qs)
    for no, q in enumerate(qs, 1):
        krows.append({"set": s, "no": no, **finish(q)})

cols = ["field", "level", "stem", "opt1", "opt2", "opt3", "opt4", "opt5", "ans", "explanation", "source"]
with open(OUT / "practice.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, ["no"] + cols); w.writeheader(); w.writerows(prows)
with open(OUT / "kakomon.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, ["set", "no"] + cols); w.writeheader(); w.writerows(krows)
with open(OUT / "ichimon.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, ["id", "field", "answer", "statement", "explanation", "source"]); w.writeheader(); w.writerows(ichi)
from collections import Counter
print("実践演習", len(prows), "過去問形式", Counter(r["set"] for r in krows), "一問一答", len(ichi))
print("分野別（実践・過去問形式・一問一答）")
for fid in FIELDS:
    print(f"  {fid}: {sum(1 for r in prows if r['field']==fid)} / " +
          "・".join(str(sum(1 for r in krows if r['field']==fid and r['set']==s)) for s in (1,2,3)) +
          f" / {sum(1 for r in ichi if r['field']==fid)}")
