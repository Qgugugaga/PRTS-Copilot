# I0 数据来源审计 v2

日期2026-11-26（Asia/Shanghai）。T00-A05：**Blocked（部分证据已取得）**。历史v1仅待办可从Git恢复。本次为有限公开查询，不是批量采集或生产数据导入；未访问游戏私有文件。

|ID/来源|作者、版本/访问记录|字段及可解析性|许可/再分发结论|
|---|---|---|---|
|DS01 [官方活动预告](https://ak.hypergryph.com/news/0787)|明日方舟官网，发布2026-10-24，本日访问|Part.2确认规程·序列I候选赛季及开放安排，公告段落可读|仅链接和简要事实；不构成第三方助手许可或素材开放授权|
|DS02 [游戏使用许可及服务协议](https://user.hypergryph.com/protocol/plain/ak/service)|从[官方入口](https://user.hypergryph.com/protocol/plain/ak/index)点击定位；本日访问，修订号未核实|6.2包含第三方软件/辅助工具、内存/通信与内容分离等限制|未发现本项目专门许可；只读采集不能推导官方批准；不保证无封号风险，不保存全文|
|DS03 [PRTS规程页](https://prts.wiki/w/卫戍协议·规程)|PRTS社区贡献者；oldid=451873，末编2026-11-26；署名历史待核实|干员/等阶/盟约/装备策略及地图敌人入口可见；HTML表格、Tabber、图片混合，部分名称文本导出变成链接提示|页脚区分游戏原始图像/音频/文本权利和其他内容的[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)；不能全页按开源代码许可分发|
|DS04 [PRTS帮助](https://prts.wiki/w/卫戍协议/帮助)|本日搜索片段，未固定帮助页revision|流程/经济/模式差异线索；片段存在“存疑”，未逐机制核实|仅引用与待办，未做解析验证或规则导入|
|DS05 [PRTS主题一览](https://prts.wiki/w/卫戍协议/终端主题一览)|本日搜索片段，revision未知|提示需要记录不同UI主题；不能据此认定当前截图主题|仅链接，不下载图像|
|DS06 [Arknights-alliance-tool](https://github.com/yeyeye613/Arknights-alliance-tool)|d3b364e2868e563b995147aa28a7d639c7e41048，仓库作者|盟约计算及测试/赛季数据结构可读，规则未独立验证|自有代码MIT；THIRD-PARTY.md另列游戏/PRTS；未导入游戏数据|
|DS07 [ak-sweep](https://github.com/dazauzai/ak-sweep)|c64e619ea1d24fbcae3d5e40afce75c273aa9f6a，仓库作者|公开资料库声称客户端来源，只作来源线索|MIT代码不涵盖游戏资产；不运行提取/抓取或访问本机客户端文件|
|DS08 [hongxue](https://github.com/bingyunhe/hongxue-stronghold-companion)|217c5c8951efea3f94b39a478d12ca539d61f325，上游Moonfair及衍生作者|商店/经济/OCR及测试可读；模型、数据另外审查|Apache声明+原上游许可+NOTICE并存；不能假定其外部攻略许可可转移；不下载截图/模型|
|DS09 [Stronghold-Protocol](https://github.com/sganggs/Stronghold-Protocol)|55f528e9fc4872388360ee85e13eca8594856204|有规则/模拟实现，仅读元数据和公开设计|GPL-3.0-or-later代码，游戏资产排除；不运行模拟器/客户端提取，模拟规则不作为官方事实|
|DS10 用户观察和本地样本|本对话2026-11-26，USER_OBSERVATIONS.md|左槽、动态卡数、名称/盟约/等阶/HUD位置为UserReported；仅1张5卡校准图|授权本地少量采集，private/i0≤2GiB，不上传不入Git；不是公开分发授权|

## 冲突、未知与解析风险

- 官方公告支持“规程·序列I”作为研究候选，不证明用户当前客户端构建或这张截图的赛季；game_version继续null。
- PRTS文本同时含开放/修订/终止模板，不能取第一个文本命中认定当前阶段；需有效呈现/时间证据。部分表格缺失真实名称，不能把抽取文本当完整数据。
- 用户的“协议核心”和资料里的“调度中心”等称谓暂不强制同义；保留原文与来源。
- 资金、刷新费、升级费、部署剩余、核心等级、回合、生命要独立标注。数字OCR成功不是语义真值。
- 招募精确概率、特殊刷新数量/例外、当前卡池、完整装备/盟约/策略/地图/敌人字段及联合模式差异尚未逐项核实，不生成概率/胜率或正式规则。
- 作品署名历史、攻略作者许可、各素材原始权利及再分发条件尚未齐。PRTS猜测“版权信息”URL访问失败，随后读取真实页脚及其CC链接；未绕过访问控制。

## 结构样例及剩余工作

[source_reference_example.json](source_reference_example.json)仅含自拟审计字段、URL、页面版本、权利状态与Unknown，不含网页原文/图片/游戏机制。不是I2数据库设计。

已完成有限出处与许可边界检查。还需逐项字段覆盖、作者历史、数据对象许可、机制冲突核验及少量合法解析验证。T00-A05仍Blocked；本地授权样本研究可继续，正式数据打包和公开发布未授权。原始画面始终本地。
