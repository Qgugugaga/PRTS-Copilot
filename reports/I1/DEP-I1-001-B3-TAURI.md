# DEP-I1-001-B3 · Windows Tauri 构建审批准备件

2026-11-29（Asia/Shanghai）。**PENDING_USER_APPROVAL**。当前提交供审核。`plist 1.3.1` 的同版本版权正文仍待补证，51 个执行入口须以实际源码及传递调用边界核对后获批。目前准入仅包括 B3-NPM 与 Cargo 静态解析。

## 固定输入

- Windows `x86_64-pc-windows-msvc`，Rust/Cargo 1.95.0、MSVC 14.16、SDK 10.0.17763.0，以及现有 WebView2。Windows 目标保留 Tauri 默认 features 并启用 `custom-protocol`。锁 `3906b11adfcd513ddc3662c8a7738c857a7a5e979e2767c5374abfe22bde4cd2`。 [Cargo 目标和原包](B3-final-cargo-dossier-v2.json)
- 项目 Cargo 锁共 417 个注册表条目。实际 Windows 闭包 233 个第三方包，相应 Cargo 原包已校验并备于离线 cache。184 个仅留在全平台锁中。Windows 图含 228 个 normal 关系的包、11 个 build 关系的包，二者可重叠，未引入项目 dev 依赖。32 个 `custom-build`、19 个 `proc-macro` 入口都已记录源码路径及 SHA256，并按进程、文件、链接和网络线索静态筛查。没有执行入口。
- `static_vcruntime 3.0.0` 保留官方原包及校验。Cargo 实际原生展开的 11 个文件与受控展开逐项一致，两个同内容的 README 在 Windows 合为同一实体。Cargo 原锁未改，未加本地 patch。 [定向审批证据](B3-CARGO-S01-evidence.json)
- 默认和 `custom-protocol` 两次离线 `cargo metadata` 均为 234 个节点（含应用），3 项 features 有差异。记录 WebView2 和 Windows MSVC 原生 `.lib` 文件，实际链接待试。已声明的最高 MSRV 1.90，另有 41 项无声明。 [目标差异与原生文件](B3-cargo-profiles.json)
- RustSec `3eebb903ba6c43f60c57dc0e15fa61eef06231d1` 的 1,566 条记录匹配 Windows 图。命中的 `chrono 0.4.20` 与 `safemem 0.3.3` 是停止维护公告，分别来自 `serde_with` 和 `line-wrap`。保留锁版本供裁决，未擅自升级。Windows 实际构建验证后才可判定兼容性。 [chrono 公告](https://rustsec.org/advisories/RUSTSEC-2026-0543.html) · [safemem 公告](https://rustsec.org/advisories/RUSTSEC-2023-0081.html)
- `alloc-stdlib 0.3.0` 取固定上游提交 BSD-3-Clause 正文。`selectors 0.38.0` 的原包源码明确指向 MPL 2.0，归档 Mozilla 官方正文并保留涉及文件。`plist 1.3.1` 的原包 manifest 声明 MIT，固定提交和发布标签的候选路径返回 404。正式采用前补证版权正文或提议切换经审核的兼容候选。 [许可与执行清单](B3-final-cargo-dossier-v2.json)

## 待审批的执行与验收边界

申请条件满足后，在 D 盘隔离路径创建 Rust 桌面宿主与最小能力配置，复用现有 Vite `dist`。候选命令为 `& .\node_modules\.bin\tauri.cmd build --debug --no-bundle --target x86_64-pc-windows-msvc -- --locked --offline`。由本机已有 MSVC/SDK 参与链接，候选包仅从已审 registry cache 读取。先确认实际 CLI 的 runner 参数和缓存只读边界，守住 localhost、默认无任意 shell/文件/网络能力，并核输出的 AMD64 PE、启动、窗口关闭和工作台展示。禁止捆绑安装器、发布、系统修改、新依赖及跨增量工作。

空间已测基础部分为 Cargo 临时源码 284,438,038 B、Windows 归档 38,791,753 B 与前端 `node_modules` 88,683,260 B。链接和 Rust `target` 峰值无法用静态资料实测。申请候选上限保留为 **4 GiB**，用于一份项目级 debug `target`、链接临时目录、WebView2 资源编译和本机构建诊断。release 与完整并行缓存延期。启用资源护栏，超限停止，保留日志。B3 首次失败按实测定位兼容性原因，再决定是否另申 MSVC 或 SDK。回滚只及确切自有构建物与临时目录，保留候选锁、核验材料及原包。
