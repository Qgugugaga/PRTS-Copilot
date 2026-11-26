# I0 详细设计与测试计划 v1

日期：2026-11-26。仅细化原型，不实现正式 State Hub。

Frame 不可变字段：schema_version、source、capture_epoch、frame_id、monotonic_ns、view_id、宽高、content_rect、validity；内容矩形需在尺寸内。像素引用及时释放。
CaptureBackend 的 start/read/stop 独立于识别；显式选择窗口/实例，不自动连接不明设备。默认不写全帧，错误路径与 Ctrl+C 均释放自有资源。
先以单所有者调度器处理事件；采集线程只投递最新观察。每类任务邮箱容量1、历史deque有界；稳定参数可配且标待校准。识别任务持有不可变 epoch/view/shop_revision/frame_id，完成提交与消费者显示各校验一次。
疑似变化立即清提示并递增 shop_revision；切源/实例/视角递增epoch；黑屏、遮挡、超时无帧标Unknown。旧任务可取消则取消，不能取消则丢弃；不从同头像证明未刷新，不从资金变化推断购买。
识别先用现有 NumPy/Pillow 完成 ROI 与模板基线，阈值只能用调参集校准；无真实样本不声称干员识别成功。目标匹配需包含非目标及未知负例；仅显示“目标出现”，不生成购买指令。

## 稳定测试 ID

|ID|输入/预期|证据类型|
|---|---|---|
|T00-A00|离线审计命令返回可解析JSON，缺失项/错误不伪装成功|环境查询|
|T00-A04-01|500/200/100ms合成变化，慢任务期间邮箱不超过1|合成虚拟时钟，不当作处理延迟|
|T00-A04-02|延迟、乱序、不可中断旧任务返回均不得提交|合成|
|T00-A04-03|提交后发生变化，消费者再次校验并拒绝旧提示|合成|
|T00-A04-04|切源/实例/视角拒绝旧epoch；同头像但变化事件撤销|合成|
|T00-A04-05|停止变化恢复；黑屏、未知、无帧超时撤销；重复帧不更新有效新帧时刻|合成|
|T00-A04-06|有界历史、输入非法与退出清理|合成|
|T00-A04-07|真实录像按时间戳/倍速回放同样不变量；另报离线吞吐|真实回放，当前Blocked|

T00-A01–03 的真实验收按 PLAN 采样和端点执行；A05 按 source_audit 表逐项核查；A06 汇总版本、命令、环境、预期/实际、数据哈希、缺陷与门禁。
上述调度测试均尚未运行；不替代 I5 T09/T14–17。无历史已交付功能，因此本次没有历史回归对象。

## 2026-11-26 采集探针设计补充

用户已授权可见雷电窗口采集及此前申请的少量本地样本保存（private/i0，上限2GiB）。本次只做主界面短采集，不自动进入游戏场景。
原生CLI使用现有MSVC/SDK，无新依赖。list-sources仅枚举标题匹配雷电/LDPlayer的顶层窗口；capture显式指定HWND、时长（1–15秒）和全新输出目录；仅保存首帧BMP，其余输出时间/像素摘要CSV。图像不送入模型或外部服务。
WGC使用CreateForWindow（Windows1903+）和CreateFreeThreaded（17763+），2帧池；单独采集进程无推理、无控制接口。旧SDK缺少互操作头时按微软公开ABI声明接口，不更改系统。运行时不支持则明确失败。
每次运行新epoch；帧号递增，记录QPC单调纳秒、WGC时间、尺寸、完整窗口矩形（游戏内容ROI未校准）、source/validity。最大4096×4096；尺寸变化/窗口消失/最小化停止并报告，禁止沿用旧尺寸；Ctrl+C关闭会话与池。统计仅CPU可读帧及处理耗时，不冒充回调率或游戏FPS。
T00-A01-01：现有工具链编译；A01-02：窗口枚举及无效HWND拒绝；A01-03：真实主界面短采集与重复退出；A01-04：本地样本尺寸/非黑统计/哈希。后三项不能替代完整后端对比、长时稳定性或商店识别。
官方接口依据：https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow 和 https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.direct3d11captureframepool.createfreethreaded 。

## 2026-11-26 商店样本与本地标注

用户确认当前“商店卡片完整可见”；用既有探针采集5秒，保存首帧。场景来源为用户，不由大模型识图。
使用既有Tkinter/Pillow的静态标注窗口：先框游戏内容区域，再按从左到右顺序框完整卡片，可输入画面中的名称（不知道则留空）。不操作游戏、不读取全局输入，不联网。退出不保存时不生成标注；保存需至少1张卡、所有卡框在游戏区域内、非零面积、槽位唯一。数据保留private/i0，同一会话仅作调参候选，不能拆成独立测试集。
JSON记录schema_version、原图SHA256、尺寸、capture_epoch、session_id、scene及人工来源、原像素ROI、slot、display_name、operator_id=null、状态及game_version未知项。框选及名称来自人工，不能当作算法正确识别。没有完整独立标注集前，不报告准确率或覆盖率。
T00-A02-01：真实商店场景用户确认+采集摘要；A02-02：边界/反向框选/空框/越界校验合成测试；A02-03：本地人工标注、哈希绑定、写入后复验（待用户完成）。
