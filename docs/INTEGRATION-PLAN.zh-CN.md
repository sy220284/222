# AlphaStock AI（222）整合方案与实施计划

基线：2026-11-30，222 为全新空仓库。目标是统一 A 股数据、研究、分析、预测、选股、回测和验证工作台。名称暂定，保留仓库 222。默认Android本地运行、DeepSeek云端分析、只读金融数据、模拟研究，不启用真实下单、定时任务或派生代理。未经实证的收益及预测准确率不得宣传。

## 1. 架构决策（2026-12-01重新确定）
Android独立APK，Kotlin/Compose，本地计算及SQLite，用户授权金融数据直连/导入，DeepSeek为唯一云端AI。无需自建服务、Python或大型模型部署。原Python整合内核是迁移参考与实证基准。23项目功能按 [移动迁移执行清单](MOBILE-MIGRATION.zh-CN.md) 逐项重新落地；原表作为历史功能来源，原生模型及运行方式不再是移动目标。保留日期、来源、复权、交易规则、证据、独立留出及实际成本验收。

## 2. 上游能力映射与授权门禁
| 上游 | 目标模块 | 落地方式 | 验收 |
|---|---|---|---|
| HKUDS/Vibe-Trading | 研究内核、工具、策略、沙箱 | MIT 许可审查后接入/提取；明确会话状态和工具白名单 | 单次研究可追溯、取消、恢复、工具错误可见 |
| ZhuLinsen/daily_stock_analysis | 技术因子和信号验证 | MIT 许可审查后复用 | 指标对照、缺失值明确、信号可核验 |
| shy3130/tick-stock-panel | 因子 DSL、分钟回放、滚动回测 | 仅许可明确的文件可复用；Tivelo Backtest 混合许可，受限部分独立实现 | 禁未来函数、交易规则、滚动样本外 |
| hsliuping/TradingAgents-CN | 行业/基本面/筹码投研 | Apache 部分可复用；app/frontend/core 专有，需许可或独立实现 | 证据引用、报告完整性 |
| ArvinLovegood/go-stock | 指标、ZigZag、量价、背离 | GPL 服务独立评估；独立算法实现优先 | 指标数值对照、转折确认时间、无重绘偷看 |
| qusong0627/QuantMind | 模型训练、因子实验、模拟交易 | AGPL 独立接入评估；不直接复制 | 因子去重、撮合时点、训练验证分离 |
| simonlin1212/Vibe-Research | 产业链、事件、组合研究 | MIT 许可审查后接入 | 公告时点、事件窗口、组合归因 |
| simonlin1212/TradingAgents-astock | 政策、解禁、资金研究及数据质检 | Apache 接入或提取 | 报告质量和来源检查 |
| simonlin1212/vibe-astock | 晋级率、连板溢价、情绪周期 | Apache 许可审查后复用 | 涨停池样本覆盖、情绪评分可解释 |
| ZhuLinsen/alphasift | 全市场选股、风险和收益追踪 | Apache API/MCP 适配；避免重复评分 | 次日开盘、基准、无法成交标记 |
| jundizhou/easy-stock | 题材聚焦、市场结构 | 非商业许可，不复制代码；独立研究实现 | 分层题材与情绪计算 |
| oficcejo/aiagents-stock | 宏观与板块轮动 | 许可未确认，仅方法研究 | 预测日期、结果命中统计 |
| KylinMountain/TradingAgents-AShare | 量价和主力资金 | 许可待核实，独立分析接口 | 按历史时点获取 |
| HuaYaoAI/FinGenius | 金融工具、大单、筹码 | GPL 独立接入评估 | 工具数据来源、错误契约 |
| microsoft/qlib | 因子、截面收益模型 | MIT 核心依赖 | 时间分割、基准、IC/RankIC、净收益 |
| shiyu-coder/Kronos | OHLCV 序列预测 | MIT 代码；模型权重单独审核 | 多路径采样、误差与区间覆盖 |
| microsoft/RD-Agent | 自动因子研发 | MIT 许可审查后接入，用户触发 | 沙箱、实验预算、样本外验证 |
| TauricResearch/TradingAgents | 工具路由、来源/错误契约 | Apache 许可审查后复用 | 供应商失败可追溯 |
| AI4Finance-Foundation/FinGPT | 公告与新闻语义模型 | MIT 代码；权重/训练数据另核 | 时间泄漏与情绪标注评估 |
| AI4Finance-Foundation/FinRL | 仓位研究 | MIT 依赖，实验环境 | T+1、费用、样本外策略比较 |
| UFund-Me/Qbot | 传统策略案例 | 逐文件许可审核 | 策略可重复运行 |
| simonlin1212/a-stock-data | 实时及专项数据 | Apache；SKILL 中代码整理为独立适配器 | 接口限流、数据覆盖、数据授权 |
| rootSunc/CNEquity | PIT、复权、退市、历史股票池 | Apache，只读 MCP / Python 接口 | 严格时点、原始价格、历史退市股 |
上表为原始能力来源台账，移动实现以 MOBILE-MIGRATION.zh-CN.md 为准。每一项实际引入前固定 commit SHA、文件范围、SPDX、版权声明、依赖/模型/数据许可；独立服务不是自动豁免版权义务。缺许可或未知数据授权先阻断引入。当前仓库自研代码不擅自指定对外许可证。

## 3. 落地顺序、依赖及验收门
新版P0—P10逐阶段验收任务及23个上游的手机端落地方式全部见 [MOBILE-MIGRATION.zh-CN.md](MOBILE-MIGRATION.zh-CN.md)。原Python历史通过记录见阶段门禁，不计入Android验收。先完成P0移动基础，再依次P1数据至P10发布。禁止将替代方案或测试夹具冒充全量完成。

## 4. 统一接口与执行规则
数据接口明确 symbol、as_of、adjustment、frequency、source、coverage。分析返回 value/status/evidence/version，不使用 0 替代缺失。波段确认必须记录 pivot_date 与 confirmed_at，末尾未确认波段不可当作确定事实。预测分方向/区间/时间、保留替代路径；分数不是上涨概率。选股只用当日可知特征。回测信号在收盘确认后最早下一交易日开盘执行，成交限制按当时可知原始价格，禁止用当日收盘判断开盘。未获真实交易规则的数据直接拒绝成交或标注研究假设；不同策略共用规则。不得将尚未运行的接入、空壳接口、模拟数据或测试代码等同于完成。数据服务与 AI 研究工具只读，实盘下单不在默认范围。

## 5. 验收矩阵
单元：公式、预热、日期、空数据、非法单位、价格复权、缺失时点、交易限制、波段因果。集成：数据→分析→选股→信号→成交→账本→验证，使用同一份固定数据。历史：滚动训练/验证/最终隔离测试；牛熊震荡、退市、停牌、除权、IPO、北交所；对比买入持有与简单均线。运行：不依赖凭据的离线样本可复现；在线端点必须实际探测，凭据不入库。发布：CI 成功、部署实际验证、第三方授权及数据声明、未完成事项可见。绝不以规划覆盖率代替已实现功能。
