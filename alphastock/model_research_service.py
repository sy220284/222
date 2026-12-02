"""Model experimentation, inference and research synthesis."""
from datetime import date,timedelta
from contextlib import closing
import os,sys
from . import evidence,evaluation,journal
from .series_store import restore

ACTIONS=frozenset(["rl-research","model-tournament","train","kronos","research","deepseek-research","model-predict","record","evaluate"])

def execute(workspace,name,args):
    if name not in ACTIONS:raise ValueError("未知领域操作")
    a=dict(args);basis=a.pop("basis","hfq")
    w=workspace.workbench(basis)
    if name=="rl-research":
        from .rl import experiment
        raw,signal=w._pair(a["ticker"],a.get("as_of"))
        result=experiment(raw,signal,date.fromisoformat(a["train_end"]),date.fromisoformat(a["test_end"]),a.get("steps",512),engine=a.get("engine","sb3"))
    elif name=="model-tournament":
        from .model_tournament import tournament
        from .model_registry import register,admission
        snapshots=None
        if a.get("membership_run_id"):
            with closing(evidence.connect(workspace.path)) as db:receipt=journal.detail(db,a["membership_run_id"])
            if receipt["action"]!="historical-universe" or receipt["status"]!="completed":raise ValueError("需要已核验的历史成分股研究记录")
            snapshots=receipt["result"]["snapshots"]
        bounds=tuple(date.fromisoformat(a[k]) for k in ("train_end","selection_end","calibration_end","test_end"))
        universe=list(w.adjusted.values())
        model,report=tournament(universe,a["horizon"],*bounds,snapshots=snapshots,coverage_min=a.get("coverage_min",.9),factor_budget=a.get("factor_budget",0))
        if a.get("calendar_run_id"):
            if snapshots is None:raise ValueError("成本对照必须使用历史成分股记录")
            with closing(evidence.connect(workspace.path)) as db:receipt=journal.detail(db,a["calendar_run_id"])
            if receipt["action"]!="trading-calendar" or receipt["status"]!="completed":raise ValueError("需要已核验的交易日历记录")
            from .p5_validation import cost_benchmark
            from .backtest import CorporateAction
            events={k:[CorporateAction.from_payload(e) for e in v] for k,v in a.get("actions",{}).items()}
            report["cost_benchmark"]=cost_benchmark(model,universe,w.raw,snapshots,bounds[2],bounds[3],receipt["result"],coverage_min=a.get("coverage_min",.9),actions=events,factor_specs=report["factor_specs"],**a.get("cost_parameters",{}))
        report={**report,"admission":admission(report)}
        result={"model_id":register(workspace.root,model,report),"evaluation":report}
    elif name=="train":
        from .learning import train,predict
        params=(list(w.adjusted.values()),a["horizon"],*(date.fromisoformat(a[k]) for k in ("train_end","valid_end","test_end")))
        if a["backend"]=="qlib":
            from .qlib_runtime import train_qlib
            model,report=train_qlib(*params,workspace.root/"models")
        else:model,report=train(*params,a["backend"])
        from .model_registry import register,admission
        report={**report,"admission":admission(report)}
        model_id=register(workspace.root,model,report)
        result={"model_id":model_id,"evaluation":report,"predictions":[predict(model,s,report) for s in w.adjusted.values() if s.bars[-1].day==s.as_of]}
    elif name=="kronos":
        if not workspace.config["kronos_checkout"]:raise ValueError("启动时尚未配置已审查的 Kronos 源码")
        result=workspace.model_center.kronos(w._get(a["ticker"],a.get("as_of")),[date.fromisoformat(x) for x in a["future_sessions"]],a.get("paths",10))
    elif name in ("research","deepseek-research"):
        from .research import archived_data,build,synthesize,synthesize_deepseek
        selected=a.get("sources",[])
        allowed={"flows","sina-flow","chip","chip-model","dragon-tiger","announcements","news","fundamentals","financial-reconstruction","financial-analysis","financial-risk","industry-events","industry-chain","historical-industry"}
        if not isinstance(selected,list) or any(x not in allowed for x in selected):raise ValueError("研究证据来源无效")
        s=w._get(a["ticker"],a.get("as_of"));failures={}
        from .prediction_evidence import archived_predictions
        with closing(evidence.connect(workspace.path)) as db:
            extras=archived_predictions(db,s,a.get("prediction_run_ids",[]),restore)
            extras.update(archived_data(db,s,a.get("evidence_run_ids",[])))
        for source_name in dict.fromkeys(selected):
            try:
                extras[source_name]=workspace.dispatch(source_name,{"ticker":s.ticker,"as_of":s.as_of.isoformat(),"start":a.get("start",s.bars[0].day.isoformat())})
            except (ValueError,RuntimeError,ImportError,OSError) as e:
                failures[source_name]=str(e)[:300]
        result=build(w,s.ticker,s.as_of.isoformat(),a.get("benchmark"),a.get("sector"),extra=extras,db_path=workspace.path)
        result["unavailable_sources"]=failures
        if name=="deepseek-research" or a.get("interpret"):
            if name=="research" and workspace.config["llm_endpoint"]:
                result=synthesize(result,workspace.config["llm_endpoint"],workspace.config["llm_model"],os.environ.get("ALPHASTOCK_LLM_KEY"))
            else:result=synthesize_deepseek(result,a.get("mode",workspace.config["deepseek_mode"]))
    elif name=="model-predict":
        from .model_registry import infer
        result=infer(workspace.root,a["model_id"],w._get(a["ticker"],a.get("as_of")))
    elif name=="record":
        if a.get("model_id"):
            from .model_registry import infer
            f=infer(workspace.root,a["model_id"],w._get(a["ticker"],a.get("as_of")))
        else:f=w.forecast(a["ticker"],a.get("as_of"),a.get("horizon",5))
        with closing(evaluation.connect(workspace.ledger)) as db:
            ident=evaluation.record(db,**{k:f[k] for k in ("ticker","as_of","horizon","reference","lower","upper","direction","basis","model","evidence")})
        result={**f,"prediction_id":ident}
    elif name=="evaluate":
        with closing(evaluation.connect(workspace.ledger)) as db:result=evaluation.persist_outcome(db,a["prediction_id"],w._get(a["ticker"],a.get("as_of")))
    else:raise ValueError("未知模型研究操作")
    return result
