# I0 第三轮集中采样与性能工具申请

2026-11-28。待明确批准。两项可分别同意。原授权已执行的是短时取首帧及摘要，真实连续像素保存此次单列，不据普通「继续」启用。

后续审批记录：同日负责人已批准CAP-I0-003，条件批准PERF-I0-001。真实每段须等用户明确就绪，PresentMon须通过可验证的Authenticode签名及其余条件方可执行，引用见 `docs/process/CHANGES.md`。

## CAP-I0-003 被动短序列

批准后，先由负责人手动打开既有雷电窗口并进入可见卫戍协议商店。每组准备就绪后才运行新WGC `capture-sequence`。只采经确认的雷电窗口，单段最长6秒、最多120张，保比例缩到960×540包络内，最多256MiB。出于操作成本先取一段，最多三段/768MiB。累计`private/i0`保留原2GiB上限。使用 `D:\PRTS-Copilot\private\i0\replay-round3\<新段>`，原始帧、单调时钟、源/保存尺寸、帧号和采集摘要始终只存本地。20Hz为保存间隔上限而非录制实测频率。系统可用低于1GiB、窗口最小化/重连/尺寸变化或玩家反馈持续影响时即停。禁止后台长录、音频、输入记录或游戏控制。

一次集中选择最有价值的片段即可：

1. 起始商店稳定显示，手动按平常节奏刷新2到3次，然后停约2秒。若看到上轮已知的霜叶，可以告诉我出现、消失或被遮挡的先后，无需刻意洗卡。
2. 若恰好有自然发生的购买、关闭商店或弹窗，可另取1段；无须为了测试改变消费或主要玩法。可在短段后确认出现的同名干员和实际数字字段。我们再用本地标注窗选择真实ROI、字段语义和画面值。
3. 如果计划测试窗口重连/真实比例或主题切换，先保存用于对比的原配置；由用户手动操作并确认新窗口。此项可另次安排，不要求调整系统设置。

回滚：停下该采集进程，私有原证据保留，不自动清理。实际命令、可回放BMP与事件分别核对。采集像素时间不等于游戏提交/显示时间，离线回放不视同现场。

## PERF-I0-001 单一可执行测量候选

项目机PATH当前只有nvidia-smi及wpr，没有PresentMon/CapFrameX；WGC读回无法提供可归属的Present事件。候选固定为[PresentMon v2.3.1 x64 CLI](https://github.com/GameTechDev/PresentMon/releases/tag/v2.3.1) `PresentMon-2.3.1-x64.exe`，源码commit `717c5bf14e80a4a06b70cd16415ae8d40a7ce201`，官方GitHub Release资产 **421,312 bytes**，SHA256 `364e5d98d4d134bd54dd25c22ed2ca2f4883f8bc3ed6502bee0c151e3436d30c`。D盘 `.cache/i0-tools/PERF-I0-001`，验证官方来源/大小/哈希并读取签名状态。MIT源代码许可见固定`LICENSE.txt`。不取148 MB MSI、不部署传感器服务/运行时或overlay。

源代码针对进程名查询使用 `PROCESS_QUERY_LIMITED_INFORMATION`，实时路径会尝试启用调用者已有SeDebug权限。申请只允许在普通权限会话、明确模拟器PID、关闭输入和热键、关闭统计界面的短时ETW实验，不带`--restart_as_admin`，不改用户组、不提升权限、不启已有他人会话或停止其他trace。如当前用户无法创建ETW会话，记录Blocked。任何请求管理员、服务、驱动、运行库或不能验证签名/哈希时停止。计划形式为 `--process_id <核实PID> --no_track_input --timed 60 --terminate_after_timed --session_name PRTS-I0-unique --output_file <D盘private路径> --no_console_stats`，具体参数在实际用例前按固定文档核对。CSV限本地。CPU/内存用可用系统计数器，GPU以同时间窗采样；在同场景、窗口、电源及近似操作节奏下做OFF/ON成对重复。此工具最先能验证**Windows模拟器宿主的呈现**，不能未经证据称Android引擎内部FPS。

对照 CapFrameX v1.9.2（`5919364842aa542e6bfe7d932f2c9e29032202ff`）：代码MIT和外部硬件监控MPL等条款并存。发行物需.NET10，含可注入overlay、Vulkan层和可安装服务。因方案边界及复杂度，本轮不申请使用。WPR虽已存在，仍缺经过审查、能归属到目标swap chain的最小既有采集配置；不擅自启动系统范围ETW。
