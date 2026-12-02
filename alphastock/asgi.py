"""Production loopback HTTP transport over the shared application contracts."""
from importlib.resources import files
from contextlib import closing
import asyncio,json as jsonlib
import hmac
import secrets
import socket
import webbrowser
from threading import Thread

from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse,Response,StreamingResponse
from pydantic import BaseModel,ConfigDict,Field
from starlette.concurrency import run_in_threadpool
from .contracts import tools_for,invoke
from .provenance import loads

MAX_BODY=32_000_000
HEADERS={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
         "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'",
         "X-Frame-Options":"DENY"}

class ActionRequest(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    action:str=Field(min_length=1,max_length=80)
    args:dict=Field(default_factory=dict)

def create_app(workbench,port):
    app=FastAPI(title="AlphaStock 222",docs_url=None,redoc_url=None,openapi_url=None)
    token=secrets.token_urlsafe(32)
    def json(value,status=200):
        return JSONResponse(value,status_code=status,headers=HEADERS)
    @app.middleware("http")
    async def local_only(request,call_next):
        host=request.headers.get("host","")
        if host not in (f"127.0.0.1:{port}",f"localhost:{port}"):
            return json({"error":"Invalid Host"},403)
        origin=request.headers.get("origin")
        if origin is not None and origin!="http://"+host:
            return json({"error":"拒绝跨站操作"},403)
        response=await call_next(request)
        for k,v in HEADERS.items():response.headers[k]=v
        return response
    static_root=files("alphastock").joinpath("static","react")
    @app.get("/")
    def index():
        return Response(static_root.joinpath("index.html").read_bytes(),media_type="text/html",headers=HEADERS)
    @app.get("/assets/{name}")
    def asset(name:str):
        import re
        if not re.fullmatch(r"[A-Za-z0-9_.-]+\.(js|css)",name) or ".." in name:
            return json({"error":"未知资产"},404)
        path=static_root.joinpath("assets",name)
        if not path.is_file():return json({"error":"未知资产"},404)
        return Response(path.read_bytes(),media_type="text/javascript" if name.endswith(".js") else "text/css",headers=HEADERS)
    @app.get("/api/session")
    def session():return json({"token":token})
    @app.get("/api/contracts")
    def contracts():return json({"actions":tools_for(workbench,desktop=True)})
    @app.get("/api/openapi.json")
    def openapi():return json(app.openapi())
    @app.post("/api/action")
    async def action(request:Request):
        if not hmac.compare_digest(request.headers.get("X-AlphaStock-Token",""),token):
            return json({"error":"拒绝未经授权的操作"},403)
        try:
            if request.headers.get("content-type","").split(";")[0]!="application/json":
                raise ValueError("需要 JSON")
            body=bytearray()
            async for chunk in request.stream():
                if len(body)+len(chunk)>MAX_BODY:raise ValueError("请求长度无效")
                body.extend(chunk)
            data=ActionRequest.model_validate(loads(body))
            result=await run_in_threadpool(invoke,workbench,data.action,data.args,desktop=True)
            return json(result)
        except (ValueError,KeyError,TypeError,ArithmeticError,ImportError,RuntimeError,OSError) as exc:
            return json({"error":str(exc)[:500]},400)
    @app.get("/api/tasks/{ident}/events")
    async def task_events(ident:int,request:Request):
        if not hmac.compare_digest(request.headers.get("X-AlphaStock-Token",""),token):
            return json({"error":"拒绝未经授权的任务订阅"},403)
        try:
            after=int(request.headers.get("Last-Event-ID","0"))
            initial=await run_in_threadpool(invoke,workbench,"task-events",{"id":ident,"after":after},desktop=True)
        except (ValueError,KeyError,TypeError,RuntimeError,OSError) as exc:
            return json({"error":str(exc)[:500]},400)
        async def stream():
            nonlocal after
            batch=initial
            heartbeat=0
            while True:
                if await request.is_disconnected():return
                for event in batch["rows"]:
                    yield "id: "+str(event["sequence"])+"\nevent: task\ndata: "+jsonlib.dumps(event,ensure_ascii=False,allow_nan=False)+"\n\n"
                    after=event["sequence"]
                if batch["terminal"] and not batch["has_more"]:return
                if not batch["has_more"]:
                    await asyncio.sleep(.25)
                    heartbeat+=1
                    if heartbeat>=40:
                        yield ": heartbeat\n\n"
                        heartbeat=0
                batch=await run_in_threadpool(invoke,workbench,"task-events",{"id":ident,"after":after},desktop=True)
        return StreamingResponse(stream(),media_type="text/event-stream",headers={**HEADERS,"X-Accel-Buffering":"no"})
    @app.get("/api/{name}")
    async def query(name:str,request:Request):
        if name not in {"catalog","analyze","screen","backtest","walkforward"}:
            return json({"error":"未知路径"},404)
        try:
            args={}
            for key,value in request.query_params.multi_items():
                if key in args:raise ValueError("重复参数："+key)
                args[key]=int(value) if key in {"limit","short","long","train","test"} else value
            return json(await run_in_threadpool(invoke,workbench,name,args,desktop=True))
        except (ValueError,KeyError,TypeError,ArithmeticError,ImportError,RuntimeError,OSError) as exc:
            return json({"error":str(exc)[:500]},400)
    return app

def server_for(workbench,sock):
    import uvicorn
    return uvicorn.Server(uvicorn.Config(create_app(workbench,sock.getsockname()[1]),log_level="warning",
                                        access_log=False,lifespan="off",proxy_headers=False))

def bind(port=0):
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1",port))
        sock.listen(128)
        return sock
    except Exception:
        sock.close()
        raise

def serve(workbench,port=8765,open_browser=False):
    with closing(bind(port)) as sock:
        url=f"http://127.0.0.1:{sock.getsockname()[1]}"
        server=server_for(workbench,sock)
        print(url,flush=True)
        if open_browser:
            Thread(target=webbrowser.open,args=(url,),daemon=True).start()
        try:server.run(sockets=[sock])
        finally:
            if hasattr(workbench,"model_center"):workbench.model_center.close()
