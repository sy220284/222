import tempfile,unittest
from unittest.mock import patch
from datetime import date
from alphastock.workspace import Workspace

class TestHistoricalWorkspaceSession(unittest.TestCase):
    def test_batch_members_share_connection_and_receipt(self):
        days=["2024-01-02","2024-01-03"]
        names=["600519.SH","600036.SH"]
        def members(index,day,*,session):
            self.assertIs(session,ctx)
            return {"index":index,"as_of":str(day),"effective_date":str(day),
                    "members":names,"expected_count":len(names),"source":"fixture"}
        with tempfile.TemporaryDirectory() as root:
            w=Workspace(root)
            with patch("alphastock.baostock_session.BaoStockSession") as make,patch("alphastock.universe.baostock_members",side_effect=members) as fetch:
                ctx=make.return_value.__enter__.return_value
                out=w.dispatch("historical-universe",{"provider":"baostock","index":"000016.SH","dates":days})
                self.assertEqual(make.call_count,1)
                self.assertEqual(fetch.call_count,2)
                self.assertEqual([r["as_of"] for r in out["snapshots"]],days)
                self.assertEqual(w.dispatch("run-detail",{"id":out["run_id"]})["status"],"completed")
