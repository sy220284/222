"""Content-addressed model registry. Native numeric artifacts only, never pickle."""
from contextlib import closing
from pathlib import Path
from . import evidence
from .learning import feature_names,predict
import json,hashlib

def admission(report):
    t=report["test"];reasons=[]
    if report.get("selection") and not report["selection"]["beats_selection_baseline"]:reasons.append("模型选择期未优于中位数基准")
    if t["mae"]>=t["baseline_mae"]:reasons.append("平均误差未优于训练期常数基准")
    if t.get("direction_accuracy",0)<=max(.5,t.get("baseline_direction_accuracy",.5)):reasons.append("方向准确率未超过基准")
    if t.get("ic") is None or t["ic"]<=0:reasons.append("独立测试相关性无正向证据")
    if t.get("interval_coverage",0)<.8:reasons.append("经验区间覆盖不足")
    if report["split"]["test_samples"]<200:reasons.append("独立测试样本不足")
    if report.get("coverage",{}).get("mode")=="dated_index_membership":
        rank=t.get("rank_ic",{})
        if rank.get("mean") is None or rank["mean"]<=0 or rank.get("dates",0)<10:reasons.append("历史成分独立截面RankIC未通过")
        costs=report.get("cost_benchmark")
        if costs is not None and costs["net_excess_return"]<=0:reasons.append("成本后收益未超过同股票池等权基准")
    return {"status":"rejected" if reasons else "candidate_only","reasons":reasons,
            "production_allowed":False,"required":["历史成分及退市股覆盖证明","独立最终留出样本","交易成本后基准对比","人工审核"]}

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
    payload={"report":{**report,"admission":admission(report)},"artifact":artifact}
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
    names=feature_names(report.get("factor_specs",[]))
    if tuple(report["features"])!=names:raise ValueError("因子定义不兼容")
    if a["format"]=="ridge-numeric" and any(len(a[k])!=len(names) for k in ("mean","scale","coef")):raise ValueError("模型特征维数不一致")
    if a["format"]=="ridge-numeric":model=RidgeNumeric(a)
    elif a["format"]=="lightgbm-text":
        from lightgbm import Booster
        model=Booster(model_str=a["data"])
        if model.num_feature()!=len(names):raise ValueError("模型特征维数不一致")
    else:raise ValueError("不支持的模型格式")
    return model,report

def catalog(root):
    with closing(evidence.connect(Path(root)/"registry.sqlite3")) as db:
        return [{"id":r[0],"created_at":r[1],"backend":json.loads(r[2])["value"]["report"]["backend"],
                 "split":json.loads(r[2])["value"]["report"]["split"],"test":json.loads(r[2])["value"]["report"]["test"],"admission":admission(json.loads(r[2])["value"]["report"])} for r in db.execute("SELECT digest,created_at,body FROM evidence WHERE kind='trained_model' ORDER BY created_at DESC")]

def infer(root,ident,series):
    model,report=load(root,ident)
    out=predict(model,series,report)
    return {**out,"ticker":series.ticker,"basis":series.basis,"model":ident,"admission":admission(report),
            "evidence":{"model_id":ident,"series_digest":hashlib.sha256(evidence.canonical(evidence.series_payload(series)).encode()).hexdigest(),"source":series.source}}
