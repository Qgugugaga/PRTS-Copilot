# 项目状态

更新于 2026-12-01（Asia/Shanghai）。产品需求 V0.6，正式基线文档 1.1，执行规范 V1.3。

|增量|状态|验收或准入|
|---|---|---|
|I0 技术预研|ACCEPTED|[结项](../../reports/I0/CLOSEOUT.md) · 本地标签 inc-00-accepted|
|I1 基础工程框架|ACCEPTED|[负责人签收归档](../../reports/I1/CLOSEOUT.md) · inc-01-accepted 为原机本地标签|
|I2 基础数据站|BLOCKED|[报告 0003](../../reports/I2/test_report_0003.md) · 远程机完成 CR-I2-001 与 2 MiB/数据质量修复；待原机集成与 `skill`/`module` 裁决|
|I3 攻略与配置|NOT_STARTED|I2 签收后单独准入|
|I4 战略核心|NOT_STARTED|I3 签收后单独准入|
|I5 实时辅助|NOT_STARTED|I4 签收后单独准入|
|I6 完整模式与档案|NOT_STARTED|I5 签收后单独准入|
|I7 更新与发布|NOT_STARTED|I6 签收后单独准入|

## 当前交接

- **当前指令：REVIEW-I2-0003**，见 [NEXT_STEP](../../prompts/NEXT_STEP.md)。2026-12-01 负责人已批准 **CR-I2-001**（允许稳定项目 ID 方案，`official_id` 无可靠来源时保留 `Unknown`）。远程工作站已完成全部可本地执行任务：① 修复 PRTS 解析与 25 盟约交叉核对（0 差异）；② 实现 `CR-I2-001` 身份映射表及别名/碰撞测试（`tests/i2/test_catalog_limits.py` **6/6 Pass**）；③ 修复 `tests/i1` Win32 ACE/SID 断言（**10/10 Pass**）；④ 完成报告脱敏、快照标注及原游戏电脑交接清单。详见 [报告 0003](../../reports/I2/test_report_0003.md)。
- 本地数据包（不入 Git）位于 `data/i2/prts-s1-cc-20261201.json`（83,128 B，478 条目），脱敏 SHA256 清单与原机验收步骤见 [报告 0003](../../reports/I2/test_report_0003.md) · [数据来源](../../reports/I2/sources.md) · [变更记录](CHANGES.md#cr-i2-001-稳定项目-id-身份方案approved)。
- I2-0001 原机证据保留：隔离 Windows Tauri/Core/PostgreSQL 的 T03/T04 Pass，I1 Python 10/10、Core 回环 20 项、I0 Python 42/42。详见 [报告 0001](../../reports/I2/test_report_0001.md)。
- [I2 阶段计划](I2/PLAN.md) · [数据来源/权利记录](../../reports/I2/sources.md) · [变更记录](CHANGES.md#cr-i2-001-稳定项目-id-身份方案approved)。

## 远程 Agent 交接包

- [I2–I7 完整研发路线图](../PROJECT_ROADMAP.md)
- [远程电脑 Agent 操作手册](../REMOTE_AGENT_RUNBOOK.md)
- [新电脑 Codex 启动提示词](../../prompts/REMOTE_AGENT_BOOTSTRAP.md)
- [GitHub 交接流程](GITHUB_HANDOFF.md)

新电脑必须独立盘点磁盘、工具链和权限；原电脑的虚拟环境、数据库、凭据、模型缓存和游戏画面不随 GitHub 同步。远程电脑不是游戏电脑时，真实模拟器采集与游戏性能测试仍须回到目标游戏电脑执行。

## 遗留与待决

- **T03-DATA Blocked（仅余技能/模组覆盖及原机实库集成）**：`CR-I2-001` 已解除 `official_id` 阻塞；当前 5 类 478 条 PRTS S1 本地独立包已校验（143 干员、70 武器、61 策略、10 地图、194 敌人），但 PRTS 规程专页未列干员普通模式技能/模组（`skill=0`、`module=0`），待负责人决定补齐途径或提出最小 CR 豁免。
- **原游戏电脑待补项**：通过私下途径传入 `data/i2/`（核对 SHA256），完成 `tsc`、Vite、`cargo build`、隔离 PG `test_data_station.py`、普通用户 `tests/i1`、新 EXE 视觉导入与物理断网闭环。
- DEF-I1-STOP-LOG 已由 I2 当前实现修复并定向回归；历史记录保留。
- CR-I1-001 等效证据仅适用 I1。真实系统低内存 Not Run，I5 T09-PERF 强制执行安全实测。
- CR-I0-004 保留 I2 数据权利与正式映射、I5 生产识别/性能、I7 发行权利义务。 [变更追踪](I0/CR-I0-004_TRACE.md)

历史状态由 Git、审批记录和阶段报告追溯；本文件只表示当前状态。
