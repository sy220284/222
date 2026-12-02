"""One bounded resident specialist model per application workspace instance."""
import atexit
import os
from pathlib import Path
from queue import Queue,Empty
import subprocess,sys
from threading import Thread,RLock
from . import evidence
from .provenance import loads

class ModelCenter:
    def __init__(self,kronos_checkout=None,model_dir=None):
        self.config={"kronos":kronos_checkout,"fingpt":model_dir}
        self.lock=RLock();self.proc=None;self.kind=None;self.responses=None;self.calls=0
    def _stop(self):
        proc=self.proc
        self.proc=None;self.kind=None;self.responses=None;self.calls=0
        if proc is None:return
        try:
            if proc.stdin:
                try:proc.stdin.close()
                except BrokenPipeError:
                    if proc.poll() is None:proc.terminate()
            try:proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
        finally:
            if proc.stdout:proc.stdout.close()
            atexit.unregister(self.close)
    def close(self):
        with self.lock:self._stop()
    def status(self):
        # Status must not wait for a potentially ten-minute inference request.
        proc,kind,calls=self.proc,self.kind,self.calls
        return {"resident_model":kind if proc and proc.poll() is None else None,
                "successful_calls":calls,"max_resident_models":1}
    def _start(self,kind):
        self._stop()
        directory=self.config.get(kind)
        if not directory:raise ValueError("尚未配置已审查的本地模型目录")
        root=Path(directory).expanduser().resolve()
        if not root.is_dir():raise ValueError("本地模型目录不存在")
        env=dict(os.environ,PYTHONIOENCODING="utf-8")
        # Bound worker numerical-library thread usage; no agent or arbitrary commands.
        env.update(OMP_NUM_THREADS="4",MKL_NUM_THREADS="4",OPENBLAS_NUM_THREADS="4")
        proc=subprocess.Popen([sys.executable,"-m","alphastock.model_worker",kind,str(root)],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf-8",bufsize=1,env=env)
        q=Queue()
        def read():
            try:
                for line in proc.stdout:q.put(line)
            finally:q.put(None)
        self.proc=proc;self.kind=kind;self.responses=q
        Thread(target=read,daemon=True).start()
        atexit.register(self.close)
    def _call(self,kind,request,timeout=600):
        if type(timeout) is not int or not 1<=timeout<=600:raise ValueError("模型超时预算无效")
        with self.lock:
            if self.proc is None or self.proc.poll() is not None or self.kind!=kind:self._start(kind)
            try:
                self.proc.stdin.write(evidence.canonical(request)+"\n");self.proc.stdin.flush()
                try:line=self.responses.get(timeout=timeout)
                except Empty:raise RuntimeError("本地模型计算超时，进程已释放")
                if line is None:raise RuntimeError("本地模型进程异常退出")
                response=loads(line)
                if not response["ok"]:raise RuntimeError(response["error"])
                if request["action"]=="infer":self.calls+=1
                return response["result"]
            except (OSError,ValueError,KeyError,RuntimeError):
                self._stop()
                raise
    def inspect(self,kind,timeout=10):
        return self._call(kind,{"action":"status"},timeout)
    def kronos(self,series,future_sessions,paths=10):
        return self._call("kronos",{"action":"infer","series":evidence.series_payload(series),
                                 "future_sessions":[d.isoformat() for d in future_sessions],"paths":paths})
    def fingpt(self,texts,max_tokens=128):
        return self._call("fingpt",{"action":"infer","texts":texts,"max_tokens":max_tokens})
