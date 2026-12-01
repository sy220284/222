"""Disjoint train/test windows; independent cash at each test fold."""
from .domain import Series
from .backtest import run,ma_cross

def walkforward(raw,adjusted,train=120,test=30,parameters=((5,20),(10,30),(10,60))):
    if raw.missing_suspended_sessions or adjusted.missing_suspended_sessions:raise ValueError("滚动回测缺少停牌日估值证据")
    if adjusted.basis!="hfq": raise ValueError("滚动历史研究需后复权，不能共享未来前复权锚点")
    if train<2 or test<2 or not parameters or any(not 1<=s<l<train for s,l in parameters):
        raise ValueError("滚动验证窗口或参数无效")
    if [b.day for b in raw.bars]!=[b.day for b in adjusted.bars]:
        raise ValueError("原始及复权行情日期不一致")
    def slice_s(s,start,end):
        b=s.bars[start:end]
        return Series(s.ticker,s.basis,b[-1].day,s.source,b,s.dataset_version)
    folds=[]
    for i in range(train,len(raw.bars)-test+1,test):
        r=slice_s(raw,i-train,i);a=slice_s(adjusted,i-train,i)
        scores=[(run(r,a,ma_cross(a,s,l))["net_return"],s,l) for s,l in parameters]
        score,s,l=max(scores,key=lambda t:(t[0],-t[1],-t[2]))
        warm=slice_s(adjusted,max(0,i-l),i+test)
        r2=slice_s(raw,i,i+test);a2=slice_s(adjusted,i,i+test)
        dates={b.day for b in a2.bars}
        targets={d:v for d,v in ma_cross(warm,s,l).items() if d in dates}
        out=run(r2,a2,targets)
        folds.append({"train_start":r.bars[0].day.isoformat(),"train_end":r.as_of.isoformat(),"test_start":r2.bars[0].day.isoformat(),
                      "test_end":r2.as_of.isoformat(),"parameters":[s,l],"train_return":score,"test_return":out["net_return"],
                      "test_fills":sum(o["status"]=="filled" for o in out["orders"]),"test_rejected":sum(o["status"]=="rejected" for o in out["orders"])})
    if not folds: raise ValueError("没有完整样本外窗口")
    return {"folds":folds,"mean_test_return":sum(f["test_return"] for f in folds)/len(folds),
            "limitations":["每折独立初始资金，不拼接成连续净值","参数候选预先指定，未提供最终独立留出集"]}
