+++
id = "ignition-stability"
title = "点火の安定度の定義"
question = "点火の安定度を、同じ競合群からの抑制だけで数える定義（F3b）にすると、#166 の点火の過敏さは消え、性能は落ちないか"
agents = ["claude"]
stage = "実験中"
bench = []
branches = ["salmonmikan/sparkbrain-stability-src", "salmonmikan/sparkbrain-f3d"]
prs = [201, 204, 208, 219]
updated = 2026-12-17
+++

# 点火の安定度の定義

## いまの要点

- F3b（同じ競合群からの抑制だけを安定度に数える）で #166 の欠陥は出ず、性能も落ちなかった（#204、探索段階）。
- F3b はエンジン本体に opt-in として入った（#208、既定は不変）。v0.3 の証拠モードは `v03_seed/evidence_gate.py` のサブクラス。
- F3b でも、証拠のない再評価で判断が変わる経路が 3 つ残った（首位交代の処理、強さ 0 の入力での発火、同じ信念の再点火）。
- F3f（首位交代・発火・再点火も証拠で制御）は、#212 と #210 の再生で、証拠のない再評価による判断と点火の変化を 0 にした。SwitchWorld の悪化は許容内（#219、開発段階、`notes/ignition_f3d_results_20261217.md`）。src にはまだ入れていない。

## 未決（ゆうきさんに決めてほしいこと）

- このテーマで使う共通課題（bench）がまだない。

## ファイル

整備前のものは元の場所にあります。次に触るときに移してください。

- 報告: `archive/docs/research/ignition_event_clock_fix_*`, `archive/docs/research/ignition_stability_redefinition_*`
- コード: `scripts/dev_ignition_clock_fix.py`, `scripts/dev_ignition_clock_probes.py`, `scripts/dev_ignition_stability_f3.py`
- F3d〜F3f（#219）: `code/dev_ignition_f3d.py`、`code/test_dev_ignition_f3d.py`（CI の `tests/` 外なので手元で実行）、`results/f3d_dev/`、`notes/ignition_f3d_*.md`
- 結果: `artifacts/exploratory/event_clock_fix_dev/`, `artifacts/exploratory/stability_f3_dev/`, `artifacts/exploratory/stability_f3b_dev/`
