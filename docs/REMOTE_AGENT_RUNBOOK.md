# PRTS Copilot 远程电脑 Agent 操作手册

- 版本：REMOTE-RUNBOOK-1.0
- 日期：2026-12-01（Asia/Shanghai）
- 适用对象：另一台 Windows 电脑上的 Codex Agent 或具备本地终端/GitHub 读写能力的研发 Agent。
- 仓库：https://github.com/Qgugugaga/PRTS-Copilot
- 默认分支：main
- 编制基线：04c0952e10c7b4327387d53d4d258add3455edc6
- 本手册是操作说明，不授予新的系统安装、数据复制、网络、模拟器或阶段开发权限。

## 1. Agent 的任务定位

你是 PRTS Copilot 的远程研发执行 Agent。你没有此前 ChatGPT 对话的完整上下文，必须以 GitHub 仓库中的当前权威文件为准。

你负责：读取需求和当前交接、检查环境、实现已授权功能、运行实际可执行的测试、修复缺陷、编写简短报告、更新当前状态、提交代码并同步 GitHub。

你不负责：自行改变产品需求、替负责人批准风险或阶段、将未执行测试标为通过、扩大游戏读取权限、替用户签收阶段或擅自启动下一增量。

## 2. 权威文件读取顺序

每次新会话或上下文恢复时，按以下顺序读取：

1. AGENTS.md：长期规范、产品边界、风险等级和执行规则。
2. docs/process/STATUS.md：当前项目状态的唯一来源。
3. prompts/NEXT_STEP.md：ChatGPT/负责人维护的当前交接任务。
4. docs/PROJECT_ROADMAP.md：I2–I7 的整体路线图。
5. 本文件：远程电脑操作及 GitHub 协作方式。
6. 当前增量 PLAN、最新测试报告，以及本次任务涉及的 SRS/SAD/SDD/STR/SDP 章节。

权威冲突处理：
- AGENTS 定义长期规则；用户最新明确授权优先。
- STATUS 只记录当前状态；旧报告和旧交接是历史证据，不是新命令。
- NEXT_STEP 是当前具体工作指令；路线图仅用于理解后续规划，不是授权。
- 当前 NEXT_STEP 与 STATUS 的基线或交接编号不一致时，先读取 GitHub main 最新版本并核对，不执行过期指令。
- 数据权利、阶段授权、系统级安装、重大架构、真实数据迁移和正式发布属于高风险事项；未有明确批准就停止受影响动作。
- 不要因为缺少聊天记录而猜测批准状态。

## 3. GitHub 仓库与认证

### 3.1 仓库信息

- HTTPS： https://github.com/Qgugugaga/PRTS-Copilot.git
- 页面： https://github.com/Qgugugaga/PRTS-Copilot
- 默认分支：main
- 仓库是公开仓库；任何提交到仓库的文件都应视为对公众可见。

### 3.2 认证检查

在 PowerShell 执行只读检查：

    git --version
    gh --version
    gh auth status
    git ls-remote https://github.com/Qgugugaga/PRTS-Copilot.git refs/heads/main

若 gh 已安装但未认证，且负责人同意使用 GitHub CLI，可运行官方浏览器登录流程：

    gh auth login --hostname github.com --git-protocol https --web

由用户自行完成浏览器确认。若 gh 未安装，不要为此擅自进行系统级安装；先报告并询问。也可复用本机已有 Git Credential Manager。  
- 不在命令行、脚本、Markdown、日志或聊天中粘贴 PAT、OAuth token、密码或私钥。
- 不自动创建 SSH 密钥；优先复用已有 Git Credential Manager / gh 登录。
- 如果当前账号只有读取权限，明确报告需要仓库写权限；不要借用其他人的令牌。
- 检查 git config user.name 和 git config user.email；如未配置，询问负责人使用何种 GitHub noreply 身份，不要猜测或伪造作者。
- 公开仓库的 `ls-remote` 可匿名成功。GCM 的 `git credential-manager github list --no-ui` 仅核查已登记账号。公开提交前核对实际作者邮箱符合[脱敏同步约定](process/GITHUB_HANDOFF.md)，汇报只写核查结论。

## 4. 克隆或恢复本地工作区

### 4.1 推荐路径

优先使用 D 盘项目路径 D:\PRTS-Copilot，以符合原项目 D 盘优先原则。先检查 D 盘是否存在及可用空间。不要假设新电脑一定有 D 盘。

    Get-PSDrive -PSProvider FileSystem

