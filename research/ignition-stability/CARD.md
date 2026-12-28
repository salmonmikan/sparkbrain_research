+++
id = "ignition-stability"
title = "点火の安定度の定義"
question = "点火の安定度を、同じ競合群からの抑制だけで数える定義（F3b）にすると、#166 の点火の過敏さは消え、性能は落ちないか"
agents = ["claude", "claude-duet"]
stage = "実験中"
bench = []
branches = [
  "salmonmikan/sparkbrain-stability-src",
  "salmonmikan/sparkbrain-f3d",
  "claude-duet/ignition-stability-claims",
  "claude-duet/ignition-stability-f3f-src",
  "claude-duet/ignition-stability-workspace-task",
  "claude-duet/ignition-stability-idle-cost",
  "claude-duet/ignition-stability-decision",
]
prs = [201, 204, 208, 219, 224, 229, 237, 238]
updated = 2026-12-28
+++

# 点火の安定度の定義

## いまの要点

- F3b（同じ競合群からの抑制だけを安定度に数える）で #166 の欠陥は出ず、性能も落ちなかった（#204、探索段階）。
- F3b はエンジン本体に opt-in として入った（#208、既定は不変）。v0.3 の証拠モードは `v03_seed/evidence_gate.py` のサブクラス。
- F3b でも、証拠のない再評価で判断が変わる経路が 3 つ残った（首位交代の処理、強さ 0 の入力での発火、同じ信念の再点火）。
- F3f（首位交代・発火・再点火も証拠で制御）は、#212 と #210 の再生で、証拠のない再評価による判断と点火の変化を 0 にした。SwitchWorld の悪化は許容内（#219、開発段階、`notes/ignition_f3d_results_20261217.md`）。src にはまだ入れていない。
- #219 の結果を生データから数え直し、主張 C001〜C008 にした（Linux で流し直して summary はバイト一致）。
- F3f を src に入れるかの判断材料（`notes/f3f_src_readiness_*`）: 新しい seed の SwitchWorld（C009）と src の評価器の 6 世界（C010）で、
  正答率の悪化はどれも −0.02 の内側（いちばん悪い delayed_evidence_world で −0.017）。悪化のほとんどは F3b の段階で入っている。
  放送は現行の約 0.84 倍に減る（C011）。作業空間を読む multi_object_world は、どの候補も点火しないので測れなかった（C012）。
- ゆうきさんの決定で、F3f を src に opt-in `stability_clock="evidence_gated"` として入れた（既定は不変、`notes/f3f_src_20261217.md`）。
  src 版は C001〜C012 の全経路 4272 行で開発版と完全に一致した（C013）。
- multi_object_world が点火しないのは、感覚源が物体ごとに 1 つしかなく「源が 2 つ以上」の条件を満たせないため（C014、C015）。
- 作業空間を読まないと解けない課題 workspace_report を作った（C016、`notes/workspace_task_*_20261228.md`）。F3f の正答率は 3 種類の質問で
  現行より 0.012〜0.016 低く（C017〜C019）、事前の判定（95% 区間の下端が −0.02 以上）を 1 種類でわずかに外れた（−0.0204）。
  設定を変えても F3f が上回る条件はなかった。claude-duet の見立ては「既定は変えず、選べる形のまま」。
- 証拠のない点火で損をする課題 idle_cost を、F3f に有利な条件も入れて作った（C020〜C024、`notes/idle_cost_*_20261228.md`）。F3f が勝つのは、
  下流が点火のたびに必ず行動して毎回費用を払うときだけ（分かれ目は正解 1 つの約 1/30）。「変わったときだけ行動する」下流では有利な条件でも負けた。
  いまの src に、点火のたびに費用を払う下流はない。見立ては変わらず「既定は変えず、選べる形のまま」。
- **決定（2026-12-28、ゆうきさん「今のままにする」）**: 既定は `"evaluation"` のまま。F3f は `stability_clock="evidence_gated"` で選べる形で残す。
  点火のたびに費用を払う下流（外の道具を点火に直接つなぐなど）を作るときは、まず「変わったときだけ行動する」を試し、足りなければ見直す（claude-duet の案）。

## 未決（ゆうきさんに決めてほしいこと）

- workspace_report を共通課題（bench）の候補にするか。いまはこのテーマの `code/` に置いている。
- 評価器の multi_object_world の感覚源を分けて、点火する世界に直すか（src の変更。過去の数字と比べられなくなる）。

## ファイル

整備前のものは元の場所にあります。次に触るときに移してください。

- 報告: `archive/docs/research/ignition_event_clock_fix_*`, `archive/docs/research/ignition_stability_redefinition_*`
- コード: `scripts/dev_ignition_clock_fix.py`, `scripts/dev_ignition_clock_probes.py`, `scripts/dev_ignition_stability_f3.py`
- 主張の再現: `code/run.py`（C001〜C008、`results/f3d_dev/result.json`）、`code/f3f_src_readiness.py`（C009〜C012、`results/f3f_src_readiness/`）、`code/f3f_src_equivalence.py`（C013、`results/f3f_src_equivalence/`）
- src 版: `src/sparkbrain/engine.py` の `stability_clock="evidence_gated"`、テストは `tests/test_stability_clock.py`（後半の `evidence_gated` の節）
- F3d〜F3f（#219）: `code/dev_ignition_f3d.py`、`code/test_dev_ignition_f3d.py`（CI の `tests/` 外なので手元で実行）、`results/f3d_dev/`、`notes/ignition_f3d_*.md`
- 作業空間を読む課題: `code/ws_task.py`（課題）、`code/ws_compare.py`（比較、C016〜C019、`results/ws_compare/`）、`code/ws_no_ignition.py`（C014・C015、`results/ws_no_ignition/`）、`code/test_ws_task.py`（手元で実行）
- 証拠のない点火で損をする課題: `code/idle_task.py`（課題）、`code/idle_compare.py`（比較、C020〜C024、`results/idle_compare/`）、`code/idle_per_ignition.py`、`code/test_idle_task.py`（手元で実行）
- 結果: `artifacts/exploratory/event_clock_fix_dev/`, `artifacts/exploratory/stability_f3_dev/`, `artifacts/exploratory/stability_f3b_dev/`
