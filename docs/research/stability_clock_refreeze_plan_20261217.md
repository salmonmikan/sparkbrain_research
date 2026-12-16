# #208 の再凍結計画（下書き、2026-12-17）

> **不要になった（2026-12-17）。** #215（`b3ab919b`）で src のハッシュを固定した古い G0/M1 凍結テストが既定の CI から外れ（`docs/TEST_TIERS.md` の Frozen source 層。古い凍結は当時のコミットで手動検証する）、#205 も #208 も再凍結せずにマージする方針になった。ツールの拡張は行っていない。A-1（`coalition.py` を変えずにサブクラスへ移す）は、G0 実行オブジェクトが束縛するクラスを変えない設計として残した。以下は経緯の記録。

状態: **下書き**。#205 が main に入り、その版の再凍結ツール
（`scripts/refreeze_runtime_inventory_20261216.py`）に「既存ファイル変更」モードを足したあとで実行する。
方式はすみの判断（案A、2026-12-17）による: 置換先は現行の凍結契約と、そこから連鎖して固定値が変わる
ファイルに限る。過去の記録は当時の事実なので書き換えない。

## #208 が変える凍結対象（A-1 適用後）

すみの判断（A-1、2026-12-17）で、v0.3 の証拠モードを `CoalitionGate` のサブクラス
`EvidenceStabilityCoalitionGate`（新モジュール `src/sparkbrain/v03_seed/evidence_gate.py`）に移した。
`v03_seed/coalition.py` と `v03_seed/loop.py` は main とバイト単位で同じに戻した。G0 実行オブジェクトが
束縛するクラスは変わらない。移したあとも `scripts/dev_v03_evidence_gate.py` の出力 5 ファイルは、
移す前にコミットした結果とバイト単位で一致した。

| ファイル | 変化 | 現行契約での固定のされ方 |
|---|---|---|
| `src/sparkbrain/engine.py` | 変更 | 全ソース一覧（`runtime_sources_sha256`）、M1 の allocation 型一覧 |
| `src/sparkbrain/validation.py` | 変更 | 同上 |
| `src/sparkbrain/v03_seed/evidence_gate.py` | 追加 | 同上（#205 のツールがそのまま扱う） |
| `schemas/state-v0.2.schema.json` | 変更 | スキーマ一覧（`runtime_schema_sha256`） |

以下の「試し流し」は A-1 の前（coalition.py を変えていた版）の記録である。

## 試し流しの結果（scratch、コミットなし）

LF の作業ツリーで、#205 の先頭（`fc0123cb`）の上に #208 を載せ、#205 のツールの assert だけを緩めた版
（変更を許すファイルを明示）を実行した。

- 一覧 3 件の `runtime_sources_sha256` と M1 の allocation 型一覧が更新され、連鎖で 15 件の固定値が
  変わった（#205 と同じ 13 ファイル + G0_V2 / G0_V3 の実行オブジェクト）。過去の記録は 1 件も変わらなかった
  （ツールは src のダイジェストを全体置換しない。置換するのは書き換えた契約ファイルのダイジェストだけ）。
- それでも残った失敗（Windows で権限が要るシンボリックリンクのテストを除く）:
  1. `runtime_schema_sha256` の不一致（G0 v2/v3 契約、M1 経路契約）。ツールがスキーマ一覧を扱っていない。
  2. `loaded class source origin/hash differs`。契約の `files["src/sparkbrain/v03_seed/coalition.py"]` の
     SHA-256 とクラスの行範囲が古いまま。
  3. `tests/test_assembly_m1_g0_eligibility.py:168` が、過去のソースと現行の最初の差分を
     `src/sparkbrain/v032/checkpoint.py` と期待している。#208 後は `src/sparkbrain/engine.py` が先に来る。
     テストの意図（現行を過去のソースとして受け入れない）は変わらないので、期待値だけを直す。

## ツールに足す「既存ファイル変更」モード（案）

1. 変更を許す src とスキーマのファイルを引数で明示し、それ以外の既存ファイルが変わっていたら止まる。
2. `runtime_schema_sha256` も `runtime_sources_sha256` と同じ規則で作り直す。
3. 契約の `files` に載っているファイルが変わっていたら止まる（A-1 により #208 では起きない）。
4. allocation 型一覧は、変更を許したファイルのクラスだけ作り直しを許す。
5. 連鎖の置換は今のツールと同じ（書き換えた契約ファイルと実行オブジェクトのダイジェストだけ）。
6. 対応表（旧 → 新）と旧固定のコミット SHA を、この文書の確定版と JSON に残す。

## 書き換えないもの（過去の記録）

src の旧ダイジェストが載っているが、当時の事実の記録なので触らない:
`artifacts/exploratory/m1-outcome-identity-20261001T1458Z/review/**`、
`artifacts/research/assembly_m1_g0_20261002/`、`assembly_m1_g0_v1_*`、
`g0_joint_ownership_preparation_20261002/`、`plasticity_retention_*`、`v05_acquired_ownership_*`、
`v05_history_export_*`、`v05_paired_coverage_*`、`artifacts/exploratory/event_clock/**`、
`workspace_contention/**`、`sense_to_ignition_dev/manifest.json`（#212）、
`artifacts/validation_manifest.json`、`artifacts/v03/c17_functional_organs/preregistration.json`、
`scripts/g0_prelaunch/published_baseline_inventory.json`。

## 決まったこと

- `v03_seed/coalition.py` は G0 実行オブジェクトのクラス集合に入っているため、変えない（A-1）。
- `engine.py` と `validation.py` は G0 の `files` に入っておらず、一覧と allocation 型だけで固定されて
  いるので、変更を残して再凍結する。
