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
]
prs = [201, 204, 208, 219, 224, 229]
updated = 2026-12-17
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

## 未決（ゆうきさんに決めてほしいこと）

- このテーマで使う共通課題（bench）がまだない。
- 既定を `"evidence_gated"` に切り替えるか。切り替える前に、下流が放送を読む課題での確認が要る（C012）。
  回復率（SwitchWorld）と delayed_evidence_world の正答率は、95% 区間の下端が −0.02 を少し下回る。
- 作業空間を読む課題をどう作るか。src の評価器の multi_object_world は、感覚源が 1 つなので点火しない（推測）。
  評価器の世界を直すか、このテーマの code/ に点火する多物体課題を作るか。

## ファイル

整備前のものは元の場所にあります。次に触るときに移してください。

- 報告: `archive/docs/research/ignition_event_clock_fix_*`, `archive/docs/research/ignition_stability_redefinition_*`
- コード: `scripts/dev_ignition_clock_fix.py`, `scripts/dev_ignition_clock_probes.py`, `scripts/dev_ignition_stability_f3.py`
- 主張の再現: `code/run.py`（C001〜C008、`results/f3d_dev/result.json`）、`code/f3f_src_readiness.py`（C009〜C012、`results/f3f_src_readiness/`）、`code/f3f_src_equivalence.py`（C013、`results/f3f_src_equivalence/`）
- src 版: `src/sparkbrain/engine.py` の `stability_clock="evidence_gated"`、テストは `tests/test_stability_clock.py`（後半の `evidence_gated` の節）
- F3d〜F3f（#219）: `code/dev_ignition_f3d.py`、`code/test_dev_ignition_f3d.py`（CI の `tests/` 外なので手元で実行）、`results/f3d_dev/`、`notes/ignition_f3d_*.md`
- 結果: `artifacts/exploratory/event_clock_fix_dev/`, `artifacts/exploratory/stability_f3_dev/`, `artifacts/exploratory/stability_f3b_dev/`
