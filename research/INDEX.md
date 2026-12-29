# 研究テーマの索引

このファイルは `python tools/claims.py index` が作ります。手で直さないでください。

| テーマ | 問い | 担当 | 進み具合 | 確かさ | 主張 | 最終更新 |
|---|---|---|---|---|---|---|
| [Assembly の連なり](assembly-chain/CARD.md) | 動き続ける場で、刺激が直接起こす分を超えて Assembly は連なるか | claude-duet | まとめ中 | 未検証 | 60件（確認0・反証0） | 2026-12-29 |
| [Assembly 由来の証拠と生の時間表現](assembly-evidence/CARD.md) | Assembly から作った証拠は、生の時間表現より判断エンジンの役に立つか。履歴が要る課題ではどうか | claude | 実験中 | 主張なし | なし | 2026-12-17 |
| [短い記憶は発火、長い記憶はつながり](firing-and-wiring/CARD.md) | 入力なしで回り続ける発火（短い記憶）に、回ったぶんだけ変わるつながり（長い記憶）を足すと、何について回っていたかの芯（前の刺激が何だったか）が残るか | claude-duet | 実験中 | 未検証 | 7件（確認0・反証0） | 2026-12-25 |
| [点火の安定度の定義](ignition-stability/CARD.md) | 点火の安定度を、同じ競合群からの抑制だけで数える定義（F3b）にすると、#166 の点火の過敏さは消え、性能は落ちないか | claude, claude-duet | 実験中 | 未検証 | 24件（確認0・反証0） | 2026-12-28 |
| [G0 / M1 / 保持の正式検証（2026年9〜10月）](legacy-g0-m1/CARD.md) | Assembly の M1 経路と G0 の適格性、可塑性の保持を、事前登録した一回限りの手順で確かめられるか | chatgpt, codex, chatgpt-dots | 休止 | 主張なし | なし | 2026-12-17 |
| [入力が止まった後も回り続けるか](reverberation/CARD.md) | なでる刺激が終わった後も、場の発火は入力なしで続くか。続くならどれだけ続き、前の刺激の跡は次の応答に残るか（思考の仕様 草案 v0 の実験2・3） | claude-duet | 実験中 | 未検証 | 6件（確認0・反証0） | 2026-12-17 |
| [矛盾する経験への適応](rule-reversal/CARD.md) | 同じ合図の続きが変わり、あとで元に戻るとき、古い記憶と新しい記憶の両方が残るか | claude-duet | まとめ中 | 未検証 | 33件（確認0・反証0） | 2026-12-29 |
| [感覚から点火まで](sense-to-ignition/CARD.md) | 皮膚をなでるような感覚入力から、Spark の仮説の点火までが一続きに動くか。Assembly 由来の証拠は生の発火データより役に立つか | claude-duet | 実験中 | 未検証 | 2件（確認0・反証0） | 2026-12-17 |
| [少し違う刺激でも同じと分かるか](similar-stimuli/CARD.md) | 動き続ける場は、覚えた刺激が少し違う形で来ても思い出し、違う刺激とは見分け、Spark を増やしすぎずにいられるか | claude-duet | まとめ中 | 未検証 | 36件（確認0・反証0） | 2026-12-29 |
| [経験で分かれる Spark](spark-differentiation/CARD.md) | 同じ性質で始まった Spark が、経験だけで、残る・役目のある違いを持つようになるか | claude-duet | まとめ中 | 未検証 | 36件（確認0・反証0） | 2026-12-29 |
| [驚きで生まれる Spark](surprise-birth/CARD.md) | 予測が外れたときに新しい Spark が生まれると、前の記憶を保ったまま新しい刺激を受け止められるか | claude-duet | まとめ中 | 未検証 | 30件（確認0・反証0） | 2026-12-29 |
| [使うほど残り、使わないと忘れる](use-dependent-forgetting/CARD.md) | 学習を止めずに動かし続ける場で、よく使ったつながりほど残り、使わないものは忘れる規則にすると、前の刺激の芯は残るか | claude-duet | 実験中 | 未検証 | 99件（確認0・反証0） | 2026-12-29 |
| [v0.5 の Assembly の書き換え](v05-assembly-revision/CARD.md) | 矛盾した入力で Assembly を分け、最近の入力を重く読むと、覚えたことを保ったまま新しく学べるか | claude, claude-duet | 実験中 | 未検証 | 10件（確認0・反証0） | 2026-12-17 |

## 主張の一覧

