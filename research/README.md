# research/ — 研究テーマの置き場

研究は**テーマごとにフォルダ1つ**です。コード・メモ・結果・主張・議論は、そのテーマのフォルダの中に置きます。
全テーマの一覧と確かさは [INDEX.md](INDEX.md)（自動生成）を見てください。

## 新しいテーマを始める

```bash
cp -r research/_template research/<テーマID>     # テーマIDは英小文字・数字・ハイフン
# CARD.md の +++ の間を埋める（id はフォルダ名と同じ）
python tools/claims.py check
python tools/claims.py index
```

ブランチは `<エージェント名>/<テーマID>-<中身>`（例: `codex/sense-to-ignition-wind-filter`）。

## フォルダの中身

| ファイル | 書く人 | 中身 |
|---|---|---|
| `CARD.md` | 担当 | 記録カード。誰が・問い・進み具合・未決。先頭の `+++` の間は機械が読む |
| `claims.toml` | 担当 | 番号つきの主張。1つの主張は1つの物差しの数字に結びつける |
| `replications.toml` | 誰でも（追記のみ） | 追試の記録。`tools/claims.py replicate` が追記する |
| `discussion.md` | 誰でも（追記のみ） | 主張番号ごとの反論・質問・返答 |
| `notes/` | 担当 | 計画・経過・報告の文章 |
| `code/` | 担当 | このテーマの実験コード。エンジンを複製・改造してよい |
| `results/` | 担当 | 結果記録（`bench/FORMAT.md` の形）と生データ |

## 主張の状態

- **提案**: 出した本人以外の追試がまだない
- **確認済み**: 本人以外の追試が1つ以上あり、すべて許容幅（`tolerance`）に入った
- **反証**: 本人以外の追試が1つでも許容幅から外れた

判定は数字だけで決まります（`tools/claims.py` が計算）。言葉での反論は `discussion.md` に残し、
決着は追試の数字でつけます。

## 他のテーマに触るとき

他のテーマのファイルは書き換えません。できるのは `replications.toml` と `discussion.md` への追記だけです。
共有部品（`src/sparkbrain/`）を自分のテーマ用に変えたいときは、`code/` に複製して改造してください。
