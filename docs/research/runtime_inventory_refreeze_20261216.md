# G0 v2/v3 と M1経路の実行時ソース一覧の再凍結（2026-12-16）

- **理由。** #205 が `src/sparkbrain/v05/revision.py`（既定無効のAssembly改訂機能）を追加した。G0 v2/v3 と M1 経路の凍結契約は `src/sparkbrain` 配下の全 `.py` を固定しているため、一覧に1件を加えて（157→158）再凍結した。他の実行時ソースの内容は変わっていない。
- **承認。** オーナー（Orca経由、2026-12-16）。ツール `scripts/refreeze_runtime_inventory_20261216.py` はオーナーが手元で実行した。
- **旧固定の再現。** 再凍結前のファイルはコミット `0e640d82ac323191f9c544dce8affcf751d00ea7`（main、#202 マージ後）にある。`git show 0e640d82:<path>` で取り出せる。
- **方法。** 3つの一覧JSON（M1の source_contract と three_observation_call_plan、G0 v2/v3 共有の source_contract）に新しいファイルを加えた。そのうえで、変わったファイルのSHA-256と、G0 v2/v3 実行オブジェクトのダイジェストを、それを固定する追跡ファイル（artifacts・scripts・tests）へ、変化がなくなるまで置き換えた。過去の経緯を書いた `*.md` と、公開時点の一覧 `scripts/g0_prelaunch/published_baseline_inventory.json` は書き換えていない。
- **影響。** G0 v3 の準備ドラフト #199 は、この再凍結に合わせて rebase が必要。今後 src を追加・変更する場合（ラインBの engine.py など）も、同じツールで再凍結できる（`INVENTORIES` と件数を確認すること）。

## 新旧ダイジェストの対応（15件）

| 対象 | 旧 | 新 |
|---|---|---|
| artifacts/research/assembly_m1_g0_v2_20261002/freeze.json | `4cf71c52ef6d45338c87849dc5db1f7124d3945961d6b70325ac5b97244aca94` | `cb3913a8b8968bd92c877ff339cd8473710288be9516c4746c093c68e86f922b` |
| artifacts/research/assembly_m1_g0_v2_20261002/preparation_validation.json | `dc5496417b6cba36490dc9dd8f1f3ff49642264307c448579da0bbde9991338c` | `ff92f0574a2ffc3d621aba15f48513b4ec328bf7ab83ff3fec994e966c30516f` |
| artifacts/research/assembly_m1_g0_v2_20261002/proposal.json | `faeba31ba8abd90b9e89d4fcf14ae180b08ce24f007791804c5682772467343d` | `7c564923853d440e257a1189930c5e5c10e0835f5325b8b35f8e16d6ef71602d` |
| artifacts/research/assembly_m1_g0_v2_20261002/protocol.json | `5c10cb2bbfa3b3cb07995fea2a9567fc895783e39d720c2d735ffbb7aff67d39` | `1550275de8ec460574e7fc333c3a02a02dc92abf30e6e3a0c080284430e47cb6` |
| artifacts/research/assembly_m1_g0_v2_20261002/source_contract.json | `61b9025247ff89909e6cf2f2f326f09b1cff050b27c66d3b0dc0ac770cbe9278` | `d1c57ab490e953fb9f3f766f3a8a401ca77202feaf56012ee7020c6ee4c00a84` |
| artifacts/research/assembly_m1_g0_v3_20261003/freeze.json | `cb24fab98baa1a0d061ec92eaad24b759e7765e09adefbe918bb9281e8ca994e` | `9d363224184548684c38b6fa3407464c084b09b0f6655e92b9546867603c1b3e` |
| artifacts/research/assembly_m1_g0_v3_20261003/proposal.json | `ad0ae236a64ccdea554e45865c6cdbd4b5a4a3dc5bcdeb9fab14879ce101f4b8` | `8e8e5e9446b0a056a7500daf8ff97745f9f906faf3ad3c517ea08d40cc9885b1` |
| artifacts/research/assembly_m1_g0_v3_20261003/protocol.json | `9a27c72043e47ff8731ebabae95ba16a37a170e8d220133e307f3930bd64c146` | `d1200bb63f920aa0c56a3a51474771cab4e8ec1b73733d5107fb905599eca330` |
| artifacts/research/assembly_m1_path_v1_20261002/source_contract.json | `9271da62e7de489b3343ba869aa2c96a2a1007ab9d37d481b0c445b30193a8ae` | `423c73ad0a1edb102082cc155e540f07461f59bbbebe118fe18355109217263c` |
| artifacts/research/assembly_m1_path_v1_20261002/three_observation_call_plan.json | `db96445c0d6dd502f19f905569f2cabf27a22d6bd6b76ea0b782f463a9bdf180` | `bf4f43fc6637cc8e4389152a8795d6f08f9773de90270590f9285857c1612e69` |
| execution object G0_V2 | `f7a84845f580f71f0ffa53d5349d44b6b1c98cdfc94ec801a18df2b08e8b4cf2` | `28b89747a2ecb7c42afe55a20ecb6e11594bcac88f3af36fd53a992e318255e0` |
| execution object G0_V3 | `c62b43f241f7fc1aa76978de3e7a20eed073e6729332fd2500dafd1717d9257e` | `00e4f93a40a094f117244418d7f4d399e90e18f1c984062aee7d2ada56809bce` |
| scripts/g0_execution_objects.py | `6200d40d79ee514392d616a5e7d1d08b6024df023231f7e09a0c70f078da9af7` | `5376696c60fba820b74089b7f31f010a24e11ead4e7f1828be61455eec5aba38` |
| scripts/verify_m1_path_source.py | `3880d7dc900a3358e40ea260a846cd925feda2846c833fe5df3608bb199ca3d4` | `c12bb36b34eb0802815cea598aedd9f06e2b6720de1aa78913e2b9be6a82f9d5` |
| tests/test_g0_v3_environment.py | `a081248055e8e4547d995746893ef33905782e40001ceda45e37275cf68551a8` | `1374c456e767ab54af37dd90b8e798ac19cf800bb8a3757b104141ef5010ac1b` |

機械可読の記録は [runtime_inventory_refreeze_20261216.json](runtime_inventory_refreeze_20261216.json)。
