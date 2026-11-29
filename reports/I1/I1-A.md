# I1-A 启动、只读审计与技术审批报告

## 2026-11-29 专项收尾

B1、B2、B3-NPM、B3-CARGO-S01、B4-SIGN/B4-DB 的限定实证均完成。已归档新 B2 hash lock、Core 独立实测、前端真实渲染、Windows Cargo 实际图及数据库对照。Tauri 真实构建仍待 `plist` 版权材料和执行条件审核。I1 按负责人裁决继续 IN_PROGRESS，T01/T02 正式测试仍 Not Run。 [专项索引](DEP-I1-001-B.md) · [实测矩阵](../../docs/process/I1/TEST_PLAN.md)

## 2026-11-28 分批执行增补

B1 项目级 Rust 实际运行和原生链接通过。B2 安装因上游公告保持 Blocked，静态 19 wheel 及内置 SQLite 合成测试通过。Vite 8.3.7 与 Windows npm 锁完成，B3 正式安装构建待批。B4 EDB 白名单就绪，整个 PostgreSQL/Psycopg 运行实验待批。T01/T02 尚未执行，I1 IN_PROGRESS。 [B1](DEP-I1-001-B1.md) · [B2](DEP-I1-001-B2.md) · [B3](DEP-I1-001-B3.md) · [B4](DEP-I1-001-B4.md)

## 2026-11-28 A 批增补

负责人批准 DEP-I1-001 A（限定）。48 个原包已通过官方完整性核验。Rust 发行清单验签，Python 的 pure 与 binary 候选锁闭合，EDB ZIP 通过官方摘要校验，npm 12 项元数据签名通过。I1-A 仍待闭合前端版本与 npm/Cargo 项目级依赖，以及后续实装与实际工具链验证。B 批待审批，I1-B–G 均 NOT_STARTED。 [执行报告](DEP-I1-001-A.md) · [机器证据](DEP-I1-001-A-evidence.json) · [兼容性矩阵](TOOLCHAIN_A.md) · [B 批准备稿](DEP-I1-001-B.md)

## 启动审计归档

2026-11-28（Asia/Shanghai）。I0 由负责人正式签收，归档提交 `6af7942` 和本地 `inc-00-accepted` 在 I1-A 开始前验证。I1 **IN_PROGRESS**，I2–I7 NOT_STARTED。

|检查|当前状态|证据|
|---|---|---|
|I0 正式结项|Pass|[I0 结项](../I0/CLOSEOUT.md)；修订 T00 和 42 项历史回归通过，现有私人证据保留。|
|I1-A 环境只读审计|Pass|Windows 11 25H2、Node/npm、Python、MSVC/SDK、WebView2 与资源证据。在调查范围内未找到 Rust/Cargo 和 PostgreSQL。 [环境](ENVIRONMENT.md)|
|开源调研和设计复核|Pass（已核源码及范围）|官方 Tauri React TS、Windows Job、FastAPI、数据库备份/迁移和 EXE 测试。候选尚未进本机。 [调研](oss_survey.md) · [设计](../../docs/process/I1/DESIGN.md)|
|数据库初选资料|Pass（文档对照）|主库保留 PostgreSQL，SQLite 为已有轻量候选，建议隔离同条件测。无性能实测，未更改架构。 [预审](DATABASE.md)|
|安装闭包与目标机工具链|Blocked|合并审批待批，官方 Rust/EDB 原包校验未完整取得，Tauri 原生目标及许可证闭包未锁。 [DEP-I1-001](DEP-I1-001.md)|
|I1-B–G 与 T01/T02|Not Run|未创建正式应用、构建 EXE、启动 Core/DB 或执行验收。 [拆分测试计划](../../docs/process/I1/TEST_PLAN.md)|

官方文档与源码由浏览器查询及 GitHub 文件接口读取，未运行从外部项目获取的任何内容。命令行 `curl --max-time 7` 访问官方校验元数据在当前环境 DNS 返回 6，未取得摘要、未落盘外部材料。许可和 Windows 构建影响在审批中单列。

**本轮提交 DEP-I1-001 A 批待负责人审批。** 范围为锁定官方发行材料、限定缓存及静态审计。安装和使用须在对版本、依赖闭包、签名与许可形成具体证据后决定。可同时评审正式框架、协议、数据库和测试草案。 [执行计划](../../docs/process/I1/PLAN.md)
