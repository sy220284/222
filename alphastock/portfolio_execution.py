"""Daily multi-asset rebalancing on raw opens using a common cash account.
Targets are close-time decisions; executions are next-session only.
"""
from datetime import date
from decimal import Decimal
from math import isfinite
from .rules import money,stamp_rate,buy_quantity,sell_quantity,quantity_grid,transfer_rate
from .settlement import CorporateAction,SettlementBook,validate_record_days
from .dividend_tax import DividendTaxBook
from .execution_fees import fill_fees,affordable_buy

def rebalance(raw,adjusted,targets,capital=100000,commission=.0003,slippage=.001,participation=None,actions=None,transfer=None,dividend_tax_mode="gross"):
    if not raw or set(raw)!=set(adjusted) or not isfinite(capital) or capital<=0 or not 0<=commission<1 or not 0<=slippage<1:
        raise ValueError("组合或费用参数无效")
    if participation is not None and not 0<participation<=1:raise ValueError("成交参与率无效")
    symbols=sorted(raw)
    days=[b.day for b in raw[symbols[0]].bars]
    for t in symbols:
        r,s=raw[t],adjusted[t]
        if r.missing_suspended_sessions or s.missing_suspended_sessions:raise ValueError("组合缺少停牌日估值与状态序列："+t)
        if r.asset_type!="stock" or s.asset_type!="stock" or r.ticker!=t or s.ticker!=t or r.basis!="raw" or s.basis!="hfq" or r.as_of!=s.as_of or [b.day for b in r.bars]!=days or [b.day for b in s.bars]!=days:
            raise ValueError("组合需要同交易日、同证券、原始价和后复权价完整配对")
        if r.as_of!=raw[symbols[0]].as_of:raise ValueError("组合截止日不一致")
    if not targets or not set(targets)<=set(days):raise ValueError("目标日期无效")
    for w in targets.values():
        if not set(w)<=set(symbols) or any(not isfinite(v) or v<0 for v in w.values()) or sum(w.values())>1+1e-9:
            raise ValueError("目标权重须非负且合计不超过100%")
    events={}
    for t,values in (actions or {}).items():
        if t not in raw:raise ValueError("公司行动证券不在组合内")
        for e in values:
            if not isinstance(e,CorporateAction) or e.day not in days or (t,e.day) in events:raise ValueError("公司行动日期重复或无效")
            events[t,e.day]=e
    if transfer is not None and not 0<=transfer<1:raise ValueError("过户费率无效")
    tax=DividendTaxBook(dividend_tax_mode)
    for t,values in (actions or {}).items():
        validate_record_days(values,days)
        for e in values:tax.validate_event(t,e)
    cash=money(capital);pos=dict.fromkeys(symbols,0);fills=[];nav=[];book=SettlementBook();pending=None
    for i,day in enumerate(days):
        bars={t:raw[t].bars[i] for t in symbols}
        for t,b in bars.items():
            if i and (pos[t] or book.outstanding_shares(t)):
                prev=raw[t].bars[i-1]
                a=adjusted[t].bars
                ratio=(a[i].close/b.close)/(a[i-1].close/prev.close)
                if abs(ratio-1)>.0005 and (t,day) not in events:raise ValueError("持仓公司行动缺少结算证据："+t+" "+str(day))
            if (t,day) in events:
                tax.entitlement(t,events[t,day],pos[t]);book.entitlement(t,events[t,day],pos[t])
        cash+=book.settle(day,pos)
        if pending is not None:
            # Rebalance target share quantities are computed once from today's raw opens.
            # The already-issued weights are fixed at the previous close, not chosen using today's prices.
            value=cash+sum(pos[t]*money(bars[t].open) for t in symbols)+book.receivable_value({t:b.open for t,b in bars.items()})
            desired={t:max(0,buy_quantity(t,int(value*Decimal(str(pending.get(t,0)))/money(bars[t].open)))-book.outstanding_shares(t)) for t in symbols}
            for side in ("sell","buy"):
                for t in symbols:
                    b=bars[t];delta=desired[t]-pos[t]
                    if side=="sell" and delta>=0 or side=="buy" and delta<=0:continue
                    q=sell_quantity(t,-delta,pos[t]) if side=="sell" else buy_quantity(t,delta)
                    reason=None
                    if b.suspended is not False or (not b.unlimited and (b.limit_up is None or b.limit_down is None)):reason="MISSING_OR_SUSPENDED_EXECUTION_EVIDENCE"
                    elif not b.unlimited and side=="buy" and b.open>=b.limit_up:reason="LIMIT_UP"
                    elif not b.unlimited and side=="sell" and b.open<=b.limit_down:reason="LIMIT_DOWN"
                    price=money(b.open*(1+slippage if side=="buy" else 1-slippage))
                    if price<=0:reason="INVALID_FILL_PRICE"
                    elif not b.unlimited and not reason and not b.limit_down<=float(price)<=b.limit_up:reason="SLIPPAGE_OUTSIDE_BAND"
                    if participation is not None and not reason:
                        if b.opening_volume is None:reason="MISSING_OPENING_LIQUIDITY"
                        else:
                            cap=int(b.opening_volume*participation)
                            q=min(q,sell_quantity(t,cap,pos[t]) if side=="sell" else buy_quantity(t,cap))
                    def fee(n):return fill_fees(t,day,side,n,price,commission,transfer=transfer)
                    if side=="buy" and not reason:
                        q=affordable_buy(t,q,cash,price,fee)
                    if not q:reason=reason or "LOT_OR_CASH_OR_LIQUIDITY"
                    if not reason and side=="sell" and cash+price*q<fee(q).total+tax.quote(t,day,q):reason="INSUFFICIENT_FEE_CASH"
                    if reason:fills.append({"day":str(day),"symbol":t,"side":side,"status":"rejected","reason":reason});continue
                    cost=fee(q);dividend_tax=tax.sell(t,day,q) if side=="sell" else Decimal(0)
                    if side=="buy":tax.buy(t,day,q)
                    cash+=price*q-cost.total-dividend_tax if side=="sell" else -price*q-cost.total;pos[t]+= -q if side=="sell" else q
                    fills.append({"day":str(day),"symbol":t,"side":side,"status":"filled","quantity":q,"price":float(price),**cost.payload(),"dividend_tax":float(dividend_tax),
                                  "target_delta":abs(delta),"unfilled_target_shares":abs(delta)-q})
            # Each decision executes on one next session only. A later close may issue a new decision.
            pending=None
        value=cash+sum(pos[t]*money(bars[t].close) for t in symbols)+book.receivable_value({t:b.close for t,b in bars.items()})
        nav.append({"day":str(day),"equity":float(value),"cash":float(cash),"positions":dict(pos),**book.summary()})
        if day in targets:pending=targets[day]
    peak=capital;dd=0
    for row in nav:peak=max(peak,row["equity"]);dd=min(dd,row["equity"]/peak-1)
    return {"cash":float(cash),"positions":pos,"orders":fills,"equity":nav,"net_return":nav[-1]["equity"]/capital-1,"max_drawdown":dd,"corporate_actions":book.records,**book.summary(),**tax.summary(),
            "assumptions":{"execution":"previous close weights, next open, sell before buy","participation":participation,"commission":commission,"transfer":transfer if transfer is not None else "date_versioned","slippage":slippage,"limitations":["单次目标仅执行下一交易日；拒单不会跨日暗中补单","无开盘量限制时为无限流动性研究假设","只支持已明确权益与到账日期的公司行动；gross不扣个人股息税；个人现金红利税模式仅支持明确现金分红"]}}

def from_payload(workbench,args):
    t={date.fromisoformat(k):v for k,v in args["targets"].items()}
    names=set().union(*(set(v) for v in t.values()))
    if not names:raise ValueError("至少指定一个证券")
    pairs={k:workbench._pair(k,args.get("as_of")) for k in names}
    events={k:[CorporateAction.from_payload(e) for e in v] for k,v in args.get("actions",{}).items()}
    return rebalance({k:v[0] for k,v in pairs.items()},{k:v[1] for k,v in pairs.items()},t,actions=events,**args.get("parameters",{}))
