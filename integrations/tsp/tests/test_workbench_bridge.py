"""Exercise the original TSP registration contract against a running 222 server."""
import json
import os
from datetime import date, timedelta
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

from fastapi import FastAPI
from fastapi.testclient import TestClient
from alphastock.asgi import bind, server_for
from alphastock.domain import Bar, Series
from alphastock.mcp import dispatch
from alphastock.workspace import Workspace


def test_native_route(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(os.environ["TSP_BUILD_DIR"]) / "backend"))
    from app.extensions import BackendExtensionRegistrar, BackendExtensionRegistry
    from app.custom import alphastock_research as extension

    registrar = BackendExtensionRegistrar(extension.EXTENSION_ID, api_version=extension.EXTENSION_API_VERSION)
    extension.setup(registrar)
    registry = BackendExtensionRegistry()
    registry.register(registrar)
    assert extension.EXTENSION_ID in registry.extension_ids()
    app = FastAPI()
    for router in registrar.routers:
        app.include_router(router)
    client = TestClient(app)
    path = "/api/custom/alphastock"
    monkeypatch.delenv("ALPHASTOCK_TSP_ALPHA_PORT", raising=False)
    assert client.get(path + "/catalog").status_code == 503
    bars = tuple(Bar(date(2024, 1, 1) + timedelta(days=i), 10+i/100, 10+i/100,
                     10+i/100, 10+i/100, 1000, False, 12, 8) for i in range(160))
    workspace = Workspace(tmp_path)
    workspace.save([Series("600519.SH", "hfq", bars[-1].day, "fixture", bars)])
    with bind() as sock:
        monkeypatch.setenv("ALPHASTOCK_TSP_ALPHA_PORT", str(sock.getsockname()[1]))
        server = server_for(workspace, sock)
        worker = Thread(target=server.run, kwargs={"sockets": [sock]})
        worker.start()
        try:
            until = monotonic() + 10
            while not server.started and monotonic() < until:
                sleep(.02)
            assert server.started
            assert client.get(path + "/catalog").json() == workspace.catalog()
            args = {"ticker": "600519.SH", "basis": "hfq", "as_of": bars[-1].day.isoformat()}
            direct = dispatch(workspace, {"id": 1, "method": "tools/call", "params": {"name": "analyze", "arguments": args}})
            expected = json.loads(direct["result"]["content"][0]["text"])
            response = client.post(path + "/research", json={"action": "analyze", **args})
            assert response.status_code == 200, response.text
            assert response.json()["evidence_digest"] == expected["evidence_digest"]
            for action in ("technical", "forecast"):
                response = client.post(path + "/research", json={"action": action, **args})
                assert response.status_code == 200, response.text
                assert response.json()["evidence_digest"]
            insufficient = client.post(path + "/research", json={"action": "forecast", **args, "horizon": 60})
            assert insufficient.status_code == 400
            assert "样本不足" in insufficient.json()["detail"]
            assert client.post(path + "/research", json={"action": "fetch_daily", **args}).status_code == 422
            assert client.post(path + "/research", json={"action": "analyze", **args, "url": "http://example.com"}).status_code == 422
            assert client.post(path + "/research", json={"action": "analyze", **args, "ticker": "000001.SZ"}).status_code == 400
        finally:
            server.should_exit = True
            worker.join(10)
            workspace.model_center.close()
            assert not worker.is_alive()
