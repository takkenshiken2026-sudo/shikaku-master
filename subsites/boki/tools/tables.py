"""日商簿記 表の記入問題（入力練習の「表の記入」）を作る。

本番の第2問・第3問（3級）、第2問〜第5問（2級）のような、表や勘定の空欄に金額・勘定科目を入れる問題。
数値はこのファイルの関数で資料から計算して作り、各問題の検算（貸借の一致、当期純利益と純資産の増減の一致、
原価の配分の合計など）を checks に入れる。build.py の check_tables() がすべての検算を確かめ、合わなければビルドを止める。

問題の形（build_problems() が返す dict）:
  id      住所の # に使う番号（例 t3-01）
  g       級（1=3級, 2=2級）
  type    本番の大問の型（"第2問型" など）
  field   分野（site.json の分野 id）
  title   題名
  intro   資料（段落の list。各段落は文字列）
  tables  [{"cap": 表題, "head": [見出し], "rows": [[セル]], "wide": 横に広いか}]
          セル: 文字列・整数（金額）・{"b": 空欄の名前, "o": [選択肢]（勘定科目などを選ぶとき）}
          空欄に "p" があれば、その文字（△ など）を入力欄の前に表示する（答えは△を付けない金額）
  ans     {空欄の名前: 正解（整数または文字列）}
  exp     解説（計算の流れ。段落の list）
  src     根拠
  checks  [(検算の名前, 左辺, 右辺)]  左辺と右辺が等しいこと
"""
from __future__ import annotations

import random

KB = "出題区分表（2027年度適用）"
KOGEN = "出題区分表 工業簿記・原価計算（2027年度も2022年度版を適用）"


def yen(n: int) -> str:
    return f"{n:,}"


class P:
    """問題を組み立てる補助。空欄を足すと答えも記録する。"""

    def __init__(self, pid, g, typ, field, title, src):
        self.d = {"id": pid, "g": g, "type": typ, "field": field, "title": title, "intro": [], "tables": [],
                  "ans": {}, "exp": [], "src": src, "checks": []}
        self.n = 0

    def blank(self, value, opts=None):
        self.n += 1
        key = f"b{self.n}"
        self.d["ans"][key] = value
        c = {"b": key}
        if opts:
            if value not in opts:
                raise ValueError(f"{self.d['id']}: 正解 {value} が選択肢にありません")
            c["o"] = list(opts)
        return c

    def cell(self, value, blank):
        return self.blank(value) if blank else value

    def intro(self, *paras):
        self.d["intro"] += list(paras)

    def exp(self, *paras):
        self.d["exp"] += [x for x in paras if x]

    def table(self, cap, head, rows, wide=False):
        self.d["tables"].append({"cap": cap, "head": head, "rows": rows, "wide": wide})

    def check(self, name, a, b):
        self.d["checks"].append((name, a, b))

    def done(self):
        return self.d


# ======================================================================== 決算整理（3級・2級の財務諸表・精算表）
ASSET, LIAB, EQUITY, REV, EXP = "資産", "負債", "純資産", "収益", "費用"
KIND = {
    "現金": ASSET, "当座預金": ASSET, "普通預金": ASSET, "売掛金": ASSET, "クレジット売掛金": ASSET, "電子記録債権": ASSET,
    "繰越商品": ASSET, "商品": ASSET, "貸付金": ASSET, "仮払金": ASSET, "仮払消費税": ASSET, "仮払法人税等": ASSET,
    "前払保険料": ASSET, "前払家賃": ASSET, "前払地代": ASSET, "未収手数料": ASSET, "未収利息": ASSET, "貯蔵品": ASSET,
    "建物": ASSET, "備品": ASSET, "車両運搬具": ASSET, "土地": ASSET, "売買目的有価証券": ASSET, "満期保有目的債券": ASSET,
    "ソフトウェア": ASSET, "前払費用": ASSET, "未収収益": ASSET,
    "貸倒引当金": "控除", "建物減価償却累計額": "控除", "備品減価償却累計額": "控除", "車両運搬具減価償却累計額": "控除",
    "買掛金": LIAB, "電子記録債務": LIAB, "借入金": LIAB, "当座借越": LIAB, "未払金": LIAB, "前受金": LIAB, "仮受金": LIAB,
    "仮受消費税": LIAB, "未払消費税": LIAB, "未払法人税等": LIAB, "未払利息": LIAB, "未払給料": LIAB, "前受地代": LIAB,
    "前受手数料": LIAB, "預り金": LIAB, "退職給付引当金": LIAB, "未払費用": LIAB, "前受収益": LIAB, "契約負債": LIAB,
    "資本金": EQUITY, "資本準備金": EQUITY, "利益準備金": EQUITY, "繰越利益剰余金": EQUITY,
    "売上": REV, "受取手数料": REV, "受取地代": REV, "受取家賃": REV, "受取利息": REV, "雑益": REV, "有価証券利息": REV,
    "有価証券評価益": REV, "貸倒引当金戻入": REV, "受取配当金": REV, "固定資産売却益": REV,
    "仕入": EXP, "売上原価": EXP, "給料": EXP, "法定福利費": EXP, "広告宣伝費": EXP, "旅費交通費": EXP, "通信費": EXP,
    "消耗品費": EXP, "水道光熱費": EXP, "支払家賃": EXP, "支払地代": EXP, "保険料": EXP, "租税公課": EXP, "雑費": EXP,
    "支払利息": EXP, "雑損": EXP, "貸倒引当金繰入": EXP, "減価償却費": EXP, "法人税、住民税及び事業税": EXP,
    "棚卸減耗損": EXP, "商品評価損": EXP, "有価証券評価損": EXP, "退職給付費用": EXP, "ソフトウェア償却": EXP,
    "支払リース料": EXP, "修繕費": EXP, "固定資産売却損": EXP, "現金過不足": ASSET,
}
DEBIT_SIDE = {ASSET, EXP}


def nat(acct):
    """勘定の残高が通常どちら側に生じるか（"借" または "貸"）。"""
    k = KIND[acct]
    return "借" if k in DEBIT_SIDE else "貸"


class Ledger:
    """決算整理前残高試算表に決算整理仕訳を加え、整理後の残高を求める。"""

    def __init__(self, tb):
        self.tb = dict(tb)       # 勘定 → 通常の側の残高（正の数）
        self.adj = []            # (説明, [(借方, 金額)], [(貸方, 金額)])
        self.dr = {}
        self.cr = {}

    def entry(self, text, dr, cr):
        if sum(a for _, a in dr) != sum(a for _, a in cr):
            raise ValueError(f"決算整理仕訳の貸借が一致しません: {text}")
        self.adj.append((text, dr, cr))
        for a, n in dr:
            self.dr[a] = self.dr.get(a, 0) + n
        for a, n in cr:
            self.cr[a] = self.cr.get(a, 0) + n

    def signed(self, acct):
        """整理後の残高（通常の側を正とする）。"""
        b = self.tb.get(acct, 0)
        d, c = self.dr.get(acct, 0), self.cr.get(acct, 0)
        return b + d - c if nat(acct) == "借" else b + c - d

    def accounts(self):
        names = list(self.tb)
        for a in list(self.dr) + list(self.cr):
            if a not in names:
                names.append(a)
        return names

    def tb_totals(self):
        d = sum(v for a, v in self.tb.items() if nat(a) == "借")
        c = sum(v for a, v in self.tb.items() if nat(a) == "貸")
        return d, c

    def adjusted_totals(self):
        d = sum(self.signed(a) for a in self.accounts() if nat(a) == "借")
        c = sum(self.signed(a) for a in self.accounts() if nat(a) == "貸")
        return d, c

    def revenue(self):
        return sum(self.signed(a) for a in self.accounts() if KIND[a] == REV)

    def expense(self):
        return sum(self.signed(a) for a in self.accounts() if KIND[a] == EXP)

    def net_income(self):
        return self.revenue() - self.expense()


def jtext(dr, cr):
    f = lambda side: "・".join(f"{a} {yen(n)}" for a, n in side)
    return f"（借）{f(dr)} ／（貸）{f(cr)}"


def r1000(x):
    return int(round(x / 1000.0)) * 1000


def setup3(rnd, variant):
    """3級の決算整理前残高試算表と決算整理事項を作る（数値は乱数で、勘定の組合せは variant で変える）。"""
    sales = r1000(rnd.randint(4200, 9800) * 1000)
    cogs_ratio = rnd.choice([0.58, 0.6, 0.62, 0.64, 0.66])
    purchase = r1000(sales * cogs_ratio)
    beg_inv = r1000(rnd.randint(90, 260) * 1000)
    end_inv = r1000(rnd.randint(90, 260) * 1000)
    ar = r1000(rnd.randint(300, 900) * 1000)
    allow_rate = rnd.choice([1, 2, 3])
    allow_old = r1000(ar * allow_rate / 100 * rnd.choice([0.3, 0.4, 0.5, 0.6]))
    bldg = rnd.choice([1800, 2400, 3000, 3600]) * 1000
    bldg_life = rnd.choice([20, 25, 30])
    bldg_years = rnd.randint(2, 8)
    bldg_dep = bldg // bldg_life
    bldg_acc = bldg_dep * bldg_years
    eq = rnd.choice([400, 480, 600, 720, 800]) * 1000
    eq_rate = rnd.choice([20, 25, 40])
    eq_acc = r1000(eq * rnd.choice([0.2, 0.36, 0.4, 0.488]))
    loan = rnd.choice([400, 500, 600, 800, 1000]) * 1000
    loan_rate = rnd.choice([2, 3, 4, 5])
    loan_months = rnd.choice([m for m in (3, 4, 5, 6) if loan * loan_rate * m % 1200 == 0])  # 月割の利息が円単位で割り切れる月数だけ
    ins_pay = rnd.choice([24, 36, 48, 60]) * 1000
    ins_month = rnd.choice([6, 7, 8, 9, 10, 11, 12])  # 支払月（1年分を前払い）
    salary = r1000(sales * rnd.choice([0.12, 0.14, 0.16]))
    rent = rnd.choice([360, 480, 600, 720]) * 1000
    util = r1000(rnd.randint(60, 180) * 1000)
    comm = r1000(rnd.randint(60, 200) * 1000)
    fee = r1000(rnd.randint(30, 120) * 1000)
    cash = r1000(rnd.randint(80, 300) * 1000)
    bank = r1000(rnd.randint(600, 2000) * 1000)
    ap = r1000(rnd.randint(250, 700) * 1000)
    capital = rnd.choice([2000, 2500, 3000, 4000]) * 1000
    tb = {
        "現金": cash, "普通預金": bank, "売掛金": ar, "繰越商品": beg_inv, "建物": bldg, "備品": eq,
        "買掛金": ap, "借入金": loan, "貸倒引当金": allow_old, "建物減価償却累計額": bldg_acc,
        "備品減価償却累計額": eq_acc, "資本金": capital,
        "売上": sales, "受取手数料": fee, "仕入": purchase, "給料": salary, "支払家賃": rent,
        "水道光熱費": util, "通信費": comm, "保険料": ins_pay, "支払利息": r1000(loan * loan_rate / 100 * (12 - loan_months) / 12) or 1000,
    }
    extras = {}
    if variant % 2 == 0:
        short = rnd.choice([3, 4, 5, 6]) * 1000
        tb["現金過不足"] = short
        extras["現金過不足"] = short
    if variant % 3 == 0:
        tb["仮払法人税等"] = r1000(rnd.randint(60, 150) * 1000)
    if variant in (1, 4, 6):
        tb["仮払消費税"] = r1000(purchase * 0.1)
        tb["仮受消費税"] = r1000(sales * 0.1)
    if variant in (2, 5, 7):
        tb["受取地代"] = rnd.choice([120, 180, 240]) * 1000
    # 繰越利益剰余金で貸借を合わせる（足りなければ資本金を減らす）
    d = sum(v for a, v in tb.items() if nat(a) == "借")
    c = sum(v for a, v in tb.items() if nat(a) == "貸")
    re = d - c
    if re < 100000:
        tb["資本金"] -= (100000 - re + 99999) // 100000 * 100000  # 切り捨て可（10万円単位に切り上げ）
        d = sum(v for a, v in tb.items() if nat(a) == "借")
        c = sum(v for a, v in tb.items() if nat(a) == "貸")
        re = d - c
    tb["繰越利益剰余金"] = re
    params = dict(end_inv=end_inv, allow_rate=allow_rate, bldg_dep=bldg_dep, bldg_life=bldg_life, eq_rate=eq_rate,
                  loan_rate=loan_rate, loan_months=loan_months, ins_month=ins_month, ins_pay=ins_pay)
    return tb, params, extras


