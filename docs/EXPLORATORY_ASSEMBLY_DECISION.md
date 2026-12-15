# Assembly由来の証拠は判断エンジンの判断を良くするか — 事前メモ

状態: **事前登録メモ（実行前）**。EXPLORATORY / NON_EVIDENTIARY。科学的クレジットは0。
研究ラインC（v0.5 Assembly と Coalition/点火エンジンをつなぐ）。#182（生履歴でも同じ区別）、
#191（実経路比較の設計、未実行）、#166（無関係イベントで点火が早まる）を出発点にする。

このメモは、結果を主張する部分の**主指標と比較の公平性**を、評価ストリームの実行前に固定する。
作る・試す部分（取得スモーク、アダプタの動作確認）は軽く回してよく、ここに縛られない。

## 問い

v0.5 の時間パターン記憶（Assembly）に由来する特徴を、固定した判断エンジン（legacy
`sparkbrain.engine.SparkBrain` の Coalition / Ignition）へ証拠として渡すと、同じ時刻情報を持つ
通常の入力表現を渡した場合より、逐次判断が良くなるか。

## 固定するもの

- **判断エンジン**: `SparkBrain(BrainConfig())` 既定値。仮説Spark 2つ（`outcome-0`, `outcome-1`;
  threshold 0.78, decay_tau 4.0, post_fire_residual 0.84, 競争群共有）、`add_soft_competition(-0.16)`。
  センサーSpark・接続・学習なし。全アームで同一。
- **課題世界**: `sparkbrain.v05.worlds` の MOTIF_X（A,F,C）/ MOTIF_Y（C,F,A）。同じチャネル集合・
  同じタイミング質量で順序だけ異なる。真値は隠れレジーム（X か Y）。
- **producer（Assembly 側）**: `IntegratedV05Brain(V05BrainConfig(enable_prediction=False,
  enable_action=False))`、topology_seed 41、`training_episodes(seed, count=32)` で取得（assembly・
  field 学習あり）。取得後は `learn_assembly=False, learn_field=False`。報酬・結果学習は呼ばない。
- **アダプタ（表現→証拠）**: 全アームで同一手続き。
  1. 教示 16 エピソード（クリーン、X/Y 交互、取得後に新規生成）で各アームの特徴ベクトルを集め、
     標準化（教示平均・標準偏差、floor 0.05）→ 2クラス・ロジスティック回帰（純Python 勾配降下、
     L2 λ=0.1、学習率 0.1、300 反復、決定論的）。
  2. 評価エピソード i で確率 p=P(X|f)。確信度 c=|2p−1|。c<τ（τ=0.2）または f が零ベクトルなら
     **証拠を出さない**（保留）。
  3. それ以外は、時刻 t=i（エンジン時間）に 2 イベント: `outcome-0` へ強度 +B·c·sign(2p−1)、
     `outcome-1` へその符号反転。B=0.6。両方 `origin_kind=external`、source=`obs:i`、evidence_id は
     観測ごとに一意。**source は観測（エピソード）単位**なので、diversity ゲートは表現の次元数に
     依存しない（これが公平性の要点）。
  4. B=0.6 は、1 観測では点火せず（約0.71 < 1.18）、連続する 2 観測が一致したときに点火する
     ように、実行前に式から選んだ。調整はしない。

## 比較するアーム

| アーム | 特徴ベクトル f |
|---|---|
| `S_native` | 成熟 Assembly 座標ごとに、native の最強成熟活性がその座標なら similarity、他は 0（#182 の export と同じ意味） |
| `S_profile` | 成熟プロトタイプごとに、当該エピソードの内部パターンとの `pattern_similarity` の最大値 |
| `R_raster` | 生パルスの raster: 12 チャネル × 1 ms × 41 bin（窓 0–40 ms）、質量 = magnitude。時刻情報をそのまま持つ通常表現 |
| `R_strong` | #191 の強い生履歴対照: t_A<t_C→(1,0)、t_C<t_A→(0,1)、A/C が 1 つずつでなければ零（保留） |
| `S_profile_swap`, `R_raster_swap` | 入れ替え対照: 教示ラベルを入れ替えて読出しを学習。判断が特徴に従うなら正答率は反転する |
| `none` | 証拠なし。点火しないことの健全性確認 |

成熟座標の順序は canonical content（ordered_units, relative_bins）でソートし、ID は使わない。

## 評価ストリーム（各シード）

エピソード i はエンジン時刻 t=i、producer 時刻は取得・教示の後に 220 ms 間隔。全アームが**同じパルス列**を見る。

| ストリーム | 内容 | 見るもの |
|---|---|---|
| `clean_switch` | X×6, Y×6, X×6, Y×6（既定設定） | 基本の正答・反証後の訂正 |
| `jitter_switch` | 同ブロック、jitter 0.8 ms + distractor 2 | 変形した入力 |
| `distractor_switch` | 同ブロック、jitter 0.35 ms + distractor 5 | 変形した入力 |
| `omission_switch` | 同ブロック、one_event_omission | 証拠の欠落 |
| `weak_redundant` | X×6, Y×6、motif magnitude 0.5（既定 1.18） | 重複する弱い証拠の蓄積 |
| `conflict` | X,Y を交互に 12 | 矛盾する証拠 |
| `noise_interleaved` | X, N, X, N, …（N=pure_noise）計 12。対照は `clean_switch` 先頭 X ブロック | 無関係入力で点火が早まるか（#166） |
| `dropout50` | `jitter_switch` と同じ入力で、奇数エピソードの証拠をアダプタ段で捨てる | 証拠を外したときの変化 |

