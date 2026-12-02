"""Content-addressed model registry. Native numeric artifacts only, never pickle."""
from contextlib import closing
from pathlib import Path
from . import evidence
from .learning import feature_names,predict
import json,hashlib
from math import isfinite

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

def _cost_records(db,ident):
    rows=db.execute("SELECT digest FROM evidence WHERE kind='model_cost_assessment' AND json_extract(body,'$.value.model_id')=? ORDER BY created_at,digest",(ident,)).fetchall()
    records=[]
    for (key,) in rows:
        item=evidence.load(db,key)["value"]
        records.append({"assessment_id":key,"source":item["evaluation"]["execution_evidence"]["source"],
                        "net_excess_return":item["evaluation"]["net_excess_return"],"decision_dates":item["evaluation"]["decision_dates"]})
    return records

def _effective(db,ident,report):
    result=admission(report)
    records=_cost_records(db,ident)
    if not records:status="unverified"
    elif any(x["net_excess_return"]<=0 for x in records):
        status="failed"
        reason="已归档真实成本对照存在未超过等权基准的结果"
        result["reasons"]=list(dict.fromkeys([*result["reasons"],reason]))
        result["status"]="rejected"
    else:status="positive_on_archived_runs"
    return {**result,"cost_validation":status,"cost_assessments":records}

def effective_admission(root,ident):
    with closing(evidence.connect(Path(root)/"registry.sqlite3")) as db:
        item=evidence.load(db,ident)
        if item["kind"]!="trained_model":raise ValueError("证据不是模型")
        return _effective(db,ident,item["value"]["report"])

def record_cost_assessment(root,ident,result,execution_db):
    """Append an assessment only after verifying the frozen model and all archived inputs.
    Does not mutate the trained model, and never grants production permission.
    """
    from .p5_validation import digest
    with closing(evidence.connect(Path(root)/"registry.sqlite3")) as db:
        item=evidence.load(db,ident)
        if item["kind"]!="trained_model":raise ValueError("证据不是模型")
        report=item["value"]["report"]
        coverage=report.get("coverage",{})
        trace=result["evidence"];execution=result["execution_evidence"]
        if coverage.get("mode")!="dated_index_membership" or trace["membership_digest"]!=coverage.get("membership_digest"):
            raise ValueError("成本检验成分与冻结模型不一致")
        if result.get("production_allowed") is not False or execution.get("archived") is not True:
            raise ValueError("需要已归档的研究成本检验")
        sources={"CNEquity":"CNEquity:daily_bars+trading_status+limit_prices","BaoStock+Tushare":"BaoStock:daily+Tushare:stk_limit"}
        if execution.get("source") not in sources:raise ValueError("执行数据来源未经支持")
        names=execution["symbols"]
        if not names or names!=sorted(set(names)) or set(names)!=set(execution["inputs"]) or set(names)!=set(trace["raw_digests"]) or set(names)!=set(trace["adjusted_digests"]):
            raise ValueError("成本检验证券覆盖不完整")
        if not set(names)<=set(report["input_digests"]):raise ValueError("成本证券超出冻结模型输入范围")
        decisions=result["decisions"];days=[d["day"] for d in decisions]
        if len(days)<2 or result["decision_dates"]!=len(days) or days!=sorted(set(days)) or not all(report["split"]["valid_end"]<d<=report["split"]["test_end"] for d in days):
            raise ValueError("成本决策窗口不一致")
        decision_names=set().union(*({x["symbol"] for x in d["scores"]} for d in decisions))
        if decision_names!=set(names):raise ValueError("成本检验未覆盖完整基准股票池")
        vals=[result["net_excess_return"],result["strategy"]["net_return"],result["equal_weight_baseline"]["net_return"]]
        if any(type(v) not in (int,float) or not isfinite(v) for v in vals) or abs(vals[0]-(vals[1]-vals[2]))>1e-12:
            raise ValueError("成本收益对照不一致")
        with closing(evidence.connect(execution_db)) as src:
            for ticker in names:
                refs=execution["inputs"][ticker]
                archived=evidence.load(src,refs["archive_id"])
                if archived["kind"]!="p5_execution_evidence":raise ValueError("执行证据类型不一致")
                value=archived["value"]
                if value["symbol"]!=ticker or value["raw"]["source"]!=sources[execution["source"]] or value["raw"]["ticker"]!=ticker or value["adjusted"]["ticker"]!=ticker:
                    raise ValueError("执行证据证券或来源不一致")
                for field,ref in (("raw","raw_digest"),("adjusted","adjusted_digest"),("corporate_actions","corporate_actions_digest")):
                    if digest(value[field])!=refs[ref]:raise ValueError("归档执行证据摘要不一致："+ticker+" "+field)
                if refs["raw_digest"]!=trace["raw_digests"][ticker] or refs["adjusted_digest"]!=trace["adjusted_digests"][ticker]:
                    raise ValueError("执行证据与实际撮合输入不一致："+ticker)
        # The model report is immutable; assessments append independently.
        key=evidence.store(db,"model_cost_assessment",{"model_id":ident,"evaluation":result})
        return key

def catalog(root):
    with closing(evidence.connect(Path(root)/"registry.sqlite3")) as db:
        rows=[]
        for ident,created in db.execute("SELECT digest,created_at FROM evidence WHERE kind='trained_model' ORDER BY created_at DESC,digest"):
            report=evidence.load(db,ident)["value"]["report"]
            rows.append({"id":ident,"created_at":created,"backend":report["backend"],
                         "split":report["split"],"test":report["test"],"admission":_effective(db,ident,report)})
        return rows

def infer(root,ident,series):
    model,report=load(root,ident)
    out=predict(model,series,report)
    return {**out,"ticker":series.ticker,"basis":series.basis,"model":ident,"admission":effective_admission(root,ident),
            "evidence":{"model_id":ident,"series_digest":hashlib.sha256(evidence.canonical(evidence.series_payload(series)).encode()).hexdigest(),"source":series.source}}
