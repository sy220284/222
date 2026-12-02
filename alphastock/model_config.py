"""Model inventory and explicit source preparation."""
from importlib.metadata import version,PackageNotFoundError
from pathlib import Path
import os,subprocess,tempfile,shutil
from .deepseek import MODES,key_available

def paths(kronos_checkout=None,model_dir=None):
    return (kronos_checkout or os.environ.get("ALPHASTOCK_KRONOS_DIR"),
            model_dir or os.environ.get("ALPHASTOCK_FINGPT_DIR"))

def _installed(names):
    found={}
    for name in names:
        try:found[name]=version(name)
        except PackageNotFoundError:found[name]=None
    return found

def status(kronos_checkout=None,model_dir=None):
    from .model_quality import kronos_quality
    from .model_runtime import KRONOS_CODE,KRONOS_MODEL,KRONOS_TOKENIZER
    quality=kronos_quality({"code":KRONOS_CODE,"model":KRONOS_MODEL,"tokenizer":KRONOS_TOKENIZER})
    k,f=paths(kronos_checkout,model_dir)
    def entry(name,tier,packages,**extra):
        deps=_installed(packages)
        return {"model":name,"tier":tier,"dependencies":deps,"dependencies_installed":all(v is not None for v in deps.values()),**extra}
    return {"models":[
        {"model":"DeepSeek","tier":"recommended_cloud","key_configured":key_available(),"modes":{n:v[0] for n,v in MODES.items()},"setup":"DEEPSEEK_API_KEY","live_verified":False},
        entry("Ridge","core_numeric",["scikit-learn"],setup="quant",training="local"),
        entry("LightGBM","core_numeric",["lightgbm","scikit-learn"],setup="quant",training="local"),
        entry("Kronos-small","optional_specialist",["torch","huggingface-hub","einops","pandas","safetensors","numpy","tqdm"],source_directory_present=bool(k and Path(k).is_dir()),setup="kronos / prepare-kronos",weights_verified=False,quality=quality),
        entry("FinGPT","optional_research",["torch","transformers","peft"],model_directory_present=bool(f and Path(f).is_dir()),setup="nlp / local weights",weights_verified=False),
        entry("PPO","optional_research",["gymnasium","stable-baselines3"],setup="rl",training="local"),
        entry("Qlib","research_framework",["pyqlib","lightgbm"],setup="qlib",training="local"),
        entry("AlphaSift","screening_framework",["alphasift"],setup="screen")],
        "base_requires_model":False,"note":"仅报告配置和依赖，不下载、不调用API、不声明模型效果通过"}

def prepare_kronos(directory):
    from .model_runtime import KRONOS_CODE
    target=Path(directory).expanduser().resolve()
    if target.exists():raise ValueError("Kronos目标目录已存在；请使用已审查目录或指定新目录")
    target.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix=".kronos-",dir=target.parent))
    try:
        checkout=temp/"source"
        subprocess.run(["git","clone","--no-checkout","https://github.com/shiyu-coder/Kronos.git",str(checkout)],check=True,timeout=300)
        subprocess.run(["git","-C",str(checkout),"checkout","--detach",KRONOS_CODE],check=True,timeout=120)
        actual=subprocess.check_output(["git","-C",str(checkout),"rev-parse","HEAD"],text=True).strip()
        if actual!=KRONOS_CODE:raise RuntimeError("Kronos源码版本校验失败")
        checkout.rename(target)
        return {"source_directory":str(target),"revision":actual,"next":"安装kronos可选依赖；首次显式预测时下载固定权重"}
    finally:shutil.rmtree(temp)
