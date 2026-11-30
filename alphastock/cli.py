import argparse,json,os
from datetime import date
from .data import csv_series,CNEquity
from .analysis import report
from .backtest import run,ma_cross

def main():
    p=argparse.ArgumentParser(prog="alphastock")
    p.add_argument("action",choices=["analyze","backtest"])
    p.add_argument("--symbol",required=True);p.add_argument("--as-of",required=True,type=date.fromisoformat)
    p.add_argument("--basis",choices=["raw","qfq","hfq"],required=True)
    src=p.add_mutually_exclusive_group(required=True);src.add_argument("--csv");src.add_argument("--cne-url")
    p.add_argument("--start",type=date.fromisoformat);p.add_argument("--raw-csv");p.add_argument("--benchmark")
    a=p.parse_args()
    if a.csv: s=csv_series(a.csv,a.symbol,a.basis,a.as_of)
    else:
        if not a.start: p.error("CNEquity 需要 --start")
        s=CNEquity(a.cne_url,os.environ.get("CNE_TOKEN")).bars(a.symbol,a.basis,a.start,a.as_of)
    if a.action=="analyze":
        if a.benchmark and not a.csv: p.error("当前基准输入仅支持同 CSV")
        benchmark=csv_series(a.csv,a.benchmark,a.basis,a.as_of) if a.benchmark else None
        result=report(s,benchmark)
    else:
        if not a.raw_csv: p.error("回测需要 --raw-csv")
        raw=csv_series(a.raw_csv,a.symbol,"raw",a.as_of)
        result=run(raw,s,ma_cross(s))
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__": main()
