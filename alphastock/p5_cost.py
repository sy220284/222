"""Cost evaluation on an unchanged registered model and actual lake execution evidence."""
from collections import defaultdict
from datetime import date
from math import isfinite
from decimal import Decimal
from .settlement import CorporateAction,validate_record_days
from .p5_validation import frozen_inputs,cost_benchmark,digest
from .evidence import series_payload
from .model_registry import admission

def _number(row,key):
    value=row.get(key)
    if type(value) not in (int,float) or not isfinite(value) or value<0:
        raise ValueError("公司行动数值缺失或无效："+key)
    return value

def corporate_events(payload,ticker,start,end,provider="CNEquity"):
    """Require provider evidence for entitlement and settlement, no guessed dates."""
    if payload.get("dataset")!="corporate_actions" or payload.get("start")!=str(start) or payload.get("as_of")!=str(end):
        raise ValueError("公司行动数据集范围不一致")
    by=defaultdict(list);seen=set()
    for r in payload["rows"]:
        if r.get("symbol")!=ticker or not r.get("source"):raise ValueError("公司行动身份/来源缺失")
        day=date.fromisoformat(r["ex_date"]);kind=r["action_type"]
        key=(day,kind)
        if not start<=day<=end or key in seen:raise ValueError("公司行动日期越界或重复")
        seen.add(key);by[day].append(r)
    events=[]
    for day,rows in sorted(by.items()):
        cash=0;extra=Decimal(0);payment=None;listing=None;sources=[]
        record_days={date.fromisoformat(r["record_date"]) for r in rows if r.get("record_date") is not None}
        if len(record_days)>1:raise ValueError("同日公司行动股权登记日冲突："+ticker+" "+str(day))
        record_day=next(iter(record_days),None)
        for r in rows:
            kind=r["action_type"];sources.append(r["source"])
            if kind=="cash_dividend":
                cash=_number(r,"cash_dividend")
                if not cash or not r.get("payment_date") or not r.get("payment_source"):raise ValueError("缺少真实现金分红到账证据："+ticker+" "+str(day))
                payment=date.fromisoformat(r["payment_date"]);sources.append(r["payment_source"])
            elif kind in ("bonus","transfer"):
                extra+=Decimal(str(_number(r,"bonus_ratio" if kind=="bonus" else "transfer_ratio")))
                listing_value=r.get("share_listing_date");listing_source=r.get("share_listing_source")
                if not listing_value or not listing_source:raise ValueError("缺少真实送转股上市日期证据："+ticker+" "+str(day))
                d=date.fromisoformat(listing_value)
                if listing is not None and listing!=d:raise ValueError("同日送转分批上市需进一步结算证据")
                listing=d;sources.append(listing_source)
            else:raise ValueError("未支持的公司行动："+ticker+" "+str(day)+" "+str(kind))
        events.append(CorporateAction(day,cash,float(1+extra),provider+":"+",".join(sorted(set(sources))),payment,listing,record_day))
    return events

def check_action_coverage(raw,adjusted,events):
    """Audit all securities, not only those that the strategy happened to own."""
    if [b.day for b in raw.bars]!=[b.day for b in adjusted.bars]:raise ValueError("原始与复权行情日期不一致")
    validate_record_days(events,[b.day for b in raw.bars])
    by={e.day:e for e in events}
    for i in range(1,len(raw.bars)):
        prev,b=raw.bars[i-1:i+1];p,a=adjusted.bars[i-1:i+1]
        ratio=(a.close/b.close)/(p.close/prev.close)
        e=by.get(b.day)
        if e is None:
            if abs(ratio-1)>.0005:raise ValueError("复权因子变化未获公司行动证据："+raw.ticker+" "+str(b.day))
        else:
            ref=(prev.close-e.cash_per_share)/e.share_multiplier
            if ref<=0 or abs(ratio/(prev.close/ref)-1)>.002:
                raise ValueError("公司行动金额/比例与复权因子不一致："+raw.ticker+" "+str(b.day))

def evaluate_lake(client,model,report,universe,snapshots,calendar,*,top_k=5,capital=1000000,commission=.0003,slippage=.001,archive=None,provider="cnequity"):
    from .tushare_execution import EXECUTION_SOURCE
    sources={"cnequity":("CNEquity:daily_bars+trading_status+limit_prices","CNEquity"),"tushare-baostock":(EXECUTION_SOURCE,"BaoStock+Tushare")}
    if provider not in sources:raise ValueError("未知执行证据供应商")
    execution_source,source_name=sources[provider]
    begin,end,start,names=frozen_inputs(universe,snapshots,report)
    raw={};adjusted={};actions={};source_evidence={}
    for t in names:
        r,a=client.execution_pair(t,start,end)
        if (r.ticker,a.ticker)!=(t,t) or (r.basis,a.basis)!=("raw","hfq") or r.as_of!=end or a.as_of!=end or any(s.bars[0].day!=start or s.bars[-1].day!=end or s.missing_suspended_sessions for s in (r,a)):
            raise ValueError("执行证据须精确覆盖冻结成本区间："+t)
        if r.source!=execution_source:raise ValueError("缺少实际限价与交易状态证据："+t)
        if any(b.suspended is False and not b.unlimited and (b.high>b.limit_up+0.00001 or b.low<b.limit_down-0.00001) for b in r.bars if b.limit_up is not None and b.limit_down is not None):
            raise ValueError("实际行情与限价冲突："+t)
        payload=client.dataset("corporate_actions",[t],start,end)
        ev=corporate_events(payload,t,start,end,source_name)
        check_action_coverage(r,a,ev)
        raw[t]=r;adjusted[t]=a;actions[t]=ev
        source_evidence[t]={"corporate_actions_digest":digest(payload),
                            "raw_digest":digest(series_payload(r)),"adjusted_digest":digest(series_payload(a))}
        if archive is not None:
            source_evidence[t]["archive_id"]=archive({"symbol":t,"raw":series_payload(r),"adjusted":series_payload(a),"corporate_actions":payload})
    result=cost_benchmark(model,universe,raw,snapshots,begin,end,calendar,coverage_min=report["coverage"]["minimum"],
                          top_k=top_k,capital=capital,commission=commission,slippage=slippage,
                          actions=actions,factor_specs=report.get("factor_specs",[]),execution_adjusted=adjusted)
    result["execution_evidence"]={"source":source_name,"symbols":names,"inputs":source_evidence,
                                  "archived":archive is not None,"scope":"真实日线/限价/交易状态/公司行动，次日开盘模拟；无开盘容量限制，佣金与滑点为研究参数，未扣个人红利税"}
    result["model_admission_after_cost"]=admission({**report,"cost_benchmark":result})
    return result
