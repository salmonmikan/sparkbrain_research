# データと結果の形

## 1. 入力: 感覚の出来事の列（events.jsonl）

1行に1つの出来事。v0.5 の `SignalPulse` と同じ項目です。

```json
{"time_ms": 12.0, "channel": "touch", "magnitude": 0.8, "polarity": 1, "location": 3.0}
```

| 項目 | 型 | 意味 |
|---|---|---|
| `time_ms` | 数値 | エピソード開始からの時刻（ミリ秒） |
| `channel` | 文字列 | 感覚の種類（`touch`, `wind` など自由。課題の README で決める） |
| `magnitude` | 数値 0–1 | 強さ |
| `polarity` | 整数 1 / -1 | 向き（増える/減る） |
| `location` | 数値 | 受容面上の位置（課題ごとに範囲を決める） |

エピソードの区切りと正解ラベルは、別ファイル `episodes.jsonl` に1行1エピソードで書きます。

```json
{"episode": 0, "start_line": 0, "end_line": 41, "label": "forward", "kind": "stroke"}
```

`label` が `null` のエピソード（例: 風）は、正解がなく、証拠を出さないのが望ましい入力です。

## 2. 出力: 結果記録（result.json）

主張を出すときは、指標をこの形の JSON に書きます。`tools/claims.py recompute --run` と `--result` はこの形のファイルから値を読みます。

```json
{
  "schema": "sparkbrain-result/1",
  "theme": "sense-to-ignition",
  "task": "sense_to_ignition",
  "agent": "claude-duet",
  "command": "python research/sense-to-ignition/code/run.py --seeds 0 1 2 3 4 5 6 7",
  "commit": "bcd8279",
  "seeds": [0, 1, 2, 3, 4, 5, 6, 7],
  "config": {"block": 6},
  "metrics": {"accuracy_clean": 0.5312},
  "raw": ["research/sense-to-ignition/results/raw_rows.jsonl.gz"],
  "created": "2026-12-17T01:00:00+09:00"
}
```

必須: `schema`, `theme`, `agent`, `command`, `commit`, `seeds`, `metrics`（有限の数値1つ以上）, `raw`（エピソードごとの生データの置き場所）。
平均だけを残すのは不可です。`raw` に、同じ数字を計算し直せる生データを必ず残してください。

## 3. 指標の名前

課題の README に書いた名前だけを使います。名前は英小文字とアンダースコア（例: `accuracy_clean`）。
点火しない（保留）ことは正しい状態の一つです。保留を誤答に数えるか別に数えるかは、課題の README で決めます。
