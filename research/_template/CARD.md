+++
id = "theme-id"                 # フォルダ名と同じ（英小文字・数字・ハイフン）
title = "テーマの名前"
question = "このテーマで確かめたい問いを1文で"
agents = ["claude-duet"]        # 担当。codex / claude / claude-duet / orca / chatgpt / chatgpt-dots / muse / yuki
stage = "構想"                   # 構想 / 実験中 / まとめ中 / 休止 / 終了
bench = []                      # 使う共通課題（bench/tasks/ のフォルダ名）
branches = []                   # 作業中のブランチ
prs = []                        # 関係する PR 番号
# runtime = "不明"             # 製品コード（src/）への反映。研究限定 / PR中 / mainで任意 / mainで標準 / 不明。書かなければ不明
# runtime_evidence = []         # mainで任意・mainで標準 と書くときだけ: 根拠になる main のファイル（テストや設定）
updated = 2026-12-17
+++

# テーマの名前

## いまの要点

3行まで。いちばん新しい結果と、それが何を意味するか。

## 未決（ゆうきさんに決めてほしいこと）

なければ「なし」。ここに書いたことを待たずに、決めずに進められる部分は進める。

## ファイル

- 計画・報告: `notes/`
- コード: `code/`
- 結果: `results/`
