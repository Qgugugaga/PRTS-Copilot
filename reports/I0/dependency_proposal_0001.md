# I0 下载审计申请 DEP-I0-001

日期2026-11-27；状态PENDING_USER_APPROVAL；只涉及I0。安装/运行尚未批准。

后续记录2026-11-27：用户回复“批准下载”，本申请下载/静态审计范围获批并已执行；以上初始状态保留作历史。完成证据见test_report_0006.md。安装/运行仍未批准，另见DEP-I0-002。

## 本次具体申请

从官方PyPI元数据列出的 files.pythonhosted.org URL 下载下表21个固定wheel，保存到 D:\PRTS-Copilot\.cache\i0-deps\DEP-I0-001。总计107,386,287 bytes（102.41 MiB），每个文件完整URL、大小及SHA256见 dependency-metadata-0002.json。仅获取指定文件；哈希不符/大小超限即停止，不替换版本、不执行源码构建。
允许在D盘离线读取wheel中的METADATA、许可证、NOTICE、文件清单，并计算附带模型哈希；不执行包内代码、不安装、不运行模型、不访问游戏、不上传本地数据。原压缩包约103MiB，审计输出预留10MiB；不全量解压，若需解压先验证路径/总展开大小，硬上限1GiB。目录已存在时不覆盖既有文件。
包可能附带OCR权重；该部分同样只做静态身份/许可检查。本申请不包含单独从ModelScope下载模型、字典或游戏素材。

## 版本清单

|包|版本|wheel字节|PyPI许可字段（非完整资产审计）|
|---|---|---:|---|
|rapidocr|3.10.0|27288134|Apache-2.0|
|onnxruntime|1.31.1|15268752|MIT License|
|numpy|2.3.5|12919388|Copyright (c) 2005-2025, NumPy Developers.|
|pillow|12.0.0|7142916|MIT-CMU|
|pyclipper|1.4.0|106782|MIT|
|opencv-python-headless|4.14.0.94|41028030|Apache 2.0|
|six|1.17.0|11050|MIT|
|shapely|2.2.0|1843568|BSD-3-Clause|
|pyyaml|6.0.4|157525|MIT|
|tqdm|4.70.1|80199|MPL-2.0 AND MIT|
|omegaconf|2.4.0|254152|元数据未声明|
|requests|2.34.2|73075|Apache-2.0|
|colorlog|6.12.0|12239|MIT License|
|flatbuffers|25.12.19|26661|Apache 2.0|
|packaging|26.4|140049|Apache-2.0 OR BSD-2-Clause|
|protobuf|7.36.2|456514|3-Clause BSD License|
|colorama|0.4.6|25335|元数据未声明|
|charset-normalizer|3.5.3|218705|MIT|
|idna|3.20|69583|BSD-3-Clause|
|urllib3|2.8.0|135717|MIT|
|certifi|2026.11.20|127913|MPL-2.0|

完整索引不是安装锁：尚未用pip实际解析或导入。Python3.14.0 Windows amd64的标签和Requires-Python已筛选；对当前环境生效的Requires-Dist逐项满足。RapidOCR/ORT/NumPy/Pillow固定版本，OpenCV限定4.x避免首次实验跨到5.x；其他包固定在本日查得的兼容发行版，不在执行时跟随latest。

## 模型及源码核查

RapidOCR v3.10.0 tag解引用commit为 bd941dae09da793e76c6ba15c7aaf40f8424232a，与前次main研究SHA不同。本次读取该commit的pyproject.toml、config.yaml、default_models.yaml、MODEL_LICENSES.md及ch_ppocr_rec/main.py。
固定版模型声明覆盖PP-OCRv6 small检测/识别及旧方向分类器；源URL和预期SHA见 model-download-candidates-0001.json。HEAD返回200但未给Content-Length，故大小仍null；不因此声称模型可用。源码models目录只有.gitkeep，不能据README假定wheel是否含模型，必须检查实包。
ONNX优先使用内嵌字符表；源码存在自动下载字典的回退。未来运行须显式本地路径和禁网，缺字符表/模型就停止，不自动联网补齐。
代码和模型权利分开；固定版MODEL_LICENSES的覆盖范围比先前main更窄，不能套用main声明到所有历史模型。已列预期三个模型恰在固定版声明内。原文：[模型许可](https://github.com/RapidAI/RapidOCR/blob/bd941dae09da793e76c6ba15c7aaf40f8424232a/python/MODEL_LICENSES.md)。

## 为什么先下载审计

AGENTS.md第4节要求初次项目依赖安装计划列明来源、版本、路径、影响及许可并获批准；第4.1节要求代码、权重和第三方资产分别审查。PyPI字段不足以确认wheel内所有组件：例如Shapely可能捆绑GEOS，OpenCV/NumPy/ORT也可能携带原生组件，不能把顶层BSD/MIT当整个包的许可。omegaconf/colorama的元数据许可字段为空，应查实包LICENSE而不是猜测。
本次申请是已列明对象的获取/审计许可。审计完成后再提交实际安装清单及必要的LGPL等义务说明；此前不创建venv或修改环境。没有automatic approval review拒绝记录：普通沙箱元数据网络请求WinError10013，受控执行审批后仅元数据读取成功。

## 审计后拟安装范围（本次不执行）

目标 D:\PRTS-Copilot\.venv-i0-ocr，模型 D:\PRTS-Copilot\models\i0\rapidocr-3.10.0，输出private/i0。不复用或修改全局site-packages；不改PATH/注册表/服务，不装CUDA、Paddle训练环境或Maa控制模块。
审核通过并获安装批准后，以离线wheel目录、固定版本、--require-hashes、--no-index安装；先pip check/导入，再使用本地已授权图做同ROI冷/热OCR对比。第三方实测仍Not Run。
停止/回滚：此次无执行或系统变更；不需要系统回滚。下载文件保持隔离，后续删除须按用户文件规则获准，不自动清理用户数据。后续MaaFramework/LGPL与WGC封装另案，不在本申请搭售。
