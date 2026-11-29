# B3 Windows 构建执行范围

2026-11-29。适用 `x86_64-pc-windows-msvc` 本机 dev profile，自有入口带 `custom-protocol`、无打包。精确包、features、路径、原包 SHA、入口 SHA 与目标依赖边见 [B3-desktop-inputs.json](B3-desktop-inputs.json)。下列名称按 JSON 内版本适用。对 Windows 宿主和目标分支审查传递路径。生成的代码和应用运行时的网络 API 不属于构建过程中实际执行的调用。

## 32 个构建脚本

|入口|Windows 执行路径、输入输出及边界|
|---|---|
|anyhow、proc-macro2、thiserror|各自的 `build.rs` 使用 `rustc` 版本检查和特性探针。探针源来自包内 `build/`，产物在 `OUT_DIR`，thiserror 同时生成 `private.rs`。环境不提供编译包装器或 bootstrap override。|
|camino、crc32fast、quote|各入口的版本探针走显式 `RUSTC`，解析版本，输出 cfg。|
|cookie|调用 `version_check::supports_feature`，读取固定编译器版本结果并判定是否 nightly。|
|getrandom 0.3.3|AArch64/旧 Windows 编译器检测分支可调固定 `rustc`，这里 x64，输出适用 cfg。|
|getrandom 0.4.3|输出检查 cfg，Windows 无包外可执行调用。|
|crossbeam-utils|包内 `no_atomic.rs` 和 `build-common.rs::convert_custom_linux_target`，常量匹配、目标和 sanitizer cfg，固定目标为 x64 MSVC。|
|icu_properties_data|依赖环境开关作为配置输入，清除 `ICU4X_DATA_DIR`，使用随包数据。|
|indexmap、num-traits|转 `autocfg`。`indexmap` 的 std 路径直接输出，`num-traits` 的表达式经 `AutoCfg::probe_expression` 调固定 rustc，在 `OUT_DIR` 生成探针输出。|
|libc|通过 `rustc_minor_nightly → rustc_version_cmd` 读编译器版本。未设置 `RUSTC_WRAPPER`。FreeBSD 运行探针不进入。|
|muda、parking_lot_core、schemars、serde_json、tray-icon|根据构建 feature、目标、位宽、sanitizer 等环境生成 cfg 或提示，不创建外部任务。Linux 告警不改变该次平台后端。|
|selectors|`phf_codegen::Set::build → phf_generator`，用包内静态 HTML 属性与固定 seed，向 `OUT_DIR` 输出表。|
|serde、serde_core|通过固定 rustc 读取版本，按结构模板写 `OUT_DIR/private.rs` 并输出 cfg。|
|tauri|`define_permissions` 生成内部核心插件权限，`tauri_utils::acl::build::generate_allowed_commands` 处理输出目录。未设置跨项目 ACL 剪裁环境输入。Windows cfg 下不进入 Apple 链接或 Android 文件生成。|
|tauri-runtime、tauri-runtime-wry、tauri-utils、wry|`build.rs` 桌面入口只生成平台/feature 配置，`tauri-utils` 入口为空。wry 的 macOS 链接配置及 Android Kotlin 写入分支未启用。|
|vswhom-sys|`build.rs → cc::Build.cpp(true).file("ext/vswhom.cpp").compile → cc::try_get_compiler、try_get_archiver`。显式固定 `CXX=...\cl.exe`、`AR=...\lib.exe`。编译器探针、源文件和 SDK 头、对象和库限本地。发出 OleAut32/Ole32 链接。静态编译该库不调用其运行时 VS/COM 发现函数。本机资源编译器由 `RC` 固定，避开 `vswhom::VsFindResult::search` 查找分支。|
|web_atoms|`entities.rs` 加随包字符表，`string_cache_codegen::AtomType::write_to`、`phf_codegen` 写生成的 `OUT_DIR` 文件。|
|webview2-com-sys|`output_libs` 从包内复制三架构各三文件至 `OUT_DIR`，`update_rustc_flags` 仅选 x64，链接 advapi32。crate 构建路径只复制，不运行上游仓库单独的 `crates/update-bindings`、NuGet 或运行时安装器。|
|winapi、windows_x86_64_msvc|前者通过包内构建图计算所需模块和 Windows 链接库，后者输出随包 `lib/` 本地搜索路径。|

## 19 个过程宏

