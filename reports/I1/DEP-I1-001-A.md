# DEP-I1-001 A 批执行报告

2026-11-28（Asia/Shanghai）。审批为 **APPROVED_WITH_CONDITIONS**，执行结果为部分完成。I1-A 的离线安装准备门禁仍 **Blocked**。B 批为 **PENDING_USER_APPROVAL**。I1 **IN_PROGRESS**，I1-B–G 和 I2–I7 **NOT_STARTED**。环境复用现场已有 Git、Node/npm 和 CPython，新增原包仅用于静态审计。

## 分项结果

|事项|状态|实际证据及边界|
|---|---|---|
|官方来源与准入|Pass（已取得材料）|用官方 Rust CDN、crates.io 官方索引/CDN、npm registry、PyPI、PostgreSQL Windows 入口及 EDB CDN。普通沙箱下五个入口 DNS 失败（curl 6），经执行权限审核后均返回 HTTP 200。GitHub Raw TLS 重置（35），用 GitHub 官方文件接口读取同一固定标签的上游锁。crates.io REST 返回 403，公开 sparse 索引和官方 CDN 可用。未改变 DNS、代理、TLS、hosts 或防火墙。|
|Rust/Cargo 1.95.0 MSVC x64|Pass（获取和静态核验）|`rustc`、`cargo`、`rust-std` 3 包，103,651,784 B。先核发行清单 SHA256 和 OpenPGP 签名，钉住 Rust Language 签名钥指纹 `108F66205EAEB0AAA8DD5E1C85AB96E6FA1BE5FE`，后按清单 SHA256 校验三包。GnuPG `GOODSIG`、`VALIDSIG`，退出 0，`TRUST_UNDEFINED`。签名身份依据固定公钥指纹，未给本机信任库新增全局信任。清单内部 Cargo 组件版本为 0.96.0，属 1.95.0 工具链发行。检查组件目录及许可路径，未解包部署。 [Rust 发布](https://blog.rust-lang.org/2026/04/16/Rust-1.95.0/) · [指纹](https://github.com/rust-lang/rustup/issues/3185)|
|Cargo 桌面依赖|Blocked（项目闭包）|Tauri 2.12.7、tauri-build 2.7.6 等 12 个 crate 与 sparse SHA256 一致。上游 `tauri-v2.12.7` 的 `Cargo.lock`（blob `ad2788e5b7c78804e1a5c2004247fc41437572f4`）共 1,029 项：1,003 项 registry、25 项 workspace、1 项 `schemars_derive` Git 引用固定到 `d949e78be5a9a317eb16a8f2c3d966a62236ef7d`。不推定上游 Git 依赖进入本项目。已检查 Tauri、runtime、runtime-wry、utils、wry、webview2-com-sys 包内 `build.rs`，并核 `tauri-macros` 2.7.6 的 `proc-macro=true`。须冻结自有 manifest/features/MSVC 编译目标，形成项目锁、完整 vendor 及允许执行的构建脚本和宏清单。 [上游锁](https://github.com/tauri-apps/tauri/blob/tauri-v2.12.7/Cargo.lock) · [宏声明](https://github.com/tauri-apps/tauri/blob/tauri-v2.12.7/crates/tauri-macros/Cargo.toml)|
|npm 前端依赖|Blocked（Vite 与项目闭包）|12 项官方元数据 ECDSA 注册表签名通过。10 个已保存原包的 SHA512 SRI 一致，涵盖 Tauri JS API、CLI 及 Windows x64 MSVC CLI、React/ReactDOM、scheduler、TypeScript 与 React 类型依赖，未发现下载的 10 包声明四类目标 lifecycle。CLI 原包含 AMD64 PE，未见嵌入 Authenticode 证书。旧 Vite 与 React 插件仅取得已验签元数据。系统 npm 的 Arborist 两次只解析不安装，遇连接重置和入站元数据限额，完整 `package-lock.json` 未生成。Rolldown、Windows x64 optional 及模板非代码素材的审计仍未完成。 [npm 验签规范](https://docs.npmjs.com/about-registry-signatures/)|
|Python Core 锁|Pass（Windows x64 CPython 3.14.0 静态闭包）|FastAPI 0.128.8、Pydantic 2.12.5、Uvicorn 0.41.0、Alembic 1.18.4、SQLAlchemy 2.0.47、Psycopg 3.3.4。按平台标记、Requires-Python、ABI 和依赖版本计算，纯 Python 驱动方案 21 wheel，binary 方案 22 wheel，两者并集 22；登记上游 SHA256 并与实包逐个比对。以 PEP 508 结构复核 wheel METADATA，修正首轮字符串排序造成的 6 项假差异后均一致。原生模块和 DLL 见 `pypi-audit-pe.json`，实装、实际导入及 DLL 加载 Not Run，未核单包发布者签名。|
|EDB PostgreSQL 17.12-2 Windows x64 ZIP|Pass（官方 ZIP 摘要与静态清点）|386,262,342 B，先取得 EDB SHA256 `520c8c6f19abb3b31fa83ec5e486e2f769eedd7593d94e60a7cda8a5bfb4df91`，再核原包一致。22,221 条目，记录 267 个许可类文件，扫描路径与链接。核 `postgres`、`initdb`、`pg_ctl`、`pg_dump`、`pg_restore`、libpq 及 ICU 67、OpenSSL 3 等 AMD64 PE。若干 PE 有嵌入证书表，结构可见，签名主体及信任链 **Not Run**。官方渠道未取得独立 ZIP 发布者签名。建议保持官方 SHA256 核 ZIP，并在 B 明确批准的隔离验证步骤中核目标 PE 的 Authenticode；异常单列待审。打包附带的 pgAdmin 和内嵌 Python 不纳入本项目部署计划。 [PostgreSQL Windows](https://www.postgresql.org/download/windows/) · [EDB 校验索引](https://www.enterprisedb.com//download-postgresql-binaries)|
|Psycopg / PostgreSQL 运行与许可采用|Blocked（采用），Not Run（运行）|pure 驱动使用外部 libpq，binary 原包含已哈希核对的 libpq、libssl、libcrypto，包声明 LGPL-3.0-only。建议先评估 pure 配该 EDB libpq，B 单列使用方式、版权保留、最终分发的源码和替换等义务。I0 的本机 LGPL 审批不延伸到 I1。PostgreSQL 保持主库候选，SQLite 保持既有轻量候选。 [数据库对照计划](DATABASE.md)|
|工具链链接与 T01/T02|Not Run|静态记录 MSVC 14.16、Windows SDK 10.0.17763.0、WebView2 158.0.4370.45、Node 24.14.0、npm 11.9.0、系统 VC/UCRT 及 Python 模块的 PE 依赖。实际 Rust/Tauri 链接、EXE、Core、DB、性能和 I1 验收历史回归留在已批准安装后的切片。 [工具链矩阵](TOOLCHAIN_A.md)|

## 需要裁决的版本与闭包

Vite 8.0.12 落在官方公告的受影响范围内，停止该版本的原包获取和安装准备。建议明确授权把 A 批 Vite 候选改为 **8.3.7**，该版本含列出的修复。获准后先复核该版本完整安全发布、Node 及插件兼容性，再锁 Windows x64 optional 依赖和原生绑定。候选版本、锁和原包仍沿原审批控制。 [官方公告 GHSA-p4f5-76q4-ffq7](https://github.com/vitejs/vite/security/advisories/GHSA-p4f5-76q4-ffq7) · [官方公告 GHSA-9jrq-w75r-8gcw](https://github.com/advisories/GHSA-9jrq-w75r-8gcw) · [Vite 8.3.7](https://github.com/vitejs/vite/releases/tag/v8.3.7)

Cargo 最小剩余工作为确定桌面项目 features/target 后生成目标闭包，取得原包、校验及许可证，再列出可执行的宏和脚本。若最终只能借助新 Cargo 解析，先提交只允许解析的隔离步骤供批准。npm 与 Cargo 两处未闭合。B 仅交准备稿，随后用完整锁和实际占用重算部署/构建预算并申请。 [B 批准备稿](DEP-I1-001-B.md)

## 缓存、完整性与复核

`D:\PRTS-Copilot\.cache\i1\DEP-I1-001` 已保存 48 个原包，**524,134,866 B**（限 1 GiB）。静态资料 **43,408,550 B**（限 50 MiB）。现有这些归档的条目合计展开体积 **1,751,494,758 B**，包括整 ZIP 的附加软件和两候选合集，不作为实际部署或构建预算。Git 只记录核验结果、索引和审计源码。各包来源、版本、大小、摘要及原生审计索引见机器证据，缓存的 `metadata` 保存上游和逐包原始记录。 [发行材料及哈希清单](DEP-I1-001-A-evidence.json) · [第三方许可](../../THIRD_PARTY_NOTICES.md)

已运行的入口如下。下载各步只在此前获批的网络路径执行。审计入口以独占方式写审计记录，复核现有证据用最后一条，避免重复下载或覆盖归档。Rust GnuPG 初次在默认权限下因 MSYS 权限失败，隔离导入的代理退出 2 后确认公钥可读，随后仅验证签名的进程退出 0。Cargo sparse 短名路径初次 404，按官方索引布局修正并重跑通过。npm 对无长度的 HEAD 使用 `Range: bytes=0-0` 的 206 `Content-Range` 总长作为下载预算依据。

```powershell
$python = 'D:\Program Files\Python3.14.0\python.exe'
$meta = 'D:\PRTS-Copilot\.cache\i1\DEP-I1-001\metadata'
& 'D:\Program Files\Git\usr\bin\gpg.exe' --homedir "$meta/rust-signature" --no-autostart --no-auto-key-retrieve --status-fd 1 --verify "$meta/channel-rust-1.95.0.toml.asc" "$meta/channel-rust-1.95.0.toml"
& $python -B scripts/audit_i1_native.py plan
& $python -B scripts/audit_i1_native.py fetch
& $python -B scripts/audit_i1_native.py inspect
& $python -B scripts/audit_i1_python.py resolve
& $python -B scripts/audit_i1_python.py fetch
& $python -B scripts/audit_i1_registries.py npm
& $python -B scripts/audit_i1_registries.py cargo
node scripts/verify_i1_npm_signatures.cjs
node scripts/resolve_i1_npm.cjs
& $python -B scripts/summarize_i1_a.py
& $python -B scripts/summarize_i1_a.py --verify reports/I1/DEP-I1-001-A-evidence.json
```

静态获取/审计完成的入口和 npm 验签退出 0。npm 依赖解析退出 1，保持 Blocked。离线复算 48 原包、16 份索引材料及 21/22 条 Python 锁均通过，退出 0。审计脚本语法、报告内本地文件链接和 `git diff --check` 通过，I0 原型、测试和报告与正式标签一致。原包与上游摘要验证只说明材料一致性，T01/T02 运行仍待实测。
