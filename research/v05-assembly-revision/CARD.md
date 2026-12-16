+++
id = "v05-assembly-revision"
title = "v0.5 の Assembly の書き換え"
question = "矛盾した入力で Assembly を分け、最近の入力を重く読むと、覚えたことを保ったまま新しく学べるか"
agents = ["claude"]
stage = "実験中"
bench = []
branches = ["feat/v05-assembly-revision", "salmonmikan/sparkbrain-v05-aba"]
prs = [203, 205]
updated = 2026-12-17
+++

# v0.5 の Assembly の書き換え

## いまの要点

- 矛盾分岐・最近重視・入力重みの上限を、切り替えで入れる案（#205）と、その探索（#203、下書き）がある。
- #205 は src のハッシュ固定のためにかけ直しのコミットが要った。固定は 2026-12-17 にやめたので、かけ直し部分は不要になる見込み。

## 未決（ゆうきさんに決めてほしいこと）

なし

## ファイル

まだ main に入っていません（#203, #205 のブランチ上）。
