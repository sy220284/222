# tick-stock-panel 完整引入与融合审计

固定上游 shy3130/tick-stock-panel@1944d3314cdcee5d77edfc95305de4b058c65a9b，Git tree a8deda04128705e680868834a56f9416a69de022（1913 个文件条目）。目标目录 upstream/tick-stock-panel。保持原版权及全部文件；一次性 CI 仅拉取、校验和提交源码，不执行上游程序。完整导入以目标 Git tree 相等为准。

## 代码级冲突
- backend/app/main.py 的 _application_lifespan 启动 daily_pipeline、pull_scheduler、depth_service、minute_refresh 等；222 默认用户主动触发。引入源码不等于启动工作台，融合前须显式控制这些自动行为。
- backend/app/repository.py 的 DataStore/KlineRepository 和 backend/app/parquet.py 的日线 schema 使用 symbol/date/volume/amount/quote_ts；222 alphastock/domain.py 的 Series/Bar 还要求 as_of、basis、来源、版本及独立历史交易证据。不得直接共用可写库。
- backend/app/backtest/engine.py 的 BacktestEngine 委托 tivelo_backtest.legacy.simulator；222 alphastock/backtest.py 的 run 以 Decimal、历史原价、SettlementBook、DividendTaxBook、交易规则执行。须在同一输入下逐笔核验后确定唯一主引擎，不能直接替换。
- TSP mcp-server/pyproject.toml 依赖 mcp>=2.0；222 pyproject.toml 固定 mcp==1.30.0。当前不能放进同一 Python 环境。
- 前端 TSP 的 frontend/src/main.tsx 依赖 React Router、持久查询缓存及扩展注册；222 的 alphastock/asgi.py 使用 /api/action 和 X-AlphaStock-Token，而 TSP /api/kline 等是独立路由及 Bearer 权限。统一界面需要显式 API 适配。
- TSP 图表5.2.1/Vite5/Query5.104，222 图表5.0.8/Vite6/Query5.66。初始保留上游原依赖与锁文件。
- TSP backend/pyproject.toml 的五个 Tivelo 库使用本地 uv editable 源；其 LICENSE 与 LICENSE-MIT、NOTICE 按各文件范围保留。PolyForm 非商业代码、Pro 授权功能、数据供应商条款分别处理。

## 融合顺序及验收
1. 原样 Git tree 导入并验证；不覆盖 222 原路径，不启用上游运行服务。
2. 统一行情与快照桥接：来源、单位、复权锚点、截至日期、历史规则证据；只读验证、单写入者。
3. 统一指标、策略 DSL、因子、信号、逐笔回测和仓位；用真实固定样本比较并收敛重复实现。
4. 以 TSP 专业工作台为候选界面底座，接入 222 波浪、股性、共振、基本面、模型与证据；统一权限和任务接口。
5. Desktop 与 Agent 使用同一契约；解决 MCP 版本冲突、可选调度及模型隔离；独立安装、端到端与原阶段回归验收。
未通过验证前不改 P0—P10 门禁、不发布、不启用自动调度或实盘。原样引入不等于完成产品融合。

## 完整源码导入实证
2026-12-02，提交 0c89e532feae4161bc314b65f0b5581da993b4f4，Actions 46872211580 成功，1913 个文件条目，子树 SHA 与上游完全一致。一次性导入工作流已移除；未启用任何 TSP 调度或服务。

## 第一条实际融合链路：Tivelo Data → 222
使用原生 DataEngine.open_reader、BarQuery 和 HistoryQuery；按固定快照查询原生证券与历史数据，保留原生数据集、修订、来源、可知时间和完整精度原记录；转换到 222 行情时保持股数/人民币，不猜测停牌、限价、开盘容量。只有身份、历史版本、交易日历完整且历史日内可知的输入才能显式激活。最新重建或不完整证据仅归档，不改活动行情。
安装（研究环境）：`python -m pip install -e . ./upstream/tick-stock-panel/packages/tivelo-contracts ./upstream/tick-stock-panel/packages/tivelo-data`。在启动时配置 `ALPHASTOCK_TIVELO_ROOT` 指向已发布原生湖。通过 `alphastock workspace-action --tool tsp-native-snapshot --arguments-file args.json --workspace ...` 调用；桌面统一 API 与已授权数据 MCP 共用契约。
参数：snapshot_id、instrument_id、ticker、basis（raw/hfq）、start、as_of、activate（默认 false）。严格历史身份需要原生 instrument 数据集；缺失拒绝，前复权锚点不明确暂不接入。调用交易日历进行覆盖核验。该链路为原生市场数据互通，不能作为实际历史撮合证据。验收见 tsp-native 工作流；合成原生引擎测试与真实市场数据验收分别登记。

## 第二条实际融合链路：TSP 原生工作台 → 222 研究服务
通过上游原生前后端扩展注册，新增侧栏研究页和个股详情研究标签。复用 TSP 自身的请求客户端、查询缓存、路由与会话。仅通过显式配置的本机 222 HTTP 服务端口调用 catalog/analyze/technical/forecast，使用 222 会话令牌及严格参数校验；不转发任意工具、地址、云模型或写入操作。以 222 激活快照为研究来源，保留结果证据摘要。原始上游树与锁文件仍未改动。
使用 Python 3.12+ 执行 python scripts/prepare_tsp_workbench.py /path/to/new/build，生成独立构建目录。组装不启动任何服务。配置 ALPHASTOCK_TSP_ALPHA_PORT 指向用户主动启动的 222 服务后，可验证扩展路由与界面构建。尚未解除 TSP 主应用自动启动调度器的冲突，因此不将该构建作为正式桌面启动入口；运行主应用前须完成启动生命周期门禁。工作台专项工作流验证实际注册、HTTP/MCP证据一致、原生前端组件测试及构建，不启用上游主应用或定时任务。
