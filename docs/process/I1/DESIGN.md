# I1 基础工程设计复核

2026-11-28，设计草案。V0.6 技术栈保持 Tauri/Rust、React/TypeScript、独立 Python/FastAPI/Pydantic Core。代码实现、应用构建和正式数据库部署尚未启动。采用 [I1-A 证据](../../../reports/I1/I1-A.md) 和 [测试计划](TEST_PLAN.md)。

## 最小结构与边界

|模块|职责|
|---|---|
|apps/desktop|从官方 React TS 模板最小落盘；主窗与首页、设置、状态、诊断、关于、许可入口。本机打包资源。WebView 仅访问必要 invoke 命令。首页明确区分工程验收与未开放的后续模块。|
|桌面 Rust 宿主|应用实例锁（同用户且项目实例唯一）和进程所有权。创建隔离 Job，管理 Core 真实句柄、单次启动、健康探测、有限重启、退出清理。|
|services/core|单 worker，版本化 FastAPI，Pydantic 校验，不启动 WGC、OCR 或后台 LLM。健康与就绪分离，持久化异常时 DEGRADED；数据库暂不可用依然可提供授权诊断。|
|contracts|版本、固定 schema、错误码与状态映射，前端不接触 token、网络监听或物理数据库路径。|
|D 盘路径|D:\PRTS-Copilot\data\i1（配置/项目数据）、logs\i1、backup\i1、build\i1 与 .cache\i1；测试独立临时根。WebView2 系统安装保持原样；应用专用数据目录优先显式指定 D 盘，实际路径仍待验证。|

## Windows 生命周期与本机认证

STARTING → READY/DEGRADED → STOPPING → STOPPED，超时或异常清理后 FAILED。宿主只处理自己创建的子进程句柄。优先复用 Windows Job Object 的 KILL_ON_JOB_CLOSE，候选实现为可核查的进程创建/入 Job 后才允许 Core 初始化。系统注册方式与全局服务不纳入。子进程创建后入 Job 失败直接撤销；不采用按名字结束进程。正常先经受控本机通道发退出请求并等待，超时仅回收本应用 Job；测试宿主异常退出、嵌套 Job 限制和 race。暂定启动 10s、请求 2s、停止 5s，每个失败窗口最多自动尝试 2 次，此后显示 FAILED 等用户重试。

宿主用 OS CSPRNG 生成每次启动随机 token（≥32 随机字节），走受控 stdin/握手管道，token 不入参数、配置、环境或日志。Core 只绑定 127.0.0.1，默认由 OS 选端口，持有实际监听 socket 后从单独协议流认领端口；严格验证握手协议和 schema。进程重启即轮换令牌和会话版本。WebView 的 invoke 仅固定应用功能，传输由 Rust 宿主代理，HTTP 客户端禁代理/跳转，不接收跨域 Origin，验证 Host；不提供 WebView 的 HTTP/shell/文件任意访问。401/400/409/413/503 按统一错误 JSON，默认正文上限 64KiB，读取时也限长及总时限。无通用查询或执行。最小事件先由宿主状态回调，只有可核需求才另行设计 WebSocket。以上须 T02 验收，Same User 攻击进程边界及系统权限约束需显式记录。

## 配置、迁移、备份和诊断

版本化配置 JSON/Pydantic，明确数据路径、schema、连接配置（秘密单独处理）、恢复策略和资源参数。写入同目录临时文件并原子替换，留上一已验证备份；损坏读入只报错或在用户明确选择后恢复，保留原件。数据库 engine/实例 ID 持久绑定，迁移失败进入保护态。真实迁移及恢复遵循 [数据库预审](../../../reports/I1/DATABASE.md)。

日志 JSONL 时间、模块、等级、request_id、固定事件和错误码。过滤 token、绝对私有输出、存库字段等，优先标准库 RotatingFileHandler，由每进程持有独立日志。建议两类主日志每个 5MiB、最多 4 份保留，额外测试/迁移/备份记录分根按预算管理。遇内存压力仅暂停可选任务，已开始的事务安全完成或明确回滚。初始预算见 [计划](PLAN.md)。

宿主与 Core 的握手、鉴权和版本合同已细化为 [API 契约](API_CONTRACT.md)。资源护栏按自有进程归属统计，空闲私有内存 P95 ≤600 MiB，运行峰值 ≤1 GiB。可用物理内存低于 1.5 GiB 延后可选启动，低于 1 GiB 进入暂停/降级，恢复阈值 1.5 GiB 且持续 15 秒。写入中事务必须正常完成或回滚，归属不明进程单列。

A 批已完成部分原包和静态兼容性核验。数据库沿用 PostgreSQL 主库候选，SQLite 隔离对照。前端 Vite 和项目级锁遗留问题在 A 批报告登记。正式组件安装、执行与构建仍受 B 批门禁约束。 [A 批执行](../../../reports/I1/DEP-I1-001-A.md) · [工具链矩阵](../../../reports/I1/TOOLCHAIN_A.md)

## 分批引导设计

B1 使用已审三份组件的 `manifest.in` 直接布局，先校验签名、原包、PE、组件和路径，再在隔离目录部署。项目自有无依赖 Rust 与 Cargo 程序使用显式 x64 MSVC/SDK 路径。解析用独立 Cargo 项目和 D 盘 Cargo home，限定 crates.io sparse 与其官方原包，B3 审查前不编译 Tauri。

