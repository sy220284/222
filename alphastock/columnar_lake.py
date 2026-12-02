"""Content-addressed daily Parquet objects. SQLite stores references, not duplicate bars."""
from contextlib import closing
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import re

def root_for(db):
    location=next(row[2] for row in db.execute("PRAGMA database_list") if row[1]=="main")
    return Path(location).parent/"lake"/"daily" if location else None

def _file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()

def _path(root,digest,checksum):
    if not all(isinstance(v,str) and re.fullmatch(r"[0-9a-f]{64}",v) for v in (digest,checksum)):
        raise ValueError("行情对象摘要无效")
    return root/digest[:2]/(digest+"-"+checksum+".parquet")

def publish(root,digest,value,canonical):
    import duckdb
    rows=[canonical(row) for row in value["bars"]]
    if not rows:
        raise ValueError("行情快照为空")
    target_dir=root/digest[:2]
    target_dir.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".publish-",dir=target_dir) as tmp:
        pending=Path(tmp)/"bars.parquet"
        with closing(duckdb.connect(":memory:",config={"threads":1})) as db:
            db.execute("CREATE TEMP TABLE canonical_rows AS SELECT unnest(?::VARCHAR[]) AS row_json",[rows])
            # Keep exact canonical row text to preserve historical evidence digests.
            # Numeric columns remain independently queryable with DuckDB predicate pushdown.
            db.sql("""SELECT CAST(json_extract_string(row_json,'$.day') AS DATE) AS trade_date,
                CAST(json_extract(row_json,'$.open') AS DOUBLE) AS open,
                CAST(json_extract(row_json,'$.high') AS DOUBLE) AS high,
                CAST(json_extract(row_json,'$.low') AS DOUBLE) AS low,
                CAST(json_extract(row_json,'$.close') AS DOUBLE) AS close,
                CAST(json_extract(row_json,'$.volume') AS DOUBLE) AS volume,
                CAST(json_extract(row_json,'$.amount') AS DOUBLE) AS amount,
                CAST(json_extract(row_json,'$.suspended') AS BOOLEAN) AS suspended,
                CAST(json_extract(row_json,'$.limit_up') AS DOUBLE) AS limit_up,
                CAST(json_extract(row_json,'$.limit_down') AS DOUBLE) AS limit_down,
                CAST(json_extract(row_json,'$.opening_volume') AS DOUBLE) AS opening_volume,
                CAST(json_extract(row_json,'$.unlimited') AS BOOLEAN) AS unlimited,
                row_json FROM canonical_rows ORDER BY trade_date""").write_parquet(str(pending),compression="zstd")
        checksum=_file_hash(pending)
        dest=_path(root,digest,checksum)
        os.replace(pending,dest)
    return {"kind":"series","storage":"parquet-v1","file_sha256":checksum,
            "payload_bytes":len(canonical({"kind":"series","value":value}).encode()),
            "value":{k:v for k,v in value.items() if k!="bars"}}

def read(root,digest,descriptor,loads):
    import duckdb
    path=_path(root,digest,descriptor["file_sha256"])
    if not path.is_file() or _file_hash(path)!=descriptor["file_sha256"]:
        raise ValueError("Parquet 行情对象缺失或完整性校验失败")
    with closing(duckdb.connect(":memory:",config={"threads":1})) as db:
        rows=db.execute("SELECT row_json FROM read_parquet(?) ORDER BY trade_date",[str(path)]).fetchall()
    return {"kind":"series","value":{**descriptor["value"],"bars":[loads(row[0]) for row in rows]}}

def window(root,digest,descriptor,start,end,*,lookback=0):
    """Read an interval and at most lookback preceding observations for indicators."""
    import duckdb
    if type(lookback) is not int or not 0<=lookback<=1000:
        raise ValueError("行情预热范围无效")
    path=_path(root,digest,descriptor["file_sha256"])
    if not path.is_file() or _file_hash(path)!=descriptor["file_sha256"]:
        raise ValueError("Parquet 行情对象缺失或完整性校验失败")
    with closing(duckdb.connect(":memory:",config={"threads":1})) as db:
        cursor=db.execute("""WITH warmup AS (
            SELECT * FROM read_parquet(?) WHERE trade_date<CAST(? AS DATE)
            ORDER BY trade_date DESC LIMIT ?
            ), requested AS (
            SELECT * FROM read_parquet(?) WHERE trade_date BETWEEN CAST(? AS DATE) AND CAST(? AS DATE)
            ), combined AS (SELECT * FROM warmup UNION ALL SELECT * FROM requested)
            SELECT trade_date,open,high,low,close,volume,amount,suspended,
            limit_up,limit_down,opening_volume,unlimited FROM combined ORDER BY trade_date""",
            [str(path),str(start),lookback,str(path),str(start),str(end)])
        keys=[c[0] for c in cursor.description]
        return [{**dict(zip(keys,row,strict=True)),"trade_date":row[0].isoformat()} for row in cursor.fetchall()]