def adjust3(rnd, tb, prm, extras, variant):
    """3級の決算整理を行い、資料の文と Ledger を返す。"""
    L = Ledger({k: v for k, v in tb.items()})
    notes = []
    if extras.get("現金過不足"):
        short = extras["現金過不足"]
        known = rnd.choice([1, 2]) * 1000
        notes.append(f"現金過不足（借方残高）{yen(short)}円のうち{yen(known)}円は通信費の記入漏れと判明し、残りは原因不明である。")
        L.entry("現金過不足の整理", [("通信費", known), ("雑損", short - known)], [("現金過不足", short)])
    # 1 売上原価
    beg, end = L.tb["繰越商品"], prm["end_inv"]
    notes.append(f"期末商品棚卸高は{yen(end)}円である。売上原価は「仕入」の行で計算する。")
    L.entry("売上原価の計算", [("仕入", beg)], [("繰越商品", beg)])
    L.entry("売上原価の計算", [("繰越商品", end)], [("仕入", end)])
    # 2 貸倒引当金
    target = L.tb["売掛金"] * prm["allow_rate"] // 100
    old = L.tb["貸倒引当金"]
    notes.append(f"売掛金の期末残高に対して{prm['allow_rate']}%の貸倒引当金を差額補充法により設定する。")
    if target >= old:
        L.entry("貸倒引当金の設定", [("貸倒引当金繰入", target - old)], [("貸倒引当金", target - old)])
    else:
        L.entry("貸倒引当金の設定", [("貸倒引当金", old - target)], [("貸倒引当金戻入", old - target)])
    # 3 減価償却
    notes.append(f"建物は耐用年数{prm['bldg_life']}年・残存価額ゼロの定額法、備品は償却率{prm['eq_rate']}%の定率法で減価償却を行う（間接法）。")
    L.entry("減価償却（建物）", [("減価償却費", prm["bldg_dep"])], [("建物減価償却累計額", prm["bldg_dep"])])
    eq_dep = (L.tb["備品"] - L.tb["備品減価償却累計額"]) * prm["eq_rate"] // 100
    L.entry("減価償却（備品）", [("減価償却費", eq_dep)], [("備品減価償却累計額", eq_dep)])
    # 4 前払保険料
    m = prm["ins_month"]
    used = (3 - m + 12) % 12 + 1  # m月〜3月の月数
    prepaid = prm["ins_pay"] * (12 - used) // 12
    notes.append(f"保険料は{m}月1日に1年分を支払ったものである（会計期間は4月1日から3月31日まで）。前払分を月割で計上する。")
    if prepaid:
        L.entry("前払保険料", [("前払保険料", prepaid)], [("保険料", prepaid)])
    # 5 未払利息
    unpaid = L.tb["借入金"] * prm["loan_rate"] * prm["loan_months"] // 1200
    notes.append(f"借入金の利息（年利率{prm['loan_rate']}%）のうち{prm['loan_months']}か月分が未払いである（月割計算）。")
    L.entry("未払利息", [("支払利息", unpaid)], [("未払利息", unpaid)])
    # 6 貯蔵品
    if variant % 2 == 1:
        stamps = rnd.choice([2, 3, 4, 5]) * 1000
        notes.append(f"郵便切手の未使用分が{yen(stamps)}円ある（購入時に通信費で処理）。")
        L.entry("貯蔵品", [("貯蔵品", stamps)], [("通信費", stamps)])
    # 7 前受地代
    if "受取地代" in L.tb:
        adv = L.tb["受取地代"] // 6
        notes.append(f"受取地代のうち{yen(adv)}円は次期分である。")
        L.entry("前受地代", [("受取地代", adv)], [("前受地代", adv)])
    # 8 消費税
    if "仮払消費税" in L.tb:
        diff = L.tb["仮受消費税"] - L.tb["仮払消費税"]
        notes.append("消費税（税抜方式）の処理を行う。")
        L.entry("消費税の整理", [("仮受消費税", L.tb["仮受消費税"])], [("仮払消費税", L.tb["仮払消費税"]), ("未払消費税", diff)])
    # 9 未払給料・未収手数料
    if variant in (0, 3, 6):
        accrued = rnd.choice([20, 30, 40, 50]) * 1000
        notes.append(f"給料の未払分が{yen(accrued)}円ある。")
        L.entry("未払給料", [("給料", accrued)], [("未払給料", accrued)])
    if variant in (1, 4, 7):
        acc_fee = rnd.choice([10, 15, 20, 25]) * 1000
        notes.append(f"手数料の未収分が{yen(acc_fee)}円ある。")
        L.entry("未収手数料", [("未収手数料", acc_fee)], [("受取手数料", acc_fee)])
    # 10 法人税等（税引前当期純利益の30%）
    pre = L.net_income()
    tax = pre * 30 // 100  # 切り捨て可（問題文で100円未満切り捨てと指定）
    tax -= tax % 100
    prepaid_tax = L.tb.get("仮払法人税等", 0)
    notes.append("法人税、住民税及び事業税を税引前当期純利益の30%（100円未満切り捨て）で計上する。" +
                 (f"中間納付額{yen(prepaid_tax)}円は仮払法人税等で処理している。" if prepaid_tax else ""))
    if prepaid_tax:
        if tax < prepaid_tax:
            tax = prepaid_tax + 10000
        L.entry("法人税等", [("法人税、住民税及び事業税", tax)], [("仮払法人税等", prepaid_tax), ("未払法人税等", tax - prepaid_tax)])
    else:
        L.entry("法人税等", [("法人税、住民税及び事業税", tax)], [("未払法人税等", tax)])
    return L, notes


def tb_rows(L):
    """決算整理前残高試算表（資料として見せる）。"""
    rows = []
    for a, v in L.tb.items():
        rows.append([yen(v) if nat(a) == "借" else "", a, yen(v) if nat(a) == "貸" else ""])
    d, c = L.tb_totals()
    rows.append([yen(d), "合計", yen(c)])
    return rows


def explain_adjust(L):
    out = []
    for text, dr, cr in L.adj:
        out.append(f"{text}：{jtext(dr, cr)}")
    return out


BS_ORDER3 = ["現金", "普通預金", "売掛金", "商品", "貯蔵品", "前払費用", "未収収益", "建物", "備品"]


def statements3(P_, L, blanks):
    """3級の損益計算書・貸借対照表（勘定式）を作る。blanks に入れた行の金額を空欄にする。"""
    def amt(name, value):
        return P_.cell(value, name in blanks)
    # 損益計算書
    exp_rows = [("売上原価", L.signed("仕入"))]
    for a in ["給料", "支払家賃", "水道光熱費", "通信費", "保険料", "貸倒引当金繰入", "減価償却費", "支払利息", "雑損", "法人税、住民税及び事業税"]:
        v = L.signed(a) if a in L.accounts() else 0
        if v:
            exp_rows.append((a, v))
    rev_rows = [("売上高", L.signed("売上"))]
    for a in ["受取手数料", "受取地代", "貸倒引当金戻入", "雑益"]:
        v = L.signed(a) if a in L.accounts() else 0
        if v:
            rev_rows.append((a, v))
    ni = L.net_income()
    exp_rows.append(("当期純利益", ni))
    n = max(len(exp_rows), len(rev_rows))
    rows = []
    for i in range(n):
        l = exp_rows[i] if i < len(exp_rows) else ("", None)
        r = rev_rows[i] if i < len(rev_rows) else ("", None)
        rows.append([l[0], "" if l[1] is None else amt(l[0], l[1]), r[0], "" if r[1] is None else amt(r[0], r[1])])
    tot = sum(v for _, v in exp_rows)
    rows.append(["", yen(tot), "", yen(sum(v for _, v in rev_rows))])
    P_.table("損益計算書", ["費用", "金額", "収益", "金額"], rows)
    P_.check("損益計算書の貸借（費用＋当期純利益＝収益）", tot, sum(v for _, v in rev_rows))
    # 貸借対照表
    assets = []
    cash = L.signed("現金") + (L.signed("現金過不足") if "現金過不足" in L.accounts() else 0)
    assets.append(("現金", cash))
    assets.append(("普通預金", L.signed("普通預金")))
    ar, allow = L.signed("売掛金"), L.signed("貸倒引当金")
    assets.append(("売掛金", ar))
    assets.append(("　貸倒引当金", -allow))
    assets.append(("商品", L.signed("繰越商品")))
    if "貯蔵品" in L.accounts():
        assets.append(("貯蔵品", L.signed("貯蔵品")))
    pre_exp = L.signed("前払保険料") if "前払保険料" in L.accounts() else 0
    if pre_exp:
        assets.append(("前払費用", pre_exp))
    acc_rev = L.signed("未収手数料") if "未収手数料" in L.accounts() else 0
    if acc_rev:
        assets.append(("未収収益", acc_rev))
    assets.append(("建物", L.signed("建物")))
    assets.append(("　減価償却累計額（建物）", -L.signed("建物減価償却累計額")))
    assets.append(("備品", L.signed("備品")))
    assets.append(("　減価償却累計額（備品）", -L.signed("備品減価償却累計額")))
    liabs = [("買掛金", L.signed("買掛金")), ("借入金", L.signed("借入金"))]
    unpaid = sum(L.signed(a) for a in ("未払利息", "未払給料") if a in L.accounts())
    liabs.append(("未払費用", unpaid))
    if "前受地代" in L.accounts():
        liabs.append(("前受収益", L.signed("前受地代")))
    if "未払消費税" in L.accounts():
        liabs.append(("未払消費税", L.signed("未払消費税")))
    liabs.append(("未払法人税等", L.signed("未払法人税等")))
    liabs.append(("資本金", L.signed("資本金")))
    re_end = L.signed("繰越利益剰余金") + ni
    liabs.append(("繰越利益剰余金", re_end))
    n = max(len(assets), len(liabs))
    rows = []
    for i in range(n):
        l = assets[i] if i < len(assets) else ("", None)
        r = liabs[i] if i < len(liabs) else ("", None)
        if l[1] is None:
            lv = ""
        elif l[1] < 0:  # 控除する科目（貸倒引当金・減価償却累計額）は △ を付けて表示する。空欄なら △ の後ろに金額を入れる
            lv = dict(P_.blank(-l[1]), p="△") if l[0] in blanks else "△" + yen(-l[1])
        else:
            lv = amt(l[0], l[1])
        rows.append([l[0], lv, r[0], "" if r[1] is None else amt(r[0], r[1])])
    ta = sum(v for _, v in assets)
    tl = sum(v for _, v in liabs)
    rows.append(["", yen(ta), "", yen(tl)])
    P_.table("貸借対照表", ["資産", "金額", "負債及び純資産", "金額"], rows)
    P_.check("貸借対照表の貸借（資産＝負債＋純資産）", ta, tl)
    P_.check("当期純利益と繰越利益剰余金の増加", re_end - L.signed("繰越利益剰余金"), ni)
    return ni


def worksheet3(P_, L, blank_accounts):
    """8桁精算表。blank_accounts の行の修正記入・損益計算書・貸借対照表の金額を空欄にする。"""
    rows = []
    sums = [0] * 8
    for a in L.accounts():
        tb = L.tb.get(a, 0)
        d, c = L.dr.get(a, 0), L.cr.get(a, 0)
        bal = L.signed(a)
        is_pl = KIND[a] in (REV, EXP)
        side = nat(a)
        cells = [tb if side == "借" and tb else "", tb if side == "貸" and tb else "", d or "", c or ""]
        pl = [bal if is_pl and side == "借" else "", bal if is_pl and side == "貸" else ""]
        bs = [bal if not is_pl and side == "借" else "", bal if not is_pl and side == "貸" else ""]
        vals = cells + pl + bs
        for i, v in enumerate(vals):
            if isinstance(v, int):
                sums[i] += v
        out = [a]
        for i, v in enumerate(vals):
            if v == "" or v == 0:
                out.append("")
            elif a in blank_accounts and i >= 2:
                out.append(P_.blank(v))
            else:
                out.append(yen(v))
        rows.append(out)
    ni = L.net_income()
    rows.append(["当期純利益", "", "", "", "", P_.blank(ni), "", "", P_.blank(ni)])
    sums[4] += ni
    sums[7] += ni
    rows.append(["合計"] + [yen(x) for x in sums])
    P_.table("精算表", ["勘定科目", "試算表 借方", "試算表 貸方", "修正記入 借方", "修正記入 貸方", "損益計算書 借方", "損益計算書 貸方", "貸借対照表 借方", "貸借対照表 貸方"], rows, wide=True)
    P_.check("試算表欄の貸借", sums[0], sums[1])
    P_.check("修正記入欄の貸借", sums[2], sums[3])
    P_.check("損益計算書欄の貸借", sums[4], sums[5])
    P_.check("貸借対照表欄の貸借", sums[6], sums[7])
    return ni


def build_3kyu_daisanmon():
    out = []
    for i in range(8):
        rnd = random.Random(3300 + i)
        tb, prm, extras = setup3(rnd, i)
        L, notes = adjust3(rnd, tb, prm, extras, i)
        kind = "精算表" if i in (2, 5, 7) else "財務諸表"
        p = P(f"t3-3{i + 1}", 1, "第3問型", "k10", f"3級 第3問型 {kind}の作成（{i + 1}）", KB + " 第三 決算（3.決算整理・2.精算表・9.損益計算書と貸借対照表の作成）")
        d, c = L.tb_totals()
        p.check("決算整理前残高試算表の貸借", d, c)
        ad, ac = L.adjusted_totals()
        p.check("決算整理後残高試算表の貸借", ad, ac)
        p.intro(f"次の決算整理前残高試算表と決算整理事項にもとづいて、{'精算表の空欄' if kind == '精算表' else '損益計算書と貸借対照表の空欄'}に入る金額を答えなさい。会計期間は4月1日から3月31日までの1年間である。")
        p.table("決算整理前残高試算表", ["借方", "勘定科目", "貸方"], tb_rows(L))
        p.intro("【決算整理事項】", *[f"{k + 1}．{t}" for k, t in enumerate(notes)])
        if kind == "財務諸表":
            blanks = {"売上原価", "貸倒引当金繰入", "減価償却費", "支払利息", "法人税、住民税及び事業税", "当期純利益",
                      "　貸倒引当金", "商品", "前払費用", "未払費用", "繰越利益剰余金", "通信費", "保険料"}
            if i % 2 == 0:
                blanks |= {"雑損", "現金"}
            if "前受地代" in L.accounts():
                blanks |= {"受取地代", "前受収益"}
            if "未払消費税" in L.accounts():
                blanks.add("未払消費税")
            ni = statements3(p, L, blanks)
        else:
            blank_acc = {"繰越商品", "仕入", "貸倒引当金", "減価償却費", "支払利息", "保険料", "前払保険料", "未払利息", "法人税、住民税及び事業税"}
            ni = worksheet3(p, L, blank_acc)
        p.exp("決算整理仕訳は次のとおりです。", *explain_adjust(L),
              f"売上原価は 期首商品{yen(L.tb['繰越商品'])}円＋当期仕入{yen(L.tb['仕入'])}円−期末商品{yen(prm['end_inv'])}円＝{yen(L.signed('仕入'))}円です。",
              f"収益合計{yen(L.revenue())}円−費用合計{yen(L.expense())}円＝当期純利益{yen(ni)}円です。")
        out.append(p.done())
    return out


# ======================================================================== 3級 第2問型（勘定記入・補助簿・固定資産台帳・商品有高帳）
TEKIYO = ["前期繰越", "次期繰越", "損益", "普通預金", "現金", "前払保険料", "保険料", "未払利息", "支払利息",
          "前受地代", "受取地代", "未収利息", "受取利息", "繰越利益剰余金"]


def ledger_rows(P_, left, right, blank_keys):
    """勘定の記入（左右の行）。left/right は [(日付, 摘要, 金額, key)]。key が blank_keys にあれば摘要・金額を空欄にする。"""
    n = max(len(left), len(right))
    rows = []
    for i in range(n):
        row = []
        for side in (left, right):
            if i < len(side):
                dt, tk, am, key = side[i]
                row += [dt, P_.blank(tk, TEKIYO) if key in blank_keys else tk, P_.blank(am) if key in blank_keys else am]
            else:
                row += ["", "", ""]
        rows.append(row)
    tl, tr = sum(x[2] for x in left), sum(x[2] for x in right)
    rows.append(["", "", yen(tl), "", "", yen(tr)])
    return rows, tl, tr


