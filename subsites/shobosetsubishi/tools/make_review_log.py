#!/usr/bin/env python3
"""照合の記録（data/review_log.csv）に、記録のない問題の行を足す。

各問の根拠（source）を、取得した一次資料の本文と照合した結果を1問1行で書く。
すでにある行はそのまま残し、記録のない問題だけを足す（判定は FIXES にあれば「修正」、なければ OK）。
照合していない問題を OK で足さないよう、問題を書いて照合を終えてから実行する。
"""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
EGOV = "e-Gov法令検索（API v1で2026年12月24日に取得した現行条文）"
FDMA = "消防庁ホームページ掲載の告示PDF（2026年12月24日取得）"
CALC = "手計算で検算"
# 2027年4月1日までに施行される改正の有無（e-Gov法令検索 API v2 の改正履歴で確認）
V2 = "改正の有無：e-Gov法令検索 API v2 の改正履歴で確認（2026年12月25日。基準日までに施行される改正なし）"

# 作りながら直した問題： (種別, 番号, 指摘の内容, 直した内容)
FIXES = {
    ("過去問形式", "乙種第6類 第1回 問5"): ("正解の選択肢だけが長い（ビルドの検査で検出）", "誤りの選択肢3つを、正解と同じ程度の長さ・書き方にそろえた"),
    ("過去問形式", "乙種第6類 第1回 問14"): ("第1回の正解番号が2に偏っていた（30問中11問）", "選択肢の並びを入れ替え、正解を4にした"),
    ("過去問形式", "乙種第6類 第1回 問15"): ("第1回の正解番号が2に偏っていた（30問中11問）", "選択肢の並びを入れ替え、正解を1にした"),
    ("過去問形式", "乙種第6類 第1回 問24"): ("第1回の正解番号が2に偏っていた（30問中11問）", "選択肢の並びを入れ替え、正解を1にした"),
    ("過去問形式", "乙種第6類 第1回 問27"): ("第1回の正解番号が2に偏っていた（30問中11問）", "選択肢の並びを入れ替え、正解を1にした"),
    ("一問一答", "o6-i020"): ("解説の書き出しが「正しい記述です。」になっていなかった（ビルドの検査で検出）", "書き出しを直し、規格の内容を1文で補った"),
    ("一問一答", "o6-i022"): ("解説の書き出しが「正しい記述です。」になっていなかった（ビルドの検査で検出）", "書き出しを直し、規格の内容を1文で補った"),
    ("過去問形式", "乙種第6類 第2回 問16"): ("「加圧式の強化液消火器」はバルブを有しないものだと使用済みの表示装置が不要になり、正解が2つになり得た", "選択肢に「（開閉バルブ付き）」を明記した"),
    ("過去問形式", "乙種第6類 第2回 問10"): ("第2回の正解番号が4に偏っていた（30問中9問）", "選択肢の並びを入れ替え、正解を1にした"),
    ("過去問形式", "乙種第6類 第2回 問27"): ("第2回の正解番号が4に偏っていた（30問中9問）", "選択肢の並びを入れ替え、正解を1にした"),
}


def material(src: str) -> str:
    """根拠と、照合に使った本文の入手先。"""
    used = []
    if any(w in src for w in ("消防法", "省令", "計量単位令")):
        used.append(EGOV)
    if "告示" in src:
        used.append(FDMA)
    if "計算" in src:
        used.append(CALC)
    out = f"{src}／照合：{'・'.join(used)}"
    return out + "／" + V2 if EGOV in used else out


def main() -> None:
    names = {16: "乙種第6類"}
    rows = []
    for r in csv.DictReader(open(DATA / "kakomon.csv", encoding="utf-8")):
        rows.append(("過去問形式", f"{names[int(r['set'])]} 第{r['kai']}回 問{r['no']}", r["source"]))
    for r in csv.DictReader(open(DATA / "practice.csv", encoding="utf-8")):
        rows.append(("実践演習", f"乙種第6類 第{r['no']}問", r["source"]))
    for r in csv.DictReader(open(DATA / "ichimon.csv", encoding="utf-8")):
        rows.append(("一問一答", r["id"], r["source"]))
    log = DATA / "review_log.csv"
    have = {}
    if log.exists():
        for r in csv.DictReader(open(log, encoding="utf-8")):
            m = r["確認に使った資料"]
            if EGOV in m and V2 not in m:
                m += "／" + V2   # 既存の行にも、改正の有無を確かめた結果を書き足す
            have[(r["種別"], r["問題の番号又はid"])] = [r["種別"], r["問題の番号又はid"], r["判定"], r["指摘の内容"], r["直した内容"], m]
    added = 0
    for kind, no, src in rows:
        if (kind, no) in have:
            continue
        fix = FIXES.get((kind, no))
        have[(kind, no)] = [kind, no, "修正" if fix else "OK", fix[0] if fix else "", fix[1] if fix else "", material(src)]
        added += 1
    order = {(k, n): i for i, (k, n, _) in enumerate(rows)}
    with open(log, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["種別", "問題の番号又はid", "判定", "指摘の内容", "直した内容", "確認に使った資料"])
        for key in sorted(have, key=lambda k: order.get(k, 10**6)):
            w.writerow(have[key])
    print(f"照合の記録に{added}行を足しました（全{len(have)}行）")


if __name__ == "__main__":
    main()
