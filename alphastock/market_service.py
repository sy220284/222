"""Market sentiment, live observations and archived provider data."""
from datetime import date,timedelta
from contextlib import closing
import os,sys
from . import evidence,providers,marketdata,data_cache
from .data import CNEquity

ACTIONS=frozenset(["quotes","sectors","concepts","breadth","members","market-session","market-window","theme-session","market-cycle","chip-model","flows","chip","dragon-tiger","announcements","news","fundamentals"])

def execute(workspace,name,args):
    if name not in ACTIONS:raise ValueError("未知领域操作")
    a=dict(args);basis=a.pop("basis","hfq")
    if name in ("quotes","sectors","concepts","breadth"):
        return {"quotes":providers.quotes,"sectors":providers.sector_snapshot,"concepts":marketdata.concepts,"breadth":marketdata.breadth}[name]()
    if name=="members":return marketdata.members(a["board"],a.get("kind","industry"))
    if name in ("market-session","market-window","theme-session"):
        from .p4market import session as em_session,cycle,theme_reasons,theme_tree
        from .p4_ths import session as ths_session,reasons_from_session
        source=a.get("source","ths-shsz")
        if source not in ("ths-shsz","eastmoney-all"):raise ValueError("情绪数据来源无效")
        session=ths_session if source=="ths-shsz" else em_session
        from .p1data import daily_package
        d=date.fromisoformat(a["as_of"])
        with closing(evidence.connect(workspace.path)) as db:
            def package(day):
                return data_cache.fetch(db,{"provider":"tdx-package","day":str(day)},lambda:daily_package(day),refresh=a.get("refresh",False))["value"]
            def run(day):
                return data_cache.fetch(db,{"provider":"p4-market-session-v2","source":source,"day":str(day)},lambda:session(day,package_loader=package),refresh=a.get("refresh",False))["value"]
            if name=="market-session":return run(d)
            if name=="theme-session":
                s=run(d)
                return theme_tree(s,reasons_from_session(s),reasons_from_session(s,True)) if source=="ths-shsz" else theme_tree(s,theme_reasons(d),theme_reasons(date.fromisoformat(s["previous_date"])))
            n=a.get("days",10)
            if type(n) is not int or not 5<=n<=60:raise ValueError("情绪窗口须为5—60个交易日")
            days=providers.calendar(d-timedelta(days=n*3+30),d)
            if len(days)<n or days[-1]!=d:raise ValueError("交易日窗口不完整")
            rows=[run(day) for day in days[-n:]]
            return {**cycle(rows),"sessions":rows}
    if name=="market-cycle":return marketdata.cycle(a["sessions"])
    if name=="chip-model":
        from .chip_model import baostock_chip
        return baostock_chip(a["ticker"],date.fromisoformat(a["start"]),date.fromisoformat(a["as_of"]),a.get("bins",50),a.get("include_history",False))
    if name in ("flows","chip","dragon-tiger","announcements","news","fundamentals"):
        t=a["ticker"];d=date.fromisoformat(a["as_of"])
        if name=="flows":
            source=a.get("source","eastmoney")
            if source=="sina":
                from .financials import sina_flow
                return sina_flow(t,date.fromisoformat(a["start"]),d)
            if source!="eastmoney":raise ValueError("资金流来源须为eastmoney或sina")
        if name=="fundamentals":
            if not workspace.config["cne_url"]:raise ValueError("启动时尚未配置 CNEquity")
            return CNEquity(workspace.config["cne_url"],os.environ.get("CNE_TOKEN")).fundamentals(t,d)
        return {"flows":providers.flows,"chip":marketdata.chip_history,"dragon-tiger":marketdata.dragon_tiger,"announcements":marketdata.announcements,"news":marketdata.news}[name](t,date.fromisoformat(a["start"]),d)
    raise RuntimeError("领域操作缺少实现")
