# I0 开源调研与复用决策 v1

审计日期：2026-11-26（Asia/Shanghai）；需求基线 V0.6；指令 v1.1；范围 I0 ONLY。
结论：**T00-A00-R 静态调研门禁 Pass；I0 整体仍 Blocked。** 通过仅表示本次四个核心方向已有搜索、候选比较、固定源码、许可分析和下一步实验计划；不表示安装获准、第三方实测通过或最终选型完成。

## 1. 时序与方法

用户本日更新 AGENTS.md 与 I0 提示词，并要求按流程优先复用。已有 WGC、Windows OCR 和合成调度原型是在本次新版专项调研前完成；它们曾查微软官方接口，但未完成本次新增的候选矩阵。此事实保留，不能追溯宣称已通过新版编码前门禁。收到更新后停止扩展非平凡实现，先补本报告和 ADR-I0-004。五份 V0.6 基线不变。

使用公开 GitHub 连接器只读查询10个种子及4个补充仓库的元数据、默认分支固定 commit、递归目录、最近发布及最多3个开放 Issue/PR；阅读62个固定版本文件。没有克隆、运行外部项目、下载权重、复制源码或安装依赖。完整40位 SHA、源码路径、Git blob SHA、访问范围、发布信息及 Issue/PR 链接见 [oss_candidates.json](oss_candidates.json)。发布 tag 与所审查分支 SHA 是两种证据，不能把 main 上的修复视作某个 release 已包含。没有 release 不代表无 PyPI/crates 版本；没有开放 Issue 不证明稳定。

|搜索或入口|实际发现与处理|
|---|---|
|新版提示词10个种子URL直接核查|全部找到；逐项检查当前许可和源码，不依据初始提示定论|
|GitHub：卫戍协议|发现 hongxue-stronghold-companion、Stronghold-Protocol、StrongholdAssistant、Stronghold-Protocol-Forge 等；优先审查前两者，后两者仅线索|
|Arknights operator recognition|发现 Valarss/Arknights-garrison-companion，列待扩展线索，未纳入已审计候选|
|WGC Rust Python window capture|出现 RayShot/winvideo 等；以已审的 windows-capture、DXcam、frameRelay 作比较，不扩散安装|
|latest frame mailbox|搜索噪声较大；转到 frameRelay 架构、scrcpy frame_buffer、DXcam capture_loop 查具体实现|
|topic:ocr rapidocr|找到 RapidAI/RapidOCR 及其他语言封装；选 Python/ONNX 主实现，与 PaddleOCR 比较|

仅取公开识别/捕获/调度相关代码作分析；含自动操作的项目未运行。源码/模型/数据是不同授权对象。研究覆盖有限，不声称审计了整个仓库或所有历史 Issue。未来增量候选只作流程地图，不提前实施。

## 2. 按方向比较

|方向|候选A|候选B及补充|本机最小基线|本轮决定|
|---|---|---|---|---|
|真实窗口采集|windows-capture（MIT，WGC Rust/Python）|DXcam（MIT，DXGI与WinRT）；scrcpy仅视频对照；frameRelay许可未明|现有C++ WGC短探针，已实机运行|优先验证现成WGC封装可否替代维护自有采集层；保留短探针作同硬件基线，不再独立扩建底层库|
|动态商店布局与身份|hongxue 的 ShopReader 名称带/槽位/复查|MaaAutoReverse 固定区域/OCR；MAA OperNameAnalyzer 字符裁剪|人工ROI+Windows OCR，两轮单图校准|优先研究名称带、动态槽位、空槽/重复名称负例；禁止硬编码五槽或目标词强制纠错|
|通用OCR/视觉|RapidOCR+ONNX Runtime（代码Apache-2.0）|MaaFramework离线识别（LGPL-3.0）；PaddleOCR（Apache-2.0）、MaaAI权重线索|已装Windows.Media.Ocr，非开源系统API|优先形成RapidOCR最小CPU包及模型锁定申请；MaaFramework为另一实测候选，审批前不接入；不自训OCR|
|最新帧与状态调度|scrcpy单待消费帧、DXcam有界缓冲|frameRelay latest mailbox；hongxue稳定器|现有标准库单槽+epoch/revision提交/显示校验|复用库的取最新帧/释放能力；保留项目特有的失效契约薄层，不能用通用队列或宽限显示替代|
|数据/攻略/盟约工具|Arknights-alliance-tool|ak-sweep；hongxue；Stronghold-Protocol|只读引用登记，暂无游戏规则实现|I0审计结构与权利；I2–I4重新核查，禁止导入未许可数据或运行模拟器|

