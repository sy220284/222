"""Resumable migration of immutable daily and structured evidence."""
from contextlib import closing
from hashlib import sha256
from . import evidence,columnar_lake,record_lake,series_store

KINDS=tuple(sorted({"series",*record_lake.SECTIONS}))
PLACEHOLDERS=",".join("?" for _ in KINDS)

def status(path):
    with closing(evidence.connect(path)) as db:
        row=db.execute("""SELECT count(*),
            COALESCE(sum(CASE WHEN json_extract(e.body,'$.storage')='parquet-v1' THEN 1 ELSE 0 END),0),
            COALESCE(sum(CASE WHEN m.digest IS NULL THEN 1 ELSE 0 END),0)
            FROM evidence e LEFT JOIN series_metadata m ON m.digest=e.digest WHERE e.kind='series'""").fetchone()
        records={"total":0,"parquet":0,"legacy_inline":0}
        cursor=db.execute("SELECT kind,body FROM evidence WHERE kind IN ("+PLACEHOLDERS+") AND kind!='series'",KINDS)
        for kind,body in cursor:
            descriptor=evidence.loads(body)
            if descriptor.get("storage")==record_lake.STORAGE:
                records["total"]+=1;records["parquet"]+=1
            elif record_lake.eligible(kind,descriptor["value"]):
                records["total"]+=1;records["legacy_inline"]+=1
        return {"total":row[0],"parquet":row[1],"legacy_inline":row[0]-row[1],
                "missing_metadata":row[2],"structured":records}

def _replace(db,digest,body,descriptor,original):
    trigger=db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='evidence_no_update'").fetchone()
    if trigger is None:raise ValueError("不可变证据保护缺失")
    db.execute("DROP TRIGGER evidence_no_update")
    updated=db.execute("UPDATE evidence SET body=? WHERE digest=? AND body=?",
                       (evidence.canonical(descriptor),digest,body))
    if updated.rowcount!=1:raise ValueError("迁移期间原始证据改变")
    db.execute(trigger[0])
    if evidence.canonical(evidence.load(db,digest))!=evidence.canonical(original):
        raise ValueError("迁移后归档复核失败")

def migrate(path):
    """Each object committed independently; all logical digests are preserved."""
    migrated=indexed=verified=records_migrated=records_verified=0;cursor=""
    while True:
        with closing(evidence.connect(path)) as db:
            rows=db.execute("SELECT digest FROM evidence WHERE kind IN ("+PLACEHOLDERS+") AND digest>? ORDER BY digest LIMIT 64",(*KINDS,cursor)).fetchall()
        if not rows:break
        for (digest,) in rows:
            with closing(evidence.connect(path)) as db,db:
                db.execute("BEGIN IMMEDIATE")
                kind,body=db.execute("SELECT kind,body FROM evidence WHERE digest=?",(digest,)).fetchone()
                old=evidence.loads(body)
                original=evidence.load(db,digest)
                value=original["value"]
                daily=kind=="series"
                if daily:series_store.restore(value)
                if daily or record_lake.eligible(kind,value):
                    lake=columnar_lake if daily else record_lake
                    expected="parquet-v1" if daily else record_lake.STORAGE
                    if old.get("storage")!=expected:
                        root=lake.root_for(db) if daily else lake.root_for(db,kind)
                        if root is None:raise ValueError("迁移需要持久工作区")
                        descriptor=lake.publish(root,digest,value,evidence.canonical) if daily else lake.publish(root,digest,kind,value,evidence.canonical)
                        reconstructed=lake.read(root,digest,descriptor,evidence.loads)
                        if evidence.canonical(reconstructed)!=evidence.canonical(original) or sha256(evidence.canonical(reconstructed).encode()).hexdigest()!=digest:
                            raise ValueError("迁移后证据摘要不一致")
                        _replace(db,digest,body,descriptor,original)
                        if daily:migrated+=1
                        else:records_migrated+=1
                    if daily:
                        missing=db.execute("SELECT 1 FROM series_metadata WHERE digest=?",(digest,)).fetchone() is None
                        series_store.index(db,digest,value)
                        indexed+=int(missing);verified+=1
                    else:records_verified+=1
            cursor=digest
    result=status(path)
    return {**result,"migrated":migrated,"indexed":indexed,"verified":verified,
            "structured_migrated":records_migrated,"structured_verified":records_verified,
            "complete":result["legacy_inline"]==0 and result["missing_metadata"]==0 and result["structured"]["legacy_inline"]==0}
