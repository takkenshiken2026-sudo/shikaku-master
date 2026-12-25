# 消防設備士試験対策マスター（資格マスターの分野別サイト）

消防設備士試験（甲種・乙種）の問題演習サイト。漢字対策マスター（`subsites/kanken/`）の生成スクリプトをもとにし、
登録販売者対策マスターの公開版（`base/`）の画面・学習機能に、問題データを差し替えて生成する。

- 公開URL: https://shikaku-master.jp/shobosetsubishi/（`site.json` の `siteOrigin`・`basePath`）
- 対応している区分: 乙種第6類（消火器。過去問形式3回分90問・実践演習36問・一問一答60問・鑑別10問）。今後、第4類（甲種・乙種）→ 甲種第1類の順に追加する
- 学習モード: 過去問形式（本番の筆記と同じ科目・問題数で1回分ずつ）／実践演習（四肢択一・科目別）／一問一答（○×）

## 構成

```
site.json              サイト名・区分（grades）・科目（fields）・試験情報・よくある質問・要点
data/src/<区分>_kai<回>.py  過去問形式の原稿（1回分。本番と同じ並び）
data/src/<区分>_practice.py 実践演習の原稿
data/src/<区分>_ichimon.py  一問一答の原稿
data/kakomon.csv       過去問形式   set(区分のid),kai(回),no,field,level,key,stem,opt1..opt4,ans,explanation,source
data/practice.csv      実践演習     no,field,level,key,stem,opt1..opt4,ans,explanation,source
data/ichimon.csv       一問一答     id,field,answer(○/×),statement,explanation,source
data/src/<区分>_kanbetsu.py 実技（鑑別等）の記述問題の原稿
data/kanbetsu.csv      鑑別         set(区分のid),no,id,key,figure,question,answers(解答例。「／」区切り),points(採点の要点。「／」区切り),source
figures/               鑑別の線画（SVG。自作。メーカーの製品の形を写さず一般的な形で描く）
data/review_log.csv    一次資料との照合の記録（1問1行）
base/                  登録販売者サイトの公開版（画面・学習機能の土台。手で編集しない）
brand/                 ロゴ・ファビコン・OGP画像（tools/make_brand.py で作る）
tools/convert.py       原稿（data/src）から data/*.csv を作る。照合の記録がない問題を知らせる
tools/build.py         生成スクリプト
tools/make_review_log.py  照合の記録の初版を作ったスクリプト（初回分のみ。以後は review_log.csv に手で行を足す）
dist/                  確認用の生成物（Git 管理外）
```

- 原稿を直したら `python3 tools/convert.py` で CSV を作り直す。CSV を直接編集しない。
- `key` は題名・一覧に使う論点の語。解説は、実践演習・過去問形式は「正解は{ans}です。」、一問一答は「正しい記述です。」か「誤りです。」で始める（ビルド時に検査）。
- 本文に半角カンマ・半角の二重引用符を使わない（数字の桁区切りも付けない）。convert.py が検査する。

## 区分（甲種・乙種と類）

- `site.json` の `grades` に区分を書く。id は乙種が10＋類（乙種第6類＝16）、甲種が20＋類（甲種第4類＝24、特類＝20）。`short` は題名用の略称（「乙6」）、`kind` は「甲種」「乙種」。
- 科目（`fields`）は区分ごとに持つ（id は `o6-hourei-kyotsu` のように区分の略号を付ける）。`examMix` に本番の問題数を書くと、過去問形式の1回分がその問題数になっているかをビルドで検査する。
- 学習アプリでは、区分が2つ以上になると「区分を選ぶ」タブが出る。甲種と乙種の両方があるときは、上の段で種類、下の段で類を選ぶ2段のタブになる（`tools/build.py` の `APP_GRADE_JS`）。
- 過去問形式は区分ごとに複数回を持てる。学習アプリでは「区分×10＋回」（乙種第6類の第1回＝161）を年度の代わりに使い、区分を選んでから「回を選ぶ」で回を選ぶ。`#past-g16`・`#orig-g16`・`#ichimondou-g16` で区分を選んだ状態で開く。
- 選んだ区分・学習記録はブラウザに `shobo_` で始まる名前で保存する（同じドメインの他の分野サイトと混ざらないように）。

## ページ構成と「過去問」での検索対策

