# I1 最终验收补测 · REVIEW-I1-0005

**READY_FOR_REVIEW**。正式矩阵 17/17 通过，申请负责人签收 I1。I2–I7 保持 NOT_STARTED。

2026-11-30（Asia/Shanghai）。审查基线 `8086a7708069fd1a647308d82f167bf4f413c516`，交接提交 `0b507fd33283de2977fd3a163f51ced973046d55`，指令原文 blob `bb7111e643e261d4357a42178885d2b83d576fba`。远端只变更了指令文件，已原样同步。指令头的 `51a8662` 对应报告 0004；本轮从公开基线提交说明所映射的本地报告 0005 交付 `6d9e29abbb709633c4ac6f9a01f41bdd87330a65` 恢复。冻结运行时代码仍为 `2d6ee403d15f546398ad2ed0c929a90a79c0230e`。

## CR-I1-001 资源保护

负责人已明确批准 I1 等效证据。复核报告 0004 的第 14 号 EXE 原始长时样本 SHA256 `07ca75db73e87e09303213b04531cc0876bba845f57c80ea6c2e2e436f2e1cd7`。连续 READY 1,800.172 秒，自有组私有内存 P95 415.7 MiB，采样峰值 417.1 MiB。报告 0005 真实 Windows 读数最低 14,780,854,272 字节；结合确定性阈值注入和真实 Rust/Core/PostgreSQL，验证启动延后、降级拒写、设置保持、16.155 秒后恢复一次。T01-F03 **Pass（获批等效证据）**。真实低内存 **Not Run**；I5 强制补验已写入正式测试规格。原阈值和 I5 生产、游戏优先要求保持。 [CR-I1-001](../../docs/process/I1/CR-I1-001.md) · [正式测试规格](../../docs/04_PRTS-STR_测试规格及报告.md)

## BUILD-I1-RELEASE-01

