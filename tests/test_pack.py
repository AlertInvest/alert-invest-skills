import json
import os
import re
import secrets
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import yaml
from fastapi.testclient import TestClient
from adapters import bridge_server as bridge

ROOT = Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "README.md").read_text()
ROUTER = (ROOT / "SKILL.md").read_text()
EXAMPLE = json.loads((ROOT / "adapters/mcp-bridge-example.json").read_text())


class Pack(unittest.TestCase):
    def test_skills(self):
        files = list(ROOT.glob("skills/*/SKILL.md"))
        self.assertEqual(len(files), 20)
        ids = set()
        for file in files:
            body = file.read_text()
            metadata = yaml.safe_load(body.split("---", 2)[1])
            name = metadata["name"]
            self.assertEqual(name, file.parent.name)
            self.assertRegex(name, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
            self.assertLessEqual(len(name), 64)
            self.assertTrue(0 < len(metadata["description"]) <= 1024)
            self.assertIn("## Required output", body)
            row, = [line for line in GUIDE.splitlines() if str(file.relative_to(ROOT)) in line]
            number = row.split("|")[1].strip()
            ids.add(number)
            if number == "00":
                self.assertEqual(body, ROUTER)
                continue
            self.assertIn(f"`{name}`", next(line for line in ROUTER.splitlines()
                                          if line.startswith(f"| {number} |")))
            self.assertGreaterEqual(body.count("- [ ]"), 4)
            self.assertIn("## Decision grid", body)
            self.assertGreaterEqual(body.count("| ---"), 2)
        self.assertEqual(ids, {f"{i:02}" for i in range(20)})

    def test_local_links(self):
        for file in ROOT.rglob("*.md"):
            for target in re.findall(r"\]\(([^)#]+)", file.read_text()):
                if not target.startswith(("https://", "mailto:")):
                    self.assertTrue((file.parent / target).exists(), target)

    def test_contract(self):
        self.assertEqual(EXAMPLE["mcp_url"], bridge.URL)
        self.assertEqual(set(EXAMPLE["ranking_ids"]), set(bridge.RANKINGS))
        self.assertEqual(len(bridge.RANKINGS), 6)
        for slug in bridge.RANKINGS:
            for doc in (GUIDE, ROUTER):
                self.assertIn(f"| `{slug}` |", doc)
        self.assertEqual({r["tool"] for r in EXAMPLE["requests"]}, bridge.TOOLS)

    def test_examples(self):
        token = secrets.token_urlsafe(32)
        client = TestClient(bridge.app, headers={"Authorization": "Bearer " + token})
        with patch.dict(os.environ, {"ALERT_INVEST_BRIDGE_TOKEN": token}), patch.object(
            bridge, "call_mcp_tool", AsyncMock(return_value={})
        ) as tool:
            for item in EXAMPLE["requests"]:
                tool.reset_mock()
                response = client.request(item["method"], item["path"], json=item.get("body"))
                self.assertEqual(response.status_code, 200)
                self.assertEqual({c.args[0] for c in tool.await_args_list}, {item["tool"]})

    def test_private_credential(self):
        local, upstream = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        client = TestClient(bridge.app, headers={"Authorization": "Bearer " + local})

        async def reject(session, url, json):
            self.assertEqual(session.headers["authorization"], "Bearer " + upstream)
            return httpx.Response(403, text=upstream)

        with patch.dict(os.environ, {"ALERT_INVEST_BRIDGE_TOKEN": local,
                                    "ALERT_INVEST_MCP_KEY": upstream}), patch.object(
            httpx.AsyncClient, "post", reject
        ):
            response = client.get("/v1/bridge/catalog")
            self.assertEqual(response.status_code, 502)
            for credential in (local, upstream):
                self.assertNotIn(credential, response.text)
            os.environ["ALERT_INVEST_MCP_KEY"] = local
            self.assertEqual(client.get("/v1/bridge/catalog").status_code, 503)
