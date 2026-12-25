#!/usr/bin/env python3
"""問題の照合用に、e-Gov 法令API（v2）から「基準日の時点で施行されている」法令の本文を取り出す。

  python3 tools/law.py 労災 16の2          # 労働者災害補償保険法 第16条の2
  python3 tools/law.py 労基 39 --asof 2027-04-15
  python3 tools/law.py 健保 --grep 傷病手当金  # 本文を検索（条番号つきで表示）
  python3 tools/law.py --list                 # 使える略称の一覧

本文は .lawcache/（Git 管理外）に控えを置く。基準日は site.json の lawAsOf（既定）。
基準日に施行されている版（e-Gov の asof 指定）を使うため、施行日が基準日より後の改正は入らない。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".lawcache"
CFG = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))

# 略称 → (法令ID, 正式名)
LAWS = {
    "労基": ("322AC0000000049", "労働基準法"),
    "労基則": ("322M40000100023", "労働基準法施行規則"),
    "安衛": ("347AC0000000057", "労働安全衛生法"),
    "安衛令": ("347CO0000000318", "労働安全衛生法施行令"),
    "労災": ("322AC0000000050", "労働者災害補償保険法"),
    "労災令": ("352CO0000000033", "労働者災害補償保険法施行令"),
    "労災則": ("330M50002000022", "労働者災害補償保険法施行規則"),
    "雇保": ("349AC0000000116", "雇用保険法"),
    "雇保令": ("350CO0000000025", "雇用保険法施行令"),
    "雇保則": ("350M50002000003", "雇用保険法施行規則"),
    "徴収": ("344AC0000000084", "労働保険の保険料の徴収等に関する法律"),
    "徴収令": ("347CO0000000046", "労働保険の保険料の徴収等に関する法律施行令"),
    "徴収則": ("347M50002000008", "労働保険の保険料の徴収等に関する法律施行規則"),
    "健保": ("211AC0000000070", "健康保険法"),
    "健保令": ("215IO0000000243", "健康保険法施行令"),
    "健保則": ("215M10000008036", "健康保険法施行規則"),
    "厚年": ("329AC0000000115", "厚生年金保険法"),
    "厚年令": ("329CO0000000110", "厚生年金保険法施行令"),
    "厚年則": ("329M50000100037", "厚生年金保険法施行規則"),
    "国年": ("334AC0000000141", "国民年金法"),
    "国年令": ("334CO0000000184", "国民年金法施行令"),
    "国年則": ("335M50000100012", "国民年金法施行規則"),
    "労推": ("341AC0000000132", "労働施策の総合的な推進並びに労働者の雇用の安定及び職業生活の充実等に関する法律"),
    "育介": ("403AC0000000076", "育児休業、介護休業等育児又は家族介護を行う労働者の福祉に関する法律"),
    "均等": ("347AC0000000113", "雇用の分野における男女の均等な機会及び待遇の確保等に関する法律"),
    "女活": ("427AC0000000064", "女性の職業生活における活躍の推進に関する法律"),
    "労契": ("419AC0000000128", "労働契約法"),
    "最賃": ("334AC0000000137", "最低賃金法"),
    "高年": ("346AC0000000068", "高年齢者等の雇用の安定等に関する法律"),
    "職安": ("322AC0000000141", "職業安定法"),
    "派遣": ("360AC0000000088", "労働者派遣事業の適正な運営の確保及び派遣労働者の保護等に関する法律"),
    "パート": ("405AC0000000076", "短時間労働者及び有期雇用労働者の雇用管理の改善等に関する法律"),
    "障雇": ("335AC0000000123", "障害者の雇用の促進等に関する法律"),
    "労組": ("324AC0000000174", "労働組合法"),
    "個別紛争": ("413AC0000000112", "個別労働関係紛争の解決の促進に関する法律"),
    "能開": ("344AC0000000064", "職業能力開発促進法"),
    "国保": ("333AC0000000192", "国民健康保険法"),
    "高確": ("357AC0000000080", "高齢者の医療の確保に関する法律"),
    "介保": ("409AC0000000123", "介護保険法"),
    "船保": ("314AC0000000073", "船員保険法"),
    "DB": ("413AC0000000050", "確定給付企業年金法"),
    "DC": ("413AC0000000088", "確定拠出年金法"),
    "社労士": ("343AC1000000089", "社会保険労務士法"),
    "審査会": ("328AC0000000206", "社会保険審査官及び社会保険審査会法"),
    "労審": ("331AC0000000126", "労働保険審査官及び労働保険審査会法"),
    "児手": ("346AC0000000073", "児童手当法"),
    "子育て": ("424AC0000000065", "子ども・子育て支援法"),
    "フリーランス": ("505AC0000000025", "特定受託事業者に係る取引の適正化等に関する法律"),
    "賃確": ("351AC0000000034", "賃金の支払の確保等に関する法律"),
    "時短": ("404AC0000000090", "労働時間等の設定の改善に関する特別措置法"),
    "次世代": ("415AC0000000120", "次世代育成支援対策推進法"),
}

KANJI = {"〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def fetch(lid: str, asof: str) -> dict:
    CACHE.mkdir(exist_ok=True)
    f = CACHE / f"{lid}_{asof}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    url = (f"https://laws.e-gov.go.jp/api/2/law_data/{lid}?asof={asof}"
           "&response_format=json&law_full_text_format=json")
    err = None
    for i in range(4):
        try:
            d = json.load(urllib.request.urlopen(url, timeout=120))
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            return d
        except Exception as e:  # e-Gov は混むと応答が遅い
            err = e
            time.sleep(3 * (i + 1))
    raise SystemExit(f"取得できませんでした: {lid} {asof}: {err}")


def text_of(node) -> str:
    if isinstance(node, str):
        return node
    if node.get("tag") == "Ruby":  # ルビは本体の字だけ
        return "".join(text_of(c) for c in node.get("children", []) if not (isinstance(c, dict) and c.get("tag") == "Rt"))
    return "".join(text_of(c) for c in node.get("children", []))


def render(node, out: list[str], depth: int = 0) -> None:
    """条・項・号を行に分けて書き出す。"""
    if isinstance(node, str):
        return
    tag = node.get("tag")
    ch = node.get("children", [])
    if tag in ("ArticleTitle", "ArticleCaption"):
        return
    if tag == "Article":
        cap = next((text_of(c) for c in ch if isinstance(c, dict) and c.get("tag") == "ArticleCaption"), "")
        title = next((text_of(c) for c in ch if isinstance(c, dict) and c.get("tag") == "ArticleTitle"), "")
        out.append(f"\n【{title}】{cap}  #{node['attr'].get('Num', '')}")
        for c in ch:
            render(c, out, depth)
        return
    if tag == "Paragraph":
        num = next((text_of(c) for c in ch if isinstance(c, dict) and c.get("tag") == "ParagraphNum"), "")
        sent = "".join(text_of(c) for c in ch if isinstance(c, dict) and c.get("tag") == "ParagraphSentence")
        n = node.get("attr", {}).get("Num", "")
        out.append(f"{num or ('第' + n + '項' if n and n != '1' else '　')}　{sent}")
        for c in ch:
            if isinstance(c, dict) and c.get("tag") not in ("ParagraphNum", "ParagraphSentence"):
                render(c, out, depth + 1)
        return
    if re.fullmatch(r"(Item|Subitem\d+)", tag or ""):
        title = next((text_of(c) for c in ch if isinstance(c, dict) and c.get("tag", "").endswith("Title")), "")
        sent = "".join(text_of(c) for c in ch if isinstance(c, dict) and c.get("tag", "").endswith("Sentence"))
        out.append("　" * depth + f"{title}　{sent}")
        for c in ch:
            if isinstance(c, dict) and not c.get("tag", "").endswith(("Title", "Sentence")):
                render(c, out, depth + 1)
        return
    if tag in ("TableStruct", "Table"):
        out.append("　" * depth + "［表］" + re.sub(r"\s+", " ", text_of(node))[:2000])
        return
    if tag in ("SupplProvision",):
        label = node.get("attr", {}).get("AmendLawNum", "")
        out.append(f"\n＝＝＝ 附則 {label} ＝＝＝")
    if tag in ("Chapter", "Section", "Part", "Subsection", "Division"):
        t = next((text_of(c) for c in ch if isinstance(c, dict) and c.get("tag", "").endswith("Title")), "")
        out.append(f"\n■ {t}")
    for c in ch:
        render(c, out, depth)


def law_text(abbr: str, asof: str) -> tuple[str, dict]:
    lid, name = LAWS[abbr]
    d = fetch(lid, asof)
    out: list[str] = []
    render(d["law_full_text"], out)
    return "\n".join(out), d["revision_info"]


def article_key(s: str) -> str:
    """「16の2」「第十六条の二」→ e-Gov の Num 属性（16_2）。"""
    s = s.replace("第", "").replace("条", "")
    s = re.sub(r"[一二三四五六七八九十百〇]+", lambda m: str(kanji_num(m.group(0))), s)
    return re.sub(r"の", "_", s)


def kanji_num(s: str) -> int:
    n, cur = 0, 0
    for c in s:
        if c == "百":
            n += (cur or 1) * 100; cur = 0
        elif c == "十":
            n += (cur or 1) * 10; cur = 0
        else:
            cur = cur * 10 + KANJI[c]
    return n + cur


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("law", nargs="?")
    ap.add_argument("article", nargs="*")
    ap.add_argument("--asof", default=CFG.get("lawAsOf", "2027-04-15"))
    ap.add_argument("--grep")
    ap.add_argument("--suppl", action="store_true", help="附則も含めて表示（--grep のとき）")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--appdx", help="別表（例：別表第一）の本文を表示")
    ap.add_argument("--info", action="store_true", help="版の情報（最後の改正・施行日）")
    a = ap.parse_args()
    if a.list or not a.law:
        for k, (lid, n) in LAWS.items():
            print(f"{k}\t{n}\t{lid}")
        return
    text, info = law_text(a.law, a.asof)
    head = (f"# {LAWS[a.law][1]}（{a.asof}時点。最後の改正：{info.get('amendment_law_title') or ''}"
            f" {info.get('amendment_law_num') or ''} {info.get('amendment_enforcement_date') or ''}施行）")
    if a.info:
        print(head)
        return
    if a.appdx:
        print(head)
        d = fetch(LAWS[a.law][0], a.asof)

        def walk(n):
            if isinstance(n, dict):
                if n.get("tag") == "AppdxTable":
                    t = text_of(n)
                    if t.startswith(a.appdx):
                        print(t)
                for c in n.get("children", []):
                    walk(c)
        walk(d["law_full_text"])
        return
    print(head)
    blocks = re.split(r"\n(?=\n【)", text)
    if a.grep:
        main_part = text.split("\n＝＝＝ 附則")[0] if not a.suppl else text
        for b in re.split(r"\n(?=\n【)", main_part):
            if re.search(a.grep, b):
                first = b.strip().split("\n")[0]
                hits = [ln for ln in b.split("\n")[1:] if re.search(a.grep, ln)]
                print(first)
                for h in hits:
                    print("   ", h[:400])
        return
    main_part = text.split("\n＝＝＝ 附則")[0]
    for art in a.article:
        key = article_key(art)
        found = [b for b in re.split(r"\n(?=\n【)", main_part) if b.strip().split("\n")[0].endswith(f"#{key}")]
        if not found:  # 本則にないときは附則（最初に見つかったもの）
            found = [b.split("\n＝＝＝")[0] for b in re.split(r"\n(?=\n【)", text) if b.strip().split("\n")[0].endswith(f"#{key}")][:1]
            if found:
                print("（附則）")
        if not found:
            print(f"（第{art}条は見つかりません）")
        for b in found:
            print(b.strip())
            print()


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    main()
