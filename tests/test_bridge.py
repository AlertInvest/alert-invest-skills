import os
import secrets
import unittest
from unittest.mock import patch, AsyncMock

import httpx
from fastapi.testclient import TestClient
from adapters import bridge_server as b


class Bridge(unittest.TestCase):
    def setUp(self):
        token = secrets.token_urlsafe(32)
        env = patch.dict(os.environ, {"ALERT_INVEST_BRIDGE_TOKEN": token, "ALERT_INVEST_MCP_KEY": ""})
        env.start()
        self.addCleanup(env.stop)
        self.c = TestClient(b.app, headers={"Authorization":"Bearer "+token})
        self.path = "/v1/bridge/rankings"

    def test_auth(self):
        self.assertEqual(TestClient(b.app).get("/v1/bridge/catalog").status_code,401)
        self.assertEqual(self.c.post(self.path,json={},headers={"Origin":"https://example.org"}).status_code,403)
        del os.environ["ALERT_INVEST_BRIDGE_TOKEN"]
        self.assertEqual(self.c.post(self.path,json={}).status_code,503)

    def test_invalid(self):
        for body in [{"ranking":"all"},{"url":"https://example.org"},{"as_of":"2020"}]:
            self.assertEqual(self.c.post(self.path,json=body).status_code,422)
        for ids in [["picks"],["picks","picks"]]:
            self.assertEqual(self.c.post("/v1/bridge/cross",json={"rankings":ids}).status_code,422)

    def test_protocol(self):
        messages = []
        async def send(client, url, json):
            assert url == b.URL
            assert "authorization" not in client.headers
            messages.append(json)
            req = httpx.Request("POST",url)
            if "id" not in json:
                return httpx.Response(202,request=req)
            data = {"protocolVersion":b.VERSION} if json["id"]==1 else {"structuredContent":{"access":"preview"}}
            return httpx.Response(200,request=req,json={"jsonrpc":"2.0","id":json["id"],"result":data})
        with patch.object(httpx.AsyncClient,"post",send):
            for slug in b.RANKINGS:
                r=self.c.post(self.path,json={"ranking":slug})
                self.assertEqual(r.json(),{"access":"preview"})
                self.assertIn("no-store",r.headers["cache-control"])
                self.assertEqual([x["method"] for x in messages[-3:]],["initialize","notifications/initialized","tools/call"])
                self.assertEqual(messages[-1]["params"],{"name":"get_top_stocks","arguments":{"ranking":slug}})

    def test_rate_limit(self):
        response=httpx.Response(429,headers={"Retry-After":"14"})
        with patch.object(httpx.AsyncClient,"post",AsyncMock(return_value=response)):
            r=self.c.post(self.path,json={})
            self.assertEqual((r.status_code,r.headers["Retry-After"]),(429,"14"))

    def test_packets(self):
        with patch.object(b,"call_mcp_tool",AsyncMock(return_value={})) as tool:
            for name in ("weekly_6m","monthly_long_term"):
                r=self.c.post("/v1/bridge/packet",json={"routine":name})
                self.assertEqual(len(r.json()["rankings"]),3)
            self.assertEqual(set(x.args[1]["ranking"] for x in tool.await_args_list),set(b.RANKINGS))
