# GitHub 研发交接

按 [V1.3 执行规范](../../AGENTS.md) 交接。跨电脑操作的完整步骤见 [远程电脑 Agent 操作手册](../REMOTE_AGENT_RUNBOOK.md)，整体增量规划见 [PROJECT_ROADMAP](../PROJECT_ROADMAP.md)。

## 通用交接

1. 读取 AGENTS、[STATUS](STATUS.md)、GitHub main 最新 [NEXT_STEP](../../prompts/NEXT_STEP.md)、当前 PLAN 与最新报告。核对当前授权、指令是否已执行、审查基线和本地工作区，确认远端提交及文件版本。
2. 比对本地和远端历史及差异，保留未提交和冲突改动。NEXT_STEP 由 ChatGPT/负责人维护，Codex 只读取原文，不自行改写。
3. 完成获准的功能切片和受影响测试，提交一份简短报告，区分实际运行、合成、沿用、未执行及阻塞证据。更新 STATUS 的交接编号、提交、报告和待决项。ChatGPT 审查功能、风险、验收证据及下一个切片。
4. 按自然里程碑同步。发布前检查范围和脱敏，保留已公开历史与 ChatGPT 提交，基于校验过的远端快进。公开镜像继续使用 GitHub noreply，提交说明记录本地与公开哈希对应关系。
5. 通知负责人结果并等待下一交接。阶段签收与下阶段启动均由负责人单独明确。

## 远程电脑与并发控制

- 仓库：https://github.com/Qgugugaga/PRTS-Copilot；默认分支 main。
- 默认单写入者：同一时间只允许一台电脑/一个 Agent 写入并推送。切换电脑前，上一台必须完成 push，或明确列出尚未提交的本地改动。
- 新电脑先检查 GitHub 认证、origin、main 最新 commit 和工作区；干净后才允许快进同步。不要重新克隆覆盖已有目录。
- ChatGPT/负责人维护 NEXT_STEP；执行 Agent 不修改 NEXT_STEP。Agent 正在写入时，ChatGPT 不并行修改相同文件。
- main 允许直接推送时，使用快进提交；若仓库启用分支保护，则使用 agent/<task>-YYYYMMDD 分支和 PR，等待负责人/审查者处理。
- 禁止 force push、reset --hard、clean -fdx、删除远端历史或覆盖他人提交。出现分叉、并行提交或非本轮未提交改动时停止并报告。

## 公开范围

远端为 [PRTS-Copilot](https://github.com/Qgugugaga/PRTS-Copilot)，仓库为 public。公开范围限已获授权的源码、文档和脱敏证据。私有数据、凭据、用户游戏画面、未获再分发的素材、模型、数据库、DPAPI 文件、工具链和构建缓存保存在项目本机路径。提交前逐个检查暂存文件，不以 .gitignore 代替人工核对。
