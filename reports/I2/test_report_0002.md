# REVIEW-I2-0002 · 新机交接、2 MiB 修复与 PRTS 数据包核查

2026-12-01，Asia/Shanghai。**I2 BLOCKED**。按负责人 2026-12-01 四项授权完成远程工作站盘点、2 MiB 文件传输边界统一修复及验证，并建成独立于源码的 PRTS CC BY-NC-SA 4.0 本地数据包（478 条目）。原机第 04 号 EXE、PostgreSQL 实库闭环及物理断网测试在当前远程工作站标记 Not Run，交由原游戏电脑执行。

## 授权与交接核对

|核对项|结果|
|---|---|
|指令与版本|AGENTS V1.3、需求 V0.6、五份基线修订 1.1。STATUS 与 NEXT_STEP 同为 REVIEW-I2-0002。审查基线 `302eff2550e45b2dc91c7906fe756e1d549a4ee2`，本轮起点 `d1fa2b66225911859d1ab4e915b84ebe72357bae`。|
|负责人新授权（2026-12-01）|1. 批准采用 PRTS CC BY-NC-SA 4.0 独立本地数据包方案，源码与数据分离，履行署名与改编义务；2. 当前电脑定位远程开发工作站，暂不装 Rust/PG/Node 24；3. 优先修复 2 MiB 传输边界并同步 GitHub；4. 继续 REVIEW-I2-0002，无法在本机执行的测试标 Not Run。详见 [CHANGES](../../docs/process/CHANGES.md)。|
|交接手册修复|修复路线图与 STATUS 中 3 处相对链接错误；明确 `inc-01-accepted` 为原机本地标签（公开追溯见 `0116697`）；在 `REMOTE_AGENT_RUNBOOK.md` 补明写权限核验口径与依赖锁路径。|

## 2 MiB 文件传输边界修复（Pass）

原缺陷：`Catalog` 与前端文件检查均以 `MAX_CATALOG_BYTES = 2 * 1024 * 1024`（2,097,152 B）为上限，而桌面封装 `{"action":"catalog_import","catalog":...}` 增加 38 字节，导致恰好 2 MiB 的合法目录被 Rust IPC 与 Core HTTP Gate（同样卡在 2,097,152 B）拒绝。

**统一方案（保留安全护栏，不无条件放宽）：**
- `MAX_CATALOG_BYTES` 保持 `2 * 1024 * 1024`（2,097,152 B），作为本地文件读取上限与 `Catalog.model_dump_json(exclude_defaults=True)` 存储上限。
- 新增有界封装余量 `MAX_STATION_ENVELOPE_BYTES = 64`，统一 `MAX_STATION_REQUEST_BYTES = 2,097,216` B 于：
  - [i2_models.py](../../services/core/i2_models.py)（`MAX_CATALOG_BYTES`、`MAX_STATION_ENVELOPE_BYTES`、`MAX_STATION_REQUEST_BYTES`）
  - [prts_core.py](../../services/core/prts_core.py)（`LocalRequestGate` 对 `POST /api/v1/data` 采用 `MAX_STATION_REQUEST_BYTES`）
  - [core.rs](../../apps/desktop/src-tauri/src/core.rs)（`MAX_STATION_REQUEST = MAX_CATALOG_BYTES + 64`）
  - [station.tsx](../../apps/desktop/src/station.tsx)（前端读取前检 `MAX_CATALOG_BYTES`、调用 IPC 前检 `TextEncoder` UTF-8 字节长 `<= MAX_STATION_REQUEST_BYTES`）
  - [test_data_station.py](../../tests/i2/test_data_station.py)（413 超限用例对齐 `MAX_STATION_REQUEST_BYTES + 1`）

## PRTS CC BY-NC-SA 4.0 独立本地数据包（已生成并验证）

依据 `prts.wiki/robots.txt`（允许 `/w/` 低速访问，禁止 `/images/` 与动态特殊页）礼貌读取 6 个规程·序列Ⅰ公开页面，由 [构造脚本](../../scripts/i2_build_prts_catalog.py) 生成独立于源码的本地数据包（不提交 Git，位于 `.gitignore` 覆盖路径）：

- 数据包：`data/i2/prts-s1-cc-20261201.json`（**83,128 B**，共 **478 条目**）
- 许可与署名说明：`data/i2/ATTRIBUTION_CC_BY_NC_SA.md`（CC BY-NC-SA 4.0 链接、页面 `oldid` 与编辑时间、非商业及相同方式共享声明、改编说明）

|核心对象|内置/公告样本|PRTS 独立包数量|已核范围与剩余缺口|
|---|---:|---:|---|
|干员|2|143|Ⅰ–Ⅵ 阶全量名称、职业、盟约及结构化特质标签；`official_id` 为空。|
|技能 / 模组|0 / 0|0 / 0|PRTS 规程专页未提供干员专属技能/模组表，保持 `0` 而不从非授权来源填充。|
|武器/装备|0|70|Ⅰ–Ⅵ 阶装备名称、等阶与售价索引，未复制游戏内风味文本。|
|策略|1|61|策略名称、发起者与初始生命值，22 项已关联至对应干员。|
|地图|0|10|战场 `#01`–`#06`、`#09`–`#12` 及适用模式索引。|
|敌人|1|194|领袖、特训分组与 `ENEMY LIST` 去重索引（含假想敌：鳍等）。|

