"""Domain boundary for deterministic local research, shared by direct and worker calls.

The caller owns journaling and the immutable snapshot. This domain neither
changes active data nor accesses cloud services, model providers or the network.
"""
from contextlib import closing
from datetime import date
from . import evidence,journal,series_store

WORKBENCH_ACTIONS=frozenset({"analyze","technical","screen","backtest","walkforward",
                             "portfolio","forecast","daily-signals"})

def execute(workspace,name,args):
    if name not in series_store.LOCAL_ACTIONS:
        raise ValueError("未知本地研究操作")
    a=dict(args);basis=a.pop("basis","hfq")
    if name=="minute-replay":
        from .minute import from_json
        return from_json(a)
    if name=="minute-strategy":
        from .minute_strategy import run
        return run(a)
    if name in series_store.LOCAL_SINGLE:
        key=(a["ticker"].upper(),basis)
        snap=workspace._active_snapshot
        if snap is None:snap=series_store.snapshot(workspace.path)
        if key not in snap or snap[key][1]["asset_type"]!="stock":
            raise KeyError("指定证券行情不存在："+key[0])
    w=workspace.workbench(basis)
    if name in WORKBENCH_ACTIONS:
        return w.dispatch(name,a)
    if name=="portfolio-backtest":
        from .portfolio_execution import from_payload
        return from_payload(w,a)
    if name=="event-study":
        from .events import event_study
        return event_study(w._get(a["ticker"],a.get("as_of")),w._benchmark(a["benchmark"],a.get("as_of")),a["events"])
    if name=="factor-lab":
        from .factor_lab import research
        snapshots=None
        if a.get("membership_run_id"):
            with closing(evidence.connect(workspace.path)) as db:
                receipt=journal.detail(db,a["membership_run_id"])
            if receipt["action"]!="historical-universe" or receipt["status"]!="completed":
                raise ValueError("需要已核验的历史成分股研究记录")
            snapshots=receipt["result"]["snapshots"]
        return research(list(w.adjusted.values()),*(date.fromisoformat(a[k]) for k in ("train_end","selection_end","test_end")),a.get("horizon",5),a.get("budget",40),snapshots,a.get("coverage_min",.9),a.get("top_k",5))
    if name=="factor-research":
        from .factors import experiment
        return experiment(list(w.adjusted.values()),a["expressions"],a["horizon"],date.fromisoformat(a["train_end"]),date.fromisoformat(a["test_end"]))
    if name=="wave-calibration":
        from .wave_research import calibrate
        return calibrate(w._get(a["ticker"],a.get("as_of")),a.get("threshold",.05),a.get("horizon",20),date.fromisoformat(a["split"]),a.get("min_samples",20))
    if name=="wave-validation":
        from .wave_research import validate_targets
        return validate_targets(w._get(a["ticker"],a.get("as_of")),a.get("threshold",.05),a.get("horizon",20),date.fromisoformat(a["start"]) if a.get("start") else None)
    raise RuntimeError("本地研究操作未绑定实现")
