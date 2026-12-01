# 项目状态

更新于 2026-12-01（Asia/Shanghai）。产品需求 V0.6，正式基线文档 1.1，执行规范 V1.3。

|增量|状态|验收或准入|
|---|---|---|
|I0 技术预研|ACCEPTED|[结项](../../reports/I0/CLOSEOUT.md) · 本地标签 inc-00-accepted|
|I1 基础工程框架|ACCEPTED|[签收归档](../../reports/I1/CLOSEOUT.md) · 本地标签 inc-01-accepted|
|I2 基础数据站|BLOCKED|[报告 0001](../../reports/I2/test_report_0001.md) · T03/T04 功能通过，T03-DATA 缺合法完整数据/正式 ID/权利证据|
|I3 攻略与配置|NOT_STARTED|I2 签收后单独准入|
|I4 战略核心|NOT_STARTED|I3 签收后单独准入|
|I5 实时辅助|NOT_STARTED|I4 签收后单独准入|
|I6 完整模式与档案|NOT_STARTED|I5 签收后单独准入|
|I7 更新与发布|NOT_STARTED|I6 签收后单独准入|

## 当前交接

- **当前指令：REVIEW-I2-0002**，见 [NEXT_STEP](../../prompts/NEXT_STEP.md)。指令基线 302eff2550e45b2dc91c7906fe756e1d549a4ee2；本次远程交接资料只增加规划和操作文档，不改变产品需求、阶段状态或授权。
- I2-0001 已完成至数据门禁阻塞点：图鉴、版本切换、个人配置在隔离 Windows Tauri/Core/PostgreSQL 环境运行；T03/T04 Pass，I1 Python 10/10、Core 回环 20 项、I0 Python 42/42。详见 [报告 0001](../../reports/I2/test_report_0001.md)。
- [I2 阶段计划](I2/PLAN.md) 与 [数据来源/权利记录](../../reports/I2/sources.md)。

## 远程 Agent 交接包

- [I2–I7 完整研发路线图](../PROJECT_ROADMAP.md)
- [远程电脑 Agent 操作手册](../REMOTE_AGENT_RUNBOOK.md)
- [新电脑 Codex 启动提示词](../../prompts/REMOTE_AGENT_BOOTSTRAP.md)
- [GitHub 交接流程](GITHUB_HANDOFF.md)

新电脑必须独立盘点磁盘、工具链和权限；原电脑的虚拟环境、数据库、凭据、模型缓存和游戏画面不随 GitHub 同步。远程电脑不是游戏电脑时，真实模拟器采集与游戏性能测试仍须回到目标游戏电脑执行。

## 遗留与待决

- **T03-DATA Blocked**：当前公告索引只有两条公告提及名称；九条测试数据为合成记录，不是完整赛季数据。缺完整合法规程·序列Ⅰ数据、稳定正式 ID 映射和素材权利证明。
- REVIEW-I2-0002 中建议的 PRTS CC BY-NC-SA 数据包路线尚未获负责人明确批准。当前只批准符合访问条件和许可的公开来源只读查询；未批准前不得批量复制、存储或再分发受限内容。
- I2 报告记录最终桌面视觉复查、物理断网实机未执行；不得将其标为 Pass。
- DEF-I1-STOP-LOG 已由 I2 当前实现修复并定向回归；历史记录保留。
- CR-I1-001 等效证据仅适用 I1。真实系统低内存 Not Run，I5 T09-PERF 强制执行安全实测。
- CR-I0-004 保留 I2 数据权利与正式映射、I5 生产识别/性能、I7 发行权利义务。 [变更追踪](../I0/CR-I0-004_TRACE.md)

历史状态由 Git、审批记录和阶段报告追溯；本文件只表示当前状态。
