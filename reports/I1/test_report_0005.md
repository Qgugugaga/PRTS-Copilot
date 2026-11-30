# I1 剩余门禁验证 · REVIEW-I1-0004

2026-11-30（Asia/Shanghai）。I1 **BLOCKED**。公开审查基线 `8422965de2d87d7064086556f171f90333a37b6a`，指令提交 `34f862d93515e9372d78b91899effb0c562aefed`，原文 blob `7e7e1fd4ec681013756efa3767eae33382f7baae`。启动时本地工作区干净，交付源码基线 `51a866271ec18e33e53d59220cd321cf5472409a`。远端只更新了指令。保持冻结运行时代码 `2d6ee403d15f546398ad2ed0c929a90a79c0230e`、第 14 号 EXE SHA256 `7aa92834d115a7a01d648acd1722e85415c5563981223980f6194cbe4358c6c8`、Core 协议 1 与 PostgreSQL 17.12-2 / Schema `0001_foundation`。本轮修改运维和测试驱动，无运行时改动。报告 0004 的 10 次启停、30 分钟和离线回归继续适用。

## 专项授权及执行

- **SEC-I1-ACL-01 Pass**。确认数据目录、凭据、祖先及 PostgreSQL 全树无链接或重解析点，读取所有者及原安全描述符，保持工作台单实例互斥并核对宿主、Core、PG 停机。合成副本先验证收紧及回滚。正式目录和文件的显式 DACL 均收紧为当前 Windows 用户，1,308 个后代的变化仅来自目录继承。1,281 个文件的哈希在停机修改前后全部一致，原安全描述符留在具有用户专属 ACL 的本机日志目录。正常工作台随后显示 Core 和 PostgreSQL READY，退出 0，两个回环监听及自有进程全部释放，PID 文件移除。正式用户数据未参与故障注入。该操作未向测试者导出正式明文。当前用户 DPAPI 不隔离同一用户进程。 [Microsoft Windows DACL 继承](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-setnamedsecurityinfow)
- **B4-RESTORE-01 / T02-E03 Pass**。校验报告 0004 的 6,133 字节合成备份，SHA256 `d683fa84a37337737a22065af8165cbc6e74b2779e3762f604ff05407980e3c8`。使用批准的 EDB 工具在一个全新数据目录初始化回环 PG。源保持离线且目录文件哈希一致。恢复后 engine UUID、应用版本、Schema、迁移事件及设置值 `compact=false, revision=14` 匹配。恢复的应用角色可执行受限的 UPDATE，回滚后值保持，越权 DELETE 被拒绝。故意让应用表冲突，事务恢复命令退出 1，先创建的表被回滚，既有 sentinel 42 保留。空目标恢复命令退出 0。数据库正常关闭，监听释放。范围为跨数据目录的逻辑恢复。 [PostgreSQL 17 pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html)

## 剩余用例结果

|用例|状态|本轮证据|
|---|---|---|
|T01-B01|Blocked|已保留报告 0004 真实桌面五页与窗口尺寸。受控断网、实际多 DPI 未执行，需要负责人安排条件。|
|T01-C02|Pass|真实 Windows Rust 监督器运行自有子进程。启动文件缺失提交失败，坏握手拒绝且 3 次收敛，独占回环端口冲突 3 次拒绝且原监听保持，无握手启动等候 3 次约 32.527 秒后 FAILED。与冻结 EXE 真实 Core 异常及界面状态证据配合。|
|T01-C03|Pass|同源 Windows Job 在测试宿主异常终止后释放自有监听。Core 故意不回复健康请求时 DEGRADED 后 3 次失败收敛，约 17.712 秒，旧端口释放。确认丢失及超过 25 秒关闭期限均报告失败，专属监听释放。真实隔离 PG 在事务写入后故意延迟提交，触发排空超时，宿主未报告正常确认，旧写入收到失败，重新启动后设置保持。|
|T01-F01|Pass|冻结 EXE 经过合成凭据缺失、密文损坏、PG 主版本错误三种启动保护。每轮拒绝 READY、拒绝设置写入、确认关闭，缺失或受污染文件逐一按哈希恢复。真实正常 GUI 保存及重启证据来自 0004。|
|T01-F03|Blocked|真实 Windows 内存读取及阈值注入，真实监督器、Core、PG 完成延后启动、降级拒写、15 秒以上等待、仅一次恢复，设置保持。实际可用物理内存保持在高位。提交等效证据申请，真实全系统低内存仍 Not Run。|
|T02-D01/D02|Pass|同源码真实 Rust 监督器启动两代隔离 Core 及 PG，检查不同 token、过期 token、无凭据、Host、Origin、内容类型、畸形 JSON、流式上限、慢正文 408 和取消后继续服务。返回固定错误与 no-store。读设置与诊断走同一宿主方法，宿主拒绝非法 revision。客户端探针直连自己所属 Core，冻结 EXE 的实体设置与外部负例证据来自 0004。|
|T02-D03|Blocked|正式 ACL 及正常使用已验证。静态检查 CSP、五项固定 invoke、导航限制、禁 DevTools 和 debug 入参门禁。debug 控制标记文件按测试驱动预检并区分日志，仍以本机同用户可写工作区作为信任边界。发布 profile 的实际行为未运行，需单独批准离线 release 验证。|
|T02-E01|Pass|隔离真实 PG 内使用单独逻辑数据库。应用角色迁移得 SQLSTATE 42501；在真实 DDL 已发出后人为断开 SQLAlchemy 连接，PG 回滚且保留原记录。健康初始及重复迁移通过，缺表状态被拒绝，修复后原始设置一致。冻结 EXE 初始启动及正常再次启动证据来自 0004。|
|T02-E03|Pass|见 B4-RESTORE-01。|
|T02-E04|Pass|冻结 EXE 分别验证凭据缺失、损坏、PG 版本不符、engine UUID 错误及 Alembic revision 错误。Core 拒绝 READY/写入，关闭端口，恢复测试输入后原件哈希或逻辑状态一致。无 SQLite 回退。|

