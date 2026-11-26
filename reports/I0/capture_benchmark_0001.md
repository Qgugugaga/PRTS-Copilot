# I0 主界面 WGC 短采集记录 0001

日期2026-11-26（Asia/Shanghai）；基线V0.6。仅冒烟验证，不是正式性能基准。
授权：用户明确允许只读采集及本地少量保存，手动还原窗口，并确认home-01/first.bmp“正确显示主界面”。未由模型查看/识别图片。

环境沿用environment.md：Windows11 26200，i7-14650HX，RTX4070 Laptop，驱动621.24，雷电14.0.34.1。窗口394700，WGC输出3840×2077；Win32枚举1933×1045，存在DPI/窗口边框口径差异，游戏内部ROI未校准，不宣称1920×1080原始游戏画面。
编译使用MSVC14.16.27023及SDK10.0.17763.0，未新增依赖。首编译因Windows命名空间歧义失败，已限定winrt/原生命名空间修复；重新编译成功，见capture-build-2026-11-26.log。
初次沙箱WGC执行返回0x80070005（访问拒绝）；通过受控exec审批在正常桌面执行同一程序后成功，未改变系统权限、窗口或模拟器设置。不是管理员安装。

## 命令与测量

```powershell
./prototypes/i0/build_capture.ps1
./build/i0/capture.exe list-sources
./build/i0/capture.exe capture 394700 5 D:\PRTS-Copilot\private\i0\home-20261126-01
./build/i0/capture.exe capture 394700 5 D:\PRTS-Copilot\private\i0\home-20261126-02
python -B prototypes/i0/summarize_capture.py private/i0/home-20261126-01
python -B prototypes/i0/summarize_capture.py private/i0/home-20261126-02
```

|统计|run01|run02|
|---|---:|---:|
|退出码|0|0|
|实际运行ms（控制台）|5018.19|5012.34|
|读回帧数N|206|205|
|首末帧间隔秒|4.9822422|4.9769141|
|读回速率(N-1)/首末间隔|41.1461|40.9893|
|相邻整窗RGB哈希相同次数|0|0|
|整帧近黑（各RGB通道<4）|0|0|
|读回+哈希+首帧保存P50 ms|23.8508|23.9217|
|同上P95 ms|25.577725|25.6131|
|同上P99 ms|25.85204|26.281232|
|同上最大ms|57.879|62.317|

无预热，只有两次5秒；分位数为线性插值。处理时间从TryGetNextFrame返回后QPC起，到GPU读回/整窗哈希/首帧可选保存结束，含首帧写盘，不含全部会话启动、CSV及退出开销。不是变化检测或识别耗时。
整窗哈希包括雷电边框/光标；变化不等于独立游戏状态。API回调率、丢帧、游戏FPS降幅、实际呈现延迟、识别/目标/停刷恢复、CPU/GPU/RAM峰值及15分钟稳定性全部Not Run。本轮不与30FPS等成品门槛作通过判定。

## 数据与清理

私有数据：private/i0/home-20261126-01、02，各含first.bmp、frames.csv、metadata.json；总63,838,877 bytes（约60.88MiB），小于2GiB。哈希见两个summary JSON及evidence_manifest_0002.json。
原图和逐帧日志保留本地且git check-ignore已验证；仅脱敏统计/文件哈希纳入Git。用户已确认首张是游戏主界面，第二张仅通过尺寸/非黑/文件校验，不冒称已人工确认。
两次程序均退出0；未启动ADB、scrcpy或游戏输入；未遗留自有采集进程。会话/帧池RAII关闭。原有游戏继续运行。
结论：WGC可用性取得真实局部证据；代表性商店识别及完整采集矩阵尚缺，I0仍BLOCKED。
