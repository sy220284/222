"""Immutable snapshot index and lazy per-security reads."""
from collections.abc import Mapping
from contextlib import closing
from . import evidence
from .domain import Series,Bar
from .provenance import CONTRACT_VERSION
from datetime import date

def restore(payload):
    if "contract_version" in payload and (payload["contract_version"]!=CONTRACT_VERSION or payload.get("frequency")!="day" or payload.get("timezone")!="Asia/Shanghai" or payload.get("volume_unit")!="share" or payload.get("amount_unit")!="CNY"):
        raise ValueError("历史行情契约或单位不兼容")
    return Series(payload["ticker"],payload["basis"],date.fromisoformat(payload["as_of"]),payload["source"],
                  tuple(Bar(**{**r,"day":date.fromisoformat(r["day"])}) for r in payload["bars"]),payload["dataset_version"],tuple(date.fromisoformat(d) for d in payload.get("missing_suspended_sessions",[])),payload.get("asset_type","stock"))

def metadata(payload):
    bars=payload["bars"]
    if not bars:
        raise ValueError("行情快照为空")
    as_of=payload["as_of"]
    gaps=len(payload.get("missing_suspended_sessions",[]))
    version=payload["dataset_version"]
    return {"symbol":payload["ticker"],"basis":payload["basis"],"as_of":as_of,
            "last_bar":bars[-1]["day"],"source":payload["source"],"dataset_version":version,
            "bars":len(bars),"missing_suspended_sessions":gaps,"asset_type":payload.get("asset_type","stock"),
            "frequency":"day","volume_unit":"share","amount_unit":"CNY",
            "coverage_status":"gap_or_stale" if gaps or bars[-1]["day"]!=as_of else "observed_to_cutoff",
            "version_status":"unknown" if version=="unknown" else "identified"}

def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS series_metadata(digest TEXT PRIMARY KEY REFERENCES evidence(digest),body TEXT NOT NULL)")
    missing=db.execute("SELECT DISTINCT a.digest FROM active_series a LEFT JOIN series_metadata m ON a.digest=m.digest WHERE m.digest IS NULL").fetchall()
    for (digest,) in missing:
        index(db,digest,evidence.load(db,digest)["value"])
    db.commit()

def index(db,digest,payload):
    body=evidence.canonical(metadata(payload))
    db.execute("INSERT INTO series_metadata VALUES(?,?) ON CONFLICT(digest) DO NOTHING",(digest,body))
    if db.execute("SELECT body FROM series_metadata WHERE digest=?",(digest,)).fetchone()!=(body,):
        raise ValueError("行情元数据与快照冲突")

def snapshot(path):
    with closing(evidence.connect(path)) as db:
        rows=db.execute("SELECT a.ticker,a.basis,a.digest,m.body FROM active_series a LEFT JOIN series_metadata m ON m.digest=a.digest ORDER BY a.ticker,a.basis").fetchall()
    result={}
    for ticker,basis,digest,body in rows:
        if body is None:
            raise ValueError("行情元数据缺失，请重新打开工作区完成迁移")
        meta=evidence.loads(body)
        if (ticker,basis)!=(meta["symbol"],meta["basis"]):
            raise ValueError("行情索引身份冲突")
        result[ticker,basis]=(digest,meta)
    return result

class SeriesView(Mapping):
    """Fixed manifest; verify and restore only requested immutable series."""
    def __init__(self,path,entries,restore):
        self.path=path
        self.entries=dict(entries)
        self.restore=restore
        self.cache={}
    def __iter__(self):
        return iter(self.entries)
    def __len__(self):
        return len(self.entries)
    def __contains__(self,key):
        return key in self.entries
    def __getitem__(self,key):
        digest,meta=self.entries[key]
        if digest not in self.cache:
            with closing(evidence.connect(self.path)) as db:
                payload=evidence.load(db,digest)["value"]
            if metadata(payload)!=meta:
                raise ValueError("行情索引与原始证据不一致")
            self.cache[digest]=self.restore(payload)
        return self.cache[digest]

def frozen_snapshot(db,refs):
    """Resolve an archived input manifest without loading or rewriting its bars."""
    result={}
    for ref in refs:
        key=(ref["symbol"],ref["basis"])
        digest=ref["digest"]
        row=db.execute("SELECT body FROM series_metadata WHERE digest=?",(digest,)).fetchone()
        # Older archived inputs may predate the metadata index. Resolve the exact
        # immutable evidence, never the current active series.
        meta=metadata(evidence.load(db,digest)["value"]) if row is None else evidence.loads(row[0])
        if key in result or key!=(meta["symbol"],meta["basis"]):
            raise ValueError("冻结行情身份冲突")
        result[key]=(digest,meta)
    return result

