# exam-prep — 試験別「対策サイト」（公開前）

資格マスター（shikaku-master.jp）のサブドメインで展開する、試験ごとの対策サイト（一問一答・実践演習・過去問・復習・試験ガイド）を作る場所です。
メンタルヘルスマスター（mentalhealth-master.jp）のサイトエンジンを複製し、**1つのエンジン × 試験ごとの設定とデータ** で何試験でも作れる構成にしています。

- 公開先の想定: `<サイトID>.shikaku-master.jp`（例: `itpassport.shikaku-master.jp`）
- **現在はすべて公開前**です。本番の資格マスター（`site/` と `.github/workflows/pages.yml`）には一切つないでいません（`exam-prep.yml` は検査だけで配信しない）。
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
    tohan/                登録販売者（一問一答・実践演習。sources/tohan から生成。掲載中の章は make_ichimon.py の CHAPTERS）
      site-config.json    試験名・色・分野・試験概要・FAQ・公開設定
      data/*.csv          一問一答・実践演習・過去問・記事など
      sections/           ページの節ごとの文言の差し替え（任意。下記）
      page-overrides.json ページの文言の差し替え（任意。下記）
  sources/
    tohan/                登録販売者の問題の元データと生成スクリプト（下記）
  tools/
    import_engine.py      MHからエンジンを取り込み直す
    new_site.py           新しい試験のひな形を作る（資格マスターのデータを流し込む）
    build.py              サイトをビルド → dist/<サイトID>/
    check_leaks.py        MHの固有語・未記入欄が残っていないか検査
    ci.sh                 自動検査一式（GitHub Actions の .github/workflows/exam-prep.yml から実行）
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
- MHの固有語（「メンタルヘルス」、MHのGA4・Clarity・AdSense・問い合わせURL等）と「（要記入）」の残り

### ビルド時に自動で行う後処理（`build.py`）

- **中身のない入口を隠す**: 過去問0問・実践演習0問なら、全ページのヘッダーの「過去問」「実践演習」と案内文から外す。試験ガイド記事が0本なら、案内から外し、記事一覧ページを noindex にしてサイトマップから除く。GA4 が未設定なら、プライバシーのアクセス解析の項を「使用していません」にする
- **発行者の説明文**: `organizationDescription`（構造化データの発行者の説明）・`siteDescription`（サイトの説明・PWA）を設定すると、雛形の「過去問演習・一問一答・用語解説・試験ガイドを制作…」を置き換える
- **ページ文言の差し替え**（試験ごと。対象が見つからなければビルドを止める）
  - `sites/<id>/sections/<ページ>/<見出しid>.html`: そのページの `<section aria-labelledby="見出しid">` の中身を置き換える（`main.html` なら `<main>` の中身。404 用）
  - `sites/<id>/page-overrides.json`: `{"replace": [{"file", "find", "replace"}]}`。find はビルド出力の文字列
  - 差し替え文の `{{brandName}}` `{{examName}}` `{{contactUrl}}` `{{domain}}` は site-config の値になる

### 公開前検査（公開時の出力の確認）

```bash
python3 exam-prep/tools/build.py tohan --as-published   # → dist/tohan-published/（配信はしない）
```

公開時と同じ出力（noindex なし・robots.txt 許可・CNAME あり）を作り、次の項目があれば「公開不可」と表示して終了コード1を返す。

- お問い合わせ先（`contactUrl`）が `example.com` のまま（置かない場合は `""` にする。リンク・運営者の表の「連絡先」・お問い合わせの節を全ページから外して公開し、取り除き漏れがあればビルドを止める）
- `prepSite.contentReviewed` が `true` でない（問題の確認・監修が済んでいない）
- 仮のURL（`https://example.com/`）がページに残っている、固有語が残っている

GA4 未設定・CNAME なしは「注意」として表示するだけ。

### 自動検査（GitHub Actions）

`.github/workflows/exam-prep.yml` が `exam-prep/` の変更のたびに `tools/ci.sh` を実行する（配信はしない）。
手元でも `bash exam-prep/tools/ci.sh` で同じ検査ができる。

1. `sources/*/make_*.py` で作り直した問題データが、置かれている CSV と一致すること
2. 全サイトのビルドとエンジンの検証
3. 固有語の検査
4. `published: true` のサイトは公開前検査

## 公開の手順（GitHub Pages・サブドメイン）

GitHub Pages は1リポジトリにつき独自ドメインが1つのため、資格マスター本体（このリポジトリ・shikaku-master.jp）とは別に、**試験ごとに配信用の公開リポジトリ**（例: `takkenshiken2026-sudo/tohan-site`）を作る。ソースはこのリポジトリに置いたままで、配信用リポジトリにはビルド結果だけが入る。

配信は `.github/workflows/exam-prep-deploy.yml` が行う。main に exam-prep/ の変更が入ったとき（と手動実行）に `tools/ci.sh` の検査を通し、`prepSite.published` が `true` で `prepSite.githubPagesRepo` があるサイトだけ、ビルド結果（CNAME 入り）を配信用リポジトリの `gh-pages` ブランチへ1コミットで上書きする。本体の `pages.yml` には触れない。

### 最初に一度だけ行うこと

1. GitHub の「Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token」で、対象リポジトリを配信用リポジトリだけに限定し、権限「Contents: Read and write」のトークンを作る（試験を増やしたらトークンの対象リポジトリに追加する。有効期限が切れたら作り直す）
2. このリポジトリの「Settings → Secrets and variables → Actions」に `EXAM_SITES_TOKEN` として登録する

### サイトごとに行うこと（例: 登録販売者 `tohan`）

1. 公開リポジトリ `tohan-site` を作る（中身は空でよい）。上の1のトークンの対象に加える
2. `sites/tohan/site-config.json` の `contactUrl` を本物のお問い合わせ先にし（まだ置かない場合は空にする）、`prepSite.githubPagesRepo` を 1 のリポジトリ名にする
3. `python3 exam-prep/tools/build.py tohan --as-published` で「公開前検査: 止める理由なし」になることを確かめる
4. `prepSite.published` を `true` にして main に取り込む → ワークフローが `tohan-site` の `gh-pages` ブランチへ配信する
5. `tohan-site` の「Settings → Pages」で、Source を「Deploy from a branch」、ブランチを `gh-pages`・`/(root)` にする。Custom domain に `tohan.shikaku-master.jp` が入っていることを確認する（配信物の CNAME で入る）
6. ムームーDNS（コントロールパネル → ドメイン管理 → ムームーDNS → shikaku-master.jp の「変更」→ カスタム設定）に1行追加して「セットアップ情報変更」で保存する。既存の行（本体用の A レコード等）には触れない
   - サブドメイン `tohan`／種別 `CNAME`／内容 `takkenshiken2026-sudo.github.io`／優先度 空欄
7. 5 の画面で DNS の確認が通ったら「Enforce HTTPS」にチェックを入れる（証明書の発行に数分〜1時間ほどかかる）
8. Google Search Console に `https://tohan.shikaku-master.jp/` を登録し、`sitemap.xml` を送信する

