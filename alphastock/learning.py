"""Actual supervised cross-sectional return learning, date-purged validation.
LightGBM and sklearn models are fitted only on training observations.
"""
from datetime import date
from statistics import mean,pstdev
from math import sqrt,isfinite
from .analysis import rsi,atr
from .evidence import series_payload,canonical
import hashlib

FEATURES=("r5","r20","r60","vol20","dist_ma20","dist_ma60","rsi14","atr_ratio","volume_ratio20","drawdown20")
def feature_names(factor_specs=()):
    if not isinstance(factor_specs,(tuple,list)) or len(factor_specs)>20:
        raise ValueError("因子定义数量无效")
    if not factor_specs:return FEATURES
    from .factor_lab import expressions
    allowed=set(expressions());seen=set();names=list(FEATURES)
    for spec in factor_specs:
        if not isinstance(spec,dict) or set(spec)!={"expression","sign"} or spec["expression"] not in allowed or type(spec["sign"]) is not int or spec["sign"] not in (-1,1) or spec["expression"] in seen:
            raise ValueError("模型因子定义无效")
        seen.add(spec["expression"])
        names.append("dsl:"+str(spec["sign"])+":"+spec["expression"])
    return tuple(names)

def features(series,factor_specs=()):
    if series.basis!="hfq" or series.asset_type!="stock": raise ValueError("学习数据须后复权")
    bars=series.bars;x=[b.close for b in bars];r=rsi(x);a=atr(bars);out=[]
    feature_names(factor_specs)
    extra=[]
    if factor_specs:
        from .factors import compute
        extra=[(spec["sign"],compute(series,spec["expression"])) for spec in factor_specs]
    lookback=120 if factor_specs else 60
    for i in range(lookback,len(x)):
        if factor_specs and any(bars[i-lookback].day<=gap<=bars[i].day for gap in series.missing_suspended_sessions):continue
        p=x[i];v=[b.volume for b in bars[i-20:i]]
        if not sum(v): continue
        rets=[x[j]/x[j-1]-1 for j in range(i-19,i+1)]
        f=[p/x[i-5]-1,p/x[i-20]-1,p/x[i-60]-1,pstdev(rets),
           p/mean(x[i-19:i+1])-1,p/mean(x[i-59:i+1])-1,r[i],a[i]/p,
           bars[i].volume/mean(v),p/max(x[i-19:i+1])-1]
        if extra:
            values=[(sign,vec[i]) for sign,vec in extra]
            if any(v is None or not isfinite(v) for _,v in values):continue
            f.extend(sign*v for sign,v in values)
        if not all(isfinite(z) for z in f): raise ValueError("因子无效")
        out.append((i,bars[i].day,f))
    return out

def dataset(universe,horizon,factor_specs=()):
    if not universe or not 1<=horizon<=60: raise ValueError("学习窗口无效")
    if len({s.ticker for s in universe})!=len(universe): raise ValueError("证券重复")
    out=[]
    for s in universe:
        for i,d,f in features(s,factor_specs):
            if i+horizon<len(s.bars):
                label_end=s.bars[i+horizon].day
                if any(d<gap<=label_end for gap in s.missing_suspended_sessions):continue
                target=s.bars[i+horizon].close/s.bars[i].close-1
                out.append({"symbol":s.ticker,"day":d,"label_end":label_end,"x":f,"y":target})
    return sorted(out,key=lambda r:(r["day"],r["symbol"]))

def _split(rows,train_end,valid_end,test_end):
    # Label maturity strictly precedes the next split; purge overlapping labels.
    train=[r for r in rows if r["label_end"]<=train_end]
    valid=[r for r in rows if train_end<r["day"] and r["label_end"]<=valid_end]
    test=[r for r in rows if valid_end<r["day"] and r["label_end"]<=test_end]
    if min(map(len,(train,valid,test)))<20: raise ValueError("训练/校准/测试样本各需至少20条，且标签不得跨期")
    return train,valid,test

