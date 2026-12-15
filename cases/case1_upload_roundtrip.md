# 案例 1 · 上传 → 列目录 → 回下载，逐字节 MATCH

- **任务**：把本地随机二进制文件上传到移动云盘指定目录，列目录确认在云，再下载回本地，
  三方 SHA-256（本地源 / 上传回执 / 下载回执）一致。
- **输入**：`case1.bin` = 300,000 字节 os.urandom；目标目录 `/yun139-plugin-test`；
  云名 `case1_roundtrip_<UTC时间戳>.bin`（每跑唯一，避免同名去重分支干扰）。
- **步骤**：
  1. `yun139_find keyword=yun139-plugin-test path=/ max_depth=1`，无命中则 `yun139_mkdir`；
  2. `yun139_upload local_path=case1.bin parent_path=/yun139-plugin-test name=case1_roundtrip_<ts>.bin`；
  3. `yun139_ls path=/yun139-plugin-test` 核对 name/size/fileId；
  4. `yun139_download path=/yun139-plugin-test/case1_roundtrip_<ts>.bin dest_path=case1_back.bin`；
  5. 比较三个 sha256。
- **预期**：upload 回执 sha256 == download 回执 sha256 == 本地源 sha256；ls 中 size=300000。
- **实测**（2026-12-15 00:38 UTC，真实云盘）：
  - upload：fileId `FkvjZTO9zfgEo6V4FU4pM3oGSxNCs83WB`，size 300000，
    sha256 `ddcbf64e186fa1e0d23e793a83a8de53055923047b77bfc1e9bb9980a044f6a0`
  - ls：`file 300000 FkvjZTO9… /yun139-plugin-test/case1_roundtrip_20261215003848.bin`
  - download：size 300000，sha256 `ddcbf64e…44f6a0`（同上）
  - **MATCH = true**
- **复现**：`cases/run_cases.py`（需 QwenPaw SDK 环境＋凭据：插件设置 token 或 env Y139_TOKEN）。