"""Resumable explicit historical research snapshot. Local-only immutable evidence.

An interrupted run keeps completed requests. Resuming uses precisely the frozen
query manifest, never treats a failed/incomplete response as completed.
"""
from contextlib import closing
from datetime import date,datetime,timezone
from pathlib import Path
import hashlib
from . import evidence
from .domain import symbol
from .data import baostock_series
from .universe import baostock_members,validate_snapshot
from .workspace import restore
from .baostock_session import BaoStockSession

class HistoricalBatch:
    def __init__(self,root,manifest,session=None,log=print,offline=False):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/"historical.sqlite3"
        self.manifest=evidence.canonical(manifest);self.log=log
        self.offline=offline
        if offline and not self.path.is_file():raise ValueError("没有已冻结的本地历史研究快照")
        self.session=session if offline else session or BaoStockSession(log=log);self.owned=session is None and not offline
        with closing(evidence.connect(self.path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS batch_manifest(id INTEGER PRIMARY KEY CHECK(id=1),body TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS batch_items(key TEXT PRIMARY KEY,query TEXT NOT NULL,digest TEXT NOT NULL REFERENCES evidence(digest),fetched_at TEXT NOT NULL)")
            with db:
                db.execute("INSERT INTO batch_manifest VALUES(1,?) ON CONFLICT(id) DO NOTHING",(self.manifest,))
                if db.execute("SELECT body FROM batch_manifest WHERE id=1").fetchone()[0]!=self.manifest:
                    raise ValueError("断点目录属于其他历史研究清单，使用新目录")
    def __enter__(self):return self
    def __exit__(self,*args):
        if self.owned:self.session.close()
    def _get(self,query,loader,validate):
        body=evidence.canonical(query);key=hashlib.sha256(body.encode()).hexdigest()
        with closing(evidence.connect(self.path)) as db:
            old=db.execute("SELECT query,digest FROM batch_items WHERE key=?",(key,)).fetchone()
            if old:
                if old[0]!=body:raise ValueError("历史采集查询摘要冲突")
                item=evidence.load(db,old[1])
                if item["kind"]!="batch_response":raise ValueError("断点证据类型不一致")
                validate(item["value"]);return item["value"]
            if self.offline:raise ValueError("冻结研究快照缺少请求："+body)
            value=loader();validate(value)
            ident=evidence.store(db,"batch_response",value)
            with db:
                db.execute("INSERT INTO batch_items VALUES(?,?,?,?)",(key,body,ident,datetime.now(timezone.utc).isoformat()))
            return value
    def calendar(self,start,end):
        q={"kind":"calendar","start":str(start),"end":str(end)}
        def load():
            rows=self.session.rows("query_trade_dates",start_date=str(start),end_date=str(end))
            if any(r["is_trading_day"] not in ("0","1") for r in rows):raise ValueError("未知交易日状态")
            dates=[date.fromisoformat(r["calendar_date"]) for r in rows]
            if not dates or dates!=sorted(set(dates)) or dates[0]!=start or dates[-1]!=end:
                raise ValueError("BaoStock日历未完整覆盖自然日请求")
            from datetime import timedelta
            if len(dates)!=(end-start).days+1:raise ValueError("BaoStock日历缺失自然日")
            return {"source":"BaoStock:query_trade_dates","sessions":[r["calendar_date"] for r in rows if r["is_trading_day"]=="1"]}
        def validate(v):
            days=[date.fromisoformat(d) for d in v["sessions"]]
            if v["source"]!="BaoStock:query_trade_dates" or not days or days!=sorted(set(days)) or any(not start<=d<=end for d in days):
                raise ValueError("交易日历断点无效")
        return self._get(q,load,validate)
    def members(self,index,day):
        index=symbol(index)
        q={"kind":"members","index":index,"day":str(day)}
        def validate(v):
            validate_snapshot(v)
            if v["index"]!=index or v["as_of"]!=str(day) or not v["source"].startswith("BaoStock:"):
                raise ValueError("成份断点身份不一致")
        return self._get(q,lambda:baostock_members(index,day,session=self.session),validate)
    def series(self,ticker,basis,start,end):
        ticker=symbol(ticker);q={"kind":"series","ticker":ticker,"basis":basis,"start":str(start),"end":str(end)}
        def validate(v):
            s=restore(v)
            if (s.ticker,s.basis,s.as_of)!=(ticker,basis,end) or s.source!="BaoStock:daily" or s.bars[0].day<start:
                raise ValueError("行情断点身份、日期或来源不一致")
        return restore(self._get(q,lambda:evidence.series_payload(baostock_series(ticker,basis,start,end,session=self.session)),validate))
    def roster(self,day):
        from .p1data import baostock_roster
        def validate(v):
            if v["as_of"]!=str(day) or v["source"]!="BaoStock:query_all_stock" or not v["rows"]:
                raise ValueError("历史名录断点身份错误")
            names=[symbol(r["symbol"]) for r in v["rows"]]
            if len(set(names))!=len(names) or any(t.endswith(".BJ") for t in names) or any(type(r["trading"]) is not bool for r in v["rows"]):
                raise ValueError("历史名录断点重复或状态错误")
        return self._get({"kind":"roster","day":str(day)},lambda:baostock_roster(day,session=self.session),validate)
    def package(self,day):
        from .p1data import daily_package
        def validate(v):
            if v["as_of"]!=str(day) or v["basis"]!="raw" or v["source"]!="TDX daily package via a-stock-data" or not v["rows"]:
                raise ValueError("盘后包断点身份错误")
            names=[symbol(r["symbol"]) for r in v["rows"]]
            if len(set(names))!=len(names) or any(r["day"]!=str(day) or r["status"] not in ("priced","missing_ohlc") for r in v["rows"]):
                raise ValueError("盘后包断点重复或日期错误")
        return self._get({"kind":"daily_package","day":str(day)},lambda:daily_package(day),validate)
    def lifecycle(self,ticker):
        from .p1data import security_basic
        ticker=symbol(ticker)
        def validate(v):
            if v["symbol"]!=ticker or v["source"]!="BaoStock:query_stock_basic":
                raise ValueError("证券生命周期断点身份错误")
            ipo=date.fromisoformat(v["list_date"])
            if v["delist_date"] and date.fromisoformat(v["delist_date"])<ipo:
                raise ValueError("上市退市时间冲突")
        return self._get({"kind":"lifecycle","ticker":ticker},lambda:security_basic(ticker,session=self.session),validate)
    def count(self):
        with closing(evidence.connect(self.path)) as db:
            return db.execute("SELECT COUNT(*) FROM batch_items").fetchone()[0]
