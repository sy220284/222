# P2 技术分析门禁（实施中）

直接移植 ZhuLinsen/daily_stock_analysis 固定提交 ff704a7e28b85d27172b851527d3f75f681d1ef8 的 src/quant_factors.py，保留 MIT 与原公式；适配统一数据契约、预热缺失、原始成交额VWAP与复权典型价代理区分。CLI、Web、MCP通过同一Workbench技术入口。专项CI必须实际通过；go-stock其他技术能力、真实筹码接口及全指标数值对照仍待本阶段完成，P3锁定。

第一轮 39b5cb99：[P2实际验收](https://github.com/sy220284/222/actions/runs/46555571429) 3项测试和117根实际行情通过，BOLL与独立统计公式一致，原始VWAP1541.641444，代理1542.287795。
第二轮直接移植 go-stock bafd0f6f7dcffbcd5b5f677c165b9b01e41cd4b8 K线形态与筹码核（保留原始JS供Node对照）；逐日历史筹码重建价格分档，禁止以未来全区间范围计算过去。真实换手从BaoStock日期查询，不以缺失值0代替；北交所缺换手率拒绝。仍需完成本轮专项与全指标数值对照方可开放P3。
