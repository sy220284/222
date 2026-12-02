"""Fixed four-day, two-board real minute optimization acceptance."""
import argparse,json
from pathlib import Path
from datetime import date
from alphastock.workspace import Workspace
from alphastock.mcp import dispatch
from probe_ranked_minute import load_verified_minutes,STRATEGY

DAYS=[date(2024,3,i) for i in (26,27,28,29)]

def main():
    p=argparse.ArgumentParser();p.add_argument("--checkpoint",required=True,type=Path);a=p.parse_args()
    bars,coverage=load_verified_minutes(a.checkpoint,DAYS)
    baseline={"quantity":200}
    payload={"bars":bars,"strategy":baseline,"parameters":{"participation":.05,"slippage":0},
             "optimization":{"sessions":list(map(str,DAYS)),"train":2,"test":1,"holdout":1,
                             "candidates":[baseline,STRATEGY]}}
    w=Workspace(a.checkpoint/"optimization-workspace")
    out=w.dispatch("minute-strategy",payload)
    reply=dispatch(w,{"id":1,"method":"tools/call","params":{"name":"minute-strategy","arguments":payload}})["result"]
    if reply["isError"] or json.loads(reply["content"][0]["text"])["evidence_digest"]!=out["evidence_digest"]:
        raise ValueError("真实分钟优化双入口摘要不一致")
    if len(bars)!=1920 or len(out["folds"])!=1 or not out["final_holdout"]:
        raise ValueError("固定分钟优化样本或独立留出未完整运行")
    for fold in out["folds"]+[out["final_holdout"]]:
        if not fold["strategy"]["fills"] or not fold["baseline"]["fills"]:
            raise ValueError("真实分钟优化未形成可核验模拟成交")
        for result in (fold["strategy"],fold["baseline"]):
            times={s["order_id"]:s["known_at"] for s in result["signals"]}
            if any(times[f["id"]]>=f["time"] or f["fee"]<=0 for f in result["fills"]):
                raise ValueError("分钟优化违反信号时点或费用")
    report={"coverage":coverage,"bars":len(bars),"result":out,"production_allowed":False}
    (a.checkpoint/"optimization-report.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps({"bars":len(bars),"symbols":out["symbols"],"digest":out["evidence_digest"],
                      "folds":[{k:v for k,v in f.items() if k not in ("strategy","baseline")} for f in out["folds"]],
                      "holdout":{k:v for k,v in out["final_holdout"].items() if k not in ("strategy","baseline")},
                      "limit_source":"ordinary_rule_inferred"},ensure_ascii=False,allow_nan=False),flush=True)
if __name__=="__main__":main()
