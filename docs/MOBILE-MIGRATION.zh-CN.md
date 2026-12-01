# 手机独立运行迁移执行清单

本次用户目标：模型统一切换DeepSeek云端；分析结合手机端计算；最终APK无需自建服务器。2026-12-01。此文是新版执行契约，替换原桌面架构目标。原Python代码与测试保留用于参考，不能计作Android通过。

## 23个上游功能去向
| 上游 | 手机端方案 | 验收重点 |
|---|---|---|
| Vibe-Trading | Kotlin统一研究调用及只读工具表；DeepSeek单次分析 | 证据、错误、取消、恢复 |
| daily_stock_analysis | 移植技术指标与量价信号 | 原生数值对照 |
| tick-stock-panel | 本地白名单因子DSL及分钟回放 | 禁未来函数、撮合因果 |
| TradingAgents-CN | DeepSeek综合行业/基本面/筹码报告 | 证据与完整性 |
| go-stock | 本地形态、ZigZag、背离 | 转折确认、数值 |
| QuantMind | 本地截面因子去重、轻量拟合、模拟交易 | RankIC、去重、四期隔离 |
| Vibe-Research | 本地事件窗口、产业链证据、组合归因，DeepSeek解释 | 时点、真实关系、归因 |
| TradingAgents-astock | 本地政策、解禁、资金数据；DeepSeek研判 | 数据质检、来源 |
| vibe-astock | 本地晋级率、连板、周期 | 历史池与覆盖 |
| AlphaSift | 本地筛选和风险分层 | 全市场真实截面、基准成本 |
| easy-stock | 本地题材树、热度、市场结构 | 情绪计算 |
| aiagents-stock | 本地宏观/板块轮动，DeepSeek解释 | 时点、后验命中 |
| TradingAgents-AShare | 本地量价、主力资金，DeepSeek解读 | 原始时点 |
| FinGenius | 本地大单/筹码、只读数据工具，DeepSeek解读 | 来源、错误契约 |
| Qlib | 本地特征、轻量拟合、IC/RankIC、选型评估 | 样本外、成本收益 |
| Kronos | 本地经验分布/条件路径/波浪目标 + DeepSeek解释 | 独立路径误差、区间覆盖；非Kronos原生 |
| RD-Agent | DeepSeek建议 + 本地DSL、预算、逐候选检验 | 无任意执行、无派生代理 |
| TradingAgents | 本地工具路由及证据管理，DeepSeek推理 | 供应商错误、最小权限 |
| FinGPT | DeepSeek金融文本分类和理由 | 中文标注、时点、证据 |
| FinRL | 本地策略搜索、走步验证与可选轻量策略学习 | T+1、费用、对照；非FinRL原生 |
| Qbot | 本地策略规则与研究案例 | 可复现 |
| a-stock-data | 直接移植经许可的HTTPS/解析接口 | 真机连通、单位、限流 |
| CNEquity | 合法历史快照导入、可直连数据源与本地索引；MCP仅可选 | 严格PIT、退市、实际限价/到账 |

原始源码/权重历史接入及许可台账保留；移动分发逐项审核，不将所有Python包或模型权重塞入APK。替代算法的性能和准确度须实测，不能按上游名义宣称原生运行。

## 顺序闭环路线
| 阶段 | 移动端完整工作 | 通过条件 |
|---|---|---|
| P0 | Kotlin共享内核、Android构建、契约、DeepSeek直连安全、用户Key、证据、任务状态 | JVM、APK、真机安装，离线/网络/凭据测试 |
| P1 | 手机端真实数据适配、SQLite、压缩快照、历史成分、退市、复权、交易日历、实际限价及公司行动 | 全市场及范围真实覆盖、失败显示；不要求自建湖 |
| P2 | 指标、形态、量价、筹码原生迁移 | 同输入对照、预热、单位、性能 |
| P3 | 浪级、股性、大盘/行业共振与路径 | 历史/因果、替代浪型、校准 |
| P4 | 市场、题材、财务、公告、资金、产业链 | 实源和覆盖 |
| P5 | DeepSeek文本/综合研判、轻量数值预测、因子实验、全市场筛选、四期与成本检验 | 冻结历史成分、基准、真实成本、中文标注、云端证据与费用；不继承旧模型准入 |
| P6 | 端内A股组合/分钟回测，历史交易规则、应收、流动性和费用 | 原始成交证据、样本外、逐单对照 |
| P7 | 单次DeepSeek建议、工具白名单、DSL、参数/策略搜索 | 预算、无未来数据、取消恢复 |
| P8 | 持仓、预测账本、复盘、版本与模型候选 | 不可变记录、归因、误差、回滚 |
| P9 | Compose完整手机工作台，K线、自选、选股、研究、回测、持仓、设置 | 所有业务真机端到端、交互、可访问性 |
| P10 | 签名APK、无自建服务独立安装、低/中/高端真机资源、隐私、许可与发布 | 实机完整闭环及文档 |

## 交付规则
P0-P4 Python原有功能验收保持历史记录，P5历史模型候选及FinGPT运行也保留；Android架构从P0重新验证，按顺序迁移。不通过前一阶段不关闭后一阶段。已有Python模块作为基准和数据研发工具。新版无CNE_URL强制依赖，但真实成本缺证据仍需解决；若可用直连数据源不提供必要字段，明确需合法导入并保留缺口，禁止用LLM推测替代。用户仅需要合法DeepSeek API Key及数据源所需凭据或授权数据包；普通用户无需服务器部署。

## 现有首批代码边界
mobile/core是Android兼容的纯Kotlin共享内核（JVM 17），包括固定DeepSeek官方HTTPS客户端、严格证据JSON、历史非重叠收益区间、轻量Ridge拟合、单元测试。新增mobile/app原生Compose基础设置页，Android Keystore生成AES-GCM密钥加密本人DeepSeek凭据，应用备份关闭，官方/models连接检查只读取可用模型，不传行情或持仓。已添加APK构建和模拟器凭据往返测试；完整工作台、全部业务迁移、真实Key推理及物理真机验收尚未完成；P0仍开放。真实DeepSeek请求只有获得用户Key后才执行，仓库CI不使用虚构凭据冒充实测。

官方参考：DeepSeek https://api-docs.deepseek.com/api/create-chat-completion/ 、https://api-docs.deepseek.com/guides/json_mode/ 、Android https://developer.android.com/privacy-and-security/keystore 。


## 首次验收记录
- b1ef40e7 的 Kotlin 共享内核两轮构建及单元测试均通过（[46677625239](https://github.com/sy220284/222/actions/runs/46677625239)、[46677644385](https://github.com/sy220284/222/actions/runs/46677644385)）。验证本地收益区间、正则拟合、DeepSeek协议与拒绝未提供证据；模型响应为测试夹具，未进行真实云端调用。
- 1aca9fde 的首次Android构建 [46678144856](https://github.com/sy220284/222/actions/runs/46678144856) 在执行sdkmanager前置步骤失败（命令不存在）；新增显式Android SDK安装，待重跑。不得提前标记APK或设备测试通过。

- 46678338126的SDK初始化已下载命令行工具，但第三方setup-android@v3默认请求过时的`tools`包，官方仓库不再提供。已依据该Action的公开参数明确指定platform-tools、android-35及build-tools，不依赖废弃包；继续进行原生构建。
