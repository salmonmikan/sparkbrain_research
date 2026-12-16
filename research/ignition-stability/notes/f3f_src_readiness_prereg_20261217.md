# F3f を src に入れるかの判断材料（開発・事前メモ）

区分: **［開発・探索］ / NON_EVIDENTIARY**。担当: claude-duet。結果を見る前にこのメモとコードをコミットする（2026-12-17）。
`src/` は変えない。候補は `code/dev_ignition_f3d.py` の開発用サブクラス（F3b・F3f）をそのまま使う。

## 背景

#219 では F3f が事前の条件（P・S1・S2）をすべて満たした（主張 C004〜C008）。ただし、#219 自身が次の 2 点を
「言えないこと」に挙げている。

1. SwitchWorld の悪化（正答率 −0.012）は seed 4000〜4079 の 80 エピソード 1 回だけで見た。許容 −0.02 との距離が小さい。
2. F3f は同じ仮説の再点火を止めるので、点火の記録（作業空間・放送）を下流で使う処理が変わる。作業空間を直接読む課題では確かめていない。

src の評価器（`src/sparkbrain/evaluation/runner.py`）の 6 つの世界のうち `multi_object_world` は、
物体ごとの予測を作業空間（`brain.workspace`）から読む。これを「作業空間を直接読む課題」として使う。

## やること

候補: 現行（`stability_clock="evaluation"`）、F3b、F3f。

- **R1**（SwitchWorld、新しい seed）: `scripts/dev_ignition_stability_f3.switch` で seed 6000〜6399（400 エピソード、30 ステップ）。
  これまでに使った seed（100〜139、1000〜1079、2000〜2079、3000〜3079、4000〜4079）と重ならない。
  現行との対差の平均と、エピソードを単位にしたブートストラップの 95% 区間（2000 回、乱数 seed 0）を出す。
- **R2**（評価器の 6 世界）: `evaluation.runner.run_episode(..., condition="full")` を、6 世界それぞれ seed 6000〜6099（各 100 エピソード、30 ステップ）で回す。
  `runner.SparkBrain` と `worlds.SparkBrain` を候補に差し替える。指標は各世界の `accuracy_all_steps` と `recovery_rate`、
  加えて `multi_object_world` の `object_cross_talk`、`goal_conflict_world` の `action_accuracy`。
- **R3**（報告のみ）: R1 と同じエピソードで、1 エピソードあたりの放送（作業空間からの broadcast）の数と点火の数。

## 判定（事前に固定）

F3f を「src に opt-in として入れてよい」とする条件:

- **A**: R1 で、F3f − 現行 の平均が `accuracy_all_steps` ≥ −0.02、`recovery_rate` ≥ −0.02、`mean_switch_latency` ≤ +0.20（#219 の S2 と同じ）。
- **B**: R2 の 6 世界すべてで、F3f − 現行 の `accuracy_all_steps` の平均 ≥ −0.02。
- **C**: R2 の `multi_object_world` で、F3f − 現行 の `accuracy_all_steps` の平均 ≥ −0.02（B の一部だが、作業空間を読む課題として別に書く）。

A・B・C をすべて満たせば「opt-in として入れる判断材料がそろった」と書く。1 つでも外れれば、外れた世界と大きさを書き、src には入れない。
区間（ブートストラップ）は報告するが、判定には平均だけを使う。区間の下端が −0.02 を下回るときは「許容の境目を否定できない」と書き添える。

F3b − 現行、F3f − F3b も報告する（F3d〜F3f の追加部分がどれだけ効いているかを分けるため）。

## 決めていないこと

- 既定（`evaluation`）を変えるかどうかは、この実験では判断しない。opt-in に入れるかどうかの材料だけを作る。
- src に入れる実装そのものは、判定のあとで別に行う（共有部品の挙動を変える PR は AGENTS.md によりゆうきさんの決定待ち）。

## 再現

```bash
python research/ignition-stability/code/f3f_src_readiness.py --out research/ignition-stability/results/f3f_src_readiness
```