- 他人に同じサブドメインを使われないよう、GitHub のアカウントの「Settings → Pages → Add a domain」で `shikaku-master.jp` を確認済みドメインにしておくとよい（ムームーDNS に TXT レコードを1行追加する。表示される値をそのまま入れる）
- 公開をやめるときは `tohan-site` の Pages を止める（`published=false` に戻しただけでは、すでに配信されたものは消えない）
- 配信物の `site-config.json` からは運用メモ（`prepSite`）を取り除いている
- `engine/_headers`（長期キャッシュ指定。GitHub Pages では効かない）は配信物に含めない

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
| 一問一答の各問ページを検索に出す | `"ichimonIndex"`: 既定はMHの方針どおり全問 noindex。`true` で全問 index、`"correct"` で正答が○の問だけ index（×問は noindex, follow）。index のページだけサイトマップに載る |
| 実践演習の各問ページを検索に出す | `"practiceIndex": true`（既定はMHの方針どおり noindex） |
| 組み合わせ問題の記述の記号 | `"statementLabels": ["a","b","c","d"]`（既定はア〜エ） |
| 実践演習の各問ページの見出し | `practice_questions.csv` の任意列 `title`（例「医薬品の本質」）。見出しが「第1001問（医薬品の本質・第1章）」になる |
| 各問・一覧ページの説明文 | `seoCopy.mockExam`・`studyModes`・`ichimonTail`（各問 description の末尾）・`ichimonIndexDescription`（一覧の description。`{count}` 可）・`hideAnswer`（description・OGP に「正答: ○」を出さない） |

## `prepSite`（このリポジトリ独自の設定）

