"""Independent raw-minute snapshot verification, preserving auction and traded shares."""
from datetime import datetime,timedelta,time
from decimal import Decimal
from math import isfinite
from .domain import symbol
from .minute import Minute,CN
from .rules import money

def aggregate_snapshot(ticker,rows,daily,days,source,*,interval_minutes=5):
    if type(interval_minutes) is not int or interval_minutes not in (1,5):
        raise ValueError("快照聚合仅支持1分钟或5分钟")
    ticker=symbol(ticker);code,exchange=ticker.split(".")
    if not source or not days or list(days)!=sorted(set(days)) or daily.ticker!=ticker or daily.basis!="raw":
        raise ValueError("分钟快照身份无效")
    dmap={b.day:b for b in daily.bars};by={d:{} for d in days}
    if not set(days)<=set(dmap):raise ValueError("缺少原始日线")
    for r in rows:
        if r["symbol"]!=code or r["exchange"]!=exchange:raise ValueError("快照证券不一致")
        dt=r["timestamp"]
        if not isinstance(dt,datetime) or dt.tzinfo is not None or dt.second or dt.microsecond or dt.date() not in by:
            raise ValueError("分钟标签无效")
        dt=dt.replace(tzinfo=CN)
        if dt in by[dt.date()]:raise ValueError("分钟标签重复")
        q=r["volume"];amount=r["turnover"]
        if type(q) is not int or q<0 or type(amount) not in (int,float) or not isfinite(amount) or amount<0:
            raise ValueError("分钟量额无效")
        # Provider declares raw CNY/share; conversion removes float32 encoding noise.
        prices=[money(r[k]) for k in ("open","high","low","close")]
        if min(prices)<=0 or prices[1]<max(prices[0],prices[2],prices[3]) or prices[2]>min(prices[0],prices[3]):
            raise ValueError("分钟OHLC无效")
        if not q and amount!=0 or q and not float(prices[2])-.011<=amount/q<=float(prices[1])+.011:
            raise ValueError("分钟股数与成交额单位冲突")
        by[dt.date()][dt]=(prices,q,Decimal(str(amount)))
    audit=[];result=[]
    for d in days:
        b=dmap[d];values=by[d]
        if b.suspended is not False or b.amount is None or b.limit_up is None or b.limit_down is None:
            raise ValueError("快照分钟缺历史交易状态或限价证据")
        start1=datetime.combine(d,time(9,30),CN);start2=datetime.combine(d,time(13),CN)
        endpoints=[s+timedelta(minutes=i) for s in (start1,start2) for i in range(1,121)]
        extra=sorted(set(values)-set(endpoints));missing=sorted(set(endpoints)-set(values))
        if missing or any(dt not in (start1,start2) for dt in extra):
            raise ValueError("分钟网格缺失或异常："+str(d)+" missing="+str(len(missing))+" extra="+str(extra[:5]))
        # 09:30 and 13:00 labels are not post-boundary completed minutes.
        # Count them in full-day checks, never in post-boundary fill capacity.
        all_rows=[values[t] for t in sorted(values)]
        priced=[r for r in all_rows if r[1]>0]
        if not priced:raise ValueError("无实际分钟成交")
        total=sum(r[1] for r in all_rows);amt=sum((r[2] for r in all_rows),Decimal(0))
        ohlc=[priced[0][0][0],max(r[0][1] for r in priced),min(r[0][2] for r in priced),priced[-1][0][3]]
        day_ohlc=[money(getattr(b,k)) for k in ("open","high","low","close")]
        amount_diff=amt-Decimal(str(b.amount))
        # Published turnover is float64 derived from source prices, not guaranteed cent-exact.
        # Strict gate for actual shares and price; amount discrepancy is recorded, with only
        # a 0.01% relative limit as a separate (explicit) source precision check.
        rec={"day":str(d),"source_rows":len(values),"boundary_rows":len(extra),
             "boundary_volume":sum(values[t][1] for t in extra),"minute_volume":total,"daily_volume":b.volume,
             "minute_amount":float(amt),"daily_amount":b.amount,"volume_diff":total-b.volume,
             "amount_diff":float(amount_diff),"minute_ohlc":list(map(float,ohlc)),"daily_ohlc":list(map(float,day_ohlc)),
             "share_match":abs(total-b.volume)<=1,"price_match":ohlc==day_ohlc,
             "amount_relative_diff":float(abs(amount_diff)/Decimal(str(b.amount))) if b.amount>0 else None}
        audit.append(rec)
        for start in (start1,start2):
            for n in range(1,120//interval_minutes+1):
                end=start+timedelta(minutes=interval_minutes*n)
                bucket=[values[end-timedelta(minutes=i)] for i in range(interval_minutes-1,-1,-1)]
                q=sum(r[1] for r in bucket);a=sum((r[2] for r in bucket),Decimal(0))
                prices=[bucket[0][0][0],max(r[0][1] for r in bucket),min(r[0][2] for r in bucket),bucket[-1][0][3]]
                if prices[1]>money(b.limit_up) or prices[2]<money(b.limit_down):raise ValueError("分钟超出规则限价")
                result.append(Minute(ticker,end-timedelta(minutes=interval_minutes),end,*map(float,prices),q,float(a),False,b.limit_up,b.limit_down,source=source))
    strict=all(r["share_match"] and r["price_match"] and r["amount_relative_diff"] is not None and r["amount_relative_diff"]<=.0001 for r in audit)
    return result,{"days":audit,"strict_pass":strict,"scope":"完整原始1分钟量额与日线对照；09:30/13:00边界记录不参与随后VWAP成交；固定末端标签研究假设"}
