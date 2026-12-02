"""Compose previously executed prediction results into one time-consistent evidence pack."""
from hashlib import sha256
from . import evidence,journal

FIELDS={
    "forecast":("model","horizon","reference","lower","median","upper","direction","samples","historical_positive_fraction","limitations"),
    "model-predict":("model","horizon","predicted_return","reference","lower","upper","direction","warning","admission"),
    "kronos":("source","distribution","revisions","limitations")
}

def digest(payload):return sha256(evidence.canonical(payload).encode()).hexdigest()

def archived_predictions(db,series,run_ids,restore):
    if not isinstance(run_ids,list) or len(run_ids)>12 or any(type(i) is not int or i<1 for i in run_ids) or len(set(run_ids))!=len(run_ids):
        raise ValueError("预测记录须为最多12个不同的正整数编号")
    facts={};current=evidence.series_payload(series)
    for ident in run_ids:
        receipt=journal.detail(db,ident)
        action=receipt["action"];out=receipt["result"]
        if receipt["status"]!="completed" or action not in FIELDS or not isinstance(out,dict):
            raise ValueError("需要已完成的统计预测、模型推理或Kronos记录："+str(ident))
        if out.get("ticker",out.get("symbol"))!=series.ticker or out.get("basis")!=series.basis or out.get("as_of")!=series.as_of.isoformat():
            raise ValueError("预测记录证券、复权口径或截至日不一致："+str(ident))
        matches=[r for r in receipt["request"]["input_series"] if r["symbol"]==series.ticker and r["basis"]==series.basis]
        if len(matches)!=1:raise ValueError("预测档案缺唯一行情输入")
        archived=restore(evidence.load(db,matches[0]["digest"])["value"]).prefix(series.as_of)
        if evidence.series_payload(archived)!=current:
            raise ValueError("预测档案与当前行情快照不一致："+str(ident))
        fields={k:out[k] for k in FIELDS[action] if k in out}
        if action=="kronos":
            if not isinstance(fields.get("distribution"),list) or not fields["distribution"]:
                raise ValueError("Kronos预测档案缺分布")
            fields["sample_paths"]=len(out.get("paths",[]))
            from .model_quality import kronos_quality
            fields["retrospective_quality"]=kronos_quality(fields.get("revisions"))
        elif any(k not in fields for k in ("horizon","lower","upper","reference","model")):
            raise ValueError("预测档案缺价格区间或模型标识")
        facts["prediction_"+str(ident)]={"as_of":series.as_of.isoformat(),"ticker":series.ticker,
            "basis":series.basis,"action":action,"run_id":ident,"input_sha256":digest(current),
            "full_result_sha256":digest(out),"prediction":fields,
            "note":"研究预测，保留独立方法与期限；不构成已校准概率或实盘收益承诺"}
    return facts
