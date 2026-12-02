import unittest
from alphastock.fingpt_native import prompt,label

class TestNativeFinGPT(unittest.TestCase):
    def test_prompt_and_strict_classification(self):
        self.assertTrue(prompt("company reports profit").endswith("Answer: "))
        self.assertEqual(label(" Positive."),"positive")
        self.assertEqual(label("neutral"),"neutral")
        self.assertIsNone(label("not positive"))
        self.assertIsNone(label("positive and negative"))
        with self.assertRaises(ValueError):prompt("")