另保留 [公告补充样本](notice_sample_0002.json)（温蒂、假想敌：鳍）作为纯官方公告引用对照。 [完整来源与修订表](sources.md)

## 本机环境盘点（远程开发工作站）

|对象|本机实测结论|
|---|---|
|系统/硬件|Windows 10 Pro 22H2 x64（19045.6466），PowerShell 7.6.10，Ryzen 7 9700X，RTX 5070 Ti，可见内存 31.10 GiB。|
|磁盘|D 盘可用约 849.85 GiB（远高于 20 GiB 护栏）；本机测试隔离包与 PRTS 缓存均在 `build/i2/`、`data/i2/`、`.cache/i1/`（Git 忽略）。|
|Git|Git 2.49.0.windows.1，GCM 2.6.1 登记账号 `Ver0nical`，全局配置 `Ver0nical <Li-yuanrunze@outlook.com>`。未见 `gh`。|
|工具链|CPython 3.14.0 AMD64 / `uv` 0.13.9 可用；Node 22.20.0（基线 24.14.0）；未安装 Rust/Cargo、PostgreSQL 17.12-2、前端 `node_modules` 或原机第 04 号 EXE。按负责人授权暂不安装。|

隔离依赖仅在 `build/i2/review-0002/packages` 按 [B2 哈希锁](../I1/B2-execution-lock.txt) 安装了运行 ASGI 与模型测试所需的纯 Python 轮子（`pydantic`、`sqlalchemy`、`fastapi`、`starlette`、`uvicorn`、`alembic`、`anyio` 等 18 个包），未修改系统 Python 或产品锁。

## 本轮测试结果

|用例/检查|状态|实际结果与口径|
|---|---|---|
|T03-S01 / S02 / T04-S01（合成与公告）|Pass|[test_catalog_limits.py](../../tests/i2/test_catalog_limits.py) **5/5 Pass**（0.366 s）：公告样本校验、143 干员/70 武器分页筛选与 24/25 关联边界、400/401 干员配置及 40 KiB 上限、PRTS 构造器及 `data/i2/prts-s1-cc-20261201.json` 478 条目全量搜索验证。|
|T03-S03 · 2 MiB 统一传输边界|Pass|同一测试中实测：含中文 UTF-8 与转义字符（`"`、`\`、`\n`、`\t`、`\x1f`）的精确 `2,097,152` B 目录通过 `Catalog` 校验，Node `JSON.stringify` 复算与 Python 封装完全一致为 `2,097,190` B（<= `2,097,216` B），真实 `prts_core.LocalRequestGate` ASGI 链路返回 **200**；`2,097,153` B 目录在模型层被拒返回 **422** (`invalid_request`)；`2,097,216` B 原生请求通过 413 门限，**`2,097,217` B 请求体被门控拒绝返回 413 (`request_too_large`)**；`core.rs` 与 `station.tsx` 常数核对一致。|
|I1 Python 单元测试（本机环境）|部分通过 (8/10)|`tests/i1` 跑通 8/10（`LicensePathsTest` 2/2、`DiagnosticLogTest` 2/2、`ShutdownOrderingTest` 3/3、`test_existing_database_without_credentials_is_not_initialized` 1/1）；`ProtectedCredentialsTest` 中 2 项失败仅因本机以内置 `Administrator` (`-500`) 运行，Windows SDDL 将其简写为 `LA` 而非完整 SID（代码无变更）。|
|Rust 编译 / `tsc` / PG 实库 T03–T04 / 物理断网 / 桌面视觉|Not Run|本远程工作站未安装 Rust、PostgreSQL 17.12-2、`node_modules` 及冻结 EXE，按负责人授权交由原游戏电脑执行。|
|T03-DATA|Blocked|PRTS 独立包已补齐 5 类 478 条真实规程·序列Ⅰ条目，但 `skill=0`、`module=0` 且 `official_id` 全为 `None`；是否按此范围通过或另行补充需负责人裁决。|

历史证据仅引用 [报告 0001](test_report_0001.md)（原机隔离 Tauri/Core/PG T03/T04 Pass、I1 Python 10/10、Core 回环 20 项、I0 Python 42/42）。

## 复现命令

```powershell
# 1. 重建独立的 PRTS CC BY-NC-SA 4.0 本地数据包（需已缓存 PRTS HTML 于 build/i2/prts_cache）
python -I -B -c "import sys;sys.path.insert(0,'build/i2/review-0002/packages');sys.argv=['i2_build_prts_catalog.py'];import runpy;runpy.run_path('scripts/i2_build_prts_catalog.py',run_name='__main__')"

# 2. 运行 I2 边界、ASGI 传输与数据包测试（5/5）
python -I -B -c "import sys,unittest;sys.path.insert(0,'build/i2/review-0002/packages');s=unittest.defaultTestLoader.discover('tests/i2',pattern='test_catalog_limits.py');sys.exit(not unittest.TextTestRunner(verbosity=2).run(s).wasSuccessful())"
```

在原游戏电脑取得本轮提交后，补跑 `tsc --noEmit`、`vite build`、`cargo build`、`tests/i2/test_data_station.py`、以 `--i2-validation` 导入 `data/i2/prts-s1-cc-20261201.json` 做桌面视觉复查与物理断网闭环。