| キー | 意味 |
|---|---|
| `published` | `false` の間は noindex・robots全拒否・CNAMEなし |
| `contentReviewed` | 問題の確認・監修が済んだら `true`（公開前検査の条件） |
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
8. 過去問0問の試験では「過去問」入口とヘッダーの過去問を隠し、番号を振り直す（8b: 実践演習0問なら実践演習も同様）
9. 弱点集中対策の番号を、表示中の入口の数から決める
10. 問題一覧の分野見出しの id 重複を修正（カタカナの分野名が全部「系」になっていた）
11. スマホの問題一覧で長い分野名が問題文に重なる不具合を修正
12. スマホの問題一覧で問題文の3行目がはみ出す不具合を修正（MH本番でも発生している既存の不具合）
13. 級が複数ある試験の「他の級」案内のMH検定名を汎用化
14. 整合性検査が「過去問一覧」という表示名と実践演習タブを決め打ちしていたのを、設定（フッターの key `q` の表示名・`staticQuestionModes`）に合わせる
15. 一問一答の分野選択に、問題が1問もない分野を出さない（章を順に追加していく試験向け）
16. 「今日のミッション」に、その試験では解けない課題（実践演習0問・過去問0問・問題のない分野）を出さない
17. 過去問0問の試験: モード切替タブから「過去問」を外し、`q/index.html`（フッターの問題一覧）は実践演習／一問一答の一覧へ転送するだけのページにする（サイトマップに載せない・検査も転送ページとして扱う）。各問ページの関連リンクの「過去問一覧」も外す
18. 一問一答の各問ページの見出し・タイトルに、`ichimon_questions.csv` の任意列 `title` を使う（空なら従来どおり id）
19. スマホの問題一覧で長い id が隣の分野欄に重なる不具合を修正（折り返す）。一覧の検索欄の例からMHの id 形式を削除
20. 発行者・サイトの説明文を `organizationDescription`・`siteDescription` で設定できるようにする
21. お問い合わせ先が未設定のとき、公式サイトURLの置換に巻き込まれて「…htmlcontact」という壊れたURLになる不具合を修正
22. 一問一答の「前の問題／次の問題」に id ではなく `title` を出す
23. スマホで長い分野名の選択肢を折り返す
24. **Microsoft Clarity の既定IDがMHのもので、未設定のサイトでもMHの Clarity に計測が送られていた**。既定を空にし、`clarityProjectId` を設定したときだけ動かす
25. トップの title・description・OGP・PWA の説明に、0問のモード（「実践演習0問」）や問題のない分野を出さない
26. OGP画像の添え書き（既定「過去問・演習・用語解説」）を `brandTagline` で設定できるようにする
27. 一問一答の各問ページを `ichimonIndex` で検索対象（index, follow）にできるようにする（全問 / ○の問だけ）
28. 一問一答の各問・一覧ページの description の定型文（「過去問・実践演習・一問一答と併用」「年度・分野別に掲載」）を `seoCopy` で差し替え可能にする
29. 各問ページの description・OGP の「正答: ○」を `seoCopy.hideAnswer` で外せるようにする（本文の正答は元から「正答・解説を表示」で隠れている）
30. 組み合わせ問題の記述の記号（ア〜エ固定）を `statementLabels` で変えられるようにする
31. 実践演習の各問ページの見出し・title に `title` 列（論点名）を入れる
32. 実践演習の分野選択に、問題のない分野を出さない
33. 実践演習の各問ページを `practiceIndex` で検索対象にできるようにする
34. **CSV を `splitlines()` で行に分けてから読んでいたため、セル内の改行が消えていた**（解説が一段落に詰まる）。改行を残して読む
35. 問題画面の解説欄で、セル内の改行をそのまま表示する

`engine_patches.py` は取り込み直後のエンジンに1回適用する前提です。適用済みのエンジンに再実行すると、正規表現で直す古い項目（1・4〜7）が「対象が見つかりません」と警告します（実害なし）。

## 既知の課題（次にやること）

- **試験ガイド記事**: 記事CSV（`guide_articles.csv`）の作成手順・生成ツール（MHの `populate_guide_articles_*` 系）は持ち込んでいない。資格マスター側の記事基盤（`content/articles/*.md`）と寄せるか検討
- **用語集・知識ハブ**: MHの用語集（`terms/`）は持ち込んでいない（試験ごとにデータ作成が必要）
- **公開方法**: GitHub Pages に決定（下の「公開の手順」）。本体とは別に、試験ごとに配信用の公開リポジトリを作り、サブドメインを向ける
- **MH専用のまま残っている機能**: 解答速報（`build_sokuhou_pages.py`。`sokuhou_rounds.csv` にデータを入れたときだけ動く）と、試験ガイドの合格率グラフ（`guide_charts.py`）は文言がMH向け。使う試験が出たら `engine_patches.py` で汎用化する（使った場合は固有語チェックが検出する）
- **見本サイトの問題**: `sites/itpassport/data/` の問題は画面確認用の独自作成サンプル（一問一答14問・四択7問）。公開前に監修・拡充すること

## 登録販売者（`sites/tohan`）の問題の作り方

元データは `sources/tohan/` にあり、問題CSVは手で直さずスクリプトで作る。

