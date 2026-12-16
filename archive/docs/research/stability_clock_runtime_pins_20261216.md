# 安定度クロックの src 実装と、凍結済みピン・契約の更新

## 何を変えたか

- `src/sparkbrain/engine.py`: `SparkBrain(config, *, stability_clock="evaluation")` を追加した。
  - `"evaluation"`（既定）: これまでどおり、上位が同じ評価ごとに安定度を +1 する。
  - `"evidence_competition"`: 次の2つの場合だけ安定度を +1 する。開発名は F3b。
    - 新しい外部証拠IDが記録されたとき（同じIDは1回まで）
    - 同じ `competition_group` の仮説 Spark から、負の強さの抑制が届いたとき
- `src/sparkbrain/validation.py`: 状態に任意項目 `stability_clock` と `stability_credited` を許す。これらは、既定以外のクロックのときだけ書き出す。
- `schemas/state-v0.2.schema.json`: 上の2つの任意項目を追加した。
- `src/sparkbrain/v03_seed/evidence_gate.py`（新規）: 証拠モード `legacy_evidence_v1` と `c14_evidence_v1` を持つ `CoalitionGate` のサブクラス `EvidenceStabilityCoalitionGate`。2026-12-17 に、`coalition.py` と `loop.py` への変更をこのサブクラスに移し、両ファイルを main と同じに戻した（G0 実行オブジェクトが束縛するクラスを変えないため。`stability_clock_refreeze_plan_20261217.md`）。

既定の動作は変わっていない。変更前の engine と比べて、#166 の格子 1,080 セルと SwitchWorld（seed 3000〜3079）の出力がバイト単位で一致した。既定の checkpoint には新しい項目が入らない（`tests/test_stability_clock.py`）。C14 と C15 の既存テスト 84 件も通った。

## 凍結ピンの更新

`engine.py` と `validation.py` の git blob が変わったため、それを固定していた2つの凍結プロトコルの `runtime_git_blobs` と、各スクリプトの `PROTOCOL_SHA256` を更新した。`model.py` は変えていない。

| ファイル | 旧 blob | 新 blob |
|---|---|---|
| src/sparkbrain/engine.py | 48fa64414f539ec4a00acc9e25ffc9b1d26a4982 | 62d30df0cc78d1af94ec9a5c2933944eefc3ca54 |
| src/sparkbrain/validation.py | 4a0edac44a434b84ac4fa3e138e221852cbac1cb | 3f025ae26b8e72a54cbac779f08f684d39f42613 |

| プロトコル | 旧 sha256 | 新 sha256 | 元の再現に使うコミット |
|---|---|---|---|
| configs/experiments/exploratory/event_clock/protocol.json（#166） | 778a37f8507879f6a84f68ce0d00980542cb59932aa9b321e98f15392f088ebc | dde8178bd1ca…（`scripts/exploratory_event_clock.py` の定数） | `3cb955cd42474b36d2d37617e5390d08656c06f1`（#166 のマージ。実行時の checkpoint は `35ccc513b56b32825006a88fb5def2df286c6b4d`） |
| configs/experiments/exploratory/workspace_contention/protocol.json（#165） | 8f4be213aee46e83e9f992156d712301b9910de383290407186974cb3bce19b0 | 754579489f71…（`scripts/exploratory_workspace_contention.py` の定数） | `18ff183983a2657d7199a708e4d3398550d7740c`（#165） |

- 更新の理由: 既定の動作を変えない、任意のクロックを engine に追加したため。プロトコルの条件、格子、指標は変えていない。新しいピンでも、#166 の格子は保存済みの raw と全セルの指標が一致する。
- 保存済みの成果物（`artifacts/exploratory/event_clock/`、`workspace_contention/`）は、旧ピンのまま残している。これらの manifest は、元の実行の記録である。

元の実行を、そのままの固定で再現する手順:

```bash
git worktree add ../sb-166 3cb955cd42474b36d2d37617e5390d08656c06f1
cd ../sb-166
PYTHONHASHSEED=1 PYTHONPATH=src python scripts/exploratory_event_clock.py --output /tmp/event-clock-1 --source-commit 35ccc513b56b32825006a88fb5def2df286c6b4d
```

（#165 は `18ff1839…` で同じように実行する。）

## PACKAGE_MANIFEST.json を変えなかった理由

`PACKAGE_MANIFEST.json` と `RELEASE_METADATA.json` は、リリース時点（source_revision `127171f8`、2026-08-28）のスナップショットで、PR ごとの CI では照合されていない。今回の変更の前から、760 件中 18 件がずれていた。`engine.py` の1行だけを書き換えると、`source_revision` と食い違い、記録された出所がかえって不正確になる。このため変更しなかった。

更新する場合は、リリース作業として、`python scripts/generate_release_manifest.py` で全体を作り直し、`RELEASE_METADATA.json` と一緒に記録するのがよい。

## G0 v3 と M1 経路の source contract

`scripts/g0_execution_objects.py`（G0 v3）と `scripts/verify_m1_path_source.py`（M1 経路）は、`src/sparkbrain` のすべての .py と `schemas` のすべての .json のハッシュを契約として持っている。今回の変更はこれらに触れるため、#205（ラインA）が契約を再凍結したあとにリベースし、同じ方法で一覧とダイジェストを更新する（下に追記する）。
