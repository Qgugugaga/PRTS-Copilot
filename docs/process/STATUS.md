# 项目状态

更新于 2026-12-01（Asia/Shanghai）。产品需求 V0.6，正式基线文档 1.1，执行规范 V1.3。

|增量|状态|验收或准入|
|---|---|---|
|I0 技术预研|ACCEPTED|[结项](../../reports/I0/CLOSEOUT.md) · 本地标签 inc-00-accepted|
|I1 基础工程框架|ACCEPTED|[负责人签收归档](../../reports/I1/CLOSEOUT.md) · inc-01-accepted 为原机本地标签|
|I2 基础数据站|BLOCKED|[报告 0002](../../reports/I2/test_report_0002.md) · 新机核查及实机待办；[报告 0001](../../reports/I2/test_report_0001.md) 保留原机 T03/T04 证据|
|I3 攻略与配置|NOT_STARTED|I2 签收后单独准入|
|I4 战略核心|NOT_STARTED|I3 签收后单独准入|
|I5 实时辅助|NOT_STARTED|I4 签收后单独准入|
|I6 完整模式与档案|NOT_STARTED|I5 签收后单独准入|
|I7 更新与发布|NOT_STARTED|I6 签收后单独准入|

## 当前交接

- **当前指令：REVIEW-I2-0002**，见 [NEXT_STEP](../../prompts/NEXT_STEP.md)。审查基线 `302eff2`，起始远端 `d1fa2b6`。2026-12-01 已按负责人新授权完成：① 统一 2 MiB 文件/JSON/HTTP 传输边界（`2 MiB + 64 B` 封装上限）并经中文/转义/ASGI/Node 测试 **5/5 Pass**；② 建成源码分离的 PRTS CC BY-NC-SA 4.0 本地数据包（478 条目，置于本地 `data/i2/`）；③ 完成远程工作站盘点。详见 [报告 0002](../../reports/I2/test_report_0002.md)。
- I2-0001 原机证据保留：隔离 Windows Tauri/Core/PostgreSQL 的 T03/T04 Pass，I1 Python 10/10、Core 回环 20 项、I0 Python 42/42。详见 [报告 0001](../../reports/I2/test_report_0001.md)。
- [I2 阶段计划](I2/PLAN.md) · [数据来源/权利记录](../../reports/I2/sources.md) · [变更记录](CHANGES.md#review-i2-0002-远程工作站与数据授权)。

## 远程 Agent 交接包

- [I2–I7 完整研发路线图](../PROJECT_ROADMAP.md)
- [远程电脑 Agent 操作手册](../REMOTE_AGENT_RUNBOOK.md)
- [新电脑 Codex 启动提示词](../../prompts/REMOTE_AGENT_BOOTSTRAP.md)
- [GitHub 交接流程](GITHUB_HANDOFF.md)

新电脑必须独立盘点磁盘、工具链和权限；原电脑的虚拟环境、数据库、凭据、模型缓存和游戏画面不随 GitHub 同步。远程电脑不是游戏电脑时，真实模拟器采集与游戏性能测试仍须回到目标游戏电脑执行。

## 遗留与待决

- **T03-DATA Blocked（范围待确认）**：已按批准的 PRTS CC BY-NC-SA 4.0 方案生成 5 类 478 条规程·序列Ⅰ本地独立数据包（143 干员、70 武器、61 策略、10 地图、194 敌人）；但 PRTS 规程专页未列干员技能/模组（`skill=0`、`module=0`）且 `official_id` 为空。是否以此范围通过或另提 CR 裁决待负责人确认。
- **原游戏电脑待补项**：本远程工作站未装 Rust/PG/Node 24，Rust/Cargo 构建、PostgreSQL 实库 `test_data_station.py`、最终 EXE 视觉导入与物理断网测试标 Not Run，交回原游戏电脑补验。
- DEF-I1-STOP-LOG 已由 I2 当前实现修复并定向回归；历史记录保留。
- CR-I1-001 等效证据仅适用 I1。真实系统低内存 Not Run，I5 T09-PERF 强制执行安全实测。
- CR-I0-004 保留 I2 数据权利与正式映射、I5 生产识别/性能、I7 发行权利义务。 [变更追踪](I0/CR-I0-004_TRACE.md)

历史状态由 Git、审批记录和阶段报告追溯；本文件只表示当前状态。
