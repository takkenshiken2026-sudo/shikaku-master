# 資格マスター 作業ルール

## デザイン

### 対策サイト（subsites/ 配下の分野サイト）は本体のデザインに揃えない
- 対象: `subsites/` 配下の各試験の対策サイト（boki・hoikushi・kanken・caremane・sharoshi・shobosetsubishi・shoken-analyst・underwriting・zeirishi など、公開先は `site/<名前>/`）。
- 対策サイトは**カードのデザインを残す**（枠線・影・角丸・灰色の背景・楕円形のボタンやラベル）。
- 資格マスター本体（`tools/build_pages.py` が作るページ）の平らなデザイン（カードを減らす、罫線をなくす、角丸2px、影なし、白背景など）は、**対策サイトに持ち込まない**。本体のデザインを変えるときも、対策サイトへは波及させない。
- 全対策サイトに共通で足す修正は、CSS は `subsites/_shared/fixes.css`、JavaScript は `subsites/_shared/fixes.js`（`tools/subsite_assets.py` が学習アプリの JS の末尾に足す）に置く。中身は**表示崩れ・使いにくさの修正だけ**にする（例: スマホで科目タブが潰れる、選択中が見分けにくい、文字や押す所が小さすぎる）。見た目を本体に寄せる上書きは書かない。`subsites/*/base/` は元の仕組みからの複写なので直接は編集しない。
- 経緯: #469・#470 で対策サイトを本体の平らなデザインに揃えたが、元のカードのデザインに戻した。
