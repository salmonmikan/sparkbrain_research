# 過去ブランチの知見の要約（2026-12-16 整理分）

2026-12-15 のブランチ整理で「放置」に分類した 187 本を、2026-12-16 に 1 本ずつ見直した。この文書は、そのうち main にない研究記録を持つ 162 本（区分 c2）について、要点と元の場所をまとめたもの。ブランチは削除するが、各ブランチの先頭コミットは `archive/<ブランチ名>` タグに残す。

- 復元方法: `git push origin refs/tags/archive/<name>:refs/heads/<name>`。読むだけなら `git show archive/<name>:<path>` でよい。
- この文書は要約であり、科学的な主張の正本ではない。分類名・数値・識別子は各ブランチの記録から写した。解釈は元文書の「claim boundary」に従う。
- 「NON_EVIDENTIARY」「development only」と書かれた結果は、正式な証拠として扱わない。
- 消費済み（STARTED を越えた）の識別子は、元の規約どおり再実行・再採点しない。

## 全体像

| 期間 | 系列 | 要点 |
|---|---|---|
| 2026-08-29〜31 | v0.6 / v0.6.1 | v0.6 を凍結。candidate-002 は実行途中で失敗（8/400）。v0.6.1 candidate-003 は完走し、Primary は不支持、G3/G4/G5 比較器は支持。D1〜D12 で失敗の原因を診断した。 |
| 08-29〜09-17 | A01（v0.6.1） | P2・P3 は開発段階で正。Family A の P4 は終端の負（`UNSUPPORTED_EN_BLOC_MERGED_CREDIT`）。Family B・C は STARTED 前に静的縮約で棄却。登録済みファミリーの探索は打ち切り。 |
| 09-05〜16 | CX01 | candidate-001 は構造的 held-out 独立性の欠陥で開始前に棄却。candidate-002 は 420 実行を完走し、正式な負の結果（全比較器で `supported: false`）。 |
| 08-29〜09-18 | RV01 | R01-17 は開発段階で `SUPPORTED_REAL_DELAY_CAUSAL_TIMING`。ただし通常の局所適応遅延で説明できる。R01-16 は遅延介入が丸め誤差規模で未解決。 |
| 09-11〜27 | RV02 | RD004 は隠れ帰還ゲートに届かない診断。RD005 D1 は構築段階で終端失敗し、capability は未開封。RD006 v4 D0 は `D0_INCONCLUSIVE_BOUNDED_EXPLOSION`。 |
| 09-17〜24 | C19 official / H5 / NI01 / PD01 / H7 | main は C19 を「blocked」と記録しているが、実際には正式実行が行われていた。v2・v3 は開始後に失敗し、v4 は PASS、R2 は `REDUCED_BY_FSA`。H5・NI01・PD01 はいずれも FAIL。H7 r5 は INCONCLUSIVE。 |
| 09-17〜21 | exploratory-sub（43本） | v0.5 実装の性質を合成入力で調べた非証拠的な探索。大半は既存の実装で説明でき、REJECT になった。一部は Architecture Study に昇格。 |
| 09-19〜23 | MAIN Architecture Study（18本） | v0.5 の契約（遅延 outcome の呼び出し順、homeostasis の母集団など）を静的に調べ、契約を固定した。 |
| 09-23〜10-01 | Forge / FLY-0（28本） | 理論 probe（TH-002 は dead end）と、FLY-0 の感覚運動ループ部品。配線比較の対照群が左右の構造を保っていない欠陥を見つけた。 |
| 09-16〜10-01 | ops | 自律スケジューラの運用記録。P0 永続化障害の原因は、実行時の安全拒否（PR 作成等）と、非原子的な複数書き込みの組み合わせと切り分けた。 |
| 10-09〜12 | 環境 admission probe | CPython 3.14.8 ランタイムの由来確認を一回ずつ試す probe。公式バイナリ 4 点に固定する案を作った。 |

## 1. v0.6 / v0.6.1

- **v0.6 凍結**（`archive/v06-pre-rv01`、`docs/archive/V06_FREEZE_NOTE.md`）: Primary ランタイムから、事前に定義した Assembly や機能分類を除いた。内因性 Spark、匿名の連鎖・境界イベント・関係の再入などを、工学的な候補として示した。未解決の論点は G1（`LocalTemporalExpectation` が source-target 対を学習単位として与えている）と G2（`SparseLocalTransitionAdaptation` の適応形を設計者が決めている）。このため「再利用できる遷移構造が汎用 Field 可塑性だけから生じる」とは解釈できない。RV01 はこの論点から始まった。
- **v0.6 candidate-002**（`docs/V06_CANDIDATE_002_FORMAL_RUN_REPORT.md`）: 一方向の正式実行は capability の実行中に失敗した。完了は 8/400 で、採点はしていない。Primary が負けたという結果ではなく、実行の失敗である。同じ候補は再実行しない。
- **v0.6.1 candidate-003**（`docs/V061_CANDIDATE_003_FORMAL_RUN_REPORT.md`）: 400/400 実行と 3600 件の証拠を揃えて採点した。Primary は不支持で、G3/G4/G5 は支持。凍結範囲で Primary 仮説に対する負の結果。
- **失敗診断 D1〜D12**（`docs/V061_FAILURE_DIAGNOSTICS_CURRENT_STATUS.md`）: 最も強い統合診断は「匿名の因果クレジットが循環していない」（D9）。D12 によると、外部との正確な対応付けの時点では、因果の帰還アドレスが保留中の BoundaryEvent に一時的に残っている。しかし、それが圧縮前の過去の局所系譜の更新に使われていない。D4 は関係の保存と Field への表出が別物であること、D5 は連鎖が明示的な局所遷移状態に従い、Field 状態だけでは長期効果が移らないことを示した。
- 関連文書（タグ先）: `THEORY_SPEC_v0.6.md`、`V06_STATUS.md`、`V06_STRICT_CONFIRMATORY_SCORING_REPORT.md`、`V061_TIMING_CONTRACT_CORRECTION.md`、`V061_D8`〜`D12`。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `archive/v06-pre-rv01` | `cad843a1c358e391e83105c3ed6aa251aec8bfe6` | 2026-08-29 | `archive/archive/v06-pre-rv01` |
| `v06-capability-source-review` | `3e7628f30d41459b11dca8771bee54dbebc3c98c` | 2026-08-30 | `archive/v06-capability-source-review` |
| `v06-confirmatory-freeze-20260830` | `368bb58719313c5b07ec0377e93bea2dfce4cb45` | 2026-08-30 | `archive/v06-confirmatory-freeze-20260830` |
| `v061-timing-contract-correction-20260831` | `9f7988160010d77ee792e7fe90120ec846d5339b` | 2026-08-31 | `archive/v061-timing-contract-correction-20260831` |

## 2. A01（v0.6.1 の機構ファミリー探索）

