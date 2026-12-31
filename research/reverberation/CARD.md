+++
id = "reverberation"
title = "入力が止まった後も回り続けるか"
question = "なでる刺激が終わった後も、場の発火は入力なしで続くか。続くならどれだけ続き、前の刺激の跡は次の応答に残るか（思考の仕様 草案 v0 の実験2・3）"
agents = ["claude-duet"]
stage = "実験中"
bench = ["reverberation_probe"]
branches = []
prs = [213, 217, 225, 420]
updated = 2027-01-01
+++

# 入力が止まった後も回り続けるか

## いまの要点

- 興奮のゲイン 3.0–3.5 × 全体抑制 4 の帯で、刺激の後も発火が 85–210 ms 続いてから止まる。暴走は 0 回。2 秒続く設定はなかった（C001〜C003）。
- ノイズを抜くと長く続く（ゲイン 3.0 で 790 ms）。仕様の案（ノイズが回り続けを支える）とは逆向き（C004）。
- 刺激の跡は直接届く範囲の外にも広がる（約 84 / 112 個）が、先の刺激が前向きか後ろ向きかは seed をまたいで当てられない（約 0.5、偶然と同じ）（C005, C006）。

- 4つの仕組み（疲れ・抑え込み・ゆらぎ・自己調整）を1つずつ外す比べを、新しい配線 64 通りで確かめ直した（C007〜C017、`notes/rules_20270101.md`）。9 本の線のうち 6 本に届いた。
  - 成り立った: 疲れは居すわりを防ぐ。抑え込みがないと場がもたず、強すぎると早く消える。ゆらぎは発火を長く続かせない。自己調整は発火の増えすぎを防ぐ。
  - 成り立たなかった: 「弱めると暴走が出はじめる」は立ち上げ直後だけ。「急な自己調整で静まり返る」は起きない。続く時間は 0.1〜0.2 秒より短めで、落ち着いた場では約 0.06 秒。

## 未決（ゆうきさんに決めてほしいこと）

- 共通課題 `bench/tasks/reverberation_probe` は、入力の形を割り込みに決めて候補にした（#225、2026-12-17）。採用するか。
  今の主張 C001〜C006 の指標はこのテーマの中だけのもの（`code/run.py` の `metrics_from_summary`）。採用されたら共通課題で測り直して主張を出し直す。
- 「思考」として数えるのは、広がり（直接の範囲の外の発火）か、中身が残ること（どの刺激だったか読み出せること）か。
  - 2026-12-17 ゆうきさん（通話）: 脳に照らすなら広がり寄り。ただ「何について回っているかの芯」も残したい。芯を残す方法は新テーマ [`firing-and-wiring`](../firing-and-wiring/CARD.md)（短い記憶は発火、長い記憶はつながり）で調べる。

## ファイル

実験の本体は、他のスクリプト（`scripts/dev_direction_selective_carrier.py`, `scripts/exploratory_cross_window_carrier.py`）が読み込んでいるので、元の場所に置いたままです。

- コード: `scripts/exploratory_reverberation.py`（本体）、`code/run.py`（本体を動かして `result.json` を書く）、`code/test_run.py`（手元で実行）
- テスト: `tests/test_exploratory_reverberation.py`
- 報告: `notes/reverberation_20261217.md`（要約）、`archive/docs/research/reverberation_dev_20261217.md`（全文と訂正）
- 4つの仕組みの確かめ直し: `code/rules.py`（C の写しで動かす）、`code/rules_judge.py`（線の判定）、`code/test_rules.py`（手元で実行）→ `results/rules/`
- 共通課題の参照実行: `code/bench_run.py` → `results/bench/`（形を決める前の3案の記録は `results/bench_candidates/`）
- 結果: `results/main/`（主張のもと）、`artifacts/exploratory/reverberation_dev/`（#217 時点の同じ実行）
