# I1 最终集成验证

2026-11-30（Asia/Shanghai）。交接 **REVIEW-I1-0003**，公开审查基线 `337902ef875a310f528ab0678090df84ecc6bcec`，远端指令提交 `c5f48854ecc69bee1a275aa5b02f08e97f475f43`。`prompts/NEXT_STEP.md` 的 Git blob 为 `a6918d3ea87e068cab9284b287dd373583764d38`。与上一公开发布相比，远端只更新了该指令文件。先核对本地干净工作区和旧文档 blob，再同步该文件。本轮未编辑指令。

## 授权与固定环境

- 负责人直接批准 B4 累计上限 640 MiB（671,088,640 字节）。报告 0003 的 509,974,230 字节采用原缓存口径，漏计既有正式 PostgreSQL 的 50,032,901 字节。两项合计约 534.06 MiB。首轮使用原口径估算 134 MiB。发现差异后，先全量复算并对稳定性批次补全量守护，再修正后续驱动。正式实例和原 01/02 实例不用于故障注入。
- 本机为 Windows 11 x64 25H2，26200.9974，i7-14650HX（24 个逻辑处理器）。实验对象仅为桌面候选及其专属进程组。
- 冻结验证源码 `2d6ee403d15f546398ad2ed0c929a90a79c0230e`。离线第 14 号构建的 AMD64 开发 EXE 实际为 11,903,488 字节，SHA256 `7aa92834d115a7a01d648acd1722e85415c5563981223980f6194cbe4358c6c8`。构建固定 Rust 1.95、单任务 MSVC 14.16 / SDK 17763、Tauri 2.12.7。本机 PostgreSQL EDB 17.12-2 / Psycopg pure；Core 协议 1，Alembic `0001_foundation`。
- Cargo 锁 SHA256 `3906b11adfcd513ddc3662c8a7738c857a7a5e979e2767c5374abfe22bde4cd2`，npm 锁 SHA256 `933461855fb6e1efa75dfcec564f2ad6fbaafc56c7931da665971cca0536182f`。未引入第三方依赖。第 12/13 号构建用于诊断和 P0 冒烟。第 14 号用于门禁，其后调整的测试驱动不改变运行时代码。
- 测试入口为开发版固定参数 `--i1-validation`，使用独立路径、原 Tauri 窗口关闭处理、同一 Core 协议和实际 PostgreSQL。窗口内程序自动测试使用与页面相同的宿主方法，页面目视和实际桌面操作结果单列。测试启动需系统可用内存至少 1.5 GiB；外部驱动低于 1 GiB 时请求正常关闭，保留现有 Core 内存降级。容量和内存保护均独立执行。

## 正常关闭与写入排空

|测试|结果|实测证据|
|---|---|---|
|P0-关闭冒烟|Pass|第 13 号 EXE（SHA256 `1bcd2dee17d8009c0797b9ec3ec8449744b2d8121bb465f1b4a43da177b8feff`）约 5.53 秒进入 READY。写设置并读回，旧 revision 被拒绝。正常关闭确认，两个监听端口及已识别自有进程释放。WebView2 stderr 出现 `Failed to unregister class`（1412），本次退出仍已确认。|
|P0-在途事务|Pass|第 14 号 EXE。合成锁持有方锁定隔离的真实 PostgreSQL 设置表，`pg_stat_activity` 确认应用角色 `UPDATE` 等锁。软件进入 `STOPPING` 后拒绝新写。解除锁后旧事务提交，记录 `writes_disabled → settings_saved → transactions_drained → postgres_stopped → core_stopped`。确认正常关闭且无监听和进程残留，退出 0。|
|10 次连续正常启动与关闭|Pass|同一第 14 号 EXE 全部 10 次 READY、设置提交及旧 revision 拒绝、诊断、关闭确认及自有监听/进程释放。每轮读到上一轮已保存的 revision，持久值由 2 到 12。启动后到完成首轮检查约 2.50–3.64 秒。|

## 连续运行与资源

同一第 14 号 EXE 连续 READY **1,800.172 秒**，进程端到端 1,803.991 秒，退出 0。启动时读取 revision 12、实际保存 13、拒绝旧 revision。之后每约 30 秒通过正常宿主方法读取同一配置并请求诊断。最终 `STOPPING → I1_CLOSE CONFIRMED`，两个 IPv4 回环监听释放，已观察到的自有进程均退出。期间完成五页检查及一次最大化/还原。

