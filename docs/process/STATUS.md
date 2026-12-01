# 项目状态

更新于 2026-12-01（Asia/Shanghai）。产品需求 V0.6，正式基线文档 1.1，执行规范 V1.3。

|增量|状态|验收或准入|
|---|---|---|
|I0 技术预研|ACCEPTED|[结项](../../reports/I0/CLOSEOUT.md) · 本地标签 inc-00-accepted|
|I1 基础工程框架|ACCEPTED|[负责人签收归档](../../reports/I1/CLOSEOUT.md) · inc-01-accepted 为原机本地标签|
|I2 基础数据站|BLOCKED|[报告 0005](../../reports/I2/test_report_0005.md) · 基础档案已补，规程可选与核心数据门禁待裁决|
|I3 攻略与配置|NOT_STARTED|I2 签收后单独准入|
|I4 战略核心|NOT_STARTED|I3 签收后单独准入|
|I5 实时辅助|NOT_STARTED|I4 签收后单独准入|
|I6 完整模式与档案|NOT_STARTED|I5 签收后单独准入|
|I7 更新与发布|NOT_STARTED|I6 签收后单独准入|

## 当前交接

- **REVIEW-I2-0004 有限补齐已完成**。审查交接 `8b3b2d1`，原机运行源码 `ccd9795`；复用第 05 号 EXE。新版共 495 条，追加 4 名干员的 11 个技能及 6 件模组档案。桌面导入/回滚、配置保存读回与 Core 8 次拒绝均通过。两类真实规程可选数均为 0。 [报告 0005](../../reports/I2/test_report_0005.md) · [NEXT_STEP](../../prompts/NEXT_STEP.md)
- **REVIEW-I2-0003 原机集成已完成**。验证源码基线为 GitHub `66f498c`，本地同步提交 `4d46db8` 对应同一 Git 树。新 EXE 实测真实包、2 MiB 边界、配置重启读回、视觉与物理断网闭环。I2 Python 9/9、I1 10/10、Core 回环 20 项。 [NEXT_STEP](../../prompts/NEXT_STEP.md) · [报告 0004](../../reports/I2/test_report_0004.md)
- 三份已核哈希的文件位于原机 `data/i2/`。CR-I2-001 稳定项目身份 478/478 对应目录，官方 ID 保持 Unknown。远程修复及历史证据继续归档。 [报告 0003](../../reports/I2/test_report_0003.md) · [数据来源](../../reports/I2/sources.md) · [批准记录](CHANGES.md#cr-i2-001-稳定项目-id-身份方案approved)
- [I2 阶段计划](I2/PLAN.md) · [早期原机证据](../../reports/I2/test_report_0001.md)

## 远程 Agent 交接包

- [I2–I7 完整研发路线图](../PROJECT_ROADMAP.md)
- [远程电脑 Agent 操作手册](../REMOTE_AGENT_RUNBOOK.md)
- [新电脑 Codex 启动提示词](../../prompts/REMOTE_AGENT_BOOTSTRAP.md)
- [GitHub 交接流程](GITHUB_HANDOFF.md)

新电脑必须独立盘点磁盘、工具链和权限；原电脑的虚拟环境、数据库、凭据、模型缓存和游戏画面不随 GitHub 同步。远程电脑不是游戏电脑时，真实模拟器采集与游戏性能测试仍须回到目标游戏电脑执行。

## 遗留与待决

- **T03-DATA Blocked**。待负责人裁决 [CR-I2-002](I2/CR-I2-002.md)。仍缺 139 名基础档案、同赛季逐项选配、部分核心覆盖及素材权利。真实选配正例 Not Run。原数据包与配置绑定保留，I2 未签收。
- DEF-I1-STOP-LOG 已由 I2 当前实现修复并定向回归；历史记录保留。
- CR-I1-001 等效证据仅适用 I1。真实系统低内存 Not Run，I5 T09-PERF 强制执行安全实测。
- CR-I0-004 保留 I2 数据权利与正式映射、I5 生产识别/性能、I7 发行权利义务。 [变更追踪](I0/CR-I0-004_TRACE.md)

历史状态由 Git、审批记录和阶段报告追溯；本文件只表示当前状态。
