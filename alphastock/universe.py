"""Dated index membership; never silently backfill today's constituents."""
from datetime import date
from .domain import symbol
from .providers import _completed

BAOSTOCK_INDEXES={"000300.SH":("query_hs300_stocks",300),"000016.SH":("query_sz50_stocks",50),"000905.SH":("query_zz500_stocks",500)}

def validate_snapshot(snapshot):
    d=date.fromisoformat(snapshot["as_of"]);effective=date.fromisoformat(snapshot["effective_date"])
    if effective>d or not snapshot.get("source"):raise ValueError("成分股生效日期或来源无效")
    names=[symbol(t) for t in snapshot["members"]]
    if type(snapshot["expected_count"]) is not int or not 1<=snapshot["expected_count"]<=5000 or len(names)!=snapshot["expected_count"] or len(set(names))!=len(names):
        raise ValueError("成分股数量不完整或重复")
    return frozenset(names)

def baostock_members(index,as_of,bs=None):
    _completed(as_of);index=symbol(index)
    if index not in BAOSTOCK_INDEXES:raise ValueError("仅支持BaoStock沪深300、上证50、中证500历史成分")
    if bs is None:
        import baostock as bs
    method,count=BAOSTOCK_INDEXES[index];login=bs.login()
    if login.error_code!="0":raise RuntimeError(login.error_msg)
    try:
        rs=getattr(bs,method)(date=as_of.isoformat())
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        members=[];updates=set()
        while rs.next():
            r=dict(zip(rs.fields,rs.get_row_data(),strict=True))
            code=r["code"];ex,num=code.split(".")
            if ex not in ("sh","sz"):raise ValueError("成分证券交易所无效")
            members.append(symbol(num+"."+ex.upper()));updates.add(date.fromisoformat(r["updateDate"]))
        if rs.error_code!="0":raise RuntimeError(rs.error_msg)
        if len(updates)!=1:raise ValueError("成分表生效日期不唯一")
        snapshot={"index":index,"as_of":as_of.isoformat(),"effective_date":str(next(iter(updates))),
                  "members":sorted(members),"expected_count":count,"source":"BaoStock:"+method,
                  "warning":"供应商历史成分表；仅用于明确查询日期，不能向其他日期自动填充"}
        validate_snapshot(snapshot);return snapshot
    finally:bs.logout()

def cne_members(client,index,as_of,expected_count):
    index=symbol(index);offset=0;total=None;members=[];sources=set()
    while True:
        p=client.call("query_dataset",{"dataset":"index_constituents","start":str(as_of),"end":str(as_of),
                    "limit":2000,"offset":offset,"include_provenance":True})
        if p.get("dataset")!="index_constituents" or p.get("offset")!=offset or p.get("returned")!=len(p["rows"]):
            raise ValueError("历史成分股分页契约不一致")
        if total is None:total=p["total"]
        if total!=p["total"]:raise ValueError("查询期间数据发生变化")
        for row in p["rows"]:
            r=dict(zip(p["columns"],row,strict=True))
            if r.get("index_symbol")!=index:continue
            if r.get("as_of_date")!=str(as_of) or not r.get("source"):raise ValueError("成分股快照日期或来源无效")
            members.append(symbol(r["symbol"]));sources.add(r["source"])
        offset+=p["returned"]
        if not p["truncated"]:break
        if not p["returned"]:raise ValueError("成分股分页无进展")
    if offset!=total:raise ValueError("成分股数据被截断")
    result={"index":index,"as_of":str(as_of),"effective_date":str(as_of),"members":sorted(members),
            "expected_count":expected_count,"source":"CNEquity:index_constituents:"+",".join(sorted(sources)),
            "warning":"仅验证指定日期成分快照行数、证券及来源；不将后续快照回填至此前日期"}
    validate_snapshot(result);return result

def membership_map(snapshots):
    out={};index=None
    for row in snapshots:
        if index is None:index=row["index"]
        if row["index"]!=index:raise ValueError("不能混用不同指数历史成分")
        d=date.fromisoformat(row["as_of"])
        if d in out:raise ValueError("成分日期重复")
        out[d]=validate_snapshot(row)
    if not out:raise ValueError("没有历史成分快照")
    return out
