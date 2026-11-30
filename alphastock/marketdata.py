"""A-share event, chip, industry and sentiment evidence via documented providers.
All historical queries filter by date. Current classifications are not PIT.
"""
from datetime import date,datetime,timedelta,timezone
from statistics import mean,median
from .providers import _ak,_code,_date,_nullable,_records,_completed,calendar,quotes
from .domain import symbol
from .market import Pool,sentiment

def _envelope(ticker,start,as_of,source,rows,warning=None):
    return {"symbol":ticker,"start":start.isoformat(),"as_of":as_of.isoformat(),"source":source,
            "status":"available" if rows else "empty_unverified","rows":rows,"warning":warning}

def chip_history(ticker,start,as_of,ak=None):
    _completed(as_of);ticker=symbol(ticker);ak=ak or _ak()
    df=ak.stock_cyq_em(symbol=ticker.split(".")[0],adjust="")
    fields={"获利比例":"profit_fraction","平均成本":"average_cost","90成本-低":"cost90_low","90成本-高":"cost90_high",
            "70成本-低":"cost70_low","70成本-高":"cost70_high","90集中度":"concentration90","70集中度":"concentration70"}
    rows=[]
    for r in _records(df,["日期",*fields]):
        day=_date(r["日期"])
        if start<=day<=as_of: rows.append({"day":day.isoformat(),**{v:_nullable(r[k]) for k,v in fields.items()}})
    rows.sort(key=lambda r:r["day"])
    return _envelope(ticker,start,as_of,"AKShare:Eastmoney chip estimator",rows,
                    "筹码为历史量价和换手率推算，非证券登记实际持仓；价格不复权")

def dragon_tiger(ticker,start,as_of,ak=None):
    _completed(as_of);ak=ak or _ak();ticker=symbol(ticker)
    df=ak.stock_lhb_detail_em(start_date=start.strftime("%Y%m%d"),end_date=as_of.strftime("%Y%m%d"))
    fields={"龙虎榜净买额":"net_cny","龙虎榜买入额":"buy_cny","龙虎榜卖出额":"sell_cny","龙虎榜成交额":"amount_cny"}
    rows=[]
    for r in _records(df,["代码","上榜日","上榜原因",*fields]):
        day=_date(r["上榜日"])
        if _code(r["代码"])==ticker and start<=day<=as_of:
            rows.append({"day":day.isoformat(),"reason":str(r["上榜原因"]),**{v:_nullable(r[k]) for k,v in fields.items()}})
    rows.sort(key=lambda r:r["day"])
    return _envelope(ticker,start,as_of,"AKShare:Eastmoney dragon tiger",rows,
                    "同一证券同日可能因不同上榜原因出现多条；不可直接相加")

def announcements(ticker,start,as_of,ak=None):
    _completed(as_of);ak=ak or _ak();ticker=symbol(ticker)
    df=ak.stock_zh_a_disclosure_report_cninfo(symbol=ticker.split(".")[0],market="沪深京",
        start_date=start.strftime("%Y%m%d"),end_date=as_of.strftime("%Y%m%d"))
    if df.empty:
        return _envelope(ticker,start,as_of,"AKShare:CNINFO",[],"上游空结果未证明无公告")
    rows=[]
    for r in _records(df,("代码","公告标题","公告时间","公告链接")):
        day=_date(r["公告时间"])
        if _code(r["代码"])==ticker and start<=day<=as_of:
            rows.append({"day":day.isoformat(),"published_at":str(r["公告时间"]),"title":str(r["公告标题"]),"url":str(r["公告链接"])})
    return _envelope(ticker,start,as_of,"AKShare:CNINFO",sorted(rows,key=lambda r:r["published_at"]),"公告标题与链接，未自动读取正文；日内严格PIT需核对公告发布时间")

