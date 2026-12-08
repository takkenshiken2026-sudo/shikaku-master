# exam-prep — 試験別「対策サイト」（公開前）

資格マスター（shikaku-master.jp）のサブドメインで展開する、試験ごとの対策サイト（一問一答・実践演習・過去問・復習・試験ガイド）を作る場所です。
メンタルヘルスマスター（mentalhealth-master.jp）のサイトエンジンを複製し、**1つのエンジン × 試験ごとの設定とデータ** で何試験でも作れる構成にしています。

- 公開先の想定: `<サイトID>.shikaku-master.jp`（例: `itpassport.shikaku-master.jp`）
- **現在はすべて公開前**です。本番の資格マスター（`site/` と `.github/workflows/pages.yml`）には一切つないでいません。
- ビルド結果（`dist/`）は全ページ `noindex`・`robots.txt` で全拒否になります（`prepSite.published` が `false` の間）。
- メンタルヘルスマスターのリポジトリは**読むだけ**で、書き込みは一切しません。

## 構成

```
exam-prep/
  engine/                 共通エンジン（MHから取り込み。直接編集しない）
    ENGINE_SOURCE.json    取り込み元のコミット
  engine_patches.py       エンジンへの改修（取り込みのたびに自動適用）
  sites/
    _template/            新しい試験のひな形
    itpassport/           見本サイト（ITパスポート）
      site-config.json    試験名・色・分野・試験概要・FAQ・公開設定
      data/*.csv          一問一答・実践演習・過去問・記事など
  tools/
    import_engine.py      MHからエンジンを取り込み直す
    new_site.py           新しい試験のひな形を作る（資格マスターのデータを流し込む）
    build.py              サイトをビルド → dist/<サイトID>/
    check_leaks.py        MHの固有語・未記入欄が残っていないか検査
  dist/                   ビルド結果（git管理外）
```

## よく使う手順

### 新しい試験を追加する

```bash
# 資格マスターに載っている資格なら、資格ID（c-xxxx）で試験概要を自動で流し込む
python3 exam-prep/tools/new_site.py boki3 --cert c-3625
```

1. `sites/<id>/site-config.json` の「（要記入）」と `fields`（分野）を埋める
2. `sites/<id>/data/` に問題・記事を入れる（列の定義はエンジンの `engine/data/*.csv` と同じ）
3. ビルドして確認

```bash
python3 exam-prep/tools/build.py boki3
cd exam-prep/dist/boki3 && python3 -m http.server 8000   # http://localhost:8000
```

### ビルド時に自動で行う検査

- 問題データの形式（分野名が `fields` にあるか、正答番号が選択肢の範囲内か等）
- 内部リンク切れ、サイトマップ、構造化データ
- MHの固有語（「メンタルヘルス」、MHのGA4・問い合わせURL等）と「（要記入）」の残り

## 試験ごとの違いへの対応（設定で切り替え）

| 試験の形 | 設定 |
|---|---|
| 四択（ITパスポート等） | 標準（`choice_1`〜`choice_4`） |
| 五択（社労士・行政書士等） | CSVに `choice_5` 列を足す（最大8択まで表示可） |
| 三択・二択（FP学科の一部等） | `site-config.json` に `"extendedCorrectAnswers": true` |
| 複数正解・組合せ（ア-2;イ-3 形式） | 同上（`extendedCorrectAnswers`） |
| ○×（一問一答） | `ichimon_questions.csv`（answer は ○ / ×） |
| 級・コースが複数（簿記2級/3級等） | `sites/<id>/grades.json` ＋ `sites/<id>/grades/<級>/`（MHのI種/II種/III種と同じ仕組み。`/3kyu/` のような下層に出る） |
| 過去問を載せられない試験 | `past_questions.csv` を空にするとトップの「過去問」入口が自動で隠れる |
| サイトの色 | `theme.accent` |
| トップの帯（例「2027年度試験対応」） | `prepSite.topBadge`（空なら非表示） |
| お知らせ | `topNoticeLines` |
| GA4・AdSense | `ga4MeasurementId`・`adsenseClientId`（空なら出力しない） |

