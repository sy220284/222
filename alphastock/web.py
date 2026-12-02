"""Loopback-only read-only workbench for configured local data.
No remote file paths, credentials or trade endpoints.
"""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from socketserver import TCPServer
from urllib.parse import urlsplit,parse_qs
import json,secrets,hmac
from urllib.error import URLError
from importlib.resources import files
from .provenance import loads

class LocalHTTPServer(ThreadingHTTPServer):
    def server_bind(self):
        # This numeric, loopback-only endpoint does not need a reverse DNS lookup.
        TCPServer.server_bind(self)
        self.server_name,self.server_port=self.server_address[:2]

def make_handler(workbench):
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def reply(self,status,body,kind="application/json; charset=utf-8"):
            self.send_response(status);self.send_header("Content-Type",kind)
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'")
            self.end_headers();self.wfile.write(body)
        def json(self,status,value): self.reply(status,json.dumps(value,ensure_ascii=False,allow_nan=False).encode())
        def valid_host(self):
            return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}")
        def do_POST(self):
            if not self.valid_host() or self.headers.get("Origin") not in (None,"http://"+self.headers.get("Host","")) or not hmac.compare_digest(self.headers.get("X-AlphaStock-Token",""),token):
                self.json(403,{"error":"拒绝跨站或未经授权的操作"});return
            if self.path!="/api/action":self.json(404,{"error":"未知路径"});return
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=32_000_000:raise ValueError("请求长度无效")
                if self.headers.get("Content-Type","").split(";")[0]!="application/json":raise ValueError("需要 JSON")
                p=loads(self.rfile.read(size))
                if not isinstance(p,dict) or set(p)-{"action","args"} or not isinstance(p.get("action"),str) or not isinstance(p.get("args",{}),dict):raise ValueError("请求操作或参数无效")
                from .contracts import invoke
                result=invoke(workbench,p["action"],p.get("args",{}),desktop=True)
                self.json(200,result)
            except (ValueError,KeyError,TypeError,ArithmeticError,ImportError,RuntimeError,OSError) as e:self.json(400,{"error":str(e)[:500]})
        def do_GET(self):
            if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"):
                self.json(403,{"error":"Invalid Host"});return
            u=urlsplit(self.path)
            if u.path in ("/","/app.js","/style.css"):
                name,kind={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}[u.path]
                self.reply(200,files("alphastock").joinpath("static",name).read_bytes(),kind);return
            if u.path=="/api/session":self.json(200,{"token":token});return
            if u.path=="/api/contracts":
                from .contracts import tools_for
                self.json(200,{"actions":tools_for(workbench,desktop=True)});return
            q=parse_qs(u.query)
            try:
                if hasattr(workbench,"workbench") and u.path.startswith("/api/"):
                    action=u.path.rsplit("/",1)[1]
                    if action not in ("catalog","analyze","screen","backtest","walkforward"):
                        self.json(404,{"error":"未知路径"});return
                    args={k:(int(v[0]) if k in ("limit","short","long","train","test") else v[0]) for k,v in q.items()}
                    self.json(200,workbench.dispatch(action,args));return
                if u.path=="/api/catalog": result=workbench.catalog()
                elif u.path=="/api/analyze": result=workbench.analyze(q["ticker"][0],q.get("as_of",[None])[0],q.get("benchmark",[None])[0])
                elif u.path=="/api/screen": result=workbench.screen(q.get("as_of",[None])[0],int(q.get("limit",[20])[0]))
                elif u.path=="/api/backtest": result=workbench.backtest(q["ticker"][0],q.get("as_of",[None])[0],int(q.get("short",[5])[0]),int(q.get("long",[20])[0]))
                elif u.path=="/api/walkforward": result=workbench.walkforward(q["ticker"][0],q.get("as_of",[None])[0],int(q.get("train",[120])[0]),int(q.get("test",[30])[0]))
                else: self.json(404,{"error":"未知路径"});return
                self.json(200,result)
            except (ValueError,KeyError,TypeError,ArithmeticError,ImportError,RuntimeError,OSError) as e: self.json(400,{"error":str(e)[:500]})
    return Handler

def serve(workbench,port=8765):
    from .asgi import serve as serve_asgi
    return serve_asgi(workbench,port)
