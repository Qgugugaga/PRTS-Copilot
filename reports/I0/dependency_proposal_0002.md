# I0 隔离安装与离线验证申请 DEP-I0-002

2026-11-27；PENDING_USER_APPROVAL。前置下载 DEP-I0-001 已批准并完成；本申请尚未执行。

后续记录 2026-11-27：用户以“DEP-I0-002 审批决定”限定批准本实验。上行保留提案初始状态。补充条件及实际执行命令以 docs/process/I0/DEP-I0-002_EXECUTION.md、install-0001.json 为准。

## 范围、来源与影响

仅将已下载、实测哈希一致的21个wheel安装到新建 `D:\PRTS-Copilot\.venv-i0-ocr`，用于I0 CPU OCR可行性实验。版本/官方PyPI URL/字节/SHA256见 dependency-metadata-0002.json；实际包内容见 wheel-audit-0001.json；依赖闭包见 wheel-check-0001.json；固定安装输入为 download-candidates-0001.txt（批准后作为本次安装锁使用，不重新解析在线版本）。不另选版本，不从源码构建。

现有Python3.14.0仅负责建立隔离环境，不修改全局包、PATH、注册表或服务。所有包与三个OCR模型取自现有D盘缓存；安装使用无索引离线模式，不追加下载字典或模型。wheel声明展开大小260,899,944 bytes，虚拟环境及临时输出总计预留1GiB；超过即停并报告。D盘临时/缓存路径 `.cache/i0-deps/DEP-I0-002-tmp`，结果 `private/i0/ocr-compare-0001`（截图/OCR原文不进Git），脱敏报告 `reports/I0/`。

授权运行范围：安装包、pip check、导入及CPUExecutionProvider检查、读取三份本地ONNX元数据、对既有获授权商店图进行同图/同ROI校准和冷/热延迟测量；10次预热、100次热推理，记录N/P50/P95/P99/max。重复同图不算独立识别样本。后续独立样本沿用既有可见画面采集授权，仍由用户操作游戏。

加载模型前显式指定本地模型路径，禁用自动下载并验证内嵌字典存在；缺失即Blocked。默认CPU，游戏优先、线程上限2；出现持续资源影响即停止。没有CUDA安装、外部上传、游戏输入或I1实现。运行前补充最小适配设计和测试计划，依赖复用现有RapidOCR，不新写OCR引擎。

## 捆绑许可与采用条件

- RapidOCR代码Apache-2.0；三个权重有独立MODEL_LICENSES声明与哈希匹配，来源归属于PaddleOCR/Baidu等权利人，不能把代码许可代替数据集或游戏图片许可。
- Shapely BSD-3-Clause但含GEOS LGPLv2.1；OpenCV Python包装MIT、核心Apache-2.0，Windows wheel带FFmpeg DLL及LGPL2.1声明。申请仅在本机未修改地使用现成动态库，不复制其实现或发布成品。
- NumPy含OpenBLAS及GCC运行时：GPL-3.0-or-later WITH GCC-exception-3.1，不能省略例外适用条件。tqdm/Certifi含MPL2.0条件。并非所有捆绑组件都由顶层包许可覆盖。
- 若将来分发，须另行核对确切原生构建/源代码提供方式、LGPL替换/重新链接与调试修改权利、MPL所涉文件源码可获得性、GCC例外条件及所有版权/NOTICE；本次本地实验批准不等于EXE分发许可审计通过，不以分进程规避义务。
- 全部已发现许可原文留在审计缓存并有哈希索引，见根THIRD_PARTY_NOTICES.md。Flatbuffers wheel缺独立LICENSE，已另核固定tag的官方Apache2正文；正式分发时须随包保留。OpenCV还带非本实验所需的级联数据资产，不运行、不选择作游戏识别模板，其逐资产分发权利仍待审计。

以上LGPL/GPL条件须按AGENTS.md第4.1节在纳入前明确确认。请批准本申请范围内的隔离离线安装和本地CPU OCR验证；不会据此安装MaaFramework/scrcpy或开启ADB。

## 待批准的复现步骤（尚未运行）

仅当目标虚拟环境不存在时创建；已存在则先检查，不覆盖。确保以下路径位于D盘项目内。

```powershell
$env:TEMP = 'D:\PRTS-Copilot\.cache\i0-deps\DEP-I0-002-tmp'
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = 'D:\PRTS-Copilot\.cache\pip-i0'
# 先创建上述临时目录；这些环境变量只作用于当前执行进程。
python -m venv D:\PRTS-Copilot\.venv-i0-ocr
D:\PRTS-Copilot\.venv-i0-ocr\Scripts\python.exe -m pip --isolated install --no-index --no-cache-dir --find-links D:\PRTS-Copilot\.cache\i0-deps\DEP-I0-001 --require-hashes --only-binary=:all: --no-compile -r D:\PRTS-Copilot\reports\I0\download-candidates-0001.txt
D:\PRTS-Copilot\.venv-i0-ocr\Scripts\python.exe -m pip check
```

导入、模型元数据和OCR命令将在薄适配实现后归档，不能提前标记通过。回滚先停用该虚拟环境即可恢复原环境；不删除下载缓存、用户样本或原环境；清理时核对绝对路径且不递归处理仓库外路径。当前申请不包含删除用户文件。
