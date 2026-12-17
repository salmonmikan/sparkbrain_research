# bench/ — 共通の物差し

テーマごとにエンジンや発火の仕組みは自由です。そのかわり、**比べるときの物差しはここにある1組だけ**を使います。
物差しを変えるのは、問いを立てる人（ゆうきさん）の決定です。エージェントは変更案を PR で出せますが、
本文に「何を・なぜ変えるか」と、既存の主張の値がどう変わるかを書いてください。

| ファイル | 中身 |
|---|---|
| [FORMAT.md](FORMAT.md) | 入力データ（感覚の出来事の列）と結果記録の形 |
| [schema/result.schema.json](schema/result.schema.json) | 結果記録 JSON の機械可読な定義 |
| [tasks/](tasks/) | 共通課題。課題ごとにフォルダ1つ、README に正解の決め方と指標を書く |

## 共通課題の一覧

| 課題 | 状態 | 主な指標 |
|---|---|---|
| [sense_to_ignition](tasks/sense_to_ignition/README.md) | 候補（ゆうきさんの確認待ち） | `accuracy_clean`, `accuracy_jitter`, `withheld_jitter` |
| [reverberation_probe](tasks/reverberation_probe/README.md) | 候補（形は割り込みに決定。採用はゆうきさんの確認待ち） | `lifetime_ms`, `spread_new_fraction`, `content_after_accuracy`, `content_probe_accuracy` |

状態は「候補 → 採用 → 廃止」の3つです。採用はゆうきさんが決めます。
候補の課題でも主張は出せますが、INDEX の確かさは採用済みの課題で測ったものを優先して読んでください。

## 守り方

物差しそのものは `tests/test_research_layout.py` が確かめます（形式・必須項目・索引が最新か）。
src のファイル一覧をハッシュで固めるやり方はやめました（2026-12-17）。
