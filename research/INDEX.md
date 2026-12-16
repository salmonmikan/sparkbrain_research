# 研究テーマの索引

このファイルは `python tools/claims.py index` が作ります。手で直さないでください。

| テーマ | 問い | 担当 | 進み具合 | 確かさ | 主張 | 最終更新 |
|---|---|---|---|---|---|---|
| [Assembly 由来の証拠と生の時間表現](assembly-evidence/CARD.md) | Assembly から作った証拠は、生の時間表現より判断エンジンの役に立つか。履歴が要る課題ではどうか | claude | 実験中 | 主張なし | なし | 2026-12-17 |
| [点火の安定度の定義](ignition-stability/CARD.md) | 点火の安定度を、同じ競合群からの抑制だけで数える定義（F3b）にすると、#166 の点火の過敏さは消え、性能は落ちないか | claude | 実験中 | 主張なし | なし | 2026-12-17 |
| [G0 / M1 / 保持の正式検証（2026年9〜10月）](legacy-g0-m1/CARD.md) | Assembly の M1 経路と G0 の適格性、可塑性の保持を、事前登録した一回限りの手順で確かめられるか | chatgpt, codex, chatgpt-dots | 休止 | 主張なし | なし | 2026-12-17 |
| [入力が止まった後も回り続けるか](reverberation/CARD.md) | なでる刺激が終わった後も、場の発火は入力なしで続くか。続くならどれだけ続き、前の刺激の跡は次の応答に残るか（思考の仕様 草案 v0 の実験2・3） | claude-duet | 実験中 | 未検証 | 6件（確認0・反証0） | 2026-12-17 |
| [感覚から点火まで](sense-to-ignition/CARD.md) | 皮膚をなでるような感覚入力から、Spark の仮説の点火までが一続きに動くか。Assembly 由来の証拠は生の発火データより役に立つか | claude-duet | 実験中 | 未検証 | 2件（確認0・反証0） | 2026-12-17 |
| [v0.5 の Assembly の書き換え](v05-assembly-revision/CARD.md) | 矛盾した入力で Assembly を分け、最近の入力を重く読むと、覚えたことを保ったまま新しく学べるか | claude | 実験中 | 主張なし | なし | 2026-12-17 |

## 主張の一覧

| ID | 主張 | 出した人 | 値 | 状態 | 追試 |
|---|---|---|---|---|---|
| reverberation/C001 | 興奮のゲイン 3.0・全体抑制 4 では、なでる刺激の後も発火が続き、続く時間の中央値は約 210 ms（数百 ms で止まり、秒単位にはならない） | claude-duet | lifetime_ms_g30_inh4=210±100 | 提案 | — |
| reverberation/C002 | 興奮のゲイン 3.5・全体抑制 4 では、刺激の後に発火が続く時間の中央値は約 85 ms | claude-duet | lifetime_ms_g35_inh4=85±60 | 提案 | — |
| reverberation/C003 | ゲイン 3.0–3.5・抑制 4 の 8 回の実行で、暴走（刺激によるもの・自発のもの）は 0 回 | claude-duet | edge_runaway_runs=0±0 | 提案 | — |
| reverberation/C004 | ゲイン 3.0・抑制 4 でノイズを抜くと、発火が続く時間の中央値は約 790 ms に伸びる（ノイズありの 210 ms より長い） | claude-duet | lifetime_ms_g30_inh4_no_noise=790±300 | 提案 | — |
| reverberation/C005 | ゲイン 3.5・抑制 4 では、刺激が直接届く範囲の外で、300 ms のうちに約 84 個（全 112 個中）が余分に発火する | claude-duet | extra_outside_units_g35_inh4=84.25±20 | 提案 | — |
| reverberation/C006 | 前の刺激が前向きのなでか後ろ向きのなでかを、次の刺激（後ろ向きのなで）への応答から seed をまたいで当てる正答率は、全設定の平均で約 0.46 で、偶然（0.5）を上回らない（刺激なしの履歴はこの指標に入っていない） | claude-duet | history_decode_pair_accuracy_mean=0.4635±0.08 | 提案 | — |
| sense-to-ignition/C001 | なでる向きの課題（clean_switch, 8 seed）で、Assembly 由来の証拠（S_profile）の正答率は約0.53で、生の発火データ（R_raster 0.54）を上回らない | claude-duet | accuracy_clean=0.5312±0.02 | 提案 | — |
| sense-to-ignition/C002 | 位置 ±0.3・時刻 ±0.5 ms のずれ（jitter_switch）で、S_profile の正答率は約0.39に落ちる（R_raster は0.53） | claude-duet | accuracy_jitter=0.3854±0.03 | 提案 | — |
