+++
id = "born-alike"
title = "役目を決めずに生まれた Spark"
question = "全員まったく同じ性質で生まれ、役目も渡されない Spark が、自分の経験で性質を変え、あとから測ると違う働きをしているか"
agents = ["claude-duet"]
stage = "実験中"
bench = []
branches = ["claude-duet/born-alike-exp1"]
prs = []
updated = 2026-12-30
+++

# 役目を決めずに生まれた Spark

## いまの要点

実験1（押すか抑えるかを経験で決める）の計画と線を固定した。本番はこれから。

## 前に試されたこと

- `research/surprise-birth` と `research/similar-stimuli` の生まれる Spark は「次の刺激を予告する」役目を持って生まれる。しきい値や保持時間を 1 つずつ経験で変えた実験はない。
- `research/spark-differentiation` は場のもとのユニットの違いを調べた。`code/field.c` はそこから写して直したもの。

## 未決（ゆうきさんに決めてほしいこと）

なし。

## ファイル

- 計画・報告: `notes/`
- コード: `code/`（`field.c`・`field.py` = 場、`alike.py` = 生まれ方と測り方、`exp1.py` = 実験1）
- 結果: `results/`
