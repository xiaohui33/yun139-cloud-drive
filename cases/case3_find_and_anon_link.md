# 案例 3 · 递归查找 ＋ 私有直链匿名回下载 MATCH

- **任务**：按名递归查找云盘文件；取私有下载直链；**不带任何鉴权头**匿名 GET 该直链，
  接收字节 sha256 与上传回执一致（证明直链可用且内容无损）。
- **输入**：keyword `case1_roundtrip`，path `/yun139-plugin-test`，max_depth 1；
  直链对象＝案例 1 上传的文件。
- **步骤**：
  1. `yun139_find keyword=case1_roundtrip path=/yun139-plugin-test max_depth=1`；
  2. `yun139_link path=/yun139-plugin-test/case1_roundtrip_<ts>.bin`；
  3. 纯 urllib 匿名 GET（仅 User-Agent，无 Authorization）读全字节算 sha256。
- **预期**：find 命中案例 1 文件（含历史同名前缀文件）；直链域名应为移动云 EOS/CDN；
  匿名 sha == 上传 sha。
- **实测**（2026-12-15 00:38 UTC）：
  - find：`4 hit(s) … (depth<=1, 1 folder(s) scanned)`，首行即
    `file 300000 FkvjZTO9… /yun139-plugin-test/case1_roundtrip_20261215003848.bin`
  - link：`https://ykj-eos-wx2-01.eos-wuxi-3.cmecloud.cn/a52457382ef540…`（私有直链，非公开分享）
  - 匿名接收 sha256 `ddcbf64e186fa1e0d23e793a83a8de53055923047b77bfc1e9bb9980a044f6a0`
    → **MATCH = true**
- **复现**：`cases/run_cases.py`。
- **安全说明**：直链含时效签名，仅用于自己文件的回下载校验；插件不创建公开分享。