- 正本の要約: `docs/V061_A01_REGISTERED_FAMILY_PROGRAMME_CLOSEOUT.md`（`research/v061-a01-negative-completion-ab-audit-sub-20260917` 系列の最新版）。
- P2 `SUPPORTED_SELECTIVE_CIRCULATION` と P3 `SUPPORTED_R_CAUSAL_CARRIER` は、消費済みの開発段階の正の結果として残る（P3 の採点結果は `preserve/a01-md002-p3-candidate-001-scored-20260916`）。
- Family A（`transient-return-address`）: `a01-md002-p4-merged-lineage-selective-resolution-candidate-001-v1` は STARTED を越え、P4 で `UNSUPPORTED_EN_BLOC_MERGED_CREDIT`（`preserve/a01-md002-p4-candidate-001-scored-20260916`）。過去の系譜を選択的に解決できなかった。
- Family B（distributed-field-trace）と Family C（joint-return-and-local-field-update）: STARTED 前に、同資源・同権限の帰無モデル（再帰型 causal-trace null／分離可能な address+field null）と同じ形に因数分解できた。どちらも `REJECT_BEFORE_STARTED_STATIC_REDUCTION`。
- 結論: 登録済みの非特権機構ファミリーで、検証した水準で生きているものはない。機械判定の negative-completion 判定は、スキーマが「未評価」を表せないため保留（WITHHELD）。B・C の判定をスキーマに無理に当てはめることは禁止した（`V061_A01_NEGATIVE_COMPLETION_AB_BOOKKEEPING_AUDIT.md`）。戦略として、SparkBrain を「統合型の実験的認知アーキテクチャ・テストベッド」と捉え直した。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `control/a01-md002-p4-candidate-001-acquire-20260916` | `d909a861616830ffd4b473b43eff38660b69de55` | 2026-09-16 | `archive/control/a01-md002-p4-candidate-001-acquire-20260916` |
| `evidence/a01-md002-p2-candidate-002-34936519897-20260915` | `d7d48a8ad482acdb18de783c9506c32377530e1e` | 2026-09-15 | `archive/evidence/a01-md002-p2-candidate-002-34936519897-20260915` |
| `preserve/a01-md002-p3-candidate-001-scored-20260916` | `8ffe8dfa8057595c2998c4a7b634d37a80ffa7b5` | 2026-09-15 | `archive/preserve/a01-md002-p3-candidate-001-scored-20260916` |
| `preserve/a01-md002-p4-candidate-001-scored-20260916` | `56ee762540e0519034d2e8db0ad3c6acda667ffd` | 2026-09-16 | `archive/preserve/a01-md002-p4-candidate-001-scored-20260916` |
| `research/v061-a01-negative-completion-ab-audit-sub-20260917` | `9468bbe882bd7bd8bb0b60c2ad91d11e4616ac56` | 2026-09-17 | `archive/research/v061-a01-negative-completion-ab-audit-sub-20260917` |
| `research/v061-a01-transient-return-address` | `104aef9d32b7ce2ea332fde6a0d3fa0cfe37e209` | 2026-09-11 | `archive/research/v061-a01-transient-return-address` |
| `work/a01-family-b-decision-log-main-20260916-1622` | `58d466609dac1dec552c38e587922fbec14ceda7` | 2026-09-16 | `archive/work/a01-family-b-decision-log-main-20260916-1622` |

## 3. CX01（比較器拡張）

- 開発マトリクス（`docs/CX01_DEVELOPMENT_REPORT.md`）: 6 ファミリー×5 seed×7 比較器で 210/210 実行。開発段階の記録のみ。
- candidate-001: 自己監査で構造的な欠陥（FAIL — BLOCKER）が見つかった。`build_world()` の seed は主に匿名トークンの役割を並べ替えるだけで、held-out 世界の lag や曝露が変わらない。開始前に棄却し、封印も禁止した（`cx01-control/TECHNICAL_REVIEW_READINESS_20260907.md`）。
- candidate-002: 正式実行 `cx01-formal-34f627d0cc819c2f02d25d88`（420 実行）。7 比較器（G3〜G8）すべてで `supported: false`。どの比較器にも合格率 0.0 のファミリーがあり、全ファミリー条件（0.80）を満たさない。この候補・契約に限った正式な負の結果で、プログラム全体の負ではない（`docs/CX01_CANDIDATE_002_FORMAL_STATUS.md`）。正式証拠の保全ブランチ `preserve/cx01-candidate-002-formal-34742073336` と `freeze/cx01-002-source` は既に「残す」区分で、今回は対象外。
- 監査・修正の記録: source-only 監査、audit-contract の回帰、consumer envelope の修正、v2 fixture の統合（`docs/research/CX01_*_20260909.*`）。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `cx01-control/candidate-001` | `e1a1d9c1435de8aaf875aa40b5e62a7f40de9732` | 2026-09-07 | `archive/cx01-control/candidate-001` |
| `research/cx01-comparator-extension` | `251f7350b7a30c50e8b8a3329b6ff920d85bf493` | 2026-09-16 | `archive/research/cx01-comparator-extension` |
| `research/cx01-consumer-envelope-source-only-20260909` | `1f13cc9aa49ab90d1bb3e2baed89a71b0ae87635` | 2026-09-09 | `archive/research/cx01-consumer-envelope-source-only-20260909` |
| `research/cx01-source-only-audit-20260909` | `1e7cf4c6db616d5426db6d2adb322e9e00f78597` | 2026-09-09 | `archive/research/cx01-source-only-audit-20260909` |
| `research/cx01-v2-reserved-fixture-integration-20260909` | `060a6c6b07b667fd090820a066469ea078d6e785` | 2026-09-09 | `archive/research/cx01-v2-reserved-fixture-integration-20260909` |
| `review/cx01-candidate-002-record` | `958f776b0fc1553b9667c997a34f9708dcf8f783` | 2026-09-12 | `archive/review/cx01-candidate-002-record` |

## 4. RV01（内因性遷移基盤）

- 目的（`docs/research/RV01_MASTER_PLAN.md`）: v0.6 の G1/G2（設計者が定めた局所遷移基盤）を置き換えられるかを、反証を優先して調べる。v0.7 とは呼ばない。
- R01-00〜R01-12 の報告群（`docs/research/RV01_R01_*_REPORT.md`）: 基準、G1/G2 への依存、直接 Field 可塑性、物理的な継続・欠落・分岐・修正・持続の場所、echo state reservoir 比較などを記録している。
- R01-16: 構築と capability は完了したが、遅延介入が丸め誤差規模で、遅延成分は未解決のまま消費された。
- R01-17（`docs/research/RV01_STATUS_EVIDENCE_MAP.md`）: `SUPPORTED_REAL_DELAY_CAUSAL_TIMING`。5 世界すべてで経路保持、SHAM の完全一致、遅延変位 0.5 ms 超。権限は開発段階のみで、formal・held-out の権限はない。最も保守的な解釈は、通常の局所適応遅延可塑性で説明できるというもの。
- 探索的縮約（`research/exploratory-sub-rv01-delay-filter-reduction-20260918`）: residual-deadzone 学習器と、資源を揃えた innovation-gated EWMA を比べた。12% と 20% の条件では通常のフィルタが勝ち、RV01 由来の候補を直接昇格させることは REJECT。
- 監査: `RV01_FIXED_EVIDENCE_AUDIT_2026_09_09.md`、R01-16 の伝播因数分解の事前登録。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `preserve/rv01-r01-14a-fixed-development` | `f6460050670de005a1cac5a0812683c9bb8ddb84` | 2026-09-11 | `archive/preserve/rv01-r01-14a-fixed-development` |
| `preserve/rv01-r01-16-capability-20260915` | `0a25eac227d7ac0e8dbd5532d450ed2d50efa105` | 2026-09-14 | `archive/preserve/rv01-r01-16-capability-20260915` |
| `preserve/rv01-r01-16-construction-census-34881254582` | `63cdf08edb438290e4a04f2fdb12d0cfdca0d6f8` | 2026-09-14 | `archive/preserve/rv01-r01-16-construction-census-34881254582` |
| `preserve/rv01-r01-16-construction-census-34881331776` | `bd0274833f1ce75466c83ee5f9b9f06259456ad1` | 2026-09-14 | `archive/preserve/rv01-r01-16-construction-census-34881331776` |
| `preserve/rv01-r01-17-real-delay-scored-20260915` | `d4737d52ecbb2306d9f00f99366f0ad6424327be` | 2026-09-15 | `archive/preserve/rv01-r01-17-real-delay-scored-20260915` |
| `research/exploratory-sub-rv01-delay-filter-reduction-20260918` | `48bd4a831435dbfaeace1d2935a04e05751a61fe` | 2026-09-18 | `archive/research/exploratory-sub-rv01-delay-filter-reduction-20260918` |
| `research/rv01-endogenous-transition` | `19cf98ec08635829f20c9ee21f4949a8a624d4ec` | 2026-09-16 | `archive/research/rv01-endogenous-transition` |
| `research/rv01-fixed-evidence-audit` | `ea7c9404646a07d0aafe7ad5acd6a87d46fb6892` | 2026-09-09 | `archive/research/rv01-fixed-evidence-audit` |
| `research/rv01-r01-16-propagation-factorization-prereg` | `ec39458abbc352f94bf665bf1dead89bd44f80fd` | 2026-09-12 | `archive/research/rv01-r01-16-propagation-factorization-prereg` |

