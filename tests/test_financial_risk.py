import unittest
from datetime import date
from alphastock.financial_risk import calculate_risk
from unittest.mock import patch
from tempfile import TemporaryDirectory
from alphastock.workspace import Workspace

class FinancialRiskTests(unittest.TestCase):
    def test_independent_dates_missing_accounts_and_ratios(self):
        ticker="300750.SZ";cut="2025-03-31";period="2024-12-31"
        p={"SECUCODE":ticker,"REPORT_DATE":period,"NOTICE_DATE":"2025-03-15","TOTAL_ASSETS":100,
           "TOTAL_LIABILITIES":60,"TOTAL_EQUITY":40,"GOODWILL":10,"ACCOUNTS_RECE":20}
        previous={**p,"REPORT_DATE":"2023-12-31","NOTICE_DATE":"2024-03-15","ACCOUNTS_RECE":10,"GOODWILL":None}
        reports={"symbol":ticker,"as_of":cut,"rows":[
            {"family":f,"report_period":d,"published_date":pub,"values":v}
            for d,pub,rev in ((period,"2025-03-15",50),("2023-12-31","2024-03-15",40))
            for f,v in (("balance",{}),("profit",{"MBRevenue":rev}))]}
        filings=[{"day":pub,"title":title,"url":"https://example.test/report"}
            for pub,title in (("2025-03-15","2024年年度报告"),("2024-03-15","2023年年度报告"))]
        result=calculate_risk(ticker,cut,period,[p,previous],reports,filings)
        self.assertAlmostEqual(result["metrics"]["goodwill_assets"],.1)
        self.assertAlmostEqual(result["metrics"]["receivables_growth_minus_revenue_growth"],.75)
        self.assertIsNone(result["metrics"]["current_ratio"])
        self.assertFalse(result["pit_is_exact"])
        self.assertTrue(all(x["published_date"]<=cut and len(x["evidence_id"])==64 for x in result["rows"]))
        with self.assertRaises(ValueError):calculate_risk(ticker,cut,period,[{**p,"NOTICE_DATE":"2025-04-01"}],reports,filings)
        with self.assertRaises(ValueError):calculate_risk(ticker,cut,period,[p],reports,[])
        with TemporaryDirectory() as tmp:
            w=Workspace(tmp)
            with patch("alphastock.financial_risk.financial_risk",return_value=result):
                out=w.dispatch("financial-risk",{"ticker":ticker,"as_of":cut,"period":period})
            page=w.dispatch("evidence-window",{"digest":out["evidence_digest"],"section":"rows"})
            self.assertEqual([x["record"] for x in page["rows"]],result["rows"])
