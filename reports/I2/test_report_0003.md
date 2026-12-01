# REVIEW-I2-0003 · 远程数据质量、CR-I2-001 落地与原机验收交接

2026-12-01，Asia/Shanghai。**I2 BLOCKED（远程工作站任务已完成，待原游戏电脑集成及 `skill`/`module` 范围裁决）**。审查基线 `20afbe809012c13be569b14acd4a66c2f194f87e`。

## 1. 本轮缺陷修复与质量改进

1. **解析准确性修复（[i2_build_prts_catalog.py](../../scripts/i2_build_prts_catalog.py)）**：
   - 干员表改为强制解析表头罗马数字等阶（`Ⅰ`–`Ⅵ`），不再依赖表格顺序；
   - 战场页面改按实际 `<h2` 节边界切片（替代原固定 1200 字符），确认 `#07`/`#08` 为 PRTS 页面本身未列；
   - 新增 `verify_bonds_consistency`，交叉比对 [盟约报告](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E7%9B%9F%E7%BA%A6%E6%8A%A5%E5%91%8A)（`oldid-455673`）与干员表全部 25 条盟约成员，**0 差异**；
   - 移除署名文件中的变动时间戳，确保重复构建逐字节一致。
2. **CR-I2-001 稳定身份映射（已获负责人 2026-12-01 批准）**：
   - 在构造器中实现 `IdentityRegistry`（`namespace: prts-copilot`），保留首批 478 条 `prts-*` 主键不无故重编号，支持别名保持同一 `project_id`、按 `variant` 隔离同名不同赛季变体、旧键映射与哈希碰撞消歧，官方 `official_id` 在无可靠来源时保持 `Unknown` (`None`)；
   - 已登记于 [CHANGES](../../docs/process/CHANGES.md#cr-i2-001-稳定项目-id-身份方案approved) 与 [STR](../../docs/04_PRTS-STR_测试规格及报告.md)。
3. **DPAPI / ACL 测试断言修复（[test_final_safety.py](../../tests/i1/test_final_safety.py)）**：
   - 核实 `windows_secret.owner_only()` 实际设置的 Win32 安全描述符确为 `SE_DACL_PROTECTED=True`（`0x9404`）、单一 `ACCESS_ALLOWED_ACE`（掩码 `0x001f01ff`）、精确当前用户 SID（`-500`）；仅因内置 `Administrator` 在 SDDL 字符串中被简写为 `LA` 导致原字符串断言失败；
   - 保留原 [报告 0002](test_report_0002.md) 中 8/10 的历史失败记录；新增 `credential_aces()` 直接校验 Win32 `SE_DACL_PROTECTED` 控制位、ACE 掩码与 SID，`tests/i1` 现于本机 **10/10 Pass**（普通用户权限下仍需在原游戏电脑回归确认）。
4. **文档脱敏与历史快照标注**：
   - 删去 [报告 0002](test_report_0002.md) 中的非必要个人邮箱，只保留账号及 `noreply` 状态说明；
   - 在 [ROADMAP](../../docs/PROJECT_ROADMAP.md)、[RUNBOOK](../../docs/REMOTE_AGENT_RUNBOOK.md) 与 [BOOTSTRAP](../../prompts/REMOTE_AGENT_BOOTSTRAP.md) 将早期“CC 数据路线未批准”状态明确标为编制时历史快照并指向 `STATUS` / `CHANGES`。

## 2. 数据覆盖与 I3/I4 缺口汇总

- 核对 [主页面](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B) `oldid-455992` 与 `卫戍协议/帮助`：卫戍协议按干员等阶标准化等级/技能/模组等级（初始 Rank 4 无模组，精锐 Rank 7 / Stg.1，Ⅵ 阶 Stg.3），并有模式特有自动施放/召唤规则与「自持有加成」；但 `PRTS盟约记录` 专页未列出 143 名干员各自可选技能与模组名称，故本包保持 `skill=0`、`module=0`（不搬运普通模式整表或未授权社区 JSON）。
- 完整缺口及后续 I3/I4 所需盟约、装备、策略规则来源边界见 [sources.md](sources.md)。

## 3. 脱敏本地数据包清单（不随源码入库）

以下产物生成并保留于本机 `.gitignore` 目录 `data/i2/`，供负责人通过私下受控方式传至原游戏电脑（或由原游戏电脑使用相同 PRTS 页面修订合规重建）：

|文件名|大小 (B)|SHA256|说明|
|---|---:|---|---|
|`data/i2/prts-s1-cc-20261201.json`|83,128|`6335c99cabed8bacbdbdf4927349f03fec7a80b80d24774479e6394d1d2ef693`|`curated` 目录包，478 条目（`operator=143`、`weapon=70`、`strategy=61`、`map=10`、`enemy=194`、`skill=0`、`module=0`），`official_id` 全为 `None`|
|`data/i2/ATTRIBUTION_CC_BY_NC_SA.md`|2,215|`3595b55acc8a3a3a1c23cceb76dde2636adfbb48048c3c3c11584d0a6e3a34b4`|CC BY-NC-SA 4.0 署名、改编说明与 6 个来源页面 `oldid` 清单|
|`data/i2/identity_map.json`|194,651|`a922683fe0edc22118091b28b7ff5de40e369e7aa2204b225cee23bb1ffa9e8a`|`CR-I2-001` 稳定项目 ID 注册表（`namespace: prts-copilot`，478 条目）|

## 4. 本轮实际测试结果（区分合成、真实包与 Not Run）

|测试集 / 用例|类型|状态|实际结果与依据|
|---|---|---|---|
|`tests/i2/test_catalog_limits.py::test_catalog_transport_boundary`|合成 + ASGI + Node|**Pass**|精确 `2,097,152` B 目录（含中文 UTF-8、`"`、`\`、`\n`、`\t`、`\x1f`）与显式默认值目录均通过 `Catalog` 校验，Node `JSON.stringify` 复算一致（`2,097,190` B），通过 `prts_core.LocalRequestGate` ASGI 返回 `200`；`2,097,153` B 目录被模型拒绝（`422`）；`2,097,216` B 原生体通过 413 门限，`2,097,217` B 被门控拒绝返回 `413`。|
|`tests/i2/test_catalog_limits.py::test_prts_builder_and_identity_registry`|合成单元测试|**Pass**|验证显式等阶与 `<h2` 节解析、重复构建字节与 SHA256 一致、别名保留同 `project_id` 与跨版本 `Profile` 连续性、同名不同 `variant` 隔离、强制哈希碰撞消歧。|
|`tests/i2/test_catalog_limits.py::test_notice_sample` / `test_representative_catalog` / `test_profile_limits`|合成单元测试|**Pass**|公告样本、143 干员/70 武器分页筛选、24/25 关联边界、400/401 配置及 40 KiB 上限通过。|
|`tests/i2/test_catalog_limits.py::test_real_prts_local_package_and_asgi_import`|真实本地包（独立用例）|**Pass**|验证 `data/i2/prts-s1-cc-20261201.json` 全部 478 条目、CC BY-NC-SA 4.0 来源字段及通过 `prts_core.LocalRequestGate` ASGI 导入返回 `200`（无真实包时显式 `skip`，不静默当作通过）。|
|`tests/i1`（`test_license_paths.py` + `test_final_safety.py`）|本机 Python 单元测试|**10/10 Pass**（19.381 s）|修复 `LA` SDDL 断言后在本机通过；普通用户与真实 PostgreSQL/桌面路径回归交由原游戏电脑验证。|
|Rust/Cargo 构建、`tsc`、Vite 构建、`tests/i2/test_data_station.py`、新 EXE 视觉与物理断网|原游戏电脑集成|**Not Run**|远程开发工作站未安装 Rust、PostgreSQL 17.12-2 与 `node_modules`。|
|`T03-DATA`|门禁|**Blocked**|`CR-I2-001` 正式 ID 阻塞已解除；但 `skill=0`、`module=0` 仍待负责人裁决是否补充或提交最小范围 CR。|

## 5. 原游戏电脑集成验收交接清单

在原游戏电脑（先确认无并行写入并快进同步 `main`）：

1. **传输并校验本地包**：通过负责人认可的私下途径将 `data/i2/prts-s1-cc-20261201.json`、`ATTRIBUTION_CC_BY_NC_SA.md`、`identity_map.json` 放至原机 `D:\PRTS-Copilot\data\i2\`（按上表核对 SHA256）。
2. **源码同步与构建**：
   ```powershell
   git fetch origin
   git pull --ff-only origin main
   Push-Location apps/desktop
   & 'C:\Program Files\nodejs\node.exe' node_modules/typescript/bin/tsc --noEmit
   & 'C:\Program Files\nodejs\node.exe' node_modules/vite/bin/vite.js build
   Pop-Location
   # 按 I2 固定 Cargo/MSVC 离线环境在 apps/desktop/src-tauri 构建新 debug EXE 并记录 SHA256
   cargo build --locked --offline --target x86_64-pc-windows-msvc --features custom-protocol
   ```
3. **隔离 PostgreSQL 与回归验证**：
   ```powershell
   & .\.venv-i1-core\Scripts\python.exe -B -m unittest discover -s tests/i2 -v
   & .\.venv-i1-core\Scripts\python.exe -B -m unittest discover -s tests/i1 -v
   ```
4. **新 EXE 视觉与物理断网闭环**：使用新构建 EXE 以 `--i2-validation` 启动，导入 `data/i2/prts-s1-cc-20261201.json` 验证 478 条目图鉴搜索/筛选/详情/2 MiB 边界与个人配置持久化；在负责人安排下补一次物理断网冷启动与正常关闭，记录新 EXE SHA256 与报告 `0004`。
5. **待负责人裁决**：决定 `skill=0`、`module=0` 是由合规途径补齐 143 名干员基础技能/模组名称，还是在 I2 通过最小 CR 豁免并移交 I3 补齐。