def _corr(a,b):
    ma,mb=mean(a),mean(b);sa,sb=pstdev(a),pstdev(b)
    return mean((x-ma)*(y-mb) for x,y in zip(a,b))/(sa*sb) if sa and sb else None

def train(universe,horizon,train_end,valid_end,test_end,backend="lightgbm"):
    if not train_end<valid_end<test_end or any(s.as_of<test_end for s in universe):
        raise ValueError("训练、校准、测试边界必须依次独立且有数据覆盖")
    rows=dataset(universe,horizon)
    tr,va,te=_split(rows,train_end,valid_end,test_end)
    if backend=="lightgbm":
        from lightgbm import LGBMRegressor
        model=LGBMRegressor(n_estimators=120,num_leaves=15,max_depth=4,learning_rate=.03,min_child_samples=10,
                            random_state=42,n_jobs=1,verbosity=-1)
    elif backend=="ridge":
        from sklearn.linear_model import Ridge
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        model=make_pipeline(StandardScaler(),Ridge(alpha=5))
    else: raise ValueError("未知模型")
    model.fit([r["x"] for r in tr],[r["y"] for r in tr])
    vp=list(map(float,model.predict([r["x"] for r in va])))
    errors=sorted(abs(p-r["y"]) for p,r in zip(vp,va))
    # Held-out validation residual empirical radius. Dependence precludes formal guarantees.
    import math
    radius=errors[min(len(errors)-1,math.ceil(.9*(len(errors)+1))-1)]
    tp=list(map(float,model.predict([r["x"] for r in te])))
    actual=[r["y"] for r in te];baseline=mean(r["y"] for r in tr)
    result={"backend":backend,"horizon":horizon,"features":list(FEATURES),
            "split":{"train_end":train_end.isoformat(),"valid_end":valid_end.isoformat(),"test_end":test_end.isoformat(),
                     "train_samples":len(tr),"calibration_samples":len(va),"test_samples":len(te)},
            "test":{"mae":mean(abs(p-y) for p,y in zip(tp,actual)),
                    "baseline_mae":mean(abs(baseline-y) for y in actual),
                    "direction_accuracy":mean((p>0)==(y>0) for p,y in zip(tp,actual)),
                    "baseline_direction_accuracy":mean((baseline>0)==(y>0) for y in actual),
                    "ic":_corr(tp,actual),"interval_coverage":mean(abs(p-y)<=radius for p,y in zip(tp,actual))},
            "residual_radius":radius,"input_digests":{s.ticker:hashlib.sha256(canonical(series_payload(s)).encode()).hexdigest() for s in universe},
            "model_version":"supervised-return-v1","limitations":["输入股票池可能有幸存者偏差；需历史成分和退市股","区间为校准样本经验残差，不承诺未来覆盖率","未以交易成本评估可实现收益"]}
    return model,result

def predict(model,series,metadata):
    if series.bars[-1].day!=series.as_of: raise ValueError("预测缺少截止日行情")
    specs=metadata.get("factor_specs",[])
    if tuple(metadata["features"])!=feature_names(specs):raise ValueError("模型因子契约不一致")
    f=features(series,specs)
    if not f or f[-1][1]!=series.as_of: raise ValueError("预测因子不完整")
    if series.as_of<date.fromisoformat(metadata["split"]["valid_end"]): raise ValueError("预测时点早于模型校准结束")
    p=float(model.predict([f[-1][2]])[0]);radius=metadata["residual_radius"];ref=series.bars[-1].close
    if not isfinite(p) or p<=-1: raise ValueError("预测结果不合法")
    return {"symbol":series.ticker,"as_of":series.as_of.isoformat(),"horizon":metadata["horizon"],"predicted_return":p,
            "reference":ref,"lower":max(0.000001,ref*(1+p-radius)),"upper":ref*(1+p+radius),
            "direction":"up" if p>0 else "down" if p<0 else "flat","model":metadata["model_version"]+":"+metadata["backend"],
            "warning":"经验误差区间，非确定目标价"}