## 5. RV02（副系列）

- 開発の実現可能性: 36/36 開発セル、focused テスト 24 件。正式な優位性や資源を揃えた優位性の主張はない（`docs/research/RV02_STATUS_EVIDENCE_MAP.md`）。
- RD004 attempt 001（`docs/research/RV02_RD004_ATTEMPT_001_REPORT.md`）: 18 セル中 15 セルが完了。`opposing-reversal` の 3 セルは `incomplete_native_guard_training`。E0/E1/ES の可視 probe 挙動はすべて同一で、隠れ境界を切っても挙動は変わらなかった。隠れ帰還ゲートへの到達性は監査に回した。
- RD005 D1（`docs/research/RV02_RD005_D1_TERMINAL_OUTCOME_20260914.md`）: 構築入力 `96634541…` は STARTED を 1 回越えた。`verified D1 matrix is not ready` で終端失敗し、`D1_CONSTRUCTION_FAILED_TERMINAL_IDENTITY_CONSUMED`。capability は開封しておらず、H1/H4/K1/K2 の採点結果ではない。
- RD006 v4 D0（`docs/research/RV02_RD006_V4_D0_RESULT_20260927.md`）: `D0_INCONCLUSIVE_BOUNDED_EXPLOSION`。12 セル中 11 セルが通常完了し、1 セルは上限で打ち切り。ゲートが開いたセルは 0。外部学習を ON にすると隠れスパイクが 0 から 148 に増えたが、同じ帰還クロックに 2 つの源がそろう条件は満たさなかった。scientific credit は 0。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `control/rv02-rd005-d1-preflight-c60b7fd8-20260914` | `096ddb8c65f342866839a2cb135d45e36ec1aabf` | 2026-09-14 | `archive/control/rv02-rd005-d1-preflight-c60b7fd8-20260914` |
| `control/rv02-rd005-d1-started-96634541-20260914` | `2535b6312a091f7da4efa10c064c285bdeda7eaf` | 2026-09-14 | `archive/control/rv02-rd005-d1-started-96634541-20260914` |
| `ops/rv02-rd005-development-package-prep-20260912` | `a2adfddf9b3b707ee92e9e77741654eab6faa944` | 2026-09-12 | `archive/ops/rv02-rd005-development-package-prep-20260912` |
| `preserve/rv02-rd004-attempt-001` | `2efaf81119a32087b2102bbdbff1af61cbc6bf16` | 2026-09-11 | `archive/preserve/rv02-rd004-attempt-001` |
| `preserve/rv02-rd005-d1-96634541-20260914` | `d1fdd67ea197b879c52942c4a34e7d39a0a40698` | 2026-09-14 | `archive/preserve/rv02-rd005-d1-96634541-20260914` |
| `research/rv02-development-feasibility` | `c6b33606850ef591690074f50ed92a4c9400b8bd` | 2026-09-16 | `archive/research/rv02-development-feasibility` |
| `research/rv02-rd002-boundary-recruitment` | `95b6846a6f05e77db6c81cb7ce0d245be969f165` | 2026-09-11 | `archive/research/rv02-rd002-boundary-recruitment` |
| `research/rv02-rd004-attempt-001-report` | `53a14eb40b3bb6283b882c0474d0750921c02e51` | 2026-09-13 | `archive/research/rv02-rd004-attempt-001-report` |
| `research/rv02-rd006-external-learning-reachability-a-v4-d0-execution` | `abbadcd1a803199501a33379d4e9030967a9655c` | 2026-09-27 | `archive/research/rv02-rd006-external-learning-reachability-a-v4-d0-execution` |
| `review/rv02-rd005-d1-terminal-outcome-20260914` | `a02768b18fa290f249b7c488c896fad79f9ca409` | 2026-09-14 | `archive/review/rv02-rd005-d1-terminal-outcome-20260914` |

## 6. C19 official と H5 / NI01 / PD01 / H7 の正式実行

main の `docs/C19_EXTERNAL_VALIDATION_RESULTS.md` は C19 を「blocked readiness」と記録している。しかし 2026-09-17〜18 に、真値を使わない adapter を備えた後継プロトコルで正式実行が行われていた。最終的な証拠は既存の `evidence/*` タグにある（このタグは今回の削除対象ではない）。

| 識別子 | 結果 | 要点 | 最終証拠 |
|---|---|---|---|
| `c19-external-v2-official-v2` | POST_START_FAILURE | モデル実行の前に `ModuleNotFoundError: torch`。import の連鎖が learned backend を読み込んでいた。 | `control/c19-official-v2-started-20260917` |
| `c19-external-v2-official-v3` | POST_START_FAILURE | target-blind の取得は完了（95,920 行）。raw を不変保全する段階で失敗した。 | `control/c19-official-v3-started-20260917` |
| `c19-external-v2-official-v4` | **PASS** | claim boundary は「真値を使わない表層での構造表現の利得のみ」。効果 0.1004、95% CI [0.0946, 0.1065]、ペア bootstrap 10,000 回、1,744 ペア。 | タグ `evidence/c19-official-v4-c19-external-v2-official-v4` |
| `c19-r1-revision-authority-official-v1/v2` | STARTED のみ | 結果の記録は見つからない。R2 の報告は「R1 は科学的に未解決」としている。 | `control/c19-r1-*` |
| `c19-r2-fsa-state-tracker-official-v1` | `REDUCED_BY_FSA` | v4 の利得は、固定の 7 状態 FSA に縮約できる。 | タグ `evidence/c19-r2-fsa-state-tracker-…` |
| `h5-event-routing-work-reduction-official-v1` | `FAIL_NO_USEFUL_WORK_REDUCTION` | 作業量の平均削減は 2.38%（CI [2.379%, 2.386%]）。 | タグ `evidence/h5-…` |
| `ni01-no-ignition-selective-prediction-official-v1` | `FAIL_REDUCED_BY_CONFIDENCE_ABSTENTION` | 効果 −0.00048、CI [−0.0024, 0.0015]。信頼度に基づく棄権で説明できる。 | タグ `evidence/ni01-…` |
| `pd01-long-history-fading-memory-official-v1` | `FAIL_REDUCED_BY_FADING_MEMORY` | 正解率 0.473 対比較器 0.500。固定の 64 状態縮約リザバーを否定できない。 | タグ `evidence/pd01-…` |
| `h7-r5-285a3a206b34c5982b9d4045` | INCONCLUSIVE | dense・eligibility・FSA のどれとも、効果の再現も「明確に小さい」の判定もできなかった。 | タグ `evidence/h7-r5-…` |

