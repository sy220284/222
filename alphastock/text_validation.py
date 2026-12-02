"""Independent labelled financial-text benchmark; local dataset and explicit use only."""
import hashlib,re
from collections import Counter
from statistics import mean
from .provenance import loads

LABELS=("negative","neutral","positive")
ALIASES={"消极":"negative","负面":"negative","中性":"neutral","积极":"positive","正面":"positive",**{k:k for k in LABELS}}

def read_stockb(raw,expected_sha256):
    """Read the original ICE-PIXIU StockB test export after authorized download.
    Never send its reference answers to any model. Require exact file fingerprint.
    """
    digest=hashlib.sha256(raw).hexdigest()
    if not isinstance(expected_sha256,str) or not re.fullmatch("[a-f0-9]{64}",expected_sha256) or digest!=expected_sha256:
        raise ValueError("独立测试文件SHA256与冻结清单不一致")
    data=loads(raw)
    if not isinstance(data,list) or len(data)!=1962:
        raise ValueError("StockB独立测试集应为完整1962条")
    rows=[];seen=set()
    for r in data:
        if not isinstance(r,dict):raise ValueError("测试集记录类型无效")
        ident=r.get("id");text=r.get("text");answer=r.get("answer");choices=r.get("choices");gold=r.get("gold")
        if not isinstance(ident,(str,int)) or type(ident) is bool or str(ident) in seen or not isinstance(text,str) or not text.strip() or len(text)>10000:
            raise ValueError("测试集ID或原文无效")
        if not isinstance(choices,list) or len(choices)!=3 or any(not isinstance(v,str) or v not in ALIASES for v in choices) or set(ALIASES[v] for v in choices)!=set(LABELS):
            raise ValueError("独立测试标签空间不一致")
        if not isinstance(answer,str) or answer not in ALIASES or type(gold) is not int or not 0<=gold<3 or ALIASES[choices[gold]]!=ALIASES[answer]:
            raise ValueError("参考答案与标签编号不一致")
        seen.add(str(ident));rows.append({"id":str(ident),"text":text,"label":ALIASES[answer]})
    if set(r["label"] for r in rows)!=set(LABELS):raise ValueError("测试集缺少类别")
    return rows

def evaluate(rows,predict,*,batch_size=8):
    """Evaluate all supplied rows, count invalid model labels as errors."""
    if type(batch_size) is not int or not 1<=batch_size<=32 or not rows:
        raise ValueError("评估批次或样本无效")
    if len({r["id"] for r in rows})!=len(rows) or set(r["label"] for r in rows)!=set(LABELS):
        raise ValueError("评估需要不重复ID及全部三类标签")
    gold=Counter(r["label"] for r in rows);matrix={k:{**dict.fromkeys(LABELS,0),"invalid":0} for k in LABELS}
    output=[];receipts=[]
    for offset in range(0,len(rows),batch_size):
        batch=rows[offset:offset+batch_size]
        response=predict([r["text"] for r in batch])
        predictions=response.get("rows")
        if not isinstance(predictions,list) or len(predictions)!=len(batch):raise ValueError("模型评估返回数量错误")
        if response.get("cloud_receipt") is not None:receipts.append(response["cloud_receipt"])
        for r,p in zip(batch,predictions,strict=True):
            expected=hashlib.sha256(r["text"].encode()).hexdigest()
            if not isinstance(p,dict) or p.get("input_sha256")!=expected:raise ValueError("模型输出与独立原文摘要不匹配")
            label=p.get("label")
            predicted=label if isinstance(label,str) and label in LABELS else "invalid"
            matrix[r["label"]][predicted]+=1
            output.append({"id":r["id"],"input_sha256":expected,"reference":r["label"],"prediction":predicted})
    metrics={}
    for k in LABELS:
        tp=matrix[k][k];fp=sum(matrix[j][k] for j in LABELS if j!=k);fn=gold[k]-tp
        metrics[k]={"support":gold[k],"precision":tp/(tp+fp) if tp+fp else 0.0,
                    "recall":tp/gold[k],"f1":2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0}
    return {"cases":len(rows),"accuracy":sum(matrix[k][k] for k in LABELS)/len(rows),
            "majority_baseline_accuracy":max(gold.values())/len(rows),
            "macro_f1":mean(v["f1"] for v in metrics.values()),
            "balanced_accuracy":mean(v["recall"] for v in metrics.values()),
            "invalid_outputs":sum(matrix[k]["invalid"] for k in LABELS),
            "confusion_matrix":matrix,"per_class":metrics,"rows":output,"cloud_receipts":receipts,
            "production_allowed":False,
            "limitations":["公开测试集可能进入模型预训练语料，未证明严格训练独立性",
                           "StockB为社交金融文本，标签含义与企业经营影响可能不同；不可代替公告实际财务影响评估"]}
