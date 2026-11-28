# DEP-I1-001-B 离线安装申请准备稿

2026-11-28。负责人裁决改为四个独立子批次。以当前 [B1](DEP-I1-001-B1.md)、[B2](DEP-I1-001-B2.md)、[B3](DEP-I1-001-B3.md)、[B4](DEP-I1-001-B4.md) 及审批记录为准。以下保留最初合并准备稿。

## 材料与目标

已审 Rust/Cargo 1.95.0 MSVC x64 三个组件、EDB 17.12-2 与 Python 22 wheel 的官方哈希、大小、架构和许可摘要。纯 Python 与 binary 两份依赖闭包分开，Psycopg 3.3.4 的 LGPL 条件及 binary 自带 libpq/TLS 版权分别确认。建议先以 pure 版和审核后的同一 EDB libpq 隔离比较，可避免在同一 Core 目录引入两套 libpq。正式采用和分发仍待决定。[材料索引](DEP-I1-001-A-evidence.json)

已获得 48 个原包共 524,134,866 B，全部归档条目的展开体积合计 1,751,494,758 B。两套 Python hash lock 位于 A 批缓存的 `metadata/i1-core-pure.txt`（21）和 `metadata/i1-core-binary.txt`（22）。B 预算应按实际选择去重，列出 npm/Cargo 补包、原生构建临时文件、产物、测试数据与恢复副本。4 GiB 仍是原申请中的待批值。

所有目标路径位于 D:\PRTS-Copilot。候选工具链 .cache/i1/toolchains/rust-1.95.0-msvc，Cargo vendor/caches 与 npm cacache 放 .cache/i1，Core 独立 .venv-i1-core，PostgreSQL 隔离目录 .cache/i1/pg-17.12-2，测试实例 data/i1/test，构建 build/i1、日志 logs/i1 和备份 backup/i1。已有系统内容不迁移。PostgreSQL 部署集建议仅含验证所需 server、工具、扩展支持、原生库和相应许可，pgAdmin、其内嵌 Python 和无关组件从部署中排除，最终条目逐文件锁定。

## 步骤与离线证明（待批准）

1. 对计划用原包按索引复算 SHA 并对目标判定冲突。Rust 使用三份归档的正式组件布局，只有 B 明确允许的安装脚本可在目录/行为核对后运行，验证 `rustc -vV`、`cargo -V`。对 MSVC x64 构建仅子进程传递私有 CARGO_HOME / PATH / INCLUDE / LIB / 临时目录，按 B 核准命令和现有 SDK 验证最小链接产物。当前没有落盘部署路径。
2. Cargo 最终以本项目确定 features/target、锁文件与完整 '.crate' 来源。对每个依赖核官方 checksum、target 标记、许可、proc-macro 和 build.rs。容许执行清单列版本、SHA 和用途。只有 vendor/config 完备后才做 `cargo metadata --locked --offline --filter-platform x86_64-pc-windows-msvc`，其后 B 另核承诺范围内的 `cargo build --locked --offline`。上游锁含其他工作区成员，不代替该锁。
3. npm 决定修补 Vite 后，以该版本重新锁 Win32 x64 optional/peer。用获批的逐文件本机 `npm cache add <已审tgz> --ignore-scripts` 构建专用缓存，校验 lockfile integrity、lock version 和本机容量，再用 `npm ci --offline --ignore-scripts --cache <专用目录>` 检查。tarball 库存不等同 cacache 可用。只允许已审核 lifecycle，默认没有。任何需要脚本的 native 安装需单列。
4. Core 仅批准后用 D 盘现有 CPython 3.14.0 创建独立 venv。拟用 `<新venv-python> -m pip install --disable-pip-version-check --no-index --find-links <原包目录> --require-hashes --only-binary=:all: --require-virtualenv --no-cache-dir -r <批准的变体锁>`。核 `pip check`、版本、cp314 原生模块和 libpq 加载路径、策略内低资源退出。采用 pure 时把已批准 EDB libpq 路径显式限制在应用私有进程，核实际加载的绝对路径和哈希。binary 备选需额外校验捆绑 DLL 及许可证。I1 本机 LGPL 使用须明确批准，未来分发的对应源码、替换与重新链接条件需在发行前复核。失败只回滚隔离环境和专用路径中的产物。
5. PostgreSQL 仅解包到明确 D 盘隔离目录。B 前/后按允许边界校验 EDB PE 签名、原生组件许可和运行库。用本机临时唯一端口、专属测试目录及认证方式，再运行项目拥有的 `initdb`、`postgres`、`pg_dump`/ `pg_restore`。不注册系统服务，不动原库。SQLite 实验复用已装内置实现，并与 PostgreSQL 分开跑。T01、T02 真实测试另有计划。

## 阻塞与停止条件

Vite 8.0.12 受官方公告，建议改为另行审查的 8.3.7 或经确认的同线后续修补版。原 npm 图尚未完整锁定，Cargo 图和 vendor 未封闭，Windows 链接、PostgreSQL 实际依赖和最终空间预算均未知。未获完整 B 审批前不运行上述安装或构建命令。出现哈希/签名/许可证/路径异常、容量/内存触发或外部网络要求即停止并保留证据。

回滚只处理当前拥有的隔离产物与进程，先正常完成或回滚事务，关闭自有测试进程，确认目录绝对路径后再另行处理。保留审计缓存、测试备份及日志；不破坏 I0 或用户真实数据。
