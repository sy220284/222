"""Internal local numeric/model computation worker; no tools, agents or scheduling."""
import sys
from contextlib import redirect_stdout
from datetime import date
from . import evidence
from .provenance import loads

class Session:
    def __init__(self,kind,directory):
        self.kind=kind;self.directory=directory;self.runtime=None;self.loads=0
    def dispatch(self,request):
        if not isinstance(request,dict) or request.get("action") not in ("status","infer"):
            raise ValueError("模型进程操作无效")
        if request["action"]=="status":
            return {"model":self.kind,"loaded":self.runtime is not None,"load_count":self.loads}
        if self.kind=="kronos":
            from .workspace import restore
            from .model_runtime import KronosRuntime
            series=restore(request["series"])
            future=[date.fromisoformat(x) for x in request["future_sessions"]]
            if self.runtime is None:
                self.runtime=KronosRuntime(self.directory);self.loads+=1
            return self.runtime.predict(series,future,request["paths"])
        if self.kind=="fingpt":
            from .model_runtime import FinGPTRuntime
            if self.runtime is None:
                self.runtime=FinGPTRuntime(self.directory);self.loads+=1
            return self.runtime.sentiment(request["texts"],request["max_tokens"])
        raise ValueError("未知模型")

def main():
    if len(sys.argv)!=3 or sys.argv[1] not in ("kronos","fingpt"):
        raise SystemExit("仅允许固定本地模型计算进程")
    session=Session(sys.argv[1],sys.argv[2])
    protocol=sys.stdout
    for line in sys.stdin:
        try:
            with redirect_stdout(sys.stderr):
                result=session.dispatch(loads(line))
                out={"ok":True,"result":result}
                encoded=evidence.canonical(out)
        except Exception as exc:
            # Explicit error returned to the caller; failed load never yields a prediction.
            encoded=evidence.canonical({"ok":False,"error":f"{type(exc).__name__}: {exc}"[:1000]})
        protocol.write(encoded+"\n");protocol.flush()

if __name__=="__main__":main()
