import json,os,tempfile,unittest
from unittest.mock import patch,MagicMock
from alphastock import deepseek
from alphastock.research import synthesize_deepseek
from alphastock.model_config import status
from alphastock.workspace import Workspace
from alphastock.mcp import dispatch

def reply(out,finish="stop",model="deepseek-flash"):
    return json.dumps({"id":"fixture","model":model,"choices":[{"finish_reason":finish,"message":{"content":json.dumps(out),"reasoning_content":"not archived"}}],"usage":{"prompt_tokens":10,"completion_tokens":20,"total_tokens":30}}).encode()

class TestModelPolicy(unittest.TestCase):
    def response(self,raw):
        mock=MagicMock()
        mock.return_value.open.return_value.__enter__.return_value.read.return_value=raw
        return mock

    def test_key_only_and_strict_cloud_receipt(self):
        response=self.response(reply({"claims":[{"text":"分析","evidence_ids":["price"]}],"risks":[],"missing":[]}))
        with patch.dict(os.environ,{"DEEPSEEK_API_KEY":"fixture-secret"}),patch("alphastock.deepseek.build_opener",response):
            result=synthesize_deepseek({"evidence":{"price":123}})
            req=response.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,deepseek.ENDPOINT)
            self.assertEqual(req.get_header("Authorization"),"Bearer fixture-secret")
            body=json.loads(req.data)
            self.assertEqual(body["model"],"deepseek-flash")
            self.assertEqual(body["thinking"],{"type":"disabled"})
            self.assertNotIn("fixture-secret",json.dumps(result))
            self.assertNotIn("reasoning_content",json.dumps(result))
            self.assertEqual(result["cloud_receipt"]["usage"]["total_tokens"],30)

    def test_invalid_response_fails(self):
        good={"claims":[{"text":"分析","evidence_ids":["missing"]}],"risks":[],"missing":[]}
        for raw in (reply(good),reply(good,finish="length"),reply([]),b'{"choices":[]}',b'{"a":1,"a":2}'):
            with patch.dict(os.environ,{"DEEPSEEK_API_KEY":"fixture-secret"}),patch("alphastock.deepseek.build_opener",self.response(raw)):
                with self.assertRaises(ValueError):synthesize_deepseek({"evidence":{"price":123}})

    def test_text_classification_preserves_ids_and_deep_mode(self):
        raw=reply({"rows":[{"id":"1","label":"negative","reason":"亏损"},{"id":"0","label":"positive","reason":"盈利"}]},model="deepseek-v4-pro")
        response=self.response(raw)
        with patch.dict(os.environ,{"DEEPSEEK_API_KEY":"fixture-secret"}),patch("alphastock.deepseek.build_opener",response):
            out=deepseek.sentiment(["盈利","亏损"],"deep")
            self.assertEqual([r["id"] for r in out["rows"]],["0","1"])
            self.assertEqual(out["rows"][0]["label"],"positive")
            body=json.loads(response.return_value.open.call_args.args[0].data)
            self.assertEqual(body["model"],"deepseek-v4-pro")
            self.assertEqual(body["thinking"]["type"],"enabled")
            self.assertEqual(body["reasoning_effort"],"high")

    def test_no_key_base_and_agent_opt_in(self):
        with patch.dict(os.environ,{"DEEPSEEK_API_KEY":""}),tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(status()["models"][0]["key_configured"])
            w=Workspace(tmp)
            self.assertFalse(w.dispatch("model-status",{})["base_requires_model"])
            self.assertEqual(w.dispatch("catalog",{}),[])
            with self.assertRaises(ValueError):deepseek.sentiment(["新闻"])
            req={"id":1,"method":"tools/list"}
            self.assertNotIn("deepseek-research",[x["name"] for x in dispatch(w,req)["result"]["tools"]])
            w2=Workspace(tmp,allow_cloud_mcp=True)
            self.assertIn("deepseek-research",[x["name"] for x in dispatch(w2,req)["result"]["tools"]])
            result=dispatch(w2,{"id":2,"method":"tools/call","params":{"name":"deepseek-text","arguments":{"texts":["新闻"]}}})
            self.assertTrue(result["result"]["isError"])

    def test_status_does_not_return_secret(self):
        with patch.dict(os.environ,{"DEEPSEEK_API_KEY":"fixture-secret"}):
            out=status()
            self.assertTrue(out["models"][0]["key_configured"])
            self.assertNotIn("fixture-secret",json.dumps(out))

    def test_archived_prediction_fusion_uses_same_snapshot(self):
        from dataclasses import replace
        from test_providers_learning import sample
        s=sample("600519.SH")
        with tempfile.TemporaryDirectory() as tmp:
            w=Workspace(tmp,{s.ticker:s})
            predicted=w.dispatch("forecast",{"ticker":s.ticker,"horizon":5})
            args={"ticker":s.ticker,"prediction_run_ids":[predicted["run_id"]]}
            out=w.dispatch("research",args)
            evidence=out["evidence"]["prediction_"+str(predicted["run_id"])]
            self.assertEqual(evidence["prediction"]["lower"],predicted["lower"])
            self.assertEqual(evidence["prediction"]["horizon"],5)
            with self.assertRaises(ValueError):w.dispatch("research",{**args,"as_of":str(s.bars[-2].day)})
            with self.assertRaises(ValueError):w.dispatch("research",{**args,"prediction_run_ids":[predicted["run_id"]]*2})
            with self.assertRaises(ValueError):w.dispatch("research",{**args,"prediction_run_ids":[out["run_id"]]})
            changed=replace(s,bars=(*s.bars[:-1],replace(s.bars[-1],volume=s.bars[-1].volume+1)))
            w.save([changed])
            with self.assertRaises(ValueError):w.dispatch("research",args)