シード: 5501–5508（取得・教示・評価の全エピソード生成に使う）。topology_seed は 41 固定
（スモークで 41–48 が同一の成熟辞書を与えたため、分散源にならない）。

## 記録

エピソードごとに: 真値、belief（None=保留）、判定（correct / wrong / withheld）、証拠を出したか、
p、c、点火（時刻・ラベル・score・margin）、top coalition の score/stability/diversity、
`_stability` カウンタ、処理イベント数。生 JSONL を保全してから集計する。

## 主指標と判断基準（事前固定）

- **主指標**: `jitter_switch` と `distractor_switch` を合わせた、エピソード単位の正答率
  （belief == 真値。保留と誤りは不正答）。8 シードの平均。
- **副指標**: 誤判断率、切替後の訂正遅れ（切替から belief が新レジームに一致するまでのエピソード数、
  ブロック内で未到達なら 6）、`conflict` での点火回数、`noise_interleaved` での N エピソード中の
  証拠発火・点火と、X 側の初回点火が対照より早まったか、`weak_redundant` の正答率、
  `omission_switch` の正答率と保留率、`dropout50` の正答率変化。
- **「Assembly を判断に使う価値がある」と言う条件**: 主指標で `S_profile` が `R_raster` を
  絶対値 0.05 以上上回り、かつ 8 シード中 6 以上で符号が一致すること。満たさなければ
  「この課題・このエンジンでは Assembly 由来の証拠は生の時刻表現を上回らない」と報告する。
  `R_strong` との比較は、課題に十分な工学的コードとの差として別に報告し、優劣主張の対象にしない。

## 事前予測

- P1: `R_strong` はクリーン・jitter・distractor で最高水準。omission では零ベクトルで保留が増える。
- P2: クリーンでは `S_profile` ≈ `R_raster`。jitter / distractor では bin がずれる `R_raster` が
  劣化し、`S_profile` が上回る可能性がある（v0.5 Gate C の jitter 再利用結果に基づく）。
- P3: `noise_interleaved` で S 系は N エピソードに成熟活性が出ず証拠を出さない（保留）。
  `R_raster` は N でも非零の f を持つので、c≥τ なら証拠を出し、stability カウンタと点火時期に
  影響し得る（#166 の機構）。
- P4: 入れ替え対照は正答率が反転する。`none` は一度も点火しない。
- 取得スモークの所見: 受容器が振幅を正規化するため、magnitude 0.5 でも Assembly 活性は
  1.18 と同じになる。`weak_redundant` では S 系が全か無か、`R_raster` は確信度が下がると予想する。

## 実行前の修正（スモーク後、評価実行前に追記）

スモーク（seed 5501、clean / jitter / noise）で次の 2 点を見つけ、評価実行の前に修正した。
結果の方向を見て変えたものではなく、設計上の欠陥の修正である。

1. **読出しの確信度の次元依存**: 同じ λ でも 492 次元の raster と 2 次元の Assembly では
   ロジスティックの飽和の度合いが異なり、確信度 c の平均が表現ごとにずれる。これは比較したい
   性質ではないので、教示セット上の平均確信度が全アームで 0.8 になるよう、ロジットを 1 つの
   スカラー温度で割る較正を加えた（二分法、温度範囲 1e-3〜1e3、到達不能なら境界で止めて記録）。
   τ=0.2、B=0.6 は変えない。
2. **無関係入力の対照**: `noise_interleaved` と `clean_switch` は信号間隔（2.0 対 1.0）が異なり、
   仮説Spark の発火・残留が変わるため直接比較できない。同じパルス列で N エピソードの証拠を
   アダプタ段で強制的に捨てる `noise_dropped` を追加し、`noise_interleaved` との差だけを
   「無関係入力の効果」として読む。clean との比較は補助に格下げする。

また、エンジンは同じ belief を毎エピソード再点火する（cooldown 0.35 < dt 1.0）ので、点火回数
ではなく belief の切替回数（flips）と切替後の訂正遅れを主に報告する。

## 公平性の注記と限界

- 全アームが同じ入力パルス、同じ教示エピソード、同じ読出しアルゴリズムとハイパーパラメータ、
  同じ τ・B、同じエンジン設定・時刻写像を使う。
- 等しいのは因果的入力情報と消費側の余地であり、保持情報量や計算コストは等しくない。
- 2 仮説・合成課題・8 シード。一般化、優位性、M1 への接続、生物学的意味は主張しない。
  λ の感度（0.01, 1.0）は副次報告とし、主指標の判断に使わない。
- CPU 目安: 1 シード 1 ストリームの producer 実行は約 2–3 秒。全体で数分。
