"""Native TSP extension; the 222 workspace remains the research authority."""
import http.client
import json
import os
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.extensions import BACKEND_EXTENSION_API_VERSION, BackendExtensionRegistrar

EXTENSION_ID = "alphastock.research"
EXTENSION_API_VERSION = BACKEND_EXTENSION_API_VERSION
MAX_RESPONSE = 32_000_000
TICKER = r"^[0-9]{6}\.(SH|SZ|BJ)$"


class ResearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["analyze", "technical", "forecast"]
    ticker: str = Field(pattern=TICKER)
    basis: Literal["raw", "qfq", "hfq"]
    as_of: str | None = None
    benchmark: str | None = Field(default=None, pattern=TICKER)
    sector: str | None = Field(default=None, pattern=TICKER)
    horizon: int | None = Field(default=None, ge=1, le=60)

    @model_validator(mode="after")
    def check_arguments(self):
        if self.as_of is not None and date.fromisoformat(self.as_of).isoformat() != self.as_of:
            raise ValueError("截止日期须为 YYYY-MM-DD")
        if self.action != "analyze" and (self.benchmark or self.sector):
            raise ValueError("基准与行业仅用于综合分析")
        if self.action != "forecast" and self.horizon is not None:
            raise ValueError("预测期限仅用于预测")
        if self.action == "forecast" and self.basis != "hfq":
            raise ValueError("预测需要后复权数据")
        return self


def _port():
    value = os.environ.get("ALPHASTOCK_TSP_ALPHA_PORT", "")
    if not value.isascii() or not value.isdecimal() or len(value) > 5 or not 1 <= int(value) <= 65535:
        raise HTTPException(503, "请先配置并启动本机222研究服务（ALPHASTOCK_TSP_ALPHA_PORT）")
    return int(value)


def _request(port, method, path, body=None, headers=None, timeout=30):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        raw = resp.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise HTTPException(502, "222响应超出大小限制")
        value = json.loads(raw)
        if resp.status == 400 and isinstance(value, dict):
            raise HTTPException(400, str(value.get("error", "222研究请求失败"))[:500])
        if resp.status != 200:
            raise HTTPException(502, "222服务返回异常状态：" + str(resp.status))
        return value
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise HTTPException(502, "222服务不可用或响应格式错误") from exc
    finally:
        conn.close()


def call_alpha(action, args):
    if action not in {"catalog", "analyze", "technical", "forecast"}:
        raise HTTPException(403, "研究扩展未授权此操作")
    port = _port()
    session = _request(port, "GET", "/api/session")
    token = session.get("token") if isinstance(session, dict) else None
    if not isinstance(token, str) or not token.isascii() or not 1 <= len(token) <= 256 or not all(c.isalnum() or c in "-_" for c in token):
        raise HTTPException(502, "222会话契约不匹配")
    value = _request(port, "POST", "/api/action",
                     json.dumps({"action": action, "args": args}, allow_nan=False).encode(),
                     {"Content-Type": "application/json", "X-AlphaStock-Token": token}, timeout=180)
    if action == "catalog":
        if not isinstance(value, list):
            raise HTTPException(502, "222行情目录契约不匹配")
    elif not isinstance(value, dict) or not isinstance(value.get("evidence_digest"), str):
        raise HTTPException(502, "222研究结果缺少证据摘要")
    return value


def setup(registrar: BackendExtensionRegistrar):
    router = APIRouter(prefix="/api/custom/alphastock", tags=["alphastock-research"])

    @router.get("/catalog")
    def catalog():
        return call_alpha("catalog", {})

    @router.post("/research")
    def research(body: ResearchInput):
        return call_alpha(body.action, body.model_dump(exclude={"action"}, exclude_none=True))

    registrar.include_router(router)
