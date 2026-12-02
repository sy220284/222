"""User-initiated local research jobs with immutable input and bounded execution."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep, time

from . import evidence, journal, series_store
from .provenance import loads, runtime_identity

ALLOWED = {"daily-signals","walkforward", "portfolio-backtest", "minute-strategy", "minute-replay",
           "factor-research", "factor-lab", "screen", "wave-validation", "wave-calibration",
           "analyze", "technical", "forecast", "portfolio", "backtest", "event-study"}
SINGLE = {"daily-signals","walkforward","wave-validation","wave-calibration","analyze","technical","forecast","backtest","event-study"}
MAX_INPUT = 24_000_000
MAX_OUTPUT = 32_000_000
MAX_FROZEN_SERIES = 128_000_000


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS research_task(
        id INTEGER PRIMARY KEY, input_digest TEXT NOT NULL REFERENCES evidence(digest),
        parent_id INTEGER REFERENCES research_task(id), state TEXT NOT NULL,
        timeout_seconds INTEGER NOT NULL, deadline REAL NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        result_digest TEXT REFERENCES evidence(digest), error TEXT)""")
    db.executescript("""CREATE TABLE IF NOT EXISTS research_task_event(
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER NOT NULL REFERENCES research_task(id),
        state TEXT NOT NULL, occurred_at TEXT NOT NULL,
        result_digest TEXT REFERENCES evidence(digest), error TEXT);
    CREATE INDEX IF NOT EXISTS task_event_lookup ON research_task_event(task_id,sequence);
    CREATE TRIGGER IF NOT EXISTS task_event_created AFTER INSERT ON research_task BEGIN
        INSERT INTO research_task_event(task_id,state,occurred_at,result_digest,error)
        VALUES(new.id,new.state,new.updated_at,new.result_digest,new.error);
    END;
    CREATE TRIGGER IF NOT EXISTS task_event_changed AFTER UPDATE ON research_task
        WHEN old.state<>new.state OR old.result_digest IS NOT new.result_digest OR old.error IS NOT new.error
    BEGIN
        INSERT INTO research_task_event(task_id,state,occurred_at,result_digest,error)
        VALUES(new.id,new.state,new.updated_at,new.result_digest,new.error);
    END;
    CREATE TRIGGER IF NOT EXISTS task_event_no_update BEFORE UPDATE ON research_task_event
    BEGIN SELECT RAISE(ABORT,'immutable task event'); END;
    CREATE TRIGGER IF NOT EXISTS task_event_no_delete BEFORE DELETE ON research_task_event
    BEGIN SELECT RAISE(ABORT,'immutable task event'); END;
    INSERT INTO research_task_event(task_id,state,occurred_at,result_digest,error)
        SELECT t.id,t.state,t.updated_at,t.result_digest,t.error FROM research_task t
        WHERE NOT EXISTS(SELECT 1 FROM research_task_event e WHERE e.task_id=t.id);
    """)



def _get(db, ident):
    if type(ident) is not int or ident <= 0:
        raise ValueError("任务编号须为正整数")
    cursor = db.execute("SELECT * FROM research_task WHERE id=?", (ident,))
    row = cursor.fetchone()
    if row is None:
        raise ValueError("任务不存在")
    return dict(zip((column[0] for column in cursor.description), row, strict=True))


def _expire(db):
    db.execute("""UPDATE research_task SET state='interrupted', updated_at=?,
                  error='工作进程未在截止前归档，可显式恢复'
                  WHERE state IN ('queued','running','cancelling') AND deadline<?""",
               (journal.now(), time()))


def status(path, ident, include_result=False):
    if type(include_result) is not bool:
        raise ValueError("include_result 须为布尔值")
    with closing(evidence.connect(path)) as db, db:
        _expire(db)
        row = _get(db, ident)
        item = evidence.load(db, row["input_digest"])["value"]
        row["action"] = item["action"]
        if include_result and row["result_digest"]:
            row["result"] = evidence.load(db, row["result_digest"])["value"]
        return row


TERMINAL={"completed","failed","timed_out","cancelled","interrupted"}

def events(path,ident,after=0,limit=100):
    if type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=200:
        raise ValueError("任务事件游标或分页无效")
    with closing(evidence.connect(path)) as db,db:
        _expire(db)
        task=_get(db,ident)
        max_sequence=db.execute("SELECT max(sequence) FROM research_task_event WHERE task_id=?",(ident,)).fetchone()[0]
        if max_sequence is None or after>max_sequence:
            raise ValueError("任务事件游标不属于该任务")
        if after and not db.execute("SELECT 1 FROM research_task_event WHERE task_id=? AND sequence=?",(ident,after)).fetchone():
            raise ValueError("任务事件游标不属于该任务")
        cursor=db.execute("""SELECT sequence,task_id,state,occurred_at,result_digest,error
            FROM research_task_event WHERE task_id=? AND sequence>? ORDER BY sequence LIMIT ?""",(ident,after,limit+1))
        keys=[col[0] for col in cursor.description]
        rows=[dict(zip(keys,row,strict=True)) for row in cursor.fetchall()]
        return {"rows":rows[:limit],"cursor":rows[min(len(rows),limit)-1]["sequence"] if rows else after,
                "has_more":len(rows)>limit,"terminal":task["state"] in TERMINAL,
                "state":task["state"],"task_id":ident}

