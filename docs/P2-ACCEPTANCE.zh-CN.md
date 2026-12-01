# P2 技术分析门禁（实施中）

直接移植 ZhuLinsen/daily_stock_analysis 固定提交 ff704a7e28b85d27172b851527d3f75f681d1ef8 的 src/quant_factors.py，保留 MIT 与原公式；适配统一数据契约、预热缺失、原始成交额VWAP与复权典型价代理区分。CLI、Web、MCP通过同一Workbench技术入口。专项CI必须实际通过；go-stock其他技术能力、真实筹码接口及全指标数值对照仍待本阶段完成，P3锁定。
