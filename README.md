# AlphaStock AI · 222

统一 A 股投研工程。当前 **0.1.0 研发版本**，仅用于研究，不是真实下单系统。详见 [完整整合方案](docs/INTEGRATION-PLAN.zh-CN.md) 和 [实施台账](docs/IMPLEMENTATION-STATUS.zh-CN.md)。

首发范围为桌面工作台及 Agent 独立运行包，手机版延后。当前开发入口为本地浏览器工作台、CLI 和 STDIO MCP。两端安装及发布进度见 [阶段门禁](docs/STAGE-GATES.zh-CN.md)。

### 安装候选入口

在隔离 Python 3.11+ 环境安装项目 wheel 后，`alphastock-desktop` 启动本机工作台并打开默认浏览器，`alphastock-agent` 提供无界面的 STDIO MCP 入口。两端默认使用同一用户工作区，可通过 `--workspace DIR` 指定独立目录。现阶段 wheel 用于研发验收。

工作台「研究档案」和 MCP 均提供手动启动、查看结果、取消和恢复本地研究任务。任务冻结运行环境和输入。组合及分钟回测的归档编号或任务编号可以直接复盘持仓、成交费用和逐证券盈亏。

## 安装和使用
Python 3.11+；基础依赖 DuckDB，用于本地 Parquet 行情对象存储。
```bash
python -m pip install -e .
python -m unittest discover -s tests -v
alphastock analyze --csv YOUR.csv --symbol 600519.SH --basis hfq --as-of 2026-11-27
alphastock screen --csv YOUR.csv --basis hfq --as-of 2026-11-27
alphastock backtest --csv ADJUSTED.csv --raw-csv RAW.csv --symbol 600519.SH --basis hfq --as-of 2026-11-27
alphastock web --workspace .alphastock
```
Web 在本机 http://127.0.0.1:8765。可从空工作区导入 CSV 或下载实际行情，持久化保存行情、研究结果、模型、预测及验证。CLI、Web、MCP 共用核心。
CSV 必须包含 symbol,trade_date,open,high,low,close,volume（股）；回测原始价文件还需明确 suspended,limit_up,limit_down。成交额 amount（元）用于模型。回测已有公司行动显式结算、日期化税费、无涨跌幅例外、分钟容量撮合；需提供交易状态及限价证据，仍未覆盖所有历史例外及真实队列，不用于直接交易。

CNEquity 只读 HTTP MCP（需独立配置已发布数据的湖，原生数据湖与HTTP MCP已联调；全量采集仍待验证）：
```bash
alphastock analyze --cne-url http://127.0.0.1:8788/mcp --symbol 600519.SH --basis hfq --start 2024-01-01 --as-of 2026-11-27
```
认证使用环境变量 CNE_TOKEN。
BaoStock 可选依赖：单独安装 baostock，再用 --baostock --start ...；不覆盖北交所，原始行情无成交限价证据，不直接进入模拟成交。

## AI/MCP
**模型分层：DeepSeek推荐云端分析，Ridge/LightGBM本地数值学习，Kronos可选走势增强；FinGPT/PPO为可选专项。** 基础运行不需要模型。详见 [统一模型配置](docs/MODEL-CONFIG.zh-CN.md)。设置 DEEPSEEK_API_KEY 后可显式开启云端分析；alphastock model-status 查看配置。MCP云端工具需启动时明确指定 --allow-cloud-mcp；若需允许 Agent 采集并激活已配置数据源的行情，显式指定 --allow-data-mcp。
本地 STDIO 客户端可配置 alphastock 命令及参数 `mcp --csv /absolute/path.csv --basis hfq --as-of 2026-11-27`。工具白名单只读，不允许调用方指定任意文件或执行命令。可作为支持 MCP 的研究客户端（包括适配后的 Vibe-Trading）工具来源；已通过 Vibe-Trading 实际行情联调。没有启用任何派生代理。
可选 AlphaSift Python 包通过 `alphastock alphasift --strategy balanced_alpha` 调用。Kronos/Qlib 适配器需要调用者提供已固定版本的模型/数据集和交易日历，Qlib原生训练、Kronos真实权重推理已通过。

## 授权与质量
上游代码、模型权重、数据授权分别核实；当前包括独立实现、已固定版本的上游运行时及源码移植；具体文件与许可见 [第三方台账](docs/third-party-inventory.json)。当前没有实盘交易、定时任务或子代理。历史与预测准确率尚未通过真实市场基准验收。

