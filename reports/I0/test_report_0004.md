# I0 测试与进展报告0004

日期2026-11-26（Asia/Shanghai）；基线V0.6；新规范v1.1。**I0 BLOCKED，不是完整阶段验收通过。**
本批前提交0d9a2ce；本批原型和测试提交67da4d4；构建/源码/输出以evidence_manifest_0004.json定位。报告与调查在2026-11-27跨日归档；实验/调查日期保持11月26日。报告0001–0003原样保留。

## 环境、数据和时序

环境沿用environment.md：Windows11 build26200、i7-14650HX、RTX4070 Laptop、16GB；Python3.14.0、NumPy2.3.5/Pillow12.0.0；MSVC14.16.27023/SDK10.0.17763.0。Windows OCR已装zh-Hans-CN、max_dimension=10000。没有安装/升级任何依赖或语言包。
数据为private/i0/shop-20261126-01/first.bmp，3840×2077，SHA256 536864cabce6565f1eb4ac4a8265593971e42d55f9656ac2d671dacb4025a130。用户已标注5卡名称和ROI；1张校准图，独立会话数量未知，无独立测试集，game_version/operator_id仍未知。

WGC/Windows OCR/调度切片先于本轮用户v1.1专项调研完成，已有官方API研究并非本次新增开源矩阵。用户更新后先停止非平凡代码扩展，完成14仓库62文件静态研究，不把后补研究伪装为历史前置通过。此次归档无新游戏操作或截图外传。

## 实际执行命令与结果

在D:\PRTS-Copilot执行；测试临时目录D盘.cache/tmp。以下带ocr-02/03的命令已执行，目录存在，重跑应换全新输出目录。

```powershell
./prototypes/i0/build_capture.ps1 -Tool ocr
./prototypes/i0/build_capture.ps1 -Tool capture
./build/i0/ocr.exe languages
python -B prototypes/i0/ocr_sample.py private/i0/shop-20261126-01 private/i0/shop-20261126-01/ocr-02
python -B prototypes/i0/ocr_sample.py private/i0/shop-20261126-01 private/i0/shop-20261126-01/ocr-03 --name-band 0.24 0.74 0.95 0.90
python -B -m unittest discover -s tests/i0 -v
python -B prototypes/i0/scheduler_benchmark.py
```

两次构建退出0；22条自动化测试Pass/0 Fail，0.040s（tests-0004.log）；调度JSON实际生成。初次OCR在沙箱0x80070005失败，ocr-01残留仅能力信息，失败保留；受控批准正常桌面运行后成功。不能把正常桌面可用推断成沙箱可用。

|稳定用例|预期及实际|状态/证据|
|---|---|---|
|T00-A03-01|现有本地OCR处理授权图；正常桌面运行，原文/图块仅private|Pass；ocr-build、ocr-calibration-01/02|
|T00-A03-02 基线|人工5卡名称全行匹配；整卡实际2/5，图标干扰|Fail；ocr-calibration-01.json，失败不删除|
|T00-A03-02 名称带复测|同一图上校准[0.24,0.74,0.95,0.90]，5/5|Pass（仅校准）；ocr-calibration-02.json，不能证明泛化/拒识|
|T00-A03-03|动态数组1/5/8卡、严格数字及Roman语法；3条测试通过|Pass（结构/语法，非自动卡槽或实机数值）；test_text_fields.py|
|T00-A04-01–06|单槽、乱序、显示二次校验、epoch/view隔离、超时/重复/不可靠、有界历史/非法输入；另测稳定帧不饿死与不稳定失效；8条测试通过|Pass（单所有者合成模型）；test_scheduler.py/tests-0004.log|
|T00-A04-07|真实录像/时间戳/倍速回放|Blocked；目前只存首帧及统计，无像素录像|
|T00-A00-R|14仓库固定版本与62文件、候选比较/许可/ADR|Pass（静态调研）；oss_survey/oss_candidates|
|历史自动化回归|原标注/绑定/统计11条继续通过|Pass；tests-0004.log|