`readiness/raw-preservation-35204638939` は、v3 の失敗を受けて raw 保全の境界を合成データで確かめた probe。`research/main-h7-*` は、H7 正式 r2/r5 のランタイム同一性（torch のローカルビルドのメタデータ、内容の同一性と配置の由来の分離）を整えた記録。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `control/c19-official-v2-started-20260917` | `7a8af82de0a0dd70ec2391ef7506ae80c5c8d391` | 2026-09-17 | `archive/control/c19-official-v2-started-20260917` |
| `control/c19-official-v3-started-20260917` | `294d947ade2f906e284d5e1eed5ad57ac7527947` | 2026-09-17 | `archive/control/c19-official-v3-started-20260917` |
| `control/c19-official-v4-started-20260917` | `3ebffb0c55ea9e5dac6c2a52d3d5c0ee6443d58e` | 2026-09-17 | `archive/control/c19-official-v4-started-20260917` |
| `control/c19-r1-revision-authority-started-20260918` | `62e4f03a2b276fa00627c6c198fa4cd3b8d8c2f2` | 2026-09-18 | `archive/control/c19-r1-revision-authority-started-20260918` |
| `control/c19-r1-revision-authority-started-v2-20260918` | `a230e250021cea113c42d674da2bfc31dc0a3549` | 2026-09-18 | `archive/control/c19-r1-revision-authority-started-v2-20260918` |
| `control/c19-r2-fsa-state-tracker-started-v1-20260918` | `41df2685fe015140c8afa13e646554dd2e8c836b` | 2026-09-18 | `archive/control/c19-r2-fsa-state-tracker-started-v1-20260918` |
| `control/h5-event-routing-work-reduction-started-v1-20260918` | `058e90227cd48e1c10c6ecbaed01efdec1217d0e` | 2026-09-18 | `archive/control/h5-event-routing-work-reduction-started-v1-20260918` |
| `control/ni01-no-ignition-selective-prediction-started-v1-20260918` | `d3e4a5d6349e7e69f21ffc3554998aa72f1f9d3d` | 2026-09-18 | `archive/control/ni01-no-ignition-selective-prediction-started-v1-20260918` |
| `control/pd01-long-history-fading-memory-started-v1-20260918` | `0569e348b9d93aeee53fc58daf4b71ee92303d6c` | 2026-09-18 | `archive/control/pd01-long-history-fading-memory-started-v1-20260918` |
| `preserve/c19-official-v4-raw-c19-external-v2-official-v4` | `d8fcc5216ff24940836972816cb0ec8f11e4ba06` | 2026-09-17 | `archive/preserve/c19-official-v4-raw-c19-external-v2-official-v4` |
| `preserve/c19-r2-fsa-state-tracker-raw-c19-r2-fsa-state-tracker-official-v1` | `3628694294a6eb33b18a0b42a56bb5ad77fe7b94` | 2026-09-17 | `archive/preserve/c19-r2-fsa-state-tracker-raw-c19-r2-fsa-state-tracker-official-v1` |
| `preserve/h5-event-routing-work-reduction-raw-h5-event-routing-work-reduction-official-v1` | `ce5797eb584344db7a512e585506fb6c59ea475b` | 2026-09-18 | `archive/preserve/h5-event-routing-work-reduction-raw-h5-event-routing-work-reduction-official-v1` |
| `preserve/h7-r5-h7-r5-285a3a206b34c5982b9d4045-raw` | `a5e76e7eb117e0270cfdc138fb9da30d696aa7c0` | 2026-09-24 | `archive/preserve/h7-r5-h7-r5-285a3a206b34c5982b9d4045-raw` |
| `preserve/ni01-no-ignition-selective-prediction-raw-ni01-no-ignition-selective-prediction-official-v1` | `8a39cf70e397bb7588f948910f01ec58672ac814` | 2026-09-18 | `archive/preserve/ni01-no-ignition-selective-prediction-raw-ni01-no-ignition-selective-prediction-official-v1` |
| `preserve/pd01-long-history-fading-memory-raw-pd01-long-history-fading-memory-official-v1` | `65ae7a50ee2279ab5edc3ca43ea3bf69daecb881` | 2026-09-18 | `archive/preserve/pd01-long-history-fading-memory-raw-pd01-long-history-fading-memory-official-v1` |
| `readiness/raw-preservation-35204638939` | `8a4d0107a3251def652fd848a1da5b0731ff3283` | 2026-09-17 | `archive/readiness/raw-preservation-35204638939` |
| `research/main-h7-formal-r2-input-split-r75-cycle8` | `a7a3c82416af5bd3c8bf3340cc9276f161ddb0d0` | 2026-09-22 | `archive/research/main-h7-formal-r2-input-split-r75-cycle8` |
| `research/main-h7-formal-r5-runtime-identity-r88-cycle12` | `2f30b93f8f3cf226ef55ed5af7e341089d2c3c80` | 2026-09-23 | `archive/research/main-h7-formal-r5-runtime-identity-r88-cycle12` |

## 7. Candidate 33〜35

- cand33: 証拠として扱わない、監査可能な raw の provenance アーキテクチャ（`docs/research/candidate33_auditable_raw_provenance_architecture.md`）。
- cand34: D34-Q002 の開発段階の raw 応答を保全した（R94）。
- cand35: R100 の 1 バッチ（SHAM_STATE、POTENTIAL_NULL、ADAPTATION_NULL、JOINT_SUBTHRESHOLD_NULL、DELAYED_SHAM_32MS）を `DEVELOPMENT_ONLY_UNSCORED_ARCHITECTURE_RESPONSE` として保全した。採点はしておらず、confirmatory credit は 0。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `preserve/cand34-d34-q002-r94-raw-20260923` | `4d45f1135bcb607f1e663648cd8335333eb98de4` | 2026-09-23 | `archive/preserve/cand34-d34-q002-r94-raw-20260923` |
| `raw/cand35-r100-onebatch-20260923` | `afe4b7ad0f908f3b01eca9e391a2b05cb3be9a7a` | 2026-09-23 | `archive/raw/cand35-r100-onebatch-20260923` |
| `research/exploratory-sub-cand33-auditable-raw-r71-cycle2` | `71af7a36862eeb2b5d08c2a8f37462ed21acc972` | 2026-09-22 | `archive/research/exploratory-sub-cand33-auditable-raw-r71-cycle2` |

## 8. exploratory-sub（v0.5 実装の探索、すべて NON_EVIDENTIARY）

v0.5 の実装を合成入力で調べ、観測を既存の実装で説明できるかを問う探索。ライン A は v0.5 系で作業しているため、v0.5 の既知の性質として参照する価値がある。

**既存の実装で説明でき、REJECT になったもの**（新しい機構は不要）
- reward omission: 報酬を省略すると `reward_trace` が既定値 +1.0 に戻る。漸化式どおりの挙動。
- plasticity update-cap bias、receptor の適応後の極性反転、homeostasis の観測窓の分割: いずれも実装どおりの挙動。
- context-conditioned prediction、delayed action responsibility、delayed reward eligibility、endogenous prediction-error modulation、presemantic function transfer: ラベル付き事例との類似や、通常の縮約で再現できた。
- step state-hash semantics、outcome replay credit（契約自体が無効のため `REJECT_CURRENT_OBJECT_CONTRACT_INVALID`）。
- H1〜H4 の toy: 比較器に同じ情報を与えると、見かけの利得が消えた。H4 では、ワークスペースのゲートに多くの不確実性特徴を与えると利得が作れてしまう、という方法論上の教訓を得た。