|指标|实测|
|---|---|
|总进程样本 / READY 后样本|819 / 816。间隔 P50 2.171 秒、P95 2.324 秒、最大 2.545 秒。|
|READY 后自有组私有内存 P50 / P95|424,708,096 / 435,892,224 字节（约 405.0 / 415.7 MiB）。|
|自有组全程采样峰值|437,411,840 字节（约 417.1 MiB），低于 1 GiB。|
|按角色的独立采样峰值|桌面 7,847,936；WebView2 306,335,744；Core 103,534,592；PostgreSQL 23,461,888；归属明确的控制台辅助进程 2,510,848 字节。不同角色峰值时间可不同。单次最多 18 个进程，已归属样本均读到私有字节。|
|自有组 CPU|同 PID、同创建时刻、相邻样本 CPU 时间差折算成单个逻辑处理器的百分比。N=818，P50 8.09%，P95 17.43%，最大 39.60%。采样间内生灭的进程无法计入该 CPU 差分。|
|物理可用内存下界|15,987,646,464 字节，约 14.89 GiB。未触发内存或磁盘保护。|
|PostgreSQL 连接和日志|READY 后约第 4 至 23 分钟，每分钟 1 个只读样本，共 20 个。当时除采样器外的连接、活动连接和在途事务均为 0。该采样窗口内 Core 日志为 10,962 字节，最终关闭正常追加事件。低频采样无法覆盖每次短事务。|

私有内存按宿主与已确认专属子进程汇总，排除未确认归属的系统进程。结果是采样峰值，间隔内瞬时尖峰未测。稳定批次成本含短暂页面操作和少量本机探针。合成低内存信号及日志轮转另列。原始进程样本 SHA256 `07ca75db73e87e09303213b04531cc0876bba845f57c80ea6c2e2e436f2e1cd7`。

## 页面与安全子证据

- 在真实 Tauri/WebView2 窗口逐页核对首页、设置、运行状态、诊断、关于与第三方许可入口。看到 READY、设置 revision、`0001_foundation`、版本 `0.1.0` 及第三方版本信息。运行状态页从 1102×750 最大化至 1920×1032 后仍可用，测试未切换 DPI。截图保存在本地构建证据目录，公开只引用 SHA256。
- 直接向冻结 EXE 所属的实际 Core 回环监听发出 4 项负例。缺失或无效凭据均返回 401；非法 Host 或 Origin 均返回 403；响应 `no-store` 并未回显探针输入。宿主实际设置及诊断调用通过。报告 0003 的令牌轮换、过时 token、正文分块等 20 项为独立 Core 证据。
- 合成继承 ACL 文件已用当前用户保护 DACL 收紧，确认密文字节保持一致。DPAPI 新文件测试验证拒绝损坏、文件缺失保护。DPAPI 当前用户保护仍允许同一 Windows 用户进程使用其凭据。存量正式 ACL 处置结论见下文。

### 本机截图索引

截图保存在 `build/i1/desktop-dev/validation-ui-0004/`。

|文件|SHA256|
|---|---|
|`overview.jpg`|`a3dff66fefd86ca605304e993a02a91ad797efbb74e678a180bf55f192bd0b8f`|
|`settings.jpg`|`f93d818ba0c29cbb3fd0822ff6a8a96ffdb8c437f8a2bde823de122b6868f016`|
|`diagnostics.jpg`|`9c35087e042356341613fa8d670f1c42dbebae3116d7a4738cd286f63715f3dd`|
|`status-max.jpg`|`1dc99c6324b8cb87e5232bda67f8a237412482455d51acc7d390ac4ae9314346`|
|`pg-degraded.jpg`|`7924b2f0ff7f961260bab4ee2c07bd080ec26af55fe90b29f2eac50878f4024e`|
|`pg-recovered-settings.jpg`|`e7880782fee60c890230ffbeb54a17dca4e6c1904c1433453156bbaa31e35e28`|
|`pg-write-disabled.jpg`|`d97d3bb50f022ee4a7078fa66fe590fa39ebbe14c467e6084710a4486e6a697d`|
|`gui-saved.jpg`|`143cc76c0c0b907b0c3eff3877fd66c3c51a010d43a1c7b9182950c2b11f1295`|

## 配置持久化、备份与故障

