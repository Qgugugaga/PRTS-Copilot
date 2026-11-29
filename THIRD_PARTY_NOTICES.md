# I0 第三方候选与许可索引

2026-11-27。范围：DEP-I0-001下载的21个固定wheel，已按DEP-I0-002限定审批安装至D:\PRTS-Copilot\.venv-i0-ocr，用于I0本机CPU实验。未来分发包的完整版权、LICENSE、NOTICE及源码提供材料仍待专项审查。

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

项目负责人在DEP-I0-002审批中确认了LGPL/GPL等条件下的本机使用。21个wheel照原样安装，保留原始动态库和声明。实际版本见reports/I0/install-step-04.log，包含创建环境时随解释器引导的pip25.2。未来EXE分发须审查LGPL对应源码和替换、重新链接及修改调试权利、MPL覆盖文件源码提供、GCC运行时例外适用前提，并保留版权和NOTICE。当前许可确认仅覆盖本机I0实验。

安装后逐字节验证 `wheel-audit-0001.json` 索引的34个许可文件，全部SHA256一致，结果见 `ocr-benchmark-0001.json`。内嵌字典派生自已批准的识别ONNX，实验副本留在私人目录，文件哈希在报告索引中。

2026-11-28 第三轮图库仅复用已批准依赖及授权本机实拍画面。外部标准/卫戍专属头像、原作数据库与Wiki整理分别审查，未纳入实验或分发物。PresentMon v2.3.1 MIT CLI在PERF-I0-001条件批准下下载核验，Intel签名Valid，并于普通用户短时冒烟。固定源码LICENSE与依赖边界见 `reports/I0/round3_collection_request.md`，实际签名和哈希见perf-i0-001证据。程序保留在D盘缓存，不作为产品依赖或发行物。CapFrameX和MSI未取用。素材来源及独立权利核查见 `reports/I0/operator_asset_audit.md`。

