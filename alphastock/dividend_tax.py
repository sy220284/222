"""FIFO tax simulation for ordinary freely traded individual mainland cash dividends."""
from dataclasses import dataclass,field
from datetime import date
from calendar import monthrange
from decimal import Decimal
from .rules import money

POLICY_START=date(2015,9,8)
def anniversary(day,months):
    y,m=divmod(day.year*12+day.month-1+months,12);m+=1
    return date(y,m,min(day.day,monthrange(y,m)[1]))
def rate(acquired,sold):
    if sold<acquired:raise ValueError("卖出日期早于取得")
    if sold<=anniversary(acquired,1):return Decimal(".20")
    if sold<=anniversary(acquired,12):return Decimal(".10")
    return Decimal(0)
@dataclass
class Lot:
    acquired:date
    shares:int
    claims:list=field(default_factory=list)
class DividendTaxBook:
    def __init__(self,mode="gross"):
        if mode not in ("gross","cn_personal_cash_dividend"):raise ValueError("未知股息税收口径")
        self.mode=mode;self.lots={};self.records=[];self.paid=Decimal(0)
    def validate_event(self,ticker,event):
        if self.mode=="gross":return
        if ticker.endswith(".BJ") or event.share_multiplier!=1:
            raise ValueError("北交所及送转股税基需独立证据；当前仅沪深现金股息")
        if event.cash_per_share and (event.record_day is None or event.record_day<POLICY_START):
            raise ValueError("个人现金股息税需要2015-09-08起明确登记日")
    def buy(self,ticker,day,q):
        if self.mode=="gross":return
        lots=self.lots.setdefault(ticker,[])
        if lots and lots[-1].acquired==day and not lots[-1].claims:lots[-1].shares+=q
        else:lots.append(Lot(day,q))
    def entitlement(self,ticker,event,quantity):
        self.validate_event(ticker,event)
        if self.mode=="gross" or not event.cash_per_share:return
        lots=self.lots.get(ticker,[])
        if sum(x.shares for x in lots)!=quantity:raise ValueError("权益与FIFO持仓不一致")
        for lot in lots:lot.claims.append(Decimal(str(event.cash_per_share)))
    def _plan(self,ticker,day,q):
        if self.mode=="gross":return [],Decimal(0)
        out=[];remain=q;total=Decimal(0)
        for lot in self.lots.get(ticker,[]):
            n=min(remain,lot.shares)
            if n<=0:break
            r=rate(lot.acquired,day);base=sum(lot.claims,Decimal(0))*n
            out.append((lot,n,base,r,base*r));total+=base*r;remain-=n
        if remain:raise ValueError("FIFO可卖持仓不足")
        return out,money(total)
    def quote(self,ticker,day,q):return self._plan(ticker,day,q)[1]
    def sell(self,ticker,day,q):
        plan,total=self._plan(ticker,day,q)
        for lot,n,base,r,amount in plan:
            lot.shares-=n
            if base:self.records.append({"symbol":ticker,"sale_day":str(day),"acquired":str(lot.acquired),"shares":n,"dividend_tax_base":float(base),"rate":float(r),"unrounded_tax":float(amount)})
        if self.mode!="gross":self.lots[ticker]=[l for l in self.lots.get(ticker,[]) if l.shares]
        self.paid+=total;return total
    def summary(self):
        return {"dividend_tax_mode":self.mode,"dividend_tax_paid":float(self.paid),"dividend_tax_records":self.records}
