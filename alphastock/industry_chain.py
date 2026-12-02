# SPDX-License-Identifier: MIT
# Industry tag matching ported from simonlin1212/Vibe-Research@bc2923981ea675d8310e59f2f0f07f1973fac7e9, orchestrator/src/finance/industry.ts.
from datetime import date,datetime,timezone,timedelta
from pathlib import Path
import json,re,hashlib
from .domain import symbol
from .providers import _completed,_ak,_records,_date,_nullable

def detect_tags(texts,sw_codes=()):
    table=json.loads((Path(__file__).parent/"vendor"/"seeds"/"industry_tags.json").read_text(encoding="utf-8"))["tags"]
    if not isinstance(table,dict) or not table:raise ValueError("产业标签配置无效")
    def hit(t,k):
        return bool(re.search(r"(?<![a-z0-9])"+re.escape(k)+r"(?![a-z0-9])",t,re.I)) if re.fullmatch("[A-Za-z0-9 ]+",k) else k.lower() in t.lower()
    matched={}
    for tag,d in table.items():
        strong={k+"←"+t for k in d["strong_keywords"] for t in texts if hit(t,k)}
        weak={"弱:"+k+"←"+t for k in d.get("weak_keywords",[]) for t in texts if hit(t,k)}
        sw={"sw:"+p+"←"+c for p in d.get("sw_prefixes",[]) for c in sw_codes if c.startswith(p)}
        if strong or (weak and sw):matched[tag]={"title":d["title"],"evidence":sorted(strong|weak|sw)[:12],"thermometers":d["thermometers"],"guard":d["guard"]}
    return matched

def segment_graph(ticker,as_of,ak=None):
    _completed(as_of);ticker=symbol(ticker);ak=ak or _ak()
    code,ex=ticker.split(".")
    if ex=="BJ":raise ValueError("该主营接口北交所覆盖未证实")
    frame=ak.stock_zygc_em(symbol=ex+code)
    rows=[]
    for r in _records(frame,("股票代码","报告日期","分类类型","主营构成","主营收入","收入比例","主营成本","毛利率")):
        if str(r["股票代码"]).zfill(6)!=code:raise ValueError("主营构成证券不一致")
        period=_date(r["报告日期"])
        if not as_of-timedelta(days=730)<=period<=as_of:continue
        rows.append({"period_end":str(period),"category":str(r["分类类型"]),"name":str(r["主营构成"]),
                     "revenue":_nullable(r["主营收入"]),"revenue_ratio_provider":_nullable(r["收入比例"]),"cost":_nullable(r["主营成本"]),"gross_margin_ratio_provider":_nullable(r["毛利率"])})
    if not rows:raise ValueError("近两年主营构成无记录")
    from .marketdata import announcements
    disclosure=announcements(ticker,min(date.fromisoformat(r["period_end"]) for r in rows),as_of,ak)
    filings={}
    for r in disclosure["rows"]:
        title=r["title"]
        if any(x in title for x in ("摘要","英文","更正","修订","取消")):continue
        for period in {x["period_end"] for x in rows}:
            p=date.fromisoformat(period)
            suffix={12:"年度报告",6:"半年度报告",3:"第一季度报告",9:"第三季度报告"}.get(p.month)
            if suffix and str(p.year)+"年"+suffix in title and r["day"]>=period and r.get("url"):
                if period not in filings or r["day"]<filings[period]["day"]:filings[period]=r
    rows=[r for r in rows if r["period_end"] in filings]
    if not rows:raise ValueError("未找到与主营报告期对应的已公布公告")
    latest=max(r["period_end"] for r in rows);rows=[r for r in rows if r["period_end"]==latest]
    nodes=[{"id":ticker,"kind":"company","label":ticker}];edges=[];seen=set()
    for r in rows:
        ident=hashlib.sha256((r["category"]+":"+r["name"]).encode()).hexdigest()[:20]
        if ident in seen:raise ValueError("主营构成分组重复")
        seen.add(ident)
        nodes.append({"id":ident,"kind":"reported_segment","label":r["name"],"category":r["category"]})
        edges.append({"from":ticker,"to":ident,"relation":"reported_business_segment","evidence_id":hashlib.sha256(json.dumps(r,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
                      "evidence":r,"published_date":filings[latest]["day"],"filing_url":filings[latest]["url"],"moat":"待补"})
    return {"symbol":ticker,"as_of":str(as_of),"observed_at":datetime.now(timezone.utc).isoformat(),"source":"Eastmoney business segments + CNINFO filing date",
            "quality":"historical_reconstructed","period_end":latest,"nodes":nodes,"edges":edges,"industry_tags":detect_tags([r["name"] for r in rows if r["category"]!="按地区分类"]),
            "unverified_relations":["直接供应商","直接客户","认证周期","产能及良率"],"warning":"主营金额为当前供应商回填，可能修订；公告标题仅核对披露日期，未读取正文；仅表达业务构成，不伪造公司供销关系"}


def historical_industry(ticker,as_of,frame=None):
    _completed(as_of);ticker=symbol(ticker)
    from .vendor.sw_industry import sw_industry_history,sw_industry_as_of,SW_URL
    if frame is None:frame=sw_industry_history()
    row=sw_industry_as_of(frame,ticker.split(".")[0],str(as_of))
    return {"symbol":ticker,"as_of":str(as_of),"source":"申万行业分类调整历史","source_url":SW_URL,"observed_at":datetime.now(timezone.utc).isoformat(),
            "status":"available" if row else "not_covered","classification":row,"quality":"historical_reconstructed",
            "warning":"按生效日期回溯当前官方历史表，不承诺旧版本原始发布时间可复原"}
