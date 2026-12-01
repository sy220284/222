"""Single-owner BaoStock connection, bounded transport recovery, no partial results."""
from contextlib import contextmanager
from time import sleep

class ProviderError(RuntimeError):
    def __init__(self,operation,code,message):
        self.operation,self.code,self.message=operation,str(code),str(message)
        super().__init__(f"BaoStock {operation}: {code} {message}")
    @property
    def transient(self):
        return any(x in self.message for x in ("网络接收错误","网络发送错误","网络连接错误","接收数据异常","连接失败","连接超时","Connection reset","Broken pipe","timed out"))

class BaoStockSession:
    """SDK socket is process-global: this object is sequential, not thread-safe."""
    def __init__(self,bs=None,attempts=3,delay=2,log=None,sleeper=sleep):
        if type(attempts) is not int or not 1<=attempts<=5 or delay<0:raise ValueError("重试参数无效")
        if bs is None:import baostock as bs
        self.bs=bs;self.attempts=attempts;self.delay=delay
        self.log=log or (lambda message:None);self.sleep=sleeper;self.connected=False
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def close(self):
        if self.connected:
            self.connected=False
            try:
                response=self.bs.logout()
                if getattr(response,"error_code","0")!="0":
                    self.log("BaoStock logout: "+str(response.error_msg))
            except OSError as exc:
                self.log("BaoStock logout transport: "+str(exc))
    def _check(self,operation,response):
        if response.error_code!="0":
            raise ProviderError(operation,response.error_code,response.error_msg)
    def rows(self,operation,*args,**kwargs):
        for attempt in range(1,self.attempts+1):
            try:
                if not self.connected:
                    login=self.bs.login()
                    self._check("login",login)
                    self.connected=True
                rs=getattr(self.bs,operation)(*args,**kwargs)
                self._check(operation,rs)
                fields=list(rs.fields)
                if not fields or len(set(fields))!=len(fields):raise ValueError("BaoStock返回字段缺失或重复："+operation)
                rows=[]
                while rs.next():
                    self._check(operation,rs)
                    rows.append(dict(zip(fields,rs.get_row_data(),strict=True)))
                self._check(operation,rs)
                return rows
            except (OSError,ProviderError) as exc:
                self.close()
                transient=isinstance(exc,OSError) or exc.transient
                if not transient or attempt==self.attempts:raise
                self.log(f"BaoStock {operation} transport retry {attempt}/{self.attempts-1}: {exc}")
                self.sleep(self.delay*2**(attempt-1))
        raise AssertionError("unreachable")

@contextmanager
def session_scope(session=None,bs=None):
    if session is not None:
        if bs is not None:raise ValueError("不可同时指定SDK和现有会话")
        yield session
    else:
        with BaoStockSession(bs) as owned:yield owned
