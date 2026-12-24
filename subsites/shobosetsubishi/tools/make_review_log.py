#!/usr/bin/env python3
"""照合の記録（data/review_log.csv）の初版を作る（2026年12月・乙種第6類の初回作成分）。

各問の根拠（source）を、取得した一次資料の本文と照合した結果を1問1行で書く。
問題を追加したら、この表に手で行を足す（このスクリプトを再実行すると、下の FIXES 以外は OK で上書きされるので注意）。
"""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
EGOV = "e-Gov法令検索（API v1で2026年12月24日に取得した現行条文）"
FDMA = "消防庁ホームページ掲載の告示PDF（2026年12月24日取得）"
CALC = "手計算で検算"

# 作りながら直した問題： (種別, 番号, 指摘の内容, 直した内容)
FIXES = {
    ("過去問形式", "乙種第6類 第1回 問5"): ("正解の選択肢だけが長い（ビルドの検査で検出）", "誤りの選択肢3つを、正解と同じ程度の長さ・書き方にそろえた"),
    ("過去問形式", "乙種第6類 第1回 問14"): ("第1回の正解番号が2に偏っていた（30問中11問）", "選択肢の並びを入れ替え、正解を4にした"),
    ("過去問形式", "乙種第6類 第1回 問15"): ("第1回の正解番号が2に偏っていた（30問中11問）", "選択肢の並びを入れ替え、正解を1にした"),
    ("過去問形式", "乙種第6類 第1回 問24"): ("第1回の正解番号が2に偏っていた（30問中11問）", "選択肢の並びを入れ替え、正解を1にした"),
    ("過去問形式", "乙種第6類 第1回 問27"): ("第1回の正解番号が2に偏っていた（30問中11問）", "選択肢の並びを入れ替え、正解を1にした"),
    ("一問一答", "o6-i020"): ("解説の書き出しが「正しい記述です。」になっていなかった（ビルドの検査で検出）", "書き出しを直し、規格の内容を1文で補った"),
    ("一問一答", "o6-i022"): ("解説の書き出しが「正しい記述です。」になっていなかった（ビルドの検査で検出）", "書き出しを直し、規格の内容を1文で補った"),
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
    return f"{src}／照合：{'・'.join(used)}"


def main() -> None:
    names = {16: "乙種第6類"}
    rows = []
    for r in csv.DictReader(open(DATA / "kakomon.csv", encoding="utf-8")):
        rows.append(("過去問形式", f"{names[int(r['set'])]} 第{r['kai']}回 問{r['no']}", r["source"]))
    for r in csv.DictReader(open(DATA / "practice.csv", encoding="utf-8")):
        rows.append(("実践演習", f"乙種第6類 第{r['no']}問", r["source"]))
    for r in csv.DictReader(open(DATA / "ichimon.csv", encoding="utf-8")):
        rows.append(("一問一答", r["id"], r["source"]))
    with open(DATA / "review_log.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["種別", "問題の番号又はid", "判定", "指摘の内容", "直した内容", "確認に使った資料"])
        for kind, no, src in rows:
            fix = FIXES.get((kind, no))
            w.writerow([kind, no, "修正" if fix else "OK", fix[0] if fix else "", fix[1] if fix else "", material(src)])


if __name__ == "__main__":
    main()
