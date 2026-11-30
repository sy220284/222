import argparse,json,os
from datetime import date
from .data import csv_series,csv_universe,CNEquity,baostock_series
from .service import Workbench
from .integrations import alphasift_screen

def main():
    p=argparse.ArgumentParser(prog="alphastock")
    p.add_argument("action",choices=["analyze","backtest","screen","walkforward","portfolio","web","mcp","alphasift","forecast","record","evaluate","predictions","market","fundamentals","vibe","vibe-config"])
    p.add_argument("--symbol");p.add_argument("--as-of",type=date.fromisoformat)
    p.add_argument("--basis",choices=["raw","qfq","hfq"])
    src=p.add_mutually_exclusive_group();src.add_argument("--csv");src.add_argument("--cne-url");src.add_argument("--baostock",action="store_true")
    p.add_argument("--start",type=date.fromisoformat);p.add_argument("--raw-csv");p.add_argument("--benchmark")
    p.add_argument("--short",type=int,default=5);p.add_argument("--long",type=int,default=20);p.add_argument("--train",type=int,default=120);p.add_argument("--test",type=int,default=30)
    p.add_argument("--limit",type=int,default=20);p.add_argument("--weights");p.add_argument("--port",type=int,default=8765)
    p.add_argument("--strategy",default="balanced_alpha")
    p.add_argument("--horizon",type=int,default=5);p.add_argument("--ledger");p.add_argument("--prediction-id",type=int)
    p.add_argument("--market-json");p.add_argument("--tool");p.add_argument("--arguments",default="{}")
    a=p.parse_args()
    if a.action=="vibe":
        from .vibe import query
        if not a.tool: p.error("需要 --tool")
        result=query(a.tool,json.loads(a.arguments))
    elif a.action=="vibe-config":
        from .vibe import agent_config
        if not(a.csv and a.basis and a.as_of): p.error("需要 CSV、口径、截止日期")
        result=agent_config(a.csv,a.basis,a.as_of.isoformat(),a.raw_csv)
    elif a.action=="predictions":
        from .evaluation import connect,list_predictions
        if not a.ledger: p.error("需要 --ledger")
        db=connect(a.ledger)
        try: result=list_predictions(db)
        finally: db.close()
    elif a.action=="market":
        from .market import Pool,sentiment
        if not a.market_json: p.error("需要 --market-json")
        with open(a.market_json,encoding="utf-8") as f: obj=json.load(f)
        def parse(x): return Pool(date.fromisoformat(x["day"]),x["boards"],frozenset(x["broken"]),x["complete"],x["source"])
        result=sentiment(parse(obj["previous"]),parse(obj["current"]),obj["returns"])
    elif a.action=="fundamentals":
        if not(a.cne_url and a.symbol and a.as_of): p.error("需要 CNEquity 接口、证券和截止日期")
        result=CNEquity(a.cne_url,os.environ.get("CNE_TOKEN")).fundamentals(a.symbol,a.as_of)
    elif a.action=="alphasift":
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
            elif a.action=="walkforward": result=w.walkforward(a.symbol,train=a.train,test=a.test)
            elif a.action=="forecast": result=w.forecast(a.symbol,horizon=a.horizon)
            else:
                from .evaluation import connect,record,persist_outcome
                if not a.ledger: p.error("需要 --ledger")
                db=connect(a.ledger)
                try:
                    if a.action=="record":
                        f=w.forecast(a.symbol,horizon=a.horizon)
                        ident=record(db,**{k:f[k] for k in ("ticker","as_of","horizon","reference","lower","upper","direction","basis","model","evidence")})
                        result={**f,"prediction_id":ident}
                    else:
                        if a.prediction_id is None: p.error("需要 --prediction-id")
                        result=persist_outcome(db,a.prediction_id,w._get(a.symbol))
                finally: db.close()
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__": main()