**実装の性質として見つかったもの**（Architecture Study に昇格、または注意点）
- Assembly は Field に影響しない: 成熟した Assembly の活性化や読み出しが変わっても、`v04_result` と Field 状態は同一（`ASSEMBLY_RECOGNIZED_BUT_FIELD_IDENTICAL`）。v0.5 の Assembly は Field の後段の認識・読み出し層とみなせる。
- 部分入力の補完: 最近傍探索とルックアップで同じ受理と出力を再現できた（`FUNCTIONAL_PARTIAL_RECOGNITION_MATCHED_BY_NN_LOOKUP`）。
- outcome credit の上書き: `IntegratedV05Brain` の `pending_activation` と `AssemblyActionPolicy` の `pending` はどちらも 1 スロットで、次の決定が前の値を上書きする。遅延 outcome は、それを生んだ episode に結び付かない。
- 不応期の打ち消し: 不応期中は `potential += min(0, net_current)` となり、同時刻の興奮が抑制を打ち消す。
- receptor の同時刻入力: 同じ時刻の入力は、安定ソートの入力順と逐次の適応ゲインによって順序に依存する。
- temporal expectation: `ingest_pulses` のバッチの切り方で omission の発火時刻が変わる（期待値の更新が omission の判定より先に行われる）。
- topology fanout: 周期 `N / gcd(N, 11)` が receptor 数より小さいと、経路が数論的に重なる（エイリアシング）。
- 構造順序の非可換性: 原因は複製・刈り込みの判断と active-slot の履歴であり、イベント総量の上限ではない。
- top-k マージンの churn は、線形 top-k の超平面を横切ることで説明できる。prototype lock-in は観測の順序に依存する。
- endogenous continuation は、すでに予約された到着キューで説明できる。checkpoint の継続性も確認した。
- H9: スパイク値の入出力だけでは、完全スパイキングの境界を定義できない。decoder やフィルタの状態が、課題に関係する記憶を持ち得る。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `research/exploratory-sub-assembly-capacity-lockout-20260920` | `3cac844ca6a80725c87d7e681c23b703f35150c2` | 2026-09-20 | `archive/research/exploratory-sub-assembly-capacity-lockout-20260920` |
| `research/exploratory-sub-assembly-cascade-fallback-bridging-20260920` | `373f7d52af3b46a23ae976863a2eb5d73d982b5f` | 2026-09-20 | `archive/research/exploratory-sub-assembly-cascade-fallback-bridging-20260920` |
| `research/exploratory-sub-assembly-cluster-order-20260920` | `6f14715a856f3ae308d9dbe2d5bb35534823372c` | 2026-09-20 | `archive/research/exploratory-sub-assembly-cluster-order-20260920` |
| `research/exploratory-sub-assembly-feedback-mechanism-20260920` | `83cdcfbf7fe6f41f92b211a612e5dbeef4fc1801` | 2026-09-20 | `archive/research/exploratory-sub-assembly-feedback-mechanism-20260920` |
| `research/exploratory-sub-assembly-prototype-lockin-20260919` | `1a62f81eeb0295a94101c6bfe205c460fd9eedfc` | 2026-09-19 | `archive/research/exploratory-sub-assembly-prototype-lockin-20260919` |
| `research/exploratory-sub-assembly-readout-completion-20260920` | `20810fdd0c56a6ced99df4d46fade42798d3f4a0` | 2026-09-20 | `archive/research/exploratory-sub-assembly-readout-completion-20260920` |
| `research/exploratory-sub-assembly-unit-causal-selectivity-20260921` | `0c857a73cf34b58b737f686fd9af60769de3d306` | 2026-09-21 | `archive/research/exploratory-sub-assembly-unit-causal-selectivity-20260921` |
| `research/exploratory-sub-checkpoint-continuation-20260920` | `693a68f82b706c17b1d3848f9ac79f57794b57d6` | 2026-09-20 | `archive/research/exploratory-sub-checkpoint-continuation-20260920` |
| `research/exploratory-sub-context-conditioned-prediction-20260920` | `f0a4157d869561e4201aca1c37663305bc5c8a5d` | 2026-09-20 | `archive/research/exploratory-sub-context-conditioned-prediction-20260920` |
| `research/exploratory-sub-delayed-action-responsibility-20260920` | `411913e0b3a0493595969513bf0b7829c49cc248` | 2026-09-20 | `archive/research/exploratory-sub-delayed-action-responsibility-20260920` |
| `research/exploratory-sub-delayed-reward-eligibility-20260920` | `391b8b958e9869d3b10f2ca7c8d784353cc0ff2c` | 2026-09-20 | `archive/research/exploratory-sub-delayed-reward-eligibility-20260920` |
| `research/exploratory-sub-eligibility-history-specificity-20260920` | `6ddcb7fec39dd017fbfe172885a994a98b503021` | 2026-09-20 | `archive/research/exploratory-sub-eligibility-history-specificity-20260920` |
| `research/exploratory-sub-endogenous-continuation-20260920` | `af201c25d3a5e7f1fde15b07b82aa0aad77cbd3f` | 2026-09-20 | `archive/research/exploratory-sub-endogenous-continuation-20260920` |
| `research/exploratory-sub-endogenous-prediction-error-modulation-20260920` | `ae88a7bd5b6497b0b104eb87ffc55d07877865fa` | 2026-09-20 | `archive/research/exploratory-sub-endogenous-prediction-error-modulation-20260920` |
| `research/exploratory-sub-eval-order-dependence-20260920` | `4ed6de26ac0bf584189823a64abf6532b3291f59` | 2026-09-20 | `archive/research/exploratory-sub-eval-order-dependence-20260920` |
| `research/exploratory-sub-field-source-lineage-cap-20260920` | `21af9d2a5546cc081f4fe4472540ab8a17760c7c` | 2026-09-20 | `archive/research/exploratory-sub-field-source-lineage-cap-20260920` |
| `research/exploratory-sub-h1-competing-belief-reduction-20260918` | `b403205cdc86b5c5930a2031c4001ba68fd30ee9` | 2026-09-18 | `archive/research/exploratory-sub-h1-competing-belief-reduction-20260918` |
| `research/exploratory-sub-h2-residual-memory-reduction-20260918` | `5cd9f65bca71ee1a235c88c27d32e25f27c76745` | 2026-09-18 | `archive/research/exploratory-sub-h2-residual-memory-reduction-20260918` |
| `research/exploratory-sub-h3-correlation-reduction-20260918` | `678e38ae0035ca95c424c0fa1eb9343bed8b680b` | 2026-09-18 | `archive/research/exploratory-sub-h3-correlation-reduction-20260918` |
| `research/exploratory-sub-h4-abstention-equivalence-20260918` | `c66c6775319cb569229f5de621f07a61c010b080` | 2026-09-18 | `archive/research/exploratory-sub-h4-abstention-equivalence-20260918` |
| `research/exploratory-sub-h5-lazy-routing-20260917` | `cdcee56dc8d918236ed5e342d3e1712a770cd481` | 2026-09-17 | `archive/research/exploratory-sub-h5-lazy-routing-20260917` |
| `research/exploratory-sub-h7-trace-causality-20260917` | `3b5f122d287025bd9e0aec3a5266704236e6a3d5` | 2026-09-17 | `archive/research/exploratory-sub-h7-trace-causality-20260917` |
| `research/exploratory-sub-h9-decoder-state-boundary-20260917` | `874bc55ca7a01eba2e1a0d27459d6eaf7ff9d766` | 2026-09-17 | `archive/research/exploratory-sub-h9-decoder-state-boundary-20260917` |
| `research/exploratory-sub-homeostasis-receptor-dead-mask-20260920` | `8a2fa2efa7ac13ea7a1a835c14e8ea0f8013d71f` | 2026-09-20 | `archive/research/exploratory-sub-homeostasis-receptor-dead-mask-20260920` |
| `research/exploratory-sub-homeostasis-window-partition-20260919` | `cb8ea52a917e91b2aac6f1cd3de7c2a5e7573000` | 2026-09-19 | `archive/research/exploratory-sub-homeostasis-window-partition-20260919` |
| `research/exploratory-sub-nonlearning-action-visit-carryover-20260921` | `d4c23f6c15b504a89a420b26d0f0d185138a5bda` | 2026-09-21 | `archive/research/exploratory-sub-nonlearning-action-visit-carryover-20260921` |
| `research/exploratory-sub-outcome-credit-slot-overwrite-20260920` | `83eb00212eb9c877e8217c44dfb35a5563f04626` | 2026-09-20 | `archive/research/exploratory-sub-outcome-credit-slot-overwrite-20260920` |
| `research/exploratory-sub-plasticity-reward-omission-20260919` | `bdcd068db2f7d645e323d6fc7e4e2172bcc6d1cb` | 2026-09-19 | `archive/research/exploratory-sub-plasticity-reward-omission-20260919` |
| `research/exploratory-sub-plasticity-update-cap-bias-20260919` | `6444848f3cf9c4a92bfd6317591ac4e39ffea44f` | 2026-09-19 | `archive/research/exploratory-sub-plasticity-update-cap-bias-20260919` |
| `research/exploratory-sub-presemantic-function-transfer-20260920` | `c68da076d846d85ad556f875d632ab6f68d68453` | 2026-09-20 | `archive/research/exploratory-sub-presemantic-function-transfer-20260920` |
| `research/exploratory-sub-receptor-polarity-inversion-20260919` | `ddbaec1f91a9a02c18c9cc04ab45b529bd2410ef` | 2026-09-19 | `archive/research/exploratory-sub-receptor-polarity-inversion-20260919` |
| `research/exploratory-sub-receptor-sametime-permutation-20260920` | `61d1f740c9b83f4d327e22630c499145a1eeb453` | 2026-09-20 | `archive/research/exploratory-sub-receptor-sametime-permutation-20260920` |
| `research/exploratory-sub-refractory-inhibition-cancellation-20260920` | `7b1dff2b1b3677c4af37969364b74d119bd942a8` | 2026-09-20 | `archive/research/exploratory-sub-refractory-inhibition-cancellation-20260920` |
| `research/exploratory-sub-revision-authority-fsa-20260917` | `7bf67e39bfbd327e52a2db02304e08e987462e53` | 2026-09-17 | `archive/research/exploratory-sub-revision-authority-fsa-20260917` |
| `research/exploratory-sub-step-state-hash-semantics-20260921` | `83d11ba6e0e8aca3f6cda9e4ab9592c851cc0306` | 2026-09-21 | `archive/research/exploratory-sub-step-state-hash-semantics-20260921` |
| `research/exploratory-sub-structural-order-path-dependence-20260919` | `8156bba7b119fb831b7c28eac7cd900746f9876e` | 2026-09-19 | `archive/research/exploratory-sub-structural-order-path-dependence-20260919` |
| `research/exploratory-sub-temporal-expectation-batch-partition-20260919` | `7aa5d681a400173c09c55603a459d63a6aaf7b43` | 2026-09-19 | `archive/research/exploratory-sub-temporal-expectation-batch-partition-20260919` |
| `research/exploratory-sub-topk-margin-churn-20260919` | `2d6152601ebb395822b763990f6dfaf19110453c` | 2026-09-19 | `archive/research/exploratory-sub-topk-margin-churn-20260919` |
| `research/exploratory-sub-topology-fanout-aliasing-20260920` | `daaf9a865d4ba5911640d127f55dc8d44a75e078` | 2026-09-20 | `archive/research/exploratory-sub-topology-fanout-aliasing-20260920` |
| `research/exploratory-sub-unit-suppression-latent-state-20260920` | `a2b65919ade8c4fe33514aa686ae18db8e0889d3` | 2026-09-20 | `archive/research/exploratory-sub-unit-suppression-latent-state-20260920` |
| `research/exploratory-sub-v05-outcome-replay-credit-semantics-20260921` | `6fa2114ff5f68bb940abd21600a587b460293097` | 2026-09-21 | `archive/research/exploratory-sub-v05-outcome-replay-credit-semantics-20260921` |
| `research/exploratory-sub-v05-outcome-replay-credit-semantics-timeshift-20260921` | `5e5f04c27bb534fb31a81d25de0b6036e3854b73` | 2026-09-21 | `archive/research/exploratory-sub-v05-outcome-replay-credit-semantics-timeshift-20260921` |
| `research/exploratory-sub-v05-topology-config-binding-20260920` | `ddd80443dd670698397683b95742428045c74932` | 2026-09-20 | `archive/research/exploratory-sub-v05-topology-config-binding-20260920` |