以上是不同粒度证据，不能把测试方法数、场景数、表行数相加作为门禁通过率。
父用例共8项：A00-R/A00 **2 Pass**；A01–A06 **6 Blocked**；0 Fail/0 Not Run。父A06是完整交付，已有局部报告不等于完成。
其他明确未执行：第三方OCR/WGC库性能对照、CUDA推理、15分钟稳定性、游戏FPS降幅、资金/盟约/等阶识别、目标误报/漏报、真实视觉提示延迟均Not Run；涉及未获准ADB/scrcpy及缺失独立数据的项目Blocked。T00 Blocked。

## 识别指标（小样本冷启动，不是实时验收）

名称精确匹配为OCR输出逐行经NFKC/去空白后与人工全名相等；无模糊强配，无目标词典注入，无LLM。
每卡单独冷进程，无预热，每轮N=5；分位数用NumPy线性插值，小样本P95/P99不稳定。

|轮次/端点，ms|P50|P95|P99|最大|匹配|
|---|---:|---:|---:|---:|---|
|整卡 RecognizeAsync|21.8660|38.0781|39.8968|40.3515|2/5|
|整卡 进程+解码+输出|183.2517|210.9445|214.9242|215.9191|同上|
|名称带 RecognizeAsync|16.5337|17.5778|17.6441|17.6607|5/5|
|名称带 进程+解码+输出|190.3241|201.0336|201.1390|201.1653|同上|

名称带轮全窗OCR：41行，RecognizeAsync 237.728ms，进程+解码+输出473.784ms，N=1。原始文字只存private，不据此填充HUD状态。
accepted_operator_predictions=0、independent_test_accuracy=null、coverage=null；没有目标精确率/召回率。5/5是同图校准匹配，不是99%接受准确率，也不是95%稳定卡覆盖率。常驻/批处理可能减少冷启动，尚未运行不能给优化后数据。

## 调度指标（合成虚拟时钟）

500/200/100ms每组30次变化、29个迟到旧结果，共87个旧结果提交均被拒绝；每类邮箱最大1，两类合计最大2，历史长度8/上限8。三组均可在注入的停止后50ms完成新结果。50ms是设定值，real_latency_ms=null；不作为≤500ms实测通过。
单测还覆盖提交后再变化时展示拒绝、重复帧不延长新帧有效期、源/视角隔离、相同文字但变化信号撤销。模型不检测像素、无真实线程/进程压测，也不证明纯视觉零漏报。

## 开源和来源审计结论

详oss_survey.md/oss_candidates.json与source_audit.md。10种子+4扩展，62文件为静态审查数，不是执行测试数。RapidOCR/Windows-capture等是候选，不是已安装依赖；MaaFramework需LGPL实际集成审批；无许可证源码不复制；权重与游戏素材单独审。
10技术流程、7研发流程和8增量映射已落WORKFLOW。I0静态调研门禁通过可继续阶段内低风险适配，不能使未完成A01–A06变Pass。用户v1.1指令更新记录CR001，五份V0.6基线未改。

## 缺陷、风险及回滚

- D-I0-001：整卡名称OCR受图标干扰，基线3/5不匹配；名称带仅在同图改善，独立数据验证未解决，保留开放。
- D-I0-002：当前无自动布局/未知拒识/真实目标监视，动态数组不是动态检测；A03阻塞。
- D-I0-003：真实刷新回放和完整资源/异常采集矩阵缺失，A01/A04阻塞；合成结果不能替代。
- D-I0-004：模型/依赖锁和部分数据再分发权利未齐，依赖引入/数据发布阻塞；当前未发生未授权引入。
- 现有代码没有完整产品功能；不把上述缺口定为可带入已验收产品的可接受风险。无证据支持READY_FOR_REVIEW。

所有后台工具为短时进程；本轮未启动新的游戏/捕获服务。报告收尾检查记录自有进程情况。回滚用Git revert对应本批提交，仅撤销源码/文档；保留private原始证据，不删除用户文件，不回退用户新版指令。无系统设置更改，无需系统级回滚。
下一步先锁定最小现成库实验包、明确审批，再补独立样本/只读回放和来源审计。未正式签收，不ACCEPTED，不进入I1。
