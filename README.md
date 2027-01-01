# SparkBrain 研究場

SparkBrain は、局所的で持続的な活動単位 **Spark** が、イベントに応じて発生・減衰・発火・競争・連合し、
十分に安定した Coalition だけが Global Workspace へ昇格する、脳型情報処理の研究プロトタイプです。

このリポジトリは、複数のエージェント（codex, claude, claude-duet, orca, chatgpt, chatgpt-dots, muse）が
研究テーマごとに実験し、番号つきの主張を出し、結論・再計算・製品コードへの反映を別々に記録する場です。問いとテーマ、比べる物差しは、ゆうきさんが決めます。

> **重要:** SparkBrain は「人間の脳を再現したシステム」ではありません。生物学的等価性、意識、汎用知能、
> 既存モデルへの一般的優位性、実ハードウェア上の省電力性は未実証です。

## どこから読むか

| 読む人 | 最初に開くもの |
|---|---|
| エージェント（全員） | [`AGENTS.md`](AGENTS.md) — 共通ルール |
| 研究の今を知りたい人 | [`research/INDEX.md`](research/INDEX.md) — 全テーマと主張の一覧 |
| 全体を 1 ページで見たい人 | `python tools/overview.py --fetch` — 何を研究中か・何が動くか・版・何が未解決か・変更履歴の下書き。main に入るたびと毎日 1 回、[overview の実行](../../actions/workflows/overview.yml) の Summary にも出ます |
| 比べ方を知りたい人 | [`bench/README.md`](bench/README.md) — 共通の物差し |
| 用語が分からない人 | [`docs/GLOSSARY.md`](docs/GLOSSARY.md), [`docs/FOUNDATIONS_FOR_BEGINNERS.md`](docs/FOUNDATIONS_FOR_BEGINNERS.md) |
| 理論の最新 | [`docs/THEORY_SPEC_v0.5.md`](docs/THEORY_SPEC_v0.5.md) |

## 構成

```text
AGENTS.md        全エージェント共通のルール（CLAUDE.md もここを指す）
research/        研究テーマごとのフォルダ。INDEX.md は自動生成
bench/           共通の物差し（入力と結果の形、共通課題）
tools/           主張の検査・索引づくり・再計算の記録（tools/claims.py）、全体のまとめ（tools/overview.py）
src/sparkbrain/  これまでのエンジン（共有部品）
docs/            用語集・入門・理論仕様
archive/         2026-12-16 までの報告・計画と、もっと古い版（読むだけ）
scripts/ tests/ artifacts/ configs/   整備前の実験コードと結果
```

## 手元で動かす

コアのエンジンは、1台のローカル PC の CPU で、クラウドや外部 API なしで動きます。

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
python -m pytest -q
python scripts/run_demo.py
python tools/claims.py check
```

## 場を動かし続ける（`sparkbrain.runtime`）

実験スクリプトは場を1回ずつ作って捨てますが、`sparkbrain.runtime` は1つの場を止めずに動かし続け、
好きなときに入力を割り込ませます。物理は回り続けの実験（`research/reverberation`）と同じで、
同じ設定と seed なら `scripts/exploratory_reverberation.py` と発火が1つ残らず一致します。

```bash
python -m pip install -e ".[dev]" numpy
python -m sparkbrain.runtime            # 実時間で動かす。f / b でなでる、w で発火の地図、q で終わり
```

```python
from sparkbrain.runtime import LiveField, LiveLoop, stroke

