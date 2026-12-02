"""Reproducible runtime identity and strict JSON boundary shared by clients."""
import hashlib,json,platform
from pathlib import Path
from importlib.metadata import distributions
from functools import lru_cache
from . import __version__

CONTRACT_VERSION="1"
def _pairs(items):
    out={}
    for key,value in items:
        if key in out:raise ValueError("JSON 字段重复："+key)
        out[key]=value
    return out

def _constant(value):
    raise ValueError("JSON 不允许非有限数值："+value)

def loads(value):
    return json.loads(value,object_pairs_hook=_pairs,parse_constant=_constant)

def load(stream):
    return loads(stream.read())

@lru_cache(maxsize=1)
def runtime_identity():
    root=Path(__file__).resolve().parent
    # Relative paths and content, independent of installation directory.
    dig=hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and (p.suffix==".py" or p.parent.name=="static"):
            dig.update(p.relative_to(root).as_posix().encode()+b"\0"+hashlib.sha256(p.read_bytes()).digest())
    packages=sorted({(d.metadata.get("Name","unknown").lower(),d.version) for d in distributions()})
    return {"version":__version__,"contract_version":CONTRACT_VERSION,"code_sha256":dig.hexdigest(),
            "python":platform.python_version(),"platform":platform.system()+"-"+platform.machine(),
            "dependencies":[{"name":n,"version":v} for n,v in packages]}
