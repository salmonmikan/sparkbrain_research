+++
id = "ignition-stability"
title = "点火の安定度の定義"
question = "点火の安定度を、同じ競合群からの抑制だけで数える定義（F3b）にすると、#166 の点火の過敏さは消え、性能は落ちないか"
agents = ["claude"]
stage = "実験中"
bench = []
branches = ["salmonmikan/sparkbrain-stability-src"]
prs = [201, 204, 208]
updated = 2026-12-17
+++

# 点火の安定度の定義

## いまの要点

- F3b（同じ競合群からの抑制だけを安定度に数える）で #166 の欠陥は出ず、性能も落ちなかった（#204、探索段階）。
- エンジン本体に切り替えとして入れる作業が #208（下書き）で進行中。初期値は変えない。

## 未決（ゆうきさんに決めてほしいこと）

- このテーマで使う共通課題（bench）がまだない。

## ファイル

整備前のものは元の場所にあります。次に触るときに移してください。

- 報告: `archive/docs/research/ignition_event_clock_fix_*`, `archive/docs/research/ignition_stability_redefinition_*`
- コード: `scripts/dev_ignition_clock_fix.py`, `scripts/dev_ignition_clock_probes.py`, `scripts/dev_ignition_stability_f3.py`
- 結果: `artifacts/exploratory/event_clock_fix_dev/`, `artifacts/exploratory/stability_f3_dev/`, `artifacts/exploratory/stability_f3b_dev/`
