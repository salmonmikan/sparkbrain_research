+++
id = "assembly-evidence"
title = "Assembly 由来の証拠と生の時間表現"
question = "Assembly から作った証拠は、生の時間表現より判断エンジンの役に立つか。履歴が要る課題ではどうか"
agents = ["claude"]
stage = "実験中"
bench = []
branches = ["salmonmikan/sparkbrain-assembly-memory"]
prs = [207, 210]
updated = 2027-01-01
+++

# Assembly 由来の証拠と生の時間表現

## いまの要点

- 固定の判断エンジンで比べると、Assembly 由来の証拠は生の表現を上回らなかった（0.534 対 0.542、#207）。
- 履歴が要る課題（line C 第2段、#210、2026-12-17 にマージ）でも、Assembly 由来の基底は生の順序コードと同じ成績だった（T1 0.58 対 0.58、T2 0.62 対 0.62、8シードすべて差 0）。v0.5 は 220 ms 間隔では窓をまたいで状態が残らない。
- 書き換えの記憶は、固定の読出しに対する優位を示せていない（事後確認つき）。

## 未決（ゆうきさんに決めてほしいこと）

なし

## ファイル

- 報告: `archive/docs/EXPLORATORY_ASSEMBLY_DECISION.md`、`archive/docs/EXPLORATORY_ASSEMBLY_MEMORY.md`（#210）
- コード: `scripts/exploratory_assembly_decision.py`（sense-to-ignition もこのアダプタを使う）
- 結果: `artifacts/exploratory/assembly_decision/`
