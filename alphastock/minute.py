"""Causal portfolio replay over completed minute intervals.

Orders must precede the interval. Execution is a capacity-limited VWAP model,
not an opening auction or an order-book reconstruction. All fills are simulated.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from math import isfinite
from zoneinfo import ZoneInfo
from .domain import symbol
from .rules import money,stamp_rate,buy_quantity,sell_quantity,quantity_grid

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
        symbol(self.ticker)
        start,end=clock(self.start),clock(self.end)
        if not start<end or start.date()!=end.date() or (end-start).total_seconds()>3600:
            raise ValueError("分钟区间无效")
        if not ((start.hour*60+start.minute>=570 and end.hour*60+end.minute<=690) or
                (start.hour*60+start.minute>=780 and end.hour*60+end.minute<=900)):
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
    def __post_init__(self):
        symbol(self.ticker);clock(self.submitted)
        if not self.ident or self.side not in ("buy","sell") or type(self.quantity) is not int or self.quantity<=0:
            raise ValueError("订单无效")
        if self.limit is not None and (not isfinite(self.limit) or self.limit<=0): raise ValueError("委托限价无效")
        if self.cancel_at is not None and clock(self.cancel_at)<clock(self.submitted): raise ValueError("撤单早于提交")

def replay(bars,orders,capital=100000,participation=.05,commission=.0003,slippage=.001):
    if not bars or not isfinite(capital) or capital<=0 or not 0<participation<=1 or not 0<=commission<1 or not 0<=slippage<1:
        raise ValueError("回放参数无效")
    if len({o.ident for o in orders})!=len(orders): raise ValueError("订单ID重复")
    bars=sorted(bars,key=lambda b:(clock(b.end),b.ticker))
    last_by_symbol={}
    for b in bars:
        if b.ticker in last_by_symbol and clock(b.start)<last_by_symbol[b.ticker]:
            raise ValueError("同一证券分钟区间重叠")
        last_by_symbol[b.ticker]=clock(b.end)
    if not {o.ticker for o in orders}<=set(last_by_symbol): raise ValueError("订单证券没有行情")
    orders=sorted(orders,key=lambda o:(clock(o.submitted),o.ident))
    cash=money(capital);positions={};locked={};marks={};day=None
    remaining={o.ident:o.quantity for o in orders};gross_by_order={o.ident:Decimal("0") for o in orders}
    commission_paid={o.ident:Decimal("0") for o in orders}
    status={o.ident:"pending" for o in orders};fills=[];nav=[]
    def fee(o,q,p):
        gross=Decimal(q)*p
        target=max(Decimal("5"),money((gross_by_order[o.ident]+gross)*Decimal(str(commission))))
        fee_delta=target-commission_paid[o.ident]
        tax=money(gross*stamp_rate(day)) if o.side=="sell" else Decimal("0")
        return gross,target,fee_delta,tax
    for b in bars:
        start,end=clock(b.start),clock(b.end)
        if day!=start.date():
            day=start.date();locked={}
        marks[b.ticker]=money(b.close)
        available=int(b.volume*participation)
        for o in orders:
            if o.ticker!=b.ticker or remaining[o.ident]==0 or status[o.ident] in ("cancelled","expired","rejected"): continue
            submitted=clock(o.submitted)
            if submitted.date()<day: status[o.ident]="expired";continue
            if submitted>start: continue
            # If cancellation occurred anywhere in this interval, conservative non-fill.
            if o.cancel_at is not None and clock(o.cancel_at)<end:
                status[o.ident]="cancelled";continue
            if o.side=="buy" and gross_by_order[o.ident]==0 and buy_quantity(o.ticker,o.quantity)!=o.quantity:
                status[o.ident]="rejected";continue
            pos=positions.get(b.ticker,0);sellable=pos-locked.get(b.ticker,0)
            if o.side=="sell" and gross_by_order[o.ident]==0 and sell_quantity(o.ticker,o.quantity,sellable)!=o.quantity:
                # A T+1-locked order is rejected, never silently sold on a later day.
                status[o.ident]="rejected";continue
            if b.suspended or not available or not b.volume: continue
            if not b.unlimited and ((o.side=="buy" and b.low>=b.limit_up) or (o.side=="sell" and b.high<=b.limit_down)): continue
            price=money(b.amount/b.volume*(1+slippage if o.side=="buy" else 1-slippage))
            if not money(b.low)<=price<=money(b.high): continue
            if not b.unlimited and not b.limit_down<=float(price)<=b.limit_up: continue
            if o.limit is not None and ((o.side=="buy" and float(price)>o.limit) or (o.side=="sell" and float(price)<o.limit)): continue
            requested=min(remaining[o.ident],available)
            if o.side=="buy":
                q=buy_quantity(o.ticker,min(requested,int(cash/price)))
                _,step=quantity_grid(o.ticker)
                while q:
                    gross,target,delta,tax=fee(o,q,price)
                    if gross+delta+tax<=cash: break
                    q=buy_quantity(o.ticker,q-step)
            else: q=sell_quantity(o.ticker,min(requested,sellable),sellable)
            if not q: continue
            gross,target,delta,tax=fee(o,q,price);fee_total=delta+tax
            gross_by_order[o.ident]+=gross;commission_paid[o.ident]=target
            cash+=-gross-fee_total if o.side=="buy" else gross-fee_total
            positions[b.ticker]=pos+q if o.side=="buy" else pos-q
            if o.side=="buy": locked[b.ticker]=locked.get(b.ticker,0)+q
            remaining[o.ident]-=q;available-=q
            status[o.ident]="filled" if remaining[o.ident]==0 else "partial"
            fills.append({"id":o.ident,"symbol":o.ticker,"time":end.isoformat(),"side":o.side,"quantity":q,
                          "price":float(price),"commission":float(delta),"stamp":float(tax),"cash_after":float(cash)})
        # Use only the latest available marks across the portfolio, no future bars.
        nav.append({"time":end.isoformat(),"symbol":b.ticker,"equity":float(cash+sum(q*marks[k] for k,q in positions.items()))})
    # Day orders expire at the end of the observed session; expose partial quantity.
    for o in orders:
        if remaining[o.ident] and status[o.ident] not in ("cancelled","expired","rejected"):
            last=last_by_symbol[o.ticker]
            if o.cancel_at is not None and clock(o.cancel_at)<=last: status[o.ident]="cancelled"
            elif clock(o.submitted).date()<last.date() or (clock(o.submitted).date()==last.date() and last.hour>=15):
                status[o.ident]="expired"
    return {"fills":fills,"orders":[{"id":o.ident,"status":status[o.ident],"requested":o.quantity,"remaining":remaining[o.ident]} for o in orders],
            "cash":float(cash),"positions":positions,"equity":nav,"net_return":nav[-1]["equity"]/capital-1,
            "assumptions":{"method":"next completed interval VWAP with capacity cap","participation":participation,"commission":commission,"slippage":slippage,
                           "limitations":["没有队列位置和逐笔订单簿；VWAP成交为研究模型","订单仅当日有效","公司行动期间需另行结算；不用于真实下单"]}}

def from_json(payload):
    bars=[Minute(**{**b,"start":datetime.fromisoformat(b["start"]),"end":datetime.fromisoformat(b["end"])}) for b in payload["bars"]]
    orders=[Order(**{**o,"submitted":datetime.fromisoformat(o["submitted"]),"cancel_at":datetime.fromisoformat(o["cancel_at"]) if o.get("cancel_at") else None}) for o in payload["orders"]]
    return replay(bars,orders,**payload.get("parameters",{}))