|批次|结果|实测范围|
|---|---|---|
|`p1-restore`|Pass|批准的 `pg_dump` 和 `pg_restore --exit-on-error --single-transaction` 各退出 0。写入同一隔离服务器的另一数据库 `prts_validation_restore`，在隔离目标核对 engine、应用版本、配置 revision 14、Schema `0001_foundation` 和源库保持一致。应用角色无法创建测试表。备份 SHA256 `d683fa84a37337737a22065af8165cbc6e74b2779e3762f604ff05407980e3c8`。原始备份留在本机。|
|`p1-duplicate`|Pass|第二个进程正常退出 0，首实例保持在相同的两个监听及 PostgreSQL 身份。未观察到第二次启动活动。首实例随后正常关闭。|
|`p1-recovery`|Fail|`pg_ctl` 已确认停库，实际宿主记录 PostgreSQL 不可用、恢复、正常停库。原测试探针未完成新 PID 的就绪确认，整体退出 1。原始证据保留。|
|`p1-core-crash`|Pass|按进程路径、监听、父子级与创建时间确认归属，只向隔离 Core 注入退出 29。宿主记录 `unexpected_exit`，实际更换 Core 和 PostgreSQL。后续认证读取、诊断和关闭通过，无观察到的端口或进程遗留。|
|`p1-recovery-retest`|Pass|更新测试探针，按 PID 和创建时刻等待原进程退出，并接受 PostgreSQL `postmaster.pid` 就绪字段填充空白。按同一冻结候选复测。`pg_ctl` 退出 0，停止确认约 148 ms，新 PID 就绪在停库后约 20.30 秒；客户端设置及诊断在随后探针通过。故障时真实窗口显示降级和“数据库未就绪，暂不可保存”。未切换 SQLite。|
|`p1-gui-settings` / `p1-gui-restart`|Pass|在隔离窗口勾选并保存默认布局，页面显示 revision 18 更新为 19。点击原生关闭，完成停写、排空、停库、退出 0。独立重启读取 GUI 写入的 revision 19，再测写入和旧版本拒绝，退出 0。|

本轮未注入套接字冲突、错误握手、正式数据库破坏、Core 无响应或确认丢失。PostgreSQL 恢复验证覆盖了逻辑备份，完整实例丢失、异目录物理恢复和覆盖有效数据保留为独立门禁。WebView2 退出偶见 1412 警告，本轮相应可归属进程全部正常释放。

## 回归及资源账

|用例|结果|本机日志 SHA256|
|---|---|---|
|I1 专项 9/9，退出 0|Pass|`b1161e03e5f565280a6be89eb451063e41009ac713980e5d264952f4a26dfa59`|
|独立 Core 20 项，退出 0|Pass|`8f53a056519f55b5476c43c33f2d301729f492563db8e52eead67fb1b6234bf6`|
|I0 离线 42/42，退出 0|Pass|`733bd02421297d907467423ae78d17a402a401a8cbec011349249b60ee0bc841`|

I1 专项包含模拟内存信号的启动延后、拒写、15 秒恢复与一次配置恢复，以及使用实际滚动处理器和合成记录运行 5 MiB 边界和三份历史日志。真实稳定性批次没有触发内存压力，未将模拟信号计入实机压力测试。独立 Core 轮换和分块为子证据。

结项盘点的完整 B4 用量为 639,831,529 字节（约 610.2 MiB），640 MiB 内余额约 29.8 MiB。包含新/旧实验及既有正式数据库文件。30 分钟末的独立全量容量观察记录为 614,422,079 字节，SHA256 `2eaf1051f4756a51c1e42ffbdab5ed566fc106fc12d04a27ff46962317091062`。测试记录保留在新隔离目录，恢复目标和数据库文件保留。

## 独立清洁构建

第 15 号在独立空 Cargo 目标目录执行同一源码提交和锁定的 `cargo build --locked --offline --target x86_64-pc-windows-msvc --features custom-protocol`。与第 14 号配置比对，12/12 个构建输入 SHA256 相同。构建退出 0，耗时 180.464 秒，构建 Job 提交量采样峰值 2,300,600,320 字节，最终构建累计 2,625,614,470 字节，低于单独批准的 4 GiB。新 EXE AMD64，大小 11,903,488，SHA256 `610e8166c64a1723f3a87d1e3e9b47752569a3ab7be9a6147d8f0deb488af313`。与第 14 号的二进制 SHA 不同，逐字节复现未成立。第 15 号单次真实冒烟通过，完成 READY、设置读写和正常关闭。10 次启停及 30 分钟判定仍基于第 14 号。