## `prepSite`（このリポジトリ独自の設定）

| キー | 意味 |
|---|---|
| `published` | `false` の間は noindex・robots全拒否・CNAMEなし |
| `subdomain` | 公開予定のホスト名 |
| `shikakuMasterSlug` | 資格マスターの資格ID（試験概要の出典） |
| `factsCheckedAt` | 試験概要の確認日（資格マスター側の確認日） |
| `topBadge` | トップの帯の文言 |
| `aboutUpdated` | 「このサイトについて」の最終更新日（未設定ならビルド日） |
| `leakAllow` | 固有語検査で許可する語（メンタルヘルス系の試験を作る場合など） |

## エンジンの更新（MH側の改善を取り込む）

```bash
python3 exam-prep/tools/import_engine.py --from /path/to/mentalhealth-master
python3 exam-prep/tools/build.py --all
```

- `engine/` は丸ごと作り直されます。エンジンへの改修は必ず `engine_patches.py` に書いてください（直接編集は消えます）。
- MH側の変更でパッチが当たらなくなると、取り込み時に「パッチ対象が見つかりません」と警告して止まります。

### `engine_patches.py` で直している点

1. 注意書きのMH公式サイト・厚労省リンクを、各試験の公式リンクへ
2. 応援メッセージのMH固有の一文（安全配慮義務・ストレスチェック）を汎用化
3. 404ページと解答速報画像にも試験名・サイト名を差し込む
4. 404ページのMHの問題数・試験日程ページへの案内を削除
5. 「このサイトについて」の最終更新日をビルド時に差し込む
6. トップの「2027年版対応」の帯を設定化
7. トップのMHのお知らせ（2026年11月24日）を削除
8. 過去問0問の試験では「過去問」入口とヘッダーの過去問を隠し、番号を振り直す
9. 弱点集中対策の番号も同様に詰める
10. 問題一覧の分野見出しの id 重複を修正（カタカナの分野名が全部「系」になっていた）
11. スマホの問題一覧で長い分野名が問題文に重なる不具合を修正
12. スマホの問題一覧で問題文の3行目がはみ出す不具合を修正（MH本番でも発生している既存の不具合）
13. 級が複数ある試験の「他の級」案内のMH検定名を汎用化

## 既知の課題（次にやること）

- **過去問一覧ページ（`q/index.html`）**: 過去問が0問でも「過去問」タブが既定で開く。過去問を持たない試験では実践演習タブを既定にしたい（エンジンの検査 `validate_site_integration.py` が過去問タブ前提のため、合わせて直す必要あり）
- **試験ガイド記事**: 記事CSV（`guide_articles.csv`）の作成手順・生成ツール（MHの `populate_guide_articles_*` 系）は持ち込んでいない。資格マスター側の記事基盤（`content/articles/*.md`）と寄せるか検討
- **用語集・知識ハブ**: MHの用語集（`terms/`）は持ち込んでいない（試験ごとにデータ作成が必要）
- **公開方法**: サブドメインごとに配信先（GitHub Pages は1リポジトリ1サイトのため、別リポジトリ or Cloudflare Pages 等）を決める必要がある
- **MH専用のまま残っている機能**: 解答速報（`build_sokuhou_pages.py`。`sokuhou_rounds.csv` にデータを入れたときだけ動く）と、試験ガイドの合格率グラフ（`guide_charts.py`）は文言がMH向け。使う試験が出たら `engine_patches.py` で汎用化する（使った場合は固有語チェックが検出する）
- **見本サイトの問題**: `sites/itpassport/data/` の問題は画面確認用の独自作成サンプル（一問一答14問・四択7問）。公開前に監修・拡充すること
