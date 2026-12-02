"""Immutable structured evidence sections with a bounded, typed query surface.

Original provider field names and JSON values are retained exactly. Observation
dates and publication dates are independent columns; neither is a PIT assertion.
"""
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import os
from .columnar_lake import root_for as daily_root,_path,_file_hash

SECTIONS={
    "cached_data":("rows",),
    "financial-reconstruction":("rows",),
    "financial-analysis":("evidence",),
    "financial-risk":("rows","raw_ratio_evidence"),
    "fundamentals":("rows",),
    "corporate-events":("rows",),
    "macro-data":("rows",),
    "lake-dataset":("rows",),
    "historical-universe":("snapshots",),
    "industry-events":("rows",),
    "industry-chain":("nodes","edges"),
    "factor-research":("results",),
    "factor-lab":("candidates","selected"),
    "screen":("picks",),
    "market-window":("sessions",),
    "historical-roster":("rows",),
    "daily-package":("rows",),
    "announcements":("rows",),
    "news":("rows",),
    "flows":("rows",),
    "sina-flow":("rows",),
    "dragon-tiger":("rows",),
    "chip":("rows",),
    "ipo-calendar":("rows",)
}
STORAGE="records-parquet-v1"

def eligible(kind,value):
    if not isinstance(value,dict):return ()
    keys=tuple(k for k in SECTIONS.get(kind,()) if isinstance(value.get(k),list)
               and all(isinstance(row,dict) for row in value[k]))
    return keys if any(value[k] for k in keys) else ()

def root_for(db,kind):
    root=daily_root(db)
    if root is None:return None
    if kind not in SECTIONS:raise ValueError("未知结构化证据类型")
    return root.parent/"records"/kind

def _day(value):
    if not isinstance(value,str):return None
    # Only explicit ISO day or ISO timestamp date prefix, never a guessed date.
    try:
        day=date.fromisoformat(value[:10])
        if len(value)==10 or value[10] in ("T"," "):return day.isoformat()
    except ValueError:pass
    return None

def columns(value,row):
    sym=row.get("symbol",row.get("ticker",value.get("symbol")))
    if not isinstance(sym,str):sym=None
    fields=("trade_date","day","report_period","period_end","period","as_of_date","date","as_of")
    if isinstance(value.get("date_field"),str):fields=(value["date_field"],*fields)
    observation=next((d for k in fields if (d:=_day(row.get(k))) is not None),None)
    known=next((d for k in ("published_date","announce_date","notice_date","publication_date") if (d:=_day(row.get(k))) is not None),None)
    return sym,observation,known

def snapshot_day(kind,value):
    """Only documented cross-sections have an envelope observation date."""
    source=value.get("source")
    if kind in ("historical-roster","daily-package") or (
            kind=="cached_data" and isinstance(source,str) and
            (source=="BaoStock:query_all_stock" or source.startswith("TDX daily package"))):
        return _day(value.get("as_of"))
    return None

def publish(root,digest,kind,value,canonical):
    import duckdb
    sections=eligible(kind,value)
    if not sections:raise ValueError("结构化证据没有可列式化的记录")
    target=root/digest[:2];target.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".publish-",dir=target) as tmp:
        pending=Path(tmp)/"records.parquet"
        with closing(duckdb.connect(":memory:",config={"threads":1})) as db:
            db.execute("""CREATE TEMP TABLE records(section VARCHAR,ordinal BIGINT,
                symbol VARCHAR,observation_date DATE,publication_date DATE,row_json VARCHAR)""")
            for key in sections:
                # Bounded conversion rather than one Python tuple per full dataset.
                for start in range(0,len(value[key]),2048):
                    batch=[(key,start+i,*columns(value,row),canonical(row))
                           for i,row in enumerate(value[key][start:start+2048])]
                    # DuckDB inserts an entire vector per statement.
                    db.execute("""INSERT INTO records SELECT unnest(?::VARCHAR[]),unnest(?::BIGINT[]),
                        unnest(?::VARCHAR[]),unnest(?::DATE[]),unnest(?::DATE[]),unnest(?::VARCHAR[])""",
                        [list(col) for col in zip(*batch,strict=True)])
            db.sql("SELECT * FROM records ORDER BY section,ordinal").write_parquet(str(pending),compression="zstd")
        checksum=_file_hash(pending)
        os.replace(pending,_path(root,digest,checksum))
    return {"kind":kind,"storage":STORAGE,"file_sha256":checksum,
            "payload_bytes":len(canonical({"kind":kind,"value":value}).encode()),
            "sections":{key:len(value[key]) for key in sections},
            "value":{k:v for k,v in value.items() if k not in sections}}

