"""Actual historical OHLCV: exercise the same workbench adapter."""
from datetime import date
from statistics import mean,pstdev
import json
from alphastock.data import baostock_series
from alphastock.technical import technical_snapshot

s=baostock_series("600519.SH","raw",date(2024,1,2),date(2024,6,28))
assert len(s.bars)>60
v=technical_snapshot(s)
x=[b.close for b in s.bars[-20:]]
assert abs(v["factors"]["boll_mid"]-mean(x))<1e-8
assert abs(v["factors"]["boll_upper"]-(mean(x)+2*pstdev(x)))<1e-7
assert v["raw_vwap20"]["status"]=="available"
assert abs(v["raw_vwap20"]["value"]-sum(b.amount for b in s.bars[-20:])/sum(b.volume for b in s.bars[-20:]))<1e-8
assert v["factors"]["adx_14"] is not None
print(json.dumps(v,ensure_ascii=False,allow_nan=False))
