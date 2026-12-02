"""Data acquisition, source coverage and explicit active snapshot publication."""
from datetime import date,timedelta
from contextlib import closing
import os,sys
from . import evidence,providers,data_cache
from .data import csv_text,CNEquity,baostock_series
from .series_store import restore

ACTIONS=frozenset(["tsp-native-snapshot","import_csv","historical-universe","fetch_index","fetch_execution_pair","lake-dataset","tencent-quotes","minute-snapshot","daily-package","historical-roster","security-basic","trading-calendar","data-coverage","bse-listing","sina-hfq","sina-adjust","fetch_daily"])

def execute(workspace,name,args):
    if name not in ACTIONS:raise ValueError("未知领域操作")
    if name=="tsp-native-snapshot":
        from .tsp_native import execute as native_snapshot
        return native_snapshot(workspace,args)
    a=dict(args);basis=a.pop("basis","hfq")
    if name=="import_csv":
        content=a["content"]
        if not isinstance(content,str) or len(content)>24_000_000:raise ValueError("文件过大或格式无效")
        ds=csv_text(content,basis,date.fromisoformat(a["as_of"]))
        return workspace.save(ds.values())
    if name=="historical-universe":
        from .universe import baostock_members,cne_members
        days=[date.fromisoformat(d) for d in a["dates"]]
        if not 1<=len(days)<=60 or days!=sorted(set(days)):raise ValueError("日期列表须严格递增，最多60个")
        if a["provider"]=="baostock":
            from .baostock_session import BaoStockSession
            with BaoStockSession(log=lambda message:print(message,file=sys.stderr,flush=True)) as session:
                rows=[baostock_members(a["index"],d,session=session) for d in days]
        elif a["provider"]=="cnequity":
            if not workspace.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
            client=CNEquity(workspace.config["cne_url"],os.environ.get("CNE_TOKEN"))
            rows=[cne_members(client,a["index"],d,a["expected_count"]) for d in days]
        else:raise ValueError("未知成分股来源")
        return {"index":a["index"],"snapshots":rows}
    if name=="fetch_index":
        from .benchmarks import baostock_index,tencent_sector_index
        source=a.get("provider","baostock")
        if source not in ("baostock","tencent-sector"):raise ValueError("指数来源无效")
        loader=baostock_index if source=="baostock" else tencent_sector_index
        return workspace.save([loader(a["ticker"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]))])
    if name=="fetch_execution_pair":
        if not workspace.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
        raw,adj=CNEquity(workspace.config["cne_url"],os.environ.get("CNE_TOKEN")).execution_pair(a["ticker"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]))
        return workspace.save([raw,adj])
    if name=="lake-dataset":
        if not workspace.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
        return CNEquity(workspace.config["cne_url"],os.environ.get("CNE_TOKEN")).dataset(a["dataset"],a["tickers"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]))
    if name in ("tencent-quotes","minute-snapshot","daily-package","historical-roster","security-basic","trading-calendar","data-coverage"):
        from . import p1data
        if name=="tencent-quotes":return p1data.quote(a["tickers"])
        if name=="minute-snapshot":return p1data.minute_snapshot(a["ticker"],a.get("period","m5"),a.get("count",120))
        if name=="security-basic":return p1data.security_basic(a["ticker"])
        if name=="trading-calendar":
            start,end=date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"])
            if start>end:raise ValueError("日历日期无效")
            return {"start":str(start),"as_of":str(end),"source":"AKShare:Sina trading calendar","sessions":[str(d) for d in providers.calendar(start,end)]}
        day=date.fromisoformat(a["as_of"])
        def cached(provider,loader):
            with closing(evidence.connect(workspace.path)) as db:return data_cache.fetch(db,{"provider":provider,"day":str(day)},loader,refresh=a.get("refresh",False))
        if name=="daily-package":return cached("tdx-package",lambda:p1data.daily_package(day))
        if name=="historical-roster":return cached("baostock-roster",lambda:p1data.baostock_roster(day))
        roster=cached("baostock-roster",lambda:p1data.baostock_roster(day))
        package=cached("tdx-package",lambda:p1data.daily_package(day))
        return {**p1data.coverage(roster["value"],package["value"]),"inputs":{"roster":roster["digest"],"package":package["digest"]}}
    if name=="bse-listing":
        from .p1data import bse_listing
        return bse_listing()
    if name in ("sina-hfq","sina-adjust"):
        from .p1data import sina_adjust
        raw=workspace.workbench("raw")._get(a["ticker"],a.get("as_of"))
        return workspace.save([sina_adjust(raw,"hfq" if name=="sina-hfq" else basis)])
    if name=="fetch_daily":
        from . import p1data
        from .domain import symbol
        from hashlib import sha256
        source=a["provider"];ticker=symbol(a["ticker"]);start=date.fromisoformat(a["start"]);end=date.fromisoformat(a["as_of"])
        providers._completed(end)
        if start>end:raise ValueError("日期范围无效")
        query={"provider":source,"ticker":ticker,"basis":basis,"start":str(start),"end":str(end)}
        if source=="cnequity":
            if not workspace.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
            query["source_instance"]=sha256((workspace.config["cne_url"]+"\0"+os.environ.get("CNE_TOKEN","")).encode()).hexdigest()
        with closing(evidence.connect(workspace.path)) as db:
            def load_daily():
                sessions=providers.calendar(start,end)
                if source=="tencent":s=p1data.tencent_daily(ticker,basis,start,end)
                elif source=="akshare":s=providers.daily(ticker,basis,start,end)
                elif source=="baostock":s=baostock_series(ticker,basis,start,end)
                elif source=="cnequity":s=CNEquity(workspace.config["cne_url"],os.environ.get("CNE_TOKEN")).bars(ticker,basis,start,end)
                elif source=="tdx-package":
                    if basis!="raw":raise ValueError("盘后包只提供原始价格")
                    def one(day):
                        return data_cache.fetch(db,{"provider":"tdx-package","day":str(day)},lambda:p1data.daily_package(day),refresh=a.get("refresh",False))["value"]
                    s,_=p1data.package_series(ticker,start,end,sessions,one)
                else:raise ValueError("未知行情源")
                return {"series_digest":evidence.store(db,"series",evidence.series_payload(s)),"coverage":p1data.series_coverage(s,start,end,sessions)}
            cached=data_cache.fetch(db,query,load_daily,refresh=a.get("refresh",False))
        complete=cached["value"]["coverage"]["status"]=="complete_calendar_coverage"
        # Keep partial source snapshots as evidence but don't overwrite
        # the active research series with an unexplained gap.
        if complete:
            with closing(evidence.connect(workspace.path)) as db:
                payload=evidence.load(db,cached["value"]["series_digest"])["value"]
            catalog=workspace.save([restore(payload)])
        else:catalog=workspace.catalog()
        return {"catalog":catalog,"coverage":cached["value"]["coverage"],"activated":complete,
                "status":"available" if complete else "partial_not_activated",
                "cache_hit":cached["cache_hit"],"fetched_at":cached["fetched_at"],"input_digest":cached["digest"]}
    raise RuntimeError("领域操作缺少实现")
