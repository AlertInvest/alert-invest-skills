"""Public contract check. No paid credentials or result bodies in logs."""
import os
import secrets
import time
from fastapi.testclient import TestClient
from adapters.bridge_server import app, RANKINGS

assert not os.getenv("ALERT_INVEST_MCP_KEY")
token = secrets.token_urlsafe(32)
os.environ["ALERT_INVEST_BRIDGE_TOKEN"] = token
client = TestClient(app, headers={"Authorization": "Bearer " + token})


def query(route, payload=None):
    for attempt in range(2):
        url = "/v1/bridge/" + route
        r = client.get(url) if payload is None else client.post(url, json=payload)
        if r.status_code != 429 or attempt:
            break
        delay = int(r.headers["Retry-After"])
        assert 0 <= delay <= 60
        time.sleep(delay+1)
    assert r.status_code == 200, (route, r.status_code)
    result = r.json()
    assert result["access"] == "preview"
    assert result["upgrade_info"]["requires_user_approval"] is True
    return result


assert set(RANKINGS) <= set(query("catalog")["rankings"])
for slug in RANKINGS:
    result = query("rankings", {"ranking": slug})
    policy = result["preview_by_ranking"][slug]
    assert result["ranking"] == slug and slug in result["asOf"]
    ranks = [row["rank"] for row in result["rows"]]
    assert ranks == policy["visible_ranks"]
    assert ranks in ([], [11,12]) or len(ranks)==1 and 2 <= ranks[0] <= 11
    print(slug, policy["status"], len(ranks), flush=True)
assert query("screen", {"ranking":"picks","maxPE":25})["ranking"] == "picks"
query("cross", {"rankings":["insiders","fund-moves"]})
print("Verified all six rankings and four MCP tools")
