import tempfile,unittest
from alphastock.model_center import ModelCenter

class ModelCenterTests(unittest.TestCase):
    def test_lazy_process_switch_and_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            center=ModelCenter(tmp,tmp)
            try:
                self.assertIsNone(center.status()["resident_model"])
                self.assertEqual(center.inspect("kronos")["load_count"],0)
                first=center.proc
                self.assertEqual(center.inspect("kronos")["load_count"],0)
                self.assertIs(center.proc,first)
                self.assertEqual(center.inspect("fingpt")["model"],"fingpt")
                self.assertIsNotNone(first.poll())
                self.assertEqual(center.status()["max_resident_models"],1)
                with self.assertRaises(RuntimeError):center._call("fingpt",{"action":"invalid"},10)
                self.assertIsNone(center.proc)
            finally:center.close()
