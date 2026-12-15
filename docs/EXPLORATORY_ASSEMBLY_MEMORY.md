# 窓外の履歴に依存する課題で、Assembly の記憶は判断に効くか — 事前メモ

状態: **事前登録メモ（評価実行前）**。EXPLORATORY / NON_EVIDENTIARY。科学的クレジットは 0。
研究ラインC の第 2 段。前段 [EXPLORATORY_ASSEMBLY_DECISION.md](EXPLORATORY_ASSEMBLY_DECISION.md)（#207）は、
現在の入力窓だけで解ける課題では Assembly 由来の証拠が生の時刻表現を上回らないことを示した。
今回は、正解が現在の窓の外にある過去の出来事に依存する課題を作り、同じ固定エンジンで比べる。

結果を主張する部分（主指標、比較の公平性、判断基準）はこのメモで先に固定する。作る・試す部分は
軽く回してよい。

## 問い

1. **持ち越し（Q1）**: 少し前の窓にあった手がかりを、後の窓での判断に使えるか。
2. **結合（Q2）**: 前の窓の文脈と今の窓の入力の組合せ（XOR 型）で正解が決まるとき、判断できるか。
3. **改訂の記憶（Q3）**: 規則が途中で反転したとき、ラインAの「矛盾で分かれる Assembly + 最近を重く
   見る読出し」（#205）は、同じ容量の生の履歴読出しより早く判断を改めるか。

いずれも、判断器（Coalition / 点火エンジン）は固定し、渡す証拠の表現だけを入れ替える。

## 実行前に分かっていること（スモーク）

- 凍結した v0.5 producer（取得後 `learn_assembly=False, learn_field=False`）は、直前の窓が X でも Y でも
  **同じ**内部パターンと類似度プロファイルを probe 窓で返す（窓間隔 220 ms と 60 ms で確認。受容器の
  slow trace τ=120 ms、gain τ=180 ms、field の settle 32 ms が窓をまたぐ状態を残さない）。つまり
  「現在の窓の Assembly 出力」だけでは、窓外の履歴は原理的に使えない。これは結果ではなく前提として記録する。
- 4 motif（X, Y, P1, P2）で取得すると成熟辞書は 3 座標になり、P1=(B,D) と P2=(D,B) は同じプロトタイプ
  `(30,41)/(0,0)` に吸収される（P1 類似度 1.0、P2 は 3 ユニットのパターンで 0.733）。probe の識別は
  類似度の差としてしか残らない。

したがって Assembly 側にも、生側と同じ容量の**明示的な履歴バッファ**を与えて比べる。問いは
「Assembly 由来の窓ごとの特徴は、履歴依存の判断の基底として生の順序コード・raster と同等以上か」になる。

## 固定するもの

- **判断エンジン**: 前段と同じ legacy `SparkBrain(BrainConfig())`、仮説Spark 2 つ + soft competition
  (−0.16)、学習なし。主解析はこれ。副解析として、ラインBの F3b（`scripts/dev_ignition_stability_f3.py`
  の `f3(competitor=True)`、同一競争群の負の抑制だけを stability に数える dev 版）でも同じ証拠列を流す。
- **producer**: `IntegratedV05Brain(V05BrainConfig(enable_prediction=False, enable_action=False))`、
  topology_seed 41。取得は X, Y, P1, P2 を巡回する 48 エピソード（学習あり）。取得後は凍結。
  Q3 の `S_revision` だけは #205 の `RevisingV05Brain`（`scripts/v05_revision_dev.py` に vendored、
  blob `d3689fff`）を `enable_prediction=True`、`AssemblyRevisionConfig(enable_contradiction_split=True,
  split_after_misses=2, readout_recency_decay=0.8, split_moves_contradictions=True)` で使う
  （ラインA #203 の post-hoc 設定と同じ）。field 学習は凍結のまま。
