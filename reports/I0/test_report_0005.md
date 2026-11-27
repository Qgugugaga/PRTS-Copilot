# I0 进展报告0005：依赖获取前核验

2026-11-27；前序提交45a274f；I0仍BLOCKED。恢复读取规范/基线/计划/报告，工作区起始干净；没有新增游戏采集或输入。

|用例|预期/实际|状态|
|---|---|---|
|T00-A00-R-D01|固定发行版和可追溯wheel；PyPI取得RapidOCR3.10.0及21包URL/大小/SHA，tag解引用源码commit|Pass（元数据）|
|T00-A00-R-D02|本机标签/Requires-Python和依赖声明可满足；初稿21包114147720字节，修订OpenCV4.x后107386287字节，活动依赖无冲突|Pass（静态，不是pip/导入）|
|T00-A00-R-D03|实际wheel/捆绑原生库/模型/字典许可证核对|Blocked，待DEP-I0-001下载许可|
|T00-A03-D01|独立隔离环境导入、同图/同ROI、冷启动及热推理|Not Run，未安装未运行|

新增用例2 Pass/1 Blocked/1 Not Run，均不代替父门禁。前批22条自动化测试本轮没有重跑，不把历史结果冒充新结果；性能数据没有新增。

证据：dependency-metadata-0001.json为初稿，0002为OpenCV4.x修订；download-candidates-0001.txt含固定版本与哈希；model-download-candidates-0001.json列三模型源及SHA，HEAD未提供大小，仍null；dependency_proposal_0001.md为用户可审查的下载申请。

读取PyPI的普通沙箱请求WinError10013；经受控执行审批只读请求成功，无自动审批拒绝。首次调用运行摘要工具不可用，工具目录也无该项，不影响仓库工作。未安装/升级工具、依赖或模型。只保存元数据及申请，未执行任何外部脚本。

选择：先获取固定wheel做离线包内容审计，不直接安装。特别检查Shapely/GEOS、OpenCV、NumPy、ORT携带的第三方组件及空许可元数据；有未满足授权/许可即停止。并未认定RapidOCR性能优于系统OCR。

下一步需要用户对DEP-I0-001的具体下载审计批准；随后完成实包许可/模型哈希检查，再形成安装锁与申请。I1未开始，I0未签收。回滚仅为本批文档/元数据Git revert，不删除个人样本。