def news(ticker,start,as_of,ak=None):
    _completed(as_of);ak=ak or _ak();ticker=symbol(ticker)
    df=ak.stock_news_em(symbol=ticker.split(".")[0])
    rows=[]
    for r in _records(df,("新闻标题","发布时间","新闻内容","新闻链接")):
        day=_date(r["发布时间"])
        if start<=day<=as_of: rows.append({"day":day.isoformat(),"published_at":str(r["发布时间"]),"title":str(r["新闻标题"]),
            "text":str(r["新闻内容"])[:2000],"url":str(r["新闻链接"]),"publisher":str(r.get("文章来源",""))})
    return _envelope(ticker,start,as_of,"AKShare:Eastmoney recent news",sorted(rows,key=lambda r:r["published_at"]),
                    "仅近期新闻，不保证历史完整性")

def concepts(ak=None):
    ak=ak or _ak()
    rows=[]
    for r in _records(ak.stock_board_concept_name_em(),("板块名称","板块代码","涨跌幅")):
        rows.append({"name":str(r["板块名称"]),"code":str(r["板块代码"]),"change_pct":_nullable(r["涨跌幅"]),
                     "rising":_nullable(r.get("上涨家数")),"falling":_nullable(r.get("下跌家数")),"leader":str(r.get("领涨股票",""))})
    rows.sort(key=lambda r:(r["change_pct"] is None,-(r["change_pct"] or 0)))
    return {"source":"AKShare:Eastmoney concept snapshot","observed_at":datetime.now(timezone.utc).isoformat(),
            "scope":"current_snapshot_only","rows":rows}

def members(board,kind="industry",ak=None):
    if kind not in ("industry","concept"): raise ValueError("板块类型无效")
    ak=ak or _ak()
    df=(ak.stock_board_industry_cons_em if kind=="industry" else ak.stock_board_concept_cons_em)(symbol=board)
    rows=[]
    for r in _records(df,("代码","名称")):
        rows.append({"symbol":_code(r["代码"]),"name":str(r["名称"]),"change_pct":_nullable(r.get("涨跌幅"))})
    return {"board":board,"kind":kind,"source":"AKShare:Eastmoney current constituents",
            "scope":"current_snapshot_only","observed_at":datetime.now(timezone.utc).isoformat(),"rows":rows}

def breadth(ak=None):
    q=quotes(ak);vals=[r["change_pct"] for r in q["rows"] if r["change_pct"] is not None]
    if not vals: raise ValueError("市场宽度没有有效报价")
    return {**{k:q[k] for k in ("source","observed_at","scope")},"total":len(q["rows"]),"valid":len(vals),
            "advance":sum(x>0 for x in vals),"decline":sum(x<0 for x in vals),"flat":sum(x==0 for x in vals),
            "median_change_pct":median(vals),"coverage":len(vals)/len(q["rows"]),
            "warning":"当前市场快照，不将缺失报价算作平盘"}

def _pool_raw(endpoint,day,request=None):
    if endpoint not in ("getTopicZTPool","getTopicZBPool","getTopicDTPool","getYesterdayZTPool"):
        raise ValueError("未授权的涨停池端点")
    if request is None:
        import requests
        request=requests.get
    want=day.strftime("%Y%m%d")
    response=request("https://push2ex.eastmoney.com/"+endpoint,params={"ut":"7eea3edcaed734bea9cbfc24409ed989",
      "dpt":"wz.ztzt","Pageindex":0,"pagesize":10000,"sort":"fbt:asc" if endpoint in ("getTopicZTPool","getTopicZBPool") else "fund:asc" if endpoint=="getTopicDTPool" else "zs:desc","date":want},
      headers={"Referer":"https://quote.eastmoney.com/","User-Agent":"Mozilla/5.0"},timeout=15)
    response.raise_for_status();body=response.json()
    if body.get("rc")!=0 or not isinstance(body.get("data"),dict):
        raise RuntimeError("涨停池业务失败："+str(body.get("rc")))
    data=body["data"];stamp=str(data.get("qdate",""))
    if len(stamp)!=8 or not stamp.isdigit() or stamp<want:
        raise ValueError("供应商行情日期不可核实")
    rows=data.get("pool")
    if not isinstance(rows,list): raise ValueError("供应商池结构无效")
    if len(rows)>=10000: raise ValueError("供应商池可能被截断")
    # If provider returns total count, verify it exactly. Otherwise label scope as vendor pool,
    # not a proof of exhaustive listed-universe coverage.
    total=data.get("tc")
    if total is not None and int(total)!=len(rows): raise ValueError("供应商池总数与返回行数不一致")
    return rows,{"endpoint":endpoint,"qdate":stamp,"count":len(rows),"declared_total":total}

