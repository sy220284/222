"""Predeclared rolling price forecasts, comparing actual outcomes with two baselines."""
from datetime import date
from statistics import mean
from math import isfinite
from .forecast import historical_distribution
from .p5_validation import digest
from .evidence import series_payload

def _direction(x):return (x>0)-(x<0)
def evaluate(universe,calendar,origins,predict,*,horizon=5,paths=12):
    if type(horizon) is not int or not 1<=horizon<=20 or type(paths) is not int or not 2<=paths<=200:
        raise ValueError("预测期限或路径数无效")
    if not calendar.get("source"):raise ValueError("缺少交易日历来源")
    sessions=[date.fromisoformat(x) for x in calendar["sessions"]]
    if not sessions or sessions!=sorted(set(sessions)):raise ValueError("交易日历缺失或重复")
    if not origins or origins!=sorted(set(origins)) or any(d not in sessions for d in origins):
        raise ValueError("必须使用预先固定的真实交易日")
    pos={d:i for i,d in enumerate(sessions)}
    if any(pos[d]+horizon>=len(sessions) for d in origins) or any(pos[b]-pos[a]<horizon for a,b in zip(origins,origins[1:])):
        raise ValueError("预测窗口重叠或缺少完整后验交易日")
    if not universe or len({s.ticker for s in universe})!=len(universe):raise ValueError("股票池为空或重复")
    rows=[]
    for s in sorted(universe,key=lambda x:x.ticker):
        if s.basis!="hfq":raise ValueError("滚动验证要求后复权行情")
        bars={b.day:b for b in s.bars}
        for origin in origins:
            i=pos[origin];future=sessions[i+1:i+horizon+1];prefix=s.prefix(origin)
            context=prefix.bars[-512:]
            if len(context)<60 or [b.day for b in context]!=sessions[i-len(context)+1:i+1]:
                raise ValueError("模型历史上下文存在未知交易日："+s.ticker+" "+str(origin))
            if any(b.suspended is not False or b.volume<=0 or b.amount is None or b.amount<=0 for b in context):
                raise ValueError("模型历史上下文缺少有效成交或停牌证据："+s.ticker+" "+str(origin))
            if any(d not in bars or bars[d].suspended is not False or bars[d].volume<=0 for d in future):
                raise ValueError("后验路径缺完整实际交易证据："+s.ticker+" "+str(origin))
            baseline=historical_distribution(prefix,horizon)
            # Only prefix and known exchange dates enter inference; actual future prices stay outside.
            out=predict(prefix,future,paths)
            if out.get("symbol")!=s.ticker or out.get("basis")!="hfq" or out.get("as_of")!=str(origin):
                raise ValueError("Kronos结果身份不一致")
            dist=out.get("distribution",[])
            if len(dist)!=horizon or [r.get("day") for r in dist]!=list(map(str,future)) or len(out.get("paths",[]))!=paths:
                raise ValueError("Kronos预测路径/日历不一致")
            for r in dist:
                vals=[r.get(k) for k in ("p10","median","p90")]
                if any(type(v) not in (int,float) or not isfinite(v) or v<=0 for v in vals) or vals!=sorted(vals):
                    raise ValueError("Kronos分位数无效")
            ref=bars[origin].close;actual=bars[future[-1]].close
            last=dist[-1];actual_return=actual/ref-1
            candidates={"kronos":last["median"],"historical":baseline["median"],"persistence":ref}
            measures={k:{"absolute_return_error":abs(v/ref-1-actual_return),"direction_correct":_direction(v-ref)==_direction(actual-ref)}
                      for k,v in candidates.items()}
            measures["kronos"]["covered"]=last["p10"]<=actual<=last["p90"]
            measures["historical"]["covered"]=baseline["lower"]<=actual<=baseline["upper"]
            rows.append({"ticker":s.ticker,"origin":str(origin),"future_sessions":list(map(str,future)),
                         "reference":ref,"actual_terminal":actual,"actual_path":[bars[d].close for d in future],
                         "prediction":out,"historical":baseline,"metrics":measures,
                         "prefix_digest":digest(series_payload(prefix)),
                         "kronos_path_mae":mean(abs(r["median"]-bars[d].close)/ref for r,d in zip(dist,future,strict=True))})
    summary={}
    for k in ("kronos","historical","persistence"):
        summary[k]={"mae_return":mean(r["metrics"][k]["absolute_return_error"] for r in rows),
                    "direction_accuracy":mean(r["metrics"][k]["direction_correct"] for r in rows)}
        if k!="persistence":summary[k]["interval_coverage"]=mean(r["metrics"][k]["covered"] for r in rows)
    summary["kronos"]["path_mae_return"]=mean(r["kronos_path_mae"] for r in rows)
    return {"scope":"预先固定证券与不重叠窗口的研究预测；不等同全市场样本或实盘收益",
            "calendar_digest":digest(calendar),"input_digests":{s.ticker:digest(series_payload(s)) for s in universe},
            "origins":list(map(str,origins)),"horizon":horizon,"paths":paths,"cases":len(rows),"summary":summary,"rows":rows,
            "beats_both_point_baselines":summary["kronos"]["mae_return"]<min(summary["historical"]["mae_return"],summary["persistence"]["mae_return"]),
            "production_allowed":False}