负责人批准在既有累计 4 GiB 下执行一次离线 Release 开发构建。Windows x64、Rust 1.95.0、MSVC 14.16、SDK 17763、Tauri 2.12.7 与已审依赖继续固定。运行时代码、目录、12 个已审资源和源码输入一致，Cargo 锁 SHA256 `3906b11adfcd513ddc3662c8a7738c857a7a5e979e2767c5374abfe22bde4cd2`。Release 与清洁 debug 第 15 号实际编译的 223 个 crate 名称及版本清单完全相同。Release 使用同一 features 和固定入口，明示关闭 debug assertions，依赖编译仍在默认网络与文件沙箱中，关闭外网依赖解析。 [Cargo Profile](https://doc.rust-lang.org/cargo/reference/profiles.html)

|指标|实际|
|---|---|
|执行参数|固定 Cargo 的 `build --release --locked --offline --target x86_64-pc-windows-msvc --features custom-protocol`，并发 1。|
|构建前及准入估算|2,631,219,016 字节。采用基线目标的 1,290,193,446 加 256 MiB 临时量估算累计 4,189,847,918，前置停点 4,227,858,432。|
|累计采样峰值及结束|3,881,469,465 字节（约 3.61 GiB），结束 3,880,416,955 字节，未触发 4 GiB 保护。|
|耗时、构建 Job 及机器可用内存|565.921 秒，退出 0。Job 提交量采样峰值 2,345,435,136 字节，最低机器可用 12,927,467,520 字节。|
|第 16 号产物|AMD64，8,888,832 字节，SHA256 `969b79990e1de3a30ad5ce83696ca7bfd932a848549c9b9a414fd0c341490463`。单一验收 EXE，无安装包、证书和二进制发布。|
|冻结 debug 身份|第 14 号仍为 `7aa92834d115a7a01d648acd1722e85415c5563981223980f6194cbe4358c6c8`。第 15 号及本次 Release 均独立取证。|

Release 已实际拒绝 `--i1-validation`、带计时及带事务参数的变体与自有未知标志（4/4），均退出 101，未观察到窗口、子进程、新 Core 日志或 PostgreSQL PID 文件。先验入口在参数检查通过后才创建单实例连接与工作台。无放行 DevTools、外部 URL、调试服务或通用 IPC；核心凭据依现有 stdin 传递与回环认证，应用日志为受控事件。标准模式使用编译路径里的正式运行目录，因此未通过修改数据路径来代替正常 Release 测试。

实际正常启动需要单独确认。负责人已另行确认，只使用正式工作台两次正常启动、读取设置和诊断、正常关闭。脚本记录正常数据库写日志及 WAL，应用测试不保存设置。

## 实体 Release 及受控离线

在线基线 **Pass**。实际窗口 DPI 192，Win32 窗口矩形 1,113×756，采样观察到最大化和还原。负责人确认五页、设置读回、诊断刷新、许可、页面边界和开发者工具快捷键。两个所属 IPv4 监听均为回环，未观察到所属 IPv6 监听。检查 17 个所属进程的命令行，未检测到受审调试或凭据参数。独立测试客户端针对实际所属 Core 获得 401/403/403，均固定响应结构及 `no-store`。工作台退出 0、Core 正常顺序确认、无监听和后代残留，未记录设置写入。275 个轻量进程观察点，自有组私有内存采样峰值 417,124,352 字节，机器可用内存下界 15,642,112,000 字节。在线样本仅用于本轮 Release 实证。 [Windows 窗口 DPI](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getdpiforwindow)

首个离线尝试与前两次续测均在启动前停止，保留本机记录。早期 UDP 探针及 Windows 首选接口 API 在默认路由为零时仍报出可用协议，后一状态同时显示 Windows 无连接。修正为 Windows 连通级别、实际 IPv4/IPv6 默认路由及明确网关的公网路由三项观察。最终准入时均无外网路由，Windows 连通级别为 None。 [Microsoft Windows 网络连通性](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-getnetworkconnectivityhint)

第 03 次续测在真实离线条件冷启动同一 Release，实际窗口 DPI 216，Win32 窗口矩形 1,112×755。负责人确认五页、设置与诊断读回、许可、布局和 DevTools 快捷键，记录到最大化/还原。窗口恢复原 DPI 192。离线运行时确认两个 IPv4 回环口、零自有 IPv6 监听，负例仍为 401/403/403。218 个采样点的自有组私有内存峰值 444,858,368 字节。整轮结果原样保留为 **Fail**，原因是完成页面和 DPI 验证后、两个监听仍在时，系统已恢复外网。最终正常关闭退出 0，无残留。负责人另行批准一次只验证离线关闭的补测，范围不含再次切换 DPI 或保存设置。

只补离线关闭的第三次正常启动仍使用第 16 号 Release。冷启动前、READY、运行中和关闭后共五个网络观察点均记录 Windows 无连接、无 IPv4/IPv6 默认路由和无观测到的公网出口路由。Core 和 PostgreSQL 正常启动。关闭顺序记录停写、排空、停库和 Core 确认，退出 0，零后代和监听残留，PID 文件消失。随后另行记录联网恢复，窗口 DPI 已回到 192。

此轮原始驱动将事件列表逐项做完全相等比较，因停写后插入一条 `memory_recovered` 将结果记为 Fail。检查冻结 Core 的停写与健康查询路径发现并发完成的只读查询会在 `ready` 被关停清除后误记恢复日志。停写标志仍保持，`operation` 拒绝写入，未产生设置保存事件。保留原始记录，按必需的关闭事件顺序、退出码、端口和进程释放及离线条件复核，**离线关闭 Pass**。更新的取证判定只允许关闭序列中该位置出现一次这条日志；五项正负断言通过。Core 日志缺陷为轻微诊断问题，登记为 `DEF-I1-STOP-LOG`，应用运行时代码保持冻结。两次记录分别覆盖窗口/离线启动和完整离线关闭，使用相同的 Release SHA256。

本轮未额外保存第二 DPI 的窗口截图。该项通过原始 Win32 采样及负责人的实体页面确认取证。既有第 14 号同源码工作台截图继续保留。 [报告 0004](test_report_0004.md)

## 原测试计划到证据的映射

|原用例|复核证据与边界|
|---|---|
|T01-B01|0004 真实五页、六类入口及尺寸；0006 原件证明 Release 真实离线冷启动、读取、离线关闭，并实际验证 DPI 192/216 与恢复。|
|T01-C01|0004 冻结第 14 号真实 10 次启停、重复进程拒绝、持久化与持续监听清理。|
|T01-C02|0004 冻结 EXE 的实际 Core 异常退出和恢复；0005 同源 Windows 监督器针对缺失进程、坏握手、启动超时、端口占用、有限重启及 FAILED 路径。|
|T01-C03|0005 自有测试宿主异常终止、无响应、丢失确认、关闭超时及真实隔离 PG 事务排空失败，原设置随重启保留；后台资源证据见获批 CR。|
|T01-C04|0004 冻结 EXE 实际 PG 停止，观察降级拒写，复测约 20.30 秒恢复并释放。|
|T01-F01|0004 真机设置保存和重启读回，旧 revision 拒绝；0005 缺失路径、损坏 DPAPI、错误库版本时锁定写入，原件按哈希恢复，未清库。|
|T01-F02|0004 真机诊断刷新和有界事件，合成负载实际验证 5 MiB 滚动及三份历史日志，坏路径降级。|
|T01-F03|本轮获批等效证据 Pass。保留真实低内存 Not Run。|
|T02-D01/D02|0004 冻结 EXE 的 WebView 设置 IPC、受限 invoke 和回环 401/403；0005 真实监督器专属 Core/PG 两代轮换、请求限制及取消后健康。直连负例与真实页面 IPC 分别统计。|
|T02-D03|0005 存量正式 ACL、静态 CSP/固定调用面；0006 实际 Release 正负、真实回环和无自有调试监听、离线能力证据。|
|T02-E01/E02|0004/0005 初始/幂等及迁移中断回滚、权限失败，真实设置事务及重启保持；报告 0002 的独立数据库实验与 SQLite 对照继续归档。|
|T02-E03/E04|0005 异目录逻辑恢复、目标冲突及原件保留；冻结 EXE 对错误 engine/revision、缺失文件和版本不符进入保护，未跨库切换。|
|I1-G / I1-G-I0|沿用冻结第 14 号 10/10、连续 READY 1,800.172 秒、42/42 历史 I0 离线回归。本轮确认运行时代码无差异，未重复长时与 I0 测试。|

历次报告的失败及阻塞记录保留。本轮仅补批准的验收范围。 [报告 0004](test_report_0004.md) · [报告 0005](test_report_0005.md)

## 复现、缺陷和签收

```powershell
$py = '.\.venv-i1-core\Scripts\python.exe'
git hash-object prompts/NEXT_STEP.md
git diff --exit-code 2d6ee403d15f546398ad2ed0c929a90a79c0230e -- apps/desktop/src-tauri/src apps/desktop/src services/core
& $py -B scripts/i1_build_desktop.py 16 --release
& $py -B scripts/i1_verify_release_field.py invalid-flags
& $py -B scripts/i1_verify_release_field.py network-observation
# 仅按窗口和数据库操作授权运行，可替换为未使用的新批次名称
& $py -B scripts/i1_verify_release_field.py field
& $py -B scripts/i1_verify_release_field.py resume-offline
& $py -B scripts/i1_verify_release_field.py offline-shutdown
& $py -B scripts/i1_verify_release_field.py evaluate-saved-closure
```

第 16 号 Release 构建和每次现场操作须有相应授权。脚本按独立证据目录拒绝覆盖。原件分别在 `build/i1/desktop-dev/cargo-release-16-*` 与 `.cache/i1/release-0006/`，离线关闭复核输出另存。记录不用于证明位级构建确定性、I7 安装发行或实际系统低内存。历史 512 MiB 超额、恢复探针和调试试错均保留。回滚指向报告 0005 的来源基线和冻结第 14 号可执行文件，禁止按签收验证覆盖业务库。T01、T02 及 I1-G 全部通过，无已知阻断和严重缺陷。I1 请负责人正式签收。 [签收申请](../../docs/process/I1/CLOSEOUT_DRAFT.md) · [门禁矩阵](../../docs/process/I1/GATE_REVIEW.md) · [脱敏证据](evidence_0006.json)
