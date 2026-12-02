"""Actual BaoStock 2026 daily data + pinned real Kronos weights; fixed sample."""
import argparse,json
from datetime import date
from pathlib import Path
from alphastock.historical_batch import HistoricalBatch
from alphastock.model_runtime import KronosRuntime
from alphastock.kronos_validation import evaluate

START=date(2023,1,1)
END=date(2026,11,30)
TICKERS=("600519.SH","601318.SH","000001.SZ")
MONTHS=("2026-02","2026-05","2026-08","2026-11")
HORIZON=5
PATHS=12
SEED=222
MANIFEST={"provider":"BaoStock:0.9.4","start":str(START),"end":str(END),"symbols":TICKERS,"months":MONTHS,
          "horizon":HORIZON,"paths":PATHS,"seed":SEED,"contract":"kronos-real-v1"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--checkout",required=True);p.add_argument("--checkpoint",required=True);args=p.parse_args()
    root=Path(args.checkpoint)
    with HistoricalBatch(root,MANIFEST,log=lambda s:print(s,flush=True)) as batch:
        cal=batch.calendar(START,END)
        universe=[batch.series(t,"hfq",START,END) for t in TICKERS]
    origins=[next(date.fromisoformat(d) for d in cal["sessions"] if d.startswith(m)) for m in MONTHS]
    import torch
    torch.set_num_threads(2)
    torch.manual_seed(SEED)
    runtime=KronosRuntime(args.checkout)
    def predict(s,days,paths):
        print("Kronos real "+s.ticker+" "+str(s.as_of),flush=True)
        return runtime.predict(s,days,paths)
    report=evaluate(universe,cal,origins,predict,horizon=HORIZON,paths=PATHS)
    report["seed"]=SEED
    report["revisions"]=runtime.revisions
    report["manifest"]=MANIFEST
    (root/"kronos-report.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},ensure_ascii=False,allow_nan=False),flush=True)

if __name__=="__main__":main()
