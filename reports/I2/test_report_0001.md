# I2 数据站交付与验证

2026-11-30 · REVIEW-I2-0001 · **BLOCKED**。数据图鉴与个人配置已在真实 Windows Tauri、受限 IPC、Core 和隔离 PostgreSQL 链路验证。完整序列Ⅰ数据权利与正式 ID 证据仍不足。审查基线 `0116697ba36812110db87bd3c791ebf44c06abca`，同步指令 `64813a536125c8fe337168d9efdb98322171a3b2`。本文件所在提交记录本轮源码和报告。

## 交付和门禁

|用例|状态|证据及范围|
|---|---|---|
|T03|Pass|真实 PostgreSQL 验证有效导入、缺字段与坏引用拒绝、重复导入、同版本内容冲突、组合筛选、双向关联、活动指针切换及回滚。桌面显示官方公告索引的来源与未知项，本地导入九条自制合成记录后按七类可查，实际打开武器并沿关联查看干员。恢复公告索引为活动版本，旧版本保留。|
|T03-DATA|Blocked|公告索引仅包含一条干员和一条策略名称，正式 ID 未核。完整干员、技能、模组、武器、策略、地图、敌人和素材仍缺适用权利、版本及正式映射证据。合成数据标明范围，只用于验证功能。 [来源与权利](sources.md)|
|T04|Pass|桌面以合成目录测试。修订 1 保存持有与实际技能并导出。导入预览显示一个新增、一个修改与一个新增预设，确认后为修订 2。批量编辑将未持有改回未知，保存为修订 3。完整关闭并重启，读回修订、持有情况、实际技能、独立推荐模组和预设。接口验证非法技能模组、版本不匹配及原子并发冲突。|
|物理断网实机|Not Run|桌面测试期间保留主机网络设置。一次归属抽样覆盖 17 个自有进程和 5 条 IPv4 TCP 记录，2 个回环监听，0 个非回环监听及已建立连接。抽样仅说明该时点，物理断网需单独实机复核。|
|回归|Pass|I1 Python 10/10（含 DEF-I1-STOP-LOG 定向用例），I1 Core 回环与鉴权 20 项，I0 Python 42/42。Tauri 常规依赖锁沿用，TypeScript 检查、离线 Vite 和 Cargo 构建均通过。真实低内存仍按 CR-I1-001 归 I5。|

应用使用独立 `data/i2` 或隔离验证目录，现有 I1 数据可随原版原路径继续使用。配置档显式绑定版本。I2 源码包含新的 Alembic 修订和原子版本指针，图鉴及个人配置可独立测试。 [用法和恢复](../../docs/process/I2/PLAN.md)

## 构建与取证

- 开发验收 EXE 为 `build/i2/cargo-target/x86_64-pc-windows-msvc/debug/prts-copilot.exe`，AMD64，11,979,264 字节。交互主测第 02 号 SHA256 为 `df663f6f7deee1312d92c708ffdff46cb1d7d47908c0a0df065dce2b6dd13f72`，本机原件保留。第 03 号定向复测重复导入、文件选择复位与版本回滚。第 04 号把稳定版本 ID 展示在图鉴和选择器中，SHA256 为 `121e90997212925f9c59d3242e03a8f4481225cd687b4e249da932af375f052e`。桌面控制通道断开后，终版按隔离进程启动、就绪及正常停库验证，终版视觉复查未执行。各批次不混报。
- `build/i2` 本机保留 `core-tests-final.log`、`i1-regression-final.log`、`i1-core-wire.json`、`i0-regression.log` 及各批次构建记录。终版冒烟见 `desktop-r4-smoke.json`，正常退出码 0，已核对停库及 PID 文件释放。桌面生命周期见 `validation/logs/core.jsonl`。首次沙箱内 ACL/实库验证的失败或超时按当时结果保留，在普通权限下重试通过。合成包 `tests/i2/fixtures/catalog.json` SHA256 `6cd6ba6b6cc7b68bf5ae90de25a55a32cbfac2b339576c7467999dd6373d2f22`。第一份桌面导出 193 字节，SHA256 `28b8a05ce5aa95dd964d0ffc5cb0597de632bf8a87f9da3d871e011771b040e4`。实际文件只保留在本机隔离目录。
- 构建期间 I2 新增目录采样峰值约 1.29 GiB，低于 8 GiB 额度。收尾前 D 盘读数约 350.2 GiB，保护线 20 GiB。此次新增依赖为零，构建及证据均在 D 盘。第 04 号构建 Job 提交内存峰值 812,564,480 字节，非游戏性能口径。开发产物与数据库未随公开仓库提交。

## 复现

从项目根目录运行测试，确保隔离窗口已关闭。桌面从上面的 EXE 以 `--i2-validation` 启动；按计划导入合成范例或核对已保存的配置。第 04 号采用固定 Windows x64 MSVC、Rust 1.95.0 和现有 Cargo 缓存。Cargo 命令从 `apps/desktop/src-tauri` 运行，沿用 I1 已核验的 `child_environment()`、锁与工具，`CARGO_TARGET_DIR` 指向 `build/i2/cargo-target`，临时目录为 `build/i2/tmp`，单构建任务、关闭增量与联网解析。

```powershell
& .\.venv-i1-core\Scripts\python.exe -B -m unittest discover -s tests/i2 -v
& .\.venv-i1-core\Scripts\python.exe -B -m unittest discover -s tests/i1 -v
& .\.venv-i1-core\Scripts\python.exe -B scripts/i1_verify_core_process.py
& .\.venv-i0-ocr\Scripts\python.exe -B -m unittest discover -s tests/i0 -v
Push-Location apps/desktop
& 'C:\Program Files\nodejs\node.exe' node_modules/typescript/bin/tsc --noEmit
& 'C:\Program Files\nodejs\node.exe' node_modules/vite/bin/vite.js build
Pop-Location
# 使用上述固定工具环境，在 apps/desktop/src-tauri 执行
cargo build --locked --offline --target x86_64-pc-windows-msvc --features custom-protocol
```

I2 签收前需取得有对应使用权、版本固定且覆盖核心对象的结构化数据，核对逐类正式 ID、关系映射和拟纳入素材的权利。缺图可保留文字或占位。之后复核 T03-DATA 与物理断网场景。