## 9. MAIN Architecture Study（v0.5 の契約確認）

prototype lock-in、top-k の持続増幅、構造順序、temporal batch、refractory の電流計算、topology config、unit suppression、homeostasis の母集団、receptor の同時性・順序、遅延 outcome の呼び出し側の契約、Assembly の成熟容量・ライフサイクル、cluster-order の到達性、Assembly の因果必要性（分布的対照、R32/R33 PRE_FORMAL）、単位の因果選択性（R29）、四段 outcome-blind パイプラインの適合（R39/R40）、R50 の意味的作業の局在化。ほとんどは契約・ハーネス・静的事実を固定した段階の記録。確認できた結論は次の 2 つ。
- homeostasis: receptor や入力層のスパイクも含め、渡されたすべてのスパイクを 1 つの集計母集団として `dead_streak` と `active_unit_fraction` を計算している。
- 遅延 outcome: 既存の呼び出し側は、すべて対応する `process_episode` の後で、間に別の episode を挟まずに `learn_outcome` を呼んでいる。このため、§8 の単一スロットの上書きは、現行の呼び出し方では表に出ないと読める（この文書での推論）。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `research/main-assembly-cluster-order-supported-reachability-arch-study-20260920` | `7a8fb2698da33ca07203123d1c5ad7dc510ac8e1` | 2026-09-20 | `archive/research/main-assembly-cluster-order-supported-reachability-arch-study-20260920` |
| `research/main-assembly-crosscascade-fallback-segmentation-arch-study-20260920` | `388799d9880d7b472417a680f288da13f4fd9b41` | 2026-09-20 | `archive/research/main-assembly-crosscascade-fallback-segmentation-arch-study-20260920` |
| `research/main-assembly-mature-capacity-lifecycle-contract-arch-study-20260920` | `13239163f6fecb2b61ea2189a5a94ba12b6cb3d6` | 2026-09-20 | `archive/research/main-assembly-mature-capacity-lifecycle-contract-arch-study-20260920` |
| `research/main-assembly-prototype-lockin-arch-study-20260919` | `7d9b90e58ee088ff2b4187d3c62c5e568148e6aa` | 2026-09-19 | `archive/research/main-assembly-prototype-lockin-arch-study-20260919` |
| `research/main-eligibility-timebase-partition-invariance-20260921` | `0430e98e241ae543a03bc750a3c977fe55d17bb7` | 2026-09-21 | `archive/research/main-eligibility-timebase-partition-invariance-20260921` |
| `research/main-outcome-blind-four-stage-pipeline-conformance-arch-20260921` | `168883bd316985537e404c6aad3a7ac03202e28a` | 2026-09-21 | `archive/research/main-outcome-blind-four-stage-pipeline-conformance-arch-20260921` |
| `research/main-refractory-current-accounting-arch-study-20260920` | `4589192d927e40cf7a05cf8a94207efb42ebbc65` | 2026-09-20 | `archive/research/main-refractory-current-accounting-arch-study-20260920` |
| `research/main-semantic-active-work-localization-r50-cycle2` | `d090fd2e57680c5a97b9fd0d036fc65a008078ec` | 2026-09-22 | `archive/research/main-semantic-active-work-localization-r50-cycle2` |
| `research/main-structural-order-path-arch-study-20260919` | `6a53ee36259bca31b77024245e5ab0a9ef5ec405` | 2026-09-19 | `archive/research/main-structural-order-path-arch-study-20260919` |
| `research/main-temporal-batch-partition-arch-study-20260920` | `7fa4391bbf34cf25e10b708ce64acddf07bf7f42` | 2026-09-20 | `archive/research/main-temporal-batch-partition-arch-study-20260920` |
| `research/main-topk-persistent-amplification-arch-study-20260919` | `04ced2b97ed088bb2cdb086d164a86212741e601` | 2026-09-19 | `archive/research/main-topk-persistent-amplification-arch-study-20260919` |
| `research/main-v05-assembly-set-causal-necessity-distributional-controls-arch-20260921` | `b907403e972af7df8a6502dfe4c54bdbb0d23475` | 2026-09-21 | `archive/research/main-v05-assembly-set-causal-necessity-distributional-controls-arch-20260921` |
| `research/main-v05-assembly-unit-causal-selectivity-matched-load-arch-20260921` | `b2547429823be29a2547419c80c40fb2138dfdc9` | 2026-09-21 | `archive/research/main-v05-assembly-unit-causal-selectivity-matched-load-arch-20260921` |
| `research/main-v05-delayed-outcome-caller-contract-arch-study-20260920` | `c79c5434222a6d018931dc1752e7f0074c23854b` | 2026-09-20 | `archive/research/main-v05-delayed-outcome-caller-contract-arch-study-20260920` |
| `research/main-v05-homeostasis-population-contract-arch-study-20260920` | `81af6ac56c31d169b591bc30854d0efa9d0bac8c` | 2026-09-20 | `archive/research/main-v05-homeostasis-population-contract-arch-study-20260920` |
| `research/main-v05-receptor-simultaneity-ordering-contract-arch-study-20260920` | `705b652f0eb426c7e39a75a9f901be10483d0e63` | 2026-09-20 | `archive/research/main-v05-receptor-simultaneity-ordering-contract-arch-study-20260920` |
| `research/main-v05-topology-config-contract-arch-study-20260920` | `4a15a91edb8e92b89cda960f533590f7b46a70f2` | 2026-09-20 | `archive/research/main-v05-topology-config-contract-arch-study-20260920` |
| `research/main-v05-unit-suppression-transient-semantics-arch-study-20260920` | `2ef4b24f8e7ef8577ebbcb0328e7b3476bc24336` | 2026-09-20 | `archive/research/main-v05-unit-suppression-transient-semantics-arch-study-20260920` |

