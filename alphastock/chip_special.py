"""Native triangular distribution plus chip-analysis evidence; no invented positions."""
from math import isfinite
from statistics import mean,stdev
from .vendor.fing_chip import ChipThresholds

TRIANGULAR="simonlin1212/a-stock-data@0121f1ed0fa44025c13f96cb8b03062b31fc3938"
THRESHOLDS="HuaYaoAI/FinGenius@2133a03a72e0064393b2661957b3f37253d1dd4f"

def analyze(costs,raw,turns,grid_size=300,decay=1.0):
    import pandas as pd
    from .vendor.a_stock_chip import chip_distribution
    if len(costs)!=len(raw) or len(raw)!=len(turns) or not raw:raise ValueError("筹码序列长度不一致")
    if type(grid_size) is not int or not 50<=grid_size<=1000 or not isfinite(decay) or not 0<decay<=3:raise ValueError("筹码网格/衰减参数无效")
    rows=[]
    for b,r,t in zip(costs,raw,turns,strict=True):
        if b.day!=r.day or not isfinite(t) or t<0:raise ValueError("筹码日期或换手率无效")
        if r.suspended is True:
            if t!=0:raise ValueError("停牌换手率矛盾")
            continue
        if r.volume<=0:continue
        rows.append({"date":str(b.day),"high":b.high,"low":b.low,"close":b.close,"turn":t})
    if not rows:raise ValueError("无有效成交日")
    # Source's full-range grid is recalculated separately for every prefix.
    # For comparison, all rows already use the requested cutoff raw-price scale.
    frame=pd.DataFrame(rows)
    current=chip_distribution(frame,grid_size,decay)
    current["cost_90"]=list(current["cost_90"]);current["cost_70"]=list(current["cost_70"])
    current["histogram"]=[list(x) for x in current["histogram"]]
    trapped=1-current["profit_ratio"]
    thresholds=ChipThresholds()
    cp=current["concentration_90"]
    # Upstream concentration formula is a fraction; FinGenius thresholds use percent.
    summary={"average_cost":current["avg_cost"],"price_deviation_pct":(current["price"]/current["avg_cost"]-1)*100,
             "trapped_fraction":trapped,"trapped_depth_label":thresholds._evaluate_trapped_depth(100*trapped),
             "selling_pressure_label":thresholds._evaluate_selling_pressure(100*trapped),
             "concentration_level":thresholds._evaluate_concentration_level(100*cp) if cp is not None else None}
    history=[]
    # Ten trailing snapshots, on a common cutoff price scale; each prefix independently recomputes the grid.
    for i in range(max(1,len(rows)-9),len(rows)+1):
        v=chip_distribution(frame.iloc[:i],grid_size,decay)
        history.append({"day":rows[i-1]["date"],"average_cost":v["avg_cost"],"profit_ratio":v["profit_ratio"],
                        "concentration90":v["concentration_90"],"concentration70":v["concentration_70"],"peak_price":v["peak_price"]})
    migration=None;stability=None;trend=None
    if len(history)>=2:
        delta=history[-1]["average_cost"]-history[0]["average_cost"]
        migration={"change":delta,"direction":"筹码向上迁移" if delta>0 else "筹码向下迁移" if delta<0 else "筹码稳定"}
        values=[100*r["concentration90"] for r in history if r["concentration90"] is not None]
        if len(values)==len(history):
            sd=stdev(values)
            stability={"std_percentage_points":sd,"label":"筹码稳定" if sd<2 else "筹码轻微波动" if sd<5 else "筹码大幅波动"}
            if len(values)>=10:
                # Smaller (high-low)/(high+low) means tighter concentration.
                delta=mean(values[-5:])-mean(values[:5])
                trend={"change_percentage_points":delta,"label":"成本区间扩大" if delta>0 else "成本区间收窄" if delta<0 else "成本区间稳定"}
    return {"algorithm":TRIANGULAR,"threshold_source":THRESHOLDS,"distribution":current,"summary":summary,"recent_history":history,
            "migration":migration,"stability":stability,"concentration_trend":trend,"observed_trading_days":len(rows),
            "grid_size":grid_size,"decay":decay,"cost_basis":"cutoff_raw_price_scale",
            "warning":"首日全流通盘播种与真实换手递推为上游模型假设；套牢与集中度是估算，不识别实际主力、游资或机构持仓。历史迁移在当前截止日共同价格尺度比较，非历史PIT。"}