def _verified(root,digest,descriptor):
    if root is None:raise ValueError("结构化证据需要持久工作区")
    path=_path(root,digest,descriptor["file_sha256"])
    if not path.is_file() or _file_hash(path)!=descriptor["file_sha256"]:
        raise ValueError("结构化Parquet对象缺失或完整性校验失败")
    return path

def read(root,digest,descriptor,loads):
    import duckdb
    path=_verified(root,digest,descriptor)
    sections={key:[] for key in descriptor["sections"]}
    with closing(duckdb.connect(":memory:",config={"threads":1})) as db:
        for key,ordinal,body in db.execute("SELECT section,ordinal,row_json FROM read_parquet(?) ORDER BY section,ordinal",[str(path)]).fetchall():
            if key not in sections or ordinal!=len(sections[key]):raise ValueError("结构化证据行索引冲突")
            sections[key].append(loads(body))
    if {k:len(v) for k,v in sections.items()}!=descriptor["sections"]:raise ValueError("结构化证据行数不一致")
    return {"kind":descriptor["kind"],"value":{**descriptor["value"],**sections}}

def window(root,digest,descriptor,section,offset,limit,symbol,start,end,loads):
    import duckdb
    path=_verified(root,digest,descriptor)
    if section not in descriptor["sections"]:raise ValueError("证据分区不存在")
    clauses=["section=?"];params=[str(path),section]
    if symbol is not None:clauses.append("symbol=?");params.append(symbol)
    # Existing Parquet files may lack a row date for roster cross-sections.
    # Resolve only a known snapshot envelope, without modifying its digest or file.
    snapshot=snapshot_day(descriptor["kind"],descriptor["value"])
    for op,value in ((">=",start),("<=",end)):
        if value is not None:
            if snapshot is None:clauses.append("observation_date"+op+"CAST(? AS DATE)");params.append(value)
            else:clauses.append("coalesce(observation_date,CAST(? AS DATE))"+op+"CAST(? AS DATE)");params.extend((snapshot,value))
    where=" AND ".join(clauses)
    with closing(duckdb.connect(":memory:",config={"threads":1})) as db:
        total=db.execute("SELECT count(*) FROM read_parquet(?) WHERE "+where,params).fetchone()[0]
        rows=db.execute("SELECT ordinal,row_json FROM read_parquet(?) WHERE "+where+" ORDER BY ordinal LIMIT ? OFFSET ?",[*params,limit,offset]).fetchall()
    return total,[{"ordinal":i,"record":loads(body)} for i,body in rows]

def query(db,digest,section,offset=0,limit=200,symbol=None,start=None,end=None):
    from . import evidence
    from .domain import symbol as normalize
    if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):raise ValueError("证据摘要无效")
    if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=1000:raise ValueError("证据分页参数无效")
    if symbol is not None:symbol=normalize(symbol)
    if start is not None:start=date.fromisoformat(start).isoformat()
    if end is not None:end=date.fromisoformat(end).isoformat()
    if start and end and start>end:raise ValueError("证据日期区间无效")
    row=db.execute("SELECT kind,body FROM evidence WHERE digest=?",(digest,)).fetchone()
    if row is None or row[0] not in SECTIONS:raise ValueError("指定结构化证据不存在")
    kind,body=row;descriptor=evidence.loads(body)
    if descriptor.get("storage")==STORAGE:
        if descriptor["kind"]!=kind:raise ValueError("结构化证据类型冲突")
        total,rows=window(root_for(db,kind),digest,descriptor,section,offset,limit,symbol,start,end,evidence.loads)
        metadata=descriptor["value"];storage=STORAGE
    else:
        value=evidence.load(db,digest)["value"]
        keys=eligible(kind,value)
        if section not in keys:raise ValueError("证据分区不存在")
        matched=[]
        for i,record in enumerate(value[section]):
            sym,d,_=columns(value,record)
            if d is None:d=snapshot_day(kind,value)
            if symbol is not None and sym!=symbol:continue
            if start is not None and (d is None or d<start):continue
            if end is not None and (d is None or d>end):continue
            matched.append({"ordinal":i,"record":record})
        total=len(matched);rows=matched[offset:offset+limit]
        metadata={k:v for k,v in value.items() if k not in keys};storage="legacy-inline"
    return {"digest":digest,"kind":kind,"storage":storage,"section":section,"total":total,
            "offset":offset,"next_offset":offset+len(rows) if offset+len(rows)<total else None,
            "rows":rows,"metadata":metadata,
            "date_semantics":"observation_date; not publication date or proof of PIT"}