| ファイル | 中身 |
|---|---|
| `ronten_chN.csv` | 論点一覧（第1〜5章・計1,379論点）。別チャットで厚労省「試験問題の作成に関する手引き（令和8年4月一部改訂）」から機械的に抜き出したもの（Claude Sheets「登録販売者 論点一覧」の各章シートの書き出し。列の並びは第1章に合わせ、重要度は「重要度（案）」列）。根拠本文・行番号・重要度（案）・出題の着眼点つき |
| `batsu_ch1.tsv` | ×問題（誤文と「正しくは」）。重要度A・Bの129論点に1問ずつ手書き。別の論点の年号などを引くときは「参照論点」列に論点番号を書く |
| `maru_ch1.tsv` | ○問題の書き直し（94論点）。「要点」のままでは主語がない・「③〜⑤」のように単独で読めない・矢印の略記・複数の文・体言止めなど、本試験の記述らしくない論点を手引きの文言で1文に書き直したもの。×問題が入れ替えている箇所を含めるようにしている |
| `mondai_chN.tsv`（第2章以降） | 論点ごとの○の設問文と×の作り方。○は手引きの1文（下書きは `draft_mondai.py` が根拠本文から自動で選び、主語がない文・表や条文で選べない論点は手で書いた）。×は○の文の「置換前」を「置換後」に置き換えて作る（「\|」区切りで複数を同時に置換。置換前は○の文にちょうど1回あること）。「正しくは」は空なら置換の内容から作る。重要度A・Bの論点はすべて×を持つ |
| `draft_mondai.py` | `mondai_chN.tsv` の下書きを作る道具（一度だけ使う。既存のファイルは上書きしない） |
| `make_ichimon.py` | 上のファイルから `sites/tohan/data/ichimon_questions.csv` を作る |
| `make_jissen.py` | 同じ○・×の文から実践演習（五肢択一）`sites/tohan/data/practice_questions.csv` を作る |

```bash
python3 exam-prep/sources/tohan/make_ichimon.py   # 一問一答の生成と検査
python3 exam-prep/sources/tohan/make_jissen.py    # 実践演習の生成と検査
python3 exam-prep/tools/build.py tohan
```

- ○問題: 論点の「要点」をそのまま設問文にする（全138問。`maru_ch1.tsv` にある論点はその文）。×問題: `batsu_ch1.tsv` の誤文（129問）
- 解説: 手引きの根拠本文を行番号・ページつきで引用する
- 生成時の検査: 設問文の書き方（矢印の略記がない・1文である・述語で終わる・140字以内）、×問題が重要度A・Bの論点をすべて覆うこと、「正しくは」と○問題の書き直しの数字・かぎ括弧内の語句が根拠本文にあること、誤文が根拠本文と同一でないこと。1件でも外れたら終了コード1
- id は「章-論点の通し番号-問番号」（例: `1-005-2`）。問1・問2 のどちらが○かは論点番号のハッシュで決め、id や見出しから正誤が分からないようにしている。**id は URL になるので、公開後は論点一覧の並びを変えない**（章ごとに別ファイル。書き終えた章を `make_ichimon.py` の `CHAPTERS` に足す）
- 全角の英数字は表示用に半角へそろえる

実践演習（`make_jissen.py`）:

- 論点を中項目ごとに4つずつ束ね（4つに満たない中項目は同じ大項目の隣と合わせる）、1問にする。問番号は「章×1000＋章内の通し番号」（第1章は1001〜1038、第2章は2001〜2064、第3章は3001〜3197、第4章は4001〜4050、第5章は5001〜5038）
- 形式は本試験と同じ3種類を順番に回す: 正誤の組み合わせ・正しいものの組み合わせ・誤っているもの（×のない論点が多い束では正誤の組み合わせになる）
- 記述は一問一答で検査済みの○の文・×の誤文だけを使い、新しい文は作らない。正答は記述の正誤から機械的に決まる
- 正答番号は、それまでに少ない番号へ置いて偏りを防ぐ（章ごとに数える。第1章は 1:7・2:7・3:8・4:8・5:8、第2章は 1:14・2:13・3:12・4:12・5:13、第3章は 1:39・2:40・3:40・4:39・5:39、第4章は 1:10・2:10・3:10・4:11・5:9、第5章は 1:8・2:7・3:7・4:7・5:9）
- 生成時の検査: 作り方と別に記述の正誤から正答を数え直して1つに決まること、選択肢の重複、1問の中の論点の重複、使われていない論点。1件でも外れたら終了コード1
- 解説: 記述ごとに「正しい（手引きの該当箇所）」か「誤り。正しくは…（該当箇所）」。注意点は論点一覧の「出題の着眼点」
- 問番号は URL になるので、公開後は論点の束ね方を変えない

**公開前に必要なこと**（`build.py tohan --as-published` で確認できる）: お問い合わせ先（`contactUrl`）の設定と配信先の用意。問題はAI作成で、2026年12月に全件を手引きの根拠本文と照合し（AIによる照合。各設問の文が根拠本文の記載と食い違わないか、×の文が確実に誤りになっているか）、`contentReviewed` を `true` にした。資格者（薬剤師・登録販売者）の監修は受けていない。
