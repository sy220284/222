"""Manual, resumable daily A-share archive. No public publication or scheduling."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path
from math import isfinite
from alphastock.baostock_session import BaoStockSession
from alphastock.data import _baostock_bar
from alphastock.domain import Bar
from alphastock.p1data import _stock_code, bse_listing, canonical_bse, daily_package
from alphastock.providers import _completed

SCHEMA = "ashare-daily-v1"
FIELDS = "date,code,open,high,low,close,preclose,volume,amount,tradestatus,turn,pctChg,isST"
INDEX_FIELDS = "date,code,open,high,low,close,volume,amount"
FACTOR_FIELDS = ("dividOperateDate", "foreAdjustFactor", "backAdjustFactor", "adjustFactor")
DAILY_COLUMNS = ("symbol", "trade_date", "open", "high", "low", "close", "volume", "amount",
                 "previous_close", "suspended", "turnover_pct", "pct_change", "is_st", "source", "source_symbol", "asset_type")
FACTOR_COLUMNS = ("symbol", "effective_date", "forward_factor", "backward_factor", "adjust_factor", "source")
START = date(1990, 12, 19)

def num(value):
    if value in (None, ""):
        return None
    result = float(value)
    if not isfinite(result):
        raise ValueError("Non-finite market field")
    return result

def require_dates(rows, key, lo, hi):
    dates = [date.fromisoformat(r[key]) for r in rows]
    if dates != sorted(set(dates)) or any(not lo <= d <= hi for d in dates):
        raise ValueError("Duplicate, unordered, or out-of-range dates")
    return dates

def ticker(code):
    market, digits = code.split(".")
    if market not in ("sh", "sz") or not re.fullmatch(r"\d{6}", digits):
        raise ValueError("Unexpected BaoStock code " + code)
    return digits + "." + market.upper()

def universe(session, cutoff):
    raw = session.rows("query_stock_basic")
    items = []
    for row in raw:
        if row["type"] not in ("1", "2"):
            continue
        if not row["code"].startswith(("sh.", "sz.")):
            continue
        symbol = ticker(row["code"])
        asset = "stock" if row["type"] == "1" else "index"
        if asset == "stock" and not _stock_code(symbol):
            continue
        if not row["ipoDate"]:
            if asset == "index":
                continue
            raise ValueError("Missing IPO date: " + symbol)
        listed = date.fromisoformat(row["ipoDate"])
        delisted = date.fromisoformat(row["outDate"]) if row["outDate"] else None
        if delisted and delisted < listed:
            raise ValueError("Invalid lifecycle: " + symbol)
        if listed > cutoff or (delisted and delisted < START):
            continue
        items.append({"symbol":symbol,"provider_code":row["code"],"asset_type":asset,
                      "name":row["code_name"],"list_date":str(listed),
                      "delist_date":str(delisted) if delisted else None,"provider_status":row["status"]})
    items.sort(key=lambda r:r["symbol"])
    if len({r["symbol"] for r in items}) != len(items):
        raise ValueError("Duplicate securities")
    if sum(r["asset_type"]=="stock" for r in items) < 4000:
        raise ValueError("BaoStock universe unexpectedly small")
    return items

def trading_calendar(session, cutoff):
    rows = session.rows("query_trade_dates", start_date=str(START), end_date=str(cutoff))
    dates = require_dates(rows, "calendar_date", START, cutoff)
    if len(dates) != (cutoff-START).days+1 or any(r["is_trading_day"] not in ("0","1") for r in rows):
        raise ValueError("Incomplete calendar")
    return [d for r,d in zip(rows,dates,strict=True) if r["is_trading_day"]=="1"]

def collect_symbol(session, item, cutoff, sessions):
    lo = max(START,date.fromisoformat(item["list_date"]))
    hi = min(cutoff,date.fromisoformat(item["delist_date"]) if item["delist_date"] else cutoff)
    code,symbol,asset = item["provider_code"],item["symbol"],item["asset_type"]
    expected = {d for d in sessions if lo<=d<=hi}
    raw = session.rows("query_history_k_data_plus", code, FIELDS if asset=="stock" else INDEX_FIELDS,
                       start_date=str(lo),end_date=str(hi),frequency="d",adjustflag="3")
    dates = require_dates(raw,"date",lo,hi)
    if any(r["code"]!=code for r in raw) or not set(dates)<=expected:
        raise ValueError("Unexpected security or session")
    rows=[]
    for r,d in zip(raw,dates,strict=True):
        if asset=="stock":
            bar,gap = _baostock_bar(r,symbol)
            suspended = r["tradestatus"]=="0"
        else:
            bar = Bar(d,*(num(r[k]) for k in ("open","high","low","close","volume")),amount=num(r["amount"]))
            suspended=False
        rows.append(dict(symbol=symbol,trade_date=str(d),open=bar.open if bar else None,high=bar.high if bar else None,
            low=bar.low if bar else None,close=bar.close if bar else None,volume=bar.volume if bar else num(r.get("volume")),
            amount=bar.amount if bar else num(r.get("amount")),previous_close=num(r.get("preclose")),suspended=suspended,
            turnover_pct=num(r.get("turn")),pct_change=num(r.get("pctChg")),is_st=num(r.get("isST")),
            source="BaoStock:daily:raw",source_symbol=code,asset_type=asset))
    factors=[]
    if asset=="stock":
        records=session.rows("query_adjust_factor",code,start_date=str(lo),end_date=str(hi))
        require_dates(records,"dividOperateDate",lo,hi)
        for f in records:
            if f.get("code")!=code:
                raise ValueError("Unexpected adjustment security")
            values=[num(f[k]) for k in FACTOR_FIELDS[1:]]
            if any(v is None or v<=0 for v in values):
                raise ValueError("Invalid adjustment factor")
            factors.append(dict(zip(FACTOR_COLUMNS,(symbol,f[FACTOR_FIELDS[0]],*values,"BaoStock:query_adjust_factor"),strict=True)))
    missing=sorted(expected-set(dates))
    return rows,factors,{"symbol":symbol,"expected_sessions":len(expected),"observed_sessions":len(dates),
        "unknown_sessions":[str(d) for d in missing],"factor_rows":len(factors),
        "factor_status":"provider_returned" if factors else "empty_or_not_applicable",
        "status":"calendar_complete" if expected and not missing else "partial_or_unknown"}

def dump(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")),encoding="utf-8")

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def parquet(path, rows, columns):
    import duckdb
    types={col:("DATE" if col in ("trade_date","effective_date") else
        "BOOLEAN" if col=="suspended" else
        "VARCHAR" if col in ("symbol","source","source_symbol","asset_type") else "DOUBLE") for col in columns}
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        src=Path(tmp)/"rows.jsonl"
        with duckdb.connect(":memory:",config={"threads":1}) as db:
            db.execute("CREATE TABLE records ("+",".join('"'+col+'" '+kind for col,kind in types.items())+")")
            if rows:
                with src.open("w",encoding="utf-8") as stream:
                    for row in rows:
                        stream.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n")
                schema="{"+",".join("'"+col+"':'"+kind+"'" for col,kind in types.items())+"}"
                db.execute("INSERT INTO records SELECT * FROM read_json(?, format='newline_delimited', columns="+schema+")",[str(src)])
            datecol="trade_date" if "trade_date" in columns else "effective_date"
            db.sql("SELECT * FROM records ORDER BY symbol,"+datecol).write_parquet(str(path),compression="zstd")
            n=db.execute("SELECT count(*) FROM read_parquet(?)",[str(path)]).fetchone()[0]
            if n!=len(rows):
                raise ValueError("Parquet row count mismatch")

def archive(root, name, meta, rows=None, factors=None):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder=Path(tmp)
        if rows is not None:
            parquet(folder/"daily.parquet",rows,DAILY_COLUMNS)
        if factors is not None:
            parquet(folder/"factors.parquet",factors,FACTOR_COLUMNS)
        meta={**meta,"schema":SCHEMA,"files":{p.name:digest(p) for p in folder.iterdir()}}
        dump(folder/"manifest.json",meta)
        pending=folder/"archive.zip"
        with zipfile.ZipFile(pending,"w",compression=zipfile.ZIP_STORED) as z:
            for p in sorted(folder.iterdir()):
                if p!=pending:
                    z.write(p,p.name)
        target=root/(name+"-"+digest(pending)[:16]+".zip")
        os.replace(pending,target)
    return target

def inspect(path):
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError("Damaged archive")
        meta=json.loads(z.read("manifest.json"))
        if meta["schema"]!=SCHEMA or set(z.namelist())!={"manifest.json",*meta["files"]}:
            raise ValueError("Archive schema mismatch")
        for name,sha in meta["files"].items():
            if hashlib.sha256(z.read(name)).hexdigest()!=sha:
                raise ValueError("Archive checksum mismatch")
    if not path.name.endswith("-"+digest(path)[:16]+".zip"):
        raise ValueError("Archive filename digest mismatch")
    return meta

class Storage:
    """Local checkpoint or authenticated, access-restricted draft Release."""
    def __init__(self,root,repo=None,tag=None):
        self.root=root
        self.repo=repo
        self.tag=tag
        self.release=None
        self.assets={}
        if repo:
            existing=self.api("repos/"+repo+"/releases?per_page=100",paginate=True)
            matches=[r for page in existing for r in page if r["tag_name"]==tag]
            if len(matches)>1:
                raise ValueError("Ambiguous release")
            if matches:
                self.release=matches[0]
            else:
                self.release=self.api("repos/"+repo+"/releases","POST",tag_name=tag,
                    name="A股历史行情研究数据（未公开草稿）",draft="true",
                    target_commitish=os.environ["GITHUB_SHA"],
                    body="仅供有仓库写入权限的研究人员使用。数据授权、覆盖率与历史完整性尚须独立验收，保持草稿。")
            self.assert_draft()
            self.refresh()
    def api(self,endpoint,method=None,paginate=False,**fields):
        cmd=["gh","api",endpoint]
        if method: cmd+=["-X",method]
        if paginate: cmd+=["--paginate","--slurp"]
        for k,v in fields.items(): cmd+=["-F" if k=="draft" else "-f",k+"="+v]
        return json.loads(subprocess.check_output(cmd))
    def assert_draft(self):
        self.release=self.api("repos/"+self.repo+"/releases/"+str(self.release["id"]))
        if self.release["draft"] is not True:
            raise RuntimeError("Refusing public data upload")
    def refresh(self):
        pages=self.api("repos/"+self.repo+"/releases/"+str(self.release["id"])+"/assets?per_page=100",paginate=True)
        self.assets={a["name"]:a for page in pages for a in page if a["state"]=="uploaded"}
    def restore(self,prefix):
        candidates=list(self.root.glob(prefix+"-*.zip"))
        if self.repo:
            self.assert_draft()
            for name,a in sorted(self.assets.items()):
                if not name.startswith(prefix+"-") or not name.endswith(".zip"):
                    continue
                p=self.root/name
                if not p.exists():
                    with tempfile.NamedTemporaryFile(dir=self.root,delete=False) as f:
                        tmp=Path(f.name)
                        try:
                            subprocess.run(["gh","api","repos/"+self.repo+"/releases/assets/"+str(a["id"]),
                                            "-H","Accept: application/octet-stream"],stdout=f,check=True)
                            f.flush()
                            os.replace(tmp,p)
                        finally:
                            tmp.unlink(missing_ok=True)
                candidates.append(p)
        return [(p,inspect(p)) for p in sorted(set(candidates))]
    def save(self,p):
        inspect(p)
        if self.repo:
            self.assert_draft()
            if p.name not in self.assets:
                subprocess.run(["gh","release","upload",self.tag,str(p),"--repo",self.repo],check=True)
                self.refresh()
            a=self.assets.get(p.name)
            if a is None or a["size"]!=p.stat().st_size or (a.get("digest") and a["digest"]!="sha256:"+digest(p)):
                raise ValueError("Remote asset verification failed")
        print("Saved",p.name,flush=True)

def completed(storage,prefix,identity):
    for path,meta in storage.restore(prefix):
        if meta.get("identity")==identity and not meta.get("errors"):
            return path,meta
    return None

def batch_symbols(storage,items,cutoff,sessions,session):
    summaries=[]
    for offset in range(0,len(items),50):
        group=items[offset:offset+50]
        prefix="shsz-%04d"%(offset//50)
        identity={"cutoff":str(cutoff),"items":group}
        found=completed(storage,prefix,identity)
        if found:
            path,meta=found
        else:
            rows=[];factors=[];reports=[];errors=[]
            for item in group:
                try:
                    r,f,report=collect_symbol(session,item,cutoff,sessions)
                    rows.extend(r);factors.extend(f);reports.append(report)
                except Exception as e:
                    errors.append({"symbol":item["symbol"],"error":str(e)[:500]})
                time.sleep(.15)
            meta={"identity":identity,"reports":reports,"errors":errors,"daily_rows":len(rows),"factor_rows":len(factors)}
            path=archive(storage.root,prefix,meta,rows,factors)
            storage.save(path)
        summaries.append({"asset":path.name,"sha256":digest(path),"daily_rows":meta["daily_rows"],
                          "factor_rows":meta["factor_rows"],"errors":len(meta["errors"]),
                          "partial":sum(r["status"]!="calendar_complete" for r in meta["reports"])})
    return summaries

def batch_bse(storage,cutoff,sessions):
    months={}
    for d in sessions:
        if d>=date(2021,11,15):
            months.setdefault(d.strftime("%Y%m"),[]).append(d)
    summaries=[]
    for month,days in months.items():
        prefix="bj-"+month
        identity={"cutoff":str(cutoff),"sessions":[str(d) for d in days]}
        found=completed(storage,prefix,identity)
        if found:
            path,meta=found
        else:
            rows=[];errors=[];reports=[]
            for d in days:
                try:
                    source=daily_package(d)
                    seen=set()
                    count=0
                    for r in source["rows"]:
                        if not r["symbol"].endswith(".BJ"):continue
                        symbol=canonical_bse(r["symbol"])
                        if symbol in seen:raise ValueError("Duplicate BSE identity")
                        seen.add(symbol)
                        if r["status"]!="priced":
                            continue
                        rows.append(dict(symbol=symbol,trade_date=str(d),open=r["open"],high=r["high"],low=r["low"],
                            close=r["close"],volume=r["volume_shares"],amount=r["amount_cny"],previous_close=r["previous_close"],
                            suspended=None,turnover_pct=None,pct_change=None,is_st=None,source="TDX:daily_package:raw",
                            source_symbol=r["symbol"],asset_type="stock"))
                        count+=1
                    if not count:raise ValueError("No BSE priced rows")
                    reports.append({"date":str(d),"priced":count,"historical_roster_coverage":None})
                except Exception as e:
                    rows=[r for r in rows if r["trade_date"]!=str(d)]
                    errors.append({"date":str(d),"error":str(e)[:500]})
                time.sleep(.15)
            meta={"identity":identity,"reports":reports,"errors":errors,"daily_rows":len(rows),"factor_rows":0,
                  "coverage":"unknown: independent historical BSE roster absent","factors":"not covered"}
            path=archive(storage.root,prefix,meta,rows,[])
            storage.save(path)
        summaries.append({"asset":path.name,"sha256":digest(path),"daily_rows":meta["daily_rows"],
                          "factor_rows":0,"errors":len(meta["errors"]),"partial":len(meta["reports"])})
    return summaries

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--cutoff",required=True,type=date.fromisoformat)
    p.add_argument("--root",required=True,type=Path)
    p.add_argument("--draft-repo")
    p.add_argument("--tag")
    args=p.parse_args()
    _completed(args.cutoff)
    if args.cutoff<START or bool(args.draft_repo)!=bool(args.tag):
        p.error("Invalid range or draft repository/tag")
    args.root.mkdir(parents=True,exist_ok=True)
    storage=Storage(args.root,args.draft_repo,args.tag)
    identity={"cutoff":str(args.cutoff),"start":str(START)}
    with BaoStockSession(log=print) as session:
        found=completed(storage,"universe",identity)
        if found:
            path,meta=found
            items=meta["securities"]
            sessions=[date.fromisoformat(d) for d in meta["sessions"]]
        else:
            items=universe(session,args.cutoff)
            sessions=trading_calendar(session,args.cutoff)
            meta={"identity":identity,"securities":items,"sessions":[str(d) for d in sessions],
                  "errors":[],"source":"BaoStock:query_stock_basic/query_trade_dates"}
            path=archive(storage.root,"universe",meta)
            storage.save(path)
        base={"asset":path.name,"sha256":digest(path),"securities":len(items),"sessions":len(sessions)}
        shsz=batch_symbols(storage,items,args.cutoff,sessions,session)
    bse_errors=[]
    try:
        roster=bse_listing()
    except Exception as e:
        roster=None;bse_errors.append(str(e)[:500])
    path=archive(storage.root,"bj-roster",{"identity":identity,"current_roster":roster,"errors":bse_errors})
    storage.save(path)
    bj=batch_bse(storage,args.cutoff,sessions)
    meta={"identity":identity,"universe":base,"shsz":shsz,"bj":bj,"bj_roster":path.name,
          "daily_rows":sum(x["daily_rows"] for x in shsz+bj),"factor_rows":sum(x["factor_rows"] for x in shsz),
          "errors":bse_errors,"provider_error_count":sum(x["errors"] for x in shsz+bj)+len(bse_errors),
          "full_market_complete":False,"remaining":["独立历史北交所名录及复权因子","历史成分股及公司行动明细",
          "长期分钟行情","独立全市场跨源覆盖验收","数据授权及分发准入"]}
    path=archive(storage.root,"catalog",meta)
    storage.save(path)
    print(json.dumps({k:meta[k] for k in ("daily_rows","factor_rows","provider_error_count","full_market_complete")},ensure_ascii=False))
    if meta["provider_error_count"] or any(x["partial"] for x in shsz):
        raise SystemExit(1)
if __name__=="__main__":
    main()
