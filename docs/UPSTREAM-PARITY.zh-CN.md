# 已实现功能与上游源码一致性复核

2026-12-02，审查基准 `88638fddc7831947ed42f57651e6d21fc9e81d02`。范围为 222 已实现的功能及方案中与之对应的上游能力。获取了 21 个上游固定快照，其中 6 个版本沿用前次功能审计的引用。另有 2 项缺少固定审查版本。函数对照比较固定源码的 Python 语法树，忽略排版与注释。涉及算法的结论仅适用于列明的函数、输入和输出。功能归属及阶段状态分别见 [原整合方案](INTEGRATION-PLAN.zh-CN.md) 和 [阶段门禁](STAGE-GATES.zh-CN.md)。

## 已实现能力对照

| 上游及功能 | 源码核对 | 222 实际表现与剩余差异 |
|---|---|---|
| [daily_stock_analysis 技术因子](https://github.com/ZhuLinsen/daily_stock_analysis/blob/ff704a7e28b85d27172b851527d3f75f681d1ef8/src/quant_factors.py) | 移植文件的 5 个顶层函数全部相同。 | 指标预热、无成交、成交额和缺失校验由 222 外层处理，边界数据可以返回缺失。技术因子复用已经证实，整套选股与报告能力按各自入口验收。 |
| [go-stock 筹码](https://github.com/ArvinLovegood/go-stock/blob/bafd0f6f7dcffbcd5b5f677c165b9b01e41cd4b8/frontend/src/components/kline/chip.ts) | Python 移植。直接运行上游 `chip.ts`，三种样本长度与三种网格的 9 组对照均通过，核对分布分桶、平均成本和获利比例。 | 原始行情直接输入的筹码核一致。工作台先将历史价格换算到当前截止日原价尺度。实际成交量换手口径及停牌、北交所缺失范围单独验收。Wilder RSI 和滚动均值 RSI 同时保留，各有明确口径。 |
| [a-stock-data 三角筹码](https://github.com/simonlin1212/a-stock-data/blob/0121f1ed0fa44025c13f96cb8b03062b31fc3938/SKILL.md) 与 [FinGenius 筹码](https://github.com/HuaYaoAI/FinGenius/blob/2133a03a72e0064393b2661957b3f37253d1dd4f/src/tool/chip_analysis.py) | 三角分布及内部成本定位合计 3 个函数与原文一致。FinGenius 的套牢、抛压、集中度 3 个阈值方法一致。 | 最新 `chip-model` 接入两种筹码模型，迁移、稳定性使用本地估算。FinGenius 原有主力归因、完整报告和大单工具未达到功能等价。MCP 可读默认结果，选填 `include_history` 只在通用工作区调用开放。 |
| a-stock-data 行情、申万历史行业及 [CNEquity 北交所](https://github.com/rootSunc/CNEquity/tree/871b5bfd6895068757a33d4fd55408386d058ae4/src/cnequity/domain) | 行情模块 21 个顶层函数中 20 个一致，`tencent_quote` 有适配差异。申万历史分类 2 个函数中 1 个一致。CNEquity 映射 3 个函数及 248 对码表一致。 | 行情适配和原生湖读取已有真实样本。历史北交所名录分母、全市场覆盖、长区间分页快照和真实历史财报版本仍待独立核验。 |
| a-stock-data 公司事件与宏观 | 事件模块 12 个顶层函数中 11 个一致，业绩预告有适配。宏观模块 9 个中 8 个一致，社融工作簿读取有适配。 | 已接入十类公司事件、七类宏观查询。上游 IPO 日历函数在包中存在，公共入口缺失。机构调研 `detail` 在工作区已实现，MCP schema 未开放。综合研判证据白名单未包含这两类新入口。历史回填保存非严格时点标记，统计月不能充当公布日。17 类接口的真实数据覆盖以专项结果逐项认定。 |
| [vibe-astock 情绪](https://github.com/simonlin1212/vibe-astock/blob/8af0123ffd220f788f4444ac165c0c199dbaddfa/.agents/skills/data-access/scripts/sources/shortline_emotion.py) 与 [easy-stock 题材](https://github.com/jundizhou/easy-stock/blob/d0f3ce03561aad3035e92ca847f4a58f7a83cadf/backend/internal/httpapi/market_emotion.go) | 前者 3 个统计辅助函数一致，涨停归因及池覆盖由本地接线。后者题材权重、龙头差距、梯队连续性做了局部移植。 | 沪深日窗口和题材可用，空样本、低覆盖以及置信度来源有本地语义。原项目完整情绪评分、全部行情池及全市场覆盖未达到等价。 |
| [Vibe-Research 产业链](https://github.com/simonlin1212/Vibe-Research/blob/bc2923981ea675d8310e59f2f0f07f1973fac7e9/.agents/skills/industry-chain/SKILL.md) | 产业标签词表 JSON 一致，标签匹配做了 TypeScript 到 Python 的迁移。 | 当前输出主营构成和标签。缺多级供应商、客户关系、认证和产能证据，及上游按行业标签筛选数据源的研究流程。 |
| [QuantMind 因子](https://github.com/qusong0627/QuantMind/blob/9aaf8869d49edb9b9bfa0d0485083eaa63a54d2f/backend/services/engine/alpha_agent/factor_pool_metrics.py) | `daily_rank_corr` 函数一致。 | 222 复用日截面秩相关去重，因子搜索、模型竞争和组合研究是本地流程，尚未达到上游因子工场覆盖。 |
| [tick-stock-panel 回放](https://github.com/shy3130/tick-stock-panel/blob/a8d1ae58a5e36ed7e6519ef74d93e280678d6a7f/backend/app/backtest/minute_replay.py) 与 [Qbot MACD](https://github.com/UFund-Me/Qbot/blob/f0425ae4ae8bd02b79656b8f7039f4cd6874095e/docs/tutorials_code/02.easy_macd_strategy/macd.py) | 独立实现。tick-stock-panel 源码由分钟行情触发筛选命中，222 分钟引擎接收明确委托。Qbot 使用 Backtrader 的 MACD 策略，222 默认均线/本地 DSL。 | 222 有 A 股费用、资金、T+1、拒单与跨日结算测试。仍缺同一组分钟数据下的策略筛选、信号、委托、逐笔成交对照。现有 DSL 与上游完整语法及候选优化行为也不同。 |
| TradingAgents-CN、TradingAgents-astock、aiagents-stock 与 KylinMountain/TradingAgents-AShare | 前三个核对了财务工具、政策分析器和宏观数据类对应文件。KylinMountain 项缺固定审查版本。 | 222 已有财报字段、事件查询和本地板块轮动。商誉、应收风险、杜邦分析、政策事件随时间影响和宏观驱动轮动未达到对应流程覆盖。现有 a-stock-data 公司/宏观查询是数据层能力。 |
| Qlib、Kronos、AlphaSift、Vibe-Trading | 使用原生运行库、固定源码或 MCP 调用。 | Qlib 连接本地特征到原生训练组件，Kronos 单路径多次采样由 222 聚合，AlphaSift 调用选股流水线，Vibe 仅联调授权工具。原版数据流水线、任务编排、全量筛选功能及发布包到源码提交的对应关系需各自查验。 |
| FinGPT、FinRL、RD-Agent、TauricResearch/TradingAgents | FinGPT 有固定权重运行记录。FinRL 有可选入口，已通过的 PPO 使用 SB3。RD-Agent 和 TauricResearch 尚缺原生流程验收，后者缺固定审查版本。 | 权重可推理与中文金融质量分开验收。策略研究、沙箱、任务取消恢复及上游会话能力尚未闭环。 |

## 桌面和 Agent 的补齐顺序

1. 用现有共享服务统一两端可用参数，优先对齐机构调研明细和筹码历史。IPO 日历需根据其当期和未来排期语义独立建入口，与历史事件查询分开。公司事件和宏观接入综合研判时保存日期、来源、覆盖和严格时点状态。
2. 上游差异优先沿真实业务调用链补齐。先做「筛选命中 → 信号时点 → 委托 → 成交和拒单」的分钟对照，再做产业链原始披露和财务风险证据。保留可按日期、证券、输入快照和算法版本复现的样本。
3. 桌面安装包与独立 Agent 运行包分别验收。固定一份真实数据、参数和算法版本，两端对照结果及证据引用，分别验证安装、升级或恢复、失败状态和可选模型配置。P5 暂缓和 P6 实源门槛按 [阶段门禁](STAGE-GATES.zh-CN.md) 管理。

同口径数据和固定版本能复现结果时，才可认定对应功能一致。当前直接移植的代码及模型、数据仍受 [第三方台账](third-party-inventory.json) 的发布状态约束。
