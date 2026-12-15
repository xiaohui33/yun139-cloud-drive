# yun139-cloud-drive · 移动云盘插件

把**中国移动云盘（yun.139.com，139 新个人盘）**接进 QwenPaw：列目录、按名递归查找、建目录、
上传（SHA-256 内容哈希 + 网络失败 3 次重试）、下载（回传字节哈希）、取私有下载直链。
纯 Python 标准库实现，**零第三方依赖**。

Connect China Mobile Cloud Drive (yun.139.com) to QwenPaw: list / find / mkdir / upload
(SHA-256 + 3x network retry) / download (returns hash of received bytes) / private
download link. Stdlib only, zero dependencies.

## 安装 / Install

```bash
qwenpaw plugin install ./yun139-cloud-drive
qwenpaw plugin validate ./yun139-cloud-drive
```

支持 SDK ≥ 1.0.0（`sdk.version` 声明）。无额外依赖、无后台进程、无外部二进制。

## 配置 / Configuration

在控制台插件设置里填写 **token**（password 字段，挂在 `yun139_ls` 工具配置下，宿主按secret存放）：

1. 浏览器登录 yun.139.com，打开开发者工具 Network；
2. 任一 `yun.139.com` 接口请求头里取 `Authorization: Basic xxxxx` 的 **xxxxx** 部分；
3. 粘贴进插件设置保存。无头/CI 场景可用环境变量 `Y139_TOKEN` 代替。

token 即账号凭据：只操作**你自己**的云盘；插件不做删除、不做公开分享。
`yun139_link` 返回的是私有下载直链（含 CDN 开关判断），不是公开分享链接。

## 工具 / Tools

| 工具 | 作用 | 关键参数 |
|---|---|---|
| `yun139_ls` | 列目录 | `path`（`/`＝根） |
| `yun139_find` | 按名递归查找 | `keyword`, `path`, `max_depth`(默认3, 最多扫200目录) |
| `yun139_mkdir` | 建目录 | `parent_path`, `name` |
| `yun139_upload` | 上传＋哈希回执 | `local_path`, `parent_path`, `name`(可选) |
| `yun139_download` | 下载＋回传哈希 | `path` 或 `file_id`, `dest_path` |
| `yun139_link` | 私有下载直链 | `path` 或 `file_id` |

自然语言示例：「把 ./out/ep5.mp4 传到云盘 /芦溪电瓷」「云盘里找名字带 ep4 的文件」
「把 /芦溪电瓷/ep5_up_1080p_v4.mp4 下载回本地并核对哈希」。

## 可复现案例 / Reproducible cases

见 `cases/`：① 上传→回下载逐字节 MATCH；② 大文件分片上传与秒传/去重分支；
③ 递归查找＋私有直链匿名回下载。每例含任务、输入、步骤、预期、实测输出。

## 可靠性设计 / Reliability notes

- 签名算法与请求头对齐 139 web 客户端（Mcloud-Sign = md5(md5(sorted-encoded-body-b64) + md5(ts:rand))）；
- 路由策略按账号缓存 personal host，避免每调用一次路由；
- create/complete/PUT 三类网络错误各重试 3 次；PUT 失败不静默吞掉；
- 上传回执带 sha256，下载回执带接收字节 sha256——**往返一致性可由调用方逐字节判定**；
- 秒传（rapidUpload）与同名去重（exist）分支显式回执，不假装写了新字节；
- 所有阻塞 IO 走 `asyncio.to_thread`，不堵宿主事件循环；错误以 `is_error` 回执 surfaced 给 agent。

## 边界 / Limits

- 单分片上传（parallelUpload=False）：实测单文件 ≤ 数百 MB 稳定；超大文件请分卷；
- 不做删除/移动/公开分享/他人盘操作；
- token 过期时接口返回鉴权错误，插件原样 surfaced，需重新取 token。