def ledger_problem(i, kind, rnd):
    g = P(f"t3-2{i}", 1, "第2問型", "k10", "", KB + " 第三 3.決算整理（収益・費用の前受け・前払いと未収・未払い）・8.帳簿の締切")
    head = ["日付", "摘要", "借方", "日付", "摘要", "貸方"]
    if kind == "保険料":
        m = rnd.choice([7, 8, 9, 10, 11])
        a = rnd.choice([36, 48, 60, 72]) * 1000
        after = (m - 1 - 3) % 12  # 次期分（4月〜m-1月）の月数
        p1 = a * after // 12
        prev = a - rnd.choice([0, 12000])  # 前期に支払った1年分（保険料の改定で異なることがある）
        p0 = prev * after // 12
        exp_ = p0 + a - p1
        g.d["title"] = "3級 第2問型 勘定記入（保険料・前払保険料）"
        g.intro(f"当社（会計期間は4月1日〜3月31日）は、毎年{m}月1日に向こう1年分の火災保険料を普通預金口座から支払っている。前期の支払額は{yen(prev)}円、当期の支払額は{yen(a)}円である。前期末には前期の支払額のうち次期分（{yen(p0)}円）を前払保険料に振り替え、当期首に再振替仕訳を行った。",
                "決算で前払分を月割で計上し、各勘定を締め切った。保険料勘定と前払保険料勘定の空欄に入る摘要（選択）と金額を答えなさい。")
        L1 = [("4/1", "前払保険料", p0, "a"), (f"{m}/1", "普通預金", a, "x")]
        R1 = [("3/31", "前払保険料", p1, "b"), ("3/31", "損益", exp_, "c")]
        rows, tl, tr = ledger_rows(g, L1, R1, {"a", "b", "c"})
        g.table("保険料", head, rows)
        L2 = [("4/1", "前期繰越", p0, "x"), ("3/31", "保険料", p1, "d")]
        R2 = [("4/1", "保険料", p0, "x"), ("3/31", "次期繰越", p1, "e")]
        rows2, tl2, tr2 = ledger_rows(g, L2, R2, {"d", "e"})
        g.table("前払保険料", head, rows2)
        g.exp(f"期首の再振替仕訳：（借）保険料 {yen(p0)} ／（貸）前払保険料 {yen(p0)}",
              f"次期分は{m}月1日に支払った1年分のうち、4月から{m - 1}月までの{after}か月分で、{yen(a)}円×{after}/12＝{yen(p1)}円です。決算で（借）前払保険料／（貸）保険料と振り替えます。",
              f"当期の保険料（損益勘定へ振り替える額）は{yen(p0)}円＋{yen(a)}円−{yen(p1)}円＝{yen(exp_)}円です。前払保険料勘定は次期繰越で締め切ります（英米式決算法）。")
    elif kind == "支払利息":
        loan = rnd.choice([600, 800, 1200]) * 1000
        rate = rnd.choice([3, 4, 5])
        m = rnd.choice([5, 6, 7, 8])  # 利払月（半年ごと：m月末とm+6月末）
        half = loan * rate // 200
        m2 = (m + 6 - 1) % 12 + 1
        acc_m = (3 - m2) % 12  # 最後の利払日の翌月から3月までの月数
        u = loan * rate * acc_m // 1200
        g.d["title"] = "3級 第2問型 勘定記入（支払利息・未払利息）"
        g.intro(f"当社（会計期間は4月1日〜3月31日）は、借入金{yen(loan)}円（年利率{rate}%）の利息を、毎年{m}月末と{m2}月末に半年分ずつ普通預金口座から支払っている。前期末に未払利息{yen(u)}円を計上し、当期首に再振替仕訳を行った。",
                "当期末にも同じ方法で未払利息を計上し、各勘定を締め切った。支払利息勘定と未払利息勘定の空欄に入る摘要（選択）と金額を答えなさい。")
        exp_ = half * 2 - u + u
        L1 = [(f"{m}/末", "普通預金", half, "x"), (f"{m2}/末", "普通預金", half, "y"), ("3/31", "未払利息", u, "a")]
        R1 = [("4/1", "未払利息", u, "b"), ("3/31", "損益", exp_, "c")]
        rows, tl, tr = ledger_rows(g, L1, R1, {"a", "b", "c"})
        g.table("支払利息", head, rows)
        L2 = [("4/1", "支払利息", u, "x"), ("3/31", "次期繰越", u, "d")]
        R2 = [("4/1", "前期繰越", u, "x"), ("3/31", "支払利息", u, "e")]
        rows2, tl2, tr2 = ledger_rows(g, L2, R2, {"d", "e"})
        g.table("未払利息", head, rows2)
        g.exp(f"半年分の利息は{yen(loan)}円×{rate}%×6/12＝{yen(half)}円です。",
              f"{m2}月末の利払いの後、3月末までの{acc_m}か月分が未払いで、{yen(loan)}円×{rate}%×{acc_m}/12＝{yen(u)}円です（前期末も同額）。",
              f"期首の再振替仕訳は（借）未払利息 {yen(u)} ／（貸）支払利息 {yen(u)}、決算は（借）支払利息 {yen(u)} ／（貸）未払利息 {yen(u)}です。",
              f"当期の支払利息は{yen(half)}円×2回−{yen(u)}円＋{yen(u)}円＝{yen(exp_)}円で、損益勘定に振り替えます。")
    else:  # 受取地代（前受）
        mon = rnd.choice([20, 25, 30]) * 1000
        m = rnd.choice([6, 7, 9])  # 半年分ずつ前受け：m月1日とm+6月1日
        m2 = (m + 6 - 1) % 12 + 1
        adv_months = sum(max(0, (r - 4) % 12 + 5 - 11) for r in (m, m2))  # 次期（4月以降）に入る月数
        v = mon * adv_months
        half = mon * 6
        rev = half * 2 + v - v
        g.d["title"] = "3級 第2問型 勘定記入（受取地代・前受地代）"
        g.intro(f"当社（会計期間は4月1日〜3月31日）は、所有する土地を月額{yen(mon)}円で貸しており、毎年{m}月1日と{m2}月1日に向こう半年分の地代を普通預金口座で受け取っている。前期末に前受地代{yen(v)}円を計上し、当期首に再振替仕訳を行った。",
                "当期末にも次期分を前受地代に振り替え、各勘定を締め切った。受取地代勘定と前受地代勘定の空欄に入る摘要（選択）と金額を答えなさい。")
        L1 = [("3/31", "前受地代", v, "a"), ("3/31", "損益", rev, "b")]
        R1 = [("4/1", "前受地代", v, "c"), (f"{m}/1", "普通預金", half, "x"), (f"{m2}/1", "普通預金", half, "y")]
        rows, tl, tr = ledger_rows(g, L1, R1, {"a", "b", "c"})
        g.table("受取地代", head, rows)
        L2 = [("4/1", "受取地代", v, "x"), ("3/31", "次期繰越", v, "d")]
        R2 = [("4/1", "前期繰越", v, "x"), ("3/31", "受取地代", v, "e")]
        rows2, tl2, tr2 = ledger_rows(g, L2, R2, {"d", "e"})
        g.table("前受地代", head, rows2)
        last = m2 if (m2 - 4) % 12 > (m - 4) % 12 else m
        g.exp(f"{last}月1日に受け取った半年分（{last}月〜{(last + 4) % 12 + 1}月）のうち、4月以降の{adv_months}か月分が次期分で、{yen(mon)}円×{adv_months}＝{yen(v)}円です（前期末も同額）。",
              f"期首の再振替仕訳は（借）前受地代／（貸）受取地代、決算の仕訳は（借）受取地代／（貸）前受地代（各{yen(v)}円）です。",
              f"当期の受取地代は{yen(v)}円＋{yen(half)}円×2回−{yen(v)}円＝{yen(rev)}円で、損益勘定に振り替えます。")
    g.check("1つ目の勘定の貸借", tl, tr)
    g.check("2つ目の勘定の貸借", tl2, tr2)
    return g.done()


BOOKS = ["現金出納帳", "当座預金出納帳", "仕入帳", "売上帳", "商品有高帳", "売掛金元帳", "買掛金元帳", "固定資産台帳"]


def hojobo_problem(i, rnd):
    g = P(f"t3-2{i}", 1, "第2問型", "k09", "3級 第2問型 補助簿の選択", KB + " 第一 4.帳簿 イ.補助簿")
    pool = [
        ("商品を仕入れ、代金のうち一部は現金で支払い、残額は掛けとした。", {"現金出納帳", "仕入帳", "商品有高帳", "買掛金元帳"}),
        ("得意先に商品を売り上げ、代金は掛けとした。当社負担の発送運賃は現金で支払った。", {"売上帳", "商品有高帳", "売掛金元帳", "現金出納帳"}),
        ("得意先から売掛金を回収し、当座預金口座に入金された。", {"当座預金出納帳", "売掛金元帳"}),
        ("仕入先に対する買掛金を当座預金口座から支払った。", {"当座預金出納帳", "買掛金元帳"}),
        ("営業用の備品を購入し、代金は現金で支払った。", {"現金出納帳", "固定資産台帳"}),
        ("掛けで仕入れた商品の一部を品違いのため返品し、買掛金と相殺した。", {"仕入帳", "商品有高帳", "買掛金元帳"}),
        ("掛けで売り上げた商品の一部が品違いで返品され、売掛金と相殺した。", {"売上帳", "商品有高帳", "売掛金元帳"}),
        ("不用になった備品を売却し、代金は当座預金口座に振り込まれた。", {"当座預金出納帳", "固定資産台帳"}),
    ]
    picks = rnd.sample(pool, 4)
    g.intro("次の取引を記入する補助簿に「○」を、記入しない補助簿に「－」を選びなさい（商品有高帳を作成している。普通預金・電子記録債権の取引はない）。")
    rows = []
    total_o = 0
    for k, (t, books) in enumerate(picks, 1):
        row = [f"{k}．{t}"]
        for b in BOOKS:
            v = "○" if b in books else "－"
            total_o += v == "○"
            row.append(g.blank(v, ["○", "－"]))
        rows.append(row)
    g.table("補助簿の選択", ["取引"] + BOOKS, rows, wide=True)
    g.exp(*[f"{k}．{t} → {'・'.join(b for b in BOOKS if b in books)}" for k, (t, books) in enumerate(picks, 1)],
          "現金・当座預金の増減はそれぞれの出納帳、商品の受払いは仕入帳または売上帳と商品有高帳、得意先・仕入先ごとの掛けは売掛金元帳・買掛金元帳、有形固定資産の取得・売却は固定資産台帳に記入します。")
    g.check("○の数", total_o, sum(len(b) for _, b in picks))
    return g.done()


def kotei_problem(i, rnd):
    g = P(f"t3-2{i}", 1, "第2問型", "k06", "3級 第2問型 固定資産台帳", KB + " 第二 10.有形固定資産 オ.減価償却・ク.固定資産台帳")
    assets = []
    for name, cost, life, years in (("備品A", rnd.choice([600, 720, 900]) * 1000, rnd.choice([5, 6]), rnd.choice([1, 2, 3])),
                                    ("備品B", rnd.choice([480, 600, 960]) * 1000, rnd.choice([4, 6, 8]), rnd.choice([1, 2])),
                                    ("備品C", rnd.choice([360, 540, 720]) * 1000, rnd.choice([3, 6]), 0)):
        annual = cost // life
        if years == 0:
            mon = rnd.choice([6, 9, 10])  # 当期の取得月（月割で償却する月数を mon とする）
            months = (3 - mon) % 12 + 1
            acc0, dep = 0, annual * months // 12
            date = f"X5年{mon}月1日"
            c_months, c_mon = months, mon
        else:
            months = 12
            acc0, dep = annual * years, annual
            date = f"X{5 - years}年4月1日"
        assets.append((name, date, cost, life, acc0, dep, cost - acc0 - dep))
    g.intro("当期（X5年4月1日〜X6年3月31日）の固定資産台帳の空欄に入る金額を答えなさい。いずれも残存価額ゼロの定額法で、期中に取得したものは月割で償却する。")
    rows = []
    for name, date, cost, life, acc0, dep, bv in assets:
        rows.append([name, date, yen(cost), f"{life}年", g.blank(acc0) if acc0 else "0", g.blank(dep), g.blank(bv)])
    tc = sum(a[2] for a in assets); ta = sum(a[4] for a in assets); td = sum(a[5] for a in assets); tb = sum(a[6] for a in assets)
    rows.append(["合計", "", yen(tc), "", g.blank(ta), g.blank(td), yen(tb)])
    g.table("固定資産台帳（当期）", ["名称", "取得日", "取得原価", "耐用年数", "期首減価償却累計額", "当期減価償却費", "期末帳簿価額"], rows, wide=True)
    g.exp(*[f"{n}：年間の減価償却費は{yen(c)}円÷{l}年＝{yen(c // l)}円。期首の累計額{yen(a0)}円、当期{yen(d)}円で、期末帳簿価額は{yen(c)}円−{yen(a0)}円−{yen(d)}円＝{yen(b)}円です。"
            for n, dt, c, l, a0, d, b in assets],
          f"当期に取得した備品Cは、取得した{c_mon}月から3月までの{c_months}か月分を月割で計上します（{yen(assets[2][2] // assets[2][3])}円×{c_months}/12＝{yen(assets[2][5])}円）。")
    g.check("取得原価−期首累計額−当期償却費＝期末帳簿価額（合計）", tc - ta - td, tb)
    return g.done()


