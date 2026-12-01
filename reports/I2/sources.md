# I2 数据权利与技术复用

2026-12-01 更新（Asia/Shanghai）。查询范围为规程·序列Ⅰ。沿用 [I0 A05](../I0/source_audit.md) 与 [素材审计](../I0/operator_asset_audit.md)。2026-12-01 负责人明确批准 **PRTS 非商业独立本地数据包方案**（软件源码与 CC BY-NC-SA 4.0 数据包分离，本机落盘至 `.gitignore` 覆盖的 `data/i2/`）。

|来源或实现|已确认|I2 用途及边界|
|---|---|---|
|[PRTS 干员数据库](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E5%B9%B2%E5%91%98%E6%95%B0%E6%8D%AE%E5%BA%93) · `oldid-456012`（2026-12-01 16:59）|143 名规程·序列Ⅰ干员（Ⅰ–Ⅵ 阶）、职业、盟约及结构化特质标签（`持续叠加`、`单次叠加`、`整备能力`、`作战能力`、`特异化`）。|按 CC BY-NC-SA 4.0 提取独立整理的事实索引（本地稳定键 `prts-op-*`）；不复制技能原文、游戏美术及社区数据库。|
|[PRTS 装备数据库](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E8%A3%85%E5%A4%87%E6%95%B0%E6%8D%AE%E5%BA%93) · `oldid-455678`（2026-11-30 11:09）|70 件 Ⅰ–Ⅵ 阶装备名称、等阶与售价索引。|同上（`prts-wp-*`），不复制游戏内风味文本或效果原文。|
|[PRTS 策略报告](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E7%AD%96%E7%95%A5%E6%8A%A5%E5%91%8A) · `oldid-455747`（2026-11-30 16:42）|61 项策略名称、发起者及初始目标生命值；其中 22 项关联至对应规程干员。|同上（`prts-st-*`），保留关联索引，不复制完整机制说明或社区讨论原文。|
|[PRTS 战场一览](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/%E6%88%98%E5%9C%BA%E4%B8%80%E8%A7%88) · `oldid-451034`（2026-11-20 17:12）|10 张战场编号（`#01`–`#06`、`#09`–`#12`）及适用模式索引。|同上（`prts-mp-*`）。|
|[PRTS 敌方资料](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E6%95%8C%E6%96%B9%E8%B5%84%E6%96%99) · `oldid-455686` 及 [主页面](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B) · `oldid-455992`|194 条去重敌方索引（含 10 名领袖、特训分组及 `ENEMY LIST` 假想敌编号）。|同上（`prts-en-*`），仅整理非商业索引与来源修订；已排除终止期后提及的【序列Ⅱ】提示文本。|
|[鹰角公告 0787](https://ak.hypergryph.com/news/0787)、[4915](https://ak.hypergryph.com/news/4915.html)、[6230](https://ak.hypergryph.com/news/6230)、[6239](https://ak.hypergryph.com/news/6239)|官方活动与维护公告时间线及个别名称事实（凛御银灰、寻宝人、温蒂、假想敌：鳍）。|仅保留稀疏引用索引与核验，不存储公告原文、整表或游戏资产。|
|[ArknightsGamedata 4cf0cdf](https://github.com/ArknightsAssets/ArknightsGamedata/tree/4cf0cdfdfa28e2b30c0c7c87b271073fcb7ec062)、[ak-sweep c64e619](https://github.com/dazauzai/ak-sweep/tree/c64e619ea1d24fbcae3d5e40afce75c273aa9f6a)、[Arknights-alliance-tool 53fbf69](https://github.com/yeyeye613/Arknights-alliance-tool/tree/53fbf6971ac26090844403396e1d257888288acd)|社区字段参考边界已核；MIT 代码许可不覆盖其游戏数据 JSON 或图像。|不复制社区数据 JSON、代码或图像；不运行其脚本。|

## 独立数据包产出与剩余缺口

- **已生成本地数据包**（不进入 Git 源码仓库）：`data/i2/prts-s1-cc-20261201.json`（83,128 B，共 478 条目：`operator=143`、`weapon=70`、`strategy=61`、`map=10`、`enemy=194`、`skill=0`、`module=0`）及配套许可/署名文件 `data/i2/ATTRIBUTION_CC_BY_NC_SA.md`，由 [构造脚本](../../scripts/i2_build_prts_catalog.py) 解析本地缓存页面并经 `Catalog` 模型校验通过。
- **仍保留 Unknown 与后续决定**：
  1. **干员技能与模组（`skill=0`、`module=0`）**：PRTS 规程专页未列出干员具体技能/模组条目，当前保持 `0` 而不虚构或越权拷贝 `gamedata`。
  2. **官方正式 ID（`official_id=None`）**：PRTS 页面仅提供中文名称及本地页面键，数据包采用基于条目名称 SHA-256 截断的稳定本地键（`prts-{kind}-{hash10}`），官方 `official_id` 保持为空。原 `T03-DATA` 是否认可“5 类 PRTS S1 本地包 + 稳定项目 ID（技能/模组与官方 ID 留待后续合法路径或 CR 调整）”需负责人裁决。

执行层复用已锁的 [SQLAlchemy 2.0 Engine.begin](https://docs.sqlalchemy.org/en/20/core/connections.html)、[Alembic Operations](https://alembic.sqlalchemy.org/en/latest/ops.html) 和 I1 Pydantic/FastAPI 认证与停写；未引入新的运行依赖。