def market_session(day,ak=None,request=None):
    _completed(day)
    sessions=calendar(day-timedelta(days=30),day,ak)
    if len(sessions)<2 or sessions[-1]!=day: raise ValueError("目标日不是已完成交易日")
    prev=sessions[-2];evidence=[]
    def get(name,d):
        rows,meta=_pool_raw(name,d,request);evidence.append({**meta,"requested":d.isoformat()});return rows
    def parse(zt,zb,d):
        boards={};groups={}
        for r in zt:
            c=_code(r["c"]);n=r["lbc"]
            if type(n) is not int or n<1 or c in boards: raise ValueError("连板池字段不合法")
            boards[c]=n;groups[c]=str(r.get("hybk","未知"))
        broken=frozenset(_code(r["c"]) for r in zb)
        return Pool(d,boards,broken,True,"Eastmoney vendor pools"),groups
    yesterday,_=parse(get("getTopicZTPool",prev),get("getTopicZBPool",prev),prev)
    today,groups=parse(get("getTopicZTPool",day),get("getTopicZBPool",day),day)
    settled=get("getYesterdayZTPool",day);returns={}
    for r in settled:
        c=_code(r["c"])
        if c in returns: raise ValueError("昨日涨停记录重复")
        if c in yesterday.boards and r.get("ylbc")!=yesterday.boards[c]:
            raise ValueError("昨日涨停池与定稿连板数不一致")
        if r.get("zdp") is not None: returns[c]=float(r["zdp"])/100
    if set(returns)-set(yesterday.boards): raise ValueError("定稿记录日期或股票池不一致")
    result=sentiment(yesterday,today,returns)
    down=get("getTopicDTPool",day)
    themes={}
    for code,n in today.boards.items():
        name=groups[code];themes[name]=themes.get(name,0)+n*n
    total=sum(themes.values())
    result.update({"limit_down_count":len({_code(r["c"]) for r in down}),
                   "industry_focus":sorted([{"industry":k,"weight":v/total} for k,v in themes.items()],key=lambda r:-r["weight"]) if total else [],
                   "evidence":evidence,"scope":"供应商定义的涨停/炸板/跌停池",
                   "warning":"未独立证明全市场完整覆盖；定稿缺失股票的收益不填零"})
    return result

def cycle(sessions):
    if len(sessions)<5 or len(sessions)>60: raise ValueError("情绪周期需要5—60个连续交易日记录")
    days=[r["date"] for r in sessions]
    if days!=sorted(set(days)): raise ValueError("周期日期重复或乱序")
    cols=("limit_up_count","highest_board","broken_rate")
    if any(r.get(k) is None for r in sessions for k in cols): raise ValueError("情绪周期有缺失数据")
    def scale(k,x):
        a=[r[k] for r in sessions];lo,hi=min(a),max(a)
        return (x-lo)/(hi-lo) if hi>lo else .5
    scores=[(scale("limit_up_count",r["limit_up_count"])+scale("highest_board",r["highest_board"])+1-scale("broken_rate",r["broken_rate"]))/3 for r in sessions]
    # Relative to the supplied trailing window, not an absolute probability.
    last=scores[-1];delta=last-mean(scores[-4:-1])
    phase="高热" if last>=.75 else "低迷" if last<=.25 else "修复" if delta>.1 else "退潮" if delta<-.1 else "震荡"
    return {"date":days[-1],"score":last,"phase":phase,"trend":delta,"history":[{"date":d,"score":s} for d,s in zip(days,scores)],
            "warning":"窗口相对评分，不能视作上涨概率"}
