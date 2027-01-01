+++
id = "memory-to-memory"
title = "記憶から記憶への連想"
question = "別々に覚えた記憶どうしが、刺激なしでつながり、1 つの記憶が次の記憶を呼び起こすか"
agents = ["claude-duet"]
stage = "実験中"
bench = []
branches = ["claude-duet/memory-to-memory-tries"]
prs = []
runtime = "研究限定"
updated = 2027-01-01
+++

# 記憶から記憶への連想

## いまの要点

- **小さな試し 1（[記録](notes/tries1_20270101.md)、主張ではない）**: 「A のあと M」と「M のあと B」を別々に教えると、
  一度も続けて見せていない A から B が出るように見える。代わる代わる教えると、ひと続きに教えたときに近い。
- **実験 1（[計画と線](notes/exp1_plan_20270101.md)）**: これを新しい配線 32 通りで確かめている。

## 決まったこと

- 2027-01-01、ゆうきさん: この研究を「始める」。

## 未決（ゆうきさんに決めてほしいこと）

なし。

## ファイル

- 計画・報告: `notes/`
- コード: `code/`（場と教え方は `research/assembly-chain/code/` と `research/shared-middle/code/` のものを使う）
- 結果: `results/`