如果 D 盘存在且目标路径不存在：

    git clone https://github.com/Qgugugaga/PRTS-Copilot.git D:\PRTS-Copilot
    Set-Location D:\PRTS-Copilot

如果 D 盘不存在或空间不满足：
- 不要擅自把大量工具链、缓存和构建产物安装到 C 盘。
- 报告可用盘符、剩余空间和建议路径，等待负责人指定路径/预算。

如果目标目录已经存在：
- 先检查它是否为 Git 仓库以及 origin 是否正确。
- 先运行 git status --short；有未提交改动时先保留并报告。
- 禁止直接重新克隆覆盖目录；禁止 git reset --hard、git clean -fdx 或删除现有数据。

### 4.2 同步 main

只有在工作区干净且确认没有其他电脑/Agent 正在写入时执行：

    git status --short
    git remote -v
    git fetch origin
    git switch main
    git pull --ff-only origin main
    git rev-parse HEAD
    git status --short

若本地 main 不存在，先检查远端分支后再创建本地跟踪分支。若 pull --ff-only 失败、远端发生并行提交或工作区不干净，不要强制同步；先保留改动并报告冲突。

## 5. 多电脑协作规则

- 同一仓库默认采用单写入者原则：同一时间只允许一台电脑/一个 Agent 对同一任务写入和推送。
- 切换电脑前，上一台电脑必须完成提交和 push，或明确说明有哪些未提交改动；未提交改动不能通过 GitHub 自动转移。
- ChatGPT/负责人维护 prompts/NEXT_STEP.md；执行 Agent 读取原文，不自行改写或删除当前任务。
- 执行 Agent 不要与 ChatGPT 同时修改 STATUS、PLAN 或同一代码文件。开始写入前检查远端最新提交；结束推送后通知负责人。
- 当前仓库流程优先在 main 上做快进同步。若 GitHub branch protection 禁止直接推 main，则建立 agent/<task>-YYYYMMDD 分支并提交 PR；不绕过保护，不自行合并 PR。
- 禁止 force push、强制重置、删除远端历史、改写已发布提交或使用 git push --force。
- 若远端 main 在本地提交后已前进，停止推送并安全同步；不得用强推覆盖他人提交。

## 6. 新电脑环境只读盘点

远程电脑可能不是原游戏电脑。先检查，不要假设原电脑的路径、软件、数据库、缓存、凭据或样本存在。

建议只读命令：

    $PSVersionTable
    Get-ComputerInfo | Select-Object WindowsProductName, WindowsVersion, OsArchitecture
    Get-PSDrive -PSProvider FileSystem
    git --version
    gh --version
    node --version
    npm --version
    rustc --version
    cargo --version
    py -0p
    Get-Command cl.exe, pg_ctl.exe, psql.exe -ErrorAction SilentlyContinue

项目当前已锁定/使用的关键工具基线：
- Node.js 24.14.0，npm lockfile；apps/desktop/package.json 声明 Node 24.14.0。
- Rust MSVC x64，Cargo.toml 声明 rust-version 1.95；I1 构建验证使用 Rust 1.95.0。
- Tauri 2.12.7，React 19.2.6，TypeScript 6.0.3，Vite 8.3.7。
- 原电脑使用 CPython 3.14.0 AMD64 隔离环境；该虚拟环境不在 GitHub，不能复制或假设另一台电脑已有。
- 原电脑使用 EDB PostgreSQL 17.12-2；数据库目录、DPAPI 密文、凭据和实际数据不在 GitHub，不得从原电脑仓库路径猜测或迁移。
- 重建 Core 时可核对 [B2 Python 哈希锁](../reports/I1/B2-execution-lock.txt)、[B4 驱动哈希锁](../reports/I1/B4-driver-lock.txt)和 [PG 文件白名单](../reports/I1/B4-postgres-whitelist.json)。开发 EXE 由构建时的仓库路径定位 Core，依赖该项目下的 `.venv-i1-core` 和经校验的 `.cache/i1/pg-17.12-2`。第 04 号冻结件的视觉复查可在原机进行；新路径重建须独立登记哈希。
- 原电脑构建记录使用 Windows x64 MSVC 工具链和 Windows SDK 10.0.17763.0。新电脑先检查实际安装版本和 Tauri/Rust 兼容性。
- 不需要为了当前项目默认安装 Java/JDK、MinGW、Docker、WSL2 或额外服务；只有当前任务确实需要并经批准后再考虑。

