"""Conservative daily research simulator. Raw-price fills; no real orders."""
from decimal import Decimal, ROUND_HALF_UP
from .domain import Series
from .analysis import sma

def money(x):
    return Decimal(str(x)).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)

def ma_cross(signal:Series,short=5,long=20):
    if not 1<=short<long: raise ValueError("均线参数无效")
    x=[b.close for b in signal.bars];a=sma(x,short);b=sma(x,long)
    return {bar.day:int(a[i]>b[i]) for i,bar in enumerate(signal.bars) if b[i] is not None}

def run(raw:Series,signal:Series,targets,capital=100000,commission=.0003,stamp=.0005,slippage=.001):
    if raw.basis!="raw" or raw.ticker!=signal.ticker or raw.as_of!=signal.as_of:
        raise ValueError("成交必须使用同证券同截至日原始价格")
    if signal.basis=="raw":
        raise ValueError("策略信号必须指定复权行情")
    if [b.day for b in raw.bars]!=[b.day for b in signal.bars]:
        raise ValueError("信号和成交日期必须一一对应")
    if capital<=0 or any(not 0<=v<1 for v in (commission,stamp,slippage)):
        raise ValueError("资金或费用参数无效")
    if any(t not in (0,1) for t in targets.values()) or not set(targets)<=set(b.day for b in raw.bars):
        raise ValueError("策略目标必须为已知交易日的0/1仓位")
    cash=money(capital);shares=0;pending=None;orders=[];equity=[];entry_day=None
    code=raw.ticker.split(".")[0]
    minimum=200 if code.startswith(("688","689")) else 100
    step=1 if minimum==200 or raw.ticker.endswith(".BJ") else 100
    def fees(q,p,sell):
        gross=q*p
        return max(Decimal("5"),money(gross*Decimal(str(commission))))+(money(gross*Decimal(str(stamp))) if sell else 0)
    for b in raw.bars:
        if pending is not None and pending!=int(shares>0):
            side="buy" if pending else "sell"
            reason=None
            if b.suspended is not False or b.limit_up is None or b.limit_down is None:
                reason="MISSING_OR_SUSPENDED_EXECUTION_EVIDENCE"
            elif b.volume<=0: reason="NO_VOLUME"
            elif side=="sell" and entry_day==b.day: reason="T_PLUS_1"
            elif side=="buy" and b.open>=b.limit_up: reason="LIMIT_UP"
            elif side=="sell" and b.open<=b.limit_down: reason="LIMIT_DOWN"
            price=money(b.open*(1+slippage if side=="buy" else 1-slippage))
            if not reason and not b.limit_down<=float(price)<=b.limit_up:
                reason="SLIPPAGE_OUTSIDE_BAND"
            q=shares
            if side=="buy" and not reason:
                q=int(cash/price);q=minimum+(q-minimum)//step*step if q>=minimum else 0
                while q>=minimum and price*q+fees(q,price,False)>cash: q-=step
                if q<minimum: reason="INSUFFICIENT_CASH"
            if reason:
                orders.append({"date":b.day.isoformat(),"side":side,"status":"rejected","reason":reason})
            else:
                fee=fees(q,price,side=="sell")
                cash+=price*q-fee if side=="sell" else -price*q-fee
                shares=0 if side=="sell" else q
                if side=="buy": entry_day=b.day
                orders.append({"date":b.day.isoformat(),"side":side,"status":"filled","price":float(price),"shares":q,"fee":float(fee)})
        equity.append({"date":b.day.isoformat(),"equity":float(cash+shares*money(b.close))})
        # Signal observed at close, not used for this day's open.
        if b.day in targets: pending=targets[b.day]
    return {"orders":orders,"equity":equity,"cash":float(cash),"shares":shares,"net_return":equity[-1]["equity"]/capital-1,
            "assumptions":{"fill":"next_session_open","commission":commission,"stamp":stamp,"slippage":slippage,
                           "limitations":["研究用简化成交：未模拟队列、部分成交及流动性冲击","未处理分红送转与历史费用变化；含公司行动区间不适合使用","缺少明确涨跌停与停牌字段时拒绝订单","期末持仓按市值计，不假设强制卖出"]}}
