"""Explicit full 1962-row StockB benchmark (authorized local file; no raw text export)."""
import argparse,json
from pathlib import Path
from alphastock.text_validation import read_stockb,evaluate

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dataset",required=True)
    p.add_argument("--sha256",required=True,help="previously frozen SHA256 of authorized test.json")
    p.add_argument("--backend",required=True,choices=["fingpt","deepseek-fast","deepseek-deep"])
    p.add_argument("--model-dir")
    p.add_argument("--allow-cloud",action="store_true",help="explicitly authorize sending all texts and incurring API fees")
    p.add_argument("--output",required=True)
    args=p.parse_args()
    rows=read_stockb(Path(args.dataset).read_bytes(),args.sha256)
    if args.backend=="fingpt":
        if not args.model_dir:p.error("需要已准备的FinGPT模型目录")
        from alphastock.fingpt_native import NativeFinGPT
        model=NativeFinGPT(args.model_dir)
        predict=model.sentiment
        identity={k:model.manifest[k] for k in ("base","base_revision","adapter","adapter_revision")}
        identity["quantization"]="nf4" if model.quantize else "bf16"
    else:
        if not args.allow_cloud:p.error("云端全量评估需要--allow-cloud明确授权，并确认数据许可")
        from alphastock.deepseek import sentiment,MODES
        mode=args.backend.split("-",1)[1]
        predict=lambda texts:sentiment(texts,mode)
        identity={"requested_model":MODES[mode][0],"mode":mode}
    out=evaluate(rows,predict)
    out.update(dataset="TheFinAI/zh-stockb:test",dataset_sha256=args.sha256,backend=args.backend,identity=identity,
               source="https://huggingface.co/datasets/TheFinAI/zh-stockb")
    path=Path(args.output)
    with path.open("x",encoding="utf-8") as f:json.dump(out,f,ensure_ascii=False,allow_nan=False)
    print(json.dumps({k:v for k,v in out.items() if k not in ("rows","cloud_receipts")},ensure_ascii=False,allow_nan=False))

if __name__=="__main__":main()
