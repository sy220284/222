# 数据与模型
AKShare 1.20.70 与上游实际重命名后的接口契约一致，股数=手×100，金额为元；当前快照不能用于历史选股。公开端点可能限流、过期、封禁，失败必须显示，不以旧数据或模拟数据覆盖。接口来源：https://github.com/akfamily/akshare/tree/main/akshare/stock
本地证据库按 SHA256 保存不可修改的完整行情输入及研究结果；可以显式用 --evidence-db 归档。数据供应商许可仍须在商业化前核实。
量化模型使用真实 LightGBM 与 Ridge 训练，固定随机种子；日线后复权十项因子，未来收益标签与训练/校准/测试边界严格隔离，校准区间单独验证覆盖，基准为训练期平均收益。当前训练数据由用户提供；自动化测试使用合成数据，不宣称实际A股准确率。
示例：
alphastock analyze --akshare --symbol 600519.SH --basis hfq --start 2023-01-01 --as-of 2026-11-27 --evidence-db research.sqlite
alphastock train --csv panel.csv --basis hfq --as-of 2026-11-27 --train-end 2023-12-29 --valid-end 2024-12-31 --test-end 2026-11-27 --horizon 5 --backend lightgbm --evidence-db research.sqlite
需 pip install -e '.[data,quant]'。真实行情训练仍须获得完整覆盖的历史股票池、实际交易日历及退市证券。
