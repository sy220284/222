"""P6 real historical research acceptance, not an actual fill or exchange limit audit."""
import json
from datetime import date
from pathlib import Path
from alphastock.historical_batch import HistoricalBatch
from alphastock.p6_market import daily_pair,minutes,minute_coverage_audit
from alphastock.portfolio_execution import rebalance
from alphastock.walkforward import walkforward
from alphastock.daily_strategy import targets as signal_targets
from alphastock.backtest import run
from alphastock.service import Workbench
from alphastock.minute import replay,Order
from alphastock.p5_validation import digest
from alphastock.evidence import series_payload
import argparse

START=date(2024,1,2);END=date(2024,3,29)
TICKERS=("600519.SH","000001.SZ","300750.SZ","688981.SH")
MANIFEST={"source":"BaoStock","start":str(START),"end":str(END),"tickers":TICKERS,
          "ordinary_session_assumption":True,"train":20,"test":10,"holdout":10,
          "minute_days":["2024-03-28","2024-03-29"],"daily_capital":1000000,"version":"p6-research-v3","native_conditions":[{"left":"close","op":">","right":"field:ma20"}],"dsl":"rate(close, 5)"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--checkpoint",required=True);p.add_argument("--mode",choices=["daily","minute","diagnostic"],required=True);args=p.parse_args()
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
        if args.mode in ("minute","diagnostic"):
            minute_days=[date.fromisoformat(d) for d in MANIFEST["minute_days"]]
            t="000001.SZ"
            minute_rows=batch.session.rows("query_history_k_data_plus","sz.000001",
                 "date,time,code,open,high,low,close,volume,amount,adjustflag",
                 start_date=str(minute_days[0]),end_date=str(minute_days[-1]),frequency="5",adjustflag="3")
            if args.mode=="diagnostic":
                packages={d:batch.package(d) for d in minute_days}
                out=minute_coverage_audit(t,minute_rows,raw[t],minute_days,packages)
                (Path(args.checkpoint)/"minute-diagnostic.json").write_text(json.dumps(out,ensure_ascii=False,allow_nan=False),encoding="utf-8")
                print(json.dumps(out,ensure_ascii=False,allow_nan=False),flush=True)
                return
            bars=minutes(t,minute_rows,raw[t],minute_days)
    if args.mode=="minute":
        t="000001.SZ";first=bars[0].start;second=bars[48].start
        orders=[Order("buy",t,first,"buy",1000),Order("same_day_locked",t,bars[12].start,"sell",100),
                Order("next_day_sell",t,second,"sell",1000)]
        out=replay(bars,orders,capital=100000,participation=.01,slippage=0)
        assert out["fills"] and any(x["side"]=="buy" for x in out["fills"])
        assert next(o for o in out["orders"] if o["id"]=="same_day_locked")["status"]=="rejected"
        report={"manifest":MANIFEST,"minute_bars":len(bars),"minute_provider_digest":digest(minute_rows),"minute":out,
                "production_allowed":False,"scope":"实际分钟量额上的VWAP模拟，普通限价为规则推算"}
        (Path(args.checkpoint)/"minute-report.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        print(json.dumps({"minute_bars":len(bars),"fills":len(out["fills"]),"orders":out["orders"],"return":out["net_return"],"scope":report["scope"]},ensure_ascii=False))
        return
    opts={"capital":MANIFEST["daily_capital"],"commission":.0003,"slippage":.001}
    rolling={t:walkforward(raw[t],adjusted[t],train=20,test=10,holdout=10,
               parameters=[(3,8),(5,12),(5,15)],expressions=["rate(close, 5)","close/mean(close, 10)-1"],
               execution=opts) for t in TICKERS}
    # Preserve the original four-stock candidate set above. Separately verify
    # the new native-condition and DSL pathways on the same frozen real inputs.
    signal_equivalence={}
    for t in TICKERS:
        bench=Workbench({t:adjusted[t]},{t:raw[t]})
        native=MANIFEST["native_conditions"];expr=MANIFEST["dsl"]
        for kind,value,key in (("conditions",native,"conditions"),("dsl",expr,"expression")):
            sig=signal_targets(adjusted[t],kind,value)
            expected=run(raw[t],adjusted[t],sig,**opts)
            direct=bench.backtest(t,configuration={key:value,"execution":opts})
            if expected["orders"]!=direct["orders"] or expected["equity"]!=direct["equity"]:
                raise ValueError("真实行情单次策略执行不一致："+t+" "+kind)
            if not sig:raise ValueError("真实行情策略无确认目标："+t+" "+kind)
            signal_equivalence.setdefault(t,{})[kind]={"confirmed_targets":len(sig),
                "fills":sum(o["status"]=="filled" for o in direct["orders"]),
                "net_return":direct["net_return"],"orders_digest":digest(direct["orders"])}
        native_rolling=walkforward(raw[t],adjusted[t],train=20,test=10,holdout=10,
            parameters=[],condition_sets=[native],execution=opts)
        if not native_rolling["final_holdout"] or any(f["strategy_kind"]!="conditions" for f in native_rolling["folds"]+[native_rolling["final_holdout"]]):
            raise ValueError("原生条件真实滚动验证未完整运行："+t)
        signal_equivalence[t]["native_rolling"]={"folds":len(native_rolling["folds"]),
            "holdout":native_rolling["final_holdout"]["test_return"],"report_digest":digest(native_rolling)}
    targets={days[0]:dict.fromkeys(TICKERS,.25),days[20]:{"600519.SH":.5,"300750.SZ":.5},days[40]:dict.fromkeys(TICKERS,.25),days[-2]:{}}
    group=rebalance(raw,adjusted,targets,**opts)
    if not all(r["final_holdout"] and any(f["test_fills"] for f in r["folds"]+[r["final_holdout"]]) for r in rolling.values()):
        raise ValueError("真实滚动回测未产生可核验成交")
    if not group["orders"] or not all(any(o["symbol"]==t and o["status"]=="filled" for o in group["orders"]) for t in TICKERS):
        raise ValueError("真实组合未覆盖固定四股成交")
    assert all(n["cash"]>=0 for n in group["equity"])
    report={"manifest":MANIFEST,"calendar_digest":digest(calendar),"daily_bars":sum(len(s.bars) for s in raw.values()),
            "inputs":{t:{"raw":digest(series_payload(raw[t])),"hfq":digest(series_payload(adjusted[t])),**receipts[t]} for t in TICKERS},
            "rolling":rolling,"signal_equivalence":signal_equivalence,"portfolio":group,"production_allowed":False,
            "scope":"实际历史行情和成交量、成交额；普通限价按历史规则推算；模拟成交，无真实交易所限价、开盘队列或成交回报"}
    path=Path(args.checkpoint)/"p6-report.json"
    path.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps({"manifest":MANIFEST,"daily_bars":report["daily_bars"],
        "rolling":{t:{"folds":len(r["folds"]),"mean_test_return":r["mean_test_return"],"mean_baseline_return":r["mean_baseline_return"],
                      "holdout_return":r["final_holdout"]["test_return"],"holdout_baseline":r["final_holdout"]["baseline_return"]} for t,r in rolling.items()},
        "signal_equivalence":signal_equivalence,"portfolio":{"orders":len(group["orders"]),"return":group["net_return"],"drawdown":group["max_drawdown"]},
        "scope":report["scope"],"production_allowed":False},ensure_ascii=False,allow_nan=False),flush=True)

if __name__=="__main__":main()
