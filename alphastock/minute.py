"""Causal portfolio replay over completed minute intervals.

Orders must precede the interval. Execution is a capacity-limited VWAP model,
not an opening auction or an order-book reconstruction. All fills are simulated.
"""
from dataclasses import dataclass
from datetime import datetime,time
from decimal import Decimal
from math import isfinite
from zoneinfo import ZoneInfo
from .domain import symbol
from .rules import money,buy_quantity,sell_quantity
from itertools import groupby
from .execution_fees import fill_fees
from .settlement import SettlementBook,CorporateAction,validate_record_days
from .dividend_tax import DividendTaxBook

CN=ZoneInfo("Asia/Shanghai")
def clock(v):
    if v.tzinfo is None: raise ValueError("分钟时间必须包含时区")
    return v.astimezone(CN)

@dataclass(frozen=True)
class Minute:
    ticker:str
    start:datetime
    end:datetime
    open:float
    high:float
    low:float
    close:float
    volume:int
    amount:float
    suspended:bool
    limit_up:float|None
    limit_down:float|None
    unlimited:bool=False
    source:str=""
    def __post_init__(self):
        object.__setattr__(self,"ticker",symbol(self.ticker))
        start,end=clock(self.start),clock(self.end)
        if not start<end or start.date()!=end.date() or (end-start).total_seconds()>3600:
            raise ValueError("分钟区间无效")
        if not ((start.time()>=time(9,30) and end.time()<=time(11,30)) or
                (start.time()>=time(13) and end.time()<=time(15))):
            raise ValueError("分钟区间超出连续竞价时段或跨午休")
        if not all(isfinite(x) and x>0 for x in (self.open,self.high,self.low,self.close)) or self.high<max(self.open,self.close) or self.low>min(self.open,self.close):
            raise ValueError("分钟OHLC无效")
        if type(self.volume) is not int or self.volume<0 or not isfinite(self.amount) or self.amount<0:
            raise ValueError("成交量须为股，成交额须为元")
        if self.volume and not self.low-.011<=self.amount/self.volume<=self.high+.011:
            raise ValueError("分钟成交额与股数/价格单位不一致")
        if not self.volume and self.amount!=0: raise ValueError("无成交量却有成交额")
        if type(self.suspended) is not bool or type(self.unlimited) is not bool or not self.source:
            raise ValueError("缺少交易状态证据或来源")
        if self.suspended and self.volume:raise ValueError("停牌分钟存在成交量")
        if self.unlimited:
            if self.limit_up is not None or self.limit_down is not None: raise ValueError("无限价与限价冲突")
        elif self.limit_up is None or self.limit_down is None or not all(isfinite(x) and x>0 for x in (self.limit_up,self.limit_down)) or self.limit_up<self.limit_down:
            raise ValueError("缺少有效当日限价")
@dataclass(frozen=True)
class Order:
    ident:str
    ticker:str
    submitted:datetime
    side:str
    quantity:int
    limit:float|None=None
    cancel_at:datetime|None=None
    priority:int=0
    def __post_init__(self):
        object.__setattr__(self,"ticker",symbol(self.ticker));clock(self.submitted)
        if not self.ident or self.side not in ("buy","sell") or type(self.quantity) is not int or self.quantity<=0:
            raise ValueError("订单无效")
        if self.limit is not None and (not isfinite(self.limit) or self.limit<=0): raise ValueError("委托限价无效")
        if self.cancel_at is not None and clock(self.cancel_at)<clock(self.submitted): raise ValueError("撤单早于提交")
        if type(self.priority) is not int or self.priority<0:raise ValueError("委托优先级无效")

def _affordable_fill(requested,cash,price,fee):
    """Execution shares are not submission lots: an accepted order can fill in pieces."""
    lo,hi=0,min(requested,int(cash/price))
    while lo<hi:
        mid=(lo+hi+1)//2
        if mid*price+fee(mid).total<=cash:lo=mid
        else:hi=mid-1
    return lo

