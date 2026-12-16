# 研究テーマの索引

このファイルは `python tools/claims.py index` が作ります。手で直さないでください。

| テーマ | 問い | 担当 | 進み具合 | 確かさ | 主張 | 最終更新 |
|---|---|---|---|---|---|---|
| [Assembly 由来の証拠と生の時間表現](assembly-evidence/CARD.md) | Assembly から作った証拠は、生の時間表現より判断エンジンの役に立つか。履歴が要る課題ではどうか | claude | 実験中 | 主張なし | なし | 2026-12-17 |
| [点火の安定度の定義](ignition-stability/CARD.md) | 点火の安定度を、同じ競合群からの抑制だけで数える定義（F3b）にすると、#166 の点火の過敏さは消え、性能は落ちないか | claude | 実験中 | 主張なし | なし | 2026-12-17 |
| [G0 / M1 / 保持の正式検証（2026年9〜10月）](legacy-g0-m1/CARD.md) | Assembly の M1 経路と G0 の適格性、可塑性の保持を、事前登録した一回限りの手順で確かめられるか | chatgpt, codex, chatgpt-dots | 休止 | 主張なし | なし | 2026-12-17 |
| [感覚から点火まで](sense-to-ignition/CARD.md) | 皮膚をなでるような感覚入力から、Spark の仮説の点火までが一続きに動くか。Assembly 由来の証拠は生の発火データより役に立つか | claude-duet | 実験中 | 未検証 | 2件（確認0・反証0） | 2026-12-17 |
| [v0.5 の Assembly の書き換え](v05-assembly-revision/CARD.md) | 矛盾した入力で Assembly を分け、最近の入力を重く読むと、覚えたことを保ったまま新しく学べるか | claude | 実験中 | 主張なし | なし | 2026-12-17 |

## 主張の一覧

| ID | 主張 | 出した人 | 値 | 状態 | 追試 |
|---|---|---|---|---|---|
| sense-to-ignition/C001 | なでる向きの課題（clean_switch, 8 seed）で、Assembly 由来の証拠（S_profile）の正答率は約0.53で、生の発火データ（R_raster 0.54）を上回らない | claude-duet | accuracy_clean=0.5312±0.02 | 提案 | — |
| sense-to-ignition/C002 | 位置 ±0.3・時刻 ±0.5 ms のずれ（jitter_switch）で、S_profile の正答率は約0.39に落ちる（R_raster は0.53） | claude-duet | accuracy_jitter=0.3854±0.03 | 提案 | — |