loop = LiveLoop(LiveField(), speed=1.0)   # 場の 1 ms = 壁時計の 1 ms（None なら全速）
loop.start()
loop.inject(stroke("forward"))            # どのスレッドからでも、いつでも割り込める
snap = loop.snapshot()                    # 続きから再開できる状態（JSON）
loop.stop()
```

入力は次の 1 ms の区切りで入り、入った場の時刻が `input_log` に残るので、`replay` で同じ実行を作り直せます。
共起学習（`research/firing-and-wiring` の規則）は `CoFiringPlasticity` として差し込めます。

よく使うつながりほど残り、使わないものは忘れる規則（`research/use-dependent-forgetting`）は `UsePlasticity` です。
`--learn` を付けなければ、学びません。

```bash
python -m sparkbrain.runtime --learn use                # 下の 4 つの設定で始まる
python -m sparkbrain.runtime --learn use --forget 0.25  # 1 つだけ変える。ほかの 3 つはそのまま
python -m sparkbrain.runtime --learn use --idle 0.03 --forget 1 --count all --refill 0  # 2026-12-29 より前の --learn use
```

`--learn use` は、実験で一緒に確かめた 4 つの設定で始まります。始めに、選ばれた設定を 1 行で出します。

- `--idle 0.01`: 入力がないあいだは、学びを 0.01 倍に弱めます（止めません。1 で弱めない）。
- `--forget 0.5`: 忘れる速さ。1 で時定数 5 秒、0.5 でその 2 倍ゆっくり、0 で忘れません。
- `--count input`: 入力が来ているあいだの使用だけを、つながりの消えにくさに数えます（`all` は、ひとりでに発火しているあいだの使用も数えます）。
- `--refill 4`: 発火が毎秒 4 回より減ったユニットだけ、残っているつながりを同じ倍率でまとめて強め直します（0 は、しない）。

この組では、今の大きさの場の新しい配線 32 種類のうち 31 で、10 分後も強さの差（よく来た刺激とまれな刺激）と発火（学習なしの約 9 割）の両方が残りました。
2 倍と 4 倍の大きさの場と、まばらな場では、発火は残りますが、差は弱まります。組のまま、起動時から使ってください。
前の設定で細ったあとに `refill` だけ入れると、発火は戻りますが、強さの差はほぼ消えます。

次の 3 つでは、4 つの組は選ばれません。

- `--birth surprise` と一緒のとき: 前の設定で始まります。Spark の誕生は、4 つの組とではまだ試していないためです。動作中に `birth surprise` と打った場合は、学びの設定は変わりません。
- `--load` で、この規則を使っていた場を開くとき: 保存されている設定が続きます。
- Python から `UsePlasticity()` を使うときと、`--view` だけで開いて画面から学びをオンにするとき: 前の設定のままです。4 つの組は `UsePlasticity(RECOMMENDED)` です。

4 つとも、動作中に `idle 0.03`、`forget 1`、`count all`、`refill 0` のように打って変えられます。切り替えた時刻は `save` の中と、`log PATH` の隣の
`PATH.settings.json` に残るので、`replay` に `UsePlasticity.from_settings(...)` を渡せば、途中の切り替えも含めて作り直せます。

`--learn use` には、あと 2 つ足せます。どちらも既定はオフで、選ばなければ発火は今までと 1 つも変わりません。

```bash
python -m sparkbrain.runtime --learn use --grow 8            # 続けて発火した場所のあいだに、新しいつながりが育つ
python -m sparkbrain.runtime --learn use --grow 8 --own 0.1  # ひとりでの発火も、忘れにくさにだけ弱く数える
```

- `--grow 8`（`research/assembly-chain` の実験8）: 60 ミリ秒以内に「先→後」の順で発火した回数が、逆の順より 10 回多くなった組に、先から後への新しいつながりができます。入力がないあいだの発火は、`idle` の分だけ弱く数えます。1 つのユニットが受け取れるのは 8 本までで、`0` は、育てない。強さの合計は、はじめの大きさのままです。
- `--own 0.1`（`research/replay-consolidation` の実験4）: 入力がないあいだの発火を、0.1 倍の使用として数えます。効くのは忘れにくさだけで、場所のゆずりにくさには効きません。`0` は、数えない。`--count all` は両方に、そのままの強さで数えるので、これとは別です。

実験で使い終えた 6 つの配線で見たところ（新しい配線での検証ではありません）、今の設定のまま順を 10 秒教えて 20 分ひとりにすると、端まで通る割合は `--grow` なしで 7%、ありで 27% でした。
`--own` は、場がひとりで発火し続けるあいだは差がはっきりしません。効いたのは、そのあと発火を 10 分すべて止めたときで、なしでは 27% → 19%、ありでは 32% → 32% でした。くわしくは [確かめの記録](research/replay-consolidation/notes/in_runtime_20261231.md)。

`--grow` の弱いところ: 新しいつながりが弱まりきっても、使った枠は戻りません。触れ続けると 1 分で 128 ユニットのうち約 95 が 8 本を使い切ります。使い切ったユニットには、もう新しい順のつながりができません。育ったつながりは、画面には描かれません。
どちらも、動作中に `grow 8`、`own 0.1` のように打って変えられます。`grow 0` にすると新しくは育たなくなり、育ったつながりは残ります。

予想外の触れ方に出会うと新しいユニット（Spark）が生まれる仕組み（`research/surprise-birth`）は `SurpriseBirth` です。
既定では生まれません。選ばなければ、場の動きは今までと同じです。

```bash
python -m sparkbrain.runtime --birth surprise --learn use --forget 0.25   # 動作中に birth off / birth surprise で切り替え
```

`pair 1 2 3 - 10 11 12` と打つと、3 か所に触れ、24 ミリ秒後に別の 3 か所に触れます。この組をつなぐ Spark がまだいなければ 1 つ生まれ、
次からは `pair 1 2 3` で合図だけを入れても、残りの 3 か所が発火しやすくなります。`s` で、生きている Spark と、これまでに生まれた数が出ます。
続きを当てた Spark ほど長く残り、当てられないものは弱まって消えます。

弱いところもあります。生きている数は 60 分たってもゆっくり増えていました。別の配線では、3 つのうち 2 つで合格の線が 1 か所ずつ落ちました。
なでる刺激（`f` / `b`）では、同じなで方でも新しい Spark が生まれ続けます。合図が欠けた場合や、ずれた場合は確かめていません。

数を増やし続けたくないときは、`--reuse on` を足します（動作中は `reuse on` / `reuse off`、既定は `off`）。同じ刺激が来たら、新しく生まずに前の Spark を使い回します。

```bash
python -m sparkbrain.runtime --birth surprise --reuse on --learn use --forget 0.25
```

同じ向きに 40 回なでると、使い回さない場合は 22〜29 個まで増え、使い回すと 13 個で止まりました。「同じ」と見なすのは、触れた場所と順番がぴったり同じときだけです。
途中で `reuse on` にしたときは、それまでに生まれた Spark も使います。60 分後の古い組は大きくは弱くなりませんでしたが、数ポイント下がる見込みは残ります。

切り替えた時刻は、`log PATH` の隣の `PATH.birth.json` に残ります。`SurpriseBirth.from_settings(...)` を `replay` に渡せば作り直せます。この仕組みなしで保存した場を `--load` し、途中から付けた場合も同じです。

### 画面で見る

```bash
python -m sparkbrain.runtime --view                      # http://127.0.0.1:8765 を開く
python -m sparkbrain.runtime --view --view-host 0.0.0.0  # 同じ Wi-Fi のスマホからも開ける
```

発火が場を渡る様子と、つながりが太る・薄れる様子が、動いているまま見えます。画面からなでる、皮膚の一部に触れる、
止める、速さを変える、学び（オンとオフ、入力がないあいだの強さ、忘れる速さ、消えにくさに数える使用、発火が減ったユニットの強め直し）と、Spark が生まれるかどうか、同じ刺激で使い回すかどうかを変えることができます。生きている Spark の数も出ます。画面は場を読むだけで、
付けても付けなくても同じ条件なら発火は1つ残らず同じです。画面で押したことは打った命令と同じ道を通るので、
`log` と `replay` で作り直せます。`--view-host 0.0.0.0` には合言葉がなく、同じネットワークの誰でも見て押せます。

動かした記録を、再生できるページにもできます。同じ seed と刺激で学び方だけを変えた実行を並べ、ページの中で切り替えます。

```bash
python -m sparkbrain.runtime.record out.html --seconds 90 --input 3 f --input 6 f 20 0.5 \
    --learn none --learn idle=1 --learn idle=0.03
