+++
id = "sense-to-ignition"
title = "感覚から点火まで"
question = "皮膚をなでるような感覚入力から、Spark の仮説の点火までが一続きに動くか。Assembly 由来の証拠は生の発火データより役に立つか"
agents = ["claude-duet"]
stage = "実験中"
bench = ["sense_to_ignition"]
branches = []
prs = [211, 212, 217]
updated = 2026-12-17
+++

# 感覚から点火まで

## いまの要点

- なでる入力から、受容器 → Assembly → 証拠 → 仮説 Spark の点火まで、手を入れずにつながった（#212）。
- 正答率は Assembly 由来（0.53）と生の発火データ（0.54）でほぼ同じ。上限はエンジンの慣性で決まっている。
- 位置 ±0.3 のずれで Assembly 経路だけが崩れる（生データ側は位置を丸めるので公平な比較ではない）。風は #217 で対照を直し、風の証拠を残しても正答率は下がらない（0.61 vs 0.54）。

## 未決（ゆうきさんに決めてほしいこと）

- `bench/tasks/sense_to_ignition` をこのまま共通課題として採用するか。

## ファイル

整備前（2026-12-16）に作ったものは、まだ元の場所にあります。次にこのテーマを触るときに `notes/` `code/` `results/` へ移してください。

- 報告: `archive/docs/research/somatosensory_input_dev_20261216.md`, `archive/docs/research/sense_to_ignition_dev_20261217.md`
- コード: `scripts/exploratory_somatosensory.py`, `scripts/somatosensory_worlds.py`, `scripts/exploratory_sense_to_ignition.py`
- テスト: `tests/test_exploratory_somatosensory.py`, `tests/test_exploratory_sense_to_ignition.py`
- 結果: `artifacts/exploratory/somatosensory_dev/`, `artifacts/exploratory/sense_to_ignition_dev/`
- 関連する仕様の草案: 「SparkBrain 思考の仕様（草案 v0）」（ゆうきさんとの会話で作成。リポジトリ外）
