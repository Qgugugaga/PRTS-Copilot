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

## 独立数据包产出、机制核对与后续缺口

- **已生成本地数据包**（不进入 Git 源码仓库）：`data/i2/prts-s1-cc-20261201.json`（`83,128` B，SHA256 `6335c99cabed8bacbdbdf4927349f03fec7a80b80d24774479e6394d1d2ef693`，共 478 条目：`operator=143`、`weapon=70`、`strategy=61`、`map=10`、`enemy=194`、`skill=0`、`module=0`）、`data/i2/ATTRIBUTION_CC_BY_NC_SA.md`（SHA256 `3595b55acc8a3a3a1c23cceb76dde2636adfbb48048c3c3c11584d0a6e3a34b4`）及 `CR-I2-001` 身份映射表 `data/i2/identity_map.json`（SHA256 `a922683fe0edc22118091b28b7ff5de40e369e7aa2204b225cee23bb1ffa9e8a`）。
- **解析一致性核对**：`bonds.html`（`oldid-455673`）与 `operators.html`（`oldid-456012`）逐盟约成员比对 **0 差异**；干员表改由表头显式罗马数字解析等阶（Ⅰ–Ⅵ）；战场切片按 `<h2` 实际边界解析并确认 `#07`/`#08` 为 PRTS 页面本身未列；`main.html` 已通过 `ENEMY LIST .. 更新记录` 切片排除【序列Ⅱ】后续说明。
- **技能与模组机制及缺口（核自 [主页面](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B) `oldid-455992` 与 [PRTS 帮助](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE/%E5%B8%AE%E5%8A%A9)）**：
  - **机制区分**：卫戍协议内干员技能与模组**等级**按等阶标准化（初始状态 `Lv.55/60/1`、`Rank 4`、无模组；精锐状态 `Lv.50/55/60`、`Rank 7`、`Stg.1` 或 Ⅵ 阶 `Stg.3`），并有模式特有规则（自动技能触发冷却、切换类技能每次部署限一次、召唤物自动触发与堆叠规则、部分 Y 模组部署效果在初始站位不生效）；启用「自持有加成」时按玩家实际干员养成提供属性加成。
  - **缺口原因**：`PRTS盟约记录` 专页未列出 143 名干员各自可选的普通模式技能（S1–S3）与模组（X/Y/Δ）清单。按“不直接搬普通模式技能或社区整表、不编造条数”原则，I2 当前保持 `skill=0`、`module=0`，需负责人裁决是否：(a) 以合法合规途径补充 143 名干员的基础技能/模组名称索引，或 (b) 对 I2 提出最小范围 CR 将其留待 I3/合法基础档案扩展。
- **后续 I3 / I4 所需资料来源与缺口清单（本轮只登记，不实现算法）**：
  - **盟约机制规则**：来源为 [盟约报告](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E7%9B%9F%E7%BA%A6%E6%8A%A5%E5%91%8A)（`oldid-455673`），含核心盟约与附加盟约阈值、公式及部分社区已标疑似 BUG 差异；转入 I3/I4 白名单规则前须逐条实测核对数值与特殊词条。
  - **装备与策略效果规则**：来源为 [装备数据库](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E8%A3%85%E5%A4%87%E6%95%B0%E6%8D%AE%E5%BA%93)（`oldid-455678`）与 [策略报告](https://prts.wiki/w/%E5%8D%AB%E6%88%8D%E5%8D%8F%E8%AE%AE%C2%B7%E8%A7%84%E7%A8%8B/PRTS%E7%9B%9F%E7%BA%A6%E8%AE%B0%E5%BD%95/%E7%AD%96%E7%95%A5%E6%8A%A5%E5%91%8A)（`oldid-455747`）；页面含游戏内风味原文与社区修正注释，I2 仅索引名称/等阶/售价/发起者/初始生命值，I3/I4 规则数值与优先级仍待核验后转写。
- **官方 ID 边界（`CR-I2-001` 已批准）**：2026-12-01 负责人批准采用稳定项目键 `prts-*`（`namespace: prts-copilot`）作为 I2/I5 内部统一身份标识，`official_id` 在有可靠合法来源前保留 `Unknown` (`None`)。

执行层复用已锁的 [SQLAlchemy 2.0 Engine.begin](https://docs.sqlalchemy.org/en/20/core/connections.html)、[Alembic Operations](https://alembic.sqlalchemy.org/en/latest/ops.html) 和 I1 Pydantic/FastAPI 认证与停写；未引入新的运行依赖。
