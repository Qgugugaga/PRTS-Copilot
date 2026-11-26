# I0 测试报告0003：商店首样本与本地标注工具

2026-11-26（Asia/Shanghai）；基线V0.6；采集构建caad175，本批标注工具构建由本报告提交及文件哈希定位。执行者Agent自测，场景由用户确认。
用户报告“已进入卫戍协议游戏画面”，并明确选择“商店卡片完整可见”。本次不上传/查看原图到模型，不操作游戏；画面内容标注由用户本地完成。

## 真实采集

环境沿用environment.md；显式HWND394700，未最小化。已授权正常桌面WGC采集5秒，退出0：
```powershell
./build/i0/capture.exe capture 394700 5 D:\PRTS-Copilot\private\i0\shop-20261126-01
python -B prototypes/i0/summarize_capture.py private/i0/shop-20261126-01
```
实际运行5001.41ms、203帧、3840×2077；首末帧间隔4.9662816秒，读回40.6743帧/秒，相邻整窗摘要相同0对，整帧近黑0。首帧BMP与CSV/metadata仅存private/i0。
读回+整窗哈希+首帧可选写盘耗时（N=203，无预热、线性插值）：P50 24.2778ms，P95 25.43264ms，P99 26.346838ms，最大60.0769ms。与前次端点相同，不是游戏FPS、变化检测或识别延迟，不作成品达标结论。
原始统计：capture-shop-01-summary.json。仅存首帧，203帧不能计为203张标注图片，也不算独立商店状态。

## 用例与复验

|用例|预期|实际|状态|
|---|---|---|---|
|T00-A02-01|用户确认商店场景并取得本地样本|用户确认卡片完整可见；5秒采集退出0，有首帧哈希和非黑统计|Pass|
|T00-A02-02|静态框选和标注绑定安全|8条新增合成测试通过（矩形5、绑定3），原3条统计回归通过|Pass|
|T00-A02-03|用户完成本地标注，文件复验通过|用户在工具中保存，进程退出0；5张卡片、5个人工名称，ROI/图片哈希/尺寸/epoch复验通过|Pass|

自动测试：`python -B -m unittest discover -s tests/i0 -v`；11 Pass/0 Fail，运行0.036秒，临时数据置D盘.cache/tmp；证据shop-tests-2026-11-26.log。合成纯色图片仅用于绑定校验，不充当游戏样本。
当前局部用例3 Pass/0 Fail/0 Blocked/0 Not Run；父用例A00 Pass，A01/A02/A03 Blocked，A04/A05/A06 Not Run，T00 Blocked。不改写历史报告0001/0002。
样本量：真实首帧1张，独立对局数量未知，未建立独立训练/调参/测试集。game_version、operator_id、置信阈值未知。当前不计算识别准确率或覆盖率。
回滚仅涉及新增代码/文档，可git revert本批源码；不删除原始样本，不改系统/模拟器设置。原生采集已退出；标注工具由用户保存或关闭退出。
门禁：**BLOCKED**；商店识别、多会话样本、关键调度及来源审计未完成；I1未开始。

## 本地人工标注完成记录

用户保存annotation.json后，验证工具运行退出0：content_rect=[99,68,3669,2077]（宽3570、高2009）；5张卡片都在该范围内。5个人工名称，正式operator_id已核实数量0；商品类型未判定，不把所有商品强制归入干员类别。名称不是算法识别结果。工具已正常退出0。
复验命令：`python -B prototypes/i0/validate_sample.py private/i0/shop-20261126-01`；结果shop-01-annotation-validation.json，文件哈希见evidence_manifest_0003.json。当前private/i0共95,759,754 bytes，低于2GiB上限；样本及标注git check-ignore通过，未上传。
原生采集metadata的全窗Uncalibrated保持原样；人工ROI单独存annotation.json，避免把后续校准伪装成历史已校准。该ROI只对本次尺寸/布局有效；跨主题/分辨率/布局复验尚未进行。
