import unittest
from importlib.util import find_spec
from alphastock.minute_strategy import _features,_previous_closes
from test_minute_factor import bar

@unittest.skipUnless(find_spec("polars"),"requires intraday extra")
class TestMinuteReference(unittest.TestCase):
    def test_dated_reference_uses_upstream_feature(self):
        days=["2024-01-02","2024-01-03"]
        bars=[bar(d,"09:30","09:31") for d in days]
        rows=[{"symbol":b.ticker,"trade_date":d,"reference":v,"known_at":d+"T09:25:00+08:00","source":"fixture"} for b,d,v in zip(bars,days,[8,12])]
        refs=_previous_closes(rows,bars)
        results=list(_features(bars,refs))
        self.assertAlmostEqual(results[0]["pct_vs_prev_close"],bars[0].close/8-1)
        self.assertAlmostEqual(results[1]["pct_vs_prev_close"],bars[1].close/12-1)
        rows[0]["known_at"]=days[0]+"T09:31:00+08:00"
        with self.assertRaises(ValueError):
            _previous_closes(rows,bars)
