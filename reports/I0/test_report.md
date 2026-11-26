# I0 测试报告 0001：审计与规划检查点

日期：2026-11-26；执行者：研发Agent自测；基线V0.6。不是I0最终验收报告。
构建：本批Python审计脚本；提交由 `git log --oneline` 中本报告首次提交定位。
数据集：仅本机环境清单，无游戏图片、无录像、无合成调度序列。

|用例|预期|实际/证据|状态|
|---|---|---|---|
|T00-A00|审计版本/路径/权限/缺口并有依赖计划|七份文件完整读取；audit.py运行退出0，JSON解析成功，schema_version=1，外部命令均退出0；环境报告/PLAN已落盘|Pass|
|T00-A01|真实采集、重复运行和退出|无画面授权，GUI可达性未确认，WGC未实现|Blocked|
|T00-A02|真实标注及独立划分|无获准真实样本|Blocked|
|T00-A03|代表性识别和拒识/目标指标|依赖真实样本；无结果|Blocked|
|T00-A04|最新邮箱及乱序/epoch不变量|仅设计与测试计划，未实现/未运行|Not Run|
|T00-A05|公开数据及许可核查|仅待核查登记，未联网查询|Not Run|
|T00-A06|可复现完整原型及选型报告|仅初始检查点，无完整基准/最终报告|Not Run|

子用例统计：Pass 1，Fail 0，Blocked 3，Not Run 3。正式父用例T00：Blocked，单列不重复计数。审计命令失败已记为环境限制，不隐去；A00的Pass只表示审计工作完成。
采集FPS、识别准确率/覆盖率、P50/P95/P99、过时覆盖次数、内存峰值及游戏FPS降幅：全部Not Run，无性能数据；未把机器配置当作实测性能。

复现（项目根目录PowerShell）：
```powershell
python -B prototypes/i0/audit.py
Get-Content -Raw reports/I0/environment-evidence-2026-11-26.json | ConvertFrom-Json
git status --short --branch
```

本批自动核验：脚本输出转JSON、schema_version与各外部命令exit_code检查；无实际采集或算法单元测试。后续按DESIGN.md的稳定ID执行，不替代I5测试。
缺陷：尚无已测功能缺陷结论；环境阻塞见STATUS B01–B04。
回滚：本批仅新增仓库文件和本地Git元数据；未改系统/模拟器/原文基线。可用后续git revert回退本批提交；不要删除用户原始文档或使用reset/clean。没有需要关闭的服务或自有后台进程。
门禁结论：**BLOCKED**，未READY_FOR_REVIEW，用户未签收，I1未开始。
