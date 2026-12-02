"""Dated cross-sections and execution-aware model evaluation."""
from collections import defaultdict
from dataclasses import replace
from datetime import date
from math import isfinite
import hashlib
from .learning import features,dataset
from .universe import membership_map
from .evidence import canonical,series_payload
from .portfolio_execution import rebalance

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def decision_rows(universe,members,factor_specs=()):
    """Only data available at decision time; never filter by future labels."""
    if not universe or len({s.ticker for s in universe})!=len(universe):
        raise ValueError("研究证券为空或重复")
    by=defaultdict(list)
    for s in universe:
        if s.basis!="hfq" or s.asset_type!="stock":
            raise ValueError("历史模型使用后复权股票")
        for i,d,x in features(s,factor_specs):
            if d not in members or s.ticker not in members[d]:
                continue
            b=s.bars[i]
            if b.suspended is True or b.volume<=0:
                continue
            if any(s.bars[i-(120 if factor_specs else 60)].day<=gap<=d for gap in s.missing_suspended_sessions):
                continue
            by[d].append({"symbol":s.ticker,"day":d,"x":x})
    return {d:sorted(rows,key=lambda r:r["symbol"]) for d,rows in by.items()}

def dated_dataset(universe,horizon,snapshots,bounds,coverage_min=.9,factor_specs=()):
    if len(bounds)!=4 or list(bounds)!=sorted(set(bounds)) or not 0<coverage_min<=1:
        raise ValueError("四期边界或覆盖门槛无效")
    members=membership_map(snapshots)
    if any(d>bounds[-1] for d in members):
        raise ValueError("成分快照超过检验截止日")
    decisions=decision_rows(universe,members,factor_specs)
    labels={(r["day"],r["symbol"]):r for r in dataset(universe,horizon,factor_specs)}
    segments=[[],[],[],[]]
    audit=[]
    for d,expected in sorted(members.items()):
        group=next(i for i,b in enumerate(bounds) if d<=b)
        observed=decisions.get(d,[])
        eligible=[]
        for row in observed:
            label=labels.get((d,row["symbol"]))
            if label is not None and label["label_end"]<=bounds[group]:
                eligible.append(label)
        n=len(expected)
        passed=len(eligible)>=3 and len(eligible)/n>=coverage_min
        audit.append({"day":str(d),"segment":group,"expected":n,
                      "decision_available":len(observed),"label_available":len(eligible),
                      "decision_coverage":len(observed)/n,"label_coverage":len(eligible)/n,
                      "missing_decision":sorted(expected-{r["symbol"] for r in observed}),
                      "missing_or_purged_label":sorted(expected-{r["symbol"] for r in eligible}),
                      "included":passed})
        if passed:
            segments[group].extend(eligible)
    counts=[sum(r["included"] and r["segment"]==i for r in audit) for i in range(4)]
    if min(counts)<10:
        raise ValueError("四期各需至少10个覆盖达标截面；实际="+str(counts))
    return segments,{"mode":"dated_index_membership","index":snapshots[0]["index"],
                     "membership_digest":digest(snapshots),"minimum":coverage_min,
                     "included_dates":counts,"cross_sections":audit,
                     "scope":"仅明确查询的历史指数成分日期；非全市场"}

def cost_benchmark(model,universe,raw,snapshots,calibration_end,test_end,calendar,
                   *,coverage_min=.9,top_k=5,capital=1000000,commission=.0003,
                   slippage=.001,participation=None,actions=None,factor_specs=(),execution_adjusted=None,transfer=None):
    """Same close-time pool, next-open execution, same cost and rules."""
    if type(top_k) is not int or not 1<=top_k<=100 or not 0<coverage_min<=1:
        raise ValueError("组合规模或覆盖门槛无效")
    if not calendar.get("source"):
        raise ValueError("需要交易日历来源")
    sessions=[date.fromisoformat(d) for d in calendar["sessions"]]
    if sessions!=sorted(set(sessions)) or not sessions or sessions[-1]!=test_end:
        raise ValueError("交易日历必须严格递增且覆盖检验截止日")
    members=membership_map(snapshots)
    dates=sorted(d for d in members if calibration_end<d<=test_end)
    if len(dates)<2 or any(d not in sessions or d>=sessions[-1] for d in dates):
        raise ValueError("至少两个有效收盘决策日且各有下一交易日")
    observed=decision_rows(universe,members,factor_specs)
    target,baseline={},{}
    scores=[]
    for d in dates:
        rows=observed.get(d,[])
        if len(rows)<3 or len(rows)/len(members[d])<coverage_min:
            raise ValueError("决策日成分股覆盖不足："+str(d))
        preds=list(map(float,model.predict([r["x"] for r in rows])))
        if len(preds)!=len(rows) or not all(isfinite(p) for p in preds):
            raise ValueError("模型评分无效")
        rank=sorted(zip(rows,preds),key=lambda rp:(-rp[1],rp[0]["symbol"]))
        chosen=[r["symbol"] for r,p in rank[:top_k]]
        target[d]={t:1/len(chosen) for t in chosen}
        baseline[d]={r["symbol"]:1/len(rows) for r in rows}
        scores.append({"day":str(d),"available":len(rows),"expected":len(members[d]),
                       "selected":chosen,"scores":[{"symbol":r["symbol"],"score":p} for r,p in rank]})
    names=set().union(*(set(w) for w in baseline.values()))
    adjusted={s.ticker:s for s in universe} if execution_adjusted is None else execution_adjusted
    needed=[d for d in sessions if d>=dates[0]]
    if not names<=set(raw) or not names<=set(adjusted):
        raise ValueError("缺少原始价或后复权配对："+",".join(sorted(names-(set(raw)&set(adjusted)))))
    def clip(s):
        if s.as_of<test_end:
            raise ValueError("数据未覆盖测试截止："+s.ticker)
        bars=tuple(b for b in s.bars if needed[0]<=b.day<=test_end)
        if [b.day for b in bars]!=needed:
            raise ValueError("执行日历不完整："+s.ticker)
        if any(needed[0]<=d<=test_end for d in s.missing_suspended_sessions):
            raise ValueError("缺失停牌估值："+s.ticker)
        return replace(s,as_of=test_end,bars=bars,missing_suspended_sessions=())
    rr={t:clip(raw[t]) for t in sorted(names)}
    aa={t:clip(adjusted[t]) for t in sorted(names)}
    for t,s in rr.items():
        for b in s.bars:
            if b.suspended is None or (b.suspended is False and not b.unlimited and
                                      (b.limit_up is None or b.limit_down is None)):
                raise ValueError("缺少真实历史交易状态/限价证据："+t+" "+str(b.day))
            if participation is not None and b.suspended is False and b.opening_volume is None:
                raise ValueError("缺少真实开盘流动性："+t+" "+str(b.day))
    if actions and not set(actions)<=names:
        raise ValueError("公司行动证券不属于评价股票池")
    args=dict(capital=capital,commission=commission,slippage=slippage,
              participation=participation,actions=actions,transfer=transfer)
    strategy=rebalance(rr,aa,target,**args)
    control=rebalance(rr,aa,baseline,**args)
    return {"scope":"历史指数样本、期末市值估值；真实行情模拟成交",
            "decision_dates":len(dates),"decisions":scores,"strategy":strategy,
            "equal_weight_baseline":control,
            "net_excess_return":strategy["net_return"]-control["net_return"],
            "liquidity_limited":participation is not None,
            "evidence":{"membership_digest":digest(snapshots),"calendar_digest":digest(calendar),
                        "raw_digests":{t:digest(series_payload(s)) for t,s in rr.items()},
                        "adjusted_digests":{t:digest(series_payload(s)) for t,s in aa.items()}},
            "production_allowed":False}

def frozen_inputs(universe,snapshots,report):
    """Never refit or change the test roster when cost evidence arrives later."""
    coverage=report.get("coverage",{})
    if coverage.get("mode")!="dated_index_membership" or coverage.get("membership_digest")!=digest(snapshots):
        raise ValueError("历史成分与冻结模型档案不一致")
    if len({s.ticker for s in universe})!=len(universe) or {s.ticker:digest(series_payload(s)) for s in universe}!=report["input_digests"]:
        raise ValueError("训练行情与冻结模型输入摘要不一致")
    end=date.fromisoformat(report["split"]["test_end"])
    begin=date.fromisoformat(report["split"]["valid_end"])
    members=membership_map(snapshots)
    dates=sorted(d for d in members if begin<d<=end)
    rows=decision_rows(universe,members,report.get("factor_specs",[]))
    if len(dates)<2:raise ValueError("冻结模型成本检验日期不足")
    names=set()
    for day in dates:
        observed=rows.get(day,[])
        if len(observed)<3 or len(observed)/len(members[day])<coverage["minimum"]:
            raise ValueError("冻结模型决策日覆盖不足："+str(day))
        names.update(r["symbol"] for r in observed)
    return begin,end,dates[0],sorted(names)