センターは過去の試験問題の一部だけを公開している（著作権はセンターにあり、二次利用は禁止）。そのため公開問題は転載せず、
本番の筆記と同じ科目・問題数の並びで作ったオリジナル問題を「過去問形式」として掲載する。無料サイトでは「予想模試」という語は使わない（ビルドで検査）。

| 住所 | 内容 |
|---|---|
| `kakomon/` | 全区分の入口。公式の過去問の公開状況・試験の概要・免状の種類・勉強法・よくある質問（構造化データ：FAQPage・ItemList・BreadcrumbList） |
| `kakomon/otsu6/` | 乙種第6類の入口。回ごとの一覧・試験の概要・科目と問題数・科目別の一覧・よくある質問 |
| `kakomon/otsu6/1/` | 第1回の問題を本番の並びで1ページに（問題・正答・解説の開閉） |
| `kakomon/otsu6/1/q01/` 〜 | 過去問形式の問題ページ |
| `kakomon/otsu6/<科目>/` | 科目別の過去問。要点まとめと、その科目の過去問形式の問題 |
| `kakomon/otsu6/kanbetsu/` | 実技（鑑別等）の入口。本番は写真で出題されること、このサイトは文章と一般的な形の線画で出題していることを明記 |
| `kakomon/otsu6/kanbetsu/k01/` 〜 | 鑑別の記述問題（問題・線画、解答例と採点の要点の開閉、根拠） |
| `q/practice/otsu6/`・`q/ichimon/otsu6/` | 実践演習・一問一答の一覧。問題ページは `q/practice/otsu6/p1/`・`q/ichimon/s/<id>/` |

## 品質の決まり

- 全問に根拠（法令の条文番号、告示の名称）を付け、作りながら一次資料の本文と照合する。結果は `data/review_log.csv` に1問1行で記録する（判定は OK・修正・未確認）。記録のない問題は convert.py が知らせる。
- 法令は2027年4月1日に施行されているもの（`site.json` の `lawBaseDate`）。センターは「施行日以降に実施される試験は改正後の内容で出題」としている（センターのよくある質問）。
- 条文は e-Gov法令検索の API v1（現行条文）で取得し、2027年4月1日までに施行される改正の有無は API v2 の改正履歴（`/api/2/law_revisions/<法令ID>`）で確認した（2026年12月25日）。
  - 消防法施行令・消防法施行規則・消火器の規格省令・消火器用消火薬剤の規格省令・計量単位令：未施行の改正なし
  - 消防法：令和8年法律第98号のうち、2026年12月18日施行の部分は本則の条文の変更なし（附則のみ）。2028年6月17日施行の部分は第16条の26・第21条の27（役員の欠格）の変更で、基準日より後のため反映しない
- 年度の途中（2027年4月2日〜2028年3月31日）に施行される改正が見つかったら、その論点に「〇年〇月〇日から改正」と注記する。
- 問題を追加したら、照合を終えてから `python3 tools/make_review_log.py` で記録のない問題の行を足す（直した問題は、スクリプトの FIXES に指摘と直した内容を書いてから実行する）。
- 選択肢の検査（ビルドで止める）：正解だけが明らかに長い問題（科目ごとに15％以下）、正解の番号の偏り（区分ごとに各番号15％以上、20問以上のとき）、一問一答の○の割合（35〜65％）。

## センターのサイトへのリンク

センターの「このサイトについて」では、リンクは営利を目的としない限り原則自由で、トップページにリンクし、事前にFAXで連絡するとされている。
連絡が済むまでは `site.json` の `officialLink.enabled` を `false` にし、センター名を文字だけで案内する（`shoubo-shiken.or.jp` を含む出力が残っているとビルドがエラーになる）。

## ビルドと公開

公開は資格マスター本体と同じ GitHub Actions（`.github/workflows/pages.yml`）で行う。

```bash
python3 tools/build_pages.py                                                # 本体（site/ を作り直す）
python3 subsites/shobosetsubishi/tools/build.py --out site/shobosetsubishi  # このサイト
cd site && python3 -m http.server 8000   # http://localhost:8000/shobosetsubishi/
```

本体の `tools/build_pages.py` は `site/` を作り直し、各分野サイトの生成物を消す。実行した後は、各分野サイトの build.py も実行するか、対象外の `site/` の変更を戻す。