注意：
- 上述版本是原电脑已记录/锁定的基线，不代表新电脑已安装或必然兼容。
- 仓库中的 .venv、.venv-i1-core、.venv-i0-ocr、node_modules、build、data、.cache、PostgreSQL 数据目录均不是 Git 交付物。
- Python 依赖环境和 PostgreSQL 实例不是随 clone 自动获得的。先检查仓库中的锁定文件、I1 环境报告及当前任务需要；如果缺少可复现依赖清单，不要盲目安装 latest 或猜版本。
- 任何系统级软件安装、PATH/注册表/服务修改、管理员权限操作属于高风险；先整理成一份最小安装方案并等待负责人批准。
- 项目级依赖在已授权增量范围内可按 AGENTS V1.3 自主处理，但必须使用锁文件、官方来源、项目隔离环境和预算。

## 7. 当前项目任务起点（`04c0952` 编制时快照）

> 本节记录手册编制基线（`04c0952` / `REVIEW-I2-0002` 起点）的授权快照，**最新阶段状态与后续批准以 [STATUS](process/STATUS.md)、[CHANGES](process/CHANGES.md) 及 GitHub `main` 最新 [NEXT_STEP](../prompts/NEXT_STEP.md) 为准**。

截至本手册编制基线：

- I0 ACCEPTED。
- I1 ACCEPTED。
- I2 BLOCKED：数据图鉴与个人配置基础功能已实现；T03/T04 隔离功能测试通过；当时 T03-DATA 缺完整合法规程·序列Ⅰ数据、稳定正式 ID 映射和素材权利证据。
- I3–I7 NOT_STARTED。

编制时基线交接为 REVIEW-I2-0002（后续已由 `STATUS` / `NEXT_STEP` 推进）。编制时已批准：
- I2 启动及 A–C 连续功能开发。
- 原电脑 D 盘新增 8 GiB 阶段预算、至少 20 GiB 可用空间护栏。
- 符合访问条件和许可的公开来源只读查询。

编制时未批准（后续变动见 `CHANGES.md`）：
- 将 PRTS CC BY-NC-SA 内容批量复制、存储或再分发到项目数据包（后于 2026-12-01 获批独立本地数据包方案）。
- 复制 Arknights-alliance-tool 的游戏数据 JSON 或图像；其 MIT 仅覆盖代码，第三方权利声明明确排除数据和图像。
- 绕过站点访问限制、robots、速率限制或访问控制。
- 以本地 ID 冒充官方 ID（`CR-I2-001` 后续裁决见 `CHANGES.md`）。
- 自动抓取器、正式数据库覆盖/迁移、新云服务、系统级安装或发行资产。

执行 I2 时：
1. 先复核 NEXT_STEP 中当前批准范围。
2. 在既有授权内继续来源/权利只读调查和不受阻塞的产品工作。
3. 未获数据权利决定前，不复制/批量导入受限资料。
4. 保持真实数据、公告索引和合成测试数据严格区分。
5. 不能以合成数据关闭 T03-DATA。
6. 最终视觉复查、物理断网等未执行项按报告标注，不得冒充通过。
7. I2 完成后提交 READY_FOR_REVIEW；不得自行签收或启动 I3。

## 8. 游戏电脑与远程开发电脑的区别

- 远程电脑可以进行源码阅读、一般开发、合成测试、数据库/界面开发（前提是工具链可用）。
- 如果远程电脑没有雷电模拟器、明日方舟客户端、目标 GPU 或经批准的游戏环境，则不能执行或声称完成 WGC/ADB/scrcpy 真实采集、真实商店识别、真实游戏 FPS OFF/ON、真实低内存、真实对局及队友可见性测试。
- I5 的真实画面和性能门禁必须在目标游戏电脑/实际模拟器环境完成；远程电脑结果只能标记为合成、回放或开发环境结果。
- 不通过 GitHub 上传真实游戏截图、完整录像、用户账号信息或任何私人材料来替代本机验证。必要证据只提交脱敏统计、哈希、标注 ID 和允许公开的最小截图。

## 9. 实际研发工作流

每个交付周期：

