# アンダーライティング対策マスター（資格マスターの分野別サイト）

生命保険のアンダーライティング（危険選択）を学ぶ問題演習サイト。
登録販売者対策マスター（tohan.shikaku-master.jp）と同じ画面・機能で、問題データだけを差し替えて生成する。

- 公開URL: https://shikaku-master.jp/underwriting/（資格マスター本体のディレクトリとして公開。`site.json` の `siteOrigin`・`basePath`）
- 学習モード: 過去問形式（択一式・全分野。分野別の過去問ページあり）／実践演習（四肢択一・分野別）／一問一答（○×）

## 構成

```
site.json            サイト名・分野・説明文・試験情報
data/ichimon.csv     一問一答   id,field,answer(○/×),statement,explanation
data/practice.csv    実践演習   no,field,stem,a,b,c,d,opt1..opt4,ans(1-4),explanation
data/kakomon.csv     過去問形式 set(回),no,field,stem,a,b,c,d,opt1..opt4,ans(1-4),explanation
base/                登録販売者サイトの公開版（画面・学習機能の土台。手で編集しない）
brand/               ロゴ・ファビコン・OGP画像
tools/build.py       生成スクリプト
dist/                確認用の生成物（Git 管理外）
```

`a`〜`d` を入れると「正しいものの組合せ」形式になる（空なら通常の四肢択一）。
解説は必ず「正解は{ans}です。」で始める（ビルド時に検査）。
CSV の本文には半角カンマ・半角の二重引用符を使わない。

## ページ構成と「過去問」での検索対策

協会は過去問を公開していないため、「過去問」で検索する人の入口を次の3段で用意している。
無料サイトでは「予想模試」という語は使わない（予想模試は有料で別に販売する予定のため）。

| 住所 | 内容 |
|---|---|
| `kakomon/` | 過去問対策の入口。公開状況・過去問形式の全問一覧・試験概要・勉強法・よくある質問（構造化データつき） |
| `kakomon/<分野>/` | 分野別の過去問。要点まとめと、その分野の過去問形式の問題（正答・解説つき） |
| `kakomon/q001/` 〜 | 過去問形式の問題ページ |
| `q/mock/…` | 旧住所（以前の予想模試）。新しい住所へ転送するだけ（検索対象外） |

- 一問一答・実践演習の各ページの末尾から、同じ分野の過去問ページと入口へリンクする。
- 各ページの正規の住所（canonical）とサイトマップは、末尾 `/` の形でそろえる。
- 分野別ページの住所は `tools/build.py` の `FIELD_SLUG`、要点は `FIELD_POINTS`、題名に使う論点の言い換えは `TOPIC_OVERRIDE` で決める。

## ビルドと公開

公開は資格マスター本体と同じ GitHub Actions（`.github/workflows/pages.yml`）で行う。
本体の `tools/build_pages.py` が `site/` を作り直した後に、次の手順で `site/underwriting/` を生成する。

```bash
python3 tools/build_pages.py                                        # 本体（site/ を作り直す）
python3 subsites/underwriting/tools/build.py --out site/underwriting  # このサイト
cd site && python3 -m http.server 8000   # http://localhost:8000/underwriting/
```

- サイト内の住所（`/q/...`、`/#past` など）はすべて `/underwriting/` から始まる形に書き換える（ビルド時に検査）。
- 表示を速くする仕組み（サービスワーカー）は `/underwriting/` の中だけで動く。本体には影響しない。
- 本体の `site/robots.txt` に、このサイトの `sitemap.xml` の場所を追記する。

## 問題作成の方針

- 日本アンダーライティング協会は過去問・問題集を公開・販売していない（公式FAQ）。掲載問題はすべてオリジナルで、「過去問」とは表示しない。
- 協会テキストの文章・構成を再現しない。保険法・保険業法の条文、学会の診断基準、生命保険の一般的な仕組みなど、公開情報を根拠にする。
- 分野（f1〜f6）はこのサイト独自の区分で、協会テキストの章立てとは一致しない。
