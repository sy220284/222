import unittest,sqlite3
from datetime import date,timedelta
from alphastock.domain import Bar,Series
from alphastock.providers import daily,flows
from alphastock.evidence import connect,store,load,series_payload
from alphastock.learning import dataset,_split,features

class Frame:
    def __init__(self,rows):
        self.rows=rows;self.empty=not rows;self.columns=list(rows[0]) if rows else []
    def to_dict(self,kind): return self.rows
class Fake:
    __version__="fixture"
    def stock_zh_a_hist_em(self,**kwargs):
        return Frame([{"日期":"2024-01-02","股票代码":"600519","开盘":10,"最高":11,"最低":9,"收盘":10.5,"成交量":20,"成交额":21000}])
    def stock_fund_flow_individual_hist_em(self,**kwargs):
        return Frame([{"日期":"2024-01-02","主力净流入-净额":10,"超大单净流入-净额":6,"大单净流入-净额":4,"中单净流入-净额":-2,"小单净流入-净额":-8}])

def sample(code,offset=0):
    bars=[]
    for i in range(260):
        p=10+i*.02+((i+offset)%9)*.04
        bars.append(Bar(date(2022,1,1)+timedelta(days=i),p,p*1.01,p*.99,p,100+i%13))
    return Series(code,"hfq",bars[-1].day,"fixture",tuple(bars))

class TestProviderLearning(unittest.TestCase):
    def test_provider_units(self):
        s=daily("600519.SH","hfq",date(2024,1,1),date(2024,1,2),Fake())
        self.assertEqual(s.bars[0].volume,2000)
        f=flows("600519.SH",date(2024,1,1),date(2024,1,2),Fake())
        self.assertEqual(f["totals"]["main_net_cny"],10)
    def test_evidence(self):
        s=sample("600519.SH");db=connect(":memory:")
        try:
            d=store(db,"series",series_payload(s))
            self.assertEqual(d,store(db,"series",series_payload(s)))
            self.assertEqual(load(db,d)["value"]["ticker"],s.ticker)
            with self.assertRaises(sqlite3.IntegrityError): db.execute("DELETE FROM evidence")
        finally: db.close()
    def test_purged_split(self):
        s=sample("600519.SH")
        rows=dataset([s],5);a,b,c=_split(rows,s.bars[119].day,s.bars[179].day,s.as_of)
        self.assertLess(max(r["label_end"] for r in a),min(r["day"] for r in b))
        self.assertLess(max(r["label_end"] for r in b),min(r["day"] for r in c))
        x=features(s.prefix(s.bars[150].day))[-1][2]
        self.assertEqual(x,features(s)[90][2])
