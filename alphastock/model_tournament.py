"""Predeclared model selection, separate calibration and final untouched test.
Selection never sees final test labels. Numeric artifacts remain registry-compatible.
"""
from datetime import date
from collections import defaultdict
from statistics import mean,median
from math import ceil
from .learning import FEATURES,dataset,_corr,feature_names
from .evidence import canonical,series_payload
import hashlib

def _rank(values):
    order=sorted(range(len(values)),key=lambda i:values[i]);r=[0.]*len(values);i=0
    while i<len(order):
        j=i+1
        while j<len(order) and values[order[j]]==values[order[i]]:j+=1
        for k in order[i:j]:r[k]=(i+j-1)/2
        i=j
    return r

def rank_ic(rows,pred):
    by=defaultdict(list)
    for row,p in zip(rows,pred,strict=True):by[row["day"]].append((p,row["y"]))
    out=[]
    for pairs in by.values():
        if len(pairs)<3:continue
        c=_corr(_rank([p for p,y in pairs]),_rank([y for p,y in pairs]))
        if c is not None:out.append(c)
    return {"mean":mean(out) if out else None,"dates":len(out)}

def tournament(universe,horizon,train_end,selection_end,calibration_end,test_end,*,snapshots=None,coverage_min=.9,factor_budget=0):
    from lightgbm import LGBMRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    if not train_end<selection_end<calibration_end<test_end or any(s.as_of<test_end for s in universe):raise ValueError("训练、选择、校准、最终测试日期须严格独立")
    if type(factor_budget) is not int or not 0<=factor_budget<=40 or (factor_budget and snapshots is None):
        raise ValueError("因子研发预算须为0—40；扩展因子需要历史成分")
    specs=[];discovery=None
    if factor_budget:
        from .factor_lab import research
        # Physically truncate the source and snapshots before calibration.
        past=[s for s in snapshots if date.fromisoformat(s["as_of"])<=selection_end]
        names=set().union(*(set(s["members"]) for s in past))
        prefix=[s.prefix(selection_end) for s in universe if s.ticker in names and s.bars[0].day<=selection_end]
        discovery=research(prefix,train_end,selection_end,None,horizon,factor_budget,past,coverage_min)
        specs=[{"expression":r["expression"],"sign":r["sign"]} for r in discovery["selected"]]
        feature_names(specs)
    if snapshots is not None:
        from .p5_validation import dated_dataset
        segments,coverage=dated_dataset(universe,horizon,snapshots,(train_end,selection_end,calibration_end,test_end),coverage_min,specs)
    else:
        rows=dataset(universe,horizon)
        segments=[[],[],[],[]]
        for r in rows:
            d,e=r["day"],r["label_end"]
            if e<=train_end:segments[0].append(r)
            elif train_end<d and e<=selection_end:segments[1].append(r)
            elif selection_end<d and e<=calibration_end:segments[2].append(r)
            elif calibration_end<d and e<=test_end:segments[3].append(r)
        coverage={"mode":"static_research_universe","warning":"固定股票池可能有幸存者偏差"}
    if min(map(len,segments))<20:raise ValueError("四个独立时间段各需至少20个样本")
    tr,select,cal,test=segments
    def xy(rows):return [r["x"] for r in rows],[r["y"] for r in rows]
    X,y=xy(tr);V,vy=xy(select);C,cy=xy(cal);T,ty=xy(test)
    # Fixed before seeing selection. Include strongly regularized small models.
    def factories():
        return [("ridge-5","ridge",make_pipeline(StandardScaler(),Ridge(alpha=5))),
                ("ridge-100","ridge",make_pipeline(StandardScaler(),Ridge(alpha=100))),
                ("ridge-1000","ridge",make_pipeline(StandardScaler(),Ridge(alpha=1000))),
                ("lgb-small","lightgbm",LGBMRegressor(n_estimators=80,num_leaves=7,max_depth=3,min_child_samples=50,learning_rate=.03,random_state=42,n_jobs=1,verbosity=-1)),
                ("lgb-regularized","lightgbm",LGBMRegressor(n_estimators=120,num_leaves=15,max_depth=4,min_child_samples=30,reg_lambda=10,learning_rate=.03,random_state=42,n_jobs=1,verbosity=-1))]
    def mae(p,y):return mean(abs(float(a)-b) for a,b in zip(p,y,strict=True))
    def columns(rows,n):return [r[:n] for r in rows]
    ranking=[]
    widths=[("base",len(FEATURES))]+([("enriched",len(FEATURES)+len(specs))] if specs else [])
    for group,n in widths:
        for name,backend,m in factories():
            label=group+":"+name if specs else name
            m.fit(columns(X,n),y);p=m.predict(columns(V,n))
            ranking.append((mae(p,vy),label,backend,m,n))
    ranking.sort(key=lambda x:(x[0],x[1]));score,name,backend,model,width=ranking[0]
    chosen_specs=specs if width>len(FEATURES) else []
    baseline=median(y)
    base_selection=mae([baseline]*len(vy),vy)
    cp=list(map(float,model.predict(columns(C,width))))
    errors=sorted(abs(a-b) for a,b in zip(cp,cy));radius=errors[min(len(errors)-1,ceil(.9*(len(errors)+1))-1)]
    tp=list(map(float,model.predict(columns(T,width))))
    metrics={"mae":mae(tp,ty),"baseline_mae":mae([baseline]*len(ty),ty),"direction_accuracy":mean((a>0)==(b>0) for a,b in zip(tp,ty)),
             "baseline_direction_accuracy":mean((baseline>0)==(b>0) for b in ty),"ic":_corr(tp,ty),
             "rank_ic":rank_ic(test,tp),"interval_coverage":mean(abs(a-b)<=radius for a,b in zip(tp,ty))}
    return model,{"backend":backend,"model_version":"four-way-tournament-v1","horizon":horizon,"features":list(feature_names(chosen_specs)),"factor_specs":chosen_specs,"factor_discovery":discovery,"residual_radius":radius,
                  "split":{"train_end":str(train_end),"selection_end":str(selection_end),"valid_end":str(calibration_end),"test_end":str(test_end),
                           "train_samples":len(tr),"selection_samples":len(select),"calibration_samples":len(cal),"test_samples":len(test)},
                  "selection":{"winner":name,"winner_mae":score,"baseline_mae":base_selection,"beats_selection_baseline":score<base_selection,
                               "candidates":[{"name":n,"mae":v,"feature_count":width} for v,n,_,_,width in ranking]},
                  "test":metrics,"coverage":coverage,"input_digests":{s.ticker:hashlib.sha256(canonical(series_payload(s)).encode()).hexdigest() for s in universe},
                  "limitations":["最终测试集未参与选型或区间校准","样本证券覆盖由数据证据决定；存在幸存者偏差风险","未验证实际交易成本后的收益"]}