def arikata_problem(i, rnd):
    g = P(f"t3-2{i}", 1, "第2問型", "k03", "3級 第2問型 商品有高帳（先入先出法）", KB + " 第二 7.商品の売買 キ.商品有高帳(先入先出法、移動平均法)")
    q0, u0 = rnd.choice([40, 50, 60]), rnd.choice([500, 600, 700])
    q1, u1 = rnd.choice([100, 120, 150]), u0 + rnd.choice([20, 40, 50])
    s1 = q0 + rnd.choice([20, 30, 40])
    q2, u2 = rnd.choice([80, 100]), u1 + rnd.choice([10, 20, 30])
    s2 = rnd.choice([60, 80, 90])
    lots = [[q0, u0], [q1, u1]]
    def issue(qty):
        out = []
        while qty:
            take = min(qty, lots[0][0])
            out.append((take, lots[0][1]))
            lots[0][0] -= take
            qty -= take
            if lots[0][0] == 0:
                lots.pop(0)
        return out
    rows = [["4/1", "前月繰越", q0, u0, yen(q0 * u0), "", "", "", q0, u0, yen(q0 * u0)]]

    def add(date, memo, recv, outs):
        """1つの取引の行。受入・払出と、取引後の残高（単価ごとに分けて書く）を並べる。残高の金額は空欄。"""
        bal = [tuple(x) for x in lots]
        for k in range(max(len(outs), len(bal), 1)):
            r = [date if k == 0 else "", memo if k == 0 else ""]
            r += [recv[0], recv[1], yen(recv[0] * recv[1])] if recv and k == 0 else ["", "", ""]
            r += [outs[k][0], outs[k][1], g.blank(outs[k][0] * outs[k][1])] if k < len(outs) else ["", "", ""]
            r += [bal[k][0], bal[k][1], g.blank(bal[k][0] * bal[k][1])] if k < len(bal) else ["", "", ""]
            rows.append(r)

    add("4/8", "仕入", (q1, u1), [])
    out1 = issue(s1)
    add("4/15", "売上", None, out1)
    lots.append([q2, u2])
    add("4/20", "仕入", (q2, u2), [])
    out2 = issue(s2)
    add("4/26", "売上", None, out2)
    issued_total = sum(q * u for q, u in out1 + out2)
    end_q = sum(x[0] for x in lots)
    end_amt = sum(x[0] * x[1] for x in lots)
    rows.append(["4/30", "次月繰越", "", "", "", end_q, "", g.blank(end_amt), "", "", ""])
    rec_total = q0 * u0 + q1 * u1 + q2 * u2
    g.intro("次の資料にもとづいて、先入先出法により商品有高帳（4月）の空欄（払出欄・残高欄の金額と次月繰越の金額）を答えなさい。残高欄は、単価の異なるものを行を分けて記入している。",
            f"4/1 前月繰越 {q0}個（@{u0}円）、4/8 仕入 {q1}個（@{u1}円）、4/15 売上 {s1}個、4/20 仕入 {q2}個（@{u2}円）、4/26 売上 {s2}個")
    g.table("商品有高帳（A商品・先入先出法）", ["日付", "摘要", "受入 数量", "受入 単価", "受入 金額", "払出 数量", "払出 単価", "払出 金額", "残高 数量", "残高 単価", "残高 金額"], rows, wide=True)
    g.exp("先入先出法では、先に受け入れた単価の商品から払い出します。残高は単価ごとに分けて、数量×単価で金額を書きます。",
          f"4/15の払出しは " + "＋".join(f"{q}個×@{u}円" for q, u in out1) + f"＝{yen(sum(q * u for q, u in out1))}円です。",
          f"4/26の払出しは " + "＋".join(f"{q}個×@{u}円" for q, u in out2) + f"＝{yen(sum(q * u for q, u in out2))}円です。",
          f"月末の残高は " + "＋".join(f"{q}個×@{u}円" for q, u in lots) + f"＝{yen(end_amt)}円です。")
    g.check("受入合計＝払出合計＋次月繰越", rec_total, issued_total + end_amt)
    return g.done()


def build_3kyu_dainimon():
    out = []
    kinds = ["保険料", "支払利息", "受取地代", "保険料"]
    for k, kind in enumerate(kinds, 1):
        out.append(ledger_problem(k, kind, random.Random(3200 + k)))
    out.append(hojobo_problem(5, random.Random(3205)))
    out.append(hojobo_problem(6, random.Random(3206)))
    out.append(kotei_problem(7, random.Random(3207)))
    out.append(kotei_problem(8, random.Random(3208)))
    out.append(arikata_problem(9, random.Random(3209)))
    for k, spec in enumerate(GOKU, 1):
        out.append(goku_problem(k, random.Random(3210 + k), spec))
    return out