def _enqueue(db, digest, timeout, parent=None):
    db.execute("BEGIN IMMEDIATE")
    _expire(db)
    if db.execute("SELECT count(*) FROM research_task WHERE state IN ('queued','running','cancelling')").fetchone()[0] >= 2:
        raise ValueError("工作区同时最多运行两个研究任务")
    if parent is not None and db.execute(
            "SELECT 1 FROM research_task WHERE parent_id=? AND state IN ('queued','running','cancelling')",
            (parent,)).fetchone():
        raise ValueError("该任务已有活动恢复实例")
    now = journal.now()
    return db.execute("""INSERT INTO research_task(input_digest,parent_id,state,timeout_seconds,deadline,created_at,updated_at)
                         VALUES(?,?,'queued',?,?,?,?)""", (digest, parent, timeout, time() + timeout + 12, now, now)).lastrowid


def input_refs(path,action,args):
    if action in {"minute-strategy","minute-replay"}:
        return []
    snap=series_store.snapshot(path)
    basis=args.get("basis","hfq")
    if basis not in ("raw","hfq","qfq"):
        raise ValueError("复权口径无效")
    if action in SINGLE:
        names={args.get("ticker"),args.get("benchmark"),args.get("sector")}-{None}
    elif action=="portfolio-backtest":
        names=set().union(*(set(v) for v in args["targets"].values()))
    elif action=="portfolio":
        names=set(args["weights"])|({args["benchmark"]} if args.get("benchmark") else set())
    else:
        names=None
    if names is not None:
        if any(not isinstance(t,str) for t in names):raise ValueError("任务证券代码无效")
        names={t.upper() for t in names}
    return [{"symbol":t,"basis":b,"digest":item[0]} for (t,b),item in snap.items()
            if (names is None or t in names) and b in (basis,"raw")]

def listing(path,limit=30,before=None):
    if type(limit) is not int or not 1<=limit<=100 or (before is not None and (type(before) is not int or before<=0)):
        raise ValueError("任务列表分页无效")
    with closing(evidence.connect(path)) as db,db:
        _expire(db)
        rows=db.execute("SELECT id FROM research_task"+(" WHERE id<?" if before else "")+" ORDER BY id DESC LIMIT ?",
                        (before,limit+1) if before else (limit+1,)).fetchall()
        tasks=[]
        for (ident,) in rows[:limit]:
            row=_get(db,ident)
            row["action"]=evidence.load(db,row["input_digest"])["value"]["action"]
            tasks.append(row)
    return {"rows":tasks,"next_before":tasks[-1]["id"] if len(rows)>limit else None}

def submit(path, action, args, timeout=180):
    if not isinstance(action, str) or action not in ALLOWED or not isinstance(args, dict):
        raise ValueError("任务只开放本地研究白名单中的操作")
    from .contracts import task_tools,validate
    validate(task_tools(),action,args)
    if type(timeout) is not int or not 5 <= timeout <= 600:
        raise ValueError("任务时间预算须为5—600秒")
    if journal.safe_args(args) != args or len(evidence.canonical(args).encode()) > MAX_INPUT:
        raise ValueError("任务参数包含敏感字段或超过24MB")
    with closing(evidence.connect(path)) as db, db:
        request = journal.begin(db, action, args, series_refs=input_refs(path,action,args))
        (frozen_bytes,) = db.execute("""
            SELECT COALESCE(sum(CASE WHEN json_extract(item.body, '$.storage')='parquet-v1' THEN json_extract(item.body,'$.payload_bytes') ELSE length(CAST(item.body AS BLOB)) END), 0)
            FROM evidence AS receipt, json_each(receipt.body, '$.value.input_series') AS ref
            JOIN evidence AS item ON item.digest=json_extract(ref.value, '$.digest')
            WHERE receipt.digest=?
        """, (request,)).fetchone()
        if frozen_bytes > MAX_FROZEN_SERIES:
            raise ValueError("冻结行情超过128MB，请缩小工作区的数据范围")
        ident = _enqueue(db, request, timeout)
    return _start(path, ident)


def resume(path, ident):
    original = status(path, ident)
    if original["state"] not in ("failed", "timed_out", "cancelled", "interrupted"):
        raise ValueError("仅可恢复已失败、超时、取消或中断的任务")
    with closing(evidence.connect(path)) as db, db:
        request = evidence.load(db, original["input_digest"])["value"]
        if request["runtime"] != runtime_identity():
            raise ValueError("需使用原任务的代码和依赖环境恢复")
        new_id = _enqueue(db, original["input_digest"], original["timeout_seconds"], ident)
    return _start(path, new_id)


