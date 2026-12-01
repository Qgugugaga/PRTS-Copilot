# REVIEW-I2-0003 原机集成验收

2026-12-01 · **I2 BLOCKED**。原机同步 GitHub `66f498c58796b1664cf326248a1b8d45dbf906c3`，本地同步提交 `4d46db89de6b7e8cdc20cb60f092245f71a59461`，Git 树完全一致。普通 Git HTTPS 拉取连接被重置，改用 GitHub API 核对祖先、公开基线和 22 个文件的 Git blob 后同步。后续变更只增加原机测试与报告。

## 本机数据与构建

|文件及检查|结果|
|---|---|
|真实数据包|83,128 B，SHA256 `6335c99cabed8bacbdbdf4927349f03fec7a80b80d24774479e6394d1d2ef693`。版本 `prts-s1-cc-20261201`，143 干员、70 武器、61 策略、10 地图、194 敌人。|
|署名说明和身份表|2,215 B 和 194,651 B，SHA256 分别为 `3595b55acc8a3a3a1c23cceb76dde2636adfbb48048c3c3c11584d0a6e3a34b4` 和 `a922683fe0edc22118091b28b7ff5de40e369e7aa2204b225cee23bb1ffa9e8a`。命名空间 `prts-copilot` 下 478 条身份逐条对应目录内名称、类别、来源和版本。|
|原机 EXE 第 05 号|TypeScript、Vite、锁定离线 Cargo 三项退出 0。Windows AMD64，11,979,264 B，SHA256 `bf565867852dcc041485d9a93ec24c9f1700c2368d1e85b604bc21e797a2f41a`。验证使用 `--i2-validation` 与隔离 PostgreSQL 17.12-2。|

三份文件按报告 0003 的哈希清单接收，保留在 Git 忽略的 `data/i2/`。CC BY-NC-SA 4.0 数据包及署名与软件源码分离，`official_id` 仍为 Unknown。CR-I2-001 允许版本可追溯的稳定项目键。 [报告 0003](test_report_0003.md) · [批准记录](../../docs/process/CHANGES.md#cr-i2-001-稳定项目-id-身份方案approved) · [许可](https://creativecommons.org/licenses/by-nc-sa/4.0/)

## 验收结果

|用例|结果|实测证据|
|---|---|---|
|T03|Pass|第 05 号 EXE 从文件选择器导入真实包，经 Tauri IPC、Core 与隔离 PG 返回 478 条并设为活动版本。原机实库复核七类条数、组合筛选、关联、来源、版本切换和回滚。|
|2 MiB 边界|Pass|合成目录在桌面导入恰好 2,097,152 B 成功（1,900 条），2,097,153 B 在文件入口被拒。隔离实库同样接受精确目录大小并拒绝大一字节的目录，HTTP 封装限额保持 2 MiB + 64 B。真实包与合成边界记录分列。|
|T04|Pass|真实包绑定的独立桌面验收档保存到修订 1，完整关闭后重启 Core/PG 读回该修订及活动版本。实际与推荐配置的缺省值保持未知，真实包拒绝未验证的技能键。带技能及模组的正例继续用合成目录覆盖。|
|物理断网和视觉|Pass|负责人手动断网。连续检测无 IPv4/IPv6 默认路由、无外部路由后启动同一 EXE。85 个断网采样，启动至退出约 71.273 秒。负责人确认看到真实图鉴后保持断网关闭，退出 0，Core 正常停写、排空并释放 PostgreSQL PID。联网恢复后读到 IPv4/IPv6 默认路由重新出现。|
|I1 定向回归|Pass|原机普通权限 Python 10/10，含实际 ACE、SID 和保护位断言。Core 回环及认证 20 项通过。I0 未重跑，报告 0001 的历史结果保留。|
|T03-DATA|Blocked|真实包的技能和模组皆为 0。待核具明确许可的规程适用选项和干员映射。身份方案已批准，历史 Fail/Not Run 记录仍按各自环境保留。|

## 复现与证据

继续使用 [报告 0001](test_report_0001.md) 的固定 Node、Cargo/MSVC 环境与离线构建命令。原机已执行下列测试（I2 9/9，无跳过，含真实包实库和桌面配置持久化检查所需 Core 路径）。

```powershell
& .\.venv-i1-core\Scripts\python.exe -B -m unittest discover -s tests/i2 -v
& .\.venv-i1-core\Scripts\python.exe -B -m unittest discover -s tests/i1 -v
& .\.venv-i1-core\Scripts\python.exe -B scripts/i1_verify_core_process.py
```

本机证据在 `build/i2/`，包括 `cargo-i2-debug-05.json`、`review-0003-i2-tests.log`、`review-0003-i1-tests.log`、`review-0003-i1-wire.json`、`review-0003-desktop-readback.json`、`review-0003-offline.json` 和 `review-0003-offline-desktop.log`。断网用例复用 [现有 Windows 路由/窗口观测](../../scripts/i1_verify_release_field.py)，仅读取联网状态及项目自有生命周期日志。隔离目录与本机数据共约 1.29 GiB，D 盘约余 350.2 GiB，未触发护栏。终止时 WebView 输出一条窗口类注销警告，退出码及完整关停序列均通过。

剩余门禁由负责人决定补齐可用的规程技能/模组及对应权利，或单独审议范围变更。在确认前保持 T03-DATA Blocked。
