# PR #1 功能完成度复审及缺口台账

日期：2026-12-02。初始审计基准 ba7d39b482a08e210fb669e1a85499a081cd2479；复查截至本提交的父版本 6d26932aa73ce2637c61f1053aba911d15717ae0。范围：原始整合计划、阶段门禁、已实现的P0—P6功能和有直接对应关系的上游代码。P7—P10仍锁定；P5经用户授权暂缓。阶段功能门禁、上游功能覆盖、实源验收分别记录，禁止用通过的少量样本、文件数量或接口数量代替完整验收。本轮为实际抽取关键调用链与对应源码核查，尚未逐文件审尽23个项目全部功能，不给虚构百分比。

## 已确认并整改

| 缺口 | 根因 | 整改与验收 |
|---|---|---|
| P0文档状态 | README与门禁、已接入原生数据及移植代码不一致 | 2612da67修正文档 |
| P2 Sharpe | 常量非零收益序列标准差仍为零 | 2612da67显式缺失，新增测试 |
| P2 OBV | 历史有成交但当前20根无成交仍产生趋势结论 | 2612da67窗口内无成交标记未知 |
| P2 VWAP | 成交额为零或与股数矛盾仍参与计算 | 2612da67校验量额证据 |
| P4赚钱效应 | 低覆盖样本被当作昨日完整队列 | 2612da67按Vibe上游阈值，小于50%不可用，部分覆盖标识；再封率与严格晋级率分别输出 |
| P4题材延续 | 同标签交集代替昨日成员实际再次涨停 | 2612da67改为按昨日成员追踪再封，另外保留同标签延续，补炸板/跌停归因覆盖和集中度，缺失不作零值 |
| P3股性及日共振 | 两条收益计算链把已知缺失停牌跨期收益当成日收益 | 本提交统一有效观测对，排除显式停牌及跨缺失停牌，保留价格路径最大回撤；隔夜跳空、突破窗口和筛选稳定性使用同一证据；新增回归 |

