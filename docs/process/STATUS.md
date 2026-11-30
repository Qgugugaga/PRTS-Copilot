# 项目状态

更新于 2026-11-30（Asia/Shanghai）。产品需求 V0.6，正式基线文档 1.1，执行规范 V1.3。

|增量|状态|验收或准入|
|---|---|---|
|I0 技术预研|ACCEPTED|[结项](../../reports/I0/CLOSEOUT.md) · 本地标签 `inc-00-accepted`|
|I1 基础工程框架|ACCEPTED|[签收归档](../../reports/I1/CLOSEOUT.md) · 本地标签 `inc-01-accepted`|
|I2 基础数据站|NOT_STARTED|等负责人明确授权及新一轮交接|
|I3 攻略与配置|NOT_STARTED|独立准入|
|I4 战略核心|NOT_STARTED|独立准入|
|I5 实时辅助|NOT_STARTED|独立准入|
|I6 完整模式与档案|NOT_STARTED|独立准入|
|I7 更新与发布|NOT_STARTED|独立准入|

## 最新交接和交付

- **REVIEW-I1-0006 已执行**。已同步 GitHub 指令提交 `80cd94b7ad44ac5c1d6a5d7f31faa3a5be25ccb0`，审查基线 `52b0c5e3314c51e25f599e04b4d62ad3d2309345`。公开交付及本地映射见本文件所在提交。 [交接指令](../../prompts/NEXT_STEP.md) · [交接流程](GITHUB_HANDOFF.md)
- 负责人于 2026-11-30 签收 I1 并批准 V1.3 研发流程。I1 冻结运行时源码为 `2d6ee403d15f546398ad2ed0c929a90a79c0230e`。T01、T02、I1-G **17/17 Pass**，含 42/42 历史 I0 回归沿用证据。本轮只做文档归档与一致性核验。 [报告 0006](../../reports/I1/test_report_0006.md) · [正式门禁](I1/GATE_REVIEW.md) · [正式审批](CHANGES.md#review-i1-0006-正式签收及流程-v13)
- V1.3 自 I2 起在获准范围内生效。阶段授权采用风险分级，常规项目依赖按锁文件批量核验，未变化的有效证据复用，功能切片以一份结果报告交接。 [执行规范](../../AGENTS.md) · [研发过程](../05_PRTS-SDP_研发过程.md)

## 遗留与待决

- `DEF-I1-STOP-LOG` 为非阻断轻微诊断缺陷，停写期间可能误记恢复日志。保留历史原件，后续获准修复时做定向回归。 [报告 0006](../../reports/I1/test_report_0006.md)
- CR-I1-001 等效证据仅适用 I1。真实系统低内存 **Not Run**，I5 `T09-PERF` 强制执行安全实测。 [等效裁决](I1/CR-I1-001.md) · [测试规格](../04_PRTS-STR_测试规格及报告.md)
- CR-I0-004 保留 I2 合法数据及正式映射、I5 生产识别与性能、I7 发行和权利的验收义务。 [变更追踪](I0/CR-I0-004_TRACE.md)
- 当前无待补 I1 门禁。等待负责人发出 **I2 启动授权**并明确下一交接。开始 I2 后首先核对核心数据合法获取路径及 `T03-DATA` 准入。

过往状态可查 [整理前的 STATUS 快照](https://github.com/Qgugugaga/PRTS-Copilot/blob/52b0c5e3314c51e25f599e04b4d62ad3d2309345/docs/process/STATUS.md)（本地 `c6df6624b23510687de3f73b8b157f71fe73bba8`），并由 [审批](CHANGES.md)、[I1 执行日志](I1/DEVLOG.md)及[阶段报告](../../reports/I1/)追溯。