真实故障、测试注入与测试驱动失败分列。三项 Rust 故障组采用与冻结版相同的 `core.rs` 和 `windows_process.rs`，健康/配置输入由专属合成进程产生；超时事务包含真实 PostgreSQL 数据库操作。目标后端通过只读及拒写取证。上一轮实体 UI 和全程资源数据仍指向第 14 号 EXE，独立 Rust 测试二进制用于上述故障测量。

## B4 全量账与历史偏差

报告 0003 记录的 509,974,230 字节漏计当时的正式测试数据库 50,032,901 字节。能复算的下界为 **560,007,131 字节**，较当时批准的 512 MiB 多至少 **23,136,219 字节（22.06 MiB）**。历史额度和原证据不追溯修改。未取得当时全程峰值，不能以当前余额覆盖该问题。

获批 768 MiB 后，在创建恢复实例前按旧扩展口径测得 639,831,529 字节，留 136 MiB，涵盖实例、额外逻辑库、WAL、临时和证据余量。恢复批次 8 次采样的磁盘峰值 **697,778,577 字节**，结束实测 **697,779,654 字节**，全组私有内存采样峰值 **73,297,920 字节**，最低物理可用内存 **14,660,341,760 字节**。短时段采样可能漏掉中间分配。故障宿主批次逐轮采样，Rust 专项执行有磁盘准入及运行守护；迁移组件测试有分支前后检查。旧批次缺失的峰值仍保留，未以结项数字推断。

结项全量计入共享批准的展开运行时、签名证据、全部合成实验与恢复、正式数据库、相关临时和正式 Core 日志，共 **706,171,429 / 805,306,368 字节（约 673.46 / 768 MiB）**，其中新增恢复目录 **57,948,642 字节**。详细账为 85,048,956 + 59,270,462 + 511,818,323 + 50,032,901 + 0 + 787 字节，各根不重叠。已知带封存签名的原 ZIP 386,262,342 字节位于 A 批原包缓存，仍在该单独授权的账中；安装和构建预算继续分开。后续新驱动同时计入正式 Core 日志。

## 缺陷与证据

|记录|状态|处理|
|---|---|---|
|DEF-I1-B4-COUNT|已修正当前计量|记录 0003 历史超额下界。活跃驱动计入正式库、相关临时和 Core 日志，保持原预算逐次预检。|
|DEF-I1-FIXTURE-PATH|复测 Pass|Rust 首轮自检将 Windows 扩展路径与非规范分隔符直接比较，三项未执行。修正规范路径后，三项故障组 Pass。|
|DEF-I1-FIXTURE-ACK|复测 Pass|第二轮鉴权测试错误要求独立无数据库 Core 的关闭确认，鉴权组 Fail。改为真实监督器加真实隔离 PostgreSQL，专项通过。|
|DEF-I1-LEGACY-ACL|正式运行验证 Pass|显式收紧两个对象、同用户最小 DACL、停机原件一致、正常启动及关闭验证。|

原日志、截图原件、SQL 逻辑备份、敏感凭据与可逆 ACL 安全描述符均保留本机。 [脱敏证据索引](evidence_0005.json)

## 复现与回滚边界

```powershell
$py = '.\.venv-i1-core\Scripts\python.exe'
git hash-object prompts/NEXT_STEP.md
git diff 2d6ee403d15f546398ad2ed0c929a90a79c0230e -- apps/desktop/src-tauri/src apps/desktop/src services/core
& ./scripts/i1_restrict_formal_acl.ps1
# -Apply 只用于 SEC-I1-ACL-01 的一次经批准停机操作
# -Rollback 使用本机受保护描述符，在停机时恢复并比较 DACL
& $py -B scripts/i1_restore_isolated.py
& $py -B scripts/i1_validate_storage_faults.py
& $py -B scripts/i1_validate_storage_faults.py --sql-metadata
& $py -B scripts/i1_validate_storage_faults.py --migration
```

复跑在项目目录固定工具和资源允许时使用新证据标签，恢复及迁移驱动会拒绝已存在目标。Rust 批次沿用第 15 号隔离构建工具设置和 `clean-target`，独立工作目录为 `apps/desktop/src-tauri`，将 `PRTS_I1_SUPERVISOR_BATCH` 设为新标签。实际 Cargo 参数为 `test --locked --offline --target x86_64-pc-windows-msvc --features custom-protocol --test supervisor_windows -- --nocapture [测试过滤名]`。原批次日志与退出状态见本机 `build/i1/desktop-dev/supervisor-review-0005-*`。本轮工具不修改冻结运行时。紧急恢复仅在获批对象用受保护的本地原 DACL，不覆盖正式数据库。合成故障还原本地输入及设置，不以重置正式配置作回滚。

## 结论

I1 仍 **BLOCKED**。剩余为 T01-B01 真实离线及多 DPI，T01-F03 真实低内存或明确批准的等效验证，T02-D03 实际 release profile 验证。等待负责人和 ChatGPT 复核，I2–I7 为 NOT_STARTED。 [正式矩阵](../../docs/process/I1/GATE_REVIEW.md) · [资源门禁变更申请](../../docs/process/I1/CR-I1-001.md)