def cancel(path, ident):
    with closing(evidence.connect(path)) as db, db:
        _get(db, ident)
        db.execute("""UPDATE research_task
                      SET state=CASE state WHEN 'queued' THEN 'cancelled' ELSE 'cancelling' END, updated_at=?
                      WHERE id=? AND state IN ('queued','running')""", (journal.now(), ident))
    return status(path, ident)


def _start(path, ident):
    flags = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    try:
        process = subprocess.Popen([sys.executable, "-m", "alphastock.research_job", "supervise", str(path), str(ident)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)
        Thread(target=process.wait, daemon=True).start()
    except OSError as exc:
        _finish(path, ident, "failed", error=f"工作进程启动失败：{type(exc).__name__}")
    return status(path, ident)


def _finish(path, ident, state, result=None, error=None):
    with closing(evidence.connect(path)) as db, db:
        result_digest = evidence.store(db, "task_result", result) if state == "completed" else None
        db.execute("""UPDATE research_task SET
                      state=CASE WHEN state='cancelling' THEN 'cancelled' ELSE ? END,
                      result_digest=CASE WHEN state='cancelling' THEN NULL ELSE ? END,
                      error=CASE WHEN state='cancelling' THEN NULL ELSE ? END, updated_at=?
                      WHERE id=? AND state IN ('queued','running','cancelling')""",
                   (state, result_digest, error, journal.now(), ident))


def supervise(path, ident):
    with closing(evidence.connect(path)) as db, db:
        _expire(db)
        row = _get(db, ident)
        claimed = db.execute("""UPDATE research_task SET state='running',updated_at=?
                                WHERE id=? AND state='queued'""", (journal.now(), ident))
        if not claimed.rowcount:
            return
    # The worker is restricted to the fixed local operation set. No provider or model credentials.
    allowed_env = {"PATH", "SYSTEMROOT", "WINDIR", "HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR",
                   "PYTHONPATH", "PYTHONHOME", "LD_LIBRARY_PATH", "LANG", "LC_ALL"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed_env}
    env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", POLARS_MAX_THREADS="2", PYTHONUTF8="1")
    try:
        with TemporaryDirectory(prefix="alphastock-task-") as temporary:
            output = Path(temporary) / "result.json"
            error_output = Path(temporary) / "error.txt"
            with output.open("wb") as stdout, error_output.open("wb") as stderr:
                child = subprocess.Popen(
                    [sys.executable, "-m", "alphastock.research_job", "execute", str(path), str(ident), temporary],
                    stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, env=env,
                )
                try:
                    cutoff = min(time() + row["timeout_seconds"], row["deadline"] - 3)
                    while child.poll() is None:
                        with closing(evidence.connect(path)) as db:
                            state = _get(db, ident)["state"]
                        if state != "running" or time() >= cutoff or output.stat().st_size > MAX_OUTPUT:
                            child.kill()
                            child.wait()
                            if state == "cancelling":
                                _finish(path, ident, "cancelled")
                            elif time() >= cutoff:
                                _finish(path, ident, "timed_out", error="任务超过执行时间预算")
                            else:
                                _finish(path, ident, "failed", error="任务状态中断或输出超过32MB")
                            return
                        sleep(.15)
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait()
                if child.returncode:
                    with error_output.open(encoding="utf-8", errors="replace") as errors:
                        raise RuntimeError(errors.read(500) or "工作进程异常退出")
            if output.stat().st_size > MAX_OUTPUT:
                raise ValueError("任务输出超过32MB")
            _finish(path, ident, "completed", result=loads(output.read_text(encoding="utf-8")))
    except Exception as exc:
        _finish(path, ident, "failed", error=str(exc)[:500])


def execute(path, ident, temporary):
    from .workspace import Workspace
    with closing(evidence.connect(path)) as db:
        row = _get(db, ident)
        frozen = evidence.load(db, row["input_digest"])["value"]
        if frozen["action"] not in ALLOWED or frozen["runtime"] != runtime_identity():
            raise ValueError("任务操作或冻结运行环境不匹配")
        snapshot = series_store.frozen_snapshot(db,frozen["input_series"])
    # Read immutable source objects in place. No copying full datasets or changing active references.
    worker = Workspace(Path(path).parent)
    worker._active_snapshot=snapshot
    from .contracts import task_tools,validate
    args=validate(task_tools(),frozen["action"],frozen["arguments"])
    result = worker._dispatch(frozen["action"], args)
    sys.stdout.write(evidence.canonical(result))


if __name__ == "__main__":
    mode, path, ident, *extra = sys.argv[1:]
    if mode == "supervise" and not extra:
        supervise(Path(path), int(ident))
    elif mode == "execute" and len(extra) == 1:
        try:
            execute(Path(path), int(ident), extra[0])
        except Exception as error:
            sys.stderr.write(f"{type(error).__name__}: {error}")
            raise SystemExit(1)
    else:
        raise SystemExit("未知研究工作进程操作")
