# 分钟回放及因子研究
minute-replay --replay-json FILE：bars 使用 symbol 对应 ticker、带时区 start/end、raw OHLC、volume（股）、amount（元）、suspended、limit_up/limit_down 或 unlimited、source；orders 使用 ident、ticker、submitted（带时区）、side、quantity、可选 limit/cancel_at。parameters 可指定 capital、participation、commission、slippage。
撮合依据委托后完整分钟的 VWAP 与成交量上限，按时间/ID排序；同日买入锁定，次日解锁；支持部分成交、撤单、累计每单最低佣金、日期化卖出印花税和组合现金/持仓/净值。未覆盖真实订单簿、公司行动分钟结算和盘口队列，不是实际成交保证。
factor-research --csv ... --basis hfq --as-of DATE --expressions FILE --train-end DATE --test-end DATE --horizon 5：表达式JSON字符串数组，如 ["rate(close, 20)","mean(volume, 5)/mean(volume,20)"]。严格AST白名单；窗口和滞后正整数；不能访问未来、导入模块或执行代码。训练期筛选、独立测试；不自动部署因子或启动子代理。
