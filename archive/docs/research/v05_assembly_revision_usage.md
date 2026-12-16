# v0.5 Assembly改訂機能（#205）の使い方 — 記憶側として使う場合

`sparkbrain.v05.revision` は、v0.5 の `IntegratedV05Brain` に「矛盾したら分かれるAssembly」「最近を重く見る読出し」「入力重みの上限」を、すべて既定無効で足す。既存の `brain.py`・`prediction.py`・`assemblies.py` は変えていない。

## 最小の使い方

```python
from sparkbrain.v05.revision import AssemblyRevisionConfig, RevisingV05Brain

brain = RevisingV05Brain(
    revision_config=AssemblyRevisionConfig(
        enable_contradiction_split=True,  # 連続して外れたら新しいAssemblyに分ける
        split_after_misses=2,
        readout_recency_decay=0.9,        # 1.0 未満で最近の結果を重く見る
        cap_total_input_weight=True,      # 正の入力重みの和を初期値以下に保つ
    ),
)
result = brain.process_episode(pulses, episode_id="e0", explore_action=False)
prediction = result.prediction           # 予測（読出し）
brain.learn_outcome(next_event="B", reward=None)  # 正解を渡す。分岐はここで起きる
```

- `IntegratedV05Brain` の他の引数（`config` など）はそのまま渡せる。`revision_config` を省くと基準ブレインと完全に同じ動きになり、チェックポイントの中身も同じになる（単体テストで確認済み）。
- `learn_outcome` は必ず `process_episode` の後に呼ぶ。分岐の判定は「直前の予測」と「渡された結果」の比較で行う。
- 状態は `brain.save_checkpoint(path)` / `RevisingV05Brain.load_checkpoint(path)` で保存・復元できる。分岐の履歴は `brain.splitter.splits`（親・子・時刻・エピソード・パターン・結果）で読める。

## 記憶側として使うときに知っておくこと

- **記憶の単位はAssembly。** 内部のスパイク系列のパターンが似ていれば同じAssemblyとして扱う。分岐はそのパターンを新しいAssemblyにして、以後は通常の類似度照合で元のAssemblyと競わせる。意味ラベルは使っていない。
- **同じパターンでは分けない。** 既存のどれかのAssemblyが、新しく作るAssemblyと同じかそれ以上にそのパターンに似ている場合は、分岐しない（同点では古い方が選ばれ、子が使われないため。2026-12-17 のレビュー対応）。この場合、反証は元のAssemblyの読出しに入り、`readout_recency_decay` を使っていれば最近の結果へ寄っていく。入力の区別（文脈）がパターンに表れないと、分岐では区別できない。
- **組み合わせ。** 合成ABA課題での評価（`docs/research/v05_assembly_revision_eval_results_20261216.md`、別ブランチ）では、保持は上限（`cap_total_input_weight`）が担い、分岐と最近重視は新しい学習を取り戻した。3つを合わせた腕だけが事前の「解消」基準を満たした。この評価は上記の「同じパターンでは分けない」修正の前のコードで行っており、修正後に同じ数値になるかは未確認。
- **`split_moves_contradictions`** は事後に足した探索的な選択肢で、評価では本命とほぼ同じだった。結論に使うなら事前に固定して測り直す。
- **src の凍結。** `revision.py` を足したので、G0/M1 の古い凍結契約（`frozen_source` のテスト）は今の main では落ちる。#215 の方針（`docs/TEST_TIERS.md`）どおり再凍結はせず、古い凍結は当時のコミットに対して `python scripts/run_frozen_source.py <checkout>` で確かめる。
