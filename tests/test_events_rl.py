import unittest
from datetime import date
from importlib.util import find_spec
from dataclasses import replace
from alphastock.events import event_study,rotation
from alphastock.domain import Series
from test_providers_learning import sample

class TestEvents(unittest.TestCase):
    def test_event_after_publication(self):
        s=sample("600519.SH");b=sample("000001.SZ",2)
        r=event_study(s,b,[{"published_at":"2022-03-01T18:00:00+08:00","source":"fixture","title":"event"}])
        self.assertEqual(r["events"][0]["first_session"],"2022-03-02")
        self.assertEqual(r["events"][0]["windows"]["1"]["end"],"2022-03-02")
    def test_rotation(self):
        s=sample("600519.SH")
        r=rotation({"industry":[{"day":b.day.isoformat(),"close":b.close} for b in s.bars]},s.as_of.isoformat())
        self.assertEqual(r["rows"][0]["sector"],"industry")

@unittest.skipUnless(find_spec("stable_baselines3"),"optional RL dependencies not installed")
class TestRL(unittest.TestCase):
    def test_ppo(self):
        from alphastock.rl import experiment
        s=sample("600519.SH")
        raw=Series(s.ticker,"raw",s.as_of,"fixture",tuple(replace(b,suspended=False,limit_up=b.open*1.1,limit_down=b.open*.9) for b in s.bars))
        r=experiment(raw,s,s.bars[159].day,s.as_of,steps=128)
        self.assertEqual(r["algorithm"],"PPO")
        self.assertEqual(r["actual_steps"],128)
        self.assertTrue(all(d["decision_date"]>r["train_end"] for d in r["decisions"]))
        self.assertIn("buy_hold_return",r["baseline"])
