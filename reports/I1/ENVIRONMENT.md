# I1-A 目标机只读审计

2026-11-28，Asia/Shanghai。证据仅含现有安装元数据、版本命令和本机资源快照。没有启动服务或执行构建。

|对象|观察|本轮判定|
|---|---|---|
|OS / CPU|Windows 11 x64 25H2，26200.9974，EditionID CoreCountrySpecific；i7-14650HX，24 逻辑处理器。|与目标平台一致。|
|物理内存|16,904,859,648 B 可见，连续只读快照约 1.38–1.40 GiB 可用，负载 91%。|现有压力高，不以空闲 16GB 估算可用容量。无 I1 负载或性能实验。|
|D:|383,478,816,768 B 可用，约 357.15 GiB。|按 D:\PRTS-Copilot 隔离缓存、构建、日志、测试数据。|
|Git|运行 `git --version` 得 2.47.0.windows.2；另有工具运行时附带 Git，版本元数据 2.56.0.4。|验收用系统可见 Git 已成功提交/打标。|
|Node / 包管理|C:\Program Files\nodejs 下 node v24.14.0，npm 11.9.0；现有用户 pnpm 11.23.0。|建议优先 npm 现有版本，端点均为只读版本命令。另有 Codex 自带 Node，不作为产品基线。|
|Rust|PATH 未发现 rustup、rustc 或 cargo，常用用户目录 .cargo/bin、.rustup/toolchains 不存在。|阻塞 Rust/Tauri 构建。仅按已查范围陈述。|
|MSVC / SDK|vswhere 检出 Visual Studio Community 2017 15.9.33529.398；cl 工具目录 14.16.27023，文件版本 14.16.27049.0；Windows SDK Include 10.0.17763.0。未找到完整较新已注册实例，C 盘 2022/18 目录不足以证明组件可用。|I0 的 C++ 构建有历史证据，Tauri/Rust 链接与 SDK 兼容性未跑。先使用已有工具链做最低探针，若失败再提交变更，当前不建议修改系统。|
|WebView2|系统注册 Evergreen 158.0.4370.45，磁盘另有 158.0.4370.33 目录，两个版本均有 exe。|现有运行时资源，无需申请安装；EXE 下实际 WebView 加载未测。|
|Python|D:\Program Files\Python3.14.0\python.exe 3.14.0 AMD64，SQLite 3.50.4；.venv-i0-ocr 指向同解释器，include-system-site-packages=false。|I1 另建 .venv-i1-core 待批，不修改 I0 环境。不调用 Microsoft Store python 别名。|
|Core / DB 模块|基础与 I0 venv 中均未检出 fastapi、pydantic、uvicorn、sqlalchemy、alembic、psycopg、pytest。|Core 和迁移安装待批，unittest 可候选为基础测试。|
|数据库|PATH 无 PostgreSQL/SQLite CLI；常见安装根未检出 PostgreSQL，快照未找到 postgres 进程。Get-Service 受执行环境权限限制，两种方式互补，系统服务状态仍未知。|不启动服务。SQLite 已随 Python 提供，可开展后续隔离实验；PostgreSQL 专用实测工具待审批。|

复现只读探针：`Get-Command rustup,rustc,cargo,postgres,psql -CommandType Application -ErrorAction SilentlyContinue`；`Get-PSDrive D`；`node --version`、`npm --version`、`git --version`；`vswhere -all -products * -format json`（固定 Installer 路径）；`python -I -B -c "import sys,sqlite3; print(sys.executable, sys.version, sqlite3.sqlite_version)"`（显式 D 盘解释器）。WebView2 以 EdgeUpdate Clients 注册名和 pv 对照 exe 文件版本。仅用 GlobalMemoryStatusEx 读资源。

环境审计子项 **Pass**，包含已知缺口。构建能力、服务运行和数据库比较实测 **Not Run**。所需软件目录及操作见 [合并申请](DEP-I1-001.md)。