- **アダプタ**: 前段と同じ。決定論ロジスティック（L2 0.1、lr 0.1、300 反復、標準化 floor 0.05、
  教示平均確信度 0.8 に温度較正）、τ=0.2、B=0.6、source=観測単位、符号反転の 2 イベント。
  **証拠は判断を求めるエピソードでだけ出す**（T1/T2 は probe 窓のみ、T3 は毎エピソード）。
  オンライン読出し（Q3）は、コードごとの最近重み付き出現表（減衰 0.8、Laplace 0.5）で p を出す。
- **時刻写像**: エピソード i はエンジン時刻 t=i。producer の窓間隔は 220 ms（T2 は 60 ms も副解析）。

## 課題

チャネル: context motif X=(A,F,C), Y=(C,F,A)（既存）。probe motif P1=(B,D) offsets (0,6) ms、P2=(D,B)。
noise は既存の 9 チャネル。raster のチャネルは A,F,C,B,D + noise 9 = 14。

| 課題 | 1 試行 | 正解 | 判断点 | バッファ容量 W |
|---|---|---|---|---|
| T1 `delayed_cue` | 手がかり（X か Y）→ pure noise 1 窓 → probe P1 | 手がかりのクラス | probe 窓 | 3 窓 |
| T2 `context_probe` | 文脈（X か Y）→ probe（P1 か P2） | a if (X,P1) or (Y,P2) else b | probe 窓 | 2 窓 |
| T3 `rule_reversal` | 1 窓（X か Y） | 規則 1: X→a, Y→b。8 エピソードごとに反転 | 毎窓 | 1 窓（現在のみ） |

- T1: 6 ブロック × 4 試行（72 窓、24 判断）。ブロックごとに手がかりクラスを X, Y, X, … と交互。
- T2: 6 ブロック × 4 試行（48 窓、24 判断）。ブロックの正解を a, b, a, … と交互にし、ブロック内で文脈を
  X, Y, X, Y と交互にする（正解 a: (X,P1),(Y,P2),(X,P1),(Y,P2)。正解 b: (X,P2),(Y,P1),…）。
  文脈だけ、または probe だけを見るアームは、ブロック内で一貫した証拠を出せない。
- T3: 32 窓、X/Y 交互。規則は 8 窓ごとに反転（規則 1, 2, 1, 2）。教示は規則 1 の 16 窓のみ。
  オンライン読出しと `S_revision` は、各窓の判断後に正解（outcome ラベル）を受け取って更新する。
  固定ロジスティックのアームは更新しない。
- 教示: T1 は 24 試行（手がかり交互）、T2 は 32 試行（4 組合せ × 8）、T3 は 16 窓。すべて取得後・
  評価前に新規生成し、評価ストリームの seed とは分ける。
- 生の履歴バッファは「直近 W 窓の窓ごとの特徴の連結」。結合版は「最古の窓（手がかり/文脈）の特徴 ⊗
  現在の窓の特徴」の外積。Assembly 側も同じ構成にする。

## アーム

| アーム | 窓ごとの特徴 | 履歴 | 読出し | 課題 |
|---|---|---|---|---|
| `S_native_now` | #182 export（最強成熟活性 1 つ） | なし | 固定ロジ | T1, T2, T3 |
| `S_profile_now` | 成熟プロトタイプへの類似度プロファイル | なし | 固定ロジ | T1, T2 |
| `S_profile_hist_lin` | 類似度プロファイル | W 窓連結 | 固定ロジ | T1, T2 |
| `S_profile_hist_conj` | 類似度プロファイル | 外積 | 固定ロジ | T1, T2 |
| `R_now` | 順序コード（A/C 順、B/D 順の 4 次元 one-hot） | なし | 固定ロジ | T1, T2 |
| `R_hist_lin` | 順序コード | W 窓連結 | 固定ロジ | T1, T2 |
| `R_hist_conj` | 順序コード | 外積 | 固定ロジ | T1, T2 |
| `R_raster_hist_lin` | 生 raster（14ch × 41bin） | W 窓連結 | 固定ロジ | T1, T2 |
| `R_strong` | 順序コード | なし | 固定ロジ | T3 |
| `R_strong_online` | 順序コード | なし | 最近重み付き表（0.8） | T3 |
| `S_revision` | RevisingV05Brain の native 予測（表の割合を p に） | Assembly 内部 | #205 の読出し（0.8、split） | T3 |
| `*_swap` | `R_hist_conj_swap`（T1, T2）、`R_strong_online_swap`（T3）: 教示/フィードバックのラベルを反転 | | | |
| `none` | 証拠なし | | | 全部 |

