# I0 初始只读环境审计

日期：2026-11-26，Asia/Shanghai；执行者：研发 Agent 自查。无独立审核。
原始可复现证据：[environment-evidence-2026-11-26.json](environment-evidence-2026-11-26.json)。补充命令/结果在下文。未读取游戏私有文件或进程内存。

|项目|实际结果|限制|
|---|---|---|
|工作目录|D:\PRTS-Copilot，初始仅AGENTS、五份基线和I0提示词|无既有代码、样本或过程记录；本次补建|
|OS|Python识别Windows 11，10.0.26200；注册表25H2、UBR 9974|ProductName残留Windows 10 Home China，保留差异|
|CPU|Intel Core i7-14650HX，psutil返回16物理核/24逻辑核|CIM查询不可用|
|内存|16,904,859,648 bytes，约15.74 GiB可见物理内存|DDR类型/5600频率未验证|
|GPU|RTX 4070 Laptop，驱动621.24，nvidia-smi显存8188 MiB|未测负载/游戏性能|
|磁盘|初查C空闲约158.6 GiB，D约359.1 GiB，E约288.4 GiB|时点快照；精确D值见JSON|
|Git|2.47.0.windows.2，D:\Program Files\Git\cmd\git.exe|初始非Git仓库；本次初始化codex/i0-research|
|Python|3.14.0，D:\Program Files\Python3.14.0\python.exe|py -0p只列出该版本；未安装新包|
|算法依赖|NumPy2.3.5/Pillow12.0.0/ORT1.31.1导入成功；psutil7.2.2|cv2/windows_capture未找到；ORT无CUDA provider|
|原生工具链|CMake3.31.0；VS2017 15.9.54，MSVC目录14.16.27023；SDK10.0.17763.0含WGC头|rustc/cargo/cl不在PATH；未编译验证；不能断言未安装|
|VS2026|注册表18.8.0指向D:\Program Files\Visual Studio|实际目录不存在，不能作为可用工具链|
|雷电|D:\leidian\LDPlayer14\dnplayer.exe，14.0.34.1|未打开设置、未启动/关闭实例|
|ADB|雷电自带1.0.41 / 34.0.4-10411341|仅运行version；未调用devices/connect/shell，ADB开关未知|
|scrcpy/ffmpeg|PATH未找到|未全面搜索全盘；不等于绝对未安装|
|GUI/实例|UserInteractive=True，当前SessionId=1；list2见下|交互标志不能证明可见画面采集可用|

## 查询及异常

`Get-CimInstance` 的 OS/CPU/内存/GPU/磁盘查询均报“无法从客户端中访问 CIM 资源”；未提权、未改权限。后续用注册表特定字段、DriveInfo、nvidia-smi、psutil及标准Windows内存API补证。
CPU注册表批量读取有类型转换警告但字段已返回；审计脚本改为读取特定值并成功。
`Get-Process` 按 dnplayer/ldplayer/ldconsole/LdVBox/adb/scrcpy 筛选无结果；这不是“没有运行实例”的充分证据。
`D:\leidian\LDPlayer14\ldconsole.exe list2` 返回两行；本次控制台中文名称解码异常，报告不保留名称：

- 实例0：窗口句柄394700/6620724，运行标志1，PID3472/21312，1920×1080，DPI280。
- 实例1：窗口句柄0/0，运行标志0，PID -1/-1，720×1280，DPI320。
- `Get-Process -Id 3472,21312` 未返回对象。可能是会话可见性或状态变化，原因未确认。未访问游戏画面，因此不能确认游戏名称、赛季、场景或账号状态。

补充命令：`py -0p`、`python -m pip list --format=json --disable-pip-version-check`、`vswhere -products * -format json -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64`、指定安装目录文件版本检查。未持久化无关程序列表或Git用户邮箱。
本次不改变系统/模拟器设置、不安装依赖、不联网、不上传。所有新文件在D盘。C盘既有OS/工具保留，不迁移。

## 结论

可开展标准库调度原型及现有NumPy/Pillow离线验证。原生WGC构建、GUI采集、实际游戏样本、内存频率/电源模式/游戏FPS均未验证。T00-A00审计完成，不代表T00采集通过。详细依赖和权限见 docs/process/I0/PLAN.md。
