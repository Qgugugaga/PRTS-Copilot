# I2 测试报告 0006 · 结项准备与远程工具链准入

2026-12-02（Asia/Shanghai）。执行 REVIEW-I2-0005。审查基线 `fd3162608dd657a48ca3bf75f04222900f0dd34f`，核对 GitHub main 交接提交 `1e2f8b196d842390f447edbfb573923bcae5b7a3`，仅更新 NEXT_STEP，文件 Git blob `73435d4eac697a531faceb3e4c0cb497f1c3c5af`。Git 传输连接被重置，改用公开 API 与 GitHub 连接器核验、同步原文，保护本地既有历史。

## 阶段 0

- [CR-I2-002](../../docs/process/I2/CR-I2-002.md) 修订待裁决。建议将 139 名普通基础档案交 I3 前半段，143 名规程逐项适用性和真实正例交 I3-C。FR-02/03、I2 合法选项能力及 Unknown 校验、权利和其它核心覆盖继续适用。未收到此次门禁变更批准，未生效。
- 构造器支持七类键。新增技能/模组键依赖所属干员与稳定选项标识，与 0005 已发键兼容。档案到所属干员的关联可供图鉴查询；配置方向仅由显式、独立来源证明的同赛季选项生成。输出新版本及逐项来源、身份映射和许可署名，已有快照内容不同时拒绝覆盖。
- 旧包索引核对为干员 143、装备 70、策略 61、战场 10、敌人 194。显式跨对象链接含原 22 项策略与干员的关联。新包新增 17 条档案关系。原快照缺 #07/#08 条目，仅能确认缺项，未确证赛季归属。现有索引未证明其它核心对象和所需关联完整性，未取得的图库和素材权利不计入验收。采用既有缺图策略及本地非商业许可边界。

|验证|状态|结果|
|---|---|---|
|T03 构造器定向合成回归|Pass|现有身份回归与新增七类测试 2/2。覆盖同名跨干员、改名重建、无来源/错归属、重复槽位和快照保护。|
|T03 本机真实资料包重建|Pass|两份独立输出都退出 0，三份文件逐字节一致。保留原 478 条索引、两份旧快照及 495 个既有键，保留 17 条档案归属和来源。两类真实可选均为 0。|
|T04 受影响的构造关系|Pass|以合成来源验证可选模组允许合法配置，错归属模组及仅作档案的技能拒绝写入。真实选配正例仍 Not Run。|
|T03-DATA|Blocked|待 CR 裁决，核心覆盖与权利未取齐。|
|1B 目标机部署及桌面/Core/PG 联调|Blocked|已获负责人授权，当前会话接入原游戏电脑。远程目标机没有可用连接资料或会话，未在其上部署、构建或联调。|

首轮合成测试暴露无 URL 的本机来源无法生成署名表，改用本机来源标记后通过。补充配置断言时先修正了合成配置缺少必填预设表的问题，最终 2/2。运行时、锁文件和正式数据未改。沿用报告 0004/0005 的第 05 号 EXE、隔离数据库和已通过的原机验收证据。

## 复现与本地证据

在根目录用既有 Python 3.14.0 环境执行。真实输入来自 0005 本地档案与身份映射，拣取其中的来源、选项代号和归属，输入清单留在本机。

```powershell
$env:PYTHONPATH = (Resolve-Path tests/i2).Path
& .\.venv-i1-core\Scripts\python.exe -B -m unittest -v test_catalog_limits.CatalogLimits.test_prts_builder_and_identity_registry test_catalog_limits.CatalogLimits.test_prts_loadouts_keep_archive_and_selectable_links_separate
& .\.venv-i1-core\Scripts\python.exe -B scripts/i2_build_prts_catalog.py --base-package data/i2/prts-s1-cc-20261201.json --identity-map data/i2/identity_map.json --loadouts build/i2/review-0005/loadout-facts.json --out build/i2/review-0005/gen-a --version prts-s1-cc-20261201-loadout02
```

真实构造命令将 `--out` 换成 `build/i2/review-0005/gen-b` 可独立重建。正式留存副本在本地 `data/i2/prts-s1-cc-20261201-loadout02/`，沿用 0005 的覆盖记录。独立版本未导入正式库。

|文件|字节|SHA256|
|---|---:|---|
|`prts-s1-cc-20261201-loadout02.json`|88,434|`6ca6b2d7eee51bbced9d4ba1232e399a30f9d48b594e3f609d12c3d8cd32f4fd`|
|`identity_map.json`|196,046|`4217fc4b496a9b2da699f4a4a2fdeb5110e1c65af3938158d8405e2f54a45b6c`|
|`ATTRIBUTION_CC_BY_NC_SA.md`|2,555|`8de77f2eaf902284a0583cc71e580f7ea55d458a1846f0f3b3089e02e05d6d99`|

## 1B 最小剩余动作

原机只读确认 Node 24.14.0、Rust/Cargo 1.95.0、PostgreSQL 17.12（已有 EDB 17.12-2 路径）、Python 3.14.0、MSVC 14.16、Windows SDK 10.0.17763.0 与 WebView2 158。原机 D 盘约 350 GiB 可用，实测 Rust 570 MiB、PG 81 MiB、Python 环境 37 MiB、Node 依赖 85 MiB、Cargo 缓存 338 MiB、构建目标 1,231 MiB、隔离库与应用缓存 77 MiB。目标机预算先按工具/下载/依赖 3 GiB、构建 4 GiB、数据库/测试 0.5 GiB 匡算，实际按原 8 GiB 与 20 GiB 余量护栏验算。原机数据及缓存仅作估算依据。

官方公告显示旧 Node/Cargo 锁之后已有安全修复，建议单独更新 1B 新部署候选，Node 采用已明确发布的 24.23.0，Cargo 至少包含 Rust 1.96.1 的修复并在目标机确认受支持的精确版本与兼容性；继续沿用 PostgreSQL 17.12-2 与既有 Python 锁。本轮未变更原机锁、未采用安全例外。 [Node 安全公告](https://nodejs.org/en/blog/vulnerability/november-2026-security-releases/) · [Node 24.23.0](https://nodejs.org/en/blog/release/v24.23.0) · [Rust 1.96.1](https://blog.rust-lang.org/2026/06/30/Rust-1.96.1/) · [PostgreSQL 17.12](https://www.postgresql.org/docs/17/release-17-12.html)

切换到远程宿主后，核对实际工具和空间，确认替代版本后使用官方校验值及固定依赖。复用现有构建入口的 `--locked --offline` 流程，隔离桌面启动后完成最小查询、正常关闭和受影响回归。仅缺必需系统组件时集中报告。I2 **BLOCKED**，I3 **NOT_STARTED**。
