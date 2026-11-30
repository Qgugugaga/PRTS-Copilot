# 软件结构设计说明书

**PRTS-SAD | 文档 1.1 | 需求基线 V0.6 · CR-I0-004 | 2026-11-28**

I1 桌面宿主、Core 和 PostgreSQL 的实际模块连接见 [I1 设计](process/I1/DESIGN.md)。各阶段交付见 [项目状态](process/STATUS.md)。

# 1. 总体结构与边界
采用同机模块化单体核心 + 独立感知进程 + 持久化数据库。单 EXE 用户入口，不提供独立 Web 端；React 仅用于 Tauri 内部界面。架构以业务模块分离为主，不将每个引擎拆成微服务。
## 1.1 逻辑数据流
雷电模拟器 → WGC / ADB → Perception（场景、变化检测、识别）→ State Hub（观察融合、版本）→ Core（快路径 / 战略路径）→ Desktop（图像文字）。
公开资料 → Intelligence（采集、校验、审核）→ 版本化数据库 → Core 内存索引；个人配置与对局档案通过 Core 持久化。可选 AI 仅接收攻略或用户主动请求所需最小数据。
## 1.2 物理部署与责任
|模块/进程|责任与接口|
|---|---|
|Desktop / Launcher|Tauri + React/TS；本机进程生命周期、UI、健康状态、快捷键；不直接写主库。|
|Perception|Rust/WGC+D3D11，OpenCV/ONNX 等候选；捕获和识别独立线程/任务；提供结构化观察与关键帧索引。|
|Core|Python/FastAPI、Pydantic；唯一权威状态写入者；规则、经济、盟约、阵容、配装、战略模块；受控工作进程。|
|Database|PostgreSQL 主库（建议方案）；SQLite 只读兼容快照及降级缓存；单写入协调、事务与迁移。|
|Intelligence|按需后台进程；抓取、解析、验证、预计算、候选发布；不得直接写正式规则。|
|Fallback|不依赖 Core 进程的轻量规则/缓存服务，随感知或启动器运行；禁止并发改写主状态。|
## 1.3 技术选择与升级策略
Python 优先验证算法；仅经性能剖析证明必要时引入 Rust/PyO3。I0 实测基础识别候选，完整数字与正式识别在 I5 确定；scrcpy 的实机对比归 I5。主库部署方案在 I1 验证 16 GB 设备开销，若不能满足门禁，可提出改用 SQLite 主库的变更，不自动替换。

---

# 2. 数据结构与版本管理
|逻辑域|关键实体 / 关系|
|---|---|
|game / protocol|operator、skill、module、pact、weapon、strategy_item、enemy、map；稳定 ID + 版本引用；干员与盟约多对多。|
|rules|rule_id、trigger、condition、effect、版本、测试引用；只允许白名单规则运算。|
|strategy|guide、source、strategy_seed、role_requirement、substitute、stage_rule、evidence；攻略关联实体 ID。|
|profile|profile_id、operator_id、owned_state、actual_loadout、recommended_loadout、preset、revision；实际和推荐分开。|
|match|match_id、mode、player/view_id、event、state_snapshot、recommendation、frame_ref；时间与数据版本。|
|recognition|asset_hash、class_id、theme、resolution、model_version、source、license、benchmark。|
|intelligence / system|source_revision、update_candidate、validation、review、release_manifest、job、schema_version。|
## 2.1 数据一致性
主键使用稳定 ID，不使用中文名。定义表按版本保存，个人配置独立；每场对局固定 game/rule/strategy/recognition/evaluation 兼容版本。规则变更与数据库迁移分开管理。每次发布生成 manifest、哈希、来源及兼容性信息；更新事务完成后切换活动指针。若游戏强制变更，暂停不兼容建议。
## 2.2 存储与缓存
内存：对局状态、规则索引、干员条件价值；缓存键包含版本与依赖修订号。SQLite：最后有效规则快照、基础数据及降级建议；原子替换快照。PostgreSQL：正式知识、个人数据、档案。文件库：图片、模型、原始资料、关键帧，数据库保存哈希/路径索引。建议关键画面保留 90 天、5 GB 上限，可调整，收藏不自动清除。
## 2.3 文件与安全
建议 D:\PRTS-Copilot\ 下划分 app、data、assets、models、logs、backup；允许自定义。不覆盖既有目录，写入失败明确报错。凭据存 Windows 凭据存储；本机接口仅监听 127.0.0.1，随机会话凭据、来源校验、输入限额；不对外监听。备份主库、个人配置、版本清单；恢复前校验哈希并试运行。

---

# 3. 接口、并发与可靠性
## 3.1 本机接口草案（I1 锁定协议）
|接口|契约|
|---|---|
|GET /health|各服务状态、版本、降级原因；不返回凭据。|
|POST /observations|来源、capture_epoch、frame_id、时间、视角、字段、置信度、证据；幂等键去重。|
|GET /matches/current|当前状态快照、分域 revision、有效性及版本。|
|WS /events|状态/建议更新与失效通知；断连后重新请求快照。|
|POST /profile/import|校验 schema、ID、配置合法性；预览冲突后事务提交。|
|POST /strategy/preferences|目标与锁定设置；乐观并发 revision 校验。|
|POST /updates/review|审核结果、候选版本、操作者、理由；发布前验证。|
## 3.2 运行机制
感知服务单独采集，最新帧邮箱有界；历史补全队列有界且低优先级。状态中心序列化提交，依据 epoch、帧序号、域修订号拒绝乱序结果。快路径与完整搜索独立，完成时二次校验依赖。计算服务控制工作进程数；实时优先于情报更新/索引重建；数据库不在快路径反复查询。
## 3.3 故障与降级
断网/AI 失败：正常本地计算。数据库不可用：继续已加载的兼容快照，持久化暂不可用则明确提示。Core 异常：启动器有限重试，Fallback 依据当前可确认状态提供基础指导；恢复时重新同步，不盲目合并历史。捕获黑屏/窗口最小化：撤销具体建议，等待恢复或使用备用源。异常关闭：保存可确认状态，恢复时匹配场景，无法匹配由玩家确认新局/续局。
## 3.4 仓库和扩展边界
apps/desktop；services/{perception,core,intelligence}；engine/{rules,economy,pact,composition,equipment,strategy,fast_path,fallback}；protocols/；database/；data_pipeline/；resources/；configs/；tests/；benchmarks/；docs/；deployment/。不建立 Web、APK、战斗模拟、站位和声音模块。
详细算法见 PRTS-SDD；阶段验收见 PRTS-STR；变更、版本标签与交付见 PRTS-SDP。

## I0 评审记录索引（非规范性）

WGC、快路径和多分辨率候选在 I0 单独登记。早期独立录像的定位阻塞保留在预研记录中，修订后的门禁结果见 [I0 结项](../reports/I0/CLOSEOUT.md)。

## 文档 1.1 裁决记录

WGC 主、ADB 备和 scrcpy 评估设计保持。I0 验证最小真机数据流；I2 核合法数据，I5 核全链路与可信性能，I7 核发行。

## I0 已签收状态（2026-11-28）

V3 与 WGC 窄场景原型有通过证据。基础框架设计及数据库部署的验收见 [I1 结项](../reports/I1/CLOSEOUT.md)。
