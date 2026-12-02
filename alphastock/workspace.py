"""Explicit local research workspace; all mutations are user initiated."""
from pathlib import Path
from contextlib import closing,nullcontext
from contextvars import ContextVar
from threading import RLock
from . import series_store
from .series_store import restore
from . import evidence,journal,data_cache,research_job
from . import domain_router
from .service import Workbench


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
        if name=="evidence-window":
            from .record_lake import query
            with closing(evidence.connect(self.path)) as db:return query(db,**args)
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
        if name=="catalog":return self.catalog()
        if name in series_store.LOCAL_ACTIONS:
            from .local_research import execute
            return execute(self,name,args)
        with self.lock:return domain_router.execute(self,name,args)
