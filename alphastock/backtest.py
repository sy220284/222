"""Daily target-position backtest. Executes only after prior close.
Corporate actions are explicit, dated settlement inputs; no inferred splits.
"""
from decimal import Decimal
from datetime import date
from math import isfinite
from .domain import Series
from .analysis import sma
from .rules import money,stamp_rate,buy_quantity,sell_quantity,transfer_rate

from .settlement import CorporateAction,SettlementBook

def ma_cross(signal:Series,short=5,long=20):
    if not 1<=short<long: raise ValueError("均线参数无效")
    x=[b.close for b in signal.bars];a=sma(x,short);b=sma(x,long)
    return {bar.day:int(a[i]>b[i]) for i,bar in enumerate(signal.bars) if b[i] is not None}

def run(raw:Series,signal:Series,targets,capital=100000,commission=.0003,stamp=None,slippage=.001,actions=(),max_open_participation=None,transfer=None):
    if raw.asset_type!="stock" or signal.asset_type!="stock" or raw.basis!="raw" or raw.ticker!=signal.ticker or raw.as_of!=signal.as_of:
        raise ValueError("成交必须使用同证券同截至日原始价格")
    if signal.basis=="raw": raise ValueError("策略信号必须指定复权行情")
    if raw.missing_suspended_sessions or signal.missing_suspended_sessions:
        raise ValueError("缺少停牌日行情的序列不可直接用于日线撮合；需要完整交易日状态与估值处理")
    dates=[b.day for b in raw.bars]
    if dates!=[b.day for b in signal.bars]: raise ValueError("信号和成交日期必须一一对应")
    if not isfinite(capital) or capital<=0 or any(not 0<=v<1 for v in (commission,slippage)) or (stamp is not None and not 0<=stamp<1):
        raise ValueError("资金或费用参数无效")
    if max_open_participation is not None and not 0<max_open_participation<=1:
        raise ValueError("开盘成交参与率无效")
    if any(t not in (0,1) for t in targets.values()) or not set(targets)<=set(dates):
        raise ValueError("策略目标必须为已知交易日的0/1仓位")
    events={a.day:a for a in actions}
    if len(events)!=len(actions) or not set(events)<=set(dates): raise ValueError("公司行动日期重复或不在交易日序列")
    if transfer is not None and not 0<=transfer<1:raise ValueError("过户费率无效")
    cash=money(capital);shares=0;pending=None;orders=[];equity=[];entry_day=None;book=SettlementBook()
    # Stop on unsupported holding transformations rather than report artificial gains.
    for i,b in enumerate(raw.bars):
        if i and (shares or book.outstanding_shares(raw.ticker)):
            ratio=(signal.bars[i].close/b.close)/(signal.bars[i-1].close/raw.bars[i-1].close)
            if abs(ratio-1)>0.0005 and b.day not in events:
                raise ValueError("持仓遇到复权因子变化但无公司行动结算证据："+b.day.isoformat())
        if b.day in events:book.entitlement(raw.ticker,events[b.day],shares)
        positions={raw.ticker:shares};cash+=book.settle(b.day,positions);shares=positions[raw.ticker]
        # A target remains active until superseded. Partial fills continue next session.
        needs_buy=pending==1 and shares==0 and not book.outstanding_shares(raw.ticker)
        # For partial-fill mode, buy remaining affordable shares until cash is exhausted.
        if pending==1 and max_open_participation is not None:
            needs_buy=buy_quantity(raw.ticker,int(cash/money(b.open)))>0
        needs_sell=pending==0 and shares>0
        if needs_buy or needs_sell:
            side="buy" if needs_buy else "sell";reason=None
            if b.suspended is not False or (not b.unlimited and (b.limit_up is None or b.limit_down is None)):
                reason="MISSING_OR_SUSPENDED_EXECUTION_EVIDENCE"
            elif side=="sell" and entry_day==b.day: reason="T_PLUS_1"
            elif not b.unlimited and side=="buy" and b.open>=b.limit_up: reason="LIMIT_UP"
            elif not b.unlimited and side=="sell" and b.open<=b.limit_down: reason="LIMIT_DOWN"
            price=money(b.open*(1+slippage if side=="buy" else 1-slippage))
            if price<=0: reason="INVALID_FILL_PRICE"
            if not reason and not b.unlimited and not b.limit_down<=float(price)<=b.limit_up: reason="SLIPPAGE_OUTSIDE_BAND"
            rate=Decimal(str(stamp)) if stamp is not None else stamp_rate(b.day)
            def fees(q,sell):
                gross=q*price
                return max(Decimal("5"),money(gross*Decimal(str(commission))))+(money(gross*rate) if sell else 0)+money(gross*(Decimal(str(transfer)) if transfer is not None else transfer_rate(raw.ticker,b.day)))
            cap=None
            if max_open_participation is not None and not reason:
                if b.opening_volume is None: reason="MISSING_OPENING_LIQUIDITY"
                else: cap=int(b.opening_volume*max_open_participation)
            q=shares
            if side=="buy" and not reason:
                q=buy_quantity(raw.ticker,int(cash/price))
                if cap is not None: q=min(q,buy_quantity(raw.ticker,cap))
                from .rules import quantity_grid
                _,step=quantity_grid(raw.ticker)
                while q>0 and price*q+fees(q,False)>cash: q=buy_quantity(raw.ticker,q-step)
                if q<=0: reason="INSUFFICIENT_CASH_OR_LIQUIDITY"
            elif side=="sell" and not reason and cap is not None:
                q=sell_quantity(raw.ticker,cap,shares)
                if not q: reason="INSUFFICIENT_LIQUIDITY"
            if reason:
                orders.append({"date":b.day.isoformat(),"side":side,"status":"rejected","reason":reason})
            else:
                fee=fees(q,side=="sell")
                cash+=price*q-fee if side=="sell" else -price*q-fee
                shares+=-q if side=="sell" else q
                if side=="buy": entry_day=b.day
                orders.append({"date":b.day.isoformat(),"side":side,"status":"filled","price":float(price),"shares":q,"fee":float(fee),"stamp_rate":float(rate),"remaining_shares":shares})
        equity.append({"date":b.day.isoformat(),"equity":float(cash+shares*money(b.close)+book.receivable_value({raw.ticker:b.close})),**book.summary()})
        if b.day in targets: pending=targets[b.day]
    peak=equity[0]["equity"];dd=0
    for e in equity:
        peak=max(peak,e["equity"]);dd=min(dd,e["equity"]/peak-1)
    return {"orders":orders,"equity":equity,"cash":float(cash),"shares":shares,"net_return":equity[-1]["equity"]/capital-1,
            "max_drawdown":dd,"corporate_actions":book.records,**book.summary(),
            "assumptions":{"fill":"next_session_open","commission":commission,"stamp":stamp if stamp is not None else "date_versioned","transfer":transfer if transfer is not None else "date_versioned","slippage":slippage,"max_open_participation":max_open_participation,
                           "limitations":["无开盘参与率设置时为无限流动性研究假设","分红送转按权益、实际到账与上市日期处理；未覆盖复杂配股及个人红利所得税","期末按市值计；非真实下单"]}}