官方 [THIRD_PARTY.txt](https://github.com/GameTechDev/PresentMon/blob/717c5bf14e80a4a06b70cd16415ae8d40a7ce201/THIRD_PARTY.txt) 与 `LICENSE.txt` 保存在 `.cache/i0-tools/PERF-I0-001`，源blob及静态导入证据见报告0009。完整第三方声明和导入检查晚于冒烟，已记录DEF-I0-R3-02并将许可完整性加入未来入口前置条件。

仍未完成：所有捆绑资产逐对象权利/原生构建供应链及最终分发材料审查；不将静态完整性当作无漏洞保证。开源选型来源与排除项见reports/I0/oss_survey.md、oss_candidates.json；无许可候选没有代码/素材复用。

2026-11-28 第四轮复核：PERF-I0-001 固定二进制与两份许可哈希通过只读核验，缺失及篡改许可会被启动前门控拒绝。未运行 PresentMon、未开启 ETW；原 0009 冒烟与 DEF-I0-R3-02 证据保留。未引入新组件、模型、数据或外部图像。新原型仍限 DEP-I0-002 开源组件以及用户批准的 D 盘私有素材。

2026-11-28 最终收敛：最小在线探针沿用 WGC/Windows SDK 与已审 OpenCV 及本机图库；原画标注复用已安装的 Python Tk/Pillow，不引入第三方发行物。PresentMon 未运行，0010 的前置许可通过与历史冒烟失败留档。数据、代码、攻略、模型、游戏图片使用权分别登记，最终发行权复核为 CR-I0-004 待裁事项。

2026-11-28 定向修复继续沿用既有 WGC/SDK、OpenCV、Python/Tk/Pillow 和私有授权画面，无新依赖或第三方素材。I7 按 CR004-6 核发行与分发权，本机试验许可和 I2 数据入场权仍各自审核。

## I1-A 候选第三方审查

[调研](reports/I1/oss_survey.md) 和 [DEP-I1-001](reports/I1/DEP-I1-001.md) 记录候选版本、许可证及原生随包义务。I1 没有引入新组件。Psycopg LGPL 条件与 EDB/Win32 运行时分别审核，先锁包/签名/闭包后审批。已批准 I0 许可归档。

2026-11-28，A 批取得官方候选原包，仅静态检查。原文保留在未修改原包中。`D:\PRTS-Copilot\.cache\i1\DEP-I1-001\metadata` 中逐包索引记录实际许可和 NOTICE 的路径及摘要，原包位置、完整性和缓存计量另见机器证据。 [执行报告](reports/I1/DEP-I1-001-A.md) · [机器证据](reports/I1/DEP-I1-001-A-evidence.json)

|审计候选|许可及后续核验|本地证据|
|---|---|---|
|Rust/Cargo/std 1.95.0|Rust/Cargo 双许可 MIT OR Apache-2.0，组件自身和随包版权等按实际归档保留，原生运行时条目在 B 的目标选择后复核。|`native-audit.json`、Rust 签名清单|
|Tauri 2.12.7、Windows / WebView2 bindings|Tauri 主库 MIT OR Apache-2.0，传递各 crate 以包内实际许可为准。12 个候选已索引，未覆盖项目全闭包。|`cargo-registry-audit.json`、`cargo-registry-verified.json`|
|React、ReactDOM、类型包、TS、Tauri CLI 和 API|React MIT、TypeScript Apache-2.0，分别留包内版权及 NOTICE。原生 CLI 的 npm registry 签名与原包 SRI 已核，最终运行和发行前需继续验证依赖许可。Vite/Rolldown、模板图标、字体及图片仍待对象级核验，未纳入工程。|`npm-registry-audit.json`、`npm-signature-results.json`|
|Python Core 两个候选|项目许可证、随包许可、wheel 内原生 ABI/依赖按 `METADATA` 和包内正文记录。Psycopg 3.3.4 LGPL-3.0-only，binary 内有 libpq、OpenSSL 及对应版权。保留原始材料，I1 本机采用和未来分发分别送审，分发前审查对应源码、替换/重新链接及许可通知等义务。|`pypi-audit-pe.json`、`i1-core-pure.txt`、`i1-core-binary.txt`|
|EDB PostgreSQL 17.12-2 ZIP|PostgreSQL License。OpenSSL、ICU、其他原生库、VC 运行时等各自随包声明。登记 267 处许可类条目，包括暂不计划部署的 pgAdmin 和嵌入环境。目标部署集与逐组件义务、Authenticode 状态待 B 前置核对。|`native-audit.json`、EDB 原始 ZIP|

## I1 分批执行更新

- B1 项目级 Rust 1.95.0 已直接复制官方组件清单内容，保留 Cargo 的 MIT、Apache 和 THIRD-PARTY 及 Rust COPYRIGHT、标准库和 bundled LLVM 等许可，保存在 `.cache/i1/toolchains/rust-1.95.0-msvc/share/doc`。工具链仅本机用于验证。 [B1](reports/I1/DEP-I1-001-B1.md)
- Windows npm 27 包 SRI 与 ECDSA 签名通过。`@tauri-apps/cli-win32-x64-msvc` 与 Rolldown Windows 绑定未自带许可正文，分别保持同版本父包内 MIT/Apache-2.0 与 MIT 正文。Lightning CSS 1.33.0 及对应原生包为 MPL-2.0，B3 安装禁 prepare，发行前需核覆盖文件的源代码获取方式及对应版权。完整原生依赖传递记录以正式分发审计为准。未采用外部模板图标、图片或字体。 [Tauri CLI 2.12.6](https://github.com/tauri-apps/tauri/releases/tag/tauri-cli-v2.12.6) · [Rolldown 1.2.18](https://github.com/rolldown/rolldown/blob/v1.2.18/LICENSE) · [Lightning CSS 1.33.0](https://github.com/parcel-bundler/lightningcss/blob/v1.33.0/LICENSE) · [逐包索引](reports/I1/B3-npm-win-x64-evidence.json)
- B2 19 wheel 均在原包中有实际许可或版权文件，审计汇总载明逐文本 SHA256。旧锁安全阻塞，I1 仅实际运行现有内置 SQLite。 [B2 许可与安全记录](reports/I1/B2-core-review.json)
- B4 白名单保留 server 许可和命令行工具第三方许可，包含 PostgreSQL、ICU、OpenSSL 及静态记录依赖。Psycopg LGPL 本机采用和发行分别审批，EDB PE 签名链待验证。 [逐文件清单](reports/I1/B4-postgres-whitelist.json) · [B4 申请](reports/I1/DEP-I1-001-B4.md)
- Cargo 目标部分原包逐项保留实际声明和许可文本摘要。`static_vcruntime 3.0.0` 声明 MIT OR Apache-2.0 OR Zlib，Windows 归档路径冲突使其隔离，采用待裁决。 [Cargo 目标证据](reports/I1/B3-cargo-target-partial.json)

## I1 正式桌面构建补证

REVIEW-I1-0002 的关闭、设置、诊断与凭据修复使用原有运行时和 Windows 随系统提供的能力。锁定依赖未变。 [I1 报告](reports/I1/test_report_0003.md)

- `plist 1.3.1` 原包 SHA256 `bd39bc6cdc9355ad1dc5eeedefee696bb35c34caf21768741e81826c0bbd7225`，包内 `LICENCE` SHA256 `5b0ae40d1a35f7ae6591a28e44771240e6a88cb03a66c9189a45b9681639b466`。MIT，Copyright (c) 2015 Edward Barnard，对应 `71c7ce212d8d8ef2060dd3665eb984e82b977648`。保留逐字节原件。许可文件扫描补上英国拼法及大小写变体。 [原包正文](reports/I1/licenses/plist-1.3.1-LICENCE.txt) · [逐包复核](reports/I1/B3-desktop-inputs.json)
- 复扫 233 个 Windows 包。另两个无包内许可文件的既有个案 `alloc-stdlib`、`selectors` 确认为原包缺失，沿用固定 BSD-3-Clause 与 MPL-2.0 补证。三个 WebView2 Rust 包的正文由包内 VCS 固定提交追溯，均为 MIT、Bill Avery 2021。Microsoft 原生 Loader 含独立版权及 SDK 许可。 [执行与许可说明](reports/I1/B3-execution-review.md)
- `serde_with → chrono 0.4.20`、`line-wrap → safemem 0.3.3` 是已批准保留的本机传递依赖维护风险。前者随库的日期类型支持，后者随 plist 的行包装实现。I7 复审维护状态及上游修复，备选为 jiff/time，以及上游更换 line-wrap 或用标准库切片操作替代。发现实际安全公告提前专项处理。 [chrono](https://rustsec.org/advisories/RUSTSEC-2026-0543.html) · [safemem](https://rustsec.org/advisories/RUSTSEC-2023-0081.html)

2026-11-29 专项更新：B2 修补后 wheel 及 B3-NPM 已在 D 盘隔离使用，实际包内许可文件及哈希见审计。`static_vcruntime` 专项限定两个同内容 README，原包包含的 MIT、Apache-2.0、Zlib 正文和全部其他指纹保留。`alloc-stdlib` 补上固定的 BSD 3-Clause 正文，`selectors` 文件头及官方 MPL 2.0 URL 已归档，`plist 1.3.1` 固定版权正文仍待查。B4 依批准实际部署 EDB 白名单、保留 PostgreSQL 和原生库第三方声明，Psycopg LGPL 许可限隔离非分发实验。未来发布许可义务仍需 I7 审查。 [B2 wheel](reports/I1/B2-fix-wheel-evidence.json) · [Cargo](reports/I1/B3-final-cargo-dossier-v2.json) · [B4](reports/I1/DEP-I1-001-B4.md)
