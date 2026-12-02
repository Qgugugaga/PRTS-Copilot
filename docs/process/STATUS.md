# 项目状态

更新于 2026-12-02（Asia/Shanghai）。产品需求 V0.6，正式基线文档 1.1，执行规范 V1.3。

|增量|状态|验收或准入|
|---|---|---|
|I0 技术预研|ACCEPTED|[结项](../../reports/I0/CLOSEOUT.md) · 本地标签 inc-00-accepted|
|I1 基础工程框架|ACCEPTED|[负责人签收归档](../../reports/I1/CLOSEOUT.md) · inc-01-accepted 为原机本地标签|
|I2 基础数据站|BLOCKED|[报告 0007](../../reports/I2/test_report_0007.md) · [截图补验](../../reports/I2/test_report_0007_supplement.md)，结项暂停|
|I3 攻略与配置|NOT_STARTED|I2 签收后单独准入|
|I4 战略核心|NOT_STARTED|I3 签收后单独准入|
|I5 实时辅助|NOT_STARTED|I4 签收后单独准入|
|I6 完整模式与档案|NOT_STARTED|I5 签收后单独准入|
|I7 更新与发布|NOT_STARTED|I6 签收后单独准入|

## 当前交接

- **REVIEW-I2-0007**。交接 `850d472`。新版候选 `prts-s1-cc-20261202-p101` 含 356 条，经原机隔离库验证并存、切换、拒绝、回滚及重启。截图补验生成 `prts-s1-cc-20261202-p101-r02`，将归溟幽灵鲨等阶修订为Ⅳ并通过隔离详情验证，活动版本为历史版本。数值候选在本机留存来源。第 05 号 EXE 新版桌面路径 Not Run。 [报告 0007](../../reports/I2/test_report_0007.md) · [截图补验](../../reports/I2/test_report_0007_supplement.md) · [NEXT_STEP](../../prompts/NEXT_STEP.md)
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

- **T03-DATA Blocked**。新版候选内 144 个干员键，4 名有普通档案，真实规程选配仍无可验证正例。游戏内分母、自选范围、核心覆盖和权利待核，[CR-I2-002](I2/CR-I2-002.md) 待裁决。
- **远程 1B 与跨机联调暂停**。仅在原游戏电脑执行。
- DEF-I1-STOP-LOG 已由 I2 当前实现修复并定向回归；历史记录保留。
- CR-I1-001 等效证据仅适用 I1。真实系统低内存 Not Run，I5 T09-PERF 强制执行安全实测。
- CR-I0-004 保留 I2 数据权利与正式映射、I5 生产识别/性能、I7 发行权利义务。 [变更追踪](I0/CR-I0-004_TRACE.md)

历史状态由 Git、审批记录和阶段报告追溯；本文件只表示当前状态。
