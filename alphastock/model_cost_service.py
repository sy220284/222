"""Frozen model cost assessment and admission evidence."""
from contextlib import closing
import os,sys
from . import evidence,evaluation,journal
from .data import CNEquity
from .series_store import restore

ACTIONS=frozenset(["model-cost-benchmark"])

def execute(workspace,name,args):
    if name not in ACTIONS:raise ValueError("未知领域操作")
    a=dict(args);basis=a.pop("basis","hfq")
    if name=="model-cost-benchmark":
        provider=a.get("provider","cnequity")
        if provider not in ("cnequity","tushare-baostock"):raise ValueError("未知执行证据供应商")
        if provider=="cnequity" and not workspace.config["cne_url"]:raise ValueError("需要配置CNEquity数据湖，或明确选择tushare-baostock直连方案")
        from .model_registry import load,record_cost_assessment,effective_admission
        from .p5_cost import evaluate_lake
        with closing(evidence.connect(workspace.path)) as db:
            receipt=journal.detail(db,a["model_run_id"])
            if receipt["action"]!="model-tournament" or receipt["status"]!="completed":raise ValueError("需要已完成的模型选型档案")
            ident=receipt["result"]["model_id"];model,report=load(workspace.root,ident)
            member_id=receipt["request"]["arguments"].get("membership_run_id")
            if not member_id:raise ValueError("固定股票池模型没有可核验的历史成分档案")
            members=journal.detail(db,member_id)
            cal=journal.detail(db,a["calendar_run_id"])
            if members["action"]!="historical-universe" or members["status"]!="completed" or cal["action"]!="trading-calendar" or cal["status"]!="completed":
                raise ValueError("历史成分或交易日历研究回执无效")
            inputs=receipt["request"]["input_series"]
            universe=[restore(evidence.load(db,x["digest"])["value"]) for x in inputs if x["basis"]=="hfq" and x["symbol"] in report["input_digests"]]
        def archive(value):
            with closing(evidence.connect(workspace.path)) as db:return evidence.store(db,"p5_execution_evidence",value)
        if provider=="cnequity":
            client=CNEquity(workspace.config["cne_url"],os.environ.get("CNE_TOKEN"))
            result=evaluate_lake(client,model,report,universe,members["result"]["snapshots"],cal["result"],archive=archive,provider=provider,**a.get("parameters",{}))
        else:
            from .tushare_execution import TushareExecution
            with TushareExecution(universe,cal["result"],log=lambda _:None) as client:
                result=evaluate_lake(client,model,report,universe,members["result"]["snapshots"],cal["result"],archive=archive,provider=provider,**a.get("parameters",{}))
        assessment_id=record_cost_assessment(workspace.root,ident,result,workspace.path)
        return {"model_id":ident,"model_run_id":a["model_run_id"],"assessment_id":assessment_id,
                "evaluation":result,"effective_admission":effective_admission(workspace.root,ident)}
    raise RuntimeError("领域操作缺少实现")