以上是下一步实验优先级，**没有证据判定某库最快或最终最佳**。按稳定/误报/覆盖/负载通过后再比较延迟，不以 Star、宣传FPS或单张图成功率选型。

## 3. 候选逐项结论

以下短SHA是索引，精确40位版本和所有文件链接见机器清单。

|项目 / 固定SHA前缀|源码、测试与维护证据|许可、兼容性与分类|
|---|---|---|
|[MaaAutoReverse](https://github.com/Ancientea/MaaAutoReverse) d245c31e|autoreverse/engine.py：_split_into_six_regions、has_image_changed、wait_for_stability、run_ocr；含JOCR及固定ROI/纠错；2026-03推送，v0.0.1|未找到LICENSE，API无license；仅设计参考，不复制代码/素材；自动点击/按键模块排除；旧六分区不能直接用于动态商店|
|[MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights) 13601068|src/MaaCore/Vision/Oper/OperNameAnalyzer.cpp 的 analyze：阈值分割、空白裁剪、RegionOCRer；v6.23.2；Issue19440/19441是识别问题线索，非本机复现|README标AGPL-3.0-only及额外terms；本轮仅参考，未完成分发义务审查，不引入；OpenCV/Paddle/ORT及素材另审|
|[MaaFramework](https://github.com/MaaXYZ/MaaFramework) 366b5535|source/MaaFramework/Vision/OCRer.cpp 的 analyze/ROI/OCRCache；test/ocr_regression/validate_corpus.py 校验来源和哈希；Python绑定声明>=3.9；最新发布为6.0.0-beta.3|LGPL-3.0；需确认实际链接、替换能力、修改源代码与NOTICE交付义务后批准；可用外部图像调用，控制器不能接游戏；Python3.14/Windows wheel与模型尚未实测|
|[MaaAI](https://github.com/MaaAssistantArknights/MaaAI) 7250cacc|common/OCR/README.md 描述Paddle识别、游戏文字渲染数据、ONNX导出；发布v0.1.1较旧，后续仍有更新|代码MIT不自动授予外链模型/训练集权利；仅设计参考，不拉取权重/数据、不训练|
|[ak-sweep](https://github.com/dazauzai/ak-sweep) c64e619e|README、LICENSE、index.js；后者为压缩打包长行，尚不能完成可维护源码级识别审查；有图片错误Issue1，无GitHub release|代码MIT，游戏数据/图片不据此授权；仅数据结构和产品参考，识别实现审计深度不足，不接入|
|[Arknights-alliance-tool](https://github.com/yeyeye613/Arknights-alliance-tool) d3b364e2|covenantStats.ts 的 computeCovenantStats/countBaseCovenants/applyHarmonyBonus 等；domain.covenantStats.spec.js；2026-11更新，无release|自有代码MIT；THIRD-PARTY.md另列游戏原作/PRTS/其他来源；I3局部复用候选，本次不移植规则或资产|
|[windows-capture](https://github.com/NiiightmareXD/windows-capture) 6ab00867|src/capture.rs 的 start/start_free_threaded/Control.stop/wait；Cargo声明2.0.1、Rust2024；Python numpy/opencv-python，>=3.9；未见独立test目录，库内测试覆盖仍待查|根及Python LICENCE均MIT；需批准依赖。仓库版本不等于PyPI发行版本；cp314 wheel及线程/关闭/窗口最小化需实测，不为它先装Rust全栈|
|[frameRelay](https://github.com/takidog/frameRelay) 6e20e8b8|docs/architecture.md、src/lib.rs、tests/test_capture.py：原生latest mailbox、帧租约、resize/关闭/ABI；Cargo固定windows=0.62.2|未找到LICENSE且Cargo无license字段；仅设计参考，不能复制/分发或把公开源码当授权；维护/发行成熟度待证|
|[DXcam](https://github.com/ra1nty/DXcam) 1e595ff5|capture_loop.py有界环；winrt_duplicator.py实际存在WGC实现；test_dxgi_transient_policy.py；Issue144涉及release访问异常；v0.3.0|MIT；当前README声明cp310–314 wheel，但未逐包核验。WinRT使用monitor目标，不等同已验证HWND窗口采集；桌面路径有遮挡和多余桌面隐私风险，仅受控对照候选|
|[scrcpy](https://github.com/Genymobile/scrcpy) c939183a|app/src/frame_buffer.c push/consume覆盖待消费帧；doc/control.md的--no-control；v5.0.1，持续维护|Apache-2.0代码；SDL/FFmpeg及包内容需独立核查。ADB、设备临时服务、解码资源需批准；不得运行默认控制模式；目前仅设计参考/待审批实测|
|[RapidOCR](https://github.com/RapidAI/RapidOCR) e1e8eef0|TextRecognizer.__call__、requirements.txt、default_models.yaml、MODEL_LICENSES.md；v3.10.0；Issue781/PR782涉及灰度透明图|代码Apache-2.0，MODEL_LICENSES声明注册模型范围；实际拟用模型/字典仍需固定URL+hash及权利链。默认可下载模型，实验必须显式本地路径；依赖含OpenCV-headless/Shapely/pyclipper/omegaconf等，现有ORT不足以直接运行|
|[PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) dab3fe35|tools/infer/predict_rec.py TextRecognizer；pyproject依赖PaddleX[ocr-core]>=3.7,<3.8；v3.7.0；目录存在多类测试但本轮未运行|代码Apache-2.0；权重和数据单独审。Windows/Python3.14二进制、依赖体积尚待核验；完整训练栈本轮不装，作为另一OCR候选|
|[hongxue-stronghold-companion](https://github.com/bingyunhe/hongxue-stronghold-companion) 217c5c89|ShopReader.cs/ShopEconomyReader.cs/MaaOcrEngine.cs及三组对应测试；v1.10.0；.NET8、Maa.Framework5.8.0；多槽、重复卡、长名称包含短名称、无商店控件、缩放等测试|修改代码Apache-2.0，同时保留非标准措辞LICENSE.upstream及NOTICE；模型/图片另审。当前仅设计参考，局部复用前查原文件权利链及LGPL集成；不运行覆盖层、增强截图或完整助手|
|[Stronghold-Protocol](https://github.com/sganggs/Stronghold-Protocol) 55f528e9|README/LICENSE/package.json/shared/testMode.js；v0.4.0；具有完整模拟器和自动任务，不属于本项目目标|README为GPL-3.0-or-later（API粗略GPL-3.0），游戏资产排除；排除模拟器运行/资产下载/客户端提取；仅引用其来源线索，不把模拟数值当官方机制|

## 4. 关键源码评审与可复用边界

- **名称优先并非省掉视觉定位。** hongxue ShopReader.ReadAsync 用控件/文字行约束名称带、卡边间距复查缺失槽；MatchNames先按完整目录消解长名重叠再筛目标。其测试包含四槽、重复卡、多分辨率和未跟踪长名的后缀误命中。可借鉴测试设计；当前自有人工卡框尚未实现自动布局。文字算法仍须像素ROI与场景有效性。
- **不直接搬纠错表。** MaaAutoReverse、hongxue包含特定字符替换与候选匹配；这些可能把未知类推成已知类。自有原型暂只做NFKC/空白规范化和完全匹配，保留原文、未知、负例及拒识。Windows OCR无置信值则null；MaaOcrEngine源码的解析未把score写入其OcrTextResult，复用时不可假定上层已携带置信。
- **稳定显示与事实有效性分开。** hongxue ShopStateStabilizer允许连续漏检宽限；不能单独满足本项目疑似刷新立即撤销要求，也不能据一个函数断言其整个应用违规。scrcpy/frameRelay/DXcam解决帧交付，不解决本项目epoch/view/domain revision/显示再次校验。只保留必要的薄契约层自研。
- **识别可以脱离控制。** hongxue MaaOcrEngine使用外部编码图像 AppendRecognition，并构造不执行动作的NullController，证明离线调用思路可查；不代表运行整个项目无输入。I0候选仅允许本地授权图片，不连接控制器或执行外部任务。
- **版本和主题必须实证。** 仓库声称支持规程不能证明适配用户这一帧；本地game_version仍null，主题/缩放与不同卡数尚缺样本。不下载现成游戏模板以绕过素材授权。

## 5. 实验及依赖审批清单

|优先级/实验|准备和输出|当前状态/所需授权|
|---|---|---|
|P0 保留现有基线|WGC短采集、Windows OCR与22条测试结果归档，补全报告0004|已执行；无新安装；不得以单图5/5认作独立准确率|
|P1 OCR现成库对照|先锁定RapidOCR发布包、全套Windows cp314轮子、ORT CPU及中文det/rec/字典；禁自动下载；同图/同ROI/同裁剪比较，然后独立会话测试|依赖安装/模型下载未批准；包hash、大小和所有传递许可未齐，尚不能提交可执行安装申请|
|P1 离线MaaFramework对照|固定稳定发布版与模型；只读图像入口；完成LGPL实际集成审查|未批准；不以分进程规避许可；与RapidOCR至少选两个可运行候选或记录实证排除|
|P2 WGC封装对照|windows-capture首选研究，DXcam窗口能力/monitor隐私审查；同HWND/场景/退出矩阵比较|未安装、Not Run；保持WGC主/ADB备；不先装Rust|
|P2 真实样本与回放|同一数据集比较误报/漏报/覆盖/卡数/未知/冻结/弹窗；独立录像分组|既有少量采集授权有效；需用户手动产生代表性场景，不自动刷新|
|P3 ADB/scrcpy|只读发现及截图，scrcpy --no-control，明确设备临时服务/清理与解码|独立批准前Blocked；未自行启ADB或修改模拟器|

所有新增依赖限定 D:\PRTS-Copilot\.venv，包缓存 .cache\pip，模型 models\i0，实验输出 private\i0、reports\I0。正式安装申请必须再列确切版本、官方包URL、每包SHA256/字节数、传递依赖、许可证、离线安装命令与回滚；本表是准备任务，不是安装许可或锁文件。当前新增安装为0。

同条件实验：固定图片SHA/ROI、单批与整名称带分别比较；记录冷启动和常驻热推理（10次预热、建议100次测量，单图重复仅用于延迟）；P50/P95/P99/max/N、CPU/RAM、输出一致性。准确率必须独立真实样本，不用重复同图扩大分母。识别优先级先正确性与拒识，再看覆盖、负载、延迟。采集对照区分读回率/新内容帧率/游戏FPS。作者性能一律不入本机通过证据。

## 6. 门禁检查与未决项

|T00-A00-R检查|结果|证据|
|---|---|---|
|种子、中文/英文与Topic扩展搜索|Pass|本报告§1、14仓库机器清单|
|商店/通用识别/采集/调度各至少两候选及最小基线|Pass|§2–4|
|固定版本、源码/测试、维护/Issue/Release、许可|Pass（有限静态范围）|62文件清单；无测试或未审部分明确标出，不等于运行测试|
|分类、选型理由、审批与实测计划|Pass|§3–5、ADR-I0-004、WORKFLOW.md|
|真正第三方安装及本机比较|Not Run|属于A01/A03/A04后续，不伪装本门禁性能结果|

静态调研已足以允许当前I0低风险设计/薄适配工作继续；**引入第三方仍受安装/许可审批，真实识别门禁仍缺独立样本、拒识和回放。** 后续若拟复用未审文件/模型/另一发布版，先补该对象审查，不继承本表的通过结论。I1–I7无实施授权。

## 2026-11-27 动态 ROI 与混合识别复核

T00-A00-R-R01。关键词 `MaaAssistantArknights avatar AvatarAnalyzer BattleImageAnalyzer`、`MaaFramework TemplateMatcher FeatureMatcher ORB ROI`、`Arknights Stronghold shop recognition`。重读固定提交源码与许可，检查两份递归树均未截断，纠正旧文件定位。功能与发布/维护状态沿用前文已固定证据。此次只读源，未下载外部图像、模型或发行包。

|固定提交与位置|原理及素材|复用边界|
|---|---|---|
|[MaaAutoReverse d245c31](https://github.com/Ancientea/MaaAutoReverse/blob/d245c31e2483942c3765c2e7538a8beceba990c2/autoreverse/engine.py#L124)：`_split_into_six_regions`、`has_image_changed`、`wait_for_stability`、`run_ocr`|已知区域等分六槽，局部缩成64×64后做平均绝对差，稳定后调用OCR。依赖商店截图与OCR资源，六槽假设不覆盖本项目可变卡数。均值对小区域变化可能欠敏感，属推断。|目录及既有元数据未见明确许可。只比对行为和设计，不复制实现、词表、图片或运行自动操作。|
|[MAA 1360106 BattlefieldMatcher](https://github.com/MaaAssistantArknights/MaaAssistantArknights/blob/13601068365fae3398e6ddc1edcd54b5333b1a65/src/MaaCore/Vision/Battle/BattlefieldMatcher.cpp#L76)、[BattleHelper](https://github.com/MaaAssistantArknights/MaaAssistantArknights/blob/13601068365fae3398e6ddc1edcd54b5333b1a65/src/MaaCore/Task/BattleHelper.cpp#L106)、`src/MaaCore/Config/Miscellaneous/AvatarCacheManager.cpp`、`src/MaaCore/Vision/Matcher.cpp`|先从部署标志定位，再偏移裁剪职业图标和头像。角色分组检索头像缓存并使用模板分数、冷却遮罩等配置；模板库与任务ROI参数都是依赖。稳定标记和身份信号分离适合本轮测试设计，部署卡与卫戍商店画面不同。|AGPL-3.0及README额外条款，图标/头像另查权利。只用设计证据，不运行BattleHelper控制链，不导入画像、任务JSON或源码。|
|[MaaFramework 366b553 TemplateMatcher](https://github.com/MaaXYZ/MaaFramework/blob/366b5535a636283bba474afca0db974e4d91432e/source/MaaFramework/Vision/TemplateMatcher.cpp)、[FeatureMatcher](https://github.com/MaaXYZ/MaaFramework/blob/366b5535a636283bba474afca0db974e4d91432e/source/MaaFramework/Vision/FeatureMatcher.cpp)、[Recognizer](https://github.com/MaaXYZ/MaaFramework/blob/366b5535a636283bba474afca0db974e4d91432e/source/MaaFramework/Task/Component/Recognizer.cpp#L534)、`source/MaaFramework/Task/Context.cpp` 和 `PipelineTask.cpp`|模板：裁剪ROI、可选遮罩OpenCV匹配与候选分数。特征：局部描述子、KNN比率、RANSAC单应定位；I0用更窄的像素等比假设并单独计几何内点。ROI可引用前序或命名锚点，无结果则拒绝；`run_recognition_direct`接受指定图片。Pipeline调度包含执行路径，不能替代项目的最新帧合约。|LGPL-3.0，离线调用仅设计参考，后续接入另批。复用此前安装的OpenCV公共API，本次不装MaaFramework。|
|[hongxue 217c5c8 ShopReader](https://github.com/bingyunhe/hongxue-stronghold-companion/blob/217c5c8951efea3f94b39a478d12ca539d61f325/src/ASPAssistant.Core/Services/ShopReader.cs)、`src/ASPAssistant.Tests/Services/ShopReaderTests.cs`|下部OCR定位收起控件及名称行，重复纵边缘估槽位间距，复查遗漏槽。测试覆盖缩放、空槽、重名与非商店。依赖可见控件、OCR及目录；不会证明本工具的实际精度。|Apache-2.0声明、LICENSE.upstream及NOTICE并存，游戏裁剪和模型权利另查。仅设计与用例参考。|

初步对比：固定分区是低成本基准，面对槽位数变化风险高；OCR定位控件加卡缘可自适应，但冷/热成本需实测；先做OpenCV本地双锚点和重复边界，无有效锚点拒绝。只读预研将比较标准化同ROI的模板与ORB，按唯一人工核验身份打标签。未取得独立模板集前，同图对照只证明算法可用性。此次未执行任何外部项目，本机独立原型实测见报告0008。
