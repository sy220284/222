"""Immutable prediction ledger and dated outcome evaluation."""
import sqlite3,json
from datetime import date,datetime,timezone
from math import isfinite
from zoneinfo import ZoneInfo
from .domain import symbol

def connect(path):
    db=sqlite3.connect(path)
    db.execute("""CREATE TABLE IF NOT EXISTS prediction(id INTEGER PRIMARY KEY,ticker TEXT NOT NULL,as_of TEXT NOT NULL,
               horizon INTEGER NOT NULL,reference REAL NOT NULL,lower REAL NOT NULL,upper REAL NOT NULL,
               direction TEXT NOT NULL,basis TEXT NOT NULL,model TEXT NOT NULL,evidence TEXT NOT NULL,created_at TEXT NOT NULL)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS prediction_no_update BEFORE UPDATE ON prediction BEGIN SELECT RAISE(ABORT,'immutable prediction'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS prediction_no_delete BEFORE DELETE ON prediction BEGIN SELECT RAISE(ABORT,'immutable prediction'); END""")
    db.execute("""CREATE TABLE IF NOT EXISTS outcome(id INTEGER PRIMARY KEY,prediction_id INTEGER NOT NULL,
               evaluated_at TEXT NOT NULL,result TEXT NOT NULL,FOREIGN KEY(prediction_id) REFERENCES prediction(id))""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS outcome_no_update BEFORE UPDATE ON outcome BEGIN SELECT RAISE(ABORT,'immutable outcome'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS outcome_no_delete BEFORE DELETE ON outcome BEGIN SELECT RAISE(ABORT,'immutable outcome'); END""")
    return db

def record(db,ticker,as_of,horizon,reference,lower,upper,direction,basis,model,evidence):
    if not isinstance(horizon,int) or horizon<1 or direction not in ("up","down","flat") or basis not in ("raw","hfq"):
        raise ValueError("预测参数无效（禁止基准随时间变化的前复权）")
    if not all(isfinite(x) and x>0 for x in (reference,lower,upper)) or lower>upper or not model or not evidence:
        raise ValueError("预测必须含价格区间、模型版本及证据")
    with db:
        row=db.execute("INSERT INTO prediction(ticker,as_of,horizon,reference,lower,upper,direction,basis,model,evidence,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (symbol(ticker),date.fromisoformat(as_of).isoformat(),horizon,reference,lower,upper,direction,basis,model,json.dumps(evidence,ensure_ascii=False,allow_nan=False),datetime.now(timezone.utc).isoformat()))
    return row.lastrowid

def evaluate(db,ident,series):
    row=db.execute("SELECT ticker,as_of,horizon,reference,lower,upper,direction,basis,created_at FROM prediction WHERE id=?",(ident,)).fetchone()
    if row is None: raise ValueError("预测不存在")
    ticker,as_of,horizon,reference,lower,upper,direction,basis,created_at=row
    if series.ticker!=ticker or series.basis!=basis: raise ValueError("核验证券或口径不匹配")
    reference_day=date.fromisoformat(as_of)
    reference_bars=[b for b in series.bars if b.day==reference_day]
    if not reference_bars or abs(reference_bars[0].close-reference)>max(0.000001,reference*1e-6):
        raise ValueError("预测基准价格与核验数据不一致")
    future=[b for b in series.bars if b.day>reference_day]
    if len(future)<horizon: return {"status":"pending","available_bars":len(future)}
    b=future[horizon-1];actual="up" if b.close>reference else "down" if b.close<reference else "flat"
    return {"status":"evaluated","date":b.day.isoformat(),"actual_close":b.close,"direction_correct":actual==direction,
            "interval_covered":lower<=b.close<=upper,"return":b.close/reference-1,"error_to_midpoint":b.close-(lower+upper)/2,
            "created_at":created_at,"as_of":as_of,"classification":"historical_research" if datetime.fromisoformat(created_at)>=datetime.combine(future[0].day,datetime.min.time(),ZoneInfo("Asia/Shanghai")) else "recorded_prediction"}

def persist_outcome(db,ident,series):
    result=evaluate(db,ident,series)
    if result["status"]!="evaluated": return result
    with db:
        row=db.execute("INSERT INTO outcome(prediction_id,evaluated_at,result) VALUES(?,?,?)",
            (ident,datetime.now(timezone.utc).isoformat(),json.dumps(result,allow_nan=False,ensure_ascii=False)))
    return {**result,"outcome_id":row.lastrowid}

def list_predictions(db):
    return [{"id":r[0],"symbol":r[1],"as_of":r[2],"horizon":r[3],"model":r[4],"created_at":r[5]} for r in db.execute(
        "SELECT id,ticker,as_of,horizon,model,created_at FROM prediction ORDER BY id DESC")]

def statistics(db):
    rows=db.execute("SELECT o.result FROM outcome o JOIN (SELECT prediction_id,max(id) AS last_id FROM outcome GROUP BY prediction_id) x ON x.last_id=o.id").fetchall()
    groups={}
    for row in rows:
        r=json.loads(row[0]);groups.setdefault(r["classification"],[]).append(r)
    return {k:{"count":len(v),"direction_accuracy":sum(r["direction_correct"] for r in v)/len(v),
               "interval_coverage":sum(r["interval_covered"] for r in v)/len(v),
               "mae_to_midpoint":sum(abs(r["error_to_midpoint"]) for r in v)/len(v)} for k,v in groups.items()}

def review_outcomes(db, limit=100):
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError("预测复盘数量须为1—500")
    records = db.execute("""
        SELECT p.id,p.ticker,p.model,p.horizon,p.basis,p.reference,p.lower,p.upper,p.direction,o.id,o.result
        FROM prediction AS p JOIN outcome AS o ON o.id=(
            SELECT max(id) FROM outcome WHERE prediction_id=p.id
        ) ORDER BY o.id DESC LIMIT ?
    """, (limit,)).fetchall()
    groups, rows = {}, []
    for ident,ticker,model,horizon,basis,ref,lo,hi,direction,outcome_id,body in records:
        outcome = json.loads(body)
        close = outcome["actual_close"]
        actual = "up" if close > ref else "down" if close < ref else "flat"
        interval = "below" if close < lo else "above" if close > hi else "inside"
        error, baseline = abs(close - (lo + hi) / 2), abs(close - ref)
        key = (model, horizon, basis, outcome["classification"])
        group = groups.setdefault(key, {"count":0,"direction_misses":0,"below_interval":0,"above_interval":0,
                                        "absolute_error":0.0,"baseline_absolute_error":0.0})
        group["count"] += 1
        group["direction_misses"] += actual != direction
        group["below_interval"] += interval == "below"
        group["above_interval"] += interval == "above"
        group["absolute_error"] += error
        group["baseline_absolute_error"] += baseline
        rows.append({"prediction_id":ident,"outcome_id":outcome_id,"ticker":ticker,"model":model,"horizon":horizon,
                     "basis":basis,"classification":outcome["classification"],"date":outcome["date"],
                     "predicted_direction":direction,"actual_direction":actual,"interval":interval,
                     "actual_close":close,"absolute_error":error,"flat_baseline_error":baseline})
    summary = [{"model":key[0],"horizon":key[1],"basis":key[2],"classification":key[3],**values,
                "mae":values["absolute_error"]/values["count"],
                "baseline_mae":values["baseline_absolute_error"]/values["count"]}
               for key,values in sorted(groups.items())]
    return {"rows":rows,"summary":summary,"scope":"最近已核验预测，历史回填与当时记录分开统计"}
