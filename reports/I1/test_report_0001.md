# I1 正式桌面开发构建与 Core 集成进度

状态 **IN_PROGRESS**。2026-11-29 本机实测，2026-11-30 更新。I0 已签收。I2–I7 为 NOT_STARTED。

## 构建与窗口

|检查|结果|证据|
|---|---|---|
|I1-B-TAURI-PRE|Pass|Cargo.lock 固定，417 个 registry 锁项、233 个 Windows 目标及原包/展开源码、32 构建入口、19 宏入口、工具和附带许可均有记录。 [执行范围](B3-execution-review.md) · [精确输入](B3-desktop-inputs.json)|
|首次双任务构建|Fail|Rust 分配内存失败，首版容量采样同时遇到链接临时文件消失，不能取得可信 Job 峰值。原日志 `build/i1/desktop-dev/cargo-debug-1.log`。|
|首次单任务构建|Pass|Cargo 退出 0，1,289,206,639 bytes 构建、链接、生成与诊断，Job 峰值 commit 2,295,259,136 bytes，最低系统可用物理内存 1,580,290,048 bytes，86 秒内。两项是构建统计。|
|T01-B01|部分实测，正式门禁 Not Run|首个真正 AMD64 EXE 11,574,784 bytes，SHA256 `2bdd0da8f1f3d7fbf09fbfccb6884ec428781a496fa473c308c4e5b403944eab`。实际 WebView2 加载 `http://tauri.localhost/`，五页可达，主页六类验收入口、版本 0.1.0、未开放提示均可见，PID 26048 正常退出 0。静态资源来自本机 Vite，无 devUrl/cdn 依赖。多 DPI 等环境与完整资源归属留待正式验收。 [真实截图](desktop-exe-workbench.jpg)|

首次发起的非等待式冒烟未取得可枚举窗口。以等待式进程启动复测并正常关闭。第一份 EXE 保存在本机 `build/i1/desktop-dev/first-exe/prts-copilot.exe`。基础提交 `2012d1b` 和各次构建实际自有源码 SHA 在 `build/i1/desktop-dev/cargo-debug-*-config.json`。

## Core 与正式集成

- Rust 宿主采用先挂起创建、入自有 Windows Job 后恢复子进程的顺序。仅主窗口可以请求应用版本和只读 Core 状态。鉴权凭据由系统随机数生成，走 stdin 和宿主固定回环 HTTP，握手与健康响应有限长和时限。桌面端限制自动启动尝试，状态实际连接和退出过程另有证据。
- 沙箱内能绑定并监听回环端口，但 `socket.socketpair()` 及 `asyncio.new_event_loop()` 各在 3 秒诊断阈值超时。真实 EXE 中 Core 启动超时并显示故障。另一尝试在上次窗口关闭之前重建，Cargo 因 PE 正在使用返回 101，同一 profile 启动返回 HRESULT 0x800700AA。两项原始失败日志保留。
- 普通 Windows 用户权限下，带 Core 的 EXE 构建第 5 次退出 0，SHA256 `ee62cc31029d0c43a8a4f809e459b1261106b7b0a46eeaebb46caaf31732c953`。桌面 PID 33352 读到认证 Core 的真实 DEGRADED 状态，关闭退出 0。该状态来自尚未连接持久化服务的 Core。 [真实降级截图](desktop-core-degraded.jpg)
- 独立 Core 在真实 Uvicorn 上复测 13 项，退出 0。两次启停、回环 Host/Origin、旧凭据失效、关闭释放端口通过。采用没有 Content-Length 的实际分块请求，64 KiB 被接收，64 KiB + 1 byte 返回 413。该记录更新的是受限独立探针。

|正式 T01/T02|状态与剩余|
|---|---|
|T01-C01–04|Not Run。短时真实 EXE 关闭和 Core 降级已有证据。仍需 10 次启停、故障注入、资源保护、数据库恢复和所属进程清理实测。|
|T01-F01–03|Not Run。版本化配置、原子更新、结构化轮转日志和实际/合成资源保护待交付。|
|T02-D01–03|Not Run。已有 13 项独立探针和正式 EXE 的鉴权健康调用。完整应用配置 API、脱敏与故障矩阵待执行。|
|T02-E01–04|Not Run。ADR-I1-005 已获批，正式 PostgreSQL Schema、Alembic、备份及独立恢复仍待交付。|
|I1-G ≥30 分钟完整稳定性|Not Run。待 PostgreSQL、Core 和桌面完整集成版本。|
|I1-G-I0|Pass。已归档 42 项离线回归，实际 42/42，退出 0，日志 SHA256 `3fd5f9649b3c85d40c58b8650947cbe90fea00ec61ef5276bbf5be6c5df6a66e`。|

## 复现

```powershell
$py = '.\.venv-i1-core\Scripts\python.exe'
& $py -B -m unittest discover -s tests/i1 -v
& $py -B scripts/i1_desktop_inputs.py
& $py -B scripts/i1_install_frontend.py desktop-core
& $py -B scripts/i1_build_desktop.py 6
& $py -B scripts/i1_verify_core_process.py
& '.\.venv-i0-ocr\Scripts\python.exe' -B -m unittest discover -s tests/i0 -v
```

`desktop-core` 和构建编号留存旧证据，需要选择尚未使用的编号或先将本次验证指向独立验证目录。构建脚本实际执行 `cargo build --locked --offline --target x86_64-pc-windows-msvc --features custom-protocol`，用既有隔离缓存和一个构建根。实机 Core 端点测试需要允许本机 127.0.0.1 回环的普通用户运行环境。I0 回归原始日志位于 `.cache/i1/i0-offline-regression-formal.log`。

下一步先完成限定 PostgreSQL 正式持久化和配置/日志/资源保护，再跑完整 T01/T02。回退桌面可运行第一份本机 EXE，I0 仍以签收标签归档。
