"""Explicit bounded cache keyed by complete query, provider identity and runtime.
No stale-on-error. All successful responses are immutable evidence."""
from datetime import datetime,timezone,timedelta
import hashlib
from . import evidence
from .provenance import runtime_identity

def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS data_cache(key TEXT PRIMARY KEY,digest TEXT NOT NULL REFERENCES evidence(digest),fetched_at TEXT NOT NULL)""")
    db.commit()

def fetch(db,query,loader,ttl=3600,refresh=False,now=None):
    if type(ttl) is not int or not 0<=ttl<=86400 or type(refresh) is not bool:raise ValueError("缓存参数无效")
    supplied_now=now
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None:raise ValueError("缓存时间需要时区")
    key=hashlib.sha256(evidence.canonical({"query":query,"code":runtime_identity()["code_sha256"]}).encode()).hexdigest()
    row=db.execute("SELECT digest,fetched_at FROM data_cache WHERE key=?",(key,)).fetchone()
    if row and not refresh and timedelta(0)<=now-datetime.fromisoformat(row[1])<timedelta(seconds=ttl):
        return {"value":evidence.load(db,row[0])["value"],"cache_hit":True,"fetched_at":row[1],"digest":row[0]}
    value=loader()
    digest=evidence.store(db,"cached_data",value)
    stamp=(supplied_now or datetime.now(timezone.utc)).isoformat()
    with db:db.execute("INSERT INTO data_cache VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET digest=excluded.digest,fetched_at=excluded.fetched_at",(key,digest,stamp))
    return {"value":value,"cache_hit":False,"fetched_at":stamp,"digest":digest}
