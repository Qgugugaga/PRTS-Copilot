# I0 第三方候选与许可索引

2026-11-27。范围：DEP-I0-001已下载供静态审计的21个固定wheel，**未安装、未集成、未发布**。这是本地研究清单，不能代替未来分发包必须携带的完整版权、LICENSE、NOTICE及源码提供材料。

所有精确版本、官方来源URL、大小及SHA256：reports/I0/dependency-metadata-0002.json。实包内许可原始路径、保存路径、哈希及原生文件：reports/I0/wheel-audit-0001.json。许可副本在D:\PRTS-Copilot\.cache\i0-deps\DEP-I0-001\audit-licenses-v2；原包未修改。历史audit-licenses目录保留，不作为最新匹配索引。

|包|版本|自身许可/需要保留的捆绑声明|
|---|---|---|
|rapidocr|3.10.0|Apache-2.0；三个模型另有MODEL_LICENSES及上游归属|
|onnxruntime|1.31.1|MIT；ThirdPartyNotices单独保留|
|numpy|2.3.5|BSD-3-Clause；OpenBLAS/LAPACK BSD，GCC GPL-3.0-or-later WITH GCC-exception-3.1，MSVC运行时等声明|
|pillow|12.0.0|MIT-CMU；捆绑图像编解码器声明在同一LICENSE|
|pyclipper|1.4.0|MIT|
|opencv-python-headless|4.14.0.94|Python包装MIT、核心Apache-2.0；FFmpeg LGPL2.1；级联数据资产不据顶层许可推断|
|six|1.17.0|MIT|
|shapely|2.2.0|BSD-3-Clause；GEOS LGPL2.1及MSVC运行时另列|
|pyyaml|6.0.4|MIT|
|tqdm|4.70.1|MPL-2.0及MIT，依包内文件归属保留|
|omegaconf|2.4.0|BSD-3-Clause；内置ANTLR的BSD声明另列|
|requests|2.34.2|Apache-2.0及NOTICE|
|colorlog|6.12.0|MIT|
|flatbuffers|25.12.19|Apache-2.0；wheel未带独立LICENSE，官方固定tag副本另留|
|packaging|26.4|Apache-2.0 OR BSD-2-Clause；三份许可文件保留|
|protobuf|7.36.2|BSD-3-Clause|
|colorama|0.4.6|BSD-3-Clause，实际LICENSE补充空元数据|
|charset-normalizer|3.5.3|MIT|
|idna|3.20|BSD-3-Clause|
|urllib3|2.8.0|MIT|
|certifi|2026.11.20|MPL-2.0|

Flatbuffers官方补充：[v25.12.19/LICENSE](https://github.com/google/flatbuffers/blob/v25.12.19/LICENSE)，Git blob d645695673349e3947e8e5ae42332d0ac3164cd7，缓存audit-licenses/flatbuffers-upstream-LICENSE.txt。没有复制或运行该项目源码。精确正文以原包/固定版本正文为准，表格不是替代许可。

模型分开审查：RapidOCR代码与PaddleOCR/Baidu等权利人的模型不是同一作品。MODEL_LICENSES覆盖本包三模型；实际SHA与固定发行版登记一致，见wheel-check-0001.json。该声明不延伸为训练集、字体、游戏截图或游戏数据库许可。

采用前须确认DEP-I0-002的LGPL/GPL条件。本地实验拟保持原始动态库与声明，不修改第三方代码。未来EXE分发须审查LGPL对应源码和替换/重新链接/修改调试权利、MPL覆盖文件源码提供、GCC运行时例外适用前提，并保留版权/NOTICE；不能认为进程隔离或本地实验批准自动满足再分发义务。捆绑通用声明中不适用Windows/headless的组件不认定为实际携带。

仍未完成：所有捆绑资产逐对象权利/原生构建供应链及最终分发材料审查；不将静态完整性当作无漏洞保证。开源选型来源与排除项见reports/I0/oss_survey.md、oss_candidates.json；无许可候选没有代码/素材复用。