|入口|实际编译时输入、调用及产物|
|---|---|
|cssparser-macros、derive_more-impl、displaydoc|`match_byte` 匹配、固定 features 的 Add/AddAssign、从文档属性构造 Display，走 syn/quote/proc-macro2，产出 token。对 derive_more 的可选 MSRV 边检查无本次宏执行中的版本探针调用。|
|darling_macro、serde_with_macros|`darling_core` 提取传入 derive 元数据；`serde_as`、`apply` 等修改或展开属性。解析及生成只用编译器 token 与本地 Rust 算法。|
|phf_macros|常量表达式解析后调用 `phf_generator::generate_hash`，构建固定种子的静态表 token。|
|schemars_derive、serde_derive、serde_repr|schema/serde 属性解析、容器检查和类型表达式生成。正则语法解析为编译期字符串处理，不打开外部资源。|
|serialize-to-javascript-impl|模板及默认模板 token 生成。生成的 include 指令由 rustc 读取应用或库自身固定资源，宏没有网络读取。|
|tauri-macros|`command → command::wrapper`、`generate_handler → command::handler` 生成 IPC 命令。可选 ACL 读取开关未设置。`generate_context → tauri_codegen::get_config/context_codegen → EmbeddedAssets` 从本工程配置、图标、ACL 输出及本地 dist 读取，压缩和写入 `OUT_DIR`，生成固定资源索引。配置只指向本地 dist。macOS/Android 处理、远程 devUrl、追加配置和 isolation pattern 均未启用。若上游内联图像宏调用则仅解析固定本地路径。|
|thiserror-impl、time-macros|错误 derive 解析字段、格式化宏解析字面量和日期时间，均生成 token。|
|webview2-com-macros、windows-implement、windows-interface|解析接口、回调与类型签名，生成 COM 接口或包装 token。宏执行不调用 COM；windows-implement 调 rustfmt 的模块仅 `cfg(test)`。|
|yoke-derive、zerofrom-derive、zerovec-derive|生命周期与字段访问、synstructure 及 ULE 转换类型生成。只处理入参语法树与生成 token。|

## 自有构建及传递原生调用

`build.rs → tauri_build::try_build → tauri_utils::config::parse::read_from` 读取固定配置和 root Cargo manifest；ACL 读取能力文件、生成本地 schema 和 `OUT_DIR` 权限文件。 `WindowsResource::compile → embed_resource::compile → windows_msvc::ResourceCompiler::compile_resource` 生成 `resource.rc` 后调用显式固定 SDK `rc.exe`，并回传生成资源链接参数。对 `cc` 固定绝对编译和归档工具。Rust 链接使用显式 `link.exe`，SDK 与 VC 头和链接库由 B1 同一目录提供。禁用静态 VC 重选与 WebView2 安装；不存在 externalBin、bundle resources、前后置命令、前端开发服务器、可执行 runner 或平台覆盖。Cargo 离线与默认文件/网络沙箱同时生效。以 Cargo 直接调用固定 build.rs 和 `generate_context!`，绕开 CLI 的安装包及前置命令路径。 [Tauri CLI](https://v2.tauri.app/reference/cli/)

WebView2 Rust 许可来源由包内 VCS 提交绑定。两个 0.39.1 包使用 `edc2caf`，宏 0.8.1 使用 `dffa41a`，正文均 MIT，版权 Bill Avery 2021。原生 Loader 用单独条款。固定上游更新源码把 Loader 与 Microsoft SDK `1.0.3800.47` 关联，x64 DLL 资源含该版本与 Microsoft 著作权，本机签名验证 Valid（证书指纹 `3C9202BAFACBF9B5E3F1F1AC732C6BF4F98B4F27`）。静态库和导入库按 crate 的确切发行原包 SHA 带入。此次使用现有运行时，发行复制条件归 I7。 [对应 MIT 正文](https://raw.githubusercontent.com/wravery/webview2-rs/edc2caf886175ccaebe86078c9cfe1ae2a187328/LICENSE) · [对应宏 MIT 正文](https://raw.githubusercontent.com/wravery/webview2-rs/dffa41a8a46d3f5565eefbff2de57d38d399f158/LICENSE) · [上游 SDK 版本](https://raw.githubusercontent.com/wravery/webview2-rs/edc2caf886175ccaebe86078c9cfe1ae2a187328/crates/update-bindings/src/main.rs) · [Microsoft 许可条款](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3800.47/License)

截至本轮可查官方索引，近期条目对目标包的两个匹配是 `url` 和 `cookie`，冻结版本 2.5.9、0.18.3 分别已达到公告所列修复下限。固定完整 RustSec 快照 1,566 条对现有 Windows 图只命中既有两项停止维护，未放行其他异常。 [当前官方列表](https://rustsec.org/advisories/) · [url 公告](https://rustsec.org/advisories/RUSTSEC-2026-0592.html) · [cookie 公告](https://rustsec.org/advisories/RUSTSEC-2026-0594.html)
