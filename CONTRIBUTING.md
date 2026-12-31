# Contributing

共通ルールは [`AGENTS.md`](AGENTS.md) にまとめています。PR を出す前に読んでください。

## PR の前に

- [ ] ブランチ名が `<名前>/<テーマID>-<中身>` になっている
- [ ] 変更が自分のテーマのフォルダの中に収まっている（他のテーマは再計算の記録・議論の追記だけ）
- [ ] 結果に生データ・シード・設定・コミットが残っている
- [ ] 主張を出したなら `claims.toml` に番号・物差し・再現コマンド・許容幅がある（線を決めていた実験は `plan`・`judged`・`line` も）
- [ ] `python tools/claims.py check` と `python tools/claims.py index --check` が通る
- [ ] `python -m pytest -q` と `python -m ruff check .` が通る
- [ ] うまくいかなかった結果（基準未達）も残している
- [ ] `bench/`・`AGENTS.md`・共有部品（`src/`）の挙動を変えるなら、本文に理由を書いた

別の担当者のレビュー・追試・承認は要りません。通常の探索 PR は、カードと実験記録を書けば管理作業は終わりです。

以前の版は [`archive/CONTRIBUTING_v0.2.1.md`](archive/CONTRIBUTING_v0.2.1.md) です。