### 预测验证与上游研究接口
- forecast / record / evaluate / predictions：历史经验分布基准、预测留痕及后验验证。需要 --ledger（写入时）及 --prediction-id（核验时）；回填预测与前瞻记录分开。
- market --market-json FILE：显式涨停池输入。
- fundamentals --cne-url URL --symbol 600519.SH --as-of DATE：严格时点财报查询。
- vibe-config --csv FILE --basis hfq --as-of DATE：输出 Vibe-Trading 外部 MCP 配置，不写入用户已有配置。
- vibe --tool get_fund_flow --arguments JSON：需独立安装 Vibe-Trading 和 MCP Python SDK，参数以其 tools/list 为准；只读白名单，不启动 swarm、不下单。
外部服务实测与模型验证分项记录在实施台账；数据授权仍需确认。

## 扩展研究运行
详细见 [数据和模型](docs/DATA-AND-LEARNING.zh-CN.md) 及 [交易规则](docs/TRADE-RULES.zh-CN.md)。
`pip install -e '.[data,quant]'` 启用 AKShare 和实际 LightGBM/Ridge 训练；`.[qlib,quant]` 启用 Qlib 训练。
`alphastock train --backend qlib --workspace WORKDIR ...` 保存原生 LightGBM 模型及校准、测试结果。Kronos 需检出已审查 commit 67b630e... 并安装其依赖，使用 `kronos --kronos-checkout PATH --future-sessions JSON`（同时提供行情输入）。FinGPT 本地推理需要用户合法获得、已合并的 safetensors 权重（不自动下载受限基础模型）。`research` 统一证据输出，可显式配置兼容 Chat Completions 的模型接口；不启动子代理，不执行交易。自动化真实行情探测及模型权重运行单独显示成功或失败，不用合成数据冒充实际市场效果。

## 工作区
运行 `alphastock web --workspace .alphastock`。可选安装 `.[data,quant,qlib,screen,vibe]`；不同模型依赖可独立安装。PPO实验使用 `.[rl]`，原生FinRL入口需要另外安装审查后的FinRL依赖。FinGPT需自行取得合法权重。浏览器选定研究操作并输入必要参数，不自动启动后台任务。模型档案保存原生LightGBM文本或Ridge数值系数；不反序列化任意pickle。已实际运行的4只股票模型未达到基准，所有模型保持研究状态。详细进度与不足以[实施台账](docs/IMPLEMENTATION-STATUS.zh-CN.md)为准。

## 2026-12-01 扩展操作
工作区统一调用示例：
```bash
alphastock workspace-action --workspace .alphastock --tool catalog
alphastock workspace-action --workspace .alphastock --tool fetch_index --arguments '{"ticker":"000001.SH","start":"2024-01-02","as_of":"2024-06-28"}'
alphastock workspace-action --workspace .alphastock --tool historical-universe --arguments '{"provider":"baostock","index":"000300.SH","dates":["2024-06-28"]}'
alphastock workspace-action --workspace .alphastock --tool history
alphastock mcp --workspace .alphastock
```
Web 可操作组合资金回测、历史成分股、波浪目标验证、四阶段模型比较、自动因子研究和研究档案。历史成分研究要求日期快照完整；静态池不作为无幸存者偏差证据。实际指数价格不参与个股模型或撮合。真实6股票模型比较未通过基准，详见实施台账。CNEquity 真实原生湖互通验收通过，完整采集与全市场覆盖仍须独立核验。

## 基础工程审计
`python scripts/audit_p0.py` 核对原方案23个上游、直接依赖声明和授权状态；`alphastock runtime-info` 查看代码、契约及实际依赖版本。P0验收以 [P0验收清单](docs/P0-ACCEPTANCE.zh-CN.md) 和最新CI为准。完整第三方分发许可尚未批准，当前仅限研究运行。

阶段闭环状态以 [阶段门禁](docs/STAGE-GATES.zh-CN.md) 为唯一当前状态来源；按阶段记录功能验收、实源覆盖和未完成事项。

P1 新增数据入口：腾讯实时报价/近期分钟、沪深北通达信盘后包、历史证券名录、上市退市查询、交易日历、数据覆盖核验、新浪后复权。直接移植源及版本见 [P1验收](docs/P1-ACCEPTANCE.zh-CN.md)。