2612da67验证：[核心](https://github.com/sy220284/222/actions/runs/46812901154)、[量化](https://github.com/sy220284/222/actions/runs/46812901276)、[Qlib](https://github.com/sy220284/222/actions/runs/46812901115)、[P2实源](https://github.com/sy220284/222/actions/runs/46812895842)通过；[P4实源](https://github.com/sy220284/222/actions/runs/46812895614)9/10，申万历史行业仍失败，日志143227297001明确 SSL CERTIFICATE_VERIFY_FAILED。保持TLS验证，不降低门禁。本提交P3整改以新的CI为准，不沿用前一次结果。

## 阶段覆盖与剩余验收

| 阶段 | 已有真实证据/代码 | 未完成及验收要求 |
|---|---|---|
| P0 | 安装、统一服务入口、数据证据、测试；23项目台账 | 独立参考实现尚有未固定审查版本；逐项固定功能出处、许可、测试映射，不能声称全量源码等价 |
| P1 | 46554896526专项4/4；历史沪深2260+2828有价、BJ有价249，退市样本34根；CNE真实查询、合成严格PIT控制 | BJ历史完整上市分母未知，连续全历史采集、真实财务历史版本、全量分钟和成交额未证明；同一数据集分页快照一致性待核实。通过条件：交易日×证券×字段覆盖矩阵，历史版本证据、失败区间以及可续采 |
| P2 | 真实换手与价格、原生JS筹码/背离对照、DSA因子 | BJ换手缺失；外部筹码成本、套牢区、集中度及迁移需逐项对应真实数据和公式验证，严格区分估算筹码与实际持仓；最近无成交及量额错误已整改 |
| P3 | 46559846602，11541根日线、301校准事件；几何浪型、递归子浪候选、股性与共振 | 子浪未决、转折确认延迟和目标区间统计继续保留；已测试样本未证明普遍优于无条件基准；周月聚合观测周期缺失与交易日历完整性仍需核验 |
| P4 | 沪深五日双池、真实公告/新闻/财务/龙虎榜/新浪资金/行业等；本轮9/10 | 扩展东财池、分档资金、申万历史行业；全市场含BJ及跌停证据；产业链供应商/客户及不可替代性、商誉/分红/应收风险、宏观政策/解禁、量价及大单链路。原始披露及已知时间、逐项数值核对后才能关闭 |
| P5（暂缓） | 40个因子表达式、Ridge/LightGBM、原生Qlib、AlphaSift、Kronos及FinGPT实测 | 本地筛选仅三价格/波动因子，未达到完整因子工场；48历史截面全市场专项46799468654取消；真实成本和历史成分覆盖、中文质量、DeepSeek授权待完成；Kronos实测弱于历史分布基线，保持研究限定 |
| P6（开放） | 日线四股232根、16笔模拟订单，组合2.791695%，最大回撤7.03684%；T+1、费用、滚动留出；分钟事件撮合重构 | BaoStock分钟与双日线差异明确，公开分钟候选需对账及授权证据；策略信号至分钟回放端到端一致、真实开盘容量、公司行动和跨板块完整历史验收仍需按P6台账推进。不得将候选数据或模拟成交当作实盘成交 |

## 上游对应源码及功能差异

| 上游代码（固定审计版本） | 222对应 | 已证实差异及归属 |
|---|---|---|
| [a-stock-data SKILL.md](https://github.com/simonlin1212/a-stock-data/blob/0121f1ed0fa44025c13f96cb8b03062b31fc3938/SKILL.md) | vendor/a_stock_data.py、p1data.py | 提取腾讯、通达信、新浪部分路径；全部数据服务与历史覆盖尚未证明，P1/P4 |
| [CNEquity PIT](https://github.com/rootSunc/CNEquity/blob/871b5bfd6895068757a33d4fd55408386d058ae4/src/cnequity/domain/pit.py) | data.py、p1data.py | 原生读取已验证；真实历史版本、长区间全量和分页同一快照待核，P1 |
| [daily_stock_analysis 因子](https://github.com/ZhuLinsen/daily_stock_analysis/blob/ff704a7e28b85d27172b851527d3f75f681d1ef8/src/quant_factors.py) | vendor/dsa_quant_factors.py、technical.py | 已移植计算；增加缺失及量额合同，本轮P2专项通过 |
| [go-stock 筹码](https://github.com/ArvinLovegood/go-stock/blob/bafd0f6f7dcffbcd5b5f677c165b9b01e41cd4b8/frontend/src/components/kline/chip.ts) | go_stock.py、chip_model.py | 原生数值已有对照；未证明BJ换手与其他筹码服务覆盖，P2 |
| [vibe-astock 短线情绪](https://github.com/simonlin1212/vibe-astock/blob/8af0123ffd220f788f4444ac165c0c199dbaddfa/.agents/skills/data-access/scripts/sources/shortline_emotion.py) | vendor/vibe_shortline.py、p4market.py | 覆盖门槛、再封统计及题材语义整改；历史全覆盖未验收，P4 |
| [Vibe-Research 产业链](https://github.com/simonlin1212/Vibe-Research/blob/bc2923981ea675d8310e59f2f0f07f1973fac7e9/.agents/skills/industry-chain/SKILL.md) | industry_chain.py | 现有主营构成图；缺真实多层上下游、认证周期、产能刚性、集中度、不可替代性证据，P4 |
| [TradingAgents-CN 财务](https://github.com/hsliuping/TradingAgents-CN/blob/f0e38cf095ab3585d8a08acb630a9695c43bf9c2/core/tools/implementations/fundamentals/financial_tools.py) | financials.py | 六类财报字段；专项商誉、应收、分红及财务质量分析未完整接入，P4 |
| [TradingAgents-astock 政策](https://github.com/simonlin1212/TradingAgents-astock/blob/3a9171182304e87042743dde245c64922e04ed96/tradingagents/agents/analysts/policy_analyst.py) | marketdata.py、events.py、research.py | 公告和事件研究已实现；宏观/监管/产业政策、解禁专项质量链路缺口，P4/P7 |
| [aiagents-stock 宏观](https://github.com/oficcejo/aiagents-stock/blob/f31c44ddbe184ad4051d43e9f4a6c5d289431cff/macro_analysis_data.py) | events.py、financials.py | 现有板块轮动基于价格；统计局宏观指标及政策驱动轮动缺口，P4 |
| [FinGenius 筹码](https://github.com/HuaYaoAI/FinGenius/blob/2133a03a72e0064393b2661957b3f37253d1dd4f/src/tool/chip_analysis.py)及[大单](https://github.com/HuaYaoAI/FinGenius/blob/2133a03a72e0064393b2661957b3f37253d1dd4f/src/tool/big_deal_analysis.py) | chip_model.py、providers.py | 原生换手筹码与资金来源已有；套牢区、集中度迁移、大单统计及多口径交叉验证未闭环，P2/P4 |
| [QuantMind 因子工场](https://github.com/qusong0627/QuantMind/tree/9aaf8869d49edb9b9bfa0d0485083eaa63a54d2f/backend/scripts) | factor_lab.py、factor_selection.py、screening.py | 40表达式与部分秩相关去重；300+因子库、完整工场及模型实验未完成，P5 |
| [tick-stock-panel 分钟策略](https://github.com/shy3130/tick-stock-panel/blob/a8d1ae58a5e36ed7e6519ef74d93e280678d6a7f/backend/app/backtest/minute_replay.py) | minute.py、factors.py、walkforward.py | 已有明确委托的分钟撮合；上游筛选信号与回测策略统一的分钟端到端功能仍待核验，P6 |
| [Qbot MACD策略](https://github.com/UFund-Me/Qbot/blob/f0425ae4ae8bd02b79656b8f7039f4cd6874095e/docs/tutorials_code/02.easy_macd_strategy/macd.py) | backtest.py、factors.py | 均线和DSL存在；逐策略同口径结果及回测对照未证明，P6 |

## 整改顺序与发布要求

1. 先恢复P4数据实源并补P1历史覆盖；为每个数据集维护已知日期、量额、身份、缺失、版本和可追溯原始证据。申万证书问题不得关闭验证；采用可信证书链或经过同日期交叉验证的合法等价源。
2. 以一份公共数据与指标合同串接P2/P3/P4，补筹码专项与产业链、宏观财务专项；上游功能逐项映射至唯一实现、接口、测试、真实证据。
3. P5保持暂缓。P6继续原计划的真实历史分钟、撮合因果、策略与基准验证；不能因本轮代码修复宣布阶段全部闭环。
4. 不复制许可不明的第三方实现；同类功能可依据公开规则独立实现，固定来源与实测证据。发布前对全部阶段重新执行，任何阻断均保持可见。

本轮未取得用户专用数据凭据；GitHub CI为实际执行证据，未在当前会话本地克隆运行整个仓库。未合并PR、未改变P5暂缓授权，未启用定时任务或子代理。

## 直接移植上游功能链路
直接提取 a-stock-data@0121f1ed0fa44025c13f96cb8b03062b31fc3938 的§14事件、§11宏观、严格分页与HTTP解析，接入 corporate-events、macro-data 公共入口（Web、CLI workspace-action、MCP）。十类公司数据、七类宏观数据；历史回填明确标记非严格PIT，PMI仅当日快照。原报告字段与缺失值保留。其他缺口继续按原台账，实际验收依赖新CI。

筹码补缺：直接提取 a-stock-data §4.6 完整三角筹码递推及 FinGenius 原生套牢/集中度阈值，已有 chip-model 路径一次获取原始价/后复权/真实换手，同时给出 go-stock 与三角模型、70/90成本区间、套牢、迁移、稳定性及集中度变化；不接入上游缺数据时生成假默认值或无证据的主力持仓判断。P2实源脚本增加原生算法断言。

## 桌面与 Agent 研究链路接线

- `ipo-calendar` 复用 a-stock-data 原生 IPO 查询与字段转换，保持未来申购排期及未定价空值。当前日历独立于历史事件。机构调研 `detail` 与筹码 `include_history` 已开放给工作台、CLI 和 MCP。
- 先查询公司事件或宏观数据，再将返回的 `run_id` 填入综合研判的 `evidence_run_ids`。同截至日、同证券的公司事件和同截至日的宏观结果可引用，归档保留完整来源、版本、质量和行数据。历史回填资料只参与回顾。调用 `research` 可在本地完成，显式调用 `deepseek-research` 沿用云端权限。
- `minute-strategy` 固定复用 tick-stock-panel MIT 工作台分时特征源码。以开盘起连续一分钟证据计算累计 VWAP，上下穿信号生成委托，从信号结束后开始的区间模拟执行。分钟请求可通过桌面工作台、MCP 或 `alphastock workspace-action --workspace WORKDIR --tool minute-strategy --arguments-file INPUT.json` 提交。策略报告并列列出信号、委托、成交和拒单；见 P6 台账。

实源复验：东方财富 IPO 查询返回 100 条，STDIO MCP 另查询并归档 20 条。以 2026-11-30 为截至日，MCP 对宁德时代的 124 根真实原始日线、4 条机构调研结果和 5 条 LPR 记录生成同截至日研判档案，摘要 `b99fa3b71523721efa0fb2bbdf38b0df7004a924055e958cf4e212f45d515cb2`。本地全量测试 169 项，其中 163 项通过、6 项可选模型或数据依赖跳过。

88638fdd 验证：公司事件/宏观17/17（[实源](https://github.com/sy220284/222/actions/runs/46815102570)）、[P2双筹码实源](https://github.com/sy220284/222/actions/runs/46815102568)通过。

P4原生财务与产业事件：固定Vibe-Research@bc2923981ea675d8310e59f2f0f07f1973fac7e9，移植calc七文件及24个原生函数（公式计算保留，修改包导入），接入 valuation-calc；财务摘要按上游字段及缺失矩阵与BaoStock披露日期交集，复用原生单季/TTM/同比/环比；移植卡口标题分类器、否定、新动作、去重和原始分类表，接入 industry-events，挂入综合研究可选来源。实际验收以新CI为准；商誉、应收、真实供销图和原始历史版本仍开放；TradingAgents-CN专有核心不复制，使用MIT上游等价能力补充。

## 2026-12-02 最新版本增量复审（基线 05f14b21）

核对原始 P0—P10 计划、阶段台账、架构迁移与 P6 实测记录、全部298个变更路径及关键调用链。基线六项 PR CI 全部成功（核心46845963768、量化46845963720、Qlib46845963686、React构建46845963724、浏览器46845963718、双端候选46845963740）。这并非全量上游源码逐文件审计。

| 功能 | 当前核实状态 | 尚缺 |
|---|---|---|
| P1 历史数据与列式存储 | 已实现不可变对象、区间查询、历史迁移 | 全市场历史分母、分钟全覆盖、真实历史财报版本、容量与恢复实测 |
| P2 技术与筹码 | DSA、go-stock、a-stock-data、FinGenius局部复用已有对照 | 北交所真实换手、完整大单与主力证据、全口径对照 |
| P3 波浪与股性 | 实际多周期研究页、候选浪级、股性共振 | 完整递归及历史校准，预测优势未证实 |
| P4 产业与财务 | 当前 industry_chain.py 仅主营构成节点，financial_analysis.py 复用已固定Vibe财务公式 | 原始供销披露关系、认证/产能证据、商誉及应收风险、历史行业TLS/东财扩展源复验 |
| P5 因子和模型（暂缓） | screening.py 仍仅三项价格/波动率排名，可附加日线条件；模型、因子工场分别有入口 | 因子工场与选股风险综合、真实成本、授权数据、全市场覆盖、中文模型评价 |
| P6 策略与回放 | 直接核对 tick-stock-panel@a8d1ae58 的 custom_signals.py 三个函数；日线 AND 和日期偏移、盘中两步边沿核心一致，222增加连续交易段与严格校验；960根真实分钟复验及分红专项通过 | 上游外部因子、扩展DSL、完整回放策略优化、真实限价和开盘容量、复杂公司行动 |
| P7—P8 | 公共工具、任务、SSE、预测账本及模型中心已有实现 | 原生Vibe编排、RD-Agent/FinRL完整实验、持仓与预测后验的独立阶段验收 |
| P9—P10 | React个股页、三系统候选安装及Linux真实行情三入口摘要一致 | 其他专业业务页仍大量使用通用表单与数据结果展示，正式安装、升级、数据迁移实测和发布审查 |

本轮 P6 代码补齐：日线条件的筛选布尔值与交易仓位目标分离，未知/停牌不产生新的买卖决策；回测和滚动选参复用同一原生条件编译入口，新增 condition_sets 候选、重复检查及最终留出隔离回归。该改动不清除原已确认的待执行目标，延续撮合器原有持久目标合同。新提交必须以实际量化 CI 为验收依据。阶段状态保持不变。
