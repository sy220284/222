"""Evaluate the already frozen P5 model from its local checkpoint, never retrain."""
import argparse,json,os
from contextlib import closing
from alphastock import evidence
from pathlib import Path
from alphastock.data import CNEquity
from alphastock.model_registry import load
from alphastock.p5_cost import evaluate_lake
from probe_p5_dated import load_inputs

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--checkpoint",required=True)
    args=parser.parse_args();root=Path(args.checkpoint).resolve()
    url=os.environ.get("CNE_URL")
    if not url:raise RuntimeError("需要配置真实CNEquity数据湖CNE_URL（如需鉴权使用CNE_TOKEN）")
    old=json.loads((root/"report.json").read_text())
    model,report=load(root/"models",old["model_id"])
    calendar,snapshots,universe=load_inputs(root,offline=True)
    def archive(value):
        with closing(evidence.connect(root/"cost-evidence.sqlite3")) as db:return evidence.store(db,"p5_execution_evidence",value)
    result=evaluate_lake(CNEquity(url,os.environ.get("CNE_TOKEN")),model,report,universe,snapshots,calendar,archive=archive)
    result={"model_id":old["model_id"],"evaluation":result}
    (root/"cost-report.json").write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    e=result["evaluation"]
    print(json.dumps({"model_id":old["model_id"],"strategy_return":e["strategy"]["net_return"],
                      "baseline_return":e["equal_weight_baseline"]["net_return"],"net_excess_return":e["net_excess_return"],
                      "admission":e["model_admission_after_cost"],"symbols":len(e["execution_evidence"]["symbols"])},ensure_ascii=False),flush=True)

if __name__=="__main__":main()
