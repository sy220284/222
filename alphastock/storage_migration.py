"""Explicit, resumable migration of archived daily evidence, preserving logical identity."""
from contextlib import closing
from hashlib import sha256
from . import evidence, columnar_lake, series_store

def status(path):
    with closing(evidence.connect(path)) as db:
        row=db.execute("""SELECT count(*),
            COALESCE(sum(CASE WHEN json_extract(e.body,'$.storage')='parquet-v1' THEN 1 ELSE 0 END),0),
            COALESCE(sum(CASE WHEN m.digest IS NULL THEN 1 ELSE 0 END),0)
            FROM evidence e LEFT JOIN series_metadata m ON m.digest=e.digest WHERE e.kind='series'""").fetchone()
        return {"total":row[0],"parquet":row[1],"legacy_inline":row[0]-row[1],"missing_metadata":row[2]}

def migrate(path):
    """Each committed object is independently verified; interruption resumes on rerun.

    SQLite's logical evidence digest and all foreign keys stay unchanged.
    Only the representation changes, under an exclusive writer transaction.
    """
    migrated=0;indexed=0;verified=0;cursor=""
    while True:
        with closing(evidence.connect(path)) as db:
            rows=db.execute("SELECT digest FROM evidence WHERE kind='series' AND digest>? ORDER BY digest LIMIT 64",(cursor,)).fetchall()
        if not rows:break
        for (digest,) in rows:
            with closing(evidence.connect(path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                body=db.execute("SELECT body FROM evidence WHERE digest=? AND kind='series'",(digest,)).fetchone()[0]
                old=evidence.loads(body)
                original=evidence.load(db,digest)
                value=original["value"]
                # Validate the shared domain contract before publishing.
                from .workspace import restore
                restore(value)
                if old.get("storage")!="parquet-v1":
                    root=columnar_lake.root_for(db)
                    if root is None:raise ValueError("迁移需要持久工作区")
                    descriptor=columnar_lake.publish(root,digest,value,evidence.canonical)
                    reconstructed=columnar_lake.read(root,digest,descriptor,evidence.loads)
                    if evidence.canonical(reconstructed)!=evidence.canonical(original) or sha256(evidence.canonical(reconstructed).encode()).hexdigest()!=digest:
                        raise ValueError("迁移后证据摘要不一致")
                    # DDL and row change are transactional. Concurrent writers cannot
                    # observe the trigger removed; exceptions roll back both.
                    trigger=db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='evidence_no_update'").fetchone()
                    if trigger is None:raise ValueError("不可变证据保护缺失")
                    db.execute("DROP TRIGGER evidence_no_update")
                    db.execute("UPDATE evidence SET body=? WHERE digest=? AND body=?",(evidence.canonical(descriptor),digest,body))
                    db.execute(trigger[0])
                    if evidence.canonical(evidence.load(db,digest))!=evidence.canonical(original):
                        raise ValueError("迁移后归档复核失败")
                    migrated+=1
                missing=db.execute("SELECT 1 FROM series_metadata WHERE digest=?",(digest,)).fetchone() is None
                series_store.index(db,digest,value)
                indexed+=int(missing)
                verified+=1
            cursor=digest
    result=status(path)
    return {**result,"migrated":migrated,"indexed":indexed,"verified":verified,
            "complete":result["legacy_inline"]==0 and result["missing_metadata"]==0}
