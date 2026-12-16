# 片づけ予定のブランチ

2026-12-17 時点で、もう動いていないブランチの一覧です。どれも `main` に入っていない作業を含むことがあるので、
消す前に下の名前とコミットで `archive/branch/<元の名前>` のタグを作ります。

この環境からはタグを作れなかったため、ブランチはまだ消していません。タグを作れる人（ゆうきさん、またはタグを作れるエージェント）は、
リポジトリの最新の手元コピーで次を実行すると、タグを作って push し、ブランチを消します。

```bash
git fetch origin
while read -r name sha; do
  git tag -a "archive/branch/$name" "$sha" -m "Archived branch $name" &&
  git push origin "refs/tags/archive/branch/$name" &&
  git push origin --delete "$name"
done < <(grep -E '^\| `' archive/BRANCHES.md | sed -E 's/^\| `([^`]+)` \| `([0-9a-f]+)`.*/\1 \2/')
```

戻すときは `git checkout -b <元の名前> archive/branch/<元の名前>` です。

| ブランチ | コミット | 最終更新 | PR |
|---|---|---|---|
| `codex/c01-c10-integration` | `58de31363a9c7008a7bbde969a2aaf87a051d3e6` | 2026-08-23 |  |
| `control/cx01-candidate-002-started-20260913` | `8216d41a57e6933443d38dfc8d93f9188e423d0c` | 2026-09-13 |  |
| `docs/past-branch-knowledge-20261216` | `31a121e6188daf5fd8021ef07d23ec0dc272eba5` | 2026-12-16 | #206 (マージ済み) |
| `dot/g0-fail-dispose-reviewed-source-20261002` | `0a9a5123b1645fc462f95de8caddb8170b1020c5` | 2026-10-02 |  |
| `dot/g0-joint-execution-prep-20261002` | `c9b0706cd50793f26efbb2602f83124f4ee2f173` | 2026-10-02 |  |
| `fix/pin-ruff-version` | `514d6e556d5f4b84a9e2b2515399fc11f0a91df7` | 2026-12-16 | #202 (マージ済み) |
| `forge/20260925-predictive-state-revision-loop-a` | `02fd9d24337432ac7121599f3361392d87e2fc5e` | 2026-09-25 |  |
| `forge/20260927-causal-online-scope-router-a` | `164ce39b99fbfa7146e439215c804c638305dea3` | 2026-09-27 |  |
| `freeze/cx01-002-source` | `e8483968ce43076b4c3fd04c76e62106e2031769` | 2026-09-11 |  |
| `independent/workspace-contention-20261001` | `0e867cb54bcafbfaf780854fc82679110b753053` | 2026-10-01 |  |
| `ops/control-brain-handoff` | `442346a66d183fd08597d9dd4972e1e399554ddc` | 2026-10-01 |  |
| `ops/evidence-analyst-handoff` | `6eabb82d512db004d2bc411bd494f2bbea584ea4` | 2026-10-01 |  |
| `ops/evidence-persistence-requests` | `6aa74180364ecae5acca90ff33140017d34249b6` | 2026-10-01 |  |
| `ops/external-research-audit-handoff` | `6025ce14f4137caed2bfb34290514e6f64c25053` | 2026-10-01 |  |
| `ops/human-directives` | `8ce979b9ec0bc7eede5225c0403698f8886d3e8d` | 2026-09-28 |  |
| `ops/methodology-calibration-audit` | `85267c9cae49bc61358c501ba36f5e9061421790` | 2026-09-30 |  |
| `ops/orchestrator-run-report` | `e6b99bcce4201e3b4a4b36cae4a4cd5f5966b79a` | 2026-10-01 |  |
| `ops/utility-orchestrator-requests` | `4d4c4cc65e5ecf1add72d032fe9195b7f2fad1d7` | 2026-10-01 |  |
| `preserve/cx01-candidate-002-formal-34742073336` | `6d45928827209cd763a2879494d85838df38b96f` | 2026-09-13 |  |
| `research/exploratory-sub-h6-workspace-accounting-20260917` | `3904596cdb6377fc460435bf1b8a6dcdadff4fab` | 2026-09-17 |  |
| `research/g0-v3-option-r-20261125` | `f674d15dd2c49f21b7ed65bfaeb3a7015735484b` | 2026-11-25 | #199 |
| `research/shared-prefix-plasticity-20261001` | `5db18164bad1c8cb46976da9e9422f2b0f13b3be` | 2026-10-02 | #173 |
| `research/temporal-causal-triage-20261001` | `397f85199e76b8cfc1dd5b8f04006294bdf1ef3e` | 2026-10-02 | #171 |
| `research/temporal-loop-contract-20261001` | `1b666f30d66169dc49080702022a02b2e9cd45af` | 2026-10-02 |  |
| `system-build/m1-post-integration-robustness-20260928` | `16e5b3fc48edea770f93f119f6c9a63ba7c1f301` | 2026-10-01 | #164 |
| `v04` | `af119370f07b5b3bff98026e6ee87b076ce0957b` | 2026-08-29 |  |
| `v05` | `e45c202f9d0774617b8f985b46f2bbc98ec42868` | 2026-08-28 |  |

`claude/*`、`claude-duet/*`、`salmonmikan/sparkbrain-*`、`feat/v05-assembly-revision` は進行中なので対象外です。
