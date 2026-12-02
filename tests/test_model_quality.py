import unittest,json,hashlib
from alphastock.text_validation import read_stockb,evaluate
from alphastock.model_quality import KRONOS_ASSESSMENT,kronos_quality

class TestValidation(unittest.TestCase):
    def test_exact_frozen_dataset_and_labels(self):
        rows=[{"id":str(i),"text":"测试"+str(i),"choices":["消极","中性","积极"],
               "answer":["消极","中性","积极"][i%3],"gold":i%3} for i in range(1962)]
        raw=json.dumps(rows,ensure_ascii=False).encode()
        sha=hashlib.sha256(raw).hexdigest()
        self.assertEqual(len(read_stockb(raw,sha)),1962)
        with self.assertRaises(ValueError):read_stockb(raw,"0"*64)
        rows[-1]["gold"]=0
        bad=json.dumps(rows,ensure_ascii=False).encode()
        with self.assertRaises(ValueError):read_stockb(bad,hashlib.sha256(bad).hexdigest())
    def test_scores_and_no_reference_leak(self):
        rows=[{"id":"a","text":"文本A","label":"negative"},{"id":"b","text":"文本B","label":"neutral"},{"id":"c","text":"文本C","label":"positive"}]
        def predict(texts):
            self.assertEqual(texts,["文本A","文本B","文本C"])
            return {"rows":[{"input_sha256":hashlib.sha256(t.encode()).hexdigest(),"label":v} for t,v in zip(texts,["negative",None,"negative"])]}
        result=evaluate(rows,predict)
        self.assertEqual(result["accuracy"],1/3)
        self.assertEqual(result["invalid_outputs"],1)
        self.assertAlmostEqual(result["macro_f1"],2/9)
        self.assertFalse(result["production_allowed"])
        def wrong(texts):
            return {"rows":[{"input_sha256":"wrong","label":"negative"} for _ in texts]}
        with self.assertRaises(ValueError):evaluate(rows,wrong)
    def test_version_specific_quality(self):
        q=kronos_quality(KRONOS_ASSESSMENT["revisions"])
        self.assertEqual(q["status"],"research_only_underperformed")
        self.assertFalse(q["beats_both_point_baselines"])
        q["summary"].clear()
        self.assertTrue(kronos_quality(KRONOS_ASSESSMENT["revisions"])["summary"])
        self.assertEqual(kronos_quality({"model":"unknown"})["status"],"unverified_revision")
