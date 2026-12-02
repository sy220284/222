"""Immutable receipts for local research operations and their evidence."""
import hashlib
from datetime import datetime,timezone
from . import evidence
from .provenance import runtime_identity

def init(db):
    db.executescript("""CREATE TABLE IF NOT EXISTS research_run(id INTEGER PRIMARY KEY,action TEXT NOT NULL,started_at TEXT NOT NULL,finished_at TEXT NOT NULL,status TEXT NOT NULL,request_digest TEXT NOT NULL REFERENCES evidence(digest),result_digest TEXT REFERENCES evidence(digest),error_type TEXT);
    CREATE TRIGGER IF NOT EXISTS research_run_no_update BEFORE UPDATE ON research_run BEGIN SELECT RAISE(ABORT,'immutable research run'); END;
    CREATE TRIGGER IF NOT EXISTS research_run_no_delete BEFORE DELETE ON research_run BEGIN SELECT RAISE(ABORT,'immutable research run'); END;""")

def now():return datetime.now(timezone.utc).isoformat()

def safe_args(value):
    if isinstance(value,dict):
        out={}
        for k,v in value.items():
            if any(word in k.lower() for word in ("token","password","secret","api_key","authorization","credential","endpoint","url")):
                out[k]="[redacted]"
            elif k=="content" and isinstance(v,str):
                out[k]={"sha256":hashlib.sha256(v.encode()).hexdigest(),"length":len(v)}
            else:out[k]=safe_args(v)
        return out
    if isinstance(value,list):return [safe_args(v) for v in value]
    return value

def begin(db,action,args,*,include_series=True,series_refs=None):
    active=series_refs if series_refs is not None else [{"symbol":t,"basis":b,"digest":d} for t,b,d in db.execute("SELECT ticker,basis,digest FROM active_series ORDER BY ticker,basis")] if include_series else []
    return evidence.store(db,"run_request",{"action":action,"arguments":safe_args(args),"input_series":active,"runtime":runtime_identity()})

def finish(db,action,started,request,result=None,error=None):
    digest=None if error is not None else evidence.store(db,action,result)
    with db:
        cur=db.execute("INSERT INTO research_run(action,started_at,finished_at,status,request_digest,result_digest,error_type) VALUES(?,?,?,?,?,?,?)",
                       (action,started,now(),"failed" if error is not None else "completed",request,digest,type(error).__name__ if error is not None else None))
    return cur.lastrowid,digest

def history(db,limit=50,before=None):
    if type(limit) is not int or not 1<=limit<=200 or (before is not None and (type(before) is not int or before<1)):raise ValueError("历史分页参数无效")
    query="SELECT id,action,started_at,finished_at,status,request_digest,result_digest,error_type FROM research_run"
    rows=db.execute(query+(" WHERE id<?" if before else "")+" ORDER BY id DESC LIMIT ?",(before,limit+1) if before else (limit+1,)).fetchall()
    keys=("id","action","started_at","finished_at","status","request_digest","result_digest","error_type")
    return {"rows":[dict(zip(keys,r)) for r in rows[:limit]],"next_before":rows[limit-1][0] if len(rows)>limit else None}

def detail(db,ident):
    if type(ident) is not int or ident<1:raise ValueError("研究编号无效")
    row=db.execute("SELECT action,started_at,finished_at,status,request_digest,result_digest,error_type FROM research_run WHERE id=?",(ident,)).fetchone()
    if row is None:raise KeyError("研究记录不存在")
    return {"id":ident,"action":row[0],"started_at":row[1],"finished_at":row[2],"status":row[3],"request":evidence.load(db,row[4])["value"],
            "result":evidence.load(db,row[5])["value"] if row[5] else None,"error_type":row[6]}
