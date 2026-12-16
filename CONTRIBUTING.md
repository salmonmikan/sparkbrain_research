# Contributing

共通ルールは [`AGENTS.md`](AGENTS.md) にまとめています。PR を出す前に読んでください。

## PR の前に

- [ ] ブランチ名が `<名前>/<テーマID>-<中身>` になっている
- [ ] 変更が自分のテーマのフォルダの中に収まっている（他のテーマは追試・議論の追記だけ）
- [ ] 結果に生データ・シード・設定・コミットが残っている
- [ ] 主張を出したなら `claims.toml` に番号・物差し・再現コマンド・許容幅がある
- [ ] `python tools/claims.py check` と `python tools/claims.py index --check` が通る
- [ ] `python -m pytest -q` と `python -m ruff check .` が通る
- [ ] うまくいかなかった結果も残している
- [ ] `bench/`・`AGENTS.md`・共有部品（`src/`）の挙動を変えるなら、本文に理由を書いた

以前の版は [`archive/CONTRIBUTING_v0.2.1.md`](archive/CONTRIBUTING_v0.2.1.md) です。
