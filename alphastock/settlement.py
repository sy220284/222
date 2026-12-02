"""Date-separated entitlement, payment and share availability, shared by daily engines."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from math import isfinite
from .rules import money

@dataclass(frozen=True)
class CorporateAction:
    day: date
    cash_per_share: float=0
    share_multiplier: float=1
    source: str=""
    payment_day: date|None=None
    listing_day: date|None=None
    record_day: date|None=None
    def __post_init__(self):
        if type(self.day) is not date or not isinstance(self.source,str) or not self.source.strip() or not isfinite(self.cash_per_share) or self.cash_per_share<0 or not isfinite(self.share_multiplier) or self.share_multiplier<1:
            raise ValueError("公司行动须有明确除权日、来源及合法金额/送转比例；缩股另需专门结算")
        if self.record_day is not None and (type(self.record_day) is not date or self.record_day>=self.day):raise ValueError("股权登记日必须早于除权日")
        for d in (self.payment_day,self.listing_day):
            if d is not None and (type(d) is not date or d<self.day):raise ValueError("到账日/上市日不能早于除权日")
    @classmethod
    def from_payload(cls,payload):
        values=dict(payload)
        for key in ("day","payment_day","listing_day","record_day"):
            if values.get(key) is not None:values[key]=date.fromisoformat(values[key])
        return cls(**values)

class SettlementBook:
    """Pending entitlements count towards NAV but cannot finance buys or be sold."""
    def __init__(self):
        self.cash=[];self.shares=[];self.records=[]
    def outstanding_shares(self,ticker):
        return sum(row["quantity"] for row in self.shares if row["symbol"]==ticker)
    def entitlement(self,ticker,event,quantity):
        if self.outstanding_shares(ticker):
            raise ValueError("前次送转股尚未上市，连续公司行动需要独立权益证据："+ticker)
        if not quantity:return
        cash=money(quantity*event.cash_per_share)
        extra=Decimal(quantity)*(Decimal(str(event.share_multiplier))-1)
        if extra!=int(extra):raise ValueError("碎股现金结算未提供："+ticker)
        entry={"symbol":ticker,"ex_day":str(event.day),"record_day":str(event.record_day) if event.record_day else None,"source":event.source}
        if cash:self.cash.append({**entry,"due":event.payment_day or event.day,"amount":cash})
        if extra:self.shares.append({**entry,"due":event.listing_day or event.day,"quantity":int(extra)})
        self.records.append({**entry,"type":"entitlement","cash_receivable":float(cash),
                             "share_receivable":int(extra),"shares_before":quantity,
                             "shares_after":quantity+int(extra) if (event.listing_day or event.day)==event.day else quantity,
                             "payment_day":str(event.payment_day or event.day),
                             "listing_day":str(event.listing_day or event.day)})
    def settle(self,day,positions):
        cash=Decimal(0)
        due=[r for r in self.cash if r["due"]<=day]
        self.cash=[r for r in self.cash if r["due"]>day]
        for r in due:
            cash+=r["amount"]
            self.records.append({"type":"cash_payment","symbol":r["symbol"],"day":str(day),
                                 "ex_day":r["ex_day"],"payment_day":str(r["due"]),
                                 "cash_credit":float(r["amount"]),"source":r["source"]})
        due=[r for r in self.shares if r["due"]<=day]
        self.shares=[r for r in self.shares if r["due"]>day]
        for r in due:
            t=r["symbol"];before=positions[t];positions[t]+=r["quantity"]
            self.records.append({"type":"share_listing","symbol":t,"day":str(day),
                                 "ex_day":r["ex_day"],"listing_day":str(r["due"]),
                                 "shares_before":before,"shares_after":positions[t],"source":r["source"]})
        return cash
    def receivable_cash(self):
        return sum((r["amount"] for r in self.cash),Decimal(0))
    def receivable_value(self,prices):
        return self.receivable_cash()+sum((r["quantity"]*money(prices[r["symbol"]]) for r in self.shares),Decimal(0))
    def summary(self):
        return {"cash_receivable":float(self.receivable_cash()),
                "shares_receivable":{t:self.outstanding_shares(t) for t in sorted({r["symbol"] for r in self.shares})}}

def validate_record_days(events,days):
    previous={b:a for a,b in zip(days,days[1:])}
    for e in events:
        if e.record_day is not None and e.day in previous and previous[e.day]!=e.record_day:
            raise ValueError("登记日与除权日前一个交易日不一致："+str(e.day))