## 存量凭据迁移边界

正式 PostgreSQL 已停机。本次只读复核路径、重解析点、DACL 保护位及 ACE 数量。正式凭据有 4 项继承访问控制，所在目录有 8 项，二者均未启用 DACL 继承保护。没有解密正式凭据。合成文件已验证当前用户 DACL 和密文字节不变。正式 ACL 收紧仍待明确批准，操作与验证范围见 [审批记录](../../docs/process/CHANGES.md#review-i1-0003-容量裁决)。若批准，停机核对祖先路径及临时目录，记录原 ACL，收紧目录和文件 DACL，再对比密文、数据库字节及实际 ACE。DACL 风险边界包括同一用户进程和项目父目录权限。

## 复现与证据位置

下列为仓库根 PowerShell 命令。运行验证应先核对已批准容量、正式实例停机、实际冻结哈希和证据标签。重复执行用新标签；隔离恢复目标已经存在时脚本拒绝覆盖。第 13 号只用于 P0 首次冒烟，第 14 号冻结产物用于之后的实测。

```powershell
$py = '.\.venv-i1-core\Scripts\python.exe'
$sha = '7aa92834d115a7a01d648acd1722e85415c5563981223980f6194cbe4358c6c8'
git hash-object prompts/NEXT_STEP.md
& $py -B scripts/i1_build_desktop.py 14
& $py -B scripts/i1_validate_desktop.py p0-pending pending $sha
& $py -B scripts/i1_validate_desktop.py g-ten-01 ten $sha
& $py -B scripts/i1_validate_desktop.py g-stable-01 stable $sha
& $py -B scripts/i1_validate_desktop.py p1-restore restore $sha
& $py -B scripts/i1_validate_desktop.py p1-duplicate duplicate $sha
& $py -B scripts/i1_validate_desktop.py p1-recovery-retest recovery $sha
& $py -B scripts/i1_validate_desktop.py p1-core-crash core-crash $sha
# 手工测试用冻结 EXE 启动 --i1-validation，保存设置、正常关闭
& $py -B scripts/i1_validate_desktop.py p1-gui-restart smoke $sha
& $py -B scripts/i1_validation_metrics.py g-stable-01
& $py -B scripts/i1_validation_metrics.py g-ten-01
& $py -B -m unittest discover -s tests/i1 -v
& $py -B scripts/i1_verify_core_process.py
& '.\.venv-i0-ocr\Scripts\python.exe' -B -m unittest discover -s tests/i0 -v
& $py -B scripts/i1_build_desktop.py 15 --clean-target
& $py -B scripts/i1_validate_desktop.py p1-clean-build-smoke smoke 610e8166c64a1723f3a87d1e3e9b47752569a3ab7be9a6147d8f0deb488af313 --clean-output
```

`i1_validation_metrics.py` 只复算已保存的数据。稳定批次进入 READY 后，从另一控制台运行 `scripts/i1_verify_running_surface.py` 与 `scripts/i1_sample_validation_db.py <经核对的隔离宿主 PID> 20`。采样器只读取该隔离实例且排除自身 PostgreSQL 连接。原始 JSONL、标准输出和退出详情只留 `.cache/i1/b4-benchmark-final-01/`。构建配置、版本指纹、大小和退出记录留 `build/i1/desktop-dev/cargo-debug-14-*` 与 `cargo-debug-14.json`。

候选运行前核查 `git diff 2d6ee403d15f546398ad2ed0c929a90a79c0230e -- apps/desktop services/core`。回滚候选源码基点为报告 0003 的 `48a7587f670c5e5ef0b29536881b46b90aa83c6a`。回滚使用单独构建产物和隔离验证；正式卷恢复有独立授权和备份验证门禁。

## 门禁结论

I1 继续 **BLOCKED**。真实连续启停、长时运行、GUI 设置保存、隔离故障恢复和逻辑备份取得证据。完整门禁仍需受控断网与多 DPI、异常启动与无响应、宿主安全负例、集成存储保护及异目录恢复、实机资源压力及存量正式 ACL 决定。本轮交付供 ChatGPT 复核，正式签收和 I2 授权分别保留给负责人。 [正式矩阵](../../docs/process/I1/GATE_REVIEW.md) · [脱敏证据索引](evidence_0004.json)
