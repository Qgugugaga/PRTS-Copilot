# I1-A 工具链兼容性矩阵

2026-11-28 仅静态复核，工具链、Core、数据库均未部署。

|链路|目标机 / 候选证据|A 批判定与 B 最小验证|
|---|---|---|
|Rust MSVC|官网说明 Visual Studio 2017 是最低支持版本，当前 CI 不主动测试。候选 Rust 1.95.0 MSVC x64 清单签名已核对，Tauri 2.12.7 工作区声明 MSRV 1.90。目标机 MSVC 14.16、仅核实 SDK 10.0.17763.0。|ABI 条件具备审查依据，链接仍 Not Run；B 先校验 rustc/cargo/targets，最小 Rust EXE 和 Win32/WebView2 工具链 smoke，包括资源编译。失败按缺项报告，禁止擅自升级。 [Rust 平台要求](https://doc.rust-lang.org/stable/rustc/platform-support/windows-msvc.html) · [Tauri workspace](https://github.com/tauri-apps/tauri/blob/tauri-v2.12.7/Cargo.toml)|
|原生 Cargo 依赖|上游锁多目标。候选含 Windows 绑定、MSVC、WebView2 COM 及现有系统 API，具体启用 features 未定。Tauri 的 build.rs 与 tauri-macros 的 proc-macro 声明均存在。|不能从版本变成可链接结论。B 前锁定目标/feature/供应源并明确可执行脚本与宏的版本、SHA 和目的。 [build.rs](https://github.com/tauri-apps/tauri/blob/tauri-v2.12.7/crates/tauri/build.rs) · [宏 manifest](https://github.com/tauri-apps/tauri/blob/tauri-v2.12.7/crates/tauri-macros/Cargo.toml)|
|WebView2 / Node|现有 WebView2 158.0.4370.45 与 Node 24.14.0/npm 11.9.0，x64；React 插件 Node 条件 ^20.19.0 或 ≥22.12.0。|存在运行时，页面、绑定、离线构建仍未测。Vite 8.0.12 安装评估冻结。|
|Python Core|CPython 3.14.0 x64。指明 cp314 或通用 Python wheel；pydantic-core、greenlet、MarkupSafe、SQLAlchemy、Psycopg binary 的 PE x64，并见 python314.dll、VC/UCRT 依赖。|元数据与原包 Windows 标记支持；B 按独立 venv 测模块加载与 DLL 来源，不触碰 I0。|
|PG / libpq|同一 EDB 17.12-2 中有 server、initdb、pg_ctl、pg_dump、pg_restore及 libpq；x64 PE 涉及 ICU 67、libintl、OpenSSL 3、VC/UCRT。系统 VC DLL 文件版本 14.51.36247.0，ucrtbase 为 10.0.26100.9711。|作静态对应。是否满足 libpq 和工具实际启动仍 Not Run。ZIP 内相关 PE 含嵌入证书，签名链未建立；B 前核 Windows Authenticode，并再核发行组件许可。|

静态审核没有调用 Rust 工具链、新驱动、数据库、Core 或构建脚本。若最小构建出现 CRT、SDK、MSVC 或 Node 问题，保持独立失败条目，提交单一组件处理方案。
