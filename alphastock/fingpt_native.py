"""Pinned official FinGPT multitask LoRA + Falcon base; explicit local preparation."""
from pathlib import Path
import hashlib,json,re

BASE="tiiuae/falcon-7b"
BASE_REV="ec89142b67d748a1865ea4451372db8313ada0d8"
ADAPTER="FinGPT/fingpt-mt_falcon-7b_lora"
ADAPTER_REV="69f69de456efdbed5729e797cf8991524a30f977"
ADAPTER_SHA="5ff09b168e9de46a89437825fad845fc3de0641963adf1c8d6da3a2883fd58a9"
BASE_SHARDS={"model-00001-of-00002.safetensors":"02ebbe9c76d5f574bbacc8193a21e08246905e05b8e66d21a3149fd0ead3a636",
             "model-00002-of-00002.safetensors":"b40ecba13b10a02a867975f8b6d76833e71987a49539d09e9d276ff9ef955a45"}
INSTRUCTION="What is the sentiment of this news? Please choose an answer from {negative/neutral/positive}."

def sha(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def prompt(text):
    if not isinstance(text,str) or not text.strip() or len(text)>10000:
        raise ValueError("金融文本为空或超过长度限制")
    return "Instruction: "+INSTRUCTION+"\nInput: "+text+"\nAnswer: "

def label(output):
    if not isinstance(output,str):raise ValueError("模型输出类型无效")
    m=re.fullmatch(r"\s*(negative|neutral|positive)\s*[.!]?\s*",output,re.I)
    return m.group(1).lower() if m else None

def checked_adapter(path):
    if sha(path)!=ADAPTER_SHA:raise ValueError("官方FinGPT适配器权重摘要不一致")
    import torch
    # This pinned legacy file is the sole permitted .bin; weights_only prevents
    # executing arbitrary model code. Base weights are exclusively safetensors.
    state=torch.load(path,map_location="cpu",weights_only=True)
    if not isinstance(state,dict) or not state or any(not isinstance(k,str) or not isinstance(v,torch.Tensor) or not torch.isfinite(v).all() for k,v in state.items()):
        raise ValueError("FinGPT适配器张量契约无效")
    return state

def prepare(root):
    """Explicit network operation: download only the audited public files."""
    from huggingface_hub import snapshot_download,hf_hub_download
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    base=root/"base";adapter=root/"adapter";adapter.mkdir(exist_ok=True)
    snapshot_download(BASE,revision=BASE_REV,local_dir=base,
                      allow_patterns=["config.json","generation_config.json","tokenizer.json","tokenizer_config.json","special_tokens_map.json","model*.safetensors","model.safetensors.index.json"],
                      max_workers=2)
    for name,digest in BASE_SHARDS.items():
        if sha(base/name)!=digest:raise ValueError("Falcon基础权重摘要不一致："+name)
    source=Path(hf_hub_download(ADAPTER,"adapter_model.bin",revision=ADAPTER_REV))
    config=Path(hf_hub_download(ADAPTER,"adapter_config.json",revision=ADAPTER_REV))
    state=checked_adapter(source)
    from safetensors.torch import save_file
    save_file({k:v.detach().contiguous() for k,v in state.items()},str(adapter/"adapter_model.safetensors"))
    (adapter/"adapter_config.json").write_bytes(config.read_bytes())
    # Keep original bytes for audit, but inference loads only safe tensors.
    (adapter/"upstream_adapter.bin").write_bytes(source.read_bytes())
    files={str(p.relative_to(root)):sha(p) for folder in (base,adapter) for p in sorted(folder.iterdir()) if p.is_file()}
    manifest={"base":BASE,"base_revision":BASE_REV,"adapter":ADAPTER,"adapter_revision":ADAPTER_REV,
              "adapter_upstream_sha256":ADAPTER_SHA,"files":files}
    (root/"native_fingpt.json").write_text(json.dumps(manifest,sort_keys=True),encoding="utf-8")
    return manifest

def verify(root):
    root=Path(root).resolve()
    m=json.loads((root/"native_fingpt.json").read_text())
    if (m.get("base"),m.get("base_revision"),m.get("adapter"),m.get("adapter_revision"),m.get("adapter_upstream_sha256"))!=(BASE,BASE_REV,ADAPTER,ADAPTER_REV,ADAPTER_SHA):
        raise ValueError("FinGPT固定版本不匹配")
    required={"base/"+k for k in BASE_SHARDS}|{"base/config.json","base/tokenizer.json","base/model.safetensors.index.json","adapter/adapter_config.json","adapter/adapter_model.safetensors","adapter/upstream_adapter.bin"}
    files=m["files"]
    if not required<=set(files):raise ValueError("FinGPT本地权重文件不完整")
    for name,digest in files.items():
        p=(root/name).resolve()
        if not p.is_relative_to(root) or sha(p)!=digest:raise ValueError("FinGPT本地文件摘要不一致："+name)
    for name,digest in BASE_SHARDS.items():
        if files["base/"+name]!=digest:raise ValueError("Falcon基础权重版本不匹配")
    if files["adapter/upstream_adapter.bin"]!=ADAPTER_SHA:raise ValueError("FinGPT官方原始适配器不匹配")
    return m

class NativeFinGPT:
    def __init__(self,root,device="cpu",quantize=True):
        import torch
        from transformers import AutoTokenizer,AutoModelForCausalLM,BitsAndBytesConfig
        from peft import PeftModel,get_peft_model_state_dict
        from safetensors.torch import load_file
        root=Path(root).resolve();self.manifest=verify(root);self.device=device
        # Compare converted file with the audited original before loading.
        expected=checked_adapter(root/"adapter/upstream_adapter.bin")
        safe=load_file(str(root/"adapter/adapter_model.safetensors"))
        if set(expected)!=set(safe) or any(not torch.equal(expected[k],safe[k]) for k in expected):
            raise ValueError("转换后的FinGPT适配器与上游原始张量不一致")
        cfg=json.loads((root/"adapter/adapter_config.json").read_text())
        if cfg.get("peft_type")!="LORA" or cfg.get("r")!=8 or cfg.get("lora_alpha")!=32 or cfg.get("target_modules")!=["query_key_value"]:
            raise ValueError("FinGPT适配器配置不匹配")
        self.tok=AutoTokenizer.from_pretrained(str(root/"base"),local_files_only=True,trust_remote_code=False)
        kwargs={"local_files_only":True,"trust_remote_code":False,"use_safetensors":True,
                "device_map":{"":device},"torch_dtype":torch.float32 if quantize else torch.bfloat16}
        if quantize:
            kwargs["quantization_config"]=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",bnb_4bit_compute_dtype=torch.float32)
        base=AutoModelForCausalLM.from_pretrained(str(root/"base"),**kwargs)
        self.model=PeftModel.from_pretrained(base,str(root/"adapter"),local_files_only=True,is_trainable=False)
        loaded=get_peft_model_state_dict(self.model)
        if set(loaded)!=set(expected) or any(not torch.equal(loaded[k].detach().cpu().to(expected[k].dtype),expected[k]) for k in expected):
            raise ValueError("FinGPT原生适配器未完整加载")
        self.model.eval();self.quantize=quantize
    def sentiment(self,texts,max_tokens=16):
        import torch
        if not isinstance(texts,(tuple,list)) or not 1<=len(texts)<=32 or type(max_tokens) is not int or not 1<=max_tokens<=128:raise ValueError("文本批次或生成长度无效")
        prompts=[prompt(t) for t in texts];rows=[]
        with torch.inference_mode():
            for t,p in zip(texts,prompts,strict=True):
                encoded=self.tok(p,return_tensors="pt",truncation=False)
                if encoded["input_ids"].shape[1]>2048:raise ValueError("FinGPT输入超过上下文预算")
                encoded={k:v.to(self.device) for k,v in encoded.items()}
                ids=self.model.generate(**encoded,max_new_tokens=max_tokens,do_sample=False,pad_token_id=self.tok.eos_token_id)
                out=self.tok.decode(ids[0,encoded["input_ids"].shape[1]:],skip_special_tokens=True).strip()
                rows.append({"input_sha256":hashlib.sha256(t.encode()).hexdigest(),"analysis":out,"label":label(out)})
        return {"backend":"FinGPT-native-falcon-lora","base":BASE,"base_revision":BASE_REV,"adapter":ADAPTER,
                "adapter_revision":ADAPTER_REV,"adapter_upstream_sha256":ADAPTER_SHA,"quantization":"nf4" if self.quantize else "bf16",
                "rows":rows,"warning":"原生金融语言情绪模型；中文A股语义准确率仍需独立标注验证，不作为投资概率"}
