# I0 下载与静态实包审计报告 0006

2026-11-27；I0 **BLOCKED**，不是阶段验收。前序提交182dee9，本报告构建由本批Git提交和evidence_manifest_0006.json标识。用户原文“批准下载”对应DEP-I0-001，只批准21个wheel及静态审计。

## 环境、输入与结果

Windows现有Python3.14.0；用标准库urllib/zipfile/hashlib/email，依赖校验仅用现有pip自带packaging，不导入下载包。来源为已批准官方PyPI文件URL；实际21包共107,386,287 bytes（102.41MiB），缓存位于D:\PRTS-Copilot\.cache\i0-deps\DEP-I0-001。未安装、未推理、未新增游戏采集。

|ID|预期与实际|状态|
|---|---|---|
|T00-A00-R-D04|21文件大小/SHA256与审批清单一致，全部ZIP文件CRC及RECORD哈希通过，无异常路径、重复ZIP成员、.pth注入入口|Pass|
|T00-A00-R-D02|实际METADATA身份/版本、wheel平台标签、Requires-Python及24条活动依赖均满足本机/固定闭包|Pass（静态）|
|T00-A00-R-D03|原生库、代码/模型/资产许可分别列出；三模型哈希匹配。完整逐资产分发审计和采用批准尚未完成，内嵌字典未解析|Blocked（部分审计完成）|
|T00-A03-D01|隔离导入、CPU推理、识别对照与计时|Not Run（安装/执行待DEP-I0-002批准）|

本轮2 Pass/1 Blocked/1 Not Run；历史22条原型测试未重跑。以上是子检查，不改变T00及I0父门禁。没有新增准确率或性能结果；下载/静态扫描用时不是推理性能。

ZIP声明总展开大小260,899,944 bytes（未全量解压）；最终许可证匹配文件933,834 bytes，保留在audit-licenses-v2；旧审计目录另占约1MiB并保留供缺陷追踪。Flatbuffers另有官方许可文本。没有可执行包导入；完整性通过不代表安全性认证。

## 模型及许可发现

RapidOCR包含PP-OCRv6_det_small.onnx（9,929,594 bytes）、PP-OCRv6_rec_small.onnx（21,234,383 bytes）、ch_ppocr_mobile_v2.0_cls_mobile.onnx（585,532 bytes）。三份SHA256与固定发行源bd941dae09da793e76c6ba15c7aaf40f8424232a的登记匹配；精确值见wheel-check-0001.json。包内MODEL_LICENSES独立声明这三份权重Apache2及上游归属。没有单独向ModelScope下载；旧model-download-candidates-0001.json的downloaded:false仍指独立模型请求，保留历史不改写。ORT另含3个微型示例ONNX，不是游戏数据或本次OCR模型。

Shapely/GEOS LGPL2.1、OpenCV/FFmpeg LGPL2.1、NumPy/GCC runtime exception、tqdm与Certifi MPL等已列入THIRD_PARTY_NOTICES及DEP-I0-002。OpenCV通用许可含Qt/Linux/macOS条款，不因文本出现即断言本Windows headless包携带Qt；实际原生清单包含cv2.pyd和FFmpeg DLL。Flatbuffers未带独立许可文件，已读取官方v25.12.19/LICENSE，Git blob d645695673349e3947e8e5ae42332d0ac3164cd7，保存副本，非执行源码。模型训练集、捆绑级联资产、未来打包/发布许可仍未完整审计。

## 缺陷及复测

DEF-I0-DL01：初版以路径包含license匹配，误将haarcascade_license_plate模型XML归类为许可证。修为仅匹配文件basename许可证前缀后，缓存数字编号移位，引发License cache mismatch；程序保护性退出，未覆盖旧文件。改用新版本审计目录audit-licenses-v2，保留旧目录；随后完整离线复测21包通过。该缺陷未影响下载文件与SHA；已修复关闭。初次复测组合PowerShell命令最后读取成功掩盖进程exit，后续独立python命令exit0作为通过证据。

普通沙箱网络WinError10013；获授权的受控执行成功，不绕过审批，无自动审批拒绝。官方GNU网页访问超时，采用wheel内完整条款作本地证据；Mozilla官方MPL正文可访问。未因此宣称完成法律/分发认证。

## 复现、下一步与回滚

在项目根目录，以下命令只审计现有文件，不联网、不安装：

```powershell
python -B reports/I0/audit_wheels_0001.py
python -B reports/I0/check_wheels_0001.py
```

二者实际独立执行exit0，后者21包/24活动依赖/3模型哈希通过。审计脚本另有--download模式，仅限已批准清单；现有缓存不重复下载。证据wheel-audit-0001.json、wheel-check-0001.json及源元数据，不提交wheels、模型、截图或许可缓存。

DEP-I0-001下载工作完成；DEP-I0-002为已具体化的隔离安装申请，尚未执行。B05从缺实包缩小为隔离运行/字典检查待批准和分发许可未齐；独立样本、真实刷新回放、资源长测与数据来源B01/B03/B04继续阻塞。回滚为停用新审计工具/撤销本批文档，不触碰旧依赖和用户数据。无I1、无ACCEPTED、无push。
