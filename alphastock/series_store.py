"""Immutable snapshot index and lazy per-security reads."""
from collections.abc import Mapping
from contextlib import closing
from . import evidence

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
        if row is None:
            raise ValueError("冻结行情索引不存在")
        meta=evidence.loads(row[0])
        if key in result or key!=(meta["symbol"],meta["basis"]):
            raise ValueError("冻结行情身份冲突")
        result[key]=(digest,meta)
    return result
