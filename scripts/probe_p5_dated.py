"""Predeclared real dated SSE50 sample; resumable local acquisition."""
from datetime import date
from tempfile import TemporaryDirectory
from pathlib import Path
import argparse,json
from alphastock.historical_batch import HistoricalBatch
from alphastock.model_tournament import tournament
from alphastock.model_registry import register,admission

start=date(2021,1,1)
bounds=(date(2022,12,30),date(2023,12,29),date(2025,12,31),date(2026,11,30))
manifest={"provider":"BaoStock:0.9.4","index":"000016.SH","start":str(start),
          "bounds":[str(d) for d in bounds],"snapshots_per_period":12,
          "horizon":5,"coverage_min":.9,"factor_budget":40,"contract":"p5-dated-v2"}

def decision_dates(sessions):
    windows=[(date(2022,1,1),bounds[0]),(date(2023,1,1),bounds[1]),
             (date(2024,1,1),bounds[2]),(date(2026,1,1),bounds[3])]
    dates=[]
    for a,b in windows:
        days=[d for d in sessions if a<=d<=b][:-5]
        if len(days)<24:raise RuntimeError("真实交易日历覆盖不足")
        dates.extend(days[i*(len(days)-1)//11] for i in range(12))
    return dates

def load_inputs(root,offline=False):
    with HistoricalBatch(root,manifest,log=lambda s:print(s,flush=True),offline=offline) as batch:
        cal=batch.calendar(start,bounds[-1]);sessions=[date.fromisoformat(d) for d in cal["sessions"]]
        dates=decision_dates(sessions)
        snapshots=[]
        for i,d in enumerate(dates,1):
            snapshots.append(batch.members("000016.SH",d))
            print(f"snapshot {i}/{len(dates)} {d}; saved={batch.count()}",flush=True)
        symbols=sorted(set().union(*(set(s["members"]) for s in snapshots)))
        u=[]
        for i,t in enumerate(symbols,1):
            print(f"history {i}/{len(symbols)} {t}",flush=True)
            s=batch.series(t,"hfq",start,bounds[-1]);u.append(s)
            print(f"  rows={len(s.bars)} saved={batch.count()}",flush=True)
    return cal,snapshots,u

def run(root):
    cal,snapshots,u=load_inputs(root)
    model,report=tournament(u,5,*bounds,snapshots=snapshots,coverage_min=.9,factor_budget=40)
    ident=register(Path(root)/"models",model,report)
    result={"model_id":ident,"index":"000016.SH","symbols":len(u),
            "bars":sum(len(s.bars) for s in u),"snapshots":len(snapshots),
            "split":report["split"],"coverage":report["coverage"],"selection":report["selection"],
            "test":report["test"],"admission":admission(report),"factors":report["factor_discovery"],
            "model_features":report["features"],"cost_benchmark":"unverified: requires paired execution evidence, historical limit bands and corporate actions"}
    print(json.dumps(result,ensure_ascii=False,allow_nan=False),flush=True)
    (Path(root)/"report.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--checkpoint",required=True)
    run(parser.parse_args().checkpoint)
