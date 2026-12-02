"""Independent genuine data probes; no fixture substitutes."""
import sys,json
from datetime import date
from alphastock.p1data import quote,minute_snapshot,tencent_daily,daily_package,baostock_roster,coverage,security_basic,sina_hfq
from alphastock.data import baostock_series
kind=sys.argv[1];d=date(2024,6,28)
if kind=="tencent":
    q=quote(["600519.SH","000001.SH","000001.SZ","920982.BJ"])
    assert len(q["rows"])==4 and all(r["price"]>0 for r in q["rows"])
    s=tencent_daily("600519.SH","raw",date(2024,6,3),d)
    assert len(s.bars)>15
    print(json.dumps({"quotes":q["rows"],"bars":len(s.bars)},ensure_ascii=False))
    m=minute_snapshot("600519.SH","m5",20)
    assert len(m["rows"])>0
    print(json.dumps({"minutes":len(m["rows"]),"pending":m["pending_interval_ends"]},ensure_ascii=False))
elif kind=="package":
    p=daily_package(d);r=baostock_roster(d);c=coverage(r,p)
    assert p["market_counts"]["BJ"]>50
    assert c["markets"]["SH"]["coverage"]>.8 and c["markets"]["SZ"]["coverage"]>.8
    from alphastock.p1data import package_series
    bj=next(row["symbol"] for row in p["rows"] if row["symbol"].endswith(".BJ") and row["status"]=="priced" and row["volume_shares"]>0)
    from alphastock.p1data import canonical_bse
    series,report=package_series(canonical_bse(bj),d,d,[d],lambda day:p)
    assert len(series.bars)==1 and report["coverage"]==1
    print(json.dumps({"package_counts":p["market_counts"],"coverage":c,"bj_sample":bj,"canonical_bj":series.ticker,"bj_close":series.bars[0].close},ensure_ascii=False))
elif kind=="lake":
    from tempfile import TemporaryDirectory
    from contextlib import closing
    from pathlib import Path
    from hashlib import sha256
    from time import perf_counter
    from statistics import median,quantiles
    from alphastock.workspace import Workspace
    from alphastock import evidence,record_lake
    from alphastock.contracts import invoke
    # Entire fixed-date market package, independent actual roster, not fixtures.
    p=daily_package(d);r=baostock_roster(d)
    assert len(p["rows"])>4000 and len(r["rows"])>4000
    with TemporaryDirectory() as root:
        w=Workspace(root)
        results={}
        for name,value in (("daily-package",p),("historical-roster",r)):
            with closing(evidence.connect(w.path)) as db:
                raw=evidence.canonical({"kind":name,"value":value})
                t0=perf_counter()
                ident=evidence.store(db,name,value)
                publish_ms=(perf_counter()-t0)*1000
                assert ident==sha256(raw.encode()).hexdigest()
                assert evidence.load(db,ident)["value"]==value
                desc=evidence.loads(db.execute("SELECT body FROM evidence WHERE digest=?",(ident,)).fetchone()[0])
                assert desc["storage"]==record_lake.STORAGE
                physical=next(record_lake.root_for(db,name).rglob("*.parquet"))
                pages=[];offset=0;times=[]
                while True:
                    t0=perf_counter()
                    page=invoke(w,"evidence-window",{"digest":ident,"section":"rows","limit":500,"offset":offset})
                    times.append((perf_counter()-t0)*1000)
                    assert page["total"]==len(value["rows"])
                    pages.extend(x["record"] for x in page["rows"])
                    if page["next_offset"] is None:break
                    offset=page["next_offset"]
                assert pages==value["rows"]
                key=next(x["symbol"] for x in value["rows"] if x.get("symbol")=="600519.SH")
                samples=[]
                for _ in range(20):
                    t0=perf_counter()
                    one=invoke(w,"evidence-window",{"digest":ident,"section":"rows","symbol":key})
                    samples.append((perf_counter()-t0)*1000)
                    assert [x["record"] for x in one["rows"]]==[x for x in value["rows"] if x.get("symbol")==key]
                results[name]={"rows":len(pages),"digest":ident,"logical_bytes":len(raw.encode()),
                               "parquet_bytes":physical.stat().st_size,"publish_ms":publish_ms,
                               "full_page_p50_ms":median(times),"single_p50_ms":median(samples),
                               "single_p95_ms":quantiles(samples,n=20,method="inclusive")[18]}
        assert invoke(w,"storage-migrate",{},desktop=True)["complete"]
        print(json.dumps({"source_date":str(d),"datasets":results,"scope":"full actual daily cross-section; not multi-year market capacity; OS cache not flushed"},ensure_ascii=False))
elif kind=="delisted":
    r=security_basic("300104.SZ")
    assert r["delist_date"]
    s=baostock_series("300104.SZ","raw",date(2020,6,1),date(2020,7,21))
    assert len(s.bars)>0
    a=sina_hfq(s)
    assert len(a.bars)==len(s.bars)
    assert r["list_date"]<r["delist_date"] and str(s.bars[-1].day)<=r["delist_date"]
    print(json.dumps({"security":r,"raw_bars":len(s.bars),"hfq_bars":len(a.bars),"last":str(s.bars[-1].day)},ensure_ascii=False))
elif kind=="workspace":
    from tempfile import TemporaryDirectory
    from alphastock.workspace import Workspace
    from alphastock.p1data import bse_listing
    with TemporaryDirectory() as root:
        w=Workspace(root)
        args={"provider":"baostock","ticker":"600519.SH","basis":"raw","start":"2024-01-02","as_of":"2024-01-31"}
        first=w.dispatch("fetch_daily",args)
        second=w.dispatch("fetch_daily",args)
        assert first["activated"] and first["coverage"]["coverage"]==1 and not first["cache_hit"]
        assert second["cache_hit"] and first["input_digest"]==second["input_digest"]
        out=w.dispatch("sina-adjust",{"ticker":"600519.SH","basis":"qfq"})
        assert len([r for r in out if r["basis"]=="qfq"])==1
        print(json.dumps({"coverage":first["coverage"],"second_cache_hit":second["cache_hit"],"catalog":out},ensure_ascii=False))
    board=bse_listing()
    print(json.dumps({"bse_current_count":len(board["rows"]),"observed_at":board["observed_at"],"scope":board["scope"]},ensure_ascii=False))
else:raise ValueError(kind)
