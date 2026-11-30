import argparse,json,os
from datetime import date
from .data import csv_series,csv_universe,CNEquity,baostock_series
from .service import Workbench
from .integrations import alphasift_screen

def main():
    p=argparse.ArgumentParser(prog="alphastock")
    p.add_argument("action",choices=["analyze","backtest","screen","walkforward","portfolio","web","mcp","alphasift"])
    p.add_argument("--symbol");p.add_argument("--as-of",type=date.fromisoformat)
    p.add_argument("--basis",choices=["raw","qfq","hfq"])
    src=p.add_mutually_exclusive_group();src.add_argument("--csv");src.add_argument("--cne-url");src.add_argument("--baostock",action="store_true")
    p.add_argument("--start",type=date.fromisoformat);p.add_argument("--raw-csv");p.add_argument("--benchmark")
    p.add_argument("--short",type=int,default=5);p.add_argument("--long",type=int,default=20);p.add_argument("--train",type=int,default=120);p.add_argument("--test",type=int,default=30)
    p.add_argument("--limit",type=int,default=20);p.add_argument("--weights");p.add_argument("--port",type=int,default=8765)
    p.add_argument("--strategy",default="balanced_alpha")
    a=p.parse_args()
    if a.action=="alphasift":
        result=alphasift_screen(a.strategy,a.limit)
    else:
        if not a.as_of or not a.basis: p.error("需要 --as-of 和 --basis")
        if a.csv:
            adjusted=csv_universe(a.csv,a.basis,a.as_of)
        else:
            if not a.symbol or not a.start or not(a.cne_url or a.baostock): p.error("需要数据源、--symbol、--start")
            series=CNEquity(a.cne_url,os.environ.get("CNE_TOKEN")).bars(a.symbol,a.basis,a.start,a.as_of) if a.cne_url else baostock_series(a.symbol,a.basis,a.start,a.as_of)
            adjusted={series.ticker:series}
        raw=csv_universe(a.raw_csv,"raw",a.as_of) if a.raw_csv else None
        w=Workbench(adjusted,raw)
        if a.action=="web":
            from .web import serve
            serve(w,a.port);return
        if a.action=="mcp":
            from .mcp import serve
            serve(w);return
        if a.action=="screen": result=w.screen(limit=a.limit)
        elif a.action=="portfolio":
            if not a.weights: p.error("需要 --weights JSON对象")
            result=w.portfolio(json.loads(a.weights),benchmark=a.benchmark)
        else:
            if not a.symbol: p.error("需要 --symbol")
            if a.action=="analyze": result=w.analyze(a.symbol,benchmark=a.benchmark)
            elif a.action=="backtest": result=w.backtest(a.symbol,short=a.short,long=a.long)
            else: result=w.walkforward(a.symbol,train=a.train,test=a.test)
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__": main()
