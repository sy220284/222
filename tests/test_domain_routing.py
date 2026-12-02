import tempfile,unittest
from alphastock.workspace import Workspace
from alphastock import domain_router,series_store
from alphastock.contracts import tools_for
from test_workbench import sample

class DomainRoutingTests(unittest.TestCase):
    def test_public_contract_has_exactly_one_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            immediate={"catalog","task-submit","task-list","task-events","task-status","task-cancel","task-resume","history","run-detail","evidence-window","storage-status","storage-migrate","daily-window","model-status"}
            actual={t["name"] for t in tools_for(w,desktop=True)}
            layers=[immediate,series_store.LOCAL_ACTIONS,*[d.ACTIONS for d in domain_router.DOMAINS]]
            self.assertEqual(actual,set().union(*layers))
            self.assertEqual(len(actual),sum(map(len,layers)))
            self.assertEqual(set(domain_router.ROUTES),set().union(*layers[2:]))

    def test_domains_preserve_existing_public_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            w.save([sample("600519.SH","hfq")])
            self.assertEqual(w.dispatch("analyze",{"ticker":"600519.SH"})["symbol"],"600519.SH")
            self.assertEqual(w.dispatch("models",{}),[])
            self.assertEqual(w.dispatch("predictions",{})["records"],[])
            with self.assertRaisesRegex(ValueError,"启动时尚未配置"):
                w.dispatch("lake-dataset",{"dataset":"test","tickers":["600519.SH"],"start":"2024-01-01","as_of":"2024-01-02"})
            with self.assertRaises(ValueError):w.dispatch("unknown",{})
