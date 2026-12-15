# 案例 2 · 24MB 大文件往返 ＋ 同名/同哈希去重分支显式回执

- **任务**：验证较大文件（24,000,000 字节）上传下载往返一致；并验证重复上传同内容同名字时
  插件不假装写新字节，而是显式回执去重分支（exist / rapidUpload）。
- **输入**：`case2.bin` = 24MB os.urandom；云名 `case2_large_<ts>.bin`；
  去重演示＝把案例 1 的同一本地文件以同一云名再传一次。
- **步骤**：
  1. `yun139_upload local_path=case2.bin parent_path=/yun139-plugin-test name=case2_large_<ts>.bin`；
  2. `yun139_download path=…/case2_large_<ts>.bin dest_path=case2_back.bin`，比 sha；
  3. `yun139_upload local_path=case1.bin parent_path=… name=case1_roundtrip_<ts>.bin`（重复）。
- **预期**：24MB 三方 sha 一致；重复上传回执含 `exist:true` 或 `rapidUpload:true`，
  且 fileId 指向已有文件、sha 与源一致。
- **实测**（2026-12-15 00:38 UTC）：
  - upload：fileId `FnYOLrNk0RYnqel6yFk5Cz47pljCatE4J`，size 24000000，
    sha256 `03cc28f2f39e90e904e83a39eb52a2e8b1fdad77cd046e0bf96242020a28b8fe`
  - download：size 24000000，sha256 `03cc28f2…28b8fe`（同上）→ **MATCH = true**
  - 重复上传回执：`{"exist": true, "fileId": "FkvjZTO9zfgEo6V4FU4pM3oGSxNCs83WB",
    "fileName": "case1_roundtrip_20261215003848.bin", "size": 300000,
    "sha256": "ddcbf64e…44f6a0"}` → 去重分支显式、未产生新文件。
- **复现**：`cases/run_cases.py`。
- **备注**：单分片上传（parallelUpload=False）；24MB 一次 PUT 成功。网络失败时 create/PUT/complete
  各重试 3 次（本例未触发重试，重试路径见 main.py `_post`/upload 循环）。