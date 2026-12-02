"""Bounded, disjoint session-level minute strategy selection and evaluation."""
from datetime import date,datetime,time,timedelta
from hashlib import sha256
from .evidence import canonical
from .minute import CN,clock,execution_inputs

def _digest(value):
    return sha256(canonical(value).encode()).hexdigest()

def optimize(payload):
    from .minute_strategy import run,_previous_closes
    cfg=payload["optimization"]
    if not isinstance(cfg,dict) or set(cfg)!={"sessions","train","test","holdout","candidates"}:
        raise ValueError("分钟优化需要sessions、train、test、holdout、candidates")
    train,test,holdout=(cfg[k] for k in ("train","test","holdout"))
    if any(type(v) is not int or v<1 for v in (train,test,holdout)):
        raise ValueError("训练、测试及最终留出均须至少一个完整交易日")
    session_values=cfg["sessions"]
    if not isinstance(session_values,list) or not 3<=len(session_values)<=60:
        raise ValueError("分钟优化须冻结3—60个完整交易日")
    days=[date.fromisoformat(v) for v in session_values]
    if days!=sorted(set(days)):
        raise ValueError("交易日须唯一、严格递增")
    boundary=len(days)-holdout
    if boundary<train+test or (boundary-train)%test:
        raise ValueError("交易日无法完整划分训练、样本外测试和最终留出")
    candidates=cfg["candidates"]
    if not isinstance(candidates,list) or not 1<=len(candidates)<=20 or any(not isinstance(c,dict) for c in candidates):
        raise ValueError("分钟优化须预先冻结1—20个候选策略")
    if len({_digest(c) for c in candidates})!=len(candidates):
        raise ValueError("分钟候选策略重复")
    folds=list(range(train,boundary,test))
    if (len(folds)+1)*len(candidates)>400:
        raise ValueError("分钟候选训练评估超出400次预算")
    bars,actions,_=execution_inputs(payload)
    symbols=sorted({b.ticker for b in bars})
    if not symbols or len(bars)!=len(days)*len(symbols)*240:
        raise ValueError("分钟优化需要固定证券池每交易日完整240根一分钟行情")
    grid={}
    for b in bars:
        end=clock(b.end);start=clock(b.start)
        key=(b.ticker,end.date())
        grid.setdefault(key,[]).append((start,end))
    for day in days:
        expected=[(start+timedelta(minutes=i),start+timedelta(minutes=i+1))
                  for start in (datetime.combine(day,time(9,30),CN),datetime.combine(day,time(13),CN))
                  for i in range(120)]
        for t in symbols:
            if sorted(grid.get((t,day),[]))!=expected:
                raise ValueError("分钟优化证券/交易日网格缺失或重复："+t+" "+str(day))
    refs=payload.get("previous_closes",[])
    _previous_closes(refs,bars)
    for t,events in actions.items():
        if t not in symbols or any(e.day not in days for e in events) or len({e.day for e in events})!=len(events):
            raise ValueError("分钟优化公司行动日期或证券不在冻结范围")
        from .settlement import validate_record_days
        validate_record_days(events,days)
    by_day={d:[] for d in days}
    for row,b in zip(payload["bars"],bars,strict=True):
        by_day[clock(b.end).date()].append(row)
    for rows in by_day.values():
        rows.sort(key=lambda r:(r["ticker"],clock(datetime.fromisoformat(r["end"]))))
    needs_daily=any("buy_daily_conditions" in s for s in [payload["strategy"],*candidates])
    from .minute_daily_gate import frozen_window
    if needs_daily!=(payload.get("daily_history") is not None):
        raise ValueError("分钟优化日线筛选与冻结历史配置不一致")
    def subset(start,end):
        selected=set(days[start:end])
        return {"bars":[r for d in days[start:end] for r in by_day[d]],
                "parameters":payload.get("parameters",{}),
                "actions":{t:[e for e in rows if date.fromisoformat(e["day"]) in selected]
                           for t,rows in payload.get("actions",{}).items()},
                "previous_closes":[r for r in refs if date.fromisoformat(r["trade_date"]) in selected],
                **({"daily_history":frozen_window(payload["daily_history"],days[start:end])} if needs_daily else {})}
    def execute(data,strategy):
        return run({**{k:v for k,v in data.items() if k!="daily_history" or "buy_daily_conditions" in strategy},"strategy":strategy})
    def assess(start,end):
        training=subset(start-train,start)
        scores=[]
        for i,c in enumerate(candidates):
            out=execute(training,c)
            scores.append({"candidate":i,"strategy":c,"net_return":out["net_return"],
                           "fills":len(out["fills"]),"report_digest":_digest(out)})
        best=max(range(len(scores)),key=lambda i:(scores[i]["net_return"],-i))
        evaluation=subset(start,end)
        result=execute(evaluation,candidates[best])
        baseline=execute(evaluation,payload["strategy"])
        return {"train_start":str(days[start-train]),"train_end":str(days[start-1]),
                "test_start":str(days[start]),"test_end":str(days[end-1]),
                "selected_candidate":best,"selection":scores,"train_input_digest":_digest(training),
                "test_input_digest":_digest(evaluation),"test_return":result["net_return"],
                "baseline_return":baseline["net_return"],"net_excess_return":result["net_return"]-baseline["net_return"],
                "strategy":result,"baseline":baseline}
    results=[assess(i,i+test) for i in folds]
    final=assess(boundary,len(days))
    return {"mode":"minute_walkforward","sessions":session_values,"symbols":symbols,
            "folds":results,"final_holdout":final,"mean_test_return":sum(f["test_return"] for f in results)/len(results),
            "mean_baseline_return":sum(f["baseline_return"] for f in results)/len(results),
            "mean_net_excess_return":sum(f["net_excess_return"] for f in results)/len(results),
            "candidate_digest":_digest(candidates),"baseline_strategy":payload["strategy"],
            "production_allowed":False,
            "limitations":["每折独立资金和持仓；不将平均收益视为连续净值","以调用者冻结的交易日及固定证券池检验完整分钟，未独立证明交易日历或历史成分股",
                           "最终留出不参与选参；仅证明本次调用的独立性","沿用原始分钟模拟撮合、费用、T+1及数据来源限制"]}
