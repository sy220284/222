"""Content-addressed model registry. Native numeric artifacts only, never pickle."""
from contextlib import closing
from pathlib import Path
from . import evidence
from .learning import FEATURES,predict
import json,hashlib

def register(root,model,report):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    backend=report["backend"]
    if backend in ("lightgbm","qlib-lightgbm"):
        booster=getattr(model,"booster_",model)
        artifact={"format":"lightgbm-text","data":booster.model_to_string()}
    elif backend=="ridge":
        scaler=model.named_steps["standardscaler"];ridge=model.named_steps["ridge"]
        artifact={"format":"ridge-numeric","mean":list(map(float,scaler.mean_)),"scale":list(map(float,scaler.scale_)),
                  "coef":list(map(float,ridge.coef_)),"intercept":float(ridge.intercept_)}
    else:raise ValueError("未知模型格式")
    payload={"report":report,"artifact":artifact}
    with closing(evidence.connect(root/"registry.sqlite3")) as db:return evidence.store(db,"trained_model",payload)

class RidgeNumeric:
    def __init__(self,a):self.a=a
    def predict(self,xs):
        a=self.a
        return [a["intercept"]+sum(c*(v-m)/s for v,m,s,c in zip(x,a["mean"],a["scale"],a["coef"],strict=True)) for x in xs]

def load(root,ident):
    with closing(evidence.connect(Path(root)/"registry.sqlite3")) as db:
        item=evidence.load(db,ident)
    if item["kind"]!="trained_model":raise ValueError("证据不是模型")
    obj=item["value"];a=obj["artifact"];report=obj["report"]
    if tuple(report["features"])!=FEATURES:raise ValueError("因子定义不兼容")
    if a["format"]=="ridge-numeric":model=RidgeNumeric(a)
    elif a["format"]=="lightgbm-text":
        from lightgbm import Booster
        model=Booster(model_str=a["data"])
    else:raise ValueError("不支持的模型格式")
    return model,report

def catalog(root):
    with closing(evidence.connect(Path(root)/"registry.sqlite3")) as db:
        return [{"id":r[0],"created_at":r[1],"backend":json.loads(r[2])["value"]["report"]["backend"],
                 "split":json.loads(r[2])["value"]["report"]["split"],"test":json.loads(r[2])["value"]["report"]["test"]} for r in db.execute("SELECT digest,created_at,body FROM evidence WHERE kind='trained_model' ORDER BY created_at DESC")]

def infer(root,ident,series):
    model,report=load(root,ident)
    out=predict(model,series,report)
    return {**out,"ticker":series.ticker,"basis":series.basis,"model":ident,
            "evidence":{"model_id":ident,"series_digest":hashlib.sha256(evidence.canonical(evidence.series_payload(series)).encode()).hexdigest(),"source":series.source}}
