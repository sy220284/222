"""Append-only evidence store, content-addressed input snapshots and reproducibility."""
import hashlib,json,sqlite3
from datetime import datetime,timezone
from dataclasses import asdict
from .provenance import CONTRACT_VERSION,loads
from . import columnar_lake,record_lake

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def series_payload(series):
    rows=[]
    for b in series.bars:
        r=asdict(b);r["day"]=b.day.isoformat();rows.append(r)
    return {"contract_version":CONTRACT_VERSION,"frequency":"day","timezone":"Asia/Shanghai","volume_unit":"share","amount_unit":"CNY","ticker":series.ticker,"basis":series.basis,"as_of":series.as_of.isoformat(),"source":series.source,
            "dataset_version":series.dataset_version,"asset_type":series.asset_type,"missing_suspended_sessions":[d.isoformat() for d in series.missing_suspended_sessions],"bars":rows}

def connect(path):
    db=sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""CREATE TABLE IF NOT EXISTS evidence(digest TEXT PRIMARY KEY,kind TEXT NOT NULL,created_at TEXT NOT NULL,body TEXT NOT NULL);
    CREATE TRIGGER IF NOT EXISTS evidence_no_update BEFORE UPDATE ON evidence BEGIN SELECT RAISE(ABORT,'immutable evidence'); END;
    CREATE TRIGGER IF NOT EXISTS evidence_no_delete BEFORE DELETE ON evidence BEGIN SELECT RAISE(ABORT,'immutable evidence'); END;""")
    return db

def store(db,kind,value):
    body=canonical({"kind":kind,"value":value})
    digest=hashlib.sha256(body.encode()).hexdigest()
    existing=db.execute("SELECT 1 FROM evidence WHERE digest=?",(digest,)).fetchone()
    if existing:
        if canonical(load(db,digest))!=body:
            raise ValueError("证据哈希与存储内容冲突")
        return digest
    root=columnar_lake.root_for(db)
    if kind=="series" and root is not None:
        stored=canonical(columnar_lake.publish(root,digest,value,canonical))
    elif root is not None and record_lake.eligible(kind,value):
        stored=canonical(record_lake.publish(record_lake.root_for(db,kind),digest,kind,value,canonical))
    else:stored=body
    with db:
        inserted=db.execute("INSERT INTO evidence VALUES(?,?,?,?) ON CONFLICT(digest) DO NOTHING",(digest,kind,datetime.now(timezone.utc).isoformat(),stored))
    if not inserted.rowcount and canonical(load(db,digest))!=body:
        raise ValueError("证据哈希与存储内容冲突")
    return digest

def load(db,digest):
    row=db.execute("SELECT kind,body FROM evidence WHERE digest=?",(digest,)).fetchone()
    if row is None:
        raise KeyError("证据不存在")
    stored=loads(row[1])
    if stored.get("storage")==record_lake.STORAGE and row[0] in record_lake.SECTIONS:
        if stored["kind"]!=row[0]:raise ValueError("证据类型冲突")
        result=record_lake.read(record_lake.root_for(db,row[0]),digest,stored,loads)
        if hashlib.sha256(canonical(result).encode()).hexdigest()!=digest:raise ValueError("证据完整性校验失败")
        return result
    if row[0]=="series":
        if stored.get("storage")=="parquet-v1":
            root=columnar_lake.root_for(db)
            if root is None:
                raise ValueError("Parquet 证据需要持久工作区")
            result=columnar_lake.read(root,digest,stored,loads)
            if hashlib.sha256(canonical(result).encode()).hexdigest()!=digest:
                raise ValueError("证据完整性校验失败")
            return result
    if hashlib.sha256(row[1].encode()).hexdigest()!=digest:
        raise ValueError("证据完整性校验失败")
    return loads(row[1])