# ======================================================================== 2級 第2問型（株主資本等変動計算書・連結）
def ssk_problem(i, rnd):
    g = P(f"t2-2{i}", 2, "第2問型", "k16", "2級 第2問型 株主資本等変動計算書", KB + " 第三 11.株主資本等変動計算書※・第四 株式会社会計")
    cap = rnd.choice([10000, 12000, 15000, 20000]) * 1000
    cres = cap * rnd.choice([10, 12, 15]) // 100
    lres = cap * rnd.choice([3, 5, 6]) // 100
    bet = rnd.choice([200, 300, 400]) * 1000
    re0 = rnd.choice([1800, 2400, 3000, 3600]) * 1000
    issue_n, issue_p = rnd.choice([100, 200, 300]), rnd.choice([50, 60, 80]) * 1000
    issue = issue_n * issue_p
    issue_cap = issue // 2
    div = rnd.choice([600, 800, 1000, 1200]) * 1000
    if i == 3:  # 1問は、準備金の合計が資本金の4分の1に近く、積立額が配当の10分の1より少なくなる場合にする
        lres = cap // 4 - cres - div // 20
    bet_add = rnd.choice([100, 150, 200]) * 1000
    ni = rnd.choice([900, 1200, 1500, 1800]) * 1000
    # 増資は株主総会（配当の決議）の後に行うとし、準備金の上限は配当決議時点の資本金で判定する
    room = cap // 4 - (cres + lres)
    reserve = min(div // 10, max(room, 0))
    g.intro(f"当期（X5年4月1日〜X6年3月31日）の純資産の変動は次のとおりである。株主資本等変動計算書の空欄に入る金額を答えなさい（減少は△を付けずに金額だけ答える）。",
            f"1．6月の株主総会で、繰越利益剰余金を財源とする配当{yen(div)}円、会社法の規定による利益準備金の積立て、別途積立金{yen(bet_add)}円の積立てを決議した。",
            f"2．9月に増資を行い、株式{issue_n}株を1株{yen(issue_p)}円で発行し、払込金額の2分の1を資本金、残りを資本準備金とした。",
            f"3．当期純利益は{yen(ni)}円であった。",
            f"当期首残高：資本金{yen(cap)}円、資本準備金{yen(cres)}円、利益準備金{yen(lres)}円、別途積立金{yen(bet)}円、繰越利益剰余金{yen(re0)}円")
    cols = ["資本金", "資本準備金", "利益準備金", "別途積立金", "繰越利益剰余金", "株主資本合計"]
    start = [cap, cres, lres, bet, re0]
    rows_def = [
        ("新株の発行", [issue_cap, issue - issue_cap, 0, 0, 0]),
        ("剰余金の配当", [0, 0, reserve, 0, -(div + reserve)]),
        ("別途積立金の積立て", [0, 0, 0, bet_add, -bet_add]),
        ("当期純利益", [0, 0, 0, 0, ni]),
    ]
    rows = [["当期首残高"] + [yen(x) for x in start] + [yen(sum(start))]]
    for name, vals in rows_def:
        r = [name]
        for k, v in enumerate(vals):
            if v == 0:
                r.append("")
            elif name == "当期純利益" or (name == "新株の発行" and k == 0):
                r.append(("△" if v < 0 else "") + yen(abs(v)))
            else:
                r.append(g.blank(abs(v)))
        tot = sum(vals)
        r.append(g.blank(abs(tot)) if name in ("剰余金の配当", "新株の発行") else (("△" if tot < 0 else "") + yen(abs(tot)) if tot else ""))
        rows.append(r)
    delta = [sum(v[k] for _, v in rows_def) for k in range(5)]
    end = [start[k] + delta[k] for k in range(5)]
    rows.append(["当期末残高"] + [g.blank(x) for x in end] + [g.blank(sum(end))])
    g.table("株主資本等変動計算書（株主資本の部分）", ["項目"] + cols, rows, wide=True)
    g.exp(f"利益準備金の積立額：配当{yen(div)}円の10分の1は{yen(div // 10)}円です。配当を決議した6月時点（増資前）の資本金の4分の1（{yen(cap // 4)}円）と準備金の合計（{yen(cres + lres)}円）の差は{yen(max(room, 0))}円なので、積立額は{yen(reserve)}円です。",
          f"剰余金の配当では、繰越利益剰余金が配当{yen(div)}円と積立額{yen(reserve)}円の合計{yen(div + reserve)}円減り、利益準備金が{yen(reserve)}円増えます（株主資本合計は配当額だけ減ります）。",
          f"新株の発行：払込金額{yen(issue)}円の2分の1の{yen(issue_cap)}円が資本金、残り{yen(issue - issue_cap)}円が資本準備金です。",
          f"当期末の繰越利益剰余金は{yen(re0)}円−{yen(div + reserve)}円−{yen(bet_add)}円＋{yen(ni)}円＝{yen(end[4])}円です。")
    g.check("株主資本合計の増減＝増資＋当期純利益−配当", sum(end) - sum(start), issue + ni - div)
    return g.done()


def renketsu_problem(i, rnd):
    g = P(f"t2-2{i}", 2, "第2問型", "k17", "2級 第2問型 連結財務諸表の金額", KB + " 第六 連結会計")
    pct = rnd.choice([60, 70, 80])
    s_cap = rnd.choice([2000, 3000, 4000]) * 1000
    s_re0 = rnd.choice([500, 800, 1000, 1200]) * 1000
    premium = rnd.choice([100, 200, 300, 400]) * 1000
    cost = (s_cap + s_re0) * pct // 100 + premium
    goodwill0 = premium
    amort = goodwill0 // 10
    s_ni = rnd.choice([400, 500, 600, 800]) * 1000
    p_ni = rnd.choice([1200, 1500, 1800]) * 1000
    s_re1 = s_re0 + s_ni
    p_sales, p_cogs = rnd.choice([12000, 15000]) * 1000, 0
    p_cogs = p_sales * 70 // 100
    s_sales = rnd.choice([5000, 6000, 8000]) * 1000
    s_cogs = s_sales * 75 // 100
    inter = rnd.choice([1000, 1500, 2000]) * 1000   # P社からS社への売上高
    markup = 25                                       # 原価に25%の利益を加算
    s_inv_from_p = rnd.choice([200, 250, 300, 400]) * 1000
    unreal = s_inv_from_p * markup // (100 + markup)
    ar_inter = rnd.choice([200, 300, 400]) * 1000
    p_ar, s_ar = rnd.choice([1500, 2000]) * 1000 + ar_inter, rnd.choice([800, 1000]) * 1000
    p_inv, s_inv = rnd.choice([900, 1200]) * 1000, rnd.choice([500, 700]) * 1000 + s_inv_from_p
    p_ap, s_ap = rnd.choice([1000, 1200]) * 1000, rnd.choice([600, 800]) * 1000 + ar_inter
    p_cap, p_re1 = rnd.choice([8000, 10000]) * 1000, rnd.choice([3000, 4000]) * 1000
    p_liab, s_liab = rnd.choice([2000, 3000]) * 1000, rnd.choice([1000, 1500]) * 1000
    p_other = p_liab + p_ap + p_cap + p_re1 - (p_ar + p_inv + cost)
    s_other = s_liab + s_ap + s_cap + s_re1 - (s_ar + s_inv)
    nci = (s_cap + s_re1) * (100 - pct) // 100
    nci_ni = s_ni * (100 - pct) // 100
    # 連結貸借対照表
    c_other = p_other + s_other
    c_ar = p_ar + s_ar - ar_inter
    c_inv = p_inv + s_inv - unreal
    c_good = goodwill0 - amort
    c_assets = c_other + c_ar + c_inv + c_good
    c_liab = p_liab + s_liab
    c_ap = p_ap + s_ap - ar_inter
    c_re = p_re1 + (s_re1 - s_re0) * pct // 100 - amort - unreal
    c_total = c_liab + c_ap + p_cap + c_re + nci
    c_sales = p_sales + s_sales - inter
    c_cogs = p_cogs + s_cogs - inter + unreal
    parent_ni = p_ni + s_ni - amort - unreal - nci_ni
    g.intro(f"P社はX5年3月31日にS社の発行済株式の{pct}%を{yen(cost)}円で取得し、支配を獲得した。支配獲得日のS社の純資産は、資本金{yen(s_cap)}円、利益剰余金{yen(s_re0)}円であった（S社の資産・負債の時価は帳簿価額と同じ）。",
            f"当期（X5年4月1日〜X6年3月31日）の資料は次のとおりである。のれんは10年で定額法により償却する。S社は配当を行っていない。",
            f"1．S社の当期純利益は{yen(s_ni)}円、P社の当期純利益は{yen(p_ni)}円である。",
            f"2．P社は当期からS社に商品を販売しており、P社のS社への売上高は{yen(inter)}円である。P社は原価に{markup}%の利益を加えて販売している。",
            f"3．S社の期末商品のうち{yen(s_inv_from_p)}円はP社から仕入れたものである。",
            f"4．P社の売掛金のうち{yen(ar_inter)}円はS社に対するものである（貸倒引当金は設定していない）。",
            f"5．個別財務諸表の金額：売上高 P社{yen(p_sales)}円・S社{yen(s_sales)}円、売上原価 P社{yen(p_cogs)}円・S社{yen(s_cogs)}円、売掛金 P社{yen(p_ar)}円・S社{yen(s_ar)}円、商品 P社{yen(p_inv)}円・S社{yen(s_inv)}円、買掛金 P社{yen(p_ap)}円・S社{yen(s_ap)}円、利益剰余金（期末）P社{yen(p_re1)}円・S社{yen(s_re1)}円",
            "当期（X6年3月31日）の連結財務諸表の空欄に入る金額を答えなさい。")
    rows = [["のれん", g.blank(c_good)], ["売掛金", g.blank(c_ar)], ["商品", g.blank(c_inv)], ["買掛金", g.blank(c_ap)],
            ["利益剰余金", g.blank(c_re)], ["非支配株主持分", g.blank(nci)], ["売上高", g.blank(c_sales)], ["売上原価", g.blank(c_cogs)],
            ["非支配株主に帰属する当期純利益", g.blank(nci_ni)], ["親会社株主に帰属する当期純利益", g.blank(parent_ni)]]
    g.table("連結財務諸表の金額（X6年3月31日）", ["項目", "金額"], rows)
    g.exp(f"のれん：取得価額{yen(cost)}円−S社の純資産{yen(s_cap + s_re0)}円×{pct}%＝{yen(goodwill0)}円。当期の償却額は{yen(amort)}円で、残高は{yen(c_good)}円です。",
          f"非支配株主持分：（資本金{yen(s_cap)}円＋利益剰余金{yen(s_re1)}円）×{100 - pct}%＝{yen(nci)}円。非支配株主に帰属する当期純利益はS社の当期純利益{yen(s_ni)}円×{100 - pct}%＝{yen(nci_ni)}円です。",
          f"未実現利益（ダウンストリーム）：{yen(s_inv_from_p)}円×{markup}/{100 + markup}＝{yen(unreal)}円を商品から減らし、売上原価に加えます。",
          f"売上高・売上原価：内部取引{yen(inter)}円を相殺します。売上高は{yen(p_sales)}円＋{yen(s_sales)}円−{yen(inter)}円＝{yen(c_sales)}円、売上原価は{yen(p_cogs)}円＋{yen(s_cogs)}円−{yen(inter)}円＋{yen(unreal)}円＝{yen(c_cogs)}円です。",
          f"売掛金・買掛金：内部の債権債務{yen(ar_inter)}円を相殺します。",
          f"利益剰余金：P社{yen(p_re1)}円＋S社の支配獲得後の増加額{yen(s_re1 - s_re0)}円×{pct}%−のれん償却{yen(amort)}円−未実現利益{yen(unreal)}円＝{yen(c_re)}円です。",
          f"親会社株主に帰属する当期純利益：{yen(p_ni)}円＋{yen(s_ni)}円−{yen(amort)}円−{yen(unreal)}円−{yen(nci_ni)}円＝{yen(parent_ni)}円です。")
    g.check("連結貸借対照表の貸借（資産＝負債＋純資産）", c_assets, c_total)
    g.check("個別貸借対照表の諸資産が正", int(p_other > 0 and s_other > 0), 1)
    g.check("利益剰余金の増加＝親会社株主に帰属する当期純利益（配当なし）", c_re - (p_re1 - p_ni), parent_ni)
    return g.done()


# ======================================================================== 2級 第3問型（報告式の財務諸表）
KIND.update({"現金預金": ASSET, "長期借入金": LIAB, "投資有価証券": ASSET})


def build_2kyu_daisanmon():
    out = []
    for i in range(6):
        rnd = random.Random(2300 + i)
        sales = r1000(rnd.randint(18000, 30000) * 1000)
        purchase = r1000(sales * rnd.choice([0.6, 0.62, 0.65]))
        beg = r1000(rnd.randint(600, 1200) * 1000)
        unit = rnd.choice([400, 500, 600, 800])
        book_q = rnd.choice([1500, 2000, 2400])
        act_q = book_q - rnd.choice([20, 30, 40, 50])
        nrv = unit - rnd.choice([20, 40, 50])
        end_book = unit * book_q
        ar = r1000(rnd.randint(2000, 4000) * 1000)
        allow_old = r1000(ar * 0.008)
        sec_cost = rnd.choice([600, 800, 1000]) * 1000
        sec_mkt = sec_cost + rnd.choice([-60, -40, 30, 50]) * 1000
        htm_face = rnd.choice([1000, 2000]) * 1000
        htm_cost = htm_face * rnd.choice([96, 97, 98]) // 100
        htm_years_total = rnd.choice([5, 10])
        htm_years_passed = rnd.choice([1, 2])
        htm_amort = (htm_face - htm_cost) // htm_years_total
        htm_book = htm_cost + htm_amort * htm_years_passed
        bldg = rnd.choice([12000, 15000, 18000]) * 1000
        bldg_life = rnd.choice([30, 40, 50])
        bldg_acc = bldg // bldg_life * rnd.choice([5, 8, 10])
        eq = rnd.choice([2000, 2400, 3000]) * 1000
        eq_acc = r1000(eq * rnd.choice([0.36, 0.488, 0.6]))
        eq_rate = 20
        retire_add = rnd.choice([300, 400, 500]) * 1000
        loan = rnd.choice([3000, 4000, 5000]) * 1000
        loan_rate = rnd.choice([2, 3])
        ins = rnd.choice([360, 480, 600]) * 1000
        tb = {"現金預金": r1000(rnd.randint(3000, 6000) * 1000), "売掛金": ar, "売買目的有価証券": sec_cost, "繰越商品": beg,
              "建物": bldg, "備品": eq, "満期保有目的債券": htm_book,
              "買掛金": r1000(rnd.randint(1500, 3000) * 1000), "長期借入金": loan, "退職給付引当金": rnd.choice([1200, 1500, 1800]) * 1000,
              "貸倒引当金": allow_old, "建物減価償却累計額": bldg_acc, "備品減価償却累計額": eq_acc,
              "資本金": rnd.choice([10000, 15000]) * 1000, "利益準備金": rnd.choice([800, 1200]) * 1000,
              "売上": sales, "有価証券利息": htm_face * rnd.choice([1, 2]) // 100, "仕入": purchase,
              "給料": r1000(sales * 0.12), "保険料": ins, "支払家賃": 0, "支払利息": loan * loan_rate // 100 * 9 // 12}
        tb.pop("支払家賃")
        tb["支払リース料"] = rnd.choice([600, 720, 840]) * 1000
        tb["仮払法人税等"] = rnd.choice([300, 400, 500]) * 1000
        d = sum(v for a, v in tb.items() if nat(a) == "借"); c = sum(v for a, v in tb.items() if nat(a) == "貸")
        if d - c < 500000:
            tb["資本金"] -= (500000 - (d - c) + 999999) // 1000000 * 1000000  # 切り捨て可（100万円単位に切り上げ）
            d = sum(v for a, v in tb.items() if nat(a) == "借"); c = sum(v for a, v in tb.items() if nat(a) == "貸")
        tb["繰越利益剰余金"] = d - c
        L = Ledger(tb)
        notes = []
        loss = (book_q - act_q) * unit
        evl = act_q * (unit - nrv)
        notes.append(f"期末商品の帳簿棚卸高は{book_q}個（原価@{unit}円）、実地棚卸数量は{act_q}個、正味売却価額は@{nrv}円である。棚卸減耗損と商品評価損は売上原価に算入する。")
        L.entry("売上原価", [("仕入", beg)], [("繰越商品", beg)])
        L.entry("売上原価", [("繰越商品", end_book)], [("仕入", end_book)])
        L.entry("棚卸減耗損・商品評価損", [("棚卸減耗損", loss), ("商品評価損", evl)], [("繰越商品", loss + evl)])
        L.entry("売上原価への算入", [("仕入", loss + evl)], [("棚卸減耗損", loss), ("商品評価損", evl)])
        target = ar * 2 // 100
        notes.append("売掛金の期末残高に対して2%の貸倒引当金を差額補充法により設定する。")
        L.entry("貸倒引当金", [("貸倒引当金繰入", target - allow_old)], [("貸倒引当金", target - allow_old)])
        notes.append(f"売買目的有価証券の期末の時価は{yen(sec_mkt)}円である。")
        if sec_mkt >= sec_cost:
            L.entry("有価証券の評価替え", [("売買目的有価証券", sec_mkt - sec_cost)], [("有価証券評価益", sec_mkt - sec_cost)])
        else:
            L.entry("有価証券の評価替え", [("有価証券評価損", sec_cost - sec_mkt)], [("売買目的有価証券", sec_cost - sec_mkt)])
        notes.append(f"満期保有目的債券は、額面{yen(htm_face)}円を{yen(htm_cost)}円で取得したもので（満期まで{htm_years_total}年、取得から当期首まで{htm_years_passed}年経過）、差額は金利の調整と認められるため償却原価法（定額法）を適用する。")
        L.entry("償却原価法", [("満期保有目的債券", htm_amort)], [("有価証券利息", htm_amort)])
        bdep = bldg // bldg_life
        edep = (eq - eq_acc) * eq_rate // 100
        notes.append(f"建物は耐用年数{bldg_life}年・残存価額ゼロの定額法、備品は償却率{eq_rate}%の定率法で減価償却を行う。")
        L.entry("減価償却", [("減価償却費", bdep + edep)], [("建物減価償却累計額", bdep), ("備品減価償却累計額", edep)])
        notes.append(f"退職給付引当金の当期繰入額は{yen(retire_add)}円である。")
        L.entry("退職給付引当金", [("退職給付費用", retire_add)], [("退職給付引当金", retire_add)])
        pre = ins // 4
        notes.append(f"保険料のうち{yen(pre)}円は次期分である。")
        L.entry("前払保険料", [("前払保険料", pre)], [("保険料", pre)])
        unpaid = loan * loan_rate // 100 * 3 // 12
        notes.append(f"長期借入金の利息のうち3か月分（{yen(unpaid)}円）が未払いである。")
        L.entry("未払利息", [("支払利息", unpaid)], [("未払利息", unpaid)])
        pre_tax = L.net_income()
        tax = pre_tax * 30 // 100  # 切り捨て可（問題文で100円未満切り捨てと指定）
        tax -= tax % 100
        notes.append("法人税、住民税及び事業税を税引前当期純利益の30%（100円未満切り捨て）で計上する。中間納付額は仮払法人税等で処理している。")
        L.entry("法人税等", [("法人税、住民税及び事業税", tax)], [("仮払法人税等", tb["仮払法人税等"]), ("未払法人税等", tax - tb["仮払法人税等"])])
        ni = L.net_income()
        is_pl = i < 3
        p = P(f"t2-3{i + 1}", 2, "第3問型", "k18", f"2級 第3問型 {'損益計算書' if is_pl else '貸借対照表'}の作成（{i + 1 if is_pl else i - 2}）",
              KB + " 第三 決算（3.決算整理・9.損益計算書と貸借対照表の作成（報告式）・10.財務諸表の区分表示）")
        p.intro(f"次の決算整理前残高試算表と決算整理事項にもとづいて、報告式の{'損益計算書' if is_pl else '貸借対照表'}の空欄に入る金額を答えなさい。会計期間は4月1日から3月31日までの1年間である。")
        p.table("決算整理前残高試算表", ["借方", "勘定科目", "貸方"], tb_rows(L))
        p.intro("【決算整理事項】", *[f"{k + 1}．{t}" for k, t in enumerate(notes)])
        cogs = L.signed("仕入")
        sga = {a: L.signed(a) for a in ["給料", "保険料", "支払リース料", "貸倒引当金繰入", "減価償却費", "退職給付費用"]}
        op = sales - cogs - sum(sga.values())
        nonop_rev = L.signed("有価証券利息") + (L.signed("有価証券評価益") if "有価証券評価益" in L.accounts() else 0)
        nonop_exp = L.signed("支払利息") + (L.signed("有価証券評価損") if "有価証券評価損" in L.accounts() else 0)
        ordinary = op + nonop_rev - nonop_exp
        if is_pl:
            rows = [["Ⅰ 売上高", "", yen(sales)], ["Ⅱ 売上原価", "", ""], ["　1 期首商品棚卸高", yen(beg), ""], ["　2 当期商品仕入高", yen(purchase), ""],
                    ["　　合計", yen(beg + purchase), ""], ["　3 期末商品棚卸高", yen(end_book), ""], ["　　差引", yen(beg + purchase - end_book), ""],
                    ["　4 棚卸減耗損", p.blank(loss), ""], ["　5 商品評価損", p.blank(evl), p.blank(cogs)], ["　売上総利益", "", p.blank(sales - cogs)],
                    ["Ⅲ 販売費及び一般管理費", "", ""]]
            for a, v in sga.items():
                rows.append([f"　{a}", p.blank(v) if a in ("保険料", "貸倒引当金繰入", "減価償却費", "退職給付費用") else yen(v), ""])
            rows[-1][2] = yen(sum(sga.values()))
            rows += [["　営業利益", "", p.blank(op)], ["Ⅳ 営業外収益", "", ""], ["　有価証券利息", p.blank(L.signed("有価証券利息")), ""]]
            if "有価証券評価益" in L.accounts():
                rows.append(["　有価証券評価益", p.blank(L.signed("有価証券評価益")), ""])
            # 項目が1つだけの区分は、合計欄を見せると内訳の空欄の答えになるので、合計欄も空欄にする
            rows[-1][2] = yen(nonop_rev) if "有価証券評価益" in L.accounts() else p.blank(nonop_rev)
            rows += [["Ⅴ 営業外費用", "", ""], ["　支払利息", p.blank(L.signed("支払利息")), ""]]
            if "有価証券評価損" in L.accounts():
                rows.append(["　有価証券評価損", p.blank(L.signed("有価証券評価損")), ""])
            rows[-1][2] = yen(nonop_exp) if "有価証券評価損" in L.accounts() else p.blank(nonop_exp)
            # 特別損益がないので税引前当期純利益は経常利益と同じ額。見せると経常利益の空欄の答えになるので空欄にする
            rows += [["　経常利益", "", p.blank(ordinary)], ["　税引前当期純利益", "", p.blank(ordinary)],
                     ["　法人税、住民税及び事業税", "", p.blank(tax)], ["　当期純利益", "", p.blank(ni)]]
            p.table("損益計算書（報告式）", ["区分・科目", "内訳", "金額"], rows)
        else:
            cash = L.signed("現金預金")
            rows = [["資産の部", "", ""], ["Ⅰ 流動資産", "", ""], ["　現金預金", "", yen(cash)], ["　売掛金", yen(ar), ""], ["　貸倒引当金", p.blank(target), p.blank(ar - target)],
                    ["　有価証券", "", p.blank(sec_mkt)], ["　商品", "", p.blank(L.signed("繰越商品"))], ["　前払費用", "", p.blank(pre)],
                    ["Ⅱ 固定資産", "", ""], ["　建物", yen(bldg), ""], ["　減価償却累計額", p.blank(L.signed("建物減価償却累計額")), yen(bldg - L.signed("建物減価償却累計額"))],
                    ["　備品", yen(eq), ""], ["　減価償却累計額", p.blank(L.signed("備品減価償却累計額")), yen(eq - L.signed("備品減価償却累計額"))],
                    ["　投資有価証券", "", p.blank(L.signed("満期保有目的債券"))]]
            ta = cash + ar - target + sec_mkt + L.signed("繰越商品") + pre + bldg - L.signed("建物減価償却累計額") + eq - L.signed("備品減価償却累計額") + L.signed("満期保有目的債券")
            rows.append(["資産合計", "", yen(ta)])
            re_end = L.signed("繰越利益剰余金") + ni
            liab = [["負債の部", "", ""], ["Ⅰ 流動負債", "", ""], ["　買掛金", "", yen(L.signed("買掛金"))], ["　未払費用", "", p.blank(unpaid)], ["　未払法人税等", "", p.blank(L.signed("未払法人税等"))],
                    ["Ⅱ 固定負債", "", ""], ["　長期借入金", "", yen(loan)], ["　退職給付引当金", "", p.blank(L.signed("退職給付引当金"))],
                    ["負債合計", "", yen(L.signed("買掛金") + unpaid + L.signed("未払法人税等") + loan + L.signed("退職給付引当金"))],
                    ["純資産の部", "", ""], ["Ⅰ 株主資本", "", ""], ["　資本金", "", yen(L.signed("資本金"))], ["　利益準備金", "", yen(L.signed("利益準備金"))], ["　繰越利益剰余金", "", p.blank(re_end)]]
            tl = L.signed("買掛金") + unpaid + L.signed("未払法人税等") + loan + L.signed("退職給付引当金") + L.signed("資本金") + L.signed("利益準備金") + re_end
            liab.append(["負債及び純資産合計", "", yen(tl)])
            p.table("貸借対照表（資産の部）", ["区分・科目", "内訳", "金額"], rows)
            p.table("貸借対照表（負債・純資産の部）", ["区分・科目", "内訳", "金額"], liab)
            p.check("貸借対照表の貸借", ta, tl)
        dd, cc = L.adjusted_totals()
        p.check("決算整理後残高試算表の貸借", dd, cc)
        p.check("経常利益−法人税等＝当期純利益", ordinary - tax, ni)
        p.exp("決算整理仕訳は次のとおりです。", *explain_adjust(L),
              f"棚卸減耗損は（{book_q}個−{act_q}個）×@{unit}円＝{yen(loss)}円、商品評価損は{act_q}個×（@{unit}円−@{nrv}円）＝{yen(evl)}円で、売上原価は{yen(cogs)}円です。",
              f"営業利益{yen(op)}円＋営業外収益{yen(nonop_rev)}円−営業外費用{yen(nonop_exp)}円＝経常利益{yen(ordinary)}円、法人税等{yen(tax)}円を差し引いて当期純利益は{yen(ni)}円です。")
        out.append(p.done())
    return out


# ======================================================================== 2級 第4問(2)型（原価計算の表）
def sogo_problem(i, rnd, method, loss):
    g = P(f"t2-4{i}", 2, "第4問(2)型", "k21", f"2級 第4問(2)型 総合原価計算表（{'平均法' if method == 'avg' else '先入先出法'}{'・正常減損' + ('始点' if loss == 'start' else '終点') + '発生' if loss else ''}）",
          KOGEN + " 第十一 総合原価計算（6.完成品総合原価と期末仕掛品原価の計算・8.正常仕損費と正常減損費の処理）")
    b_q, b_p = rnd.choice([200, 300, 400]), rnd.choice([40, 50, 60])
    comp = rnd.choice([1600, 1800, 2000])
    e_q, e_p = rnd.choice([300, 400, 500]), rnd.choice([40, 50, 60])
    lq = rnd.choice([50, 100]) if loss else 0
    inq = comp + e_q + lq - b_q
    b_eq, e_eq = b_q * b_p // 100, e_q * e_p // 100
    um, uc = rnd.choice([200, 250, 300, 400]), rnd.choice([300, 360, 400, 450, 500])
    bm, bc = b_q * um - rnd.choice([0, 2000, 4000]), b_eq * uc - rnd.choice([0, 3000, 6000])
    if method == "avg":
        if loss == "start":
            dm_m, dm_c = comp + e_q, comp + e_eq
        elif loss == "end":
            dm_m, dm_c = comp + lq + e_q, comp + lq + e_eq
        else:
            dm_m, dm_c = comp + e_q, comp + e_eq
        cm = um * dm_m - bm
        cc = uc * dm_c - bc
        e_m, e_c = um * e_q, uc * e_eq
        exp_m = f"材料費の単価は（{yen(bm)}円＋{yen(cm)}円）÷{dm_m}個＝@{um}円で、月末仕掛品は{e_q}個×@{um}円＝{yen(e_m)}円です。"
        exp_c = f"加工費の単価は（{yen(bc)}円＋{yen(cc)}円）÷{dm_c}個＝@{uc}円で、月末仕掛品は換算量{e_eq}個×@{uc}円＝{yen(e_c)}円です。"
    else:
        if loss == "end":
            in_m, in_c = comp + lq + e_q - b_q, comp + lq + e_eq - b_eq
        else:
            in_m, in_c = comp + e_q - b_q, comp + e_eq - b_eq
        cm, cc = um * in_m, uc * in_c
        e_m, e_c = um * e_q, uc * e_eq
        exp_m = f"当月投入分の材料費の単価は{yen(cm)}円÷{in_m}個＝@{um}円で、月末仕掛品は{e_q}個×@{um}円＝{yen(e_m)}円です。"
        exp_c = f"当月投入分の加工費の単価は{yen(cc)}円÷換算量{in_c}個＝@{uc}円で、月末仕掛品は{e_eq}個×@{uc}円＝{yen(e_c)}円です。"
    f_m, f_c = bm + cm - e_m, bc + cc - e_c
    loss_txt = ""
    if loss == "start":
        loss_txt = f"正常減損{lq}個が工程の始点で発生した（度外視法。完成品と月末仕掛品の両方に負担させる）。"
    elif loss == "end":
        loss_txt = f"正常減損{lq}個が工程の終点で発生した（度外視法。完成品だけに負担させる）。"
    g.intro(f"材料はすべて工程の始点で投入している。次の資料にもとづいて、{'平均法' if method == 'avg' else '先入先出法'}により総合原価計算表の空欄に入る金額を答えなさい。",
            f"月初仕掛品 {b_q}個（加工進捗度{b_p}%）、当月投入 {inq}個、完成品 {comp}個、月末仕掛品 {e_q}個（加工進捗度{e_p}%）。{loss_txt}")
    rows = [["月初仕掛品原価", yen(bm), yen(bc), yen(bm + bc)], ["当月製造費用", yen(cm), yen(cc), yen(cm + cc)],
            ["合計", yen(bm + cm), yen(bc + cc), yen(bm + cm + bc + cc)], ["月末仕掛品原価", g.blank(e_m), g.blank(e_c), g.blank(e_m + e_c)],
            ["完成品総合原価", g.blank(f_m), g.blank(f_c), g.blank(f_m + f_c)]]
    g.table("総合原価計算表", ["", "材料費", "加工費", "合計"], rows)
    g.exp(exp_m, exp_c,
          ("始点で発生した減損は、減損の数量を除いて按分することで、完成品と月末仕掛品の両方に負担させます。" if loss == "start" else
           "終点で発生した減損は、減損の数量も含めて按分し、減損分を完成品に負担させます（月末仕掛品は減損分を負担しない）。" if loss == "end" else ""),
          f"完成品総合原価は、材料費が{yen(bm + cm)}円−{yen(e_m)}円＝{yen(f_m)}円、加工費が{yen(bc + cc)}円−{yen(e_c)}円＝{yen(f_c)}円で、合計{yen(f_m + f_c)}円です。")
    g.check("材料費：月初＋当月＝月末＋完成", bm + cm, e_m + f_m)
    g.check("加工費：月初＋当月＝月末＋完成", bc + cc, e_c + f_c)
    g.check("数量：月初＋当月投入＝完成＋減損＋月末", b_q + inq, comp + lq + e_q)
    if cm <= 0 or cc <= 0:
        g.check("当月製造費用は正", 1, 0)
    return g.done()


def kobetsu_problem(i, rnd):
    g = P(f"t2-4{i}", 2, "第4問(2)型", "k20", "2級 第4問(2)型 個別原価計算（原価計算表と仕掛品勘定）", KOGEN + " 第十 個別原価計算・第八 製造間接費計算")
    rate_l, rate_o = rnd.choice([1200, 1500, 1600]), rnd.choice([1800, 2000, 2400])
    jobs = ["No.101", "No.102", "No.103", "No.104"]
    beg = {"No.101": rnd.choice([300, 400, 500]) * 1000}
    mat = {j: rnd.choice([200, 300, 400, 500, 600]) * 1000 for j in jobs}
    mat["No.101"] = rnd.choice([100, 150]) * 1000
    hrs = {j: rnd.choice([100, 150, 200, 250, 300]) for j in jobs}
    status = {"No.101": "完成・引渡済", "No.102": "完成・引渡済", "No.103": "完成・未引渡", "No.104": "未完成"}
    lab = {j: hrs[j] * rate_l for j in jobs}
    oh = {j: hrs[j] * rate_o for j in jobs}
    tot = {j: beg.get(j, 0) + mat[j] + lab[j] + oh[j] for j in jobs}
    g.intro(f"当月の資料は次のとおりである。直接工の賃率は1時間{yen(rate_l)}円、製造間接費の予定配賦率は直接作業時間1時間あたり{yen(rate_o)}円である。原価計算表と仕掛品勘定の空欄に入る金額・状態を答えなさい。",
            "No.101は前月から製造に着手しており（前月末の原価は月初仕掛品）、当月に完成した。" +
            "当月末の状態は、No.101・No.102が完成して引渡済み、No.103が完成して未引渡し、No.104が未完成である。",
            "直接材料費：" + "、".join(f"{j} {yen(mat[j])}円" for j in jobs) + "。直接作業時間：" + "、".join(f"{j} {hrs[j]}時間" for j in jobs) + "。")
    opts = ["完成・引渡済", "完成・未引渡", "未完成"]
    rows = [["月初仕掛品原価"] + [yen(beg.get(j, 0)) if beg.get(j) else "" for j in jobs],
            ["直接材料費"] + [yen(mat[j]) for j in jobs],
            ["直接労務費"] + [g.blank(lab[j]) for j in jobs],
            ["製造間接費"] + [g.blank(oh[j]) for j in jobs],
            ["合計"] + [g.blank(tot[j]) for j in jobs],
            ["備考"] + [g.blank(status[j], opts) for j in jobs]]
    g.table("原価計算表", ["費目"] + jobs, rows, wide=True)
    done = sum(tot[j] for j in jobs if status[j] != "未完成")
    end = tot["No.104"]
    left = [("前月繰越", beg["No.101"]), ("直接材料費", sum(mat.values())), ("直接労務費", sum(lab.values())), ("製造間接費", sum(oh.values()))]
    right = [("製品", done), ("次月繰越", end)]
    rows2 = []
    for k in range(4):
        l = left[k]
        r = right[k] if k < 2 else ("", None)
        rows2.append([l[0], yen(l[1]) if k == 0 else g.blank(l[1]), r[0], "" if r[1] is None else g.blank(r[1])])
    rows2.append(["", yen(sum(v for _, v in left)), "", yen(done + end)])
    g.table("仕掛品", ["摘要", "借方", "摘要", "貸方"], rows2)
    g.exp(*[f"{j}：直接労務費 {hrs[j]}時間×{yen(rate_l)}円＝{yen(lab[j])}円、製造間接費 {hrs[j]}時間×{yen(rate_o)}円＝{yen(oh[j])}円、合計{yen(tot[j])}円（{status[j]}）。" for j in jobs],
          f"仕掛品勘定の製品（完成品原価）は No.101〜No.103 の合計{yen(done)}円、次月繰越は未完成の No.104 の{yen(end)}円です。売上原価は引渡済みの No.101・No.102 の合計{yen(tot['No.101'] + tot['No.102'])}円になります。")
    g.check("仕掛品勘定の貸借", sum(v for _, v in left), done + end)
    return g.done()


def bumon_problem(i, rnd):
    g = P(f"t2-4{i}", 2, "第4問(2)型", "k20", "2級 第4問(2)型 部門費配賦表（直接配賦法）", KOGEN + " 第九 部門費計算")
    depts = ["切削部", "組立部", "動力部", "修繕部"]
    indiv = {d: rnd.choice([300, 400, 500, 600, 800]) * 1000 for d in depts}
    area = {"切削部": rnd.choice([400, 500]), "組立部": rnd.choice([300, 400]), "動力部": 100, "修繕部": 100}
    common = sum(area.values()) * rnd.choice([200, 300, 400])
    com = {d: common * area[d] // sum(area.values()) for d in depts}
    sub = {d: indiv[d] + com[d] for d in depts}
    # 配賦額が円単位で割り切れる比だけを使う
    pw = dict(zip(("切削部", "組立部"), rnd.choice([(a, b) for a in (6, 7) for b in (3, 4) if sub["動力部"] % (a + b) == 0])))
    rp = dict(zip(("切削部", "組立部"), rnd.choice([(a, b) for a in (1, 2, 3) for b in (1, 2) if a != b and sub["修繕部"] % (a + b) == 0])))
    def alloc(total, ratio):
        a = total * ratio["切削部"] // (ratio["切削部"] + ratio["組立部"])
        return a, total - a
    p1, p2 = alloc(sub["動力部"], pw)
    r1, r2 = alloc(sub["修繕部"], rp)
    f1, f2 = sub["切削部"] + p1 + r1, sub["組立部"] + p2 + r2
    g.intro(f"部門共通費{yen(common)}円を床面積の比（切削部{area['切削部']}㎡、組立部{area['組立部']}㎡、動力部{area['動力部']}㎡、修繕部{area['修繕部']}㎡）で配賦し、補助部門費は直接配賦法で製造部門に配賦する。",
            f"動力部費は動力の消費量（切削部：組立部＝{pw['切削部']}：{pw['組立部']}）、修繕部費は修繕時間（切削部：組立部＝{rp['切削部']}：{rp['組立部']}）の比で配賦する。部門費配賦表の空欄に入る金額を答えなさい。")
    rows = [["部門個別費"] + [yen(indiv[d]) for d in depts] + [yen(sum(indiv.values()))],
            ["部門共通費"] + [g.blank(com[d]) for d in depts] + [yen(common)],
            ["部門費"] + [g.blank(sub[d]) for d in depts] + [yen(sum(sub.values()))],
            ["動力部費", g.blank(p1), g.blank(p2), "", "", ""],
            ["修繕部費", g.blank(r1), g.blank(r2), "", "", ""],
            ["製造部門費", g.blank(f1), g.blank(f2), "", "", yen(f1 + f2)]]
    g.table("部門費配賦表", ["費目", "切削部", "組立部", "動力部", "修繕部", "合計"], rows, wide=True)
    g.exp(*[f"{d}の部門共通費：{yen(common)}円×{area[d]}/{sum(area.values())}＝{yen(com[d])}円" for d in depts],
          f"動力部費{yen(sub['動力部'])}円を{pw['切削部']}：{pw['組立部']}で配賦し、切削部{yen(p1)}円・組立部{yen(p2)}円。修繕部費{yen(sub['修繕部'])}円を{rp['切削部']}：{rp['組立部']}で配賦し、切削部{yen(r1)}円・組立部{yen(r2)}円です。",
          "直接配賦法では、補助部門どうしのサービスの授受は考えません。")
    g.check("配賦前の部門費の合計＝製造部門費の合計", sum(sub.values()), f1 + f2)
    g.check("部門共通費の配賦額の合計", sum(com.values()), common)
    return g.done()


# ======================================================================== 2級 第5問型（標準原価計算・直接原価計算）
def hyojun_problem(i, rnd):
    g = P(f"t2-5{i}", 2, "第5問型", "k22", "2級 第5問型 標準原価計算の差異分析", KOGEN + " 第十二 標準原価計算（3.標準原価差額の原因分析）")
    sp, sq = rnd.choice([200, 250, 300]), rnd.choice([2, 3, 4])
    sr, sh = rnd.choice([1200, 1500, 1600]), rnd.choice([2, 3])
    vr, fr = rnd.choice([300, 400, 500]), rnd.choice([500, 600, 800])
    prod = rnd.choice([1000, 1200, 1500])
    base_h = prod * sh + rnd.choice([100, 200, 300])
    fixed = fr * base_h
    aq = prod * sq + rnd.choice([-100, 50, 100, 150])
    ap = sp + rnd.choice([-10, 10, 20])
    ah = prod * sh + rnd.choice([-50, 30, 60, 100])
    ar = sr + rnd.choice([-20, 10, 30])
    aoh = fixed + vr * ah + rnd.choice([-20000, 10000, 25000])
    std_h = prod * sh
    v = {
        "価格差異": (sp - ap) * aq, "数量差異": sp * (prod * sq - aq),
        "賃率差異": (sr - ar) * ah, "作業時間差異": sr * (std_h - ah),
        "予算差異": (fixed + vr * ah) - aoh, "能率差異": (vr + fr) * (std_h - ah), "操業度差異": fr * (ah - base_h),
    }
    std_total = prod * (sp * sq + sr * sh + (vr + fr) * sh)
    act_total = ap * aq + ar * ah + aoh
    g.intro(f"製品1個あたりの標準原価：直接材料費 @{sp}円×{sq}kg、直接労務費 @{yen(sr)}円×{sh}時間、製造間接費 @{yen(vr + fr)}円×{sh}時間（変動費率@{vr}円、固定費率@{fr}円。月間の固定費予算{yen(fixed)}円、基準操業度{yen(base_h)}時間）。",
            f"当月の実際生産量は{yen(prod)}個（月初・月末の仕掛品はない）。実際の直接材料消費量{yen(aq)}kg（@{ap}円）、実際直接作業時間{yen(ah)}時間（実際賃率@{yen(ar)}円）、製造間接費の実際発生額{yen(aoh)}円。",
            "各差異の金額と、有利差異・不利差異の別を答えなさい（製造間接費は公式法変動予算、能率差異は標準配賦率で計算する）。")
    rows = []
    for name, val in v.items():
        rows.append([name, g.blank(abs(val)), g.blank("有利" if val > 0 else "不利" if val < 0 else "なし", ["有利", "不利", "なし"])])
    rows.append(["総差異", g.blank(abs(std_total - act_total)), g.blank("有利" if std_total > act_total else "不利", ["有利", "不利", "なし"])])
    g.table("差異分析", ["差異", "金額", "有利・不利"], rows)
    def sv(x):
        return f"{yen(abs(x))}円（{'有利' if x > 0 else '不利' if x < 0 else '差異なし'}）"
    g.exp(f"直接材料費：価格差異＝（@{sp}円−@{ap}円）×{yen(aq)}kg＝{sv(v['価格差異'])}、数量差異＝@{sp}円×（標準{yen(prod * sq)}kg−実際{yen(aq)}kg）＝{sv(v['数量差異'])}。",
          f"直接労務費：賃率差異＝（@{yen(sr)}円−@{yen(ar)}円）×{yen(ah)}時間＝{sv(v['賃率差異'])}、作業時間差異＝@{yen(sr)}円×（標準{yen(std_h)}時間−実際{yen(ah)}時間）＝{sv(v['作業時間差異'])}。",
          f"製造間接費：予算差異＝予算許容額{yen(fixed + vr * ah)}円−実際{yen(aoh)}円＝{sv(v['予算差異'])}、能率差異＝@{yen(vr + fr)}円×（{yen(std_h)}時間−{yen(ah)}時間）＝{sv(v['能率差異'])}、操業度差異＝@{fr}円×（{yen(ah)}時間−{yen(base_h)}時間）＝{sv(v['操業度差異'])}。",
          f"標準原価{yen(std_total)}円（{yen(prod)}個分）と実際原価{yen(act_total)}円の差{sv(std_total - act_total)}が総差異で、各差異の合計と一致します。計算結果が正なら有利差異、負なら不利差異です。")
    g.check("差異の合計＝標準原価−実際原価", sum(v.values()), std_total - act_total)
    return g.done()


def chokusetsu_problem(i, rnd):
    g = P(f"t2-5{i}", 2, "第5問型", "k22", "2級 第5問型 直接原価計算の損益計算書", KOGEN + " 第十五 直接原価計算（2.方法・3.固定費調整）")
    price = rnd.choice([2000, 2500, 3000])
    vm, vs = rnd.choice([800, 1000, 1200]), rnd.choice([100, 150, 200])
    fm, fs = rnd.choice([1200, 1500, 2000]) * 1000, rnd.choice([600, 800, 1000]) * 1000
    prod = rnd.choice([4000, 5000])
    sales_q = prod - rnd.choice([200, 400, 500, 1000])
    beg_q = 0
    end_q = prod - sales_q
    sales = price * sales_q
    vcogs = vm * sales_q
    margin = sales - vcogs
    vsell = vs * sales_q
    cm = margin - vsell
    oi_dc = cm - fm - fs
    fm_unit = fm // prod
    oi_ab = oi_dc + fm_unit * end_q
    g.intro(f"当期の資料：販売単価{yen(price)}円、製品1個あたりの変動製造原価{yen(vm)}円、変動販売費{vs}円、固定製造原価{yen(fm)}円、固定販売費及び一般管理費{yen(fs)}円。",
            f"当期の生産量は{yen(prod)}個、販売量は{yen(sales_q)}個で、期首の製品・仕掛品はない（期末仕掛品もない）。",
            "直接原価計算による損益計算書の空欄と、全部原価計算による営業利益を答えなさい。")
    rows = [["売上高", yen(sales)], ["変動売上原価", g.blank(vcogs)], ["変動製造マージン", g.blank(margin)], ["変動販売費", g.blank(vsell)],
            ["貢献利益", g.blank(cm)], ["固定製造原価", yen(fm)], ["固定販売費及び一般管理費", yen(fs)], ["営業利益", g.blank(oi_dc)],
            ["（参考）全部原価計算の営業利益", g.blank(oi_ab)]]
    g.table("直接原価計算による損益計算書", ["項目", "金額"], rows)
    g.exp(f"変動売上原価は{yen(sales_q)}個×{yen(vm)}円＝{yen(vcogs)}円、変動販売費は{yen(sales_q)}個×{vs}円＝{yen(vsell)}円で、貢献利益は{yen(cm)}円です。",
          f"固定費（{yen(fm)}円＋{yen(fs)}円）を差し引いた営業利益は{yen(oi_dc)}円です。",
          f"全部原価計算では固定製造原価を製品原価に含めます。1個あたり{yen(fm)}円÷{yen(prod)}個＝{yen(fm_unit)}円で、期末製品{end_q}個に含まれる{yen(fm_unit * end_q)}円が次期に繰り越されるので、営業利益は{yen(oi_ab)}円です（固定費調整）。")
    g.check("全部原価計算と直接原価計算の営業利益の差＝期末製品の固定製造原価", oi_ab - oi_dc, fm_unit * end_q)
    g.check("1個あたりの固定製造原価が割り切れる", fm_unit * prod, fm)
    return g.done()


def build_2kyu():
    out = []
    for k in (1, 2, 3):
        out.append(ssk_problem(k, random.Random(2200 + k)))
    for k in (4, 5, 6):
        out.append(renketsu_problem(k, random.Random(2200 + k)))
    out += build_2kyu_daisanmon()
    for k, kinds in ((7, "abc"), (8, "ade"), (9, "bcde")):
        out.append(honshiten_problem(k, random.Random(2300 + k), kinds))
    for k, (m, l) in enumerate([("avg", None), ("fifo", None), ("avg", "start"), ("fifo", "end")], 1):
        out.append(sogo_problem(k, random.Random(2400 + k), m, l))
    out.append(kobetsu_problem(5, random.Random(2405)))
    out.append(kobetsu_problem(6, random.Random(2406)))
    out.append(bumon_problem(7, random.Random(2407)))
    for k in (1, 2, 3):
        out.append(hyojun_problem(k, random.Random(2500 + k)))
    for k in (4, 5, 6):
        out.append(chokusetsu_problem(k, random.Random(2500 + k)))
    return out


# ======================================================================== 3級 第2問型（語句の選択）
KANA = "アイウエオカキクケコ"
GOKU = [
    ("k09", "帳簿・伝票・試算表",
     KB + " 第一 簿記の基本原理 4.帳簿 ア.主要簿(仕訳帳と総勘定元帳)・イ.補助簿、5.証ひょうと伝票 イ.伝票(入金、出金、振替の各伝票)、第三 1.試算表の作成",
     [("取引を発生した順に記録する{}と、勘定口座ごとに記録する総勘定元帳を、主要簿という。", "仕訳帳",
       "仕訳帳と総勘定元帳は、すべての取引を記録する主要簿です。現金出納帳・売掛金元帳などは補助簿です。"),
      ("3伝票制では、現金の入金を伴う取引は{}、現金の出金を伴う取引は出金伝票、それ以外の取引は振替伝票に記入する。", "入金伝票",
       "3伝票制は入金伝票・出金伝票・振替伝票の3種類を使います。"),
      ("仕訳帳に記入した仕訳を、総勘定元帳の各勘定口座に書き移すことを{}という。", "転記",
       "仕訳の借方の金額は勘定口座の借方に、貸方の金額は貸方に書き移します。"),
      ("総勘定元帳の各勘定の合計額や残高を一覧にして、転記の誤りがないかを確かめる表を{}という。", "試算表",
       "借方の合計と貸方の合計が一致することで、転記が正しく行われたかを確かめます（合計試算表・残高試算表・合計残高試算表）。"),
      ("得意先ごとに売掛金の増減と残高を記録する補助簿を{}（得意先元帳）という。", "売掛金元帳",
       "仕入先ごとに買掛金を記録する補助簿は買掛金元帳（仕入先元帳）です。"),
      ],
     ["仕訳帳", "入金伝票", "転記", "試算表", "売掛金元帳", "現金出納帳", "振替伝票", "精算表", "記帳", "買掛金元帳"]),
    ("k10", "決算の手続き",
     KB + " 第三 2.精算表(8桁)・3.決算整理（収益・費用の前受け・前払い）・5.収益と費用の損益勘定への振替・6.純損益の繰越利益剰余金勘定への振替・8.帳簿の締切 ア.仕訳帳と総勘定元帳(英米式決算法)",
     [("決算では、収益と費用の各勘定の残高を{}勘定に振り替え、当期純利益（または当期純損失）を計算する。", "損益",
       "収益の勘定は借方に、費用の勘定は貸方に記入して残高をゼロにし、損益勘定に集めます。"),
      ("損益勘定で計算した当期純利益は、{}勘定の貸方に振り替える。", "繰越利益剰余金",
       "当期純利益は（借）損益／（貸）繰越利益剰余金と振り替えます（当期純損失なら貸借が逆）。"),
      ("資産・負債・純資産の勘定は、残高を「次期繰越」と記入して締め切り、翌期首に「前期繰越」と記入する。この締め切り方を{}という。", "英米式決算法",
       "英米式決算法では、資産・負債・純資産の勘定は損益勘定に振り替えず、各勘定で繰り越します。"),
      ("当期に支払った保険料のうち次期分は、決算で前払保険料に振り替え、貸借対照表では{}として表示する。", "前払費用",
       "前払保険料・前払家賃などは、貸借対照表ではまとめて前払費用と表示します（未払利息などは未払費用）。"),
      ("決算整理前残高試算表から、決算整理を加えて損益計算書と貸借対照表の金額までを一覧にする表を{}という。", "精算表",
       "3級の精算表は、試算表・修正記入・損益計算書・貸借対照表の各借方・貸方からなる8桁精算表です。"),
      ],
     ["損益", "繰越利益剰余金", "英米式決算法", "前払費用", "精算表", "資本金", "未払費用", "試算表", "利益準備金", "再振替仕訳"]),
    ("k01", "資産の評価と現金",
     KB + " 第二 1.現金預金 ウ.現金過不足、5.引当金 ア.貸倒引当金(実績法)、10.有形固定資産 オ.減価償却(間接法)、第三 3.決算整理（貯蔵品棚卸）",
     [("売掛金などの期末残高に対して将来の貸倒れに備えて設定する{}は、貸借対照表では売掛金などから控除する形で表示する。", "貸倒引当金",
       "貸倒引当金は資産の評価勘定で、売掛金などの金額から差し引いて表示します。"),
      ("間接法で減価償却を記帳するときは、減価償却費の相手勘定として{}を用いる。", "減価償却累計額",
       "間接法では、有形固定資産の勘定は取得原価のまま残し、減価償却の額は（借）減価償却費／（貸）備品減価償却累計額などと記録します。"),
      ("定率法では、毎期の減価償却費を、{}（取得原価から減価償却累計額を差し引いた額）に償却率を掛けて計算する。", "期首帳簿価額",
       "定率法は期首の帳簿価額に償却率を掛けるので、減価償却費は年々小さくなります。取得原価に掛けて毎期同じ額にするのは定額法の考え方です。"),
      ("郵便切手や収入印紙のうち、決算日に使っていないものは、通信費や租税公課から{}勘定に振り替える。", "貯蔵品",
       "未使用の切手・印紙は資産なので、決算で（借）貯蔵品／（貸）通信費・租税公課と振り替え、翌期首に再振替仕訳を行います。"),
      ("現金の実際有高が帳簿残高と一致しないときは、原因がわかるまで、その差額を{}勘定で処理する。", "現金過不足",
       "決算日までに原因がわからなかった差額は、雑損（または雑益）に振り替えます。"),
      ],
     ["貸倒引当金", "減価償却累計額", "期首帳簿価額", "貯蔵品", "現金過不足", "取得原価", "仮払金", "雑損", "貸倒損失", "消耗品費"]),
    ("k03", "商品売買と税金",
     KB + " 第二 3.売掛金および買掛金ならびに電子記録債権等 カ.クレジット売掛金(キャッシュレス決済を含む)、7.商品の売買 ア.3分(割)法による売買取引の処理、19.税金 イ.法人税・住民税・事業税・ウ.消費税(税抜方式)",
     [("商品を仕入れたときは仕入勘定、売り上げたときは売上勘定で記録し、決算で売上原価を計算する方法を{}という。", "三分法",
       "三分法では、仕入・売上・繰越商品の3つの勘定を使い、決算整理で売上原価を計算します。"),
      ("商品を仕入れたときは商品勘定で記録し、販売のつど売上原価勘定に振り替える方法を{}という。", "売上原価対立法",
       "2027年度の出題区分表では、販売のつど売上原価勘定に振り替える方法が3級の範囲に加わりました。"),
      ("消費税を税抜方式で処理するとき、商品の仕入れで支払った消費税は{}勘定で処理する。", "仮払消費税",
       "売上で受け取った消費税は仮受消費税で処理し、決算で仮払消費税と相殺して差額を未払消費税とします。"),
      ("法人税等の中間申告で納付した額は{}勘定で処理し、決算で法人税、住民税及び事業税を計上するときに差し引く。", "仮払法人税等",
       "決算では（借）法人税、住民税及び事業税／（貸）仮払法人税等・未払法人税等と仕訳し、差額を未払法人税等とします。"),
      ("クレジットカードで支払いを受けた販売代金は、信販会社に対する債権として{}勘定で処理する。", "クレジット売掛金",
       "信販会社への手数料は支払手数料とし、手数料を差し引いた額をクレジット売掛金とします。"),
      ],
     ["三分法", "売上原価対立法", "仮払消費税", "仮払法人税等", "クレジット売掛金", "分記法", "仮受消費税", "未払法人税等", "売掛金", "未収入金"]),
]


def goku_problem(i, rnd, spec):
    field, theme, src, items, opts = spec
    g = P(f"t3-21{i}", 1, "第2問型", field, f"3級 第2問型 語句の選択（{theme}）", src)
    opts = list(opts)
    rnd.shuffle(opts)
    g.intro("次の文の空欄（ア）〜（オ）に入る最も適当な語句を、選択肢から選びなさい。同じ語句を2回以上使うことはない。")
    rows = []
    for k, (text, ans, why) in enumerate(items):
        mark = f"（{KANA[k]}）"
        rows.append([f"{k + 1}．" + text.format(mark), g.blank(ans, opts)])
        g.exp(f"{mark}{ans}：{why}")
    g.table("語句の選択", ["文", "語句"], rows)
    answers = [a for _, a, _ in items]
    g.check("正解の語句はすべて異なる", len(set(answers)), len(answers))
    g.check("選択肢の数（正解5つ＋正解でない語句5つ）", len(opts), 10)
    return g.done()


# ======================================================================== 2級 第3問型（本支店会計）
HS_TEXT = {
    "a": ("本店が支店に送付した商品{}円（原価）が、支店に未着である。", "支店", "仕入", "本店"),
    "b": ("支店が本店の買掛金{}円を本店に代わって支払ったが、その通知が本店に未達である。", "本店", "買掛金", "支店"),
    "c": ("本店が支店の得意先から売掛金{}円を回収したが、その通知が支店に未達である。", "支店", "本店", "売掛金"),
    "d": ("支店が本店に送金した現金{}円が、本店に未達である。", "本店", "現金預金", "支店"),
    "e": ("本店が支店の営業費{}円を立て替えて支払ったが、その通知が支店に未達である。", "支店", "営業費", "本店"),
}


def honshiten_problem(i, rnd, kinds):
    g = P(f"t2-3{i}", 2, "第3問型", "k17", "2級 第3問型 本支店会計（未達事項と本支店合併財務諸表）",
          KB + " 第五 本支店会計 2.本支店間取引の処理・4.本支店会計における決算手続(財務諸表の合併など)")
    amt = {k: rnd.choice([60, 80, 90, 120, 150]) * 1000 for k in kinds}
    X, Y, Z, W, V = (amt.get(k, 0) for k in "abcde")
    E = rnd.choice([1800, 2000, 2400, 2600]) * 1000  # 未達事項を整理した後の支店勘定・本店勘定の残高
    h_shiten = E + Y + W          # 本店の支店勘定（整理前・借方残高）
    s_honten = E - X + Z - V      # 支店の本店勘定（整理前・貸方残高）
    h_sales = r1000(rnd.randint(9000, 12000) * 1000)
    s_sales_target = r1000(rnd.randint(4500, 6000) * 1000)
    H = {"現金預金": r1000(rnd.randint(1200, 2000) * 1000), "売掛金": r1000(rnd.randint(1200, 1800) * 1000),
         "繰越商品": r1000(rnd.randint(600, 900) * 1000), "備品": rnd.choice([1200, 1500, 1800]) * 1000, "支店": h_shiten,
         "仕入": r1000(h_sales * rnd.choice([0.6, 0.62, 0.65])), "営業費": r1000(h_sales * rnd.choice([0.15, 0.18, 0.2]))}
    Hc = {"買掛金": r1000(rnd.randint(900, 1400) * 1000), "備品減価償却累計額": rnd.choice([300, 400, 450]) * 1000, "売上": h_sales}
    rest = sum(H.values()) - sum(Hc.values())
    if rest < 3000000:
        H["現金預金"] += 3000000 - rest
        rest = 3000000
    cap = (rest - 1000000) // 1000000 * 1000000  # 切り捨て可（資本金を100万円単位にし、残りを繰越利益剰余金にする）
    Hc["資本金"], Hc["繰越利益剰余金"] = cap, rest - cap
    S = {"現金預金": r1000(rnd.randint(500, 900) * 1000), "売掛金": r1000(rnd.randint(600, 1000) * 1000),
         "繰越商品": r1000(rnd.randint(300, 500) * 1000), "備品": rnd.choice([600, 800]) * 1000,
         "仕入": r1000(s_sales_target * rnd.choice([0.6, 0.62])), "営業費": r1000(s_sales_target * rnd.choice([0.16, 0.18]))}
    Sc = {"買掛金": r1000(rnd.randint(400, 700) * 1000), "備品減価償却累計額": rnd.choice([150, 200]) * 1000, "本店": s_honten}
    s_sales = sum(S.values()) - sum(Sc.values())
    if s_sales < s_sales_target:  # 売上が少なすぎるときは現金預金を増やして資料をそろえる
        S["現金預金"] += s_sales_target - s_sales
        s_sales = s_sales_target
    Sc["売上"] = s_sales
    h_end, s_end = r1000(H["繰越商品"] * rnd.choice([0.9, 1.05, 1.1])), r1000(S["繰越商品"] * rnd.choice([0.9, 1.1]))
    h_dep, s_dep = H["備品"] // 10, S["備品"] // 10
    notes = [HS_TEXT[k][0].format(yen(amt[k])) for k in kinds]
    g.intro("当社は本店と支店を設け、支店独立会計制度を採用している。本店から支店への商品の送付は原価で行い、内部利益は付加していない。"
            "次の資料にもとづいて、未達事項を整理し、本支店合併の損益計算書と貸借対照表の空欄に入る金額を答えなさい。会計期間は4月1日から3月31日までの1年間で、法人税等は考慮しない。",
            "【未達事項】", *[f"{n + 1}．{t}" for n, t in enumerate(notes)],
            "【決算整理事項】",
            f"1．期末商品棚卸高は、本店{yen(h_end)}円、支店{yen(s_end)}円である" + ("（支店の金額には未着の商品を含まない）。" if X else "。"),
            f"2．備品の減価償却費は、本店{yen(h_dep)}円、支店{yen(s_dep)}円である（間接法）。")
    deb = ["現金預金", "売掛金", "繰越商品", "備品", "支店", "仕入", "営業費"]
    cre = ["買掛金", "備品減価償却累計額", "本店", "資本金", "繰越利益剰余金", "売上"]
    v = lambda d, k: yen(d[k]) if k in d else ""
    rows = [[a, v(H, a), v(S, a), b, v(Hc, b), v(Sc, b)] for a, b in zip(deb, cre + [""])]
    rows.append(["合計", yen(sum(H.values())), yen(sum(S.values())), "合計", yen(sum(Hc.values())), yen(sum(Sc.values()))])
    g.table("残高試算表（決算整理前）", ["借方科目", "本店", "支店", "貸方科目", "本店", "支店"], rows, wide=True)
    g.table("未達事項の整理後の残高", ["勘定", "金額"], [["本店の支店勘定", g.blank(E)], ["支店の本店勘定", g.blank(E)]])
    sales = h_sales + s_sales
    cogs = H["繰越商品"] + S["繰越商品"] + H["仕入"] + S["仕入"] + X - (h_end + s_end + X)
    opex = H["営業費"] + S["営業費"] + V
    dep = h_dep + s_dep
    ni = sales - cogs - opex - dep
    g.table("本支店合併損益計算書", ["項目", "金額"],
            [["売上高", g.blank(sales)], ["売上原価", g.blank(cogs)], ["売上総利益", g.blank(sales - cogs)],
             ["営業費", g.blank(opex)], ["減価償却費", g.blank(dep)], ["当期純利益", g.blank(ni)]])
    cash = H["現金預金"] + S["現金預金"] + W
    ar = H["売掛金"] + S["売掛金"] - Z
    inv = h_end + s_end + X
    eq = H["備品"] + S["備品"]
    acc = Hc["備品減価償却累計額"] + Sc["備品減価償却累計額"] + dep
    ap = Hc["買掛金"] + Sc["買掛金"] - Y
    re_end = Hc["繰越利益剰余金"] + ni
    ta = cash + ar + inv + eq - acc
    tl = ap + cap + re_end
    g.table("本支店合併貸借対照表", ["資産", "金額", "負債・純資産", "金額"],
            [["現金預金", g.blank(cash), "買掛金", g.blank(ap)], ["売掛金", g.blank(ar), "資本金", yen(cap)],
             ["商品", g.blank(inv), "繰越利益剰余金", g.blank(re_end)], ["備品", yen(eq), "", ""],
             ["　減価償却累計額", dict(g.blank(acc), p="△"), "", ""], ["", yen(ta), "", yen(tl)]])
    g.exp("未達事項の仕訳（通知を受けていない側で行う）は次のとおりです。",
          *[f"{n + 1}．{HS_TEXT[k][1]}：（借）{HS_TEXT[k][2]} {yen(amt[k])} ／（貸）{HS_TEXT[k][3]} {yen(amt[k])}" for n, k in enumerate(kinds)],
          f"本店の支店勘定：{yen(h_shiten)}円" + "".join(f"−{yen(amt[k])}円" for k in kinds if k in "bd") + f"＝{yen(E)}円、"
          f"支店の本店勘定：{yen(s_honten)}円" + "".join(("＋" if k in "ae" else "−") + f"{yen(amt[k])}円" for k in kinds if k in "ace") + f"＝{yen(E)}円で一致します。一致した支店勘定と本店勘定は相殺し、合併財務諸表には記載しません。",
          f"売上原価＝期首商品{yen(H['繰越商品'] + S['繰越商品'])}円＋当期仕入{yen(H['仕入'] + S['仕入'] + X)}円−期末商品{yen(h_end + s_end + X)}円＝{yen(cogs)}円"
          + ("（未着の商品は、支店の仕入と期末商品の両方に加えます）。" if X else "。"),
          f"営業費＝{yen(H['営業費'])}円＋{yen(S['営業費'])}円" + (f"＋未達の立替分{yen(V)}円" if V else "") + f"＝{yen(opex)}円、当期純利益＝{yen(sales)}円−{yen(cogs)}円−{yen(opex)}円−{yen(dep)}円＝{yen(ni)}円です。",
          f"貸借対照表：現金預金は{yen(H['現金預金'])}円＋{yen(S['現金預金'])}円" + (f"＋未達の送金{yen(W)}円" if W else "") + f"＝{yen(cash)}円、売掛金は{yen(H['売掛金'])}円＋{yen(S['売掛金'])}円" + (f"−本店で回収済みの{yen(Z)}円" if Z else "") + f"＝{yen(ar)}円"
          + f"、買掛金は{yen(Hc['買掛金'])}円＋{yen(Sc['買掛金'])}円" + (f"−支店が支払った{yen(Y)}円" if Y else "") + f"＝{yen(ap)}円、商品は期末商品{yen(inv)}円"
          + f"、減価償却累計額は{yen(Hc['備品減価償却累計額'])}円＋{yen(Sc['備品減価償却累計額'])}円＋当期の減価償却費{yen(dep)}円＝{yen(acc)}円"
          + f"、繰越利益剰余金は{yen(Hc['繰越利益剰余金'])}円＋当期純利益{yen(ni)}円＝{yen(re_end)}円です。")
    g.check("本店の残高試算表の貸借", sum(H.values()), sum(Hc.values()))
    g.check("支店の残高試算表の貸借", sum(S.values()), sum(Sc.values()))
    g.check("未達整理後の支店勘定＝本店勘定", h_shiten - Y - W, s_honten + X - Z + V)
    g.check("合併貸借対照表の貸借", ta, tl)
    if min(s_honten, cogs, ni, Hc["繰越利益剰余金"]) <= 0:
        g.check("金額は正", 1, 0)
    return g.done()


def build_problems():
    return build_3kyu_dainimon() + build_3kyu_daisanmon() + build_2kyu()


def audit_divisions() -> list[str]:
    """金額の割り算（//）で端数が切り捨てられていないかを確かめる。

    このファイルの // をすべて「割り切れたかを記録する関数」に置き換えて問題を作り直し、
    割り切れなかった行を返す。行末に「# 切り捨て可」と書いた行（問題文で端数処理を指定したものなど）は除く。
    """
    import ast
    from pathlib import Path

    src = Path(__file__).read_text(encoding="utf-8")
    lines = src.splitlines()

    class _T(ast.NodeTransformer):
        def visit_BinOp(self, n):
            self.generic_visit(n)
            if isinstance(n.op, ast.FloorDiv):
                return ast.copy_location(ast.Call(ast.Name("_fd", ast.Load()), [n.left, n.right, ast.Constant(n.lineno)], []), n)
            return n

    hits: dict[int, str] = {}

    def _fd(a, b, ln):
        if isinstance(a, int) and isinstance(b, int) and a % b and "# 切り捨て可" not in lines[ln - 1]:
            hits.setdefault(ln, f"{a}÷{b}")
        return a // b

    tree = ast.fix_missing_locations(_T().visit(ast.parse(src)))
    env = {"_fd": _fd, "__name__": "tables_audit", "__file__": __file__}
    exec(compile(tree, __file__, "exec"), env)
    env["build_problems"]()
    return [f"tables.py {ln}行目: {v} が割り切れません（{lines[ln - 1].strip()[:60]}）" for ln, v in sorted(hits.items())]