def replay(bars,orders,capital=100000,participation=.05,commission=.0003,slippage=.001,stamp=None,transfer=None,actions=None,dividend_tax_mode="gross"):
    if not bars or not isfinite(capital) or capital<=0 or not 0<participation<=1 or not 0<=commission<1 or not 0<=slippage<1:
        raise ValueError("回放参数无效")
    if any(v is not None and not 0<=v<1 for v in (stamp,transfer)):raise ValueError("费用费率无效")
    if len({o.ident for o in orders})!=len(orders):raise ValueError("订单ID重复")
    bars=sorted(bars,key=lambda b:(clock(b.end),b.ticker))
    # A portfolio uses one nonoverlapping event grid. Mixed overlapping periods
    # could use cash observed after another interval had already begun.
    groups=[];last_end=None;last_by_symbol={}
    for end,group in groupby(bars,key=lambda b:clock(b.end)):
        group=list(group);starts={clock(b.start) for b in group}
        if len(starts)!=1 or len({b.ticker for b in group})!=len(group):
            raise ValueError("同一时点需要对齐区间且证券唯一")
        start=starts.pop()
        if last_end is not None and start<last_end:raise ValueError("组合分钟区间交叉，需先对齐周期")
        last_end=end
        groups.append((start,end,{b.ticker:b for b in group}))
        for b in group:last_by_symbol[b.ticker]=end
    if not {o.ticker for o in orders}<=set(last_by_symbol):raise ValueError("订单证券没有行情")
    observed_days=sorted({start.date() for start,_,_ in groups})
    events={};tax=DividendTaxBook(dividend_tax_mode);book=SettlementBook()
    for t,items in (actions or {}).items():
        if t not in last_by_symbol:raise ValueError("公司行动证券缺分钟行情")
        validate_record_days(items,observed_days)
        for e in items:
            if not isinstance(e,CorporateAction) or e.day not in observed_days or (t,e.day) in events:raise ValueError("公司行动日期无效或重复")
            tax.validate_event(t,e);events[t,e.day]=e
    orders=sorted(orders,key=lambda o:(clock(o.submitted),o.priority,o.ident))
    cash=money(capital);positions={};locked={};marks={};mark_times={};day=None
    remaining={o.ident:o.quantity for o in orders};gross_by_order={o.ident:Decimal(0) for o in orders}
    status={o.ident:"pending" for o in orders};reasons={};accepted=set();fills=[];nav=[]
    def fee(o,q,p):
        return fill_fees(o.ticker,day,o.side,q,p,commission,stamp,transfer,gross_by_order[o.ident])
    for start,end,group in groups:
        if day!=start.date():
            day=start.date();locked={}
            for (ticker,d),event in events.items():
                if d==day:
                    positions.setdefault(ticker,0)
                    tax.entitlement(ticker,event,positions[ticker]);book.entitlement(ticker,event,positions[ticker])
                    if positions[ticker] and ticker not in group:raise ValueError("公司行动时点缺证券新估值")
            cash+=book.settle(day,positions)
        # No proceeds generated by this bucket may finance another buy in it.
        buy_budget=cash
        available={t:int(b.volume*participation) for t,b in group.items()}
        for o in orders:
            ident=o.ident
            if not remaining[ident] or status[ident] in ("cancelled","expired","rejected"):continue
            submitted=clock(o.submitted)
            if submitted.date()<day:
                status[ident]="expired";reasons[ident]="DAY_ORDER_EXPIRED";continue
            if submitted>start:continue
            if o.cancel_at is not None and clock(o.cancel_at)<end:
                status[ident]="cancelled";reasons[ident]="USER_CANCELLED";continue
            b=group.get(o.ticker)
            if b is None:reasons[ident]="NO_INTERVAL_EVIDENCE";continue
            pos=positions.get(b.ticker,0);sellable=pos-locked.get(b.ticker,0)
            if ident not in accepted:
                if o.side=="buy" and buy_quantity(o.ticker,o.quantity)!=o.quantity:
                    status[ident]="rejected";reasons[ident]="INVALID_SUBMISSION_LOT";continue
                if o.side=="sell" and sell_quantity(o.ticker,o.quantity,sellable)!=o.quantity:
                    status[ident]="rejected"
                    reasons[ident]="T_PLUS_1" if pos>=o.quantity>sellable else "INVALID_SELL_QUANTITY"
                    continue
                accepted.add(ident)
            if b.suspended:reasons[ident]="SUSPENDED";continue
            if not available[b.ticker] or not b.volume:reasons[ident]="NO_EXECUTION_CAPACITY";continue
            if not b.unlimited and ((o.side=="buy" and b.low>=b.limit_up) or (o.side=="sell" and b.high<=b.limit_down)):
                reasons[ident]="LIMIT_UP" if o.side=="buy" else "LIMIT_DOWN";continue
            price=money(b.amount/b.volume*(1+slippage if o.side=="buy" else 1-slippage))
            if price<=0 or not money(b.low)<=price<=money(b.high):reasons[ident]="PRICE_OUTSIDE_INTERVAL";continue
            if not b.unlimited and not b.limit_down<=float(price)<=b.limit_up:
                reasons[ident]="PRICE_OUTSIDE_BAND";continue
            if o.limit is not None and ((o.side=="buy" and float(price)>o.limit) or (o.side=="sell" and float(price)<o.limit)):
                reasons[ident]="ORDER_LIMIT";continue
            requested=min(remaining[ident],available[b.ticker])
            if o.side=="buy":
                q=_affordable_fill(requested,min(buy_budget,cash),price,lambda n:fee(o,n,price))
            else:q=min(requested,sellable)
            if not q:reasons[ident]="INSUFFICIENT_CASH_OR_SELLABLE";continue
            cost=fee(o,q,price);gross=q*price
            if o.side=="sell" and cash+gross<cost.total+tax.quote(o.ticker,day,q):
                reasons[ident]="INSUFFICIENT_FEE_CASH";continue
            gross_by_order[ident]+=gross
            dividend_tax=tax.sell(o.ticker,day,q) if o.side=="sell" else Decimal(0)
            if o.side=="buy":tax.buy(o.ticker,day,q)
            cash+=-gross-cost.total if o.side=="buy" else gross-cost.total-dividend_tax
            positions[b.ticker]=pos+q if o.side=="buy" else pos-q
            if o.side=="buy":
                locked[b.ticker]=locked.get(b.ticker,0)+q
                buy_budget-=gross+cost.total
            remaining[ident]-=q;available[b.ticker]-=q
            status[ident]="filled" if remaining[ident]==0 else "partial"
            reasons[ident]=None if remaining[ident]==0 else "PARTIAL_FILL"
            fills.append({"id":ident,"symbol":o.ticker,"time":end.isoformat(),"side":o.side,"quantity":q,
                          "price":float(price),**cost.payload(),"dividend_tax":float(dividend_tax),"cash_after":float(cash)})
        for t,b in group.items():marks[t]=money(b.close);mark_times[t]=end
        held={t:q for t,q in positions.items() if q}
        nav.append({"time":end.isoformat(),"equity":float(cash+sum(q*marks[t] for t,q in held.items())+book.receivable_value(marks)),
                    "cash":float(cash),"positions":dict(positions),**book.summary(),"stale_marks":[t for t in held if mark_times[t]!=end]})
    for o in orders:
        if remaining[o.ident] and status[o.ident] not in ("cancelled","expired","rejected"):
            last=last_by_symbol[o.ticker]
            if o.cancel_at is not None and clock(o.cancel_at)<=last:
                status[o.ident]="cancelled";reasons[o.ident]="USER_CANCELLED"
            elif clock(o.submitted).date()<last.date() or (clock(o.submitted).date()==last.date() and last.time()>=time(15)):
                status[o.ident]="expired";reasons.setdefault(o.ident,"DAY_ORDER_EXPIRED")
    return {"fills":fills,"orders":[{"id":o.ident,"status":status[o.ident],"requested":o.quantity,"remaining":remaining[o.ident],
              "reason":reasons.get(o.ident)} for o in orders],
            "cash":float(cash),"positions":positions,"equity":nav,"corporate_actions":book.records,**book.summary(),**tax.summary(),"net_return":nav[-1]["equity"]/capital-1,
            "assumptions":{"method":"aligned completed interval VWAP with shared capacity and prior cash budget","participation":participation,
                           "commission":commission,"slippage":slippage,"stamp":stamp if stamp is not None else "date_versioned","transfer":transfer if transfer is not None else "date_versioned",
                           "limitations":["没有队列位置和逐笔订单簿；VWAP成交为研究模型","同一时间桶卖款不能资助买单",
                                          "订单仅当日有效；部分成交股数不等于委托手数","过期估值明确标记；跨日公司行动须提供明确事件；未知事件或缺日历不构成完整实源验收；不用于真实下单"]}}

def execution_inputs(payload):
    bars=[Minute(**{**b,"start":datetime.fromisoformat(b["start"]),"end":datetime.fromisoformat(b["end"])}) for b in payload["bars"]]
    actions={t:[CorporateAction.from_payload(e) for e in values] for t,values in payload.get("actions",{}).items()}
    return bars,actions,payload.get("parameters",{})

def from_json(payload):
    bars,actions,parameters=execution_inputs(payload)
    orders=[Order(**{**o,"submitted":datetime.fromisoformat(o["submitted"]),"cancel_at":datetime.fromisoformat(o["cancel_at"]) if o.get("cancel_at") else None}) for o in payload["orders"]]
    return replay(bars,orders,actions=actions,**parameters)