## 10. Forge の理論 probe と運用ツール

- TH-002 static addressability: `FORGE_DEAD_END`。直交する署名による重ね合わせと「選択的な修正」は、代数的には通常のアドレス指定可能な記憶であり、同じ内容キーを使う key-value 表で完全に再現できる。
- TH-001 Q0 対 QI の適応、RVT35 の因果機会、再帰的な継続、座標を持たない状態の局所 witness、receptor 記憶や Assembly 抑制の probe: v04/v05 の部品で作った小さな probe。結論の記録はブランチ内にない（確認できた範囲）。
- causal-opportunity node resilience、completion の action preview・predictor bridge・replay: orchestrator の完了処理を補助する試作と履歴。
- `forge/20260927-causal-online-scope-router-a` は main の SB002 が参照しているため、残す区分（c3）にした。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `forge/20260923-receptor-suppression-probes-a` | `c366c4054d2834003fcca20d49b8fc9ad4203edc` | 2026-09-23 | `archive/forge/20260923-receptor-suppression-probes-a` |
| `forge/20260924-coordinate-null-local-witness` | `c5bd7af762e2ddcbc5662859bfee86d841a6ca47` | 2026-09-24 | `archive/forge/20260924-coordinate-null-local-witness` |
| `forge/20260924-recurrent-continuation-a` | `17b2673cd0417fdf931264a71d8df1f9c1c21f23` | 2026-09-24 | `archive/forge/20260924-recurrent-continuation-a` |
| `forge/20260924-rvt35-causal-opportunity-a` | `58b6f3f05c56232ec4913d48635bd26641d73fe5` | 2026-09-24 | `archive/forge/20260924-rvt35-causal-opportunity-a` |
| `forge/20260924-th001-q0-qi-adaptation-a` | `e2dbe3a5a0db812f777b789a6878af8a0d3eee0f` | 2026-09-24 | `archive/forge/20260924-th001-q0-qi-adaptation-a` |
| `forge/20260925-1037-parked-observation-record` | `14e7bb4aa51b33833a24d29b0ea0a0c61062f5ba` | 2026-09-25 | `archive/forge/20260925-1037-parked-observation-record` |
| `forge/20260925-1237-completion-replay-history` | `58fad6a4e78f12ad15632dff5f406b63227ab1b7` | 2026-09-25 | `archive/forge/20260925-1237-completion-replay-history` |
| `forge/20260925-completion-action-preview-a` | `f3a04d175f5add1018f4aa2280dff9bc0fd2d24e` | 2026-09-25 | `archive/forge/20260925-completion-action-preview-a` |
| `forge/20260925-completion-predictor-bridge-record` | `51a8b8117ef602a8840fa7a2b753dfecf974364f` | 2026-09-25 | `archive/forge/20260925-completion-predictor-bridge-record` |
| `forge/20260925-completion-replay-preview-a` | `7037e5024e791f8ecb545a0675637f39d3c41383` | 2026-09-25 | `archive/forge/20260925-completion-replay-preview-a` |
| `forge/20260928-causal-opportunity-node-resilience-a` | `d3c28d579ddb00099471975e3a967863d752d32e` | 2026-09-28 | `archive/forge/20260928-causal-opportunity-node-resilience-a` |
| `forge/th002-static-addressability-kill-20260924` | `7db8abb08e7862e3bb98c985f2e7ec4d81cd9d16` | 2026-09-24 | `archive/forge/th002-static-addressability-kill-20260924` |

## 11. FLY-0（ハエに着想した感覚運動ループ、NON_EVIDENTIARY）

- 目的（main の `DECISION_LOG.md` にも 1 行ある）: ハエを模した構造化トポロジー、次数を保った張り替え、ランダムスパースを、なるべく同じ資源条件で比べる。
- 前半の主な発見（2026-09-28、`reports/fast_forge/history/2026-09-28/2337-fly0-lateral-surface-repair-diagnosis.md`）: 統合ループの CI では、張り替え版とランダムスパース版が機能する基準にならなかった。原因は対照群の作り方にあった。構造化版は左右対称だが、張り替え版は役割の対の中だけで、ランダム版は役割だけで配線しており、宣言した左右の感覚運動インターフェースを保っていなかった。構造化版は反対側の運動イベントが 0 なのに、対照群では同側と反対側がほぼ均等に出た。修正案は、送り手と受け手の左右も保ったまま張り替えること。ローカルでの再構成では、128 ユニット・512 辺と各ノードの次数を保ったまま反対側の運動イベントが 0 になった（リポジトリでの検証は未実施）。比較の前提として、対照群は宣言したインターフェースを保つ必要がある。
- 後半（09-28〜10-01）: 共通作業カウンタ、フィードバックの生存照合、outcome と受領の相関、typed ascending semantics、照合の受付ゲート、証明の同一性ガード、上流の受領検証、resync（CAS ガード、系譜フェンス、長時間アンカー）、bounded horizon からの回復（R25）、因果フロンティア（R27）、発行時の由来の紐付け（R28）、WORLD コミットの系譜結合（R29）、単一権限での系譜の競合（R32）。分散した受領や照合の整合性を確かめる部品群で、多くは CI green まで進んだ。一部（R26 長時間受け入れ、R29 公開、テスト作成）は自動化の書き込み拒否で止まった。scientific credit は 0。
- 早期の部品（トポロジー probe、階層ループ、資源の正規化、相互作用のアブレーション、bottom-up フィードバック）は、前回の整理で既に `archive/forge/20260928-fly0-*` タグになっている。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `forge/20260928-fly0-common-work-counter-a` | `9ed4cb3286bf9f5a9919862b8dad5127662ac79c` | 2026-09-28 | `archive/forge/20260928-fly0-common-work-counter-a` |
| `forge/20260929-fly0-feedback-liveness-reconciliation-a` | `1dc961d3bc76acc074fc3fed50dd03b92e2e5b0d` | 2026-09-29 | `archive/forge/20260929-fly0-feedback-liveness-reconciliation-a` |
| `forge/20260929-fly0-outcome-receipt-correlation-a` | `674ace66a4c7d404954138a0c7a941a7f7f210f0` | 2026-09-29 | `archive/forge/20260929-fly0-outcome-receipt-correlation-a` |
| `forge/20260929-fly0-proof-identity-replay-guard-b` | `75d8fa497e3faaa4568a613566eed36d8d4f0ab4` | 2026-09-30 | `archive/forge/20260929-fly0-proof-identity-replay-guard-b` |
| `forge/20260929-fly0-reconciliation-admission-gate-a` | `a9ff8acf8997c17a07ebde70c46a1b0c87a5440c` | 2026-09-29 | `archive/forge/20260929-fly0-reconciliation-admission-gate-a` |
| `forge/20260929-fly0-reconciliation-proof-identity-a` | `ea1de5d461340e4814d3309035ce547fa7cc2de4` | 2026-09-29 | `archive/forge/20260929-fly0-reconciliation-proof-identity-a` |
| `forge/20260929-fly0-typed-ascending-semantics-a` | `fefca5230905712bef1a874c1f4f69ef823f6fb0` | 2026-09-29 | `archive/forge/20260929-fly0-typed-ascending-semantics-a` |
| `forge/20260930-fly0-bounded-horizon-recovery-a` | `22f64c3972f69483782e01e50349db1d4e9007c1` | 2026-09-30 | `archive/forge/20260930-fly0-bounded-horizon-recovery-a` |
| `forge/20260930-fly0-causal-frontier-a` | `c2c4edf5596a75906318a7f8eee51ee393a15370` | 2026-09-30 | `archive/forge/20260930-fly0-causal-frontier-a` |
| `forge/20260930-fly0-issue-time-provenance-binding-a` | `0e18b119be47c62f94ef6aa3ca9601b60b3fe628` | 2026-09-30 | `archive/forge/20260930-fly0-issue-time-provenance-binding-a` |
| `forge/20260930-fly0-resync-anchor-long-running-a` | `ae0e6134a34b21c24586fbe6f25ecffa457c8598` | 2026-09-30 | `archive/forge/20260930-fly0-resync-anchor-long-running-a` |
| `forge/20260930-fly0-resync-cas-guard-a` | `4821a6642d9cf26c1eba803f96296a0900e02f26` | 2026-09-30 | `archive/forge/20260930-fly0-resync-cas-guard-a` |
| `forge/20260930-fly0-resync-lineage-fence-a` | `b6adfc38935fa4c4b8f2bd15b2c87ef26f2407ef` | 2026-09-30 | `archive/forge/20260930-fly0-resync-lineage-fence-a` |
| `forge/20260930-fly0-upstream-receipt-validator-a` | `49911964a7beda90c6b08db98a47e2eba653daa9` | 2026-09-30 | `archive/forge/20260930-fly0-upstream-receipt-validator-a` |
| `forge/20261001-fly0-single-authority-lineage-race-a` | `6297304e8f51520ce1b1ca609d66b6f6596cbd2e` | 2026-10-01 | `archive/forge/20261001-fly0-single-authority-lineage-race-a` |
| `forge/20261001-fly0-world-commit-lineage-join-a` | `251763b2c3130d3ad5bc26c19dc892fe4701c0a4` | 2026-10-01 | `archive/forge/20261001-fly0-world-commit-lineage-join-a` |

