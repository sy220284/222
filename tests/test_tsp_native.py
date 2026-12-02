import os
import tempfile
import unittest
from datetime import date, datetime, UTC
from pathlib import Path
from unittest.mock import patch

from alphastock.workspace import Workspace
from alphastock.contracts import invoke, tools_for

class NativeTiveloBoundaryTests(unittest.TestCase):
    def test_explicit_config_and_permission(self):
        with tempfile.TemporaryDirectory() as root:
            w = Workspace(root)
            self.assertIn("tsp-native-snapshot", {x["name"] for x in tools_for(w, desktop=True)})
            self.assertNotIn("tsp-native-snapshot", {x["name"] for x in tools_for(w)})
            args = dict(snapshot_id="a"*64, instrument_id="security-1", ticker="600519.SH",
                        basis="raw", start="2025-01-02", as_of="2025-01-02")
            with patch.dict(os.environ, {"ALPHASTOCK_TIVELO_ROOT": ""}):
                with self.assertRaisesRegex(ValueError, "尚未配置"):
                    invoke(w, "tsp-native-snapshot", args, desktop=True)

try:
    import tivelo_data
    import tivelo_contracts
except ModuleNotFoundError:
    tivelo_data = None

@unittest.skipUnless(tivelo_data is not None, "optional native Tivelo packages")
class NativeTiveloIntegrationTests(unittest.TestCase):
    def test_native_publish_read_and_workspace_activation(self):
        import runpy
        from tivelo_contracts.data import Bar, Instrument
        from tivelo_data import DataEngine
        from tivelo_data.providers import FixedSourceResolver, SyncRequest
        from alphastock import evidence
        source = Path(__file__).resolve().parents[1] / "upstream/tick-stock-panel/packages/tivelo-data/tests/conftest.py"
        provider_class = runpy.run_path(str(source))["MemoryProvider"]
        day = date(2025,1,2)
        bar = Bar(instrument_id="security-1", timeframe="1d", bar_start="2025-01-02T01:30:00Z",
                  bar_end="2025-01-02T07:00:00Z", trading_date=day, session_id="cn.synthetic.day",
                  open="10", high="12", low="9", close="11", volume="1000", quantity_unit="share",
                  quote_currency="CNY", turnover="11000", price_basis="raw",
                  available_at="2025-01-02T07:00:00Z", ingested_at="2025-01-02T07:01:00Z",
                  source_id="fixture", revision_id="r1")
        instrument = Instrument(instrument_id="security-1", venue_id="SSE", market_id="cn.equity",
                                asset_class="equity", instrument_type="stock", display_symbol="600519.SH",
                                name="fixture", quote_currency="CNY", settlement_currency="CNY",
                                calendar_id="cn.synthetic", timezone="Asia/Shanghai",
                                listing_date={"state":"known","value":"2001-08-27"},
                                delisting_date={"state":"not_yet"}, tradable=True, spec_revision="r1",
                                valid_from="2024-01-01T00:00:00Z", available_at="2024-01-01T00:00:00Z",
                                source_id="fixture", revision_id="r1")
        with tempfile.TemporaryDirectory() as tmp:
            lake = Path(tmp) / "tivelo"
            versions = []
            for kind, record in (("bar",bar),("instrument",instrument)):
                provider = provider_class((record,),record_type=kind)
                engine = DataEngine(lake, FixedSourceResolver(provider, "a"*64))
                req = SyncRequest(dataset_id=kind,record_type=kind,market_id="cn.equity",
                                  asset_class="equity",instrument_ids=("security-1",),
                                  start=datetime(2025,1,1,tzinfo=UTC),end=datetime(2025,2,1,tzinfo=UTC),
                                  timeframe="1d" if kind=="bar" else None,
                                  price_basis="raw" if kind=="bar" else None)
                plan = engine.plan_sync(req)
                candidate = engine.sync(plan)
                versions.append(engine.publish(candidate).version_id)
            snap = engine.create_snapshot(tuple(versions))
            w = Workspace(Path(tmp)/"alpha", allow_data_mcp=True)
            args = dict(snapshot_id=snap.snapshot_id,instrument_id="security-1",ticker="600519.SH",
                        basis="raw",start=str(day),as_of=str(day))
            with patch.dict(os.environ,{"ALPHASTOCK_TIVELO_ROOT":str(lake)}),patch("alphastock.providers.calendar",return_value=[day]):
                first=invoke(w,"tsp-native-snapshot",args,desktop=True)
                self.assertFalse(first["activated"])
                self.assertTrue(first["eligible_for_activation"])
                self.assertEqual(w.catalog(),[])
                with self.assertRaisesRegex(ValueError,"身份"):
                    invoke(w,"tsp-native-snapshot",{**args,"ticker":"000001.SZ","activate":True})
                result=invoke(w,"tsp-native-snapshot",{**args,"activate":True})
                self.assertTrue(result["activated"])
                self.assertEqual(w.datasets()[("600519.SH","raw")].bars[0].close,11)
                self.assertEqual(result["native_evidence_digest"],first["native_evidence_digest"])
                self.assertEqual(result["execution_evidence"],"not_supplied")
                from contextlib import closing
                with closing(evidence.connect(w.path)) as db:
                    receipt=evidence.load(db,result["native_evidence_digest"])["value"]
                    self.assertEqual(receipt["snapshot"]["snapshot_id"],snap.snapshot_id)
                    self.assertEqual(receipt["rows"][0]["source_id"],"fixture")
                with patch("alphastock.providers.calendar",return_value=[day,date(2025,1,3)]):
                    with self.assertRaisesRegex(ValueError,"交易日历越界"):
                        invoke(w,"tsp-native-snapshot",{**args,"activate":True})
