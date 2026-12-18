# Alert Invest AI Investing Skills

Research a stock from the initial screen to the annual report and portfolio risk check. This pack contains one router, 19 specialist skills and an optional Python adapter for the [Alert Invest MCP stock screener](https://github.com/AlertInvest/alert-invest-mcp).

[Stock research guides](https://alert-invest.com/invest-with-ai/) · [Connection and limits](https://app.alert-invest.com/mcp?via=github) · [Download the pack](https://github.com/AlertInvest/alert-invest-skills/archive/refs/heads/main.zip) · [Checks](https://github.com/AlertInvest/alert-invest-skills/actions)

## Try a weekly stock screen

> Show this week's value picks with the original ranks and data dates. For a company I can see, compare operating cash flow with earnings. Identify the missing documents before scoring it.

1. Download and extract the pack. In a skill-aware client install the desired directories from [skills](skills/), including the router if you want automatic selection. Keep the directory names. The root [SKILL.md](SKILL.md) mirrors skill 00 for readers that accept a single entry point. Install only one copy. A router alone cannot load files your client cannot access.
2. Add the remote MCP server in your client if supported. Use Streamable HTTP and no authentication to try the preview.
3. Run the example above. For a filing-only exercise, load skill 01 with two public annual reports. No connection is necessary.

```text
https://app.alert-invest.com/api/mcp
```

## Choose a connection

| Environment | Setup | Boundary |
| --- | --- | --- |
| Codex, Claude Code or another skill-aware runtime | Install individual skill directories and configure MCP separately. | Local file access and network permissions depend on the host. |
| Claude with custom connectors | [Claude setup](https://app.alert-invest.com/mcp?via=github#claude) supports a preview or a personal Bearer credential where available. | A shared connector may share one credential. |
| ChatGPT web | Use a guide in your workspace and the [free connection](https://alert-invest.com/invest-with-ai/chatgpt/) where custom servers are enabled. | The web setup does not accept a manual Pro key. |
| OpenClaw | [Connection walkthrough](https://alert-invest.com/invest-with-ai/openclaw/). The existing OpenClaw integration is separate from this pack. | Install compatible skills separately. |
| Gemini CLI, Copilot or n8n | Use MCP if the specific client exposes it. For a local workflow with HTTP support use the bridge below. | A cloud service cannot reach your loopback address. |
| Muse, DeepSeek, Qwen, Grok, Perplexity, Doubao, Yuanbao, Quark, Kimi, Mistral or other chat interfaces | Paste the selected instructions and dated, non-sensitive data if the interface supports text. | Manual workflow only unless you configure tools independently. |

This table describes possible workflows. The automated test covers the bridge and MCP contract. Individual AI apps and account tiers have not all been tested. The pack itself never starts a schedule.

## Six ranking IDs

Use the same IDs in prompts, MCP arguments and HTTP bodies. For weekly value picks use `get_top_stocks` with `{"ranking":"picks"}`.

| ID | Published list | Skill |
| --- | --- | --- |
| `picks` | Weekly value picks | 15 |
| `garp-2027` | FY2027 GARP | 14 |
| `earnings-divergence` | Earnings up, stock down | 12 |
| `insiders` | Insider purchases | 13 |
| `insider-clusters` | Insider buying clusters | 13 |
| `fund-moves` | Tracked fund increases | 17 |

- `list_rankings` returns the catalog. `get_top_stocks` retrieves one ranking. `screen_stocks` filters a snapshot. `cross_rankings` compares at least two lists.
- Free access shows ranks 11 and 12 when present. Lists of 2–10 show their last position. A single position stays private. Empty lists, absent overlap and locked rows have different meanings. Filters preserve original ranks.
- Pro includes leading positions, up to 20 FY2027 GARP rows, Top 10 intersections and full-universe screening. [Portfolio alerts](https://alert-invest.com/stock-alerts/) and the Core and Tech model portfolios are separate app features. A screen is not a portfolio transaction.
- Preserve `asOf`, access and source periods. The server does not supply entire 10-Ks, five years of SBC, a historical simulation, private holdings or live news. Use [EDGAR](https://www.sec.gov/edgar/search/) or supplied documents. Machine-readable prices and checkout URLs are in the preview's `upgrade_info`. The user controls billing.

## Local HTTP bridge

Python 3.12, single-user loopback only. Review [security boundaries](SECURITY.md) first. Use a private terminal on your own machine.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export ALERT_INVEST_BRIDGE_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m uvicorn adapters.bridge_server:app --host 127.0.0.1 --port 8000 --no-access-log &
BRIDGE_PID=$!
```

Once startup completes, run in the same shell.

```sh
curl -fsS http://127.0.0.1:8000/v1/bridge/rankings \
  -H "Authorization: Bearer $ALERT_INVEST_BRIDGE_TOKEN" \
  -H "Content-Type: application/json" -d '{"ranking":"picks"}'
kill "$BRIDGE_PID"
unset ALERT_INVEST_BRIDGE_TOKEN
```

For Pro, set a separate `ALERT_INVEST_MCP_KEY` from your secret manager before starting. Never use it as the local token. The adapter implements the stateless, JSON-response Streamable HTTP profile of this specific server. It initializes each call and accepts no custom upstream URL.

| Route under /v1/bridge | Input | Result |
| --- | --- | --- |
| GET /catalog | None | Ranking descriptions and usage |
| POST /rankings | `{"ranking":"picks"}` | One ranked snapshot |
| POST /screen | `{"ranking":"insiders","maxPE":25,"minROIC":10}` | Filtered rows. ROIC is in percentage points |
| POST /cross | `{"rankings":["insiders","fund-moves"]}` | Shared positions within available scope |
| POST /packet | `{"routine":"weekly_6m"}` or `{"routine":"monthly_long_term"}` | Three serial snapshots and suggested skill IDs. No automatic analysis |

[Example payloads](adapters/mcp-bridge-example.json) · Local schema at `/openapi.json`. A 401 means the local token is missing or invalid. A 422 means invalid input. Respect Retry-After on 429. A 502 or 504 means the upstream request failed. Failed packets may already have consumed quota. Free limits include five calls per minute and twenty per day per public IP. Schedule calls serially and read current limits from the service.

## Skill directory

| ID | Workflow |
| --- | --- |
| 00 | [Equity research router](skills/alert-invest-meta-router/SKILL.md) |
| 01 | [Annual report audit](skills/alert-invest-10k-audit/SKILL.md) |
| 02 | [SBC and dilution](skills/alert-invest-sbc-dilution-detector/SKILL.md) |
| 03 | [Low P/E stress test](skills/alert-invest-value-trap-stress-test/SKILL.md) |
| 04 | [Earnings quality and cash conversion](skills/alert-invest-cash-conversion-audit/SKILL.md) |
| 05 | [ROIC and capital allocation](skills/alert-invest-roic-capital-allocation/SKILL.md) |
| 06 | [Liquidity and debt maturities](skills/alert-invest-debt-wall-audit/SKILL.md) |
| 07 | [Pricing power over a cycle](skills/alert-invest-quant-moat-audit/SKILL.md) |
| 08 | [Executive incentives and ownership](skills/alert-invest-management-alignment/SKILL.md) |
| 09 | [Dividend and buyback coverage](skills/alert-invest-shareholder-yield-audit/SKILL.md) |
| 10 | [Weekly watchlist scorecard](skills/alert-invest-weekly-watchlist-screener/SKILL.md) |
| 11 | [Six-ranking overlap matrix](skills/alert-invest-multi-top10-confluence/SKILL.md) |
| 12 | [Earnings revisions and falling prices](skills/alert-invest-earnings-up-stock-down/SKILL.md) |
| 13 | [Insider purchases and buying clusters](skills/alert-invest-insider-cluster-decoder/SKILL.md) |
| 14 | [FY2027 growth at a reasonable price](skills/alert-invest-2027-garp-selector/SKILL.md) |
| 15 | [Weekly value picks through two lenses](skills/alert-invest-value-picks-duel/SKILL.md) |
| 16 | [Competitive strategy stress test](skills/alert-invest-moat-competition-crashtest/SKILL.md) |
| 17 | [Tracked fund accumulation](skills/alert-invest-tracked-funds-cloning/SKILL.md) |
| 18 | [Six-month catalyst calendar](skills/alert-invest-6month-catalyst-radar/SKILL.md) |
| 19 | [Portfolio fit and concentration](skills/alert-invest-portfolio-strategy-fit/SKILL.md) |

## Evidence and validation

The scorecards are configurable research heuristics, not validated signals, guaranteed returns or personal investment advice. Thresholds marked as source rules describe the upstream screen. Other assumptions belong to this pack. Always check issuer disclosures and share classes. The pack cannot buy securities or subscriptions.

```sh
python -m pip install PyYAML
python -m unittest discover -s tests -v
PYTHONPATH=. python tests/live.py
```

The last command requires an unset MCP key and uses nine free tool calls before any retries. It may pause for quota resets. CI runs offline tests on pushes and pull requests. Manual dispatch also checks the live public service.

## License

[MIT](LICENSE) covers this code and documentation. Market data, hosted services, trademarks and subscriber content have separate rights.
