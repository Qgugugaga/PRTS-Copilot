# I1-A 数据库选型预审

2026-11-28。V0.6 以 PostgreSQL 为主数据库，SQLite 为轻量候选/兼容缓存。现阶段保留已批准设计。两种数据库均仅规划项目隔离验证，正式部署方式或主库切换须由负责人评审。

|方面|PostgreSQL 17.12 候选|CPython 3.14 自带 SQLite 3.50.4|
|---|---|---|
|空闲内存、连接与冷启动|独立 postmaster、共享缓存和每连接服务端逻辑。会话池应限量，实际占用与启动未测；默认配置件不代表本机值。|嵌入 Core，进程开销合并在服务内，连接打开本地文件；仍有页缓存、文件锁与 WAL 开销，实测未跑。|
|单用户桌面与部署|引入独立进程树与动态端口管理；Windows x64 官方下载页链接 EDB 便携 ZIP；二进制、VC 运行时、工具与被捆绑许可需实包审核。|标准库已经可导入，无系统服务，单进程数据访问实现简单。文件和附属 WAL/SHM 需留本机受控目录。|
|并发和一致性|MVCC、多个并发写事务及锁冲突检测。可管查询、索引、事务、约束与可重复读，适合后续工作并发。|WAL 模式可并行读和一名写者，长读可能推迟 checkpoint。显式事务、索引、外键需配置，无跨后端自动兼容。|
|版本化和后续增量|Schema 版本与数据快照/正式 ID 分离，主库适合关联查询和并发批任务；I2–I6 实际规模尚未验证。|可版本化，复杂迁移常需重建表；缓存/轻量方案须明确定义只在授权用途内。产品规模及并发风险待测试。|
|可靠性、异常断电|WAL 重放依赖同步设置及存储持久性；真实断电未执行，用测试库强制进程中止验证事务和重启。|WAL 或 rollback journal 的持久性取决于 journal/synchronous 及文件系统；同样需隔离故障验证，不拷贝活库裸文件。|
|备份与实际恢复|用匹配主版本的 `pg_dump -Fc` 和 `pg_restore --exit-on-error`。逻辑备份后恢复到新隔离库，校对内容和版本，再决定切换。|SQLite 在线 Backup API（`Connection.backup`），校验 `integrity_check`、`foreign_key_check` 与逻辑校验和，保留原文件。|

权威材料：[PostgreSQL WAL](https://www.postgresql.org/docs/17/wal-intro.html)、[内存选项](https://www.postgresql.org/docs/17/runtime-config-resource.html)、[pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html)、[SQLite WAL](https://www.sqlite.org/wal.html)、[SQLite Backup API](https://sqlite.org/backup.html)、[SQLite 3.50.4 backup.c](https://github.com/sqlite/sqlite/blob/version-3.50.4/src/backup.c)、[Alembic 批迁移](https://alembic.sqlalchemy.org/en/latest/batch.html)。

## 候选实验与决策点

同目标机、同稳定资源条件、同测试元数据和迁移脚本，分别跑单引擎，建议冷启动/关闭各 10 次、读写并发 1/4、空闲 60 秒和目标机与模拟器并行的 30 分钟运行。报告进程组私有内存/CPU、P50/P95 冷启动与连接、读写、事务回滚、异常中止后数据一致性、备份大小及恢复时间。PostgreSQL 建议单独在 D 盘测试 cluster，以项目拥有的非系统服务进程启动，回环绑定、专用用户、SCRAM 和随机高端口。首次测连接池上限 2，shared_buffers 初始候选 32MiB，保留默认安全持久性选项，参数与版本必须随结果归档。正式打包和生产运行方式另行评审。

SQLite 仅验证独立测试文件及同等数据、事务/回滚场景。运行配置包含数据库 engine ID、实例标识、schema revision，用户数据目录与测试目录分开。数据库暂不可用时 Core 可报 DEGRADED 并停止业务写入；不得静默切引擎或回退到空库。恢复或迁移失败保原实例和校验记录。

此时 PostgreSQL 便携包安装、实际运行、实体比较均 **Not Run**。SQLite 仅确认内置版本，性能/断电/恢复均 **Not Run**。待 [合并审批](DEP-I1-001.md) 固定版本与许可证后，才实施隔离实测。

## 已批准的实测设计补充

对每个引擎单独创建 D 盘测试实例。用同一合成种子和逻辑表 `app_metadata`、`dataset_snapshot`，记录 `db_instance_id`、数据版本、schema revision；统一测试 1 万条记录的 CRUD、唯一及关联约束、带索引范围/排序、事务失败回滚。顺序跑连接与启动、空闲 60 秒、1 与 4 个并发读任务及单个写者，再测试两并发写的响应及正确性。分别记录引擎实际隔离、页缓存和 checkpoint 配置，不以默认配置差异推断业务收益。

迁移采用重复初始化、有备份的正向升级和故意失败的约束迁移。跨版本读取旧快照并检查新写入与旧数据一致，比较迁移前后逻辑校验和。备份、恢复使用新目录，校验行数、引用和版本；在隔离测试数据的专用进程上模拟异常退出，验证重启后已提交事务在、未提交事务撤销。对照部署记录进程树、启动参数、文件占用、维护步骤、回退故障恢复和启动依赖。资源采样按批准的自有组口径，不叠加 SQLite 和 PostgreSQL；系统不足时延后测试，不强制终止写库进程。以上为计划，实例和操作实测均 Not Run。

## B2 实测起点及 B4 对照规模

已用 CPython 3.14.0 内置 SQLite 3.50.4 完成 1,000 条合成快照，核对逐条 CRUD、回滚、跨进程持久化和备份恢复，恢复结果 999 条。Alembic 及 PostgreSQL 对照仍 Not Run。后续比较用相同的 `app_metadata(id, instance_id, version)` 和 `dataset_snapshot(id, label, generation)` 模型。以每轮重复的确定性生成序列为输入，建议小 1,000、中 10,000、大 50,000 条，按 20 条/局的估算约覆盖 50、500、2,500 局，仅作为负载档位。两个后端都用参数化 SQL、相同逻辑表约束、相同索引列和同样的批量事务边界。

测试入口统一接收引擎、规格、种子、重复次数及独立运行目录，记录冷启动及连接、60 秒空闲、单条 CRUD、索引结果、定长批导入、读并发 1/4 和写并发 1/2、事务回滚、迁移、恢复、被中止未提交的事务。每条操作计时与逻辑行校验分开，报告 N/P50/P95、数据库文件与资源。两个后端分时运行，记录实际后台资源和差异说明。 [SQLite 真实基础结果](DEP-I1-001-B2.md) · [PostgreSQL 审批](DEP-I1-001-B4.md)
