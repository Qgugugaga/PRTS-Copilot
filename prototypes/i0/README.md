# I0 预研工具

当前交付环境审计CLI和WGC短采集探针；识别、回放及调度工具尚未交付。
在项目根目录执行（PowerShell）：

```powershell
python -B prototypes/i0/audit.py
```

只使用 Python 3.14.0 标准库；不安装依赖，不启动 ADB 服务，不采集屏幕，不联网。
输出为 JSON，外部命令每条超时 15 秒；缺失工具或查询失败保留错误，不替换为成功。
现有系统组件留在原路径；项目新增数据统一置于 D 盘。
本工具仅是 T00-A00 的证据来源，不证明 T00 或任何游戏性能指标通过。

## WGC短采集探针

在D:\PRTS-Copilot运行；使用既有VS2017 MSVC14.16.27023和SDK10.0.17763.0，路径明确锁定在build_capture.ps1，无下载和全局配置。

```powershell
./prototypes/i0/build_capture.ps1
./build/i0/capture.exe list-sources
# HWND用当前list-sources结果；用户还原窗口，输出目录必须不存在。
./build/i0/capture.exe capture 394700 5 D:\PRTS-Copilot\private\i0\my-new-run
python -B prototypes/i0/summarize_capture.py private/i0/my-new-run
python -B -m unittest discover -s tests/i0 -v
```

实际主界面两次命令及结果见reports/I0/capture_benchmark_0001.md。沙箱可能返回0x80070005，使用受控工具审批进入正常桌面执行；不修改权限/注册表、不管理员提权、不绕过沙箱。
每次1–15秒、2帧池、最大4096×4096，输出首张BMP及逐帧摘要CSV/元数据；新输出目录避免覆盖。运行前由调用者检查private/i0累计不超过授权2GiB；本批约60.88MiB。Ctrl+C停止，不关闭游戏。
只接受标题含雷电/LDPlayer且可见、非最小化的窗口；标题过滤不是身份鉴权，调用者仍须从已核实实例选择HWND。本批HWND与雷电list2一致。
场景仅由用户本地确认；不上传或自动发送样本给模型。Metadata validity=Uncalibrated指完整窗口ROI尚未校准，不表示识别可靠。
整个窗口逐像素FNV统计会占用CPU，帧池可丢帧；统计是读回速率、相邻摘要差异及读回+哈希+可选保存耗时，不是采集回调率、独立游戏画面率或实际渲染延迟。尺寸变化、丢失/最小化窗口会报错退出，后续恢复必须新epoch。本探针不是最终CaptureBackend及基准框架。
代码使用公开Windows接口ABI；无第三方源码/游戏素材复制或分发。接口来源见DESIGN补充；项目源码发布许可仍由负责人决定。

## 本地商店样本标注

```powershell
python -B prototypes/i0/annotate_shop.py private/i0/shop-20261126-01
python -B prototypes/i0/validate_sample.py private/i0/shop-20261126-01
```

这是静态截图工具，无游戏控制能力。先框游戏内容区，再从左到右框各张完整卡片；名称可留空，取消名称框会取消当前卡框。可撤销；完成后保存并退出。不保存退出不会生成annotation.json；已有标注拒绝覆盖。
JSON使用原图像素坐标，绑定SHA256和capture_epoch；operator_id未知保持null，名称只来自人工。session_id当前表示采集目录编号，不代表独立对局；独立对局/录像分组尚未建立，禁止用它把相邻采样当训练/测试独立分组。真实样本与人工标注不提交Git。
验证工具检查矩形、槽位、原图哈希/尺寸和epoch，输出数量及校验结果；不输出算法识别率。单张样本只能用于校准候选，不能证明识别准确率/覆盖率。
