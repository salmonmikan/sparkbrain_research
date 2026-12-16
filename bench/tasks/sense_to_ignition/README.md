# 共通課題（候補）: sense_to_ignition — なでる向きから点火まで

状態: **候補**（ゆうきさんの採用待ち）。元になった研究: [research/sense-to-ignition](../../../research/sense-to-ignition/CARD.md)

## 問い

16個の受容器が並んだ「皮膚」を前向き・後ろ向きになでる入力を流したとき、
仮説 `forward` / `backward` のどちらが正しく点火するか。向きが途中で切り替わったら、どれだけ早く乗り換えられるか。

## 入力（今の参照実装）

`scripts/exploratory_sense_to_ignition.py` の刺激と並び（#212）。seed 0–7。

- `clean_switch`: 前6・後6・前6・後6（ずれなし）
- `jitter_switch`: 同じ並びで、時刻 ±0.5 ms・位置 ±0.3・ノイズ7個
- `wind_interleaved`: なでるたびに風を1回はさむ（風に正解はない）

`bench/FORMAT.md` の events.jsonl / episodes.jsonl に書き出す作業は、まだしていません（採用時に行う）。

## 指標

| 名前 | 意味 |
|---|---|
| `accuracy_clean` | `clean_switch` の全エピソードのうち、正しい仮説が点火した割合 |
| `accuracy_jitter` | `jitter_switch` での同じ割合 |
| `withheld_jitter` | `jitter_switch` で点火しなかった（保留した）割合 |
| `correction_latency` | 向きが切り替わってから正しい仮説が点火するまでのエピソード数 |
| `wind_emits` | 風12回のうち、証拠を出してしまった回数（少ないほどよい） |

保留は誤答に数えず、別の指標で見ます。

## 今の基準値（#212、8 seed 平均、探索段階の値）

| 経路 | accuracy_clean | accuracy_jitter |
|---|---:|---:|
| Assembly 由来（S_profile） | 0.5312 | 0.3854 |
| 生の発火データ（R_raster） | 0.5417 | 0.5260 |
