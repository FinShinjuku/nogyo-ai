# 農園のデータの形

1つの農園を1つのJSONで持ちます。日付は `YYYY-MM-DD`、月は `YYYY-MM`、金額は円の整数です。架空の例は、リポジトリの `examples/sample-farm.json` にあります。

| 場所 | 中身 |
| --- | --- |
| `farm` | 農園の名前、経営の形（`個人(青色)`・`個人(白色)`・`法人`・`不明`）、決算月（法人）、インボイス（`登録`・`未登録`・`不明`）と登録番号、人を雇っているか（`employees`）、働く人（役割と人数）、売り先と割合、いちばんの困りごと、3年後の姿 |
| `hearing` | 聞き終えた項目（`done`）、飛ばした項目（`skipped`）、次に聞くこと |
| `crops` | 作物。`id`、`name`、`cycle`（作期の数え方：`年1作`・`年に何作`・`長く取り続ける`・`永年作物`）、`unit`（収穫量の単位）、`unit_note`（換算の目安）、`quality`（品質の見方）、`storage`（貯蔵して売るなら true）、`area_a`（面積、アール）、`note`（品種・樹齢・施設か露地か など）。作物の種類は問いません。前の版の `type`（`米`・`野菜`・`果実`）が残っているデータは、それぞれ `年1作`・`年に何作`・`永年作物` として読みます |
| `fields` | 畑（圃場）。`id`、`name`、`area_a`、`crop_id` |
| `targets` | 収穫量の目標。`crop_id`、`season`（空ならどの作期にも使う）、`qty`、`per`（`10a` か `total`） |
| `harvests` | 収穫の記録。`date`、`field_id`、`crop_id`、`season`（作期の名前。`年に何作` の作物は「2026春作」のように年から始め、去年の同じ作と比べられるようにする）、`qty`、`unit`、`grade`（品質の内訳）、`note` |
| `diary` | 作業日誌。`date`、`field_id`、`crop_id`、`work`、`people`、`hours`、`note`、`alert`（すぐ見てほしい異常） |
| `kpi` | 4つの指標（`収量`・`品質`・`効率`・`安定`）ごとの `score`（1〜5）と `why`（根拠） |
| `issues` | 原因の見立て。`category`（`作業`・`役割`・`目標`・`基準`・`教育`・`管理`）、`text`、`evidence` |
| `tasks` | 業務整理表。`id`、`crop_id`、`period`（時期）、`name`、`now` と `future`（役割ごとに `●` 主担当・`○` 手伝い。経営者の役割名は `経営者`）、`goal`（`type` は `速さ`・`出来ばえ`・`判断の線`・`回数`、`text`）、`head_only`（経営者の頭の中の仕事）、`ai.class`（`AIに任せる`・`基準を作って人に任せる`・`経営者が判断する`） |
| `ai_plan` | AIでの省力化。`id`、`task_id`、`name`、`area`、`status`（`提案`・`試し中`・`定着`・`見送り`）、`ease`（1〜3）、`hours_now_month`、`hours_saved_month`（測ったときだけ）、`cost`、`measure` |
| `first_step` | 最初の一歩。`task_id`、`name`、`measure`（測るものごとに `before` と `after`） |
| `money.rules` | 入出金の記録の決まり（JAの精算書と通帳の扱いなど） |
| `money.balance` | 手元のお金。`date`、`amount`、`note`（最初の聞き取りで「だいたい」と答えたものは「だいたい（本人の話）」と書き、通帳を見せてもらったら直す） |
| `money.entries` | 入出金。`date`、`kind`（`入金`・`出金`）、`amount`、`category`、`partner`、`crop_id`、`memo`、`source` |
| `money.forecast` | 見込み（予定）。`month`（残高の日より後の月）、`in`、`out`（借入れや返済も含めた口座の出入り全部）、`basis`（根拠。根拠のない見込みは入れない） |
| `tax.deadlines` | 期限。`date`、`name`、`note`、`auto`（道具が入れた目安なら true）、`done` |
| `tax.points` | 税理士・JAに聞くこと。`what`、`ask`、`by` |
| `tax.assets` | 長く使う物の買い物。`name`、`date`、`amount`、`note` |
| `customers` | 顧客。`id`、`name`、`channel`（`JA`・`直売所`・`LINE`・`電話` など）、`interval_days`、`last_order`、`last_contact`、`next_contact`、`note` |
| `orders` | 注文。`id`、`date`、`customer_id`、`channel`、`items`（`crop_id`・`qty`・`unit`・`price`）、`ship_date`、`delivery`、`status`（`受付`・`出荷待ち`・`出荷済`・`請求済`・`入金済`・`取消`）、`due_date`、`amount`（なければ品物から計算） |
| `inventory` | 在庫。`crop_id`、`qty`、`unit`、`date` |
| `next_actions` | 次の一歩（多くても3つ） |
| `next_data` | 次に集める数字 |
| `dashboard` | 公開したページの識別子（`artifact`）、スプレッドシートのIDとURL（`sheet_id`・`sheet_url`）、最終更新 |
| `history` | 更新のたびの要約と数字。道具が書くので手で直しません |

入出金のCSV（`nogyo.py import-money` で取り込む形）の見出しは次のとおりです。

```
日付,区分,金額,科目,相手,作物,メモ,出どころ
```
