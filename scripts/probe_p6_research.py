"""P6 real historical research acceptance, not an actual fill or exchange limit audit."""
import json
from datetime import date
from pathlib import Path
from alphastock.historical_batch import HistoricalBatch
from alphastock.p6_market import daily_pair,minutes
from alphastock.portfolio_execution import rebalance
from alphastock.walkforward import walkforward
from alphastock.minute import replay,Order
from alphastock.p5_validation import digest
from alphastock.evidence import series_payload
import argparse

START=date(2024,1,2);END=date(2024,3,29)
TICKERS=("600519.SH","000001.SZ","300750.SZ","688981.SH")
MANIFEST={"source":"BaoStock","start":str(START),"end":str(END),"tickers":TICKERS,
          "ordinary_session_assumption":True,"train":20,"test":10,"holdout":10,
          "minute_days":["2024-03-28","2024-03-29"],"version":"p6-research-v1"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--checkpoint",required=True);args=p.parse_args()
    raw={};adjusted={};receipts={}
    with HistoricalBatch(args.checkpoint,MANIFEST,log=lambda x:print(x,flush=True)) as batch:
        calendar=batch.calendar(START,END)
        days=[date.fromisoformat(d) for d in calendar["sessions"]]
        for t in TICKERS:
            print("P6 actual daily "+t,flush=True)
            s=batch.series(t,"hfq",START,END)
            life=batch.lifecycle(t);code,ex=t.split(".")
            rows=batch.session.rows("query_history_k_data_plus",ex.lower()+"."+code,
                 "date,code,open,high,low,close,preclose,volume,amount,adjustflag,tradestatus,isST",
                 start_date=str(START),end_date=str(END),frequency="d",adjustflag="3")
            r,receipt=daily_pair(t,rows,s,days,life)
            raw[t]=r;adjusted[t]=s;receipts[t]=receipt
        minute_days=[date.fromisoformat(d) for d in MANIFEST["minute_days"]]
        t="000001.SZ"
        minute_rows=batch.session.rows("query_history_k_data_plus","sz.000001",
             "date,time,code,open,high,low,close,volume,amount,adjustflag",
             start_date=str(minute_days[0]),end_date=str(minute_days[-1]),frequency="5",adjustflag="3")
        bars=minutes(t,minute_rows,raw[t],minute_days)
    opts={"capital":100000,"commission":.0003,"slippage":.001}
    rolling={t:walkforward(raw[t],adjusted[t],train=20,test=10,holdout=10,
               parameters=[(3,8),(5,12),(5,15)],expressions=["rate(close, 5)","close/mean(close, 10)-1"],
               execution=opts) for t in TICKERS}
    targets={days[0]:dict.fromkeys(TICKERS,.25),days[20]:{"600519.SH":.5,"300750.SZ":.5},days[40]:dict.fromkeys(TICKERS,.25),days[-2]:{}}
    group=rebalance(raw,adjusted,targets,**opts)
    first=bars[0].start;second=bars[48].start
    orders=[Order("buy",t,first,"buy",1000),Order("same_day_locked",t,bars[12].start,"sell",100),
            Order("next_day_sell",t,second,"sell",1000)]
    minute=replay(bars,orders,capital=100000,participation=.01,slippage=0)
    if not all(r["final_holdout"] and any(f["test_fills"] for f in r["folds"]+[r["final_holdout"]]) for r in rolling.values()):
        raise ValueError("真实滚动回测未产生可核验成交")
    if not group["orders"] or not minute["fills"] or not any(x["side"]=="buy" for x in minute["fills"]):
        raise ValueError("真实组合或分钟回放缺成交")
    assert all(n["cash"]>=0 for n in group["equity"])
    assert next(o for o in minute["orders"] if o["id"]=="same_day_locked")["status"]=="rejected"
    report={"manifest":MANIFEST,"calendar_digest":digest(calendar),"daily_bars":sum(len(s.bars) for s in raw.values()),"minute_bars":len(bars),
            "inputs":{t:{"raw":digest(series_payload(raw[t])),"hfq":digest(series_payload(adjusted[t])),**receipts[t]} for t in TICKERS},
            "minute_provider_digest":digest(minute_rows),"rolling":rolling,"portfolio":group,"minute":minute,"production_allowed":False,
            "scope":"实际历史行情和成交量、成交额；普通限价按历史规则推算；模拟成交，无真实交易所限价、开盘队列或成交回报"}
    path=Path(args.checkpoint)/"p6-report.json"
    path.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps({"manifest":MANIFEST,"daily_bars":report["daily_bars"],"minute_bars":len(bars),
        "rolling":{t:{"folds":len(r["folds"]),"mean_test_return":r["mean_test_return"],"mean_baseline_return":r["mean_baseline_return"],
                      "holdout_return":r["final_holdout"]["test_return"],"holdout_baseline":r["final_holdout"]["baseline_return"]} for t,r in rolling.items()},
        "portfolio":{"orders":len(group["orders"]),"return":group["net_return"],"drawdown":group["max_drawdown"]},
        "minute":{"fills":len(minute["fills"]),"orders":minute["orders"],"cash":minute["cash"],"return":minute["net_return"]},
        "scope":report["scope"],"production_allowed":False},ensure_ascii=False,allow_nan=False),flush=True)

if __name__=="__main__":main()
