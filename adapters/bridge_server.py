"""Private, single-user HTTP adapter for Alert Invest's JSON Streamable HTTP endpoint."""
import os
import secrets
from enum import Enum
from typing import Annotated, Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, model_validator

URL = "https://app.alert-invest.com/api/mcp"
VERSION = "2025-11-25"
RANKINGS = {
    "picks": "Weekly value picks",
    "garp-2027": "FY2027 GARP",
    "earnings-divergence": "Earnings up, stock down",
    "insiders": "Insider purchases",
    "insider-clusters": "Insider buying clusters",
    "fund-moves": "Tracked fund increases",
}
Ranking = Enum("Ranking", {k.replace("-", "_"): k for k in RANKINGS}, type=str)
TOOLS = {"list_rankings", "get_top_stocks", "screen_stocks", "cross_rankings"}
bearer = HTTPBearer(auto_error=False)


def authorize(token: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    expected = os.getenv("ALERT_INVEST_BRIDGE_TOKEN", "")
    if len(expected) < 32 or not expected.isascii() or expected == os.getenv("ALERT_INVEST_MCP_KEY"):
        raise HTTPException(503, "Configure an independent local bridge token.")
    if not token or not secrets.compare_digest(expected.encode(), token.credentials.encode()):
        raise HTTPException(401, "Local token required", headers={"WWW-Authenticate": "Bearer"})


app = FastAPI(title="Alert Invest research bridge", version="1.0.0",
              dependencies=[Depends(authorize)], docs_url=None, redoc_url=None)


@app.middleware("http")
async def privacy(request: Request, call_next):
    if request.headers.get("origin"):
        return JSONResponse({"detail": "Server clients only"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid parameters. See /openapi.json"}, status_code=422)


async def rpc(client, method, params, number=None):
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if number is not None:
        msg["id"] = number
    response = await client.post(URL, json=msg)
    if response.status_code == 429:
        delay = response.headers.get("Retry-After", "")
        raise HTTPException(429, "MCP quota reached", headers={"Retry-After": delay if delay.isdigit() else "60"})
    if response.status_code in (401, 403):
        raise HTTPException(502, "Upstream access denied. Check the MCP credential.")
    response.raise_for_status()
    if number is None and response.status_code == 202:
        return
    data = response.json()
    if (not isinstance(data, dict) or data.get("jsonrpc") != "2.0" or
            data.get("id") != number or "error" in data or not isinstance(data.get("result"), dict)):
        raise HTTPException(502, "Invalid upstream response")
    return data["result"]


async def call_mcp_tool(tool_name, arguments):
    if tool_name not in TOOLS:
        raise HTTPException(422, "Unknown tool")
    key = os.getenv("ALERT_INVEST_MCP_KEY")
    headers = {"Accept": "application/json, text/event-stream"}
    if key:
        headers["Authorization"] = "Bearer " + key
    try:
        async with httpx.AsyncClient(headers=headers, timeout=120, trust_env=False,
                                     follow_redirects=False) as client:
            hello = await rpc(client, "initialize", {
                "protocolVersion": VERSION, "capabilities": {},
                "clientInfo": {"name": "alert-invest-skills", "version": "1.0.0"}
            }, 1)
            if hello.get("protocolVersion") != VERSION:
                raise HTTPException(502, "Unsupported MCP version")
            client.headers["MCP-Protocol-Version"] = VERSION
            await rpc(client, "notifications/initialized", {})
            result = await rpc(client, "tools/call", {"name": tool_name, "arguments": arguments}, 2)
            payload = result.get("structuredContent")
            if result.get("isError") or not isinstance(payload, dict):
                raise HTTPException(502, "MCP tool failed")
            if payload.get("access") != ("pro" if key else "preview"):
                raise HTTPException(502, "Unexpected access tier")
            return payload
    except httpx.TimeoutException:
        raise HTTPException(504, "MCP timeout") from None
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "MCP transport failed") from None


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ListRequest(Input):
    ranking: Ranking = Ranking.picks
    sector: str | None = Field(None, min_length=1, max_length=80)


class Screen(Input):
    ranking: Ranking | None = None
    sector: str | None = Field(None, min_length=1, max_length=80)
    maxPE: float | None = Field(None, gt=0)
    minROIC: float | None = None
    maxDebtEquity: float | None = Field(None, ge=0)
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0, le=100000)


class Cross(Input):
    rankings: list[Ranking] = Field(min_length=2, max_length=6)
    minMatches: int = Field(2, ge=2, le=6)

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.rankings)) != len(self.rankings) or self.minMatches > len(self.rankings):
            raise ValueError("Check ranking selection")
        return self


class Packet(Input):
    routine: Literal["weekly_6m", "monthly_long_term"]


@app.get("/v1/bridge/catalog")
async def catalog():
    return await call_mcp_tool("list_rankings", {})


@app.post("/v1/bridge/rankings")
async def rankings(req: ListRequest):
    return await call_mcp_tool("get_top_stocks", req.model_dump(mode="json", exclude_none=True))


@app.post("/v1/bridge/screen")
async def screen(req: Screen):
    return await call_mcp_tool("screen_stocks", req.model_dump(mode="json", exclude_none=True))


@app.post("/v1/bridge/cross")
async def cross(req: Cross):
    return await call_mcp_tool("cross_rankings", req.model_dump(mode="json"))


@app.post("/v1/bridge/packet")
async def packet(req: Packet):
    weekly = req.routine == "weekly_6m"
    ids = ["earnings-divergence", "insiders", "insider-clusters"] if weekly else ["picks", "garp-2027", "fund-moves"]
    results = {}
    for slug in ids:
        results[slug] = await call_mcp_tool("get_top_stocks", {"ranking": slug})
    return {"routine": req.routine, "rankings": results,
            "skills": ["11", "12", "13", "18"] if weekly else ["14", "15", "02", "06", "16", "19"]}
