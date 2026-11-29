# I1 PostgreSQL 基础持久化与桌面联通

2026-11-30（Asia/Shanghai）。I1 **IN_PROGRESS**。

## 实际结果

|范围|状态|证据|
|---|---|---|
|独立合成库，Alembic 与事务|Pass|首次迁移及幂等、拒绝错误 engine ID、拒绝未知 revision、应用角色最小写权限、设置冲突、写入回滚通过。故意引入迁移失败后，事务撤销新 schema 并保留既有记录。|
|独立合成库，备份恢复|Pass|锁定 `pg_dump` 与 `pg_restore`，备份恢复到独立数据库，确认 engine UUID、revision 和配置一致。退出 0，PostgreSQL 正常关闭、释放端口。结果 SHA256 `8091087a93658c6ff7549f4d11737fb240c165e372971c1677fd8ef6bf1f61d3`。|
|真实桌面启动|Pass|AMD64 开发 EXE 11,732,992 bytes，SHA256 `17c4fc4c1ac0640d83595381bf173a1c404f7744d512389a3b46835fafdc7b10`。普通 Windows 用户下，桌面 PID 36520 版本化鉴权成功，Core 实际读取 PostgreSQL 配置并报告 READY。PostgreSQL PID 37656。 [工作台截图](desktop-postgres-ready.jpg)|
|真实桌面正常关闭与完整资源记录|Not Run|用户按 Esc 停止桌面操作。启动验证的等待进程到达上限并退出 2，当时两个已知项目 PID 仍可见。未将等待进程退出视为应用正常关闭，保留本机工作台供用户关闭。|
|T01/T02 全部正式门禁、10 次启停、30 分钟|Not Run|集成页面的配置读写、故障和恢复、诊断与配置 UX、资源归属和完整长期测量待验证。|

项目私有 PostgreSQL 部署使用已批准的 EDB 17.12-2 与 Psycopg pure 模式，数据库只监听回环，SCRAM 按管理角色和应用角色分离。Windows 当前用户 DPAPI 文件负责持久化秘密，明文初始化文件仅在受限 ACL 临时目录使用。运行时对 PG 组件、libpq/SSL 二进制与加载路径复核。恢复测试使用合成数据，未覆盖正式工作数据库。

## 复现与本机证据

```powershell
$py = '.\.venv-i1-core\Scripts\python.exe'
& $py -B scripts/i1_verify_postgres_schema.py 2
& $py -B scripts/i1_install_frontend.py desktop-postgres
& $py -B scripts/i1_build_desktop.py 6
```

隔离实例 01、02 已存在。若需重新执行，先复算累计 B4 实验预算并选未用编号。目标程序建于固定 `build/i1/desktop-dev/target/x86_64-pc-windows-msvc/debug`，配置和运行输出分别在该构建目录和 `logs/i1/core.jsonl`。独立验证原始证据在 `.cache/i1/b4-benchmark-schema-02`。截图 SHA256 `bf9cddd1c53d71140187f4cb806fd22021b052de851ba75ecc7e30c0ec8be838`。

保持 T01/T02 的原标准。直接离线构建及 Core 降级证据见 [上一报告](test_report_0001.md)。本轮公开仓库保存源码、文档、脱敏截图和可重现命令。 [GitHub](https://github.com/Qgugugaga/PRTS-Copilot)
