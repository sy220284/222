import unittest
from alphastock.model_registry import admission

class TestAdmission(unittest.TestCase):
    def test_actual_below_baseline(self):
        report={"test":{"mae":.024677,"baseline_mae":.024013,"direction_accuracy":.490104,"ic":.074,"interval_coverage":.953},"split":{"test_samples":1920}}
        r=admission(report)
        self.assertEqual(r["status"],"rejected")
        self.assertFalse(r["production_allowed"])
    def test_candidate_not_production(self):
        report={"test":{"mae":.02,"baseline_mae":.03,"direction_accuracy":.6,"ic":.1,"interval_coverage":.9},"split":{"test_samples":500}}
        self.assertEqual(admission(report)["status"],"candidate_only")
        self.assertFalse(admission(report)["production_allowed"])
