# I2 数据权利与技术复用

2026-11-30 查询范围为规程·序列Ⅰ。沿用 [I0 A05](../I0/source_audit.md) 与 [素材审计](../I0/operator_asset_audit.md)。查询关键词包括「卫戍协议 规程 序列Ⅰ 官方公告」「PRTS 版权」「SQLAlchemy 2.0 transactions」「Alembic Operations」。

|来源或实现|已确认|I2 用途及边界|
|---|---|---|
|[鹰角公告 0787](https://ak.hypergryph.com/news/0787)、[4915](https://ak.hypergryph.com/news/4915.html)|公告可直接阅读。11 月 8 日公告将详细内容指向游戏内协议数据库。活动公告里的标准寻访名单与卫戍模拟是两项内容。|存项目独立编写的来源索引及个别名称事实，链接到原公告。公告原文、整表、客户端数据库与美术不纳入。|
|[鹰角公告 6239](https://ak.hypergryph.com/news/6239)|11 月 30 日发布的 12 月 2 日维护公告。修正条目提到凛御银灰及寻宝人策略。|稀疏公告索引可核验这些名称。索引标明是公告引用，未知属性留空。本轮不将计划改动纳入当前版本数值。|
|[PRTS 使用帮助](https://prts.wiki/w/PRTS:%E4%BD%BF%E7%94%A8%E5%B8%AE%E5%8A%A9)、[版权页](https://prts.wiki/w/PRTS:%E7%89%88%E6%9D%83)|站方说明 CC BY-NC-SA 4.0，需区分站方文字与原作图片、原生内容。当前以公开页面人工阅读为限，robots 访问未获确认。|仅保留链接和核查线索。整表入库、自动抓取与随包分发仍无满足当前项目条件的证据。|
|[ArknightsGamedata 固定 4cf0cdf](https://github.com/ArknightsAssets/ArknightsGamedata/tree/4cf0cdfdfa28e2b30c0c7c87b271073fcb7ec062)、[ak-sweep 固定 c64e619](https://github.com/dazauzai/ak-sweep/tree/c64e619ea1d24fbcae3d5e40afce75c273aa9f6a)|I0 已核角色表、技能模组入口及候选目录。I2 尚无可信的当前赛季正式映射、完整性及存储/再分发授权。|仅设计及字段参考。未经授权不复制数据、代码或素材，不执行提取或更新脚本。|
|用户本机显式导入|拥有合法存储与使用依据的数据可由用户以版本包导入。|来源记录是审计输入，导入成功不构成上线权利认定。私人数据留本机，合成包始终标记。|

T03-DATA 仍缺可独立复核的完整序列Ⅰ数据及许可路径，含干员和图库、技能、模组、武器、策略、地图、敌人，以及对应稳定正式 ID 和版本。现在具备来源引用与手动配置的最小路线。图片可缺省为文字或占位，核心对象和权利缺口仍按原门禁处理。

执行层复用已锁的 [SQLAlchemy 2.0 Engine.begin](https://docs.sqlalchemy.org/en/20/core/connections.html)、[Alembic Operations](https://alembic.sqlalchemy.org/en/latest/ops.html) 和 I1 Pydantic/FastAPI 认证与停写。比较在新框架中引入目录导入器、全关系拆表和复用 PG JSONB 的小版本文档三种方向。当前快照有明确规模上限，选 JSONB 原子入库和 Pydantic 强校验，对象关系在导入及读取处共享验证。未收录新的运行依赖。未来数据体积或查询实测超限后再考虑关系索引。
