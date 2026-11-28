# I0 干员头像与身份素材审计

2026-11-28（Asia/Shanghai），T00-A00-R-R02。搜索 GitHub 与 PRTS「卫戍协议 规程 干员 等阶 招募」「Arknights operator avatar char id character_table」「Stronghold Protocol shop portrait」。核对既有审计及固定版本的源码、目录元数据、许可说明。网络只读取公开文本和目录元数据，未取外部二进制图像、模型、数据库包或执行更新脚本。结论分为可用于本机验证、仅引用、以及待许可或待独立比对。

|来源和固定版本|具体位置、格式、尺寸或缺失|身份、赛季与维护|权利与本轮决定|
|---|---|---|---|
|本机授权可见画面，原始哈希见报告0008和0009|`private/i0/shop-*/first.bmp`，32位BMP，3840×2077或1316×774。V2自动卡框后对头像部分裁剪并归一至128×128灰度|人工名称经本地确认或来源校核后分配I0 UUIDv5，游戏ID未知仍空。三会话仅代表其可见商店，版本、主题与赛季适用未经逐帧确认。适合受控重复采集并随SHA固定版本|A类正式纳入本地试验。原图、裁剪、带名称的索引只留D盘私有路径。游戏素材、发布和对外分享许可未由采集授权覆盖|
|[MaaAutoReverse d245c31](https://github.com/Ancientea/MaaAutoReverse/tree/d245c31e2483942c3765c2e7538a8beceba990c2)|`autoreverse/engine.py`、`resource/autoreverse_bundle`。六区裁剪及OCR；未找到带稳定ID和权利说明的商店头像库。素材尺寸无证据|OCR名及固定区域配置，赛季适用性未知。暂无证据证明可用其目录持续更新图库|未找到明确源码许可。只读设计参考；不取模板/模型，不运行自动操作|
|[MAA 1360106](https://github.com/MaaAssistantArknights/MaaAssistantArknights/tree/13601068365fae3398e6ddc1edcd54b5333b1a65)|`src/MaaCore/Config/Miscellaneous/AvatarCacheManager.cpp`、`src/MaaCore/Task/BattleHelper.cpp`、`resource/template/Battle/`。可加载部署头像矩阵、职业分组、尺寸校验与缓存，图片尺寸依任务；未认定仓库带卫戍协议专属索引|以名字/职业找部署头像；颜色遮罩和缓存优先；不是当前赛季商店名单。游戏UI变动后需复测替换|AGPL-3.0源码及额外条款另审。头像、图标、运行时缓存、模型各自审权，仅参考索引设计|
|[MaaFramework 366b553](https://github.com/MaaXYZ/MaaFramework/tree/366b5535a636283bba474afca0db974e4d91432e)|`source/MaaFramework/Vision/TemplateMatcher.cpp`、`FeatureMatcher.cpp`、`Task/Component/Recognizer.cpp`。图片模板由资源包提供，框大小和覆盖依赖任务，不提供该模式的稳定ID图库|通用算法与资源目录，版本和权利由调用方登记。无本季专属数据证据|LGPL-3.0及传递依赖另审；不安装，继续使用已批准OpenCV|
|[ArknightsResource 53d2ac2](https://github.com/fexli/ArknightsResource/tree/53d2ac251329a54d714dec3b0b6fbdbedef1df17)|`avatar/DEFAULT`、`avatar/ASSISTANT`、`charpor`、`charpack`。默认头像、助理头像、半身/立绘分开。目录与README已核，二进制尺寸/缺图数未取证|ArkResourceAutoUpdateBot支持随版本取证，但仓库可重写、来源版本需固定。本季商店专用裁剪与标准头像像素关系未测|README明示原图归鹰角且作为研究目录，仓库说明不等于原作权利人转授权。B未获外部素材权限，Blocked|
|[ArknightsGameResource 8eefb79](https://github.com/yuanyan3060/ArknightsGameResource/tree/8eefb793b1c03963493f235504f7bace33ddf30c)|`avatar/*.png` 含`char_*`、NPC以及变体，目录接口只返回1000项，不据此称总数。`version`是维护入口，图片未读取、尺寸未核|游戏资源名作为ID线索，头像形态及序列招募适用性未知，需按版本/皮肤建立映射|仓库公开可见，不构成素材授权。只保留元数据和链接，B Blocked|
|[ArknightsGamedata 4cf0cdf](https://github.com/ArknightsAssets/ArknightsGamedata/tree/4cf0cdfdfa28e2b30c0c7c87b271073fcb7ec062)|`cn/gamedata/excel/character_table.json`及技能/模组/皮肤表为参考入口，JSON与`fbs_version.txt`。本轮仅读README/版本和目录，未导入各表|角色表键及名称可作为游戏ID映射候选；FBS版本和Git commit用于固定，README称以GitHub Actions更新。不能推出卫戍招募名单|提取程序与原始数据库权利分开。未取得数据库再分发权；不运行下载/提取流程、不接触客户端文件|
|[ak-sweep c64e619](https://github.com/dazauzai/ak-sweep/tree/c64e619ea1d24fbcae3d5e40afce75c273aa9f6a)|`data.js`、`gamedb.js`、`img/`。对固定的`window.SWEEP_DATA` JSON字面量做只读元数据解析，143条operators、26条bonds。运营名称、`tier/bonds/trait*/avatar`，无独立角色ID/版本字段，`meta`为空。未取图片尺寸|候选目录验证等阶、盟约及名称字段；143是源条目数，非真实本季全部可招募名额，无自动升级承诺|MIT仅自有代码，Wiki整理与客户端原始数据/头像另列。单条出处核对，不入库图片与整表。C Blocked|
|[Arknights-alliance-tool d3b364e](https://github.com/yeyeye613/Arknights-alliance-tool/tree/d3b364e2868e563b995147aa28a7d639c7e41048)|`frontend/public/resource/image/`、`frontend/src/data/`，第三方声明称415个混合图标/头像，不是415个干员。未核各尺寸|目录与版本化规则适合核对名称来源，真实商店头像未对比。可作两来源交叉核验的线索|THIRD-PARTY.md拆分MIT代码、原作图像/数据和CC BY-NC-SA整理，未取得原作权利人明示许可。C Blocked|
|[Stronghold-Protocol 55f528e](https://github.com/sganggs/Stronghold-Protocol/blob/55f528e9fc4872388360ee85e13eca8594856204/docs/ASSETS.md)|`data/assets.json`、`tools/fetch-assets.mjs`、`docs/ASSETS.md`。上游头像映射`charId.png`/`charId_2.png`，另列立绘/Spine，未读二进制尺寸|资产manifest、按ID和变体映射、缺失报告和缓存写入可参考。模拟器资产映射不是原游戏商店真值|GPL-3.0-or-later代码，下载的游戏素材另列。本轮只读设计，不运行、拉取或转发|
|[sp-guide e78f4a8](https://github.com/mario02222227/sp-guide/blob/e78f4a8f9ad7ed54ec58fc77b7148092d226f505/NOTICE.md)|`assets/`、`assets-embed.js`、`data/stronghold.js`、`data/roster-prts.js`。界面渲染尺寸是布局参数，原图尺寸未核|带名单、技能、模组、盟约、地图和手动出处说明，聚合来源适合查冲突，不能用其条目总数认定官方卡池|MIT、GPL、CC BY-NC-SA与游戏素材明确分列。原作头像明确非授权引用，C Blocked|
|[PRTS规程](https://prts.wiki/w/卫戍协议·规程)，页面自报oldid=452883，末编11-27 19:46|干员表、等阶、装备/策略和协议记录链接，含嵌套表格及媒体。页面阅读可用，固定页与历史读取受限，头像尺寸未核|可核个别名称和等阶类别；游戏排序、盟约例外和时点保持待核。未来限量按oldid和署名维护，待许可和接入批准|页脚排除原作图片、音频、动画及原文，其他内容另适用CC BY-NC-SA 4.0。链接及手工出处，B/C原图均不下载|

没有适用授权的B标准或C专属素材进入测试，所以两类与真实商店画面的像素等价性均 **Blocked**，库覆盖均为0。再分发和授权链独立于代码许可。若将来得到权利人的具体允许渠道，再提出一个带版本/哈希/总量的素材专项申请；本轮无有据可审的外部资产，不申请整库下载。优先从当前已授权商店画面按身份、主题、窗口条件保存少量私有模板，版本化记录，使用前先验证其与目标季/图像变体一致。

## 第四轮增量验证

仅将同一已授权实拍帧的一项既有人工身份增量录入本地新快照，原 7 项模板及身份保持，新库 8 项。新模板自匹配只用于核验入库。现有跨局检验 2 张阳性来自同帧同身份，外库普通反例 2 张，新的真实困难阴性尚未取得。正式 game_id 均空，历史游戏版本未知。没有采购、下载、转载或分发来源 B/C；若负责人认可 CR-I0-004，则完整覆盖和分发权核实按 I2/I5 单独验收。
