"""Read-only STDIO MCP server. Configure files at startup, not in tool arguments."""
import json,sys
from . import __version__
from .provenance import loads

from .contracts import TOOLS,WORKSPACE_TOOLS,CLOUD_TOOLS,tools_for,invoke

def dispatch(workbench,req):
    if not isinstance(req,dict) or not isinstance(req.get("method"),str):
        return {"jsonrpc":"2.0","id":req.get("id") if isinstance(req,dict) else None,"error":{"code":-32600,"message":"Invalid Request"}}
    if "id" not in req: return None
    response={"jsonrpc":"2.0","id":req["id"]}
    method=req.get("method");params=req.get("params",{})
    available=tools_for(workbench)
    try:
        if not isinstance(params,dict):raise ValueError("参数必须为对象")
        if method=="initialize":
            result={"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"alphastock-222","version":__version__}}
        elif method=="ping": result={}
        elif method=="tools/list": result={"tools":available}
        elif method=="tools/call":
            try:
                name=params["name"];args=params.get("arguments",{})
                payload=invoke(workbench,name,args)
                result={"content":[{"type":"text","text":json.dumps(payload,ensure_ascii=False,allow_nan=False)}],"isError":False}
            except (TypeError,ValueError,KeyError,ArithmeticError,RuntimeError,ImportError,OSError) as e:
                result={"content":[{"type":"text","text":str(e)}],"isError":True}
        else: return {**response,"error":{"code":-32601,"message":"Method not found"}}
        return {**response,"result":result}
    except (TypeError,ValueError,KeyError) as e:
        return {**response,"error":{"code":-32602,"message":str(e)}}

def serve(workbench):
    for stream in (sys.stdin,sys.stdout):
        if hasattr(stream,"reconfigure"):stream.reconfigure(encoding="utf-8")
    from contextlib import redirect_stdout
    try:
        for line in sys.stdin:
            try: req=loads(line)
            except ValueError:
                print(json.dumps({"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}),flush=True);continue
            with redirect_stdout(sys.stderr):
                response=dispatch(workbench,req)
            if response is not None: print(json.dumps(response,ensure_ascii=False,allow_nan=False),flush=True)
    finally:
        if hasattr(workbench,"model_center"):workbench.model_center.close()
