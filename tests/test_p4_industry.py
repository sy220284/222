import unittest
from alphastock.industry_chain import detect_tags
class IndustryTests(unittest.TestCase):
    def test_strong_and_weak(self):
        self.assertIn("ai_compute",detect_tags(["光模块"]))
        self.assertNotIn("ai_compute",detect_tags(["通信设备"]))
        self.assertIn("ai_compute",detect_tags(["通信设备"],["730201"]))
