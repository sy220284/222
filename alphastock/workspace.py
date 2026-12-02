"""Explicit local research workspace; all mutations are user initiated."""
from datetime import date,timedelta
from pathlib import Path
from contextlib import closing,nullcontext
from contextvars import ContextVar
from threading import RLock
import os,sys
from . import series_store
from .domain import Series,Bar
from .data import csv_text,CNEquity,baostock_series
from . import evidence,evaluation,providers,marketdata,journal,data_cache,research_job
from .service import Workbench
from .provenance import CONTRACT_VERSION

def restore(payload):
    if "contract_version" in payload and (payload["contract_version"]!=CONTRACT_VERSION or payload.get("frequency")!="day" or payload.get("timezone")!="Asia/Shanghai" or payload.get("volume_unit")!="share" or payload.get("amount_unit")!="CNY"):
        raise ValueError("历史行情契约或单位不兼容")
    return Series(payload["ticker"],payload["basis"],date.fromisoformat(payload["as_of"]),payload["source"],
                  tuple(Bar(**{**r,"day":date.fromisoformat(r["day"])}) for r in payload["bars"]),payload["dataset_version"],tuple(date.fromisoformat(d) for d in payload.get("missing_suspended_sessions",[])),payload.get("asset_type","stock"))

class Workspace:
    def __init__(self,root,initial=None,raw=None,*,cne_url=None,kronos_checkout=None,model_dir=None,llm_endpoint=None,llm_model=None,deepseek_mode="fast",allow_cloud_mcp=False,allow_data_mcp=False):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/"evidence.sqlite3";self.ledger=self.root/"predictions.sqlite3"
        self.lock=RLock();self._snapshot_context=ContextVar("active_snapshot",default=None)
        from .model_config import paths
        from .deepseek import MODES
        if deepseek_mode not in MODES or bool(llm_endpoint)!=bool(llm_model):raise ValueError("模型配置无效")
        kronos_checkout,model_dir=paths(kronos_checkout,model_dir)
        self.config=dict(cne_url=cne_url,kronos_checkout=kronos_checkout,model_dir=model_dir,llm_endpoint=llm_endpoint,llm_model=llm_model,deepseek_mode=deepseek_mode)
        from .model_center import ModelCenter
        self.model_center=ModelCenter(kronos_checkout,model_dir)
        self.allow_cloud_mcp=bool(allow_cloud_mcp)
        self.allow_data_mcp=bool(allow_data_mcp)
        with closing(evidence.connect(self.path)) as db:
            with db: db.execute("CREATE TABLE IF NOT EXISTS active_series(ticker TEXT NOT NULL,basis TEXT NOT NULL,digest TEXT NOT NULL REFERENCES evidence(digest),PRIMARY KEY(ticker,basis))")
            journal.init(db)
            data_cache.init(db)
            research_job.init(db)
            series_store.init(db)
        if initial or raw:self.save([*(initial or {}).values(),*(raw or {}).values()])
    @property
    def _active_snapshot(self):
        return self._snapshot_context.get()
    @_active_snapshot.setter
    def _active_snapshot(self,value):
        self._snapshot_context.set(value)
    def save(self,series):
        with self.lock,closing(evidence.connect(self.path)) as db:
            entries=[]
            keys=set()
            for s in series:
                key=(s.ticker,s.basis)
                if key in keys:raise ValueError("同批次证券及复权口径重复")
                keys.add(key)
                payload=evidence.series_payload(s)
                digest=evidence.store(db,"series",payload);entries.append((s.ticker,s.basis,digest,payload))
            with db:
                for ticker,basis,digest,payload in entries:
                    series_store.index(db,digest,payload)
                    db.execute("INSERT INTO active_series VALUES(?,?,?) ON CONFLICT(ticker,basis) DO UPDATE SET digest=excluded.digest",(ticker,basis,digest))
        return self.catalog()
    def datasets(self):
        snap=self._active_snapshot if self._active_snapshot is not None else series_store.snapshot(self.path)
        return dict(series_store.SeriesView(self.path,snap,restore))
    def catalog(self):
        return [meta for _,meta in series_store.snapshot(self.path).values()]
    def workbench(self,basis="hfq"):
        if basis not in ("hfq","qfq","raw"):raise ValueError("复权口径无效")
        snap=self._active_snapshot if self._active_snapshot is not None else series_store.snapshot(self.path)
        def view(kind,price_basis):
            return series_store.SeriesView(self.path,{t:item for (t,b),item in snap.items()
                if item[1]["asset_type"]==kind and b==price_basis},restore)
        return Workbench(view("stock",basis),view("stock","raw"),view("index","raw"))
    def dispatch(self,name,args):
        if not isinstance(args,dict) or not isinstance(name,str):raise ValueError("操作或参数无效")
        if name=="task-submit":return research_job.submit(self.path,args["action"],args["arguments"],args.get("timeout_seconds",180))
        if name=="task-list":return research_job.listing(self.path,args.get("limit",30),args.get("before"))
        if name=="task-events":return research_job.events(self.path,args["id"],args.get("after",0),args.get("limit",100))
        if name=="task-status":return research_job.status(self.path,args["id"],args.get("include_result",False))
        if name=="task-cancel":return research_job.cancel(self.path,args["id"])
        if name=="task-resume":return research_job.resume(self.path,args["id"])
        # Lightweight status and index reads never wait behind synchronous computations.
        if name=="history":
            with closing(evidence.connect(self.path)) as db:return journal.history(db,args.get("limit",50),args.get("before"))
        if name=="run-detail":
            with closing(evidence.connect(self.path)) as db:return journal.detail(db,args["id"])
        if name=="catalog":return self.catalog()
        if name=="storage-status":
            from .storage_migration import status
            return status(self.path)
        if name=="storage-migrate":
            from .storage_migration import migrate
            with self.lock:return migrate(self.path)
        if name=="daily-window":return series_store.daily_window(self.path,args["ticker"],args.get("basis","hfq"),args["start"],args["as_of"],args.get("snapshot_digest"))
        if name=="model-status":
            from .model_config import status
            return {**status(self.config["kronos_checkout"],self.config["model_dir"]),"local_resource_center":self.model_center.status()}
        # Pure local calculations consume immutable data, so they need no
        # workspace write lock. Context-local snapshots isolate concurrent calls.
        local=name in series_store.LOCAL_ACTIONS
        with (nullcontext() if local else self.lock):
            with closing(evidence.connect(self.path)) as db:
                prior=self._active_snapshot
                snap=prior if prior is not None else ({} if name in series_store.LOCAL_INLINE else series_store.snapshot(self.path))
                if local:snap=series_store.select_snapshot(snap,name,args)
                refs=series_store.references(snap)
                started=journal.now();request=journal.begin(db,name,args,series_refs=refs)
                token=self._snapshot_context.set(snap)
                try:
                    result=self._dispatch(name,args)
                    evidence.canonical(result)
                except Exception as exc:
                    journal.finish(db,name,started,request,error=exc)
                    raise
                finally:
                    self._snapshot_context.reset(token)
                ident,digest=journal.finish(db,name,started,request,result=result)
            return {**result,"evidence_digest":digest,"run_id":ident} if isinstance(result,dict) else result
    def _dispatch(self,name,args):
        with (nullcontext() if name in series_store.LOCAL_ACTIONS else self.lock):
            a=dict(args);basis=a.pop("basis","hfq")
            if name=="catalog":return self.catalog()
            if name=="import_csv":
                content=a["content"]
                if not isinstance(content,str) or len(content)>24_000_000:raise ValueError("文件过大或格式无效")
                ds=csv_text(content,basis,date.fromisoformat(a["as_of"]))
                return self.save(ds.values())
            if name=="historical-universe":
                from .universe import baostock_members,cne_members
                days=[date.fromisoformat(d) for d in a["dates"]]
                if not 1<=len(days)<=60 or days!=sorted(set(days)):raise ValueError("日期列表须严格递增，最多60个")
                if a["provider"]=="baostock":
                    from .baostock_session import BaoStockSession
                    with BaoStockSession(log=lambda message:print(message,file=sys.stderr,flush=True)) as session:
                        rows=[baostock_members(a["index"],d,session=session) for d in days]
                elif a["provider"]=="cnequity":
                    if not self.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
                    client=CNEquity(self.config["cne_url"],os.environ.get("CNE_TOKEN"))
                    rows=[cne_members(client,a["index"],d,a["expected_count"]) for d in days]
                else:raise ValueError("未知成分股来源")
                return {"index":a["index"],"snapshots":rows}
            if name=="fetch_index":
                from .benchmarks import baostock_index,tencent_sector_index
                source=a.get("provider","baostock")
                if source not in ("baostock","tencent-sector"):raise ValueError("指数来源无效")
                loader=baostock_index if source=="baostock" else tencent_sector_index
                return self.save([loader(a["ticker"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]))])
            if name=="fetch_execution_pair":
                if not self.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
                raw,adj=CNEquity(self.config["cne_url"],os.environ.get("CNE_TOKEN")).execution_pair(a["ticker"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]))
                return self.save([raw,adj])
            if name=="lake-dataset":
                if not self.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
                return CNEquity(self.config["cne_url"],os.environ.get("CNE_TOKEN")).dataset(a["dataset"],a["tickers"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]))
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
                    with closing(evidence.connect(self.path)) as db:return data_cache.fetch(db,{"provider":provider,"day":str(day)},loader,refresh=a.get("refresh",False))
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
                raw=self.workbench("raw")._get(a["ticker"],a.get("as_of"))
                return self.save([sina_adjust(raw,"hfq" if name=="sina-hfq" else basis)])
            if name=="fetch_daily":
                from . import p1data
                from .domain import symbol
                from hashlib import sha256
                source=a["provider"];ticker=symbol(a["ticker"]);start=date.fromisoformat(a["start"]);end=date.fromisoformat(a["as_of"])
                providers._completed(end)
                if start>end:raise ValueError("日期范围无效")
                query={"provider":source,"ticker":ticker,"basis":basis,"start":str(start),"end":str(end)}
                if source=="cnequity":
                    if not self.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
                    query["source_instance"]=sha256((self.config["cne_url"]+"\0"+os.environ.get("CNE_TOKEN","")).encode()).hexdigest()
                with closing(evidence.connect(self.path)) as db:
                    def load_daily():
                        sessions=providers.calendar(start,end)
                        if source=="tencent":s=p1data.tencent_daily(ticker,basis,start,end)
                        elif source=="akshare":s=providers.daily(ticker,basis,start,end)
                        elif source=="baostock":s=baostock_series(ticker,basis,start,end)
                        elif source=="cnequity":s=CNEquity(self.config["cne_url"],os.environ.get("CNE_TOKEN")).bars(ticker,basis,start,end)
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
                    with closing(evidence.connect(self.path)) as db:
                        payload=evidence.load(db,cached["value"]["series_digest"])["value"]
                    catalog=self.save([restore(payload)])
                else:catalog=self.catalog()
                return {"catalog":catalog,"coverage":cached["value"]["coverage"],"activated":complete,
                        "status":"available" if complete else "partial_not_activated",
                        "cache_hit":cached["cache_hit"],"fetched_at":cached["fetched_at"],"input_digest":cached["digest"]}
            if name in ("corporate-events","macro-data"):
                from .upstream_research import corporate,macro
                start=date.fromisoformat(a["start"]);d=date.fromisoformat(a["as_of"])
                if name=="corporate-events":return corporate(a["kind"],a["ticker"],start,d,a.get("detail",False))
                return macro(a["kind"],start,d,a.get("curve","all"),a.get("country","中国"),a.get("min_importance",1))
            if name=="ipo-calendar":
                from .upstream_research import ipo_schedule
                return ipo_schedule(a.get("limit",100))
            if name=="valuation-calc":
                from .financial_analysis import calculate
                return calculate(a["function"],a["arguments"])
            if name=="financial-analysis":
                from .financial_analysis import financial_analysis
                return financial_analysis(a["ticker"],date.fromisoformat(a["as_of"]),a.get("years",3))
            if name=="industry-events":
                from .industry_events import industry_events
                return industry_events(a["ticker"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]))
            if name in ("financial-reconstruction","sina-flow","industry-chain","historical-industry"):
                from .financials import financials,sina_flow
                from .industry_chain import segment_graph,historical_industry
                d=date.fromisoformat(a["as_of"]);t=a["ticker"]
                if name=="financial-reconstruction":return financials(t,d,a.get("years",2))
                if name=="sina-flow":return sina_flow(t,date.fromisoformat(a["start"]),d)
                if name=="historical-industry":return historical_industry(t,d)
                return segment_graph(t,d)
            if name=="sector-rotation":
                from .benchmarks import tencent_sector_index
                from .events import rotation
                d=date.fromisoformat(a["as_of"]);start=date.fromisoformat(a["start"])
                ticks=a.get("tickers",["000932.SH","000933.SH","000934.SH"])
                if not 2<=len(ticks)<=9 or len(set(ticks))!=len(ticks):raise ValueError("选择2—9个不同的行业指数")
                ss=[tencent_sector_index(t,start,d) for t in ticks]
                return rotation({s.ticker:[{"day":str(b.day),"close":b.close} for b in s.bars] for s in ss},str(d))
            if name=="rotation":
                from .events import rotation
                return rotation(a["sectors"],a["as_of"])
            if name=="model-cost-benchmark":
                provider=a.get("provider","cnequity")
                if provider not in ("cnequity","tushare-baostock"):raise ValueError("未知执行证据供应商")
                if provider=="cnequity" and not self.config["cne_url"]:raise ValueError("需要配置CNEquity数据湖，或明确选择tushare-baostock直连方案")
                from .model_registry import load,record_cost_assessment,effective_admission
                from .p5_cost import evaluate_lake
                with closing(evidence.connect(self.path)) as db:
                    receipt=journal.detail(db,a["model_run_id"])
                    if receipt["action"]!="model-tournament" or receipt["status"]!="completed":raise ValueError("需要已完成的模型选型档案")
                    ident=receipt["result"]["model_id"];model,report=load(self.root,ident)
                    member_id=receipt["request"]["arguments"].get("membership_run_id")
                    if not member_id:raise ValueError("固定股票池模型没有可核验的历史成分档案")
                    members=journal.detail(db,member_id)
                    cal=journal.detail(db,a["calendar_run_id"])
                    if members["action"]!="historical-universe" or members["status"]!="completed" or cal["action"]!="trading-calendar" or cal["status"]!="completed":
                        raise ValueError("历史成分或交易日历研究回执无效")
                    inputs=receipt["request"]["input_series"]
                    universe=[restore(evidence.load(db,x["digest"])["value"]) for x in inputs if x["basis"]=="hfq" and x["symbol"] in report["input_digests"]]
                def archive(value):
                    with closing(evidence.connect(self.path)) as db:return evidence.store(db,"p5_execution_evidence",value)
                if provider=="cnequity":
                    client=CNEquity(self.config["cne_url"],os.environ.get("CNE_TOKEN"))
                    result=evaluate_lake(client,model,report,universe,members["result"]["snapshots"],cal["result"],archive=archive,provider=provider,**a.get("parameters",{}))
                else:
                    from .tushare_execution import TushareExecution
                    with TushareExecution(universe,cal["result"],log=lambda _:None) as client:
                        result=evaluate_lake(client,model,report,universe,members["result"]["snapshots"],cal["result"],archive=archive,provider=provider,**a.get("parameters",{}))
                assessment_id=record_cost_assessment(self.root,ident,result,self.path)
                return {"model_id":ident,"model_run_id":a["model_run_id"],"assessment_id":assessment_id,
                        "evaluation":result,"effective_admission":effective_admission(self.root,ident)}
            if name=="models":
                from .model_registry import catalog
                return catalog(self.root)
            if name=="predictions":
                with closing(evaluation.connect(self.ledger)) as db:return {"records":evaluation.list_predictions(db),"statistics":evaluation.statistics(db)}
            if name=="prediction-review":
                with closing(evaluation.connect(self.ledger)) as db:return evaluation.review_outcomes(db,a.get("limit",100))
            if name in ("quotes","sectors","concepts","breadth"):
                return {"quotes":providers.quotes,"sectors":providers.sector_snapshot,"concepts":marketdata.concepts,"breadth":marketdata.breadth}[name]()
            if name=="members":return marketdata.members(a["board"],a.get("kind","industry"))
            if name in ("market-session","market-window","theme-session"):
                from .p4market import session as em_session,cycle,theme_reasons,theme_tree
                from .p4_ths import session as ths_session,reasons_from_session
                source=a.get("source","ths-shsz")
                if source not in ("ths-shsz","eastmoney-all"):raise ValueError("情绪数据来源无效")
                session=ths_session if source=="ths-shsz" else em_session
                from .p1data import daily_package
                d=date.fromisoformat(a["as_of"])
                with closing(evidence.connect(self.path)) as db:
                    def package(day):
                        return data_cache.fetch(db,{"provider":"tdx-package","day":str(day)},lambda:daily_package(day),refresh=a.get("refresh",False))["value"]
                    def run(day):
                        return data_cache.fetch(db,{"provider":"p4-market-session-v2","source":source,"day":str(day)},lambda:session(day,package_loader=package),refresh=a.get("refresh",False))["value"]
                    if name=="market-session":return run(d)
                    if name=="theme-session":
                        s=run(d)
                        return theme_tree(s,reasons_from_session(s),reasons_from_session(s,True)) if source=="ths-shsz" else theme_tree(s,theme_reasons(d),theme_reasons(date.fromisoformat(s["previous_date"])))
                    n=a.get("days",10)
                    if type(n) is not int or not 5<=n<=60:raise ValueError("情绪窗口须为5—60个交易日")
                    days=providers.calendar(d-timedelta(days=n*3+30),d)
                    if len(days)<n or days[-1]!=d:raise ValueError("交易日窗口不完整")
                    rows=[run(day) for day in days[-n:]]
                    return {**cycle(rows),"sessions":rows}
            if name=="market-cycle":return marketdata.cycle(a["sessions"])
            if name=="chip-model":
                from .chip_model import baostock_chip
                return baostock_chip(a["ticker"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]),a.get("bins",50),a.get("include_history",False))
            if name in ("flows","chip","dragon-tiger","announcements","news","fundamentals"):
                t=a["ticker"];d=date.fromisoformat(a["as_of"])
                if name=="flows":
                    source=a.get("source","eastmoney")
                    if source=="sina":
                        from .financials import sina_flow
                        return sina_flow(t,date.fromisoformat(a["start"]),d)
                    if source!="eastmoney":raise ValueError("资金流来源须为eastmoney或sina")
                if name=="fundamentals":
                    if not self.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
                    return CNEquity(self.config["cne_url"],os.environ.get("CNE_TOKEN")).fundamentals(t,d)
                return {"flows":providers.flows,"chip":marketdata.chip_history,"dragon-tiger":marketdata.dragon_tiger,"announcements":marketdata.announcements,"news":marketdata.news}[name](t,date.fromisoformat(a["start"]),d)
            if name=="minute-replay":
                from .minute import from_json
                return from_json(a)
            if name=="minute-strategy":
                from .minute_strategy import run
                return run(a)
            if name=="portfolio-review":
                from .portfolio_review import from_run
                return from_run(self.path,a.get("id"),a.get("task_id"))
            if name=="vibe":
                from .vibe import query
                return query(a["tool"],a.get("arguments",{}))
            if name=="alphasift":
                from .integrations import alphasift_screen
                return alphasift_screen(a.get("strategy","balanced_alpha"),a.get("limit",20))
            if name=="deepseek-text":
                from .deepseek import sentiment
                return sentiment(a["texts"],a.get("mode",self.config["deepseek_mode"]))
            if name=="fingpt":
                if not self.config["model_dir"]:raise ValueError("启动时尚未配置已获授权的本地模型")
                return self.model_center.fingpt(a["texts"])
            if name in series_store.LOCAL_SINGLE:
                # A scoped snapshot can contain no adjusted stock at all.
                # Report the missing requested security before constructing
                # the universe workbench, preserving the public error contract.
                key=(a["ticker"].upper(),basis)
                snap=self._active_snapshot
                if snap is None:snap=series_store.snapshot(self.path)
                if key not in snap or snap[key][1]["asset_type"]!="stock":
                    raise KeyError("指定证券行情不存在："+key[0])
            w=self.workbench(basis)
            if name in ("analyze","technical","screen","backtest","walkforward","portfolio","forecast","daily-signals"):
                result=w.dispatch(name,a)
            elif name=="portfolio-backtest":
                from .portfolio_execution import from_payload
                result=from_payload(w,a)
            elif name=="event-study":
                from .events import event_study
                result=event_study(w._get(a["ticker"],a.get("as_of")),w._benchmark(a["benchmark"],a.get("as_of")),a["events"])
            elif name=="rl-research":
                from .rl import experiment
                raw,signal=w._pair(a["ticker"],a.get("as_of"))
                result=experiment(raw,signal,date.fromisoformat(a["train_end"]),date.fromisoformat(a["test_end"]),a.get("steps",512),engine=a.get("engine","sb3"))
            elif name=="factor-lab":
                from .factor_lab import research
                snapshots=None
                if a.get("membership_run_id"):
                    with closing(evidence.connect(self.path)) as db:receipt=journal.detail(db,a["membership_run_id"])
                    if receipt["action"]!="historical-universe" or receipt["status"]!="completed":raise ValueError("需要已核验的历史成分股研究记录")
                    snapshots=receipt["result"]["snapshots"]
                result=research(list(w.adjusted.values()),*(date.fromisoformat(a[k]) for k in ("train_end","selection_end","test_end")),a.get("horizon",5),a.get("budget",40),snapshots,a.get("coverage_min",.9),a.get("top_k",5))
            elif name=="factor-research":
                from .factors import experiment
                result=experiment(list(w.adjusted.values()),a["expressions"],a["horizon"],date.fromisoformat(a["train_end"]),date.fromisoformat(a["test_end"]))
            elif name=="wave-calibration":
                from .wave_research import calibrate
                result=calibrate(w._get(a["ticker"],a.get("as_of")),a.get("threshold",.05),a.get("horizon",20),date.fromisoformat(a["split"]),a.get("min_samples",20))
            elif name=="wave-validation":
                from .wave_research import validate_targets
                result=validate_targets(w._get(a["ticker"],a.get("as_of")),a.get("threshold",.05),a.get("horizon",20),date.fromisoformat(a["start"]) if a.get("start") else None)
            elif name=="model-tournament":
                from .model_tournament import tournament
                from .model_registry import register,admission
                snapshots=None
                if a.get("membership_run_id"):
                    with closing(evidence.connect(self.path)) as db:receipt=journal.detail(db,a["membership_run_id"])
                    if receipt["action"]!="historical-universe" or receipt["status"]!="completed":raise ValueError("需要已核验的历史成分股研究记录")
                    snapshots=receipt["result"]["snapshots"]
                bounds=tuple(date.fromisoformat(a[k]) for k in ("train_end","selection_end","calibration_end","test_end"))
                universe=list(w.adjusted.values())
                model,report=tournament(universe,a["horizon"],*bounds,snapshots=snapshots,coverage_min=a.get("coverage_min",.9),factor_budget=a.get("factor_budget",0))
                if a.get("calendar_run_id"):
                    if snapshots is None:raise ValueError("成本对照必须使用历史成分股记录")
                    with closing(evidence.connect(self.path)) as db:receipt=journal.detail(db,a["calendar_run_id"])
                    if receipt["action"]!="trading-calendar" or receipt["status"]!="completed":raise ValueError("需要已核验的交易日历记录")
                    from .p5_validation import cost_benchmark
                    from .backtest import CorporateAction
                    events={k:[CorporateAction.from_payload(e) for e in v] for k,v in a.get("actions",{}).items()}
                    report["cost_benchmark"]=cost_benchmark(model,universe,w.raw,snapshots,bounds[2],bounds[3],receipt["result"],coverage_min=a.get("coverage_min",.9),actions=events,factor_specs=report["factor_specs"],**a.get("cost_parameters",{}))
                report={**report,"admission":admission(report)}
                result={"model_id":register(self.root,model,report),"evaluation":report}
            elif name=="train":
                from .learning import train,predict
                params=(list(w.adjusted.values()),a["horizon"],*(date.fromisoformat(a[k]) for k in ("train_end","valid_end","test_end")))
                if a["backend"]=="qlib":
                    from .qlib_runtime import train_qlib
                    model,report=train_qlib(*params,self.root/"models")
                else:model,report=train(*params,a["backend"])
                from .model_registry import register,admission
                report={**report,"admission":admission(report)}
                model_id=register(self.root,model,report)
                result={"model_id":model_id,"evaluation":report,"predictions":[predict(model,s,report) for s in w.adjusted.values() if s.bars[-1].day==s.as_of]}
            elif name=="kronos":
                if not self.config["kronos_checkout"]:raise ValueError("启动时尚未配置已审查的 Kronos 源码")
                result=self.model_center.kronos(w._get(a["ticker"],a.get("as_of")),[date.fromisoformat(x) for x in a["future_sessions"]],a.get("paths",10))
            elif name in ("research","deepseek-research"):
                from .research import archived_data,build,synthesize,synthesize_deepseek
                selected=a.get("sources",[])
                allowed={"flows","sina-flow","chip","chip-model","dragon-tiger","announcements","news","fundamentals","financial-reconstruction","financial-analysis","industry-events","industry-chain","historical-industry"}
                if not isinstance(selected,list) or any(x not in allowed for x in selected):raise ValueError("研究证据来源无效")
                s=w._get(a["ticker"],a.get("as_of"));failures={}
                from .prediction_evidence import archived_predictions
                with closing(evidence.connect(self.path)) as db:
                    extras=archived_predictions(db,s,a.get("prediction_run_ids",[]),restore)
                    extras.update(archived_data(db,s,a.get("evidence_run_ids",[])))
                for source_name in dict.fromkeys(selected):
                    try:
                        extras[source_name]=self.dispatch(source_name,{"ticker":s.ticker,"as_of":s.as_of.isoformat(),"start":a.get("start",s.bars[0].day.isoformat())})
                    except (ValueError,RuntimeError,ImportError,OSError) as e:
                        failures[source_name]=str(e)[:300]
                result=build(w,s.ticker,s.as_of.isoformat(),a.get("benchmark"),a.get("sector"),extra=extras,db_path=self.path)
                result["unavailable_sources"]=failures
                if name=="deepseek-research" or a.get("interpret"):
                    if name=="research" and self.config["llm_endpoint"]:
                        result=synthesize(result,self.config["llm_endpoint"],self.config["llm_model"],os.environ.get("ALPHASTOCK_LLM_KEY"))
                    else:result=synthesize_deepseek(result,a.get("mode",self.config["deepseek_mode"]))
            elif name=="model-predict":
                from .model_registry import infer
                result=infer(self.root,a["model_id"],w._get(a["ticker"],a.get("as_of")))
            elif name=="record":
                if a.get("model_id"):
                    from .model_registry import infer
                    f=infer(self.root,a["model_id"],w._get(a["ticker"],a.get("as_of")))
                else:f=w.forecast(a["ticker"],a.get("as_of"),a.get("horizon",5))
                with closing(evaluation.connect(self.ledger)) as db:
                    ident=evaluation.record(db,**{k:f[k] for k in ("ticker","as_of","horizon","reference","lower","upper","direction","basis","model","evidence")})
                result={**f,"prediction_id":ident}
            elif name=="evaluate":
                with closing(evaluation.connect(self.ledger)) as db:result=evaluation.persist_outcome(db,a["prediction_id"],w._get(a["ticker"],a.get("as_of")))
            else:raise ValueError("未知工作台操作")
            return result
