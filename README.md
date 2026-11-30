# AlphaStock AI · 222

统一 A 股投研工程。当前 **0.1.0 研发版本**，仅用于研究，不是真实下单系统。详见 [完整整合方案](docs/INTEGRATION-PLAN.zh-CN.md) 和 [实施台账](docs/IMPLEMENTATION-STATUS.zh-CN.md)。

## 安装和使用
Python 3.11+；基础功能只使用标准库。
```bash
python -m pip install -e .
python -m unittest discover -s tests -v
alphastock analyze --csv YOUR.csv --symbol 600519.SH --basis hfq --as-of 2026-11-27
alphastock screen --csv YOUR.csv --basis hfq --as-of 2026-11-27
alphastock backtest --csv ADJUSTED.csv --raw-csv RAW.csv --symbol 600519.SH --basis hfq --as-of 2026-11-27
alphastock web --csv ADJUSTED.csv --raw-csv RAW.csv --basis hfq --as-of 2026-11-27
```
Web 在本机 http://127.0.0.1:8765；支持行情图、技术指标、波段、选股、回测、滚动验证。CLI、Web、MCP 共用 Workbench。
CSV 必须包含 symbol,trade_date,open,high,low,close,volume（股）；回测原始价文件还需明确 suspended,limit_up,limit_down。成交额 amount（元）用于模型。回测未覆盖公司行动、新股无涨跌幅、历史税费、分钟撮合和实际流动性，不用于直接交易。

CNEquity 只读 HTTP MCP（需独立配置已发布数据的湖，真实服务接入尚待验证）：
```bash
alphastock analyze --cne-url http://127.0.0.1:8788/mcp --symbol 600519.SH --basis hfq --start 2024-01-01 --as-of 2026-11-27
```
认证使用环境变量 CNE_TOKEN。
BaoStock 可选依赖：单独安装 baostock，再用 --baostock --start ...；不覆盖北交所，原始行情无成交限价证据，不直接进入模拟成交。

## AI/MCP
本地 STDIO 客户端可配置 alphastock 命令及参数 `mcp --csv /absolute/path.csv --basis hfq --as-of 2026-11-27`。工具白名单只读，不允许调用方指定任意文件或执行命令。可作为支持 MCP 的研究客户端（包括适配后的 Vibe-Trading）工具来源；尚未实际联调 Vibe-Trading。没有启用任何派生代理。
可选 AlphaSift Python 包通过 `alphastock alphasift --strategy balanced_alpha` 调用。Kronos/Qlib 适配器需要调用者提供已固定版本的模型/数据集和交易日历，尚未完成真实训练或推理验收。

## 授权与质量
上游代码、模型权重、数据授权分别核实；当前独立实现，未复制受限源码。当前没有实盘交易、定时任务或子代理。历史与预测准确率尚未通过真实市场基准验收。

### 预测验证与上游研究接口
- forecast / record / evaluate / predictions：历史经验分布基准、预测留痕及后验验证。需要 --ledger（写入时）及 --prediction-id（核验时）；回填预测与前瞻记录分开。
- market --market-json FILE：显式涨停池输入。
- fundamentals --cne-url URL --symbol 600519.SH --as-of DATE：严格时点财报查询。
- vibe-config --csv FILE --basis hfq --as-of DATE：输出 Vibe-Trading 外部 MCP 配置，不写入用户已有配置。
- vibe --tool get_fund_flow --arguments JSON：需独立安装 Vibe-Trading 和 MCP Python SDK，参数以其 tools/list 为准；只读白名单，不启动 swarm、不下单。
外部服务实测、训练模型及真实数据授权仍待验证。

## 扩展研究运行
详细见 [数据和模型](docs/DATA-AND-LEARNING.zh-CN.md) 及 [交易规则](docs/TRADE-RULES.zh-CN.md)。
`pip install -e '.[data,quant]'` 启用 AKShare 和实际 LightGBM/Ridge 训练；`.[qlib,quant]` 启用 Qlib 训练。
`alphastock train --backend qlib --workspace WORKDIR ...` 保存原生 LightGBM 模型及校准、测试结果。Kronos 需检出已审查 commit 67b630e... 并安装其依赖，使用 `kronos --kronos-checkout PATH --future-sessions JSON`（同时提供行情输入）。FinGPT 本地推理需要用户合法获得、已合并的 safetensors 权重（不自动下载受限基础模型）。`research` 统一证据输出，可显式配置兼容 Chat Completions 的模型接口；不启动子代理，不执行交易。自动化真实行情探测及模型权重运行单独显示成功或失败，不用合成数据冒充实际市场效果。