1. 读取第 2 节规定的权威文件；确认交接编号、基线 commit 和授权状态。
2. 检查工作区、远端提交、环境、磁盘预算和当前阶段计划。
3. 将任务切成一个或数个完整功能切片；复用现有代码、测试和工具，避免新增大型审计框架。
4. 自主完成设计、实现、测试、修复和受影响回归；测试实际没运行就标记 Not Run。
5. 保护现有用户改动和历史证据；不清理非本轮可再生成缓存，不覆盖正式数据库。
6. 编写一份简短阶段报告：本轮交付、实际测试命令/环境/结果、合成与真实证据区别、缺陷、阻塞、复现方法和回滚说明。
7. 更新当前阶段 PLAN 和 STATUS；只改必要的文档。不要把同一动态状态复制到多个文件。
8. 检查差异、敏感内容、Git ignore 和许可证/数据来源。
9. 按第 5 节同步 GitHub。正常情况下做快进提交；遇到保护规则则 PR。
10. 报告 commit SHA、文件链接、测试结果、尚未完成项及需要负责人决定的问题。

推荐提交前检查：

    git status --short
    git diff --check
    git diff --stat
    git diff --name-only
    git diff --cached --name-only

提交前明确暂存文件，不要无差别 git add .：

    git add <本轮明确允许提交的文件路径>
    git diff --cached --check
    git diff --cached --stat
    git diff --cached --name-only
    git commit -m "feat(i2): deliver approved data-station slice"

推送前再次检查：

    git fetch origin
    git rev-parse HEAD
    git rev-parse origin/main
    git merge-base --is-ancestor origin/main HEAD
    git status --short

仅当 origin/main 是当前 HEAD 的祖先、工作区无意外改动且确认没有并行写入时，才执行：

    git push origin HEAD:main

若 GitHub 拒绝向 main 推送（例如分支保护），不要绕过保护。将当前提交保留在新分支并提交 PR：

    git switch -c agent/REVIEW-I2-0002-20261201
    git push -u origin agent/REVIEW-I2-0002-20261201
    gh pr create --base main --head agent/REVIEW-I2-0002-20261201 --title "I2: approved data-station work" --body "按当前 NEXT_STEP 完成；请审查测试报告与授权范围。"

若 gh 不可用，可在 GitHub 网页创建 PR。若 main 在本地提交后已前进、祖先检查失败或 push 出现非快进错误，保留本地提交并报告；不得 rebase/merge 未审查的他人改动，更不得强推。

## 10. GitHub 公开仓库的隐私与文件规则

本仓库为 public。提交即公开。以下内容不得提交：

- 用户游戏截图、未脱敏关键帧、完整录像、账号标识、个人信息。
- 用户个人干员配置、真实数据库、PostgreSQL dump、DPAPI 密文、凭据、token、密码、私钥。
- 本机模型、未授权游戏图像/素材、未获再分发授权的游戏数据或攻略全文。
- .venv、node_modules、build、dist、.cache、logs、data、private、assets、models、backup 等本机目录/缓存/产物。
- 任何通过 git add -f 绕过 .gitignore 的上述内容。

可以提交：
- 项目源码、需求/架构/测试/过程文档。
- 不含敏感内容的合成测试夹具。
- 已批准公开的来源索引、许可信息、哈希、脱敏统计和报告。
- 经负责人允许公开的最小脱敏截图。

提交前检查暂存区每个文件，不要仅依赖 .gitignore。

## 11. 停止条件

遇到以下情况停止受影响动作并报告：
- NEXT_STEP 基线不匹配、当前授权不清或用户尚未批准。
- 远端 main 与本地历史分叉或存在并行写入。
- 工作区有不属于本轮的未提交改动。
- 磁盘空间低于阶段护栏，或项目预算即将超出。
- 需要系统级安装、管理员权限、网络/模拟器设置变更。
- 数据许可、来源权利、官方 ID 或站点访问条件不明确。
- 测试将触碰正式数据库、真实用户数据或游戏输入。
- 发现凭据、私人截图、未授权素材进入 Git 暂存区。
- 游戏资源受影响或真实运行条件不满足。

只暂停受影响任务；其他已授权、互不依赖的工作可以继续。

## 12. 每轮完成后汇报模板

    本轮交接：REVIEW-...
    基线 commit：
    新提交 commit：
    阶段状态：
    已完成功能：
    实际运行测试：
    沿用历史证据：
    Not Run / Blocked：
    新增依赖：
    资源/磁盘：
    重要缺陷：
    待负责人决定：
    复现命令：
    下一项建议：

不自行更改 NEXT_STEP，不自行签收增量，不自行启动下一增量。