```

#### Assembly の連なり

画面の「Assembly」を押すと、どの Assembly が立ち上がり、どれからどれへ連なったかが、場の上の矢印と、横が時間の図に出ます。
読み取り方は `research/assembly-chain` の実験 1 と同じです（`src/sparkbrain/runtime/assemblies.py`）。まとまりを見つけるには
刺激のない発火が 1 分いるので、始めたばかりの場では約 65 秒後（場の時間）から見えます。それまでは残り時間が出ます。

連なりが見えても、それだけで思考とは言えません。刺激がなくても同じくらい連なり、隣へ広がるだけの波でも連なります。
そのため、次の 3 つと見比べられるようにしています。

- 偶然の本数: 立ち上がった時刻はそのままで、どの Assembly かをくじ引きした場合の本数
- 何もしなかった場合: 刺激を入れる直前の場を写し、同じ雑音のまま刺激だけ入れずに動かしたもの
- 刺激が直接起こした分: 皮膚から出るもの以外のつながりを切った写しに、同じ刺激を入れても立ち上がったもの

写しは別に動かすので、画面を開いても読み取っても、元の場の発火は変わりません。記録ページでは `--assemblies` を付けると
同じものが見え、`--quiet` で刺激を入れない記録も並びます（`m` は皮膚の真ん中を突く刺激）。

```bash
python -m sparkbrain.runtime.record out.html --seconds 50 --input 6 f 20 1 --input 28 m 20 1 \
    --quiet --assemblies
```

## これまでの経緯

v0.2.1〜v0.5 の開発、リリース手順、2026年9〜10月の正式検証の記録は `archive/` にあります。
以前の README は [`archive/README_v0.3.2.md`](archive/README_v0.3.2.md) です。
