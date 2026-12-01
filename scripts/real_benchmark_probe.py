"""Verify actual index fetch and index/stock relative strength."""
from datetime import date
from alphastock.benchmarks import baostock_index
from alphastock.data import baostock_series
from alphastock.service import Workbench
import json
start,end=date(2024,1,2),date(2024,6,28)
index=baostock_index("000001.SH",start,end)
stock=baostock_series("600519.SH","hfq",start,end)
assert len(index.bars)==len(stock.bars)==117
out=Workbench({stock.ticker:stock},benchmarks={index.ticker:index}).analyze(stock.ticker,benchmark=index.ticker)
assert out["relative_strength"]["samples"]==60
print(json.dumps({"index":index.ticker,"bars":len(index.bars),"relative_strength":out["relative_strength"],"resonance":out["multi_scale"]["resonance"]},ensure_ascii=False))

from alphastock.universe import baostock_members
snapshot=baostock_members("000300.SH",end)
assert len(snapshot["members"])==300 and snapshot["effective_date"]<=str(end)
print(json.dumps({"historical_membership":{k:v for k,v in snapshot.items() if k!="members"},"count":len(snapshot["members"]),"first_three":snapshot["members"][:3]},ensure_ascii=False))
