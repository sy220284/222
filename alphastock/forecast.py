"""Empirical price-range baseline, not a calibrated prediction."""
from statistics import median

def historical_distribution(series,horizon=5,min_samples=20):
    if series.basis!="hfq" or series.bars[-1].day!=series.as_of:
        raise ValueError("预测需要截止日完整的后复权行情")
    if not 1<=horizon<=250 or min_samples<2:
        raise ValueError("预测期限或最低样本数无效")
    x=[b.close for b in series.bars]
    returns=[x[i]/x[i-horizon]-1 for i in range(len(x)-1,horizon-1,-horizon)]
    if len(returns)<min_samples: raise ValueError("独立历史区间样本不足")
    def q(p):
        values=sorted(returns);i=(len(values)-1)*p;j=int(i)
        return values[j]+(i-j)*(values[min(j+1,len(values)-1)]-values[j])
    ref=x[-1];middle=median(returns)
    return {"ticker":series.ticker,"as_of":series.as_of.isoformat(),"horizon":horizon,"basis":series.basis,
            "reference":ref,"lower":ref*(1+q(.1)),"upper":ref*(1+q(.9)),
            "median":ref*(1+middle),"direction":"up" if middle>0 else "down" if middle<0 else "flat",
            "model":"historical-block-return-v1","samples":len(returns),"historical_positive_fraction":sum(v>0 for v in returns)/len(returns),
            "evidence":{"source":series.source,"first_bar":series.bars[0].day.isoformat(),"last_bar":series.bars[-1].day.isoformat(),
                        "method":"non-overlapping backward anchored horizon returns"},
            "limitations":["历史经验分位数，不是经过校准的未来概率","不计交易成本，不是交易建议"]}