B2 使用五个固定根包解析已审 wheel 的实际闭包，项目级离线安装。仅用合成元数据验证 SQLite 和临时回环服务。数据库写入单独走短事务，回环测试独立子进程，凭据只走 stdin，端口由 OS 预分配。正式框架仍走原 T01/T02 门禁。B4 的 EDB 与驱动各自待批。

前端优先使用本地状态视图及明确的未连接降级，Core 未连接时不展示虚构的健康、日志或诊断结果。B2 的回环管线采用专用本地 socket、固定 host/origin 检查、会话令牌及结构校验，供后续 Core 独立接入。

已验证前端静态预览和 Core 自有进程边界。Core 收取 stdin 会话令牌，成功绑定后写出 stdout JSON 握手，关闭控制管道触发正常退出。持久化未整合时健康状态为 DEGRADED、就绪为 503。正式桌面宿主须继承控制管道、管理自有进程 Job 并提供有限命令。数据库实验独立于当前 Core，不作为健康状态的来源。 [数据库 ADR](../../../reports/I1/DB-ADR.md)

## 正式开发构建

固定 Windows x64、Rust 1.95、MSVC 14.16、SDK 17763、Tauri 2.12.7 和锁定 Vite 资源。开发 EXE 嵌入静态页面，保留一个工作台窗口；禁用打包，从当前审计的 Cargo 缓存离线构建。使用默认文件与网络沙箱，不将 Cargo 离线视作入口隔离。原包、展开源码、两套 features、原生资产和实际构建可达范围经过复核后才运行构建。构建输出、链接临时文件及诊断共用 4 GiB 限额。

ADR-I1-005 现已获批。PostgreSQL 以项目私有进程、仅回环、SCRAM、独立应用和管理身份运行。Alembic 迁移及备份恢复要求见 T02。SQLite 保持为独立轻量及缓存用途。PostgreSQL 不可用时，Core 保留鉴权诊断并显式降级。

### PostgreSQL 初始应用 Schema

应用表置于 `prts`。受控管理连接执行 Alembic，绑定预先提供的 engine UUID，记录应用版本和迁移版本。相同 engine 的再次迁移幂等。未知版本、缺失身份和其他 engine 进入拒写保护。日常接口仅需应用角色读取状态与修改指定设置列，每次修改必须匹配读到的 revision。备份恢复须在独立目标校验版本、engine UUID 和内容后再由专门恢复步骤处理。

正式 Core 使用当前 Windows 用户的 DPAPI 加密项目凭据，初次初始化所需的明文口令文件只进入用户专属 ACL 的临时目录，并在 initdb 返回后移除。完整图由宿主管理，PostgreSQL 以 Core 的子进程运行。由 Core 先停写，结束有界数据库请求，再对确认为自己启动的实例发出 PostgreSQL 正常 `fast` 关闭。异常 Job 回收按数据库崩溃恢复记录。 [DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) · [pg_ctl 17](https://www.postgresql.org/docs/17/app-pg-ctl.html)

## 最终集成补强

主窗口关闭事件先进入 STOPPING，并在后台等待 Core 的退出确认，保持界面消息循环可用。控制管道关闭时 Core 立即停止接收写入，跟踪已提交到线程池的数据库操作，等待有界排空。Core 的退出确认必须晚于数据库关闭，宿主区分正常退出与超时/异常 Job 清理。诊断返回固定结构、有限事件和请求关联 ID。

桌面设置桥仅允许读取与保存 `compact` 及匹配的 revision。凭据留在宿主和 Core。前端将连接失败、冲突和已保存分别显示。凭据 DPAPI 文件和初始化明文使用项目私有 ACL，失败时保持原文件和数据库。

### I1 隔离验收入口

在 debug 开发版提供固定隔离实例入口，工作台和 Core 仍走正式 IPC 与控制管道。测试实例、日志、WebView 配置分别绑定到固定路径，启动拒绝未知参数和重解析路径。窗口关闭由正常 CloseRequested 处理。驱动测试仅通过固定隔离实例设置与诊断接口取证，不接入正式数据库。新合成集群及相关证据纳入 B4 累计容量。

### REVIEW-I1-0004 恢复及存量权限整改

独立恢复目标采用固定空白目录和临时回环端口，使用已批准的 PostgreSQL 17 工具及合成备份。先校验备份来源和哈希，再初始化目标和最小角色。恢复命令在事务内执行，保持已有数据库拒覆盖；用目标表结构碰撞验证错误退出和回滚。源库不启动，比较执行前后文件字节。容量预检将历史 B4、正式测试文件和本轮相关持久证据计入，批次期间记录采样峰值、间隔和停止原因。恢复范围为异目录逻辑恢复。 [PostgreSQL 17 pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html)

存量 ACL 维护只显式写批准的两个对象。Windows 会传播可继承 ACE，因此停机时先收集这两个对象和子项安全描述符、本机校验值及当前用户归属。修改后验证密文字节、库内容、所有者和有效权限，再做正常启动关闭。安全描述符只本机留存。 [Windows DACL 继承](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-setnamedsecurityinfow)

### REVIEW-I1-0005 Release 开发验证

在原工作区按固定 Cargo Release profile 构建 AMD64 单个 EXE，产物放独立 `release-target`。延续自有 Job 的内存和退出控制，以及默认文件/网络沙箱。先比较冻结源码、前端资源、Cargo 锁与已审入口。以既有完整目标目录实际字节加 256 MiB 临时余量估算，同时保留累计上限前的提前停止区间。正常模式采用编译时工作区，需负责人批准后才启动正式项目库进行只读应用验证。Release 与 debug 实证各自绑定 SHA256。 [Cargo Profile](https://doc.rust-lang.org/cargo/reference/profiles.html)
