"""Run market-wide roster and priced-observation audit, without paid APIs."""
import argparse,json
from datetime import date
from pathlib import Path
from alphastock.historical_batch import HistoricalBatch
from alphastock.market_coverage import audit
from probe_p5_dated import start,bounds,decision_dates

MANIFEST={"scope":"P5 market coverage v1","provider":"BaoStock+TDX","start":str(start),"end":str(bounds[-1]),
          "bounds":[str(d) for d in bounds],"snapshots_per_period":12,"contract":"p5-dated-v2"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--checkpoint",required=True);args=p.parse_args()
    root=Path(args.checkpoint)
    with HistoricalBatch(root,MANIFEST,log=lambda s:print(s,flush=True)) as batch:
        cal=batch.calendar(start,bounds[-1]);days=decision_dates([date.fromisoformat(d) for d in cal["sessions"]])
        pairs=[]
        for n,d in enumerate(days,1):
            print("market snapshot "+str(n)+"/"+str(len(days))+" "+str(d),flush=True)
            pairs.append((batch.roster(d),batch.package(d)))
        def life(t):
            print("historical lifecycle "+t,flush=True)
            return batch.lifecycle(t)
        report=audit(pairs,batch.roster(bounds[-1]),life)
    report["manifest"]=MANIFEST
    (root/"coverage-report.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("snapshots","confirmed_delisted","not_delisted_by_end","unknown_lifecycle")}|{"confirmed_delisted_count":len(report["confirmed_delisted"]),"unknown_lifecycle_count":len(report["unknown_lifecycle"]),"not_delisted_by_end_count":len(report["not_delisted_by_end"])},ensure_ascii=False,allow_nan=False),flush=True)

if __name__=="__main__":main()
