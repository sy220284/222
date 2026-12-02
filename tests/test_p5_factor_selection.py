import unittest
from importlib.util import find_spec
from alphastock.factor_selection import select_diverse

@unittest.skipUnless(find_spec("pandas") and find_spec("numpy"),"optional technical dependencies")
class TestFactorSelection(unittest.TestCase):
    def test_redundant_and_negative_excluded(self):
        def rows(fn):
            return [{"trade_date":str(d),"symbol":str(i),"value":fn(i,d)}
                    for d in range(12) for i in range(30)]
        panels={"a":rows(lambda i,d:i),"b":rows(lambda i,d:-i),
                "c":rows(lambda i,d:(i*17)%31),"bad":rows(lambda i,d:i*i)}
        candidates=[{"expression":k,"selection_rank_ic":v} for k,v in (("a",.3),("b",.2),("c",.1),("bad",-.1))]
        selected,audit=select_diverse(candidates,panels,3)
        self.assertEqual([r["expression"] for r in selected],["a","c"])
        self.assertEqual(audit["audit"][1]["reason"],"redundant")
        self.assertEqual(audit["audit"][-1]["reason"],"nonpositive_selection_rank_ic")
    def test_unknown_overlap_is_not_diversity(self):
        panels={"a":[{"trade_date":str(d),"symbol":str(i),"value":i}
                     for d in range(12) for i in range(20)],
                "b":[{"trade_date":str(d),"symbol":str(i+50),"value":i}
                     for d in range(12) for i in range(20)]}
        c=[{"expression":"a","selection_rank_ic":.3},{"expression":"b","selection_rank_ic":.2}]
        selected,audit=select_diverse(c,panels,2)
        self.assertEqual(len(selected),1)
        self.assertEqual(audit["audit"][1]["reason"],"insufficient_overlap")
