"""Fit Qlib's actual LGBModel on a purged in-memory cross-sectional DatasetH."""
from statistics import mean
from datetime import date
from pathlib import Path
from .learning import FEATURES,dataset,_split,_corr,features
import hashlib
from .evidence import series_payload,canonical

def train_qlib(universe,horizon,train_end,valid_end,test_end,workspace):
    import pandas as pd
    import qlib
    from qlib.data.dataset import DatasetH
    from qlib.data.dataset.handler import DataHandlerLP
    from qlib.contrib.model.gbdt import LGBModel
    from qlib.workflow import R
    if not train_end<valid_end<test_end or any(s.as_of<test_end for s in universe):
        raise ValueError("独立训练、验证、测试日期无效")
    tr,va,te=_split(dataset(universe,horizon),train_end,valid_end,test_end)
    path=Path(workspace).resolve();path.mkdir(parents=True,exist_ok=True)
    # Handler uses static verified input, never queries a different Qlib data provider.
    qlib.init(provider_uri=str(path/"unused_provider"),region="cn",
              exp_manager={"class":"MLflowExpManager","module_path":"qlib.workflow.expm",
                           "kwargs":{"uri":"sqlite:///"+str(path/"mlflow.sqlite3"),"default_exp_name":"alphastock"}})
    rows=tr+va+te
    idx=pd.MultiIndex.from_tuples([(pd.Timestamp(r["day"]),r["symbol"]) for r in rows],names=["datetime","instrument"])
    cols=pd.MultiIndex.from_tuples([("feature",k) for k in FEATURES]+[("label","return")])
    frame=pd.DataFrame([r["x"]+[r["y"]] for r in rows],index=idx,columns=cols).sort_index()
    handler=DataHandlerLP.from_df(frame)
    def segment(r): return (min(x["day"] for x in r).isoformat(),max(x["day"] for x in r).isoformat())
    ds=DatasetH(handler=handler,segments={"train":segment(tr),"valid":segment(va),"test":segment(te)})
    model=LGBModel(num_boost_round=100,early_stopping_rounds=15,num_leaves=15,max_depth=4,
                   learning_rate=.03,seed=42,num_threads=1)
    with R.start(experiment_name="alphastock"):
        model.fit(ds,verbose_eval=0)
        p=model.predict(ds,segment="test")
        v=model.predict(ds,segment="valid")
    truth=frame.loc[p.index,("label","return")].tolist()
    val_truth=frame.loc[v.index,("label","return")].tolist()
    residuals=sorted(abs(float(a)-float(b)) for a,b in zip(v,val_truth))
    import math
    radius=residuals[min(len(residuals)-1,math.ceil(.9*(len(residuals)+1))-1)]
    pred=list(map(float,p))
    report={"backend":"qlib-lightgbm","model_version":"qlib-0.9.7-lgb","horizon":horizon,
            "features":list(FEATURES),"residual_radius":radius,
            "split":{"train_end":train_end.isoformat(),"valid_end":valid_end.isoformat(),"test_end":test_end.isoformat(),
                     "train_samples":len(tr),"calibration_samples":len(va),"test_samples":len(te)},
            "test":{"mae":mean(abs(a-b) for a,b in zip(pred,truth)),
                    "baseline_mae":mean(abs(mean(x["y"] for x in tr)-b) for b in truth),
                    "ic":_corr(pred,truth),"direction_accuracy":mean((a>0)==(b>0) for a,b in zip(pred,truth)),
                    "baseline_direction_accuracy":mean((mean(x["y"] for x in tr)>0)==(b>0) for b in truth),
                    "interval_coverage":mean(abs(a-b)<=radius for a,b in zip(pred,truth))},
            "input_digests":{s.ticker:hashlib.sha256(canonical(series_payload(s)).encode()).hexdigest() for s in universe},
            "limitations":["验证集同时用于早停及区间估计；需要独立最终测试","股票池历史覆盖由调用方保证"]}
    # The native booster supports numerical feature inference without arbitrary pickle.
    model_path=path/("qlib-lightgbm-"+hashlib.sha256(canonical(report).encode()).hexdigest()[:16]+".txt")
    model.model.save_model(str(model_path))
    report["artifact"]={"path":str(model_path),"sha256":hashlib.sha256(model_path.read_bytes()).hexdigest()}
    return model.model,report
