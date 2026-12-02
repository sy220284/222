"""Actual histories, fixed pre-2023 calibration and 2023-2025 test; no claims of profitable prediction."""
from datetime import date
import json
from alphastock.data import baostock_series
from alphastock.benchmarks import baostock_index,tencent_sector_index
from alphastock.wave_research import calibrate,validate_targets
from alphastock.service import Workbench
from alphastock.providers import calendar
from alphastock.p1data import series_coverage
start,end,split=date(2018,1,2),date(2025,12,31),date(2022,12,30)
sessions=calendar(start,end)
market=baostock_index("000001.SH",start,end)
sector=tencent_sector_index("000932.SH",start,end)
assert series_coverage(market,start,end,sessions)["coverage"]==1
assert series_coverage(sector,start,end,sessions)["coverage"]==1
results=[]
for t in ("600519.SH","000001.SZ","600036.SH","000858.SZ","600030.SH","300750.SZ"):
    s=baostock_series(t,"hfq",start,end)
    first=s.bars[0].day
    expected=[d for d in sessions if first<=d<=end]
    assert series_coverage(s,first,end,expected)["coverage"]==1
    out=Workbench({t:s},benchmarks={market.ticker:market,sector.ticker:sector}).analyze(t,benchmark=market.ticker,sector=sector.ticker if t in ("600519.SH","000858.SZ") else None)
    assert out["multi_scale"]["resonance_detail"]["market"]["periods"]["day"]["samples"]==60
    if t in ("600519.SH","000858.SZ"):assert out["multi_scale"]["resonance_detail"]["sector"]["periods"]["day"]["samples"]==60
    r=calibrate(s,.05,20,split,10)
    v=validate_targets(s,.05,20)
    row={"symbol":t,"bars":len(s.bars),"first":str(first),"calibration_events":r["calibration_events"],"test_events":r["test_events"],"tested":r["tested"],"test_coverage":r["test_coverage"],"test_mae_midpoint":r["test_mae_midpoint"],"independent_test":r["independent_test"],"baseline_comparison":r["baseline_comparison"],"geometric_statistics":v["statistics"],"market_resonance":out["multi_scale"]["resonance_detail"]["market"],"sector_resonance":out["multi_scale"]["resonance_detail"]["sector"]}
    results.append(row)
    print(json.dumps(row,ensure_ascii=False,allow_nan=False),flush=True)
assert sum(r["test_events"] for r in results)>30
assert sum(r["tested"] for r in results)>0,"样本不足不得宣称完成经验区间验证"
print(json.dumps({"symbols":len(results),"bars":sum(r["bars"] for r in results),"test_events":sum(r["test_events"] for r in results),"calibrated_test_events":sum(r["tested"] for r in results)},ensure_ascii=False))
