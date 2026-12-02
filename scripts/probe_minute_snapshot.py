"""Pinned public dataset candidate; never treat conflicting volume as valid."""
import argparse,hashlib,json
from dataclasses import asdict
from datetime import date,datetime,timedelta
from pathlib import Path
from urllib.request import urlopen,Request
from alphastock.historical_batch import HistoricalBatch
from alphastock.p6_market import daily_pair
from alphastock.minute_snapshot import aggregate_snapshot
from alphastock.minute import Order,replay
from alphastock.minute_strategy import run
from alphastock.p5_validation import digest

REPO="neigezhu/china-a-share-1min-ohlcv"
REVISION="ba589a1"
FILE="data/stock_1m/SZ/000001.parquet"
FILE_SHA256="22fa729ce17cc040429a34ebc2e891c792e794063100dc26132a995d02bbd620"
DAYS=[date(2024,3,28),date(2024,3,29)]
TICKER="000001.SZ"
MANIFEST={"dataset":REPO,"revision":REVISION,"file":FILE,"days":list(map(str,DAYS)),"version":"p6-public-minute-v1"}

def download_verified(path, file, expected_sha256):
    # Fetch one bounded file, at an immutable commit prefix. No full dataset or credentials.
    if path.is_file() and path.stat().st_size <= 256*1024*1024:
        with path.open("rb") as cached:
            if hashlib.file_digest(cached,"sha256").hexdigest()==expected_sha256:
                return expected_sha256
    url=f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{file}"
    h=hashlib.sha256();size=0
    with urlopen(Request(url,headers={"User-Agent":"AlphaStock222-research"}),timeout=60) as response,path.open("wb") as f:
        while chunk:=response.read(1024*1024):
            size+=len(chunk)
            if size>256*1024*1024:raise ValueError("单证券文件超过256MB研究预算")
            h.update(chunk);f.write(chunk)
    if h.hexdigest()!=expected_sha256:raise ValueError("冻结分钟快照摘要不一致")
    print("snapshot sha256="+h.hexdigest()+" bytes="+str(size),flush=True)
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument("--checkpoint",required=True);args=p.parse_args()
    root=Path(args.checkpoint);root.mkdir(parents=True,exist_ok=True)
    path=root/"snapshot.parquet"
    file_sha256=download_verified(path,FILE,FILE_SHA256)
    import pyarrow.parquet as pq
    table=pq.read_table(path,filters=[("timestamp",">=",datetime.combine(DAYS[0],datetime.min.time())),
                                   ("timestamp","<",datetime.combine(DAYS[-1]+timedelta(days=1),datetime.min.time()))])
    rows=table.to_pylist()
    print("raw rows "+str(len(rows)),flush=True)
    start=date(2024,3,1);end=DAYS[-1]
    with HistoricalBatch(root/"market",MANIFEST,log=lambda x:print(x,flush=True)) as batch:
        cal=batch.calendar(start,end);days=[date.fromisoformat(x) for x in cal["sessions"]]
        adj=batch.series(TICKER,"hfq",start,end);life=batch.lifecycle(TICKER)
        daily_rows=batch.session.rows("query_history_k_data_plus","sz.000001",
                 "date,code,open,high,low,close,preclose,volume,amount,adjustflag,tradestatus,isST",
                 start_date=str(start),end_date=str(end),frequency="d",adjustflag="3")
        raw,receipt=daily_pair(TICKER,daily_rows,adj,days,life)
        packages={d:batch.package(d) for d in DAYS}
    bars,audit=aggregate_snapshot(TICKER,rows,raw,DAYS,REPO+"@"+REVISION)
    # Independently retain the exact daily package agreement, with no normalization.
    for item in audit["days"]:
        d=date.fromisoformat(item["day"]);package=packages[d]
        q=[r for r in package["rows"] if r["symbol"]==TICKER]
        if len(q)!=1 or q[0]["status"]!="priced":raise ValueError("通达信缺独立日线")
        item["tdx_volume"]=q[0]["volume_shares"];item["tdx_amount"]=q[0]["amount_cny"]
        item["tdx_digest"]=digest(package)
        if item["tdx_volume"]!=item["daily_volume"] or item["tdx_amount"]!=item["daily_amount"]:
            raise ValueError("两日线来源不一致")
    print(json.dumps({"manifest":MANIFEST,"file_sha256":file_sha256,"audit":audit},ensure_ascii=False,allow_nan=False),flush=True)
    if not audit["strict_pass"]:raise ValueError("候选公开分钟快照未通过严格日线对照")
    orders=[Order("buy",TICKER,bars[0].start,"buy",1000),Order("same_day_locked",TICKER,bars[12].start,"sell",100),
            Order("next_day_sell",TICKER,bars[48].start,"sell",1000)]
    result=replay(bars,orders,capital=100000,participation=.01,slippage=0)
    if any(o["status"]!=status for o,status in zip(result["orders"],["filled","rejected","filled"],strict=True)):
        raise ValueError("分钟回放未通过固定T+1往返测试")
    minutes,_=aggregate_snapshot(TICKER,rows,raw,DAYS,REPO+"@"+REVISION,interval_minutes=1)
    strategy=run({"bars":[{**asdict(b),"start":b.start.isoformat(),"end":b.end.isoformat()} for b in minutes],
                  "strategy":{"quantity":100},"parameters":{"participation":.01,"slippage":0}})
    signal_times={s["order_id"]:s["known_at"] for s in strategy["signals"]}
    if not strategy["fills"] or any(signal_times[f["id"]]>=f["time"] for f in strategy["fills"]):
        raise ValueError("真实分钟信号至撮合未通过因果验证")
    configured=run({"bars":[{**asdict(b),"start":b.start.isoformat(),"end":b.end.isoformat()} for b in minutes],
                    "strategy":{"quantity":100,"buy_conditions":[
                        {"left":"price","op":"cross_up","right":"field:vwap"},
                        {"left":"vwap","op":">","right":0}],
                        "buy_rank":{"field":"pct_from_open","direction":"desc","limit":1}},
                    "parameters":{"participation":.01,"slippage":0}})
    if configured["fills"]!=strategy["fills"] or configured["orders"]!=strategy["orders"]:
        raise ValueError("分钟条件策略与同口径预设的委托或成交不一致")
    report={"manifest":MANIFEST,"file_sha256":file_sha256,"audit":audit,"orders":result["orders"],"fills":result["fills"],
            "return":result["net_return"],"intraday_strategy":{"signals":strategy["signals"],"orders":strategy["orders"],"fills":strategy["fills"]},
            "configured_strategy":{"signals":configured["signals"],"screening":configured["screening"],
                                   "orders":configured["orders"],"fills":configured["fills"]},
            "production_allowed":False}
    (root/"report.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False),flush=True)

if __name__=="__main__":main()
