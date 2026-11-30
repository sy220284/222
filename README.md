# AlphaStock AI · 222

A 股统一投研工程。当前 **0.1.0 研发基础版本**，仅供研究，非实盘交易系统。完整整合目标与验收见 [整合方案](docs/INTEGRATION-PLAN.zh-CN.md) 和 [实施台账](docs/IMPLEMENTATION-STATUS.zh-CN.md)。

## 运行
Python 3.11+；当前核心仅使用标准库。
```bash
python -m pip install -e .
python -m unittest discover -s tests -v
alphastock analyze --csv YOUR.csv --symbol 600519.SH --basis hfq --as-of 2026-11-27
alphastock backtest --csv ADJUSTED.csv --raw-csv RAW.csv --symbol 600519.SH --basis hfq --as-of 2026-11-27
```
CSV 必须包含 symbol,trade_date,open,high,low,close,volume（股）；回测原始价文件还需要明确 suspended,limit_up,limit_down。每个文件的复权口径由调用者明确指定。交易日完整性及公司行动尚未自动验证。

CNEquity 已提供 HTTP MCP 适配器（需要独立部署已发布数据的湖，接口实测尚待完成）：
```bash
alphastock analyze --cne-url http://127.0.0.1:8788/mcp --symbol 600519.SH --basis hfq --start 2024-01-01 --as-of 2026-11-27
```
认证使用环境变量 CNE_TOKEN；不得把令牌写入仓库。原始数据、模型和代码授权分别审核。当前未复制上游实现、未启用模型服务、实盘交易、自动任务或派生代理。
