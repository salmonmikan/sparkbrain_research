# 共通課題を決める前の参照実行（記録として残す）

PR #225 で reverberation_probe の入力の形を3つ出したときの参照実行です（`summary.json` に3つの形すべての値）。
ゆうきさんが 2026-12-17 に「割り込み」（`cut_in`）を選んだので、課題の入力は割り込みだけになりました。

- 割り込みの結果は `../bench/` に取り直しました。発火は1つ残らずこのときと同じでした。
- 余韻だけ（`afterglow`）と流れ（`stream`）は、選ばれなかった形の記録です。今の `code/bench_run.py` では作り直せません。
  作り直すときは、PR #225 の途中のコミット 75f53df（PR の Commits から見られる）の `bench/tasks/reverberation_probe/make_inputs.py` と `code/bench_run.py` を使ってください。