## 記録

エピソードごとに: 課題、ブロック、試行内位置、真値、判断点か、belief、判定（correct / wrong / withheld）、
証拠を出したか、p、確信度、点火、top coalition、stability カウンタ、特徴（バッファ含む）。
T3 は加えて、`S_revision` の split 回数と予測表、オンライン表の状態を記録する。生 JSONL を保全してから集計する。

## 主指標と判断基準（事前固定）

- **Q1**: T1 の判断点正答率、`S_profile_hist_lin` 対 `R_hist_lin`（同容量・同読出し）。
- **Q2**: T2 の判断点正答率、`S_profile_hist_conj` 対 `R_hist_conj`。
- **Q3**: T3 の最初の反転以降（窓 8〜31）の正答率、`S_revision` 対 `R_strong_online`。併せて
  `S_revision` 対 `S_native_now`（固定）で「改訂の記憶」の寄与を見る。
- 「記憶が判断に効く条件が見つかった」と言う条件: Q1〜Q3 のいずれかで Assembly 側が対照を絶対値 0.05
  以上上回り、8 シード中 6 以上で符号が一致すること。逆方向に同じ基準を満たせば「Assembly 基底は生の
  コードに劣る」と報告する。どちらでもなければ同等。
- 副指標: 誤判断率、保留率、証拠発火率、初回遅れと切替後の訂正遅れ（真値の実際の切替点のみ）、
  T3 の反転後に belief が新規則へ一致するまでの窓数、F3b エンジンでの同じ表、T2 窓間隔 60 ms。
- シード: 5501–5508。8 シード平均で判断する。

## 事前予測

- P1: `S_native_now`、`S_profile_now`、`R_now` は T1・T2 でチャンス（約 0.5 以下）。凍結 producer が
  窓をまたぐ状態を持たないことはスモークで確認済み。
- P2: `R_hist_lin` は T1 を解き、T2（XOR）は解けない。`R_hist_conj` は T2 を解く。
- P3: `S_profile_hist_*` は、P1/P2 の辞書吸収（1.0 対 0.733）のぶん `R_hist_*` より劣る可能性がある。
  標準化後に分離できれば同等。
- P4: T3 で固定ロジスティックは反転後に系統的に誤る。オンライン読出しは数窓で回復する。
  `S_revision` は native 最強活性の保留（未成熟候補の横取り）を引き継ぐので、`R_strong_online` より
  発火率が下がり得る。split が起きれば、反転後の新規則が新 Assembly に乗る。
- P5: 入れ替え対照は正答率が反転し、`none` は点火しない。

## 公平性の注記と限界

- 全アームが同じ入力パルス、同じ教示、同じ読出しアルゴリズムと較正、同じ τ・B、同じエンジン・時刻写像。
  履歴バッファの容量 W と構成（連結・外積）も同じ。
- 等しいのは因果的入力アクセスと消費側の余地であり、保持情報量・計算コストは等しくない。
- `S_revision` は読出しがオンライン更新される点で固定ロジのアームと異なるため、同じく更新される
  `R_strong_online` と対にして比べる。
- 2 仮説、合成課題、8 シード。一般化・優位性・M1 接続・生物学的意味は主張しない。F3b は dev 版であり、
  src に入った版での再実行は別途行う。
- CPU 目安: producer pass は 1 つ約 5 秒。合計 40 pass 前後、数分。
