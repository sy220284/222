"""Real public FinGPT weights; no tiny/random model substitution."""
import argparse,json
from alphastock.fingpt_native import NativeFinGPT,prepare
parser=argparse.ArgumentParser()
parser.add_argument("--directory",required=True)
parser.add_argument("--prepare",action="store_true")
parser.add_argument("--device",default="cpu")
parser.add_argument("--bf16",action="store_true")
a=parser.parse_args()
if a.prepare:prepare(a.directory)
model=NativeFinGPT(a.directory,device=a.device,quantize=not a.bf16)
texts=["Glaxo's ViiV Healthcare Signs China Manufacturing Deal With Desano",
       "The company reported a significant decline in annual net profit.",
       "The board of directors will meet next Tuesday.",
       "公司公告年度归母净利润同比大幅增长。",
       "公司公告年度归母净利润同比下降。"]
report=model.sentiment(texts)
assert report["backend"]=="FinGPT-native-falcon-lora"
assert len(report["rows"])==len(texts) and all(row["analysis"] for row in report["rows"])
assert all(row["label"] in ("positive","negative","neutral") for row in report["rows"][:3]),"Native sentiment contract not satisfied"
print(json.dumps(report,ensure_ascii=False),flush=True)