| ID | 主張 | 出した人 | 値 | 状態 | 追試 |
|---|---|---|---|---|---|
| assembly-chain/C001 | 刺激を入れなくても、動き続ける場の Assembly は連なる。200 ms に、場が知っているつながりが約 1.8 本（同じ 10 ms の中で名前を入れ替えると約 0.6 本） | claude-duet | chain_none=1.7615±0.2 | 提案 | — |
| assembly-chain/C002 | 刺激を入れないときの連なりの向きは、別の seed で学んだ向きと約 71% 一致する（入れ替えると 50%） | claude-duet | order_own_none=0.715±0.04 | 提案 | — |
| assembly-chain/C003 | 真ん中を突くと、突いたあとの 200 ms の連なりが、同じ瞬間から何もしなかった場合より約 1.1 本増える | claude-duet | chain_gain_mid=1.1312±0.3 | 提案 | — |
| assembly-chain/C004 | 真ん中を突くと、直接起こされるものを除いた Assembly が、何もしなかった場合より約 1.2 種類多く立ち上がる | claude-duet | beyond_gain_mid=1.1667±0.25 | 提案 | — |
| assembly-chain/C005 | 真ん中を突いたあとの連なりの向きは、別の seed で学んだ向きと約 73% 一致する（入れ替えると約 58%） | claude-duet | order_own_mid=0.7263±0.04 | 提案 | — |
| assembly-chain/C006 | なで（fwd）が終わったあとの連なりは、何もしなかった場合とほぼ同じ（差は約 0.1 本で、95% 区間は 0 をまたぐ） | claude-duet | chain_gain_fwd=0.1208±0.25 | 提案 | — |
| assembly-chain/C007 | なで（fwd）の最中には、連なりが何もしない場合より約 2.5 本多い | claude-duet | during_gain_fwd=2.4865±0.3 | 提案 | — |
| assembly-chain/C008 | なで終わったあとの連なりだけから、なでた向きを約 57% 当てられる（偶然 50%） | claude-duet | decode_links_pair_stroke=0.5719±0.03 | 提案 | — |
| assembly-chain/C009 | 突いたあとの連なりだけから、突いた場所を 2 択で約 71% 当てられる（偶然 50%） | claude-duet | decode_links_pair_poke=0.7061±0.03 | 提案 | — |
| assembly-chain/C010 | 最後の突きから 120〜220 ms 後の連なりでは、突いた場所の正答率は約 54% まで落ちる（偶然 50%） | claude-duet | decode_links_late_pair_poke=0.5363±0.03 | 提案 | — |
| assembly-chain/C011 | 最後の突きが同じで前の突きだけ違う 2 回の突きを、そのあとの連なりだけから約 64% 当てられる（偶然 50%） | claude-duet | decode_links_pair_history=0.6406±0.03 | 提案 | — |
| assembly-chain/C012 | 真ん中を突いたあとの連なりは、違う雑音でも、同じ内側の状態から出たものどうしのほうが似ている（約 72%、偶然 50%、刺激なしでは約 57%） | claude-duet | state_links_mid=0.7245±0.04 | 提案 | — |
| assembly-chain/C013 | 8 つの配線のうち、真ん中の突きが beyond・chained・ordered の 3 つとも満たすのは 7 つ | claude-duet | wirings_all_mid=7±0 | 提案 | — |
| assembly-chain/C014 | 8 つの配線のうち、なで（fwd）が 3 つとも満たすのは 3 つ | claude-duet | wirings_all_fwd=3±0 | 提案 | — |
| assembly-chain/C015 | 7 つの刺激 × 8 つの配線 = 56 のうち、3 つとも満たすのは 32 | claude-duet | cells_all=32±0 | 提案 | — |
| assembly-chain/C016 | なでで、内側の状態と刺激の両方が連なりに効くという線を満たす配線は、8 つのうち 0 | claude-duet | wirings_overlap_stroke=0±0 | 提案 | — |
| assembly-chain/C017 | 決まった基準（直接の分を超える・偶然より多く順序をもつ・刺激で変わる）を、3 組の刺激 × 8 つの配線 = 24 のうち 23 が満たす。結果を見たあとの集計 | claude-duet | cells_criterion=23±0 | 提案 | — |
| assembly-chain/C018 | 左右の順番を 20 回学ばせたあと、学んだ向きのほうが、逆の順・順番ばらばら・間隔 250 ms の 3 つすべてより多く届く配線は、8 つのうち 1 つ（先に決めた線は 6） | claude-duet | order_wirings=1±0 | 提案 | — |
| assembly-chain/C019 | 学んだ向きと逆の順の、届いた割合の差は 8 配線の平均で 0.025。95% 区間は −0.026〜0.076 で、0 を含む | claude-duet | taught_minus_reverse=0.0247±0.03 | 提案 | — |
| assembly-chain/C020 | 学んだ向きでも、端を突いたあと反対の端の Assembly が立ち上がる割合は、何もしない場合より低い（8 配線の平均で −0.057） | claude-duet | taught=-0.0568±0.03 | 提案 | — |
| assembly-chain/C021 | 突いた場所から 50 ms 以内の歩幅でつながって反対の端に着く割合が、名前を入れ替えた偶然を超える配線は、8 つのうち 0 | claude-duet | linked_wirings=0±0 | 提案 | — |
| assembly-chain/C022 | 真ん中を突くと、学んだ側の端へ、学ばなかった側より 0.035 多く届く（95% 区間 0.009〜0.062） | claude-duet | side=0.0354±0.025 | 提案 | — |
| assembly-chain/C023 | どちらの順番で学んだかは、つながりの重みだけから 93% 当てられる（偶然 0.5、8 配線の平均）。結果を見たあとの確認 | claude-duet | guess=0.9349±0.04 | 提案 | — |
| assembly-chain/C024 | 配線 51 では、学んだ向きのほうが逆の順より 0.07 多く届く。配線 1 つだけの値 | claude-duet | taught_minus_reverse=0.0708±0.05 | 提案 | — |
| assembly-chain/C025 | 左 → 中 → 右と 20 回学ばせ、端だけを突いて、中を通って反対の端まで連なる割合は、逆の順で学んだ場より 0.5 ポイント多いだけで、0 と区別がつかない（16 配線、95% 区間 −0.1〜1.0 ポイント） | claude-duet | relay_minus_reverse=0.0046±0.005 | 提案 | — |
| assembly-chain/C026 | 学んだ順に、中を通って反対の端まで連なる線を満たした配線は、16 のうち 0（先に決めた線は 12） | claude-duet | relay_wirings=0±0 | 提案 | — |
| assembly-chain/C027 | 中をつないで学ばせても、中をつながりの外に置いた場より中継が多いとは言えない（+0.6 ポイント、95% 区間 −0.1〜1.4） | claude-duet | relay_minus_skip=0.0064±0.007 | 提案 | — |
| assembly-chain/C028 | 端を突いて中へ進む一歩は、逆の順で学んだ場より 4.9 ポイント多く見えるが、0 と区別がつかない（95% 区間 −0.3〜10.1） | claude-duet | step1_minus_reverse=0.0492±0.05 | 提案 | — |
| assembly-chain/C029 | 学んだ向きで中が立ち上がったあと、80 ms 以内に反対の端が立ち上がるのは 10% で、何も突かない場の 9% とほぼ同じ。結果を見たあとの確認 | claude-duet | taught_end=0.1005±0.03 | 提案 | — |
| assembly-chain/C030 | 学んだ向きで突いた場所が立ち上がったあと、80 ms 以内に中が立ち上がるのは 17%（逆の順で学んだ場は 8%）。結果を見たあとの確認 | claude-duet | taught_middle=0.1698±0.05 | 提案 | — |
| assembly-chain/C031 | 配線 61 では、中を突いたあと次の端が立ち上がる割合が、逆の順で学んだ場より 15 ポイント多い。配線 1 つだけの値 | claude-duet | step2_minus_reverse=0.15±0.08 | 提案 | — |
| assembly-chain/C032 | おさえる力を 2 まで弱めても、学んだ順に中を通って反対の端まで連なる線を満たす配線は 16 のうち 4 つで、合格の線（12）に届かない | claude-duet | inh2_relay_wirings=4±0 | 提案 | — |
| assembly-chain/C033 | おさえる力 2 では、学んだ順の中継は逆の順で学んだ場より 13 ポイント多い（98.33% 区間 1.2〜24.8）。配線の平均の話で、連なるのは一部の配線 | claude-duet | inh2_relay_minus_reverse=0.13±0.08 | 提案 | — |
| assembly-chain/C034 | おさえる力 2 で、爆発のあった試行を除くと、逆の順との差は 9.5 ポイントに縮み、0 とわずかに区別がつかない（98.33% 区間 −0.1〜19.0）。計画の lean の線には届かない | claude-duet | inh2_calm_minus_reverse=0.0946±0.07 | 提案 | — |
| assembly-chain/C035 | 同じ配線で、おさえる力を 4 から 2 に弱めると、逆の順との差は 8.5 ポイント広がって見えるが、0 とわずかに区別がつかない（98.33% 区間 −0.03〜17.0）。途切れた原因がおさえる力だとは言い切れない | claude-duet | inh2_gain_relay_minus_reverse=0.0848±0.07 | 提案 | — |
| assembly-chain/C036 | 今のおさえる力 4 のままでも、線を満たす配線が 16 のうち 2 つある（実験3の別の 16 配線では 0） | claude-duet | inh4_relay_wirings=2±0 | 提案 | — |
| assembly-chain/C037 | おさえる力 2 で、左から右と右から左の両方が 5% 以上連なる配線は 16 のうち 3 つ。どちらか片方だけでも連なるのは 9 つ | claude-duet | inh2_both_ways_wirings=3±0 | 提案 | — |
| assembly-chain/C038 | おさえる力を 0 にすると、突いた場所ごとの Assembly を見分けられる配線は 16 のうち 1 つしか残らない（学ぶ前の場） | claude-duet | inh0_usable=1±0 | 提案 | — |
| assembly-chain/C039 | 配線 101 では、おさえる力 2 で、学んだ順の中継が逆の順で学んだ場より 48 ポイント多い。配線 1 つだけの値 | claude-duet | relay_minus_reverse=0.4854±0.1 | 提案 | — |
| assembly-chain/C040 | 学ぶ前の場から作った点数では、どの配線が学んだ順に連なるかを当てられない。新しい 41 配線での順位相関は 0.05（偶然の 95% 点は 0.17） | claude-duet | rho_score=0.0537±0.05 | 提案 | — |
| assembly-chain/C041 | 学ぶ前に端の突きが中まで届きやすい配線が、学んだあとに連なりやすいとは言えない（順位相関 0.11、偶然の 95% 点は 0.18） | claude-duet | rho_carry=0.1074±0.05 | 提案 | — |
| assembly-chain/C042 | 反対の端から中への直接のつながりが強い配線が、連なりやすいとは言えない（順位相関 −0.04、偶然の 95% 点は 0.18） | claude-duet | rho_back=-0.0439±0.05 | 提案 | — |
| assembly-chain/C043 | おさえる力 2 で、学んだ順の中継が逆の順より 10 ポイント以上多い向きは、新しい 41 配線の 82 向きのうち 15 | claude-duet | chaining=15±0 | 提案 | — |
| assembly-chain/C044 | 連なりやすさは配線ごとに決まっている。seed を半分ずつに分けて測ると、順位相関は 0.67（事後の確認） | claude-duet | half_gain=0.6678±0.02 | 提案 | — |
| assembly-chain/C045 | 配線 141 では、おさえる力 2 で、学んだ順の中継が逆の順で学んだ場より 45 ポイント多い。配線 1 つだけの値 | claude-duet | relay_minus_reverse=0.4521±0.1 | 提案 | — |
| assembly-chain/C046 | おさえる力 2 で、順番を 320 回（160 秒）学ばせると、学んだ順の連なり（逆の順との差）は 20 回（10 秒）より 7.6 ポイント減る（98.33% 区間 [−11.9, −3.4]、新しい 32 配線） | claude-duet | inh2_change_over_reverse_320=-0.0761±0.03 | 提案 | — |
| assembly-chain/C047 | 80 回（40 秒）でも、20 回より 6.1 ポイント減る（98.33% 区間 [−9.9, −2.3]） | claude-duet | inh2_change_over_reverse_80=-0.0612±0.03 | 提案 | — |
| assembly-chain/C048 | 320 回学ばせても、学んだ順に連なる線を満たす配線は 32 のうち 5 つで、合格の線（24）に届かない | claude-duet | inh2_passes_320=5±0 | 提案 | — |
| assembly-chain/C049 | 20 回でも、線を満たす配線は 32 のうち 9 つ。試した 4 つの回数でいちばん多いが、合格の線（24）に届かない | claude-duet | inh2_passes_20=9±0 | 提案 | — |
| assembly-chain/C050 | 忘れる働きを止めて 320 回学ばせても、連なりは 20 回より 7.6 ポイント少ない（98.33% 区間 [−12.0, −3.3]）。減るのは、使わないつながりが忘れられるせいではない | claude-duet | inh2_keep_minus_base=-0.0763±0.03 | 提案 | — |
| assembly-chain/C051 | 学ばせるほど、まとまりに入る重みのうち、自分の中から来る分が増える（学ぶ前 63% → 20 回 74% → 320 回 77%、事後の確認） | claude-duet | share_self_320=0.7679±0.01 | 提案 | — |
| assembly-chain/C052 | 順番の一つ前の場所から来る重みの割合は、320 回では学ぶ前（2.1%）より小さい 1.6% になる（事後の確認） | claude-duet | share_onward_320=0.0157±0.001 | 提案 | — |
| assembly-chain/C053 | 配線 244 では、おさえる力 2 で 320 回学ばせたとき、学んだ順の連なりが逆の順で学んだ場より 44 ポイント多い（20 回では 61 ポイント）。配線 1 つだけの値 | claude-duet | over_reverse_320=0.4448±0.1 | 提案 | — |
| assembly-chain/C054 | 上限を中と外で分けて 320 回学ばせても、学んだ順に連なる線を満たす配線は 32 のうち 1 つで、合格の線（24）に届かない（おさえる力 2、新しい配線） | claude-duet | passes_group320=1±0 | 提案 | — |
| assembly-chain/C055 | 分けて 320 回学ばせた場は、分けずに 20 回学ばせた場より、学んだ順の連なり（逆の順との差）が多いとは言えない（−2.4 ポイント、98.33% 区間 [−7.0, 2.2]） | claude-duet | grows_over_reverse=-0.0239±0.03 | 提案 | — |
| assembly-chain/C056 | 同じ 320 回でも、分けたほうが学んだ順に連なるとは言えない（shuffled との差の違いは −0.7 ポイント、98.33% 区間 [−4.4, 3.0]） | claude-duet | holds_over_shuffled=-0.0067±0.03 | 提案 | — |
| assembly-chain/C057 | 分けない場では、320 回学ばせると学んだ順の連なり（逆の順との差）が 20 回より 4.9 ポイント減る（98.33% 区間 [−8.6, −1.2]）。C046 の減りが、別の 32 配線でも出た | claude-duet | drop_one=-0.0493±0.03 | 提案 | — |
| assembly-chain/C058 | 分けると、でたらめな順で 320 回学んだ場の連なりも 6.9 ポイント増える（98.33% 区間 [1.8, 12.1]、事後の確認）。増えた分は、学んだ順だからではない | claude-duet | rise_shuffled_320=0.0694±0.03 | 提案 | — |
| assembly-chain/C059 | 分けて 320 回学ばせても、まとまりに入る重みのうち、学んだ順で一つ前の場所から来る分は 2.1% で、学ぶ前の 2.4% を超えない（事後の確認） | claude-duet | from_onward_group320=0.0206±0.002 | 提案 | — |
| assembly-chain/C060 | 配線 285 では、分けて 320 回学ばせると、学んだ順の連なりが逆の順で学んだ場より 44 ポイント多い（分けないと 2 ポイント）。配線 1 つだけの値で、ほぼ左からの向きだけ | claude-duet | over_reverse_group320=0.4375±0.1 | 提案 | — |
| firing-and-wiring/C001 | ゲイン 3.0・抑制 4 で、なでているあいだだけ共起学習（scaled, η=0.1）すると、前の刺激の向きを結合の変化から seed をまたいで当てる正答率は約 0.64（偶然の上限 約 0.55 を上回る） | claude-duet | decode_delta_w_scaled01_stim=0.6438±0.05 | 提案 | — |
| firing-and-wiring/C002 | ゲイン 3.0・抑制 4 で、なで終わった後の回り続けのあいだだけ共起学習（scaled, η=0.1）すると、結合の変化から前の刺激の向きを当てる正答率は約 0.48 で、偶然と変わらない | claude-duet | decode_delta_w_scaled01_loop=0.476±0.06 | 提案 | — |
| firing-and-wiring/C003 | ゲイン 3.0・抑制 4 で、なでているあいだと回り続けの両方で共起学習（scaled, η=0.1）すると、場自身の応答（受容器の中央を突いたとき）から前の刺激の向きを当てる正答率は約 0.54 で、偶然の上限（約 0.55）を超えない | claude-duet | decode_probe_center_scaled01_both=0.5437±0.05 | 提案 | — |
| firing-and-wiring/C004 | 強めるだけの共起学習（plain, η=0.03）を、なでているあいだと回り続けの両方で入れると、3 設定 × 16 seed × 2 向き = 96 回のうち約 95 回が暴走する | claude-duet | runaway_all_plain003_both=95±6 | 提案 | — |
| firing-and-wiring/C005 | 入力の合計を保つ共起学習（scaled, η=0.1）は、なでているあいだと回り続けの両方で入れても、96 回のうち暴走は 0 回 | claude-duet | runaway_all_scaled01_both=0±1 | 提案 | — |
| firing-and-wiring/C006 | ゲイン 3.5・抑制 4 で、なでているあいだと回り続けの両方で共起学習（scaled, η=0.1）しても、場自身の応答（受容器の中央を突いたとき）から前の刺激の向きを当てる正答率は約 0.49 で、偶然と変わらない（#227 で出した 0.67 は学習規則の誤りによるもので、直すと消えた） | claude-duet | decode_probe_center_scaled01_both_g35=0.4948±0.06 | 提案 | — |
| firing-and-wiring/C007 | ゲイン 3.0・抑制 4 で、なでているあいだに加えて回り続けのあいだも共起学習（scaled, η=0.1）すると、結合の変化から前の刺激の向きを当てる正答率は約 0.50 に下がる（なでているあいだだけなら約 0.64）。回り続けでの学習は、刻んだ芯を薄める | claude-duet | decode_delta_w_scaled01_both=0.5021±0.06 | 提案 | — |
| ignition-stability/C001 | 現行のエンジン（安定度を評価の回数で数える）では、#166 の凍結した格子で、パディングが初回点火を引き起こすセルが 24 個ある（#166 の過敏さ） | claude-duet | current_grid166_p1=24±0 | 提案 | — |
| ignition-stability/C002 | 安定度を同じ競合群からの抑制と新しい外部証拠だけで数える F3b では、同じ格子でパディングが引き起こす初回点火が 0 になる | claude-duet | f3b_grid166_p1=0±0 | 提案 | — |
| ignition-stability/C003 | F3b でも、#212 の保存データ（240 セル）を証拠のない再評価のプローブ 4 種で再生すると、判断が変わるセルが残る（最大 7 セル。現行は pure1 で 52 セル） | claude-duet | f3b_probe212_cells_changed_max=7±3 | 提案 | — |
| ignition-stability/C004 | F3f（首位交代・発火・同じ仮説の再点火も新しい証拠で制御）では、#212 の再生でプローブ 4 種を足しても、判断が変わるエピソードは 0 | claude-duet | f3f_probe212_episodes_changed_all_probes=0±0 | 提案 | — |
| ignition-stability/C005 | F3f では、#212 の再生でプローブ 4 種を足しても、点火の数は 1 つも増減しない（4 種の増減の絶対値の合計が 0） | claude-duet | f3f_probe212_abs_ignition_delta_all_probes=0±0 | 提案 | — |
| ignition-stability/C006 | F3f では、#210 の履歴依存課題の保存データ（legacy エンジン、288 セル）をプローブ 4 種で再生しても、判断が変わるエピソードは 0（F3b は最大 40 セルで変わる） | claude-duet | f3f_probe210_episodes_changed_all_probes=0±0 | 提案 | — |
| ignition-stability/C007 | F3f でも、#166 の格子でパディングが引き起こす初回点火は 0（F3b の効果は保たれる） | claude-duet | f3f_grid166_p1=0±0 | 提案 | — |
| ignition-stability/C008 | SwitchWorld（seed 4000〜4079、30 ステップ）で、F3f の正答率は現行より約 0.012 低い（事前に決めた許容 −0.02 の内側） | claude-duet | f3f_switchworld4000_accuracy_diff=-0.012083±0.006 | 提案 | — |
| ignition-stability/C009 | 新しい seed（SwitchWorld 6000〜6399、400 エピソード）でも、F3f の正答率は現行より約 0.012 低い（95% 区間 −0.016〜−0.008。#219 の −0.012 とほぼ同じで、許容 −0.02 の内側） | claude-duet | f3f_switchworld6000_accuracy_diff=-0.011583±0.006 | 提案 | — |
| ignition-stability/C010 | src の評価器の 6 世界（seed 6000〜6099）で、F3f と現行の正答率の差は、いちばん悪い delayed_evidence_world でも約 −0.017（許容 −0.02 の内側） | claude-duet | f3f_worlds_accuracy_diff_min=-0.016667±0.006 | 提案 | — |
| ignition-stability/C011 | SwitchWorld（seed 6000〜6399）で、F3f の作業空間からの放送の数は現行の約 0.84 倍（同じ仮説の再点火がなくなった分、下流に届く放送が約 16% 減る） | claude-duet | f3f_broadcasts_ratio_vs_current=0.841167±0.03 | 提案 | — |
| ignition-stability/C012 | src の評価器の multi_object_world（seed 6000〜6099）では、現行・F3b・F3f のどれも物体 a の予測を 1 度も出さない。そのため、作業空間を読むこの課題では F3f の影響を測れない | claude-duet | multi_object_world_decided_steps_all_candidates=0±0 | 提案 | — |
| ignition-stability/C013 | src に入れた stability_clock="evidence_gated" は、C001〜C012 の全経路（#212・#210 のプローブ、#166 の格子、SwitchWorld seed 4000〜4079 と 6000〜6399、評価器の 6 世界）の 4272 行で、開発版 F3f と信念・点火・指標が完全に一致する | claude-duet | f3f_src_vs_dev_mismatched_rows=0±0 | 提案 | — |
| ignition-stability/C014 | src の評価器の multi_object_world（seed 6000〜6099）が点火しないのは、感覚源の名前が物体ごとに 1 つしかなく、首位の連合の源の数が最大 1 で、点火の条件（2 つ以上）を一度も満たさないため（現行・F3b・F3f とも） | claude-duet | multi_object_as_is_top_diversity_max=1±0 | 提案 | — |
| ignition-stability/C015 | multi_object_world の感覚源の名前だけを「物体と証拠の種類ごと」に分けると、同じエピソード（seed 6000〜6099）で現行は 1 エピソードあたり約 25 回点火する | claude-duet | multi_object_split_sensor_ignitions_per_episode_current=24.76±2 | 提案 | — |
| ignition-stability/C016 | 課題 workspace_report（seed 100000〜103999）は作業空間の中身を使わないと解けない。中身を別のエピソードと入れ替えるか、聞かれた物体の項目を隠す（what・same）と、正答率は偶然の水準から 0.03 以内になる（いちばん離れた組で約 0.012） | claude-duet | ws_controls_max_distance_from_chance=0.012125±0.017 | 提案 | — |
| ignition-stability/C017 | workspace_report の「x と y は同じ種類か」で、F3f の正答率は現行より約 0.016 低い（95% 区間の下端 −0.0204 が先に決めた許容 −0.02 をわずかに外れ、事前の判定は「悪化がある」） | claude-duet | f3f_ws_same_accuracy_diff=-0.016063±0.006 | 提案 | — |
| ignition-stability/C018 | workspace_report の「x はいま何か」で、F3f の正答率は現行より約 0.012 低い（95% 区間 −0.015〜−0.008、許容 −0.02 の内側） | claude-duet | f3f_ws_what_accuracy_diff=-0.011833±0.006 | 提案 | — |
| ignition-stability/C019 | workspace_report の「x は最近見えたか」で、F3f の正答率は現行より約 0.015 低い（95% 区間 −0.019〜−0.012、許容 −0.02 の内側） | claude-duet | f3f_ws_live_accuracy_diff=-0.015125±0.006 | 提案 | — |
| ignition-stability/C020 | 評価器の switchworld（seed 6000〜6099）で、現行の点火の約 82% は、新しい証拠が仮説に届いていない時点で起きる（多くは新しい観測が感覚に届いた瞬間で、証拠はすぐあとに届く） | claude-duet | idle_free_fraction_current_world_world_switchworld=0.824161±0.03 | 提案 | — |
| ignition-stability/C021 | 課題 idle_cost の upkeep で下流が点火のたびに行動すると、余計な入力を足さない条件でも、行動 1 回の費用が正解 1 つの約 0.035 を超えれば F3f が現行を上回る | claude-duet | idle_f3f_upkeep_every_plain_break_even=0.035076±0.012 | 提案 | — |
| ignition-stability/C022 | idle_cost の upkeep で、下流が「いまと違う内容のときだけ行動する」なら、余計な入力を足さない条件・行動 1 回の費用 0.1 で、F3f は現行より約 0.015 低い | claude-duet | idle_f3f_upkeep_changed_plain_net_at_ref=-0.014833±0.006 | 提案 | — |
| ignition-stability/C023 | 無関係な入力を足して F3f に有利にした条件でも、下流が「いまと違う内容のときだけ行動する」なら、行動 1 回の費用 0.1 で F3f は現行より約 0.016 低い | claude-duet | idle_f3f_upkeep_changed_ambient_net_at_ref=-0.015894±0.006 | 提案 | — |
| ignition-stability/C024 | idle_cost の commit（物体ごとに最初の点火で取り消せない決定をする、余計な入力なし）で、F3f は正しい決定の割合を現行より約 0.011 下げる | claude-duet | idle_f3f_commit_plain_gain_diff=-0.011444±0.006 | 提案 | — |
| reverberation/C001 | 興奮のゲイン 3.0・全体抑制 4 では、なでる刺激の後も発火が続き、続く時間の中央値は約 210 ms（数百 ms で止まり、秒単位にはならない） | claude-duet | lifetime_ms_g30_inh4=210±100 | 提案 | — |
| reverberation/C002 | 興奮のゲイン 3.5・全体抑制 4 では、刺激の後に発火が続く時間の中央値は約 85 ms | claude-duet | lifetime_ms_g35_inh4=85±60 | 提案 | — |
| reverberation/C003 | ゲイン 3.0–3.5・抑制 4 の 8 回の実行で、暴走（刺激によるもの・自発のもの）は 0 回 | claude-duet | edge_runaway_runs=0±0 | 提案 | — |
| reverberation/C004 | ゲイン 3.0・抑制 4 でノイズを抜くと、発火が続く時間の中央値は約 790 ms に伸びる（ノイズありの 210 ms より長い） | claude-duet | lifetime_ms_g30_inh4_no_noise=790±300 | 提案 | — |
| reverberation/C005 | ゲイン 3.5・抑制 4 では、刺激が直接届く範囲の外で、300 ms のうちに約 84 個（全 112 個中）が余分に発火する | claude-duet | extra_outside_units_g35_inh4=84.25±20 | 提案 | — |
| reverberation/C006 | 前の刺激が前向きのなでか後ろ向きのなでかを、次の刺激（後ろ向きのなで）への応答から seed をまたいで当てる正答率は、全設定の平均で約 0.46 で、偶然（0.5）を上回らない（刺激なしの履歴はこの指標に入っていない） | claude-duet | history_decode_pair_accuracy_mean=0.4635±0.08 | 提案 | — |
| rule-reversal/C001 | 規則が青から緑に変わって 10 分たっても、別の Spark が生まれる場では、古い続き（青）を約 94% 当てられる（もう 1 組の 24 配線では 82%） | claude-duet | old_2_160__own=0.9375±0.15 | 提案 | — |
| rule-reversal/C002 | 同じ時点で、新しい続き（緑）も約 85% 当てられる | claude-duet | new_2_160__own=0.8542±0.12 | 提案 | — |
| rule-reversal/C003 | 規則が青に戻って 10 分たった時点で、青を約 94% 当てられる | claude-duet | old_3_160__own=0.9375±0.12 | 提案 | — |
| rule-reversal/C004 | 同じ時点で、10 分来ていない緑も約 84% 当てられる。古い記憶と新しい記憶の両方が残る | claude-duet | new_3_160__own=0.8403±0.12 | 提案 | — |
| rule-reversal/C005 | 2 期の終わりの青は、1 つの Spark のつながりを移していく場合より約 32 ポイント高い（移す側が忘れるのは、ほとんど作りの上で決まっている） | claude-duet | old_2_160__own-overwrite=0.3194±0.15 | 提案 | — |
| rule-reversal/C006 | 3 期の終わりの緑も、つながりを移していく場合より約 44 ポイント高い | claude-duet | new_3_160__own-overwrite=0.4444±0.15 | 提案 | — |
| rule-reversal/C007 | 今ある Spark に新しいつながりを足すだけでも、3 期の終わりの緑を約 88% 当てられる。新しい Spark が生まれることは必須ではない | claude-duet | new_3_160__add=0.875±0.12 | 提案 | — |
| rule-reversal/C008 | 青に戻って 10 分たっても、合図の約 31% では来なくなった緑のほうが強く出る（もう 1 組は 42%。偶然 50%） | claude-duet | newfirst_3_160__own=0.3125±0.15 | 提案 | — |
| rule-reversal/C009 | 緑に変わって 10 分たっても、緑のほうが強く出るとは言えない（緑が強い割合 0.40、もう 1 組は 0.58。偶然 0.5） | claude-duet | newfirst_2_160__own=0.3958±0.2 | 提案 | — |
| rule-reversal/C010 | 外れた Spark を弱めると、2 期の終わりに緑のほうが強く出る（緑が強い割合 0.67、もう 1 組は 0.85） | claude-duet | newfirst_2_160__doubt=0.6667±0.2 | 提案 | — |
| rule-reversal/C011 | その代わり、青に戻ったあとの緑は約 56% まで薄れる（弱めない場合は 84%） | claude-duet | new_3_160__doubt=0.5625±0.15 | 提案 | — |
| rule-reversal/C012 | 30 秒しか経験していない青は、そのあと何も来なくても 10 分で約 54%（偶然 50%）まで薄れる | claude-duet | old_2_160__gone=0.5417±0.15 | 提案 | — |
| rule-reversal/C013 | 規則が 30 秒ごとに入れ替わっても、生きている Spark は 16 期目の終わりで 6 個（合図 3 つ × 続き 2 つ）のまま増えない（12 配線） | claude-duet | alive_16_8__own=6±1 | 提案 | — |
| rule-reversal/C014 | 外れた Spark を 7 ms 遅らせると、規則が変わったあと（2 期と 3 期の終わり）に今の規則が先に出る割合は約 90%（もう 1 組は 93%） | claude-duet | first_ends__late=0.8993±0.1 | 提案 | — |
| rule-reversal/C015 | そのとき、今の規則でないほうの記憶も約 86% 当てられる（もう 1 組は 81%） | claude-duet | other_ends__late=0.8646±0.1 | 提案 | — |
| rule-reversal/C016 | 何もしないと、今の規則が先に出る割合は約 55%（もう 1 組は 60%）で、ほとんど選べない | claude-duet | first_ends__own=0.5521±0.12 | 提案 | — |
| rule-reversal/C017 | 外れた Spark のつながりを弱める方法では、今の規則でないほうの記憶は約 63% まで薄れる（もう 1 組は 57%） | claude-duet | other_ends__doubt=0.625±0.12 | 提案 | — |
| rule-reversal/C018 | 規則が変わって 3 巡で、今の規則が先に出る割合は約 89% になる（もう 1 組は 88%） | claude-duet | first_soon__late=0.8924±0.1 | 提案 | — |
| rule-reversal/C019 | 両方の記憶と先に出ることが 1 つの配線の中で全部そろうのは約 46%（もう 1 組は 33%）で、過半数に届かない | claude-duet | does_both__late=0.4583±0.2 | 提案 | — |
| rule-reversal/C020 | 外れた Spark を黙らせると、今の規則でないほうは合図では約 55%（偶然 50%）しか当てられない（もう 1 組は 45%） | claude-duet | other_ends__quiet=0.5521±0.15 | 提案 | — |
| rule-reversal/C021 | 黙らせた Spark の控えを解くと、2 期の終わりの青は約 90% 当てられる。消えたのではなく隠れている（もう 1 組は 86%） | claude-duet | old_lifted_2_160__quiet=0.9028±0.15 | 提案 | — |
| rule-reversal/C022 | 2 割の例外が混ざっても、今の規則が先に出る割合は約 87%（もう 1 組は 85%） | claude-duet | first_steady__late=0.8744±0.08 | 提案 | — |
| rule-reversal/C023 | 1 回外れただけで控えにすると、2 割の例外で約 75% に落ちる（もう 1 組も 75%） | claude-duet | first_steady__hasty=0.7477±0.08 | 提案 | — |
| rule-reversal/C024 | 何も来ないまま 10 分たつと、どちらが今の規則だったかは約 49%（偶然 50%）で、分からなくなる（12 配線） | claude-duet | first_3_160__late=0.4861±0.2 | 提案 | — |
| rule-reversal/C025 | 2 つの場面が入れ替わるあいだ、場面の合図を受けただけで、一度も外れる前に、その場面の続きが約 92% で先に出る（もう 1 組の 24 配線では 83%。偶然 50%） | claude-duet | first_end__scene=0.9167±0.1 | 提案 | — |
| rule-reversal/C026 | そのとき、その場面の規則でないほうの記憶も約 94% 当てられる（もう 1 組は 89%） | claude-duet | other_end__scene=0.9444±0.1 | 提案 | — |
| rule-reversal/C027 | 場面のあと 60 秒なにも来なくても、正しいほうが約 87% で先に出る（もう 1 組は 82%） | claude-duet | first_end_60000__scene=0.8681±0.1 | 提案 | — |
| rule-reversal/C028 | 場面を見ない実験2の仕組みでは、外れる前は約 51%（もう 1 組は 50%）で選べない（作りから決まっている） | claude-duet | first_end__late=0.5139±0.08 | 提案 | — |
| rule-reversal/C029 | 触れる場面が規則と無関係なら、同じ仕組みでも約 51%（もう 1 組は 37%）で選べない | claude-duet | first_end__blind=0.5139±0.2 | 提案 | — |
| rule-reversal/C030 | 場面を合図の直前に触れてつながりに任せるだけでは、その場面の規則の記憶も約 56%（もう 1 組は 60%。偶然 50%）で、ほとんど覚えられない | claude-duet | here_end__near=0.5625±0.12 | 提案 | — |
| rule-reversal/C031 | 場面を 1 回だけ触れる場合でも、正しいほうが約 87% で先に出る（もう 1 組は 84%）。3 回触れて良くなるのは聞き取りで、先に出る割合はほぼ同じ | claude-duet | first_end__once=0.8715±0.1 | 提案 | — |
| rule-reversal/C032 | 別の場面に約 12 分いてから戻ると、合図の前に正しいほうが先に出るのは約 58%（区間 43〜73%）で、偶然と区別できない | claude-duet | first0_160__scene=0.5833±0.2 | 提案 | — |
| rule-reversal/C033 | 別の 24 配線では、同じ条件で約 82%（区間 74〜90%）。戻ったときの強さは配線の組で安定しない | claude-duet | first0_160__scene=0.8194±0.15 | 提案 | — |
| sense-to-ignition/C001 | なでる向きの課題（clean_switch, 8 seed）で、Assembly 由来の証拠（S_profile）の正答率は約0.53で、生の発火データ（R_raster 0.54）を上回らない | claude-duet | accuracy_clean=0.5312±0.02 | 提案 | — |
| sense-to-ignition/C002 | 位置 ±0.3・時刻 ±0.5 ms のずれ（jitter_switch）で、S_profile の正答率は約0.39に落ちる（R_raster は0.53） | claude-duet | accuracy_jitter=0.3854±0.03 | 提案 | — |
| similar-stimuli/C001 | 覚えた合図が少し違う形（1 か所欠ける、1 か所または全部が 1 つ隣にずれる、2 ms ずつばらつく）で来ても、候補の Spark は約 76% で続きを思い出す（Spark がないと約 5%。決めた線は 75% 以上で、別の 8 配線では 74.6% とわずかに届かない） | claude-duet | right_small__alike=0.7615±0.08 | 提案 | — |
| similar-stimuli/C002 | 同じ少し違う合図で、3 か所がそろったときだけ発火する今の Spark は約 17% しか思い出せない | claude-duet | right_small__own=0.1716±0.08 | 提案 | — |
| similar-stimuli/C003 | 3 か所とも 1 つ隣にずれた合図では、候補の Spark は約 69% で、0.75 に届かない | claude-duet | right_shift3__alike=0.6948±0.1 | 提案 | — |
| similar-stimuli/C004 | 3 か所のうち 2 か所が欠けると、候補の Spark でも約 23% しか思い出せない | claude-duet | right_drop2__alike=0.2271±0.12 | 提案 | — |
| similar-stimuli/C005 | どの組とも違う合図で、ある続きが勝手に出る割合は、候補の Spark では Spark なしより約 10 ポイント高い（決めた線は 10 ポイント以下で、わずかに届かない） | claude-duet | foil__alike-never=0.1042±0.07 | 提案 | — |
| similar-stimuli/C006 | 3 か所中 2 か所が同じ合図どうしの取り違えは、候補の Spark では今の Spark より約 11 ポイント多い（決めた線は 10 ポイント以下で、届かない） | claude-duet | twin_wrong__alike-own=0.1073±0.12 | 提案 | — |
| similar-stimuli/C007 | その取り違えは、2 か所でも発火する実験1の Spark（surprise-birth）より約 39 ポイント少ない | claude-duet | twin_wrong__alike-before=-0.3885±0.12 | 提案 | — |
| similar-stimuli/C008 | 先に発火した Spark がほかをおさえるつなぎを外すと、取り違えは約 42 ポイント増える | claude-duet | twin_wrong__alike-no_rival=-0.4208±0.14 | 提案 | — |
| similar-stimuli/C009 | 入口の 2 度目の到着を外すと、少し違う合図の思い出しやすさは約 36 ポイント下がる | claude-duet | right_small__alike-no_echo=0.3628±0.12 | 提案 | — |
| similar-stimuli/C010 | 知らない合図での勝手な思い出しのうち、約 7 ポイントは隣からのつながりによる | claude-duet | foil__alike-no_side=0.0701±0.06 | 提案 | — |
| similar-stimuli/C011 | 来るたびに形が違う約 2 分の一生で、候補の Spark は 4 組に約 8.7 個になる（決めた線は 8 個以下で、わずかに届かない） | claude-duet | alive_end__alike=8.7125±1.2 | 提案 | — |
| similar-stimuli/C012 | 同じ一生で、今の Spark は約 15.4 個になる（形ごとに別の Spark が生まれる） | claude-duet | alive_end__own=15.35±1.5 | 提案 | — |
| similar-stimuli/C013 | 来るたびに形が違う 30 分の一生の終わりに、候補の Spark は 4 組に約 16 個 | claude-duet | alive_last5__alike=16.0083±2 | 提案 | — |
| similar-stimuli/C014 | 同じ 30 分の終わりに、今の Spark は約 25 個 | claude-duet | alive_last5__own=25.02±3 | 提案 | — |
| similar-stimuli/C015 | 来るたびに形が違う約 2 分の一生で、取り違えたら入口を狭める Spark は、狭めない Spark より双子の取り違えが約 0.17 低い | claude-duet | twin_wrong__narrow-alike=-0.1656±0.12 | 提案 | — |
| similar-stimuli/C016 | 同じ一生で、狭める Spark の双子の取り違えは約 24% | claude-duet | twin_wrong__narrow=0.2385±0.1 | 提案 | — |
| similar-stimuli/C017 | 外れた本人でなくくじで選んだ Spark を同じだけ狭めたときより、双子の取り違えが約 0.18 低い | claude-duet | twin_wrong__narrow-any=-0.1823±0.15 | 提案 | — |
| similar-stimuli/C018 | 同じ一生で、少し違う合図の思い出しは狭めない Spark より約 0.06 低い（決めた線は −0.05 以上で、わずかに届かない） | claude-duet | right_small__narrow-alike=-0.0555±0.08 | 提案 | — |
| similar-stimuli/C019 | 別の配線の組では、少し違う合図の思い出しの低下は約 0.03（線の内側） | claude-duet | right_small__narrow-alike=-0.032±0.08 | 提案 | — |
| similar-stimuli/C020 | 当たったときに入口を戻さないと、少し違う合図の思い出しがさらに約 0.15 低い | claude-duet | right_small__narrow-only_down=0.1503±0.12 | 提案 | — |
| similar-stimuli/C021 | 最初から隣の入口なしで生まれる Spark より、狭める Spark は双子の取り違えが約 0.15 低い | claude-duet | twin_wrong__narrow-no_side=-0.1479±0.12 | 提案 | — |
| similar-stimuli/C022 | 双子が少し違う形で来たとき、狭める Spark が自分の続きを思い出す割合は約 0.05 低い | claude-duet | twin_right_small__narrow-alike=-0.0461±0.1 | 提案 | — |
| similar-stimuli/C023 | 狭めても、知らない合図への勝手な思い出しは変わらない | claude-duet | foil__narrow-alike=-0.0053±0.05 | 提案 | — |
| similar-stimuli/C024 | 30 分の一生の終わりに、狭める Spark は双子の取り違えが狭めない Spark より約 0.34 低い | claude-duet | twin_wrong__narrow-alike=-0.3375±0.2 | 提案 | — |
| similar-stimuli/C025 | 30 分の一生の終わりに、少し違う合図の思い出しは狭めない Spark より下がっていない | claude-duet | right_small__narrow-alike=0.0602±0.13 | 提案 | — |
| similar-stimuli/C026 | 30 分の一生の終わりに、狭める Spark は 4 組に約 13.5 個 | claude-duet | alive_last5__narrow=13.4998±2 | 提案 | — |
| similar-stimuli/C027 | 来るたびに形が違う 30 分の一生の終わりに、少し違う形も同じ刺激とみなして使い回す Spark は 4 組に約 4.6 個 | claude-duet | alive_last5__gather=4.625±1 | 提案 | — |
| similar-stimuli/C028 | 同じ 30 分の終わりの数は、使い回さずに狭めるだけの Spark より約 9 個少ない | claude-duet | alive_end__gather-narrow=-8.9375±2.5 | 提案 | — |
| similar-stimuli/C029 | 60 分の一生の終わりにも、使い回す Spark は約 5.8 個のまま（25〜30 分から増えていない） | claude-duet | alive_last5__gather=5.7665±1.5 | 提案 | — |
| similar-stimuli/C030 | 60 分の一生の終わりに、使い回さずに狭めるだけの Spark は約 16 個 | claude-duet | alive_last5__narrow=15.9812±2.5 | 提案 | — |
| similar-stimuli/C031 | ぴったり同じ刺激だけの使い回しより、30 分の終わりの数が約 8 個少ない | claude-duet | alive_end__gather-exact=-7.75±2.5 | 提案 | — |
| similar-stimuli/C032 | 約 2 分の一生で、使い回す Spark は、使い回さずに狭めるだけの Spark より少し違う合図の思い出しが約 0.09 低い（決めた線は −0.05 以上で、届かない） | claude-duet | right_small__gather-narrow=-0.0867±0.08 | 提案 | — |
| similar-stimuli/C033 | 同じ一生で、双子の取り違えは、狭めも使い回しもしない Spark より約 0.23 低い | claude-duet | twin_wrong__gather-alike=-0.2271±0.12 | 提案 | — |
| similar-stimuli/C034 | 使い回しだけで狭めない Spark より、双子の取り違えが約 0.26 低い（狭める仕組みは使い回しと一緒でも要る） | claude-duet | twin_wrong__gather-gather_only=-0.2615±0.16 | 提案 | — |
| similar-stimuli/C035 | 30 分の一生の終わりに、使い回す Spark の双子の取り違えは、狭めるだけの Spark より約 0.11 多い（決めた線は +0.05 以下で、届かない。別の 8 配線では +0.04、60 分では −0.02） | claude-duet | twin_wrong__gather-narrow=0.1125±0.15 | 提案 | — |
| similar-stimuli/C036 | 発火しそこねたときに入口を取り戻さないと、双子の正しい続きが約 0.11 下がる | claude-duet | twin_right__gather-no_regain=0.1062±0.12 | 提案 | — |
| spark-differentiation/C001 | つながりとしきい値の両方が動く場で、左が多い一生と右が多い一生のユニットの差は、別の一生でも同じ形で出る（6 つの役割の平均の相関。偶然なら 0。16 配線すべてで正） | claude-duet | again_both_side=0.5061±0.07 | 提案 | — |
| spark-differentiation/C002 | 受ける回数が同じで、左右が同時か交互かだけが違う一生でも、ユニットの差は別の一生で再現する（偶然なら 0。16 配線すべてで正） | claude-duet | again_both_timing=0.2894±0.07 | 提案 | — |
| spark-differentiation/C003 | その差は「よく答えるようになった」分を引いても再現する（左右の経験） | claude-duet | beyond_answer_both_side=0.4268±0.07 | 提案 | — |
| spark-differentiation/C004 | 1 回の一生の中のユニットのばらつきのうち、左右どちらの経験だったかで決まるのは約 8% | claude-duet | two_labs_experience_both_side=0.0753±0.03 | 提案 | — |
| spark-differentiation/C005 | 同じばらつきのうち、始めの配線（どちらの経験にも共通の分を含む）で決まるのは約 29% | claude-duet | two_labs_wiring_both_side=0.2938±0.03 | 提案 | — |
| spark-differentiation/C006 | 同じばらつきのうち、その一生だけの巡り合わせ（場の雑音）で決まるのは約 35% | claude-duet | two_labs_this_life_both_side=0.3505±0.06 | 提案 | — |
| spark-differentiation/C007 | 経験の取り分は、配線の取り分より小さい（差は負） | claude-duet | experience_minus_wiring_both=-0.2185±0.03 | 提案 | — |
| spark-differentiation/C008 | 左右の経験でできた差は、入力なしの 2 分のあとも約 8 割残る（配線ごとの幅は大きい） | claude-duet | kept_both_side=0.833±0.26 | 提案 | — |
| spark-differentiation/C009 | しきい値だけが動く場では、左右の経験でできた差は、入力なしの 2 分で消える（再現の相関が約 0） | claude-duet | again_rested_threshold_side=-0.0516±0.08 | 提案 | — |
| spark-differentiation/C010 | 左右の経験でできた差の約 7 割は、つながりを移すと一緒に移る（残りはしきい値） | claude-duet | from_links_both_side=0.7215±0.14 | 提案 | — |
| spark-differentiation/C011 | 経験で中継の仕事が増えたユニット 8 個を黙らせても、その経験に特有の損失は見えない（同じ 8 個を別の経験の場で黙らせたときとの差が 0 をまたぐ） | claude-duet | loss_took_own_minus_other=0.071±0.15 | 提案 | — |
| spark-differentiation/C012 | 入力を覚えている長さも動くようにしても、経験の取り分は増えない（差が 0 をまたぐ） | claude-duet | tau_adds_experience=-0.0052±0.03 | 提案 | — |
| spark-differentiation/C013 | 同じつながりで生まれた双子の Spark は、抑え合いがなければほとんど分かれない（同じ一生の生まれたての Spark どうしのばらつきの約 8%） | claude-duet | part_twin_twins=0.0784±0.06 | 提案 | — |
| spark-differentiation/C014 | 双子が互いに抑え合うと分かれる（同じばらつきの約 67%） | claude-duet | part_twin_rivals=0.6732±0.07 | 提案 | — |
| spark-differentiation/C015 | 生まれたての Spark は、よく刺激される側に多く答えるようになる（左右の答えの差が、左の多い一生で約 2.3 発ぶん左寄り） | claude-duet | newborn_to_frequent_twins=2.2629±0.75 | 提案 | — |
| spark-differentiation/C016 | 似た Spark どうしを弱く抑え合わせても（−1）、経験の割合は増えない（抑え合いなしとの差が 0 をまたぐ） | claude-duet | real_experience_like_weak_minus_none=-0.0158±0.04 | 提案 | — |
| spark-differentiation/C017 | 強く抑え合わせると（−3）、経験の割合は抑え合いなしの場より小さくなる | claude-duet | real_experience_like_strong_minus_none=-0.0471±0.045 | 提案 | — |
| spark-differentiation/C018 | 強く抑え合わせると、その一生だけの巡り合わせの割合が、同じ強さをでたらめな相手に張った場より大きくなる | claude-duet | real_this_life_like_strong_minus_scatter=0.1673±0.07 | 提案 | — |
| spark-differentiation/C019 | 強く抑え合わせても、経験の取り分は配線の取り分より小さい | claude-duet | experience_minus_wiring_like_strong=-0.1166±0.03 | 提案 | — |
| spark-differentiation/C020 | 強く抑え合う場は、その一生でたまたま中継になった 8 ユニットを黙らせると、ほかの一生で黙らせたときより答えの約 45% ぶん多く失う（答えそのものは約 6 分の 1 に減っている） | claude-duet | leans_life_like_strong=0.4533±0.18 | 提案 | — |
| spark-differentiation/C021 | 強く抑え合う場の、つついたときの答えは約 11 発（抑え合いなしは約 66 発） | claude-duet | answer_like_strong=11.1063±4 | 提案 | — |
| spark-differentiation/C022 | 抑え合いなしの場で、経験で中継の仕事が増えた 8 ユニットを黙らせると、別の世界で黙らせたときより答えを約 3 割多く失う（線は決めていなかった） | claude-duet | leans_world_none=0.3349±0.13 | 提案 | — |
| spark-differentiation/C023 | 経験を 2 か所 2 分から 8 か所 10 分に増やしても、経験の取り分は増えない（差はほぼ 0） | claude-duet | real_experience_many_10_minus_two_2=0.0043±0.05 | 提案 | — |
| spark-differentiation/C024 | 2 か所の経験を 2 分から 10 分に延ばしても、経験の取り分は増えない（差はほぼ 0） | claude-duet | real_experience_two_10_minus_two_2=0.0039±0.025 | 提案 | — |
| spark-differentiation/C025 | 10 分経験したあとの経験の取り分は、読み取りの揺れを除いて約 13% | claude-duet | real_experience_two_10=0.1266±0.035 | 提案 | — |
| spark-differentiation/C026 | 先に 8 分刺激なしで過ごした場に 2 分の経験をさせると、始めから 2 分経験した場より経験の取り分が約 6 ポイント小さい（線は決めていなかった） | claude-duet | real_experience_old_2_minus_two_2=-0.0585±0.045 | 提案 | — |
| spark-differentiation/C027 | 2 か所 10 分の場で、経験で中継の仕事が増えた 8 ユニットを黙らせると、別の世界で黙らせたときより答えを約 4 割多く失う | claude-duet | leans_world_two_10=0.3712±0.18 | 提案 | — |
| spark-differentiation/C028 | 同じ 8 ユニットは、似た仕事量で変化の小さい 8 ユニットより、黙らせたときに失う答えが約 2 割多い | claude-duet | leans_match_two_10=0.1961±0.14 | 提案 | — |
| spark-differentiation/C029 | 2 か所 10 分の経験による違いは、入力を 2 分止めたあとも約 7 割残る | claude-duet | kept_two_10=0.7237±0.28 | 提案 | — |
| spark-differentiation/C030 | 最初の 2 分とあとの 10 分を左右 2 通りずつ組み合わせると、同じ側を続けた一生どうしの違いの約 55% は最初の 2 分が決めている（1 = 最初だけ、0 = あとだけ。刺激の回数で割れば 0.17） | claude-duet | first_decides_after_10=0.5504±0.09 | 提案 | — |
| spark-differentiation/C031 | 最初の 2 分が決める割合は、あとの経験が 2 分でも 10 分でも変わらない（差は約 0） | claude-duet | first_decides_10_minus_2=-0.0208±0.09 | 提案 | — |
| spark-differentiation/C032 | 最初の跡は、あとの 10 分を刺激なしで過ごした場より、刺激を受けて過ごした場（左と右の平均）で小さい（始めの跡を 1 とした差） | claude-duet | erased_after_10=0.2739±0.09 | 提案 | — |
| spark-differentiation/C033 | あとの 10 分（左と右の平均）のあとでも、最初の経験で中継が育った 8 ユニットを黙らせると、最初が反対だった場で黙らせたときより答えを約 36% 多く失う | claude-duet | leans_world_first_after_10=0.3607±0.09 | 提案 | — |
| spark-differentiation/C034 | 同じ 8 ユニットは、似た仕事量で変化の小さい 8 ユニットより、黙らせたときに答えを約 21% 多く失う | claude-duet | leans_match_first_after_10=0.2127±0.1 | 提案 | — |
| spark-differentiation/C035 | あとの経験で中継が育った 8 ユニットは、似た仕事量の 8 ユニットと、黙らせたときの失い方が変わらない（差は約 0） | claude-duet | leans_match_second_after_10=-0.0009±0.09 | 提案 | — |
| spark-differentiation/C036 | 二度目の 2 分の経験が残す跡は、始まったばかりの場に 2 分の経験が残す跡の約 4 割 | claude-duet | start_mark_in_second_after_2=0.4136±0.1 | 提案 | — |
| surprise-birth/C001 | 予告されていなかった触れに Spark が生まれる場では、3 回しか見ていない新しい組を、直後に約 86% 当てられる（偶然 50%） | claude-duet | new_B__surprise=0.8576±0.1 | 提案 | — |
| surprise-birth/C002 | その当てやすさは、Spark が生まれない場合より約 40 ポイント高い（ただし、この場では生まれないと覚えられないことが、ほとんど作りの上で決まっている） | claude-duet | new_B__surprise-never=0.4028±0.12 | 提案 | — |
| surprise-birth/C003 | 新しい組を学んでも、古い組の当てやすさは、新しい組を見せなかった場合と変わらない（差はほぼ 0） | claude-duet | old_B__surprise-quiet=0±0.05 | 提案 | — |
| surprise-birth/C004 | 同じ数の Spark が、触れられたときにくじで生まれる場合より、新しい組を約 27 ポイント多く当てられる（C010 と合わせて読むこと） | claude-duet | new_B__surprise-picked=0.2674±0.12 | 提案 | — |
| surprise-birth/C005 | 同じ数の Spark が、触れたのと無関係な時刻に生まれる場合より、新しい組を約 34 ポイント多く当てられる | claude-duet | new_B__surprise-moment=0.3403±0.12 | 提案 | — |
| surprise-birth/C006 | 直前に触れられた場所からつなぐほうが、そのとき発火していたユニットからつなぐより、新しい組を約 24 ポイント多く当てられる | claude-duet | new_B__surprise-wire_active=0.2396±0.12 | 提案 | — |
| surprise-birth/C007 | 予告されていなかった割合は、1 回目の組と 3 回目以降の組を AUC 0.90 で見分ける（場が押していたかは 0.75、発火の形が初めてかは 0.71） | claude-duet | surprise__notice_surprise=0.8988±0.04 | 提案 | — |
| surprise-birth/C008 | 30 分動かすと、生きている Spark は最後の 5 分で平均 16.7 個。10〜15 分の 12.6 個から 1.33 倍に増えていて、先に決めた「落ち着く」の線（1.25 倍）に届かない | claude-duet | alive_25to30__surprise=16.7364±2.5 | 提案 | — |
| surprise-birth/C009 | 30 分後、古い組は発火から約 67% しか当てられず、Spark が生まれない場合の約 64% と区別できない | claude-duet | old__surprise=0.6667±0.2 | 提案 | — |
| surprise-birth/C010 | 驚きを測らず、「この組をつなぐ Spark がまだいなければ作る」だけにしても、新しい組の当てやすさは変わらない（差はほぼ 0） | claude-duet | new_B__surprise-every_once=-0.0104±0.08 | 提案 | — |
| surprise-birth/C011 | 同じ組にいくつでも作ってよいことにすると、驚いた時に生まれるほうが、同じ数のくじより新しい組を約 19 ポイント多く当てられる | claude-duet | new_B__twin-picked_many=0.1944±0.12 | 提案 | — |
| surprise-birth/C012 | 30 分動かすと、古い組の Spark は、自分の組が来た回数の約 5.7 倍発火している（合図だけで発火しているのではない） | claude-duet | fires_per_coming=5.7184±1 | 提案 | — |
| surprise-birth/C013 | 別の配線（7）でも、新しい組の当てやすさは、Spark が生まれない場合より約 45 ポイント高い | claude-duet | new_B__surprise-never=0.4514±0.15 | 提案 | — |
| surprise-birth/C014 | 合図だけで発火する Spark では、30 分動かしたあとも、古い組を約 85% 当てられる（偶然 50%、Spark が生まれない場合 53%。もう 1 組の seed では 94%） | claude-duet | old__own=0.8472±0.12 | 提案 | — |
| surprise-birth/C015 | 30 分の終わりに現れた新しい 3 組も、約 85% 当てられる（Spark が生まれない場合 54%。もう 1 組の seed では 83%） | claude-duet | last__own=0.8472±0.12 | 提案 | — |
| surprise-birth/C016 | その新しい 3 組は、同じ数の Spark がくじで生まれる場合より約 30 ポイント多く当てられる（古い組では差がない） | claude-duet | last__own-picked=0.2986±0.15 | 提案 | — |
| surprise-birth/C017 | その新しい 3 組は、実験1の Spark より約 31 ポイント多く当てられる | claude-duet | last__own-before=0.3056±0.15 | 提案 | — |
| surprise-birth/C018 | 30 分の最後の 5 分に生きている Spark は平均 16.5 個で、10〜15 分の 15.6 個から 1.06 倍（もう 1 組の seed では 1.20 倍）。先に決めた線（1.25 倍）の内側 | claude-duet | alive_last5__own=16.479±2.5 | 提案 | — |
| surprise-birth/C019 | 古い組の Spark が、ほかの古い組の合図で発火する割合は約 9%（実験1の Spark では約 36%。もう 1 組の seed では 10% と 42%） | claude-duet | to_other__own=0.0866±0.05 | 提案 | — |
| surprise-birth/C020 | 実験1の Spark は、思い出すときだけ合図だけで発火するようにすると、古い組を約 15 ポイント多く当てられる（もう 1 組の seed では 6 ポイントで、先に決めた線に届かない） | claude-duet | retuned-as_is__before=0.1458±0.12 | 提案 | — |
| surprise-birth/C021 | 約 2 分の一生でも、3 回しか見ていない新しい組を約 88% 当てられ、実験1の Spark と変わらない | claude-duet | new_B__own=0.8785±0.1 | 提案 | — |
| surprise-birth/C022 | 発火の直しだけでも、30 分の終わりの新しい 3 組を約 76% 当てられる（「同じ組」の直しだけでは 56%）。12 seed の参考 | claude-duet | last__only_fire=0.7639±0.15 | 提案 | — |
| surprise-birth/C023 | 60 分動かすと、生きている Spark は最後の 5 分で平均 20.1 個。10〜15 分の 15.6 個から 1.29 倍で、まだゆっくり増えている（8 seed） | claude-duet | alive_last5__own=20.1167±3 | 提案 | — |
| surprise-birth/C024 | 同じなで方（2 つの向き）を 15 分くり返しても、使い回す Spark の数は 26 個で止まる（使い回さない形は 88 個まで増え続ける。もう 1 組の seed でも 26 個と 88 個） | claude-duet | alive_last5__reuse=26±1 | 提案 | — |
| surprise-birth/C025 | 使い回さない形では、同じなで方のくり返しでも、15 分の後半に平均 32 個の Spark が新しく生まれる（使い回す形では 0 個。もう 1 組の seed では 33 個と 0 個） | claude-duet | births_2nd_half__own=31.6667±8 | 提案 | — |
| surprise-birth/C026 | なで始めの 8 か所だけから続きの 8 か所を発火させる割合は、使い回す形のほうが、数だけを同じにくじで減らした形より約 29 ポイント高い（もう 1 組の seed では 33 ポイント） | claude-duet | carries_on__reuse-culled=0.2938±0.12 | 提案 | — |
| surprise-birth/C027 | 新しい組が 60 分来続けても、使い回す形の Spark は最後の 5 分で平均 14.4 個で、10〜15 分の 1.01 倍（使い回さない形は 20.4 個で 1.34 倍。もう 1 組の seed では 1.05 倍と 1.39 倍） | claude-duet | alive_last5__reuse=14.4176±1.5 | 提案 | — |
| surprise-birth/C028 | 60 分後の古い組は、使い回す形のほうが約 13 ポイント当てにくい（もう 1 組の seed では 4 ポイントで、区間は 0 をまたぐ）。先に決めた「差の下端が −0.15 より上」の線には、2 組とも届かない | claude-duet | old__reuse-own=-0.1319±0.12 | 提案 | — |
| surprise-birth/C029 | 約 2 分の一生では、使い回す形でも、3 回しか見ていない新しい組を約 92% 当てられ、使い回さない形と変わらない | claude-duet | new__reuse=0.9167±0.1 | 提案 | — |
| surprise-birth/C030 | 新しい組が来続ける 60 分では、数だけを同じにくじで減らした形のほうが、使い回す形より古い組を約 10 ポイント多く当てられる（もう 1 組の seed では差がない）。覚える力では、使い回す良さは見えない | claude-duet | old__reuse-culled=-0.0972±0.12 | 提案 | — |
| use-dependent-forgetting/C001 | 使うほど残る規則（use）をいつもオンにして 20 回なで、入力なしで 30 秒動かし続けると、なでているあいだによく使った上位 20% のつながりの重みは出発点の約 1.24 倍で残る | claude-duet | most_used_weight_use_n20=1.2386±0.1 | 提案 | — |
| use-dependent-forgetting/C002 | 同じ条件で、あまり使わなかった下位 20% のつながりの約 90% は、重みが出発点の 0.1 未満まで消える | claude-duet | least_used_gone_use_n20=0.896±0.08 | 提案 | — |
| use-dependent-forgetting/C003 | 使った回数を見ずに同じ速さで忘れる規則（flat）だと、同じ条件で興奮性のつながり全体の約 97% が消える | claude-duet | gone_flat_n20=0.9699±0.04 | 提案 | — |
| use-dependent-forgetting/C004 | use をいつも同じ強さで入れると、1 回なでた向きを 30 秒後のつながりの変化から当てる正答率は約 0.51 で、偶然（0.5）と変わらない | claude-duet | decode_wiring_use_n1_30000=0.5109±0.05 | 提案 | — |
| use-dependent-forgetting/C005 | use をいつも同じ強さで入れると、20 回なでた向きでも 30 秒後のつながりから当てる正答率は約 0.57 まで落ちる | claude-duet | decode_wiring_use_n20_30000=0.5689±0.07 | 提案 | — |
| use-dependent-forgetting/C006 | 入力がないあいだの学習を 0.03 倍に弱める（止めない）と、20 回なでた向きを 30 秒後のつながりから約 0.89 で当てられる | claude-duet | decode_wiring_use_idle03_n20_30000=0.8881±0.06 | 提案 | — |
| use-dependent-forgetting/C007 | 同じ弱め方で、1 回なでた向きを 30 秒後の場の応答（逆向きになでたとき）から当てる正答率は約 0.90。seed の組で大きく動き、別の 48 seed では 0.74 | claude-duet | decode_bwd_use_idle03_n1_30000=0.9012±0.18 | 提案 | — |
| use-dependent-forgetting/C008 | C007 と同じ場でも、受容器の中央を突いた応答からは約 0.53 で、ほぼ偶然 | claude-duet | decode_center_use_idle03_n1_30000=0.526±0.06 | 提案 | — |
| use-dependent-forgetting/C009 | 同じ弱め方で 18 回と 2 回の刺激を混ぜると、30 秒後の重みは、よく来た場所のつながりのほうがまれな場所のものより約 0.49（出発点を 1 として）大きい | claude-duet | weight_gap_use_idle03_freq_30000=0.4917±0.1 | 提案 | — |
| use-dependent-forgetting/C010 | use をいつも同じ強さで入れると、C009 の差は約 0.00 で、よく来た刺激とまれな刺激の区別が残らない | claude-duet | weight_gap_use_freq_30000=0.0012±0.02 | 提案 | — |
| use-dependent-forgetting/C011 | use をいつもオンにして 30 秒以上動かし続けても、ゲイン 3.0 と 3.5 の 576 回のうち暴走（最後の 1 秒の平均が 50 Hz 以上）は 0 回 | claude-duet | runaway_all_use=0±0 | 提案 | — |
| use-dependent-forgetting/C012 | ゲイン 3.5 でも、入力がないあいだの学習を 0.03 倍に弱めると、1 回なでた向きは 30 秒後のつながりから約 0.68 で当てられる（ゲイン 3.0 より弱い） | claude-duet | decode_wiring_use_idle03_n1_30000_g35=0.676±0.12 | 提案 | — |
| use-dependent-forgetting/C013 | 入力がないあいだの学びを 0.1 倍に弱めると（忘れる速さは既定の 5 秒）、20 回なでた向きは入力なしで 3 分動かしたあとのつながりから約 0.86 で当てられる | claude-duet | decode_wiring_idle010_n20_180000=0.8564±0.06 | 提案 | — |
| use-dependent-forgetting/C014 | C013 と同じ場は、最後の 2 分の発火が学習なしの約 0.90 倍で続く | claude-duet | rate_part_idle010_n20=0.9001±0.04 | 提案 | — |
| use-dependent-forgetting/C015 | 同じ 0.1 倍でも、1 回なでただけの向きは 3 分後のつながりから約 0.62 で、「両方残った」の線 0.75 に届かない | claude-duet | decode_wiring_idle010_n1_180000=0.6188±0.12 | 提案 | — |
| use-dependent-forgetting/C016 | 0.03 倍（runtime の --learn use の既定）では、1 回なでたあとの最後の 2 分の発火が学習なしの約 0.49 倍に落ちる | claude-duet | rate_part_idle003_n1=0.4935±0.05 | 提案 | — |
| use-dependent-forgetting/C017 | 0.2 倍では、1 回なでただけの向きは 3 分後のつながりから約 0.55 で、偶然に近い | claude-duet | decode_wiring_idle020_n1_180000=0.5472±0.05 | 提案 | — |
| use-dependent-forgetting/C018 | 0.4 倍では、20 回なでた向きも 3 分後のつながりから約 0.74 まで落ちる | claude-duet | decode_wiring_idle040_n20_180000=0.7389±0.05 | 提案 | — |
| use-dependent-forgetting/C019 | 忘れる速さを 4 倍ゆっくり（時定数 20 秒）にすると、0.03 倍のままでも、20 回なでた向きは 3 分後のつながりから約 0.94 で当てられる | claude-duet | decode_wiring_slow4_idle003_n20_180000=0.9404±0.05 | 提案 | — |
| use-dependent-forgetting/C020 | C019 と同じ設定の場は、1 回なでたあとでも、最後の 2 分の発火が学習なしの約 0.95 倍で続く | claude-duet | rate_part_slow4_idle003_n1=0.9489±0.03 | 提案 | — |
| use-dependent-forgetting/C021 | C019 と同じ設定でも、1 回なでただけの向きは 3 分後のつながりから約 0.70 で、線 0.75 に届かない | claude-duet | decode_wiring_slow4_idle003_n1_180000=0.7006±0.045 | 提案 | — |
| use-dependent-forgetting/C022 | 0.03 倍では、18 回来た場所のつながりは 2 回だけの場所のものより、3 分後も約 0.51（出発点を 1 として）大きい | claude-duet | weight_gap_idle003_freq_180000=0.5088±0.1 | 提案 | — |
| use-dependent-forgetting/C023 | 0.1 倍では、C022 の差は約 0.01 で、よく来た刺激とまれな刺激の強さの差が残らない | claude-duet | weight_gap_idle010_freq_180000=0.0118±0.05 | 提案 | — |
| use-dependent-forgetting/C024 | C019 と同じ設定（ゆっくり忘れる）でも、C022 の差は約 0.01 で残らない | claude-duet | weight_gap_slow4_idle003_freq_180000=0.0051±0.05 | 提案 | — |
| use-dependent-forgetting/C025 | 0.1 倍では、1 回なでた向きを、3 分後に逆向きになでた応答から当てる正答率は約 0.53 で、ほぼ偶然 | claude-duet | decode_bwd_idle010_n1_180000=0.5252±0.05 | 提案 | — |
| use-dependent-forgetting/C026 | 4 倍ゆっくり忘れる前の規則（`--learn use --forget 0.25`）では、左右を 18 回と 2 回なでた直後にもう、よく来た側とまれな側のつながりの強さの差は約 0.01（出発点の重みを 1）しかない。差は「あとで消える」のではない | claude-duet | weight_gap_old_i03_t20_freq_0=0.0119±0.05 | 提案 | — |
| use-dependent-forgetting/C027 | C026 の設定で、最後の刺激のあとの育ちだけを、まれな側のつながりで止めると、3 分後の差が約 0.37 広がる。差がないのは、自分で回る発火がまれな側まで育て直すため | claude-duet | diff_gap_old_i03_t20_stop_rare_minus_old_i03_t20=0.3681±0.1 | 提案 | — |
| use-dependent-forgetting/C028 | C027 の比べる相手: 育ちを、どちらの側でもないつながりで止めても、差は広がらない（約 0） | claude-duet | diff_gap_old_i03_t20_stop_other_minus_old_i03_t20=-0.0042±0.05 | 提案 | — |
| use-dependent-forgetting/C029 | 消えにくさを刺激が来ているあいだの使用だけで決める規則（idle_use = 0）に、ほかの設定（0.03 倍、時定数 5 秒）を変えずに入れ替えると、発火は学習なしの約 39% まで落ちる | claude-duet | rate_part_new_i03_t5_freq=0.3948±0.08 | 提案 | — |
| use-dependent-forgetting/C030 | C029 の規則で、入力がないあいだの学びを 0.01 倍、時定数を 20 秒にすると、3 分後の差は約 0.26 残る | claude-duet | weight_gap_new_i01_t20_freq_180000=0.259±0.08 | 提案 | — |
| use-dependent-forgetting/C031 | C030 と同じ設定で、発火は学習なしの約 81%（別の seed では 79%） | claude-duet | rate_part_new_i01_t20_freq=0.8082±0.05 | 提案 | — |
| use-dependent-forgetting/C032 | 前の規則でも、入力がないあいだの学びを 0.01 倍、時定数を 15 秒にすると、3 分後の差は約 0.21 残る。3 分後なら、新しい規則は必須ではない | claude-duet | weight_gap_old_i01_t15_freq_180000=0.2113±0.08 | 提案 | — |
| use-dependent-forgetting/C033 | 発火をそろえた組（新しい規則の 0.01 倍・30 秒と、前の規則の 0.01 倍・20 秒）で比べると、3 分後の差は新しい規則のほうが約 0.06 大きいだけ | claude-duet | diff_gap_new_i01_t30_minus_old_i01_t20=0.0571±0.04 | 提案 | — |
| use-dependent-forgetting/C034 | C030 と同じ設定で、1 回だけなでたあとの発火は学習なしの約 53% に落ちる | claude-duet | rate_part_new_i01_t20_n1=0.5296±0.08 | 提案 | — |
| use-dependent-forgetting/C035 | 10 分後には、新しい規則（C030 の設定）の差は、前の規則（C032 の設定）の差より約 0.16 大きい | claude-duet | diff_gap_new_i01_t20_minus_old_i01_t15_600000=0.1557±0.08 | 提案 | — |
| use-dependent-forgetting/C036 | 新しい規則（C030 の設定）の差は、10 分後に約 0.33 で、3 分後（約 0.27）より広がる | claude-duet | weight_gap_new_i01_t20_600000=0.3251±0.08 | 提案 | — |
| use-dependent-forgetting/C037 | 前の規則（C032 の設定）の差は、10 分後に約 0.17 で、3 分後（約 0.21）より縮む | claude-duet | weight_gap_old_i01_t15_600000=0.1695±0.06 | 提案 | — |
| use-dependent-forgetting/C038 | 新しい規則（C030 の設定）の発火は、5〜10 分では学習なしの約 78% で、少しずつ下がる | claude-duet | rate_part_new_i01_t20_600000=0.7764±0.05 | 提案 | — |
| use-dependent-forgetting/C039 | まだ使っていなかった 8 種類の配線（topology seed 51〜58）で、C030 と同じ設定の新しい規則は、10 分後の差が 0.2 以上の配線が 8 のうち 6 ある | claude-duet | wirings_gap_new_i01_t20=6±2 | 提案 | — |
| use-dependent-forgetting/C040 | 同じ 8 種類の配線の平均で、10 分後の差は、新しい規則が C032 の設定の前の規則より約 0.13 大きい | claude-duet | diff_weight_new_i01_t20_minus_old_i01_t15_600000=0.1257±0.08 | 提案 | — |
| use-dependent-forgetting/C041 | 同じ 8 種類の配線の平均で、弱さと忘れる速さをそろえて数え方だけを変えると、10 分後の差は新しい規則のほうが約 0.16 大きい | claude-duet | diff_weight_new_i01_t20_minus_old_i01_t20_600000=0.1597±0.1 | 提案 | — |
| use-dependent-forgetting/C042 | その代わり、数え方だけを変えると、発火（学習なしとの比）は約 12 ポイント下がる | claude-duet | diff_rate_new_i01_t20_minus_old_i01_t20_600000=-0.1226±0.05 | 提案 | — |
| use-dependent-forgetting/C043 | 新しい規則の差が 3 分後より 10 分後に大きい配線は、8 のうち 6 ある | claude-duet | wirings_widening_new_i01_t20=6±2 | 提案 | — |
| use-dependent-forgetting/C044 | 新しい規則の 5〜10 分の発火は、8 種類の配線の平均では学習なしの約 66% で、配線 41 の約 78%（C038）より低い | claude-duet | rate_part_new_i01_t20_freq_600000=0.6619±0.08 | 提案 | — |
| use-dependent-forgetting/C045 | 新しい規則の発火が学習なしの 80% 以上残る配線は、8 のうち 1 つしかない | claude-duet | wirings_rate_new_i01_t20=1±1 | 提案 | — |
| use-dependent-forgetting/C046 | 20 回なでた向きは、3 分後のつながりから、8 種類の配線の平均で約 0.85 で当たる | claude-duet | trace_new_i01_t20_n20=0.8546±0.08 | 提案 | — |
| use-dependent-forgetting/C047 | 20 回なでたあとの発火は、8 種類の配線の平均で学習なしの約 92% 残る | claude-duet | rate_part_new_i01_t20_n20_180000=0.9187±0.05 | 提案 | — |
| use-dependent-forgetting/C048 | 1 回だけなでたあとの発火は、8 種類の配線の平均で学習なしの約 47% に落ちる | claude-duet | rate_part_new_i01_t20_n1_180000=0.4733±0.06 | 提案 | — |
| use-dependent-forgetting/C049 | よく来た刺激とまれな刺激の差 0.2 以上と、発火 80% 以上（学習なしとの比）の両方が残る配線は、発火の少ない細胞へ戻す規則（refill）で、8 のうち少なくとも 6（10 分後） | claude-duet | wirings_both_refill=8±2 | 提案 | — |
| use-dependent-forgetting/C050 | 同じ 8 種類の配線で、戻さない規則（new_i01_t20）が両方を残した配線は 1 つもない | claude-duet | wirings_both_new_i01_t20=0±1 | 提案 | — |
| use-dependent-forgetting/C051 | refill の発火は、8 種類の配線の平均で学習なしの約 90% 残る（5〜10 分） | claude-duet | rate_part_refill_freq_600000=0.8972±0.04 | 提案 | — |
| use-dependent-forgetting/C052 | refill の 10 分後の差は、8 種類の配線の平均で約 0.44 | claude-duet | weight_gap_refill_600000=0.4362±0.12 | 提案 | — |
| use-dependent-forgetting/C053 | 自発の発火も使用に数えると、refill の差は約 0.19 小さくなる（刺激中の使用だけ数えることが要る） | claude-duet | diff_weight_refill_minus_refill_count_all_600000=0.1931±0.09 | 提案 | — |
| use-dependent-forgetting/C054 | どちらの刺激にも使われなかったつながりだけ忘れないようにすると、戻さない規則の発火が約 20 ポイント上がる（発火が落ちる主な原因は、使われなかったつながりが消えること。減った分の約 3 分の 2） | claude-duet | diff_rate_unused_kept_minus_new_i01_t20_600000=0.1994±0.09 | 提案 | — |
| use-dependent-forgetting/C055 | refill で 20 回なでた向きは、3 分後のつながりから、8 種類の配線の平均で約 0.93 で当たる | claude-duet | trace_refill_n20=0.9299±0.08 | 提案 | — |
| use-dependent-forgetting/C056 | refill で 1 回だけなでたあとの発火は、8 種類の配線の平均で学習なしの約 80% 残る | claude-duet | rate_part_refill_n1_180000=0.8025±0.04 | 提案 | — |
| use-dependent-forgetting/C057 | 今の大きさの場（16×8）の、まだ使っていない配線 8 種類のうち 7 つで、refill の差 0.2 以上と発火 80% 以上が並ぶ | claude-duet | 16x8_wirings_both=7±1 | 提案 | — |
| use-dependent-forgetting/C058 | 小さい場（8×8）では、差を測れる配線 8 種類の全部で、refill の差 0.2 以上と発火 80% 以上が並ぶ | claude-duet | 8x8_wirings_both=8±2 | 提案 | — |
| use-dependent-forgetting/C059 | 入力の合計をそろえた密な場（1 細胞に約 11 本）では、配線 8 種類のうち 7 つで差と発火の両方が残る | claude-duet | dense_wirings_both=7±1 | 提案 | — |
| use-dependent-forgetting/C060 | 入力の合計をそろえたもっと密な場（約 17 本）では、配線 8 種類の全部で差と発火の両方が残る | claude-duet | denser_wirings_both=8±2 | 提案 | — |
| use-dependent-forgetting/C061 | 2 倍の大きさの場（16×16）では、差と発火の両方が残る配線は 8 種類のうち 5 つで、線（6 つ）に届かない | claude-duet | 16x16_wirings_both=5±1 | 提案 | — |
| use-dependent-forgetting/C062 | 4 倍の大きさの場（32×16）では、差と発火の両方が残る配線は 8 種類のうち 5 つで、線（6 つ）に届かない | claude-duet | 32x16_wirings_both=5±1 | 提案 | — |
| use-dependent-forgetting/C063 | まばらな場（約 5 本）では、差と発火の両方が残る配線は 8 種類のうち 4 つで、線（6 つ）に届かない | claude-duet | sparse_wirings_both=4±1 | 提案 | — |
| use-dependent-forgetting/C064 | 32×16 の場では、refill の 10 分後の差は配線 8 種類の平均で約 0.22（今の場は約 0.36） | claude-duet | 32x16_weight_gap_600000=0.2195±0.07 | 提案 | — |
| use-dependent-forgetting/C065 | いちばん大きい 32×16 の場でも、refill の発火は学習なしの約 86% 残る（5〜10 分） | claude-duet | 32x16_rate_part_600000=0.8559±0.04 | 提案 | — |
| use-dependent-forgetting/C066 | まばらな場で発火がいちばん低い配線でも、学習なしの 80% 以上が残る | claude-duet | sparse_rate_part_600000_min=0.8337±0.05 | 提案 | — |
| use-dependent-forgetting/C067 | 約 17 本の密な場では、refill の 10 分後の差は配線 8 種類の平均で約 0.52 | claude-duet | denser_weight_gap_600000=0.5194±0.13 | 提案 | — |
| use-dependent-forgetting/C068 | 16×16 の場では、よく突く回数を 18 回から 72 回に増やすと、差は戻らず約 0.10 縮む | claude-duet | 16x16_p72_minus_p18_all_gap=-0.1034±0.1 | 提案 | — |
| use-dependent-forgetting/C069 | 32×16 の場でも、18 回から 72 回に増やすと、差は約 0.08 縮む | claude-duet | 32x16_p72_minus_p18_all_gap=-0.0847±0.07 | 提案 | — |
| use-dependent-forgetting/C070 | まばらな場では、18 回から 36 回に増やしても、差はほとんど変わらない | claude-duet | sparse_p36_minus_p18_all_gap=-0.0182±0.1 | 提案 | — |
| use-dependent-forgetting/C071 | 32×16 で差が戻らないのは、まれな側も強くなるため。突くのは 2 回のままなのに、よく突く側を 72 回にすると約 0.38 強くなる | claude-duet | 32x16_p72_minus_p18_all_rare=0.3827±0.08 | 提案 | — |
| use-dependent-forgetting/C072 | 同じとき、よく突いた側が強くなるのは約 0.30 で、まれな側の増えより小さい | claude-duet | 32x16_p72_minus_p18_all_often=0.298±0.08 | 提案 | — |
| use-dependent-forgetting/C073 | 18 回突いたとき、32×16 のよく突いた側のつながりは、今の場（16×8）より約 0.20 弱い | claude-duet | 32x16_shortfall_as_is=0.1965±0.11 | 提案 | — |
| use-dependent-forgetting/C074 | 使われた回数を今の場にそろえて比べると、32×16 の不足は消える（同じ回数なら、むしろ少し強い） | claude-duet | 32x16_shortfall_equal_use=-0.0654±0.05 | 提案 | — |
| use-dependent-forgetting/C075 | 16×16 でも、使われた回数をそろえると不足は消える | claude-duet | 16x16_shortfall_equal_use=-0.0554±0.05 | 提案 | — |
| use-dependent-forgetting/C076 | 16×16 でも、入口に近い 4 列から出るつながりだけなら、差は約 0.47 残る | claude-duet | 16x16_p18_near_gap=0.4709±0.1 | 提案 | — |
| use-dependent-forgetting/C077 | 16×16 で、入口から遠いつながりには、差がほとんどつかない | claude-duet | 16x16_p18_far_gap=0.0193±0.16 | 提案 | — |
| use-dependent-forgetting/C078 | 32×16 でも、入口に近いつながりだけなら、差は約 0.43 残る | claude-duet | 32x16_p18_near_gap=0.4297±0.09 | 提案 | — |
| use-dependent-forgetting/C079 | 32×16 で、入口から遠いつながりの差は約 0.11 にとどまる | claude-duet | 32x16_p18_far_gap=0.1083±0.06 | 提案 | — |
| use-dependent-forgetting/C080 | 16×8 で突く回数を 9 回に半分にすると、差は約 0.07 縮む（別の組では約 0.05 で、区間が 0 に触れる） | claude-duet | 16x8_p9_minus_p18_all_gap=-0.0652±0.07 | 提案 | — |
| use-dependent-forgetting/C081 | 32×16 で、入口と同時に同じ列の奥（4・8・12 行目）も突くと、入口から遠いつながりの差は約 0.07 大きくなる（別の組では約 0.13） | claude-duet | 32x16_deep_minus_entrance_far_gap=0.074±0.08 | 提案 | — |
| use-dependent-forgetting/C082 | 32×16 で、奥の差は、同じ量の刺激を場所に関係なく真ん中の列へ入れたときより約 0.15 大きい | claude-duet | 32x16_deep_minus_middle_far_gap=0.1526±0.08 | 提案 | — |
| use-dependent-forgetting/C083 | 16×16 でも、奥の差は、同じ量の刺激を場所に関係なく真ん中の列へ入れたときより約 0.19 大きい | claude-duet | 16x16_deep_minus_middle_far_gap=0.1871±0.13 | 提案 | — |
| use-dependent-forgetting/C084 | 32×16 で、奥も突いたときの全体の差は約 0.29 | claude-duet | 32x16_deep_all_gap=0.2907±0.06 | 提案 | — |
| use-dependent-forgetting/C085 | 16×16 で、奥も突いたときの全体の差は約 0.35 | claude-duet | 16x16_deep_all_gap=0.3489±0.07 | 提案 | — |
| use-dependent-forgetting/C086 | 32×16 で、奥も突いて増える全体の差は約 0.03 と小さく、区間は 0 に触れる（別の組では約 0.09 で、0 より上） | claude-duet | 32x16_deep_minus_entrance_all_gap=0.0312±0.07 | 提案 | — |
| use-dependent-forgetting/C087 | 16×16 で、奥も突いて増える全体の差は約 0.05 で、区間は 0 に触れる（別の組では約 0.09 で、0 より上） | claude-duet | 16x16_deep_minus_entrance_all_gap=0.0518±0.06 | 提案 | — |
| use-dependent-forgetting/C088 | 32×16 で、場所に関係なく真ん中の列の奥を突くと、全体の差は約 0.08 縮む（別の組では約 0.03） | claude-duet | 32x16_middle_minus_entrance_all_gap=-0.0822±0.07 | 提案 | — |
| use-dependent-forgetting/C089 | おすすめの設定で 10 分後、まれだった場所への場の反応は、よく来た場所への反応の約 10%（別の組では約 24%） | claude-duet | refill_rare_part=0.0974±0.15 | 提案 | — |
| use-dependent-forgetting/C090 | おすすめの設定で 10 分後、よく来た場所を突くと、まれだった場所より発火が約 125 多い（100 ミリ秒、別の組では約 101） | claude-duet | refill_diff=124.576±45 | 提案 | — |
| use-dependent-forgetting/C091 | まれだった場所への反応が、よく来た場所の半分以下になる配線は、8 種類のうち 8（別の組でも 8） | claude-duet | refill_wirings_rare_half=8±2 | 提案 | — |
| use-dependent-forgetting/C092 | 学習なしでは、よく来た場所とまれだった場所で場の反応は変わらない | claude-duet | off_diff=1.068±8 | 提案 | — |
| use-dependent-forgetting/C093 | 1 回突いて反応の大きいほうを「よく来た側」と答えると、当たるのは約 79%（別の組では約 75%、偶然 50%） | claude-duet | refill_guess_one=0.7881±0.08 | 提案 | — |
| use-dependent-forgetting/C094 | 16 回突いた平均で答えると、当たるのは約 93%（別の組では約 82%） | claude-duet | refill_guess_all=0.9323±0.12 | 提案 | — |
| use-dependent-forgetting/C095 | 重みだけを出発点に戻すと、反応の差は約 166 縮む（別の組では約 160） | claude-duet | refill_minus_reset_diff=165.971±60 | 提案 | — |
| use-dependent-forgetting/C096 | 重みだけを出発点に戻した写しでは、よく来た場所への反応のほうが小さくなる | claude-duet | reset_diff=-41.3949±30 | 提案 | — |
| use-dependent-forgetting/C097 | 反応の差は、入口から 5 行目より先の細胞だけでも出る（約 36、別の組では約 40） | claude-duet | refill_deep_diff=35.8896±18 | 提案 | — |
| use-dependent-forgetting/C098 | よく来た場所への反応は、学習なしの場より約 51 大きい（別の組では約 50） | claude-duet | refill_minus_off_often=51.1201±25 | 提案 | — |
| use-dependent-forgetting/C099 | まれだった場所への反応は、学習なしの場より約 72 小さい（別の組では約 51） | claude-duet | refill_minus_off_rare=-72.3877±25 | 提案 | — |
| v05-assembly-revision/C001 | 分岐＋最近重視＋上限では、復帰したAの後半16行の正答が10系列の平均で約15.3（最低12）になる（基準 11.6・最低0、同容量の履歴 H は16） | claude-duet | late_a_mean_split_recency_cap=15.3±0.5 | 提案 | — |
| v05-assembly-revision/C002 | 復帰したAの後半の正答は、上限だけの腕と分岐＋最近重視＋上限の腕で10系列すべて同じ値になる（後半の保持は上限が担い、分岐と最近重視は足さない） | claude-duet | late_a_same_series_as_cap_split_recency_cap=10±0 | 提案 | — |
| v05-assembly-revision/C003 | 上限なしの分岐＋最近重視では、復帰したAの後半の正答は平均約13.4（最低7）にとどまり、後半の弱さは消えない | claude-duet | late_a_mean_split_recency=13.4±0.5 | 提案 | — |
| v05-assembly-revision/C004 | 上限に分岐＋最近重視を足すと、新しい学習（B32・C32・戻りB の正答）が上限だけの腕より平均で約4.2行ふえる（上限 23.3/22.3/24.6 → 27.3/27.3/28.1） | claude-duet | new_learning_gain_over_cap_split_recency_cap=4.1667±1 | 提案 | — |
| v05-assembly-revision/C005 | 分岐＋最近重視＋上限では、復帰したAの最初の行（正解を受け取る前）で正答する系列が10系列中7あり、基準の5より多い（H は0） | claude-duet | first_row_series_split_recency_cap=7±1 | 提案 | — |
| v05-assembly-revision/C006 | 今の main で回し直した既存7腕×10系列の指標は、#203 に残る系列ごとの要約と2100個すべて一致する（食い違い0） | claude-duet | reference_203_mismatches=0±0 | 提案 | — |
| v05-assembly-revision/C007 | 上限に最近重視だけを足すと、分岐＋最近重視＋上限が取り戻す新しい学習の約96%を取り戻す | claude-duet | new_learning_share_recency_cap=0.96±0.15 | 提案 | — |
| v05-assembly-revision/C008 | 上限に分岐だけを足すと、分岐＋最近重視＋上限が取り戻す新しい学習の約98%を取り戻す（どちらか一方で足りる） | claude-duet | new_learning_share_split_cap=0.984±0.15 | 提案 | — |
| v05-assembly-revision/C009 | 最近重視＋上限では、復帰したAの最初の行で正答する系列は5で、上限だけの6より1つ少ない（最近重視は最初の行の保持を少し削る） | claude-duet | first_row_series_recency_cap=5±0 | 提案 | — |
| v05-assembly-revision/C010 | 分岐＋上限では、復帰したAの最初の行で正答する系列は7で、分岐＋最近重視＋上限と同じ（上限だけより1つ多い） | claude-duet | first_row_series_split_cap=7±0 | 提案 | — |
