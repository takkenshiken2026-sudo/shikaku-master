# アンダーライティング対策マスター（資格マスターの分野別サイト）

生命保険のアンダーライティング（危険選択）を学ぶ問題演習サイト。
登録販売者対策マスター（tohan.shikaku-master.jp）と同じ画面・機能で、問題データだけを差し替えて生成する。

- 公開予定URL: https://underwriting.shikaku-master.jp/（`site.json` の `siteOrigin` で変更可）
- 学習モード: 一問一答（○×）／実践演習（四肢択一・分野別）／予想模試（四肢択一・回ごと）

## 構成

```
site.json            サイト名・分野・説明文・試験情報
data/ichimon.csv     一問一答   id,field,answer(○/×),statement,explanation
data/practice.csv    実践演習   no,field,stem,a,b,c,d,opt1..opt4,ans(1-4),explanation
data/mock.csv        予想模試   set(回),no,field,stem,a,b,c,d,opt1..opt4,ans(1-4),explanation
base/                登録販売者サイトの公開版（画面・学習機能の土台。手で編集しない）
brand/               ロゴ・ファビコン・OGP画像
tools/build.py       生成スクリプト
dist/                生成物（Git 管理外。公開用リポジトリにそのまま置く）
```

`a`〜`d` を入れると「正しいものの組合せ」形式になる（空なら通常の四肢択一）。
解説は必ず「正解は{ans}です。」で始める（ビルド時に検査）。
CSV の本文には半角カンマ・半角の二重引用符を使わない。

## ビルドと確認

```bash
python3 tools/build.py
cd dist && python3 -m http.server 8765   # http://localhost:8765/
```

## 問題作成の方針

- 日本アンダーライティング協会は過去問・問題集を公開・販売していない（公式FAQ）。掲載問題はすべてオリジナルで、「過去問」とは表示しない。
- 協会テキストの文章・構成を再現しない。保険法・保険業法の条文、学会の診断基準、生命保険の一般的な仕組みなど、公開情報を根拠にする。
- 分野（f1〜f6）はこのサイト独自の区分で、協会テキストの章立てとは一致しない。
