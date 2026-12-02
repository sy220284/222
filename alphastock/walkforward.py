"""Disjoint rolling windows and a final holdout, same execution assumptions."""
from dataclasses import replace
import json
from .backtest import run,ma_cross
from .settlement import CorporateAction
from .factors import compute
from .evidence import canonical,series_payload
from hashlib import sha256

def _digest(x):return sha256(canonical(x).encode()).hexdigest()

def walkforward(raw,adjusted,train=120,test=30,parameters=((5,20),(10,30),(10,60)),
                *,actions=(),execution=None,holdout=0,expressions=(),condition_sets=()):
    if raw.missing_suspended_sessions or adjusted.missing_suspended_sessions:raise ValueError("滚动回测缺少停牌日估值证据")
    if raw.basis!="raw" or adjusted.basis!="hfq" or raw.ticker!=adjusted.ticker or raw.as_of!=adjusted.as_of:
        raise ValueError("滚动历史研究要求同证券同截止日的原始价与后复权配对")
    days=[b.day for b in raw.bars]
    if days!=[b.day for b in adjusted.bars] or days[-1]!=raw.as_of:raise ValueError("原始及复权行情日期不一致或截止日缺失")
    if any(type(x) is not int for x in (train,test,holdout)) or train<2 or test<2 or holdout<0 or (holdout and holdout<2):
        raise ValueError("滚动验证窗口或留出长度无效")
    if (not all(isinstance(v,(list,tuple)) for v in (parameters,expressions,condition_sets))
            or not 1<=len(parameters)+len(expressions)+len(condition_sets)<=100):
        raise ValueError("候选策略数量须为1—100")
    candidates=[]
    for p in parameters:
        if not isinstance(p,(tuple,list)) or len(p)!=2 or any(type(x) is not int for x in p) or not 1<=p[0]<p[1]<train:
            raise ValueError("均线参数无效")
        candidates.append(("ma",tuple(p)))
    for expr in expressions:
        if not isinstance(expr,str) or not expr.strip():raise ValueError("DSL候选表达式无效")
        candidates.append(("dsl",expr))
    if condition_sets:
        from .vendor.tsp_daily_overlay import validate_conditions
        for condition in condition_sets:
            validate_conditions(condition)
            candidates.append(("conditions",canonical(condition)))
    if len(set(candidates))!=len(candidates):raise ValueError("候选策略重复")
    def describe(candidate):
        kind,value=candidate
        return list(value) if kind=="ma" else json.loads(value) if kind=="conditions" else value
    opts=dict(execution or {})
    if not set(opts)<={"capital","commission","stamp","slippage","max_open_participation","transfer","dividend_tax_mode"}:raise ValueError("未知撮合参数")
    if any(not isinstance(a,CorporateAction) for a in actions) or len({a.day for a in actions})!=len(actions) or any(a.day not in days for a in actions):
        raise ValueError("公司行动日期或类型无效")
    def slice_s(s,start,end):
        b=s.bars[start:end]
        return replace(s,bars=b,as_of=b[-1].day,missing_suspended_sessions=())
    def targets(s,candidate):
        kind,value=candidate
        if kind=="ma":return ma_cross(s,*value)
        if kind=="conditions":
            from .daily_signals import targets as condition_targets
            return condition_targets(s,json.loads(value))
        values=compute(s,value)
        return {b.day:int(v>0) for b,v in zip(s.bars,values,strict=True) if v is not None}
    def execute(start,end,candidate):
        r=slice_s(raw,start,end);a=slice_s(adjusted,start,end)
        sig=targets(slice_s(adjusted,0,end),candidate) if candidate else {}
        prior=days[start-1] if start else None
        initial=sig.get(prior) if candidate else (1 if prior else None)
        available=set(days[start:end])
        t={d:v for d,v in sig.items() if d in available} if candidate else {r.bars[0].day:1}
        ev=[e for e in actions if r.bars[0].day<=e.day<=r.as_of]
        return run(r,a,t,actions=ev,initial_target=initial,**opts)
    def pick(start,end):
        scores=[]
        for c in candidates:
            out=execute(start,end,c)
            scores.append((out["net_return"],c))
        best=max(range(len(scores)),key=lambda i:(scores[i][0],-i))
        return scores[best][1],scores[best][0],[{"kind":c[0],"parameters":describe(c),"net_return":v} for v,c in scores]
    def assess(start,end,candidate,score,selection,train_start,train_end):
        out=execute(start,end,candidate);control=execute(start,end,None)
        return {"train_start":str(days[train_start]),"train_end":str(days[train_end-1]),
                "test_start":str(days[start]),"test_end":str(days[end-1]),
                "parameters":describe(candidate),
                "strategy_kind":candidate[0],"train_return":score,"selection":selection,
                "test_return":out["net_return"],"baseline_return":control["net_return"],
                "net_excess_return":out["net_return"]-control["net_return"],"max_drawdown":out["max_drawdown"],
                "test_fills":sum(o["status"]=="filled" for o in out["orders"]),"test_rejected":sum(o["status"]=="rejected" for o in out["orders"]),
                "strategy":out,"baseline":control}
    boundary=len(days)-holdout
    folds=[]
    for i in range(train,boundary-test+1,test):
        chosen,score,selection=pick(i-train,i)
        folds.append(assess(i,i+test,chosen,score,selection,i-train,i))
    if not folds:raise ValueError("没有完整样本外窗口")
    final=None
    if holdout:
        if boundary<train:raise ValueError("最终留出之前训练样本不足")
        chosen,score,selection=pick(boundary-train,boundary)
        final=assess(boundary,len(days),chosen,score,selection,boundary-train,boundary)
    return {"folds":folds,"mean_test_return":sum(f["test_return"] for f in folds)/len(folds),
            "mean_baseline_return":sum(f["baseline_return"] for f in folds)/len(folds),
            "mean_net_excess_return":sum(f["net_excess_return"] for f in folds)/len(folds),
            "final_holdout":final,"input_digests":{"raw":_digest(series_payload(raw)),"hfq":_digest(series_payload(adjusted))},
            "execution_parameters":opts,"production_allowed":False,
            "limitations":["每折独立资金，不能将均值当连续组合净值","策略预先冻结，最终留出不参与选参" if holdout else "未提供最终独立留出集",
                           "留出独立性仅限本次调用；不能证明历史数据此前从未用于研发","买入持有基准使用相同实际执行证据与费用"]}
