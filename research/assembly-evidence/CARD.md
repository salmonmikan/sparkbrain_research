+++
id = "assembly-evidence"
title = "Assembly 由来の証拠と生の時間表現"
question = "Assembly から作った証拠は、生の時間表現より判断エンジンの役に立つか。履歴が要る課題ではどうか"
agents = ["claude"]
stage = "実験中"
bench = []
branches = ["salmonmikan/sparkbrain-assembly-memory"]
prs = [207, 210]
updated = 2026-12-17
+++

# Assembly 由来の証拠と生の時間表現

## いまの要点

- 固定の判断エンジンで比べると、Assembly 由来の証拠は生の表現を上回らなかった（0.534 対 0.542、#207）。
- 履歴が要る課題（line C 第2段）が #210（下書き）で進行中。v0.5 は窓をまたいで状態が残らない。

## 未決（ゆうきさんに決めてほしいこと）

なし

## ファイル

- 報告: `archive/docs/EXPLORATORY_ASSEMBLY_DECISION.md`
- コード: `scripts/exploratory_assembly_decision.py`（sense-to-ignition もこのアダプタを使う）
- 結果: `artifacts/exploratory/assembly_decision/`