def daily_window(path,ticker,basis,start,end,digest=None):
    """Typed interval over an exact immutable series; legacy inline evidence stays readable."""
    from datetime import date
    from .domain import symbol
    from . import columnar_lake
    from .chart_data import LOOKBACK,with_averages
    ticker=symbol(ticker)
    if basis not in ("raw","hfq","qfq"):raise ValueError("复权口径无效")
    start=date.fromisoformat(start);end=date.fromisoformat(end)
    if start>end:raise ValueError("行情区间日期倒置")
    with closing(evidence.connect(path)) as db:
        if digest is None:
            row=db.execute("SELECT digest FROM active_series WHERE ticker=? AND basis=?",(ticker,basis)).fetchone()
            if row is None:raise ValueError("行情快照不存在")
            digest=row[0]
        if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("行情摘要无效")
        row=db.execute("SELECT kind,body FROM evidence WHERE digest=?",(digest,)).fetchone()
        if not row or row[0]!="series":raise ValueError("指定行情证据不存在")
        body=evidence.loads(row[1])
        if body.get("storage")=="parquet-v1":
            info=body["value"]
            if (info["ticker"],info["basis"])!=(ticker,basis) or end>date.fromisoformat(info["as_of"]):
                raise ValueError("指定证券、口径或区间与快照不符")
            rows=columnar_lake.window(columnar_lake.root_for(db),digest,body,start,end,lookback=LOOKBACK)
            storage="parquet-v1"
        else:
            info=evidence.load(db,digest)["value"]
            if (info["ticker"],info["basis"])!=(ticker,basis) or end>date.fromisoformat(info["as_of"]):
                raise ValueError("指定证券、口径或区间与快照不符")
            previous=[b for b in info["bars"] if b["day"]<str(start)][-LOOKBACK:]
            requested=[b for b in info["bars"] if str(start)<=b["day"]<=str(end)]
            rows=[{"trade_date":b["day"],**{k:v for k,v in b.items() if k!="day"}}
                  for b in previous+requested]
            storage="legacy-inline"
        # Calculate on bounded historical observations before filtering the
        # visible range; never use later bars or invent pre-warmup averages.
        rows=[row for row in with_averages(rows) if str(start)<=row["trade_date"]<=str(end)]
        return {"symbol":ticker,"basis":basis,"snapshot_digest":digest,"snapshot_as_of":info["as_of"],
                "dataset_version":info["dataset_version"],"source":info["source"],"storage":storage,
                "start":str(start),"end":str(end),"rows":rows,
                "missing_suspended_sessions":[x for x in info.get("missing_suspended_sessions",[]) if str(start)<=x<=str(end)],
                "frequency":"day","volume_unit":"share","amount_unit":"CNY"}

# Shared scope for deterministic local operations. A snapshot is selected once,
# and the exact same selection is used for receipts and isolated execution.
LOCAL_SINGLE = frozenset({"daily-signals","walkforward","wave-validation","wave-calibration",
                          "analyze","technical","forecast","backtest","event-study"})
LOCAL_ALL = frozenset({"factor-research","factor-lab","screen"})
LOCAL_EXPLICIT = frozenset({"portfolio","portfolio-backtest"})
LOCAL_INLINE = frozenset({"minute-strategy","minute-replay"})
LOCAL_ACTIONS = LOCAL_SINGLE | LOCAL_ALL | LOCAL_EXPLICIT | LOCAL_INLINE

def select_snapshot(snap,action,args):
    if action not in LOCAL_ACTIONS:
        raise ValueError("未知本地计算操作")
    if action in LOCAL_INLINE:
        return {}
    basis=args.get("basis","hfq")
    if basis not in ("raw","hfq","qfq"):
        raise ValueError("复权口径无效")
    if action in LOCAL_SINGLE:
        names={args.get("ticker"),args.get("benchmark"),args.get("sector")}-{None}
    elif action=="portfolio-backtest":
        names=set().union(*(set(v) for v in args["targets"].values()))
    elif action=="portfolio":
        names=set(args["weights"])|({args["benchmark"]} if args.get("benchmark") else set())
    else:
        names=None
    if names is not None:
        if any(not isinstance(t,str) for t in names):
            raise ValueError("研究证券代码无效")
        names={t.upper() for t in names}
    # Adjusted stock data is sufficient for screen/factor and most single
    # security studies. Raw prices are necessary only for price-pair studies
    # and explicit index benchmarks, never the unrelated entire raw universe.
    raw_pairs=action in {"technical","backtest","walkforward","portfolio-backtest"}
    benchmarks={v.upper() for v in (args.get("benchmark"),args.get("sector")) if isinstance(v,str)}
    return {key:item for key,item in snap.items() if
            (item[1]["asset_type"]=="stock" and (names is None or key[0] in names)
             and (key[1]==basis or (raw_pairs and key[1]=="raw")))
            or (item[1]["asset_type"]=="index" and key[0] in benchmarks and key[1]=="raw")}

def references(snap):
    return [{"symbol":t,"basis":b,"digest":item[0]} for (t,b),item in snap.items()]