## 12. 環境 admission probe（2026-10-09〜12）

CPython 3.14.8（Ubuntu 24.04、x64）のランタイムに対し、C2・C7・C12・C15 の native seam へ進む前に、読み込まれるファイルの由来を一回ずつ確かめる observation-only の probe。
- C12 bootstrap: 最初の実行は `OUTSIDE_APPROVED_ROOT` だったが、どのパスが拒否されたかは特定できなかった。そこで、段階・序数・ルート区分だけを記録する診断を追加した（rev3）。
- C12 の関数参照と closure: 最初の正確な関数参照で `FUNCTION_REFERENCES_UNRESOLVED`（exit 2）。closure cell の同一性を、内容を読む前に保存する後継を用意した。
- C15 locale closure（`transfer/c15-locale-source-20261012`）: 公式配布物 4 点（actions/python-versions の 3.14.8 tarball、Ubuntu の libc6・libc-bin・libssl3t64）を SHA256 で固定し、ランタイムの参照に使う案を作った。採用するかどうかはユーザー判断として残っている。
- native/C7 互換 probe: 合成 dataclass fixture を使った互換性の確認。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `probe/c12-bootstrap-diagnostic-20261009T1335Z` | `f91cc78b698499f8563da5c2c3468e104cda067d` | 2026-10-09 | `archive/probe/c12-bootstrap-diagnostic-20261009T1335Z` |
| `probe/c12-bootstrap-taxonomy-20261009T1352Z` | `8cca5c9e83f62a6f985d9a053b8cd11c758d7eed` | 2026-10-09 | `archive/probe/c12-bootstrap-taxonomy-20261009T1352Z` |
| `probe/c12-closure-diagnostic-20261010T1454Z` | `aa6a4009b5ae47eca3c94f9ff4196067a703bd0d` | 2026-10-10 | `archive/probe/c12-closure-diagnostic-20261010T1454Z` |
| `probe/c12-function-reference-20261010T0015Z` | `e7392e10b44f69c03fe7ea48fe27631e546b4694` | 2026-10-10 | `archive/probe/c12-function-reference-20261010T0015Z` |
| `probe/c12-locale-exact-20261009T1713Z` | `3486ee6073cbd40301edf057edac619c4c3b7a1c` | 2026-10-10 | `archive/probe/c12-locale-exact-20261009T1713Z` |
| `probe/c12-runtime-capture-20261009T1236Z` | `746c88a75dc8725429514d210c753d5ee456d897` | 2026-10-09 | `archive/probe/c12-runtime-capture-20261009T1236Z` |
| `probe/c7compat-3148-20261009T1008Z` | `ad49770c892b6bd8bd056cef9d522d2377fc3bc3` | 2026-10-09 | `archive/probe/c7compat-3148-20261009T1008Z` |
| `probe/nativecompat-3148-20261009T0949Z` | `a36816963e5b504b2d57101327cadc8a37c0f2a7` | 2026-10-09 | `archive/probe/nativecompat-3148-20261009T0949Z` |
| `transfer/c15-locale-source-20261012` | `be2cd84b12e8fc620e5b4ac46d6f5e8d53ac989d` | 2026-10-12 | `archive/transfer/c15-locale-source-20261012` |

## 13. 運用（ops）

- P0 永続化障害 `INC-GITHUB-PERSISTENCE-20260925-001`: リポジトリ全体の書き込み障害ではない。主因は、自動化の実行時に、文脈によって変更が安全拒否されたこと（PR 作成、履歴の追記など。カナリアでは `PRE_GITHUB_OPENAI_SAFETY_REFUSAL` が 3 回続いた）。ここに非原子的な複数書き込み（history・latest・state）が重なり、部分的な不整合に広がった。payload の bisect でも切り分けた。教訓は、追記専用の履歴を正本とし、latest・state はキャッシュとして扱うこと。
- `ops/repository-steward`: G1〜G39 のリポジトリ監査記録（09-16〜10-01）。
- `ops/scheduler-registry`: スケジューラ定義の台帳と変更記録（09-18〜22）。main は後に `docs/scheduler/` の体系（#154・#161）へ移った。
- `ops/control-brain-handoff` と `ops/orchestrator-run-report` は main の artifacts が head SHA を参照しているため、残す区分（c3）にした。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `ops/p0-action-canary-20260926-2250` | `76c014cda1bf4139285be16d73e6dbc5b62124b8` | 2026-09-26 | `archive/ops/p0-action-canary-20260926-2250` |
| `ops/p0-ref-action-canary-20260926-1052` | `0094bb6817ad947fa7cb839d4cf4a3da70aa74c8` | 2026-09-26 | `archive/ops/p0-ref-action-canary-20260926-1052` |
| `ops/repository-steward` | `6cbc64bb444784796898c30c6ba99d7c4135cf8f` | 2026-10-01 | `archive/ops/repository-steward` |
| `ops/scheduler-registry` | `0b8efc7bf25540a1f0f8df0f4dda072e35d3e4d7` | 2026-09-22 | `archive/ops/scheduler-registry` |

## 14. その他

- C07 H9 の完全スパイキング readiness 監査（`artifacts/spiking/h9_fully_spiking_readiness/report.md`）。
- LP01: 実際の系譜に基づく因果クレジットの仕様。前向きに見た意味上のギャップと「価値の高い次手はない」という判断を記録した（`docs/research/lp01-semantic-gap.md`）。
- terminal provenance accounting v2 のモデル（`docs/TERMINAL_PROVENANCE_ACCOUNTING_V2.md`）。

| ブランチ | 元SHA | 最終コミット | archiveタグ |
|---|---|---|---|
| `research/c07-h9-fully-spiking-readiness-sub-20260917` | `9480da3d77dfee4766b28757f1a164f5cd4dac26` | 2026-09-17 | `archive/research/c07-h9-fully-spiking-readiness-sub-20260917` |
| `research/lp01-actual-lineage-causal-credit-spec-20260918` | `f6d59a55730c5f99cd7f30470847fc3f175bdf64` | 2026-09-18 | `archive/research/lp01-actual-lineage-causal-credit-spec-20260918` |
| `research/methods-terminal-provenance-v2-sub-20260917` | `d5317485a591439cb52d52b649b4930964cf2b3a` | 2026-09-17 | `archive/research/methods-terminal-provenance-v2-sub-20260917` |
