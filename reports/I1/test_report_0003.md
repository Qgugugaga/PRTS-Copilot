# I1 最终集成验证进度

2026-11-30（Asia/Shanghai）。交接 **REVIEW-I1-0002**，审查基线 `9d55e51d541f4e208ecb4fc9e577c8425daf16ca`，CHATGPT 交接提交 `68c9a70242b0c1ac42133aded24710c599274c1f`。本轮经验证的本地源码提交 `48a7587f670c5e5ef0b29536881b46b90aa83c6a`。I1 **BLOCKED** 于新隔离数据库的容量，已完成与该容量无关的验证。本报告为阶段进度，正式门禁见 [评审](../../docs/process/I1/GATE_REVIEW.md)。

## 只读环境与 Git 审计

- 开始时本地工作区干净，HEAD 为 `6e9bfda`。旧 EXE 11,732,992 bytes，SHA256 `17c4fc4c1ac0640d83595381bf173a1c404f7744d512389a3b46835fafdc7b10`，与报告 0002 一致。
- 核对真实进程树为桌面、项目 venv、Python 实体进程和项目 PostgreSQL，并辨认专用 WebView2 后代。Core 与数据库监听均为 `127.0.0.1`。以只读连接对比当前数据库身份和凭据绑定的 engine UUID，版本 `0001_foundation`，未发现业务连接或在途事务。报告保留身份校验结论，实例 UUID 和逐进程本机路径未复制到公开证据。
- B3 构建相关使用 1,301,900,688 bytes，预算 4 GiB。B4 累计 509,974,230 / 536,870,912 bytes，剩 26,896,682 bytes。隔离样本 01、02 保留，现有集群的 `base` 目录已约 32.25 MB，尚不含 WAL。新实例、真实故障注入、10 次启停和30分钟连续验证暂缓，已申请将 B4 上限增至 640 MiB。
- 既有 GitHub 创建、公开与初次推送有负责人明确授权，当前指令明确批准后续受限公开同步。检查本地及上一公开镜像全部可达路径、常见凭据模式、截图和日志索引，未发现原始录像、凭据、DPAPI、数据库、第三方原包或构建缓存。检查范围内的报告含经过保留的通用安装路径索引。未发布原始过程证据。

## P0 正常关闭实测与修复

负责人手动关闭旧 EXE 窗口。首次观察到已确认归属的 WebView2 子进程退出后约 117 ms，Core 停止监听。再约 109 ms，PostgreSQL 停止监听且 PID 文件消失。Core 日志记录 `postgres_stopped`，随后 Core 和宿主退出，两个监听端口均释放。首次观测到变化到全部已确认后代退出为约 687 ms，采样约 100 ms，不能作为精确用户点击到退出延迟。旧版本没有逐环节 STOPPING 或在途事务状态，本次关闭前也无活动事务。原始证据 `build/i1/desktop-dev/close-previous-0003.jsonl`，SHA256 `bf210db3f0786f57a9e91ffa3c282508dac5b2eae739d99473b054e155c7c894`。

修复版由窗口请求先触发 STOPPING，后台等待 Core 停写、在途任务排空、PostgreSQL 关闭与 Core 确认。通过合成有在途写入测试验证新写入拒绝、原操作完成后停库。正常退出和异常 Job 回收明确分开。新 EXE 的真实关闭尚未复测。

## 配置、安全及凭据

|用例|结果|范围|
|---|---|---|
|I1-0003-CORE|Pass|独立 Core 实际 20 项检查，退出 0。回环、Host、Origin、令牌轮换、64 KiB 分块上限、坏内容类型、畸形 JSON、未知字段、错误类型、统一 404、数据库不可用时读保护与诊断。正式 Tauri 集成安全测试仍待执行。|
|I1-0003-ACL|Pass|原正式 DPAPI 文件实测继承较宽目录 ACL。新候选使用当前用户专用保护 DACL。合成凭据经 Windows DPAPI 成功往返、文件 DACL 实读验证、损坏拒绝覆盖原件、数据库缺凭据拒绝重建。旧实机凭据文件仅检查，未变更。|
|I1-0003-UNIT|Pass|6/6，通过日志不可写降级、内存诊断事件上限、停写及事务等待、合成凭据故障和许可路径回归。早期 PowerShell 模块无法加载导致一项诊断测试失败，改用 Win32 直接读取安全描述符后通过。|
|I1-0003-UI|Not Run|设置、并发 revision 冲突提示、诊断刷新及最小 Tauri 命令已完成离线编译。候选的新页面截图和端到端读写未执行。|

## 构建和历史回归

首次候选构建 7 因 Rust 定界符错误退出 101，日志保留。编译重试和关闭确认修正后，构建 9、10、11 退出 0。11 使用该源码提交，同一缓存复跑所得 AMD64 EXE 11,837,952 bytes，SHA256 `ff2c0c80de2140896ae2ab1202e1a3384e1343d72665e1a6bc330d2236f7e0aa`。这是锁定离线流程及缓存复跑证据。独立清洁重建和新版运行验收未执行。固定 Cargo 锁 SHA256 `3906b11adfcd513ddc3662c8a7738c857a7a5e979e2767c5374abfe22bde4cd2`，npm 锁 SHA256 `933461855fb6e1efa75dfcec564f2ad6fbaafc56c7931da665971cca0536182f`。B2/B4 执行锁、签名白名单、协议 1、Schema 0001 和工具链沿用原批准范围。

I0 离线 42/42，退出 0，用例及原型未改动。日志 `.cache/i1/i0-offline-regression-0003.log`，SHA256 `529cb9c7db82f6b295246e94294db843b0da90096b590e1367b462489c60d31e`。既有桌面截图继续可在 [报告 0002](test_report_0002.md) 查看。

## 复现和回滚

```powershell
$py = '.\.venv-i1-core\Scripts\python.exe'
& $py -B -m unittest discover -s tests/i1 -v
& $py -B scripts/i1_verify_core_process.py
& $py -B scripts/i1_install_frontend.py desktop-final
& $py -B scripts/i1_build_desktop.py 11
& '.\.venv-i0-ocr\Scripts\python.exe' -B -m unittest discover -s tests/i0 -v
```

构建和前端证据文件按标签避免覆盖，复跑应使用未使用编号或独立证据根。Windows DPAPI 和回环测试在支持相应本机能力的普通用户环境下执行。开源依赖锁与数据库数据留存，候选代码回滚基点为 `6e9bfdab4f8e8b769a92658e2fda8d2f4ff1dd82`。验收前先保留当前构建及数据库，单独提请需要覆盖数据的恢复操作。
