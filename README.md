# mcp-auth

A showcase of AI agents acting **as the signed-in person, within the scopes that person gave
them**, with [Next-Identity Server](https://demo-auth.sajankumarv.tech) and the
[`nextidp` Python SDK](https://sajanv88.github.io/next-identity-server/docs/python/).

Two finance APIs, and two agents (MCP servers) built from the same code:

| Service | Asks the person for | Can call |
|---|---|---|
| **Finance Viewer agent** | `finance:view` | Finance View API only |
| **Finance Approver agent** | `finance:view finance:approve` | both APIs |
| Finance View API | | `GET /health` needs `finance:view` |
| Finance Approve API | | `GET /health` needs `finance:approve` |

Both agents have the same tools: `whoami`, `finance_view_health`, `finance_approve_health`.
When the **Viewer** agent calls `finance_approve_health`, the identity server refuses it a token
for the Finance Approve API (`invalid_scope`), and the tool answers:

> Access denied: the Finance Viewer agent may not call https://finance-approve-api… (needs
> finance:approve; this agent's token has finance:view). Identity server: The token endpoint
> refused: invalid_scope.

```
Claude ──(person signs in, consents to the agent's scopes)──▶ token for that agent only
agent ──(token exchange, RFC 8693)──▶ identity server ──▶ token for one API, `act` = the agent
agent ──(exchanged token)──▶ Finance View / Approve API (checks audience + scope)
```

The agent never passes on the token Claude sent. The exchange only grants scopes the person's
token for that agent already has, so the decision is the identity server's, not the agent's.
The exchange policy below lets both agents exchange for both APIs on purpose. The Viewer is
refused only because the person never gave it `finance:approve`.

## 1. Configure the identity server

Add to its environment, keeping what's there, and restart it. Every URI must match `deploy.env`
(or `.env` locally) exactly.

```sh
OAUTH_API_SCOPES=<existing>,finance:view,finance:approve
OAUTH_RESOURCES=<existing>,https://finance-view-api.sajankumarv.tech access=5m,https://finance-approve-api.sajankumarv.tech access=5m,https://finance-viewer.sajankumarv.tech/mcp mcp,https://finance-approver.sajankumarv.tech/mcp mcp
# Claude Code signs in with a Client ID Metadata Document hosted on claude.ai:
MCP_CLIENT_HOSTS=claude.ai
# or, for MCP clients that register themselves:
# CLIENT_REGISTRATION=open
```

The two API URIs are only identifiers, the audience in tokens. The APIs aren't exposed, so
those names needn't resolve. The two agent URIs are the real public URLs Claude connects to.

Register the agents' machine client, in the identity server's repository with
`pnpm clients:provision clients.json`. The secret is printed once.

```json
{
  "clients": [
    {
      "type": "machine",
      "name": "Finance agents",
      "scopes": ["finance:view", "finance:approve"],
      "resources": [
        "https://finance-view-api.sajankumarv.tech",
        "https://finance-approve-api.sajankumarv.tech"
      ],
      "tokenExchange": [
        { "from": "https://finance-viewer.sajankumarv.tech/mcp", "to": ["https://finance-view-api.sajankumarv.tech"], "scopes": ["finance:view"] },
        { "from": "https://finance-viewer.sajankumarv.tech/mcp", "to": ["https://finance-approve-api.sajankumarv.tech"], "scopes": ["finance:approve"] },
        { "from": "https://finance-approver.sajankumarv.tech/mcp", "to": ["https://finance-view-api.sajankumarv.tech"], "scopes": ["finance:view"] },
        { "from": "https://finance-approver.sajankumarv.tech/mcp", "to": ["https://finance-approve-api.sajankumarv.tech"], "scopes": ["finance:approve"] }
      ]
    }
  ]
}
```

## 2. Deploy with Docker

One image runs all four services. Only the two agents are published, and only on
`127.0.0.1`, for your https reverse proxy. The APIs stay on the compose network.

```sh
cp deploy.env.example deploy.env      # IDP_CLIENT_ID / IDP_CLIENT_SECRET from step 1
docker compose --env-file deploy.env up -d --build
docker compose ps                     # all four (healthy)
```

Then point two hosts at them, keeping the `Host` header. With Caddy (automatic TLS):

```caddy
finance-viewer.sajankumarv.tech {
    reverse_proxy 127.0.0.1:8000
}
finance-approver.sajankumarv.tech {
    reverse_proxy 127.0.0.1:8003
}
```

With nginx, `proxy_pass http://127.0.0.1:8000;`, `proxy_set_header Host $host;` and
`proxy_buffering off;` (MCP streams its answers).

Check it from anywhere:

```sh
curl -s https://finance-viewer.sajankumarv.tech/.well-known/oauth-protected-resource/mcp
# {"resource":"https://finance-viewer.sajankumarv.tech/mcp","authorization_servers":["https://demo-auth.sajankumarv.tech"],"scopes_supported":["finance:view"],…}
```

## 3. Run the demo in Claude Code

```sh
claude mcp add --transport http finance-viewer https://finance-viewer.sajankumarv.tech/mcp
claude mcp add --transport http finance-approver https://finance-approver.sajankumarv.tech/mcp
```

In Claude Code, `/mcp` → each server → **Authenticate**. The consent screen shows that the
Viewer asks for `finance:view` only.

1. Ask the Viewer: *"Use finance-viewer to check the Finance View API health."* It works, and
   the answer shows the person (`subject`) and `act` naming the agent.
2. Ask the Viewer: *"Use finance-viewer to check the Finance Approve API health."* **Denied** by
   the identity server.
3. Ask the Approver for the same thing. It works.

## Running locally

```sh
cp .env.example .env    # IDP_CLIENT_ID / IDP_CLIENT_SECRET; resources as http://localhost:…
uv sync
uv run finance-view-api      # :8001
uv run finance-approve-api   # :8002
MCP_AGENT_NAME="Finance Viewer" MCP_SCOPES=finance:view uv run finance-mcp   # :8000/mcp
MCP_AGENT_NAME="Finance Approver" MCP_SCOPES="finance:view finance:approve" \
  MCP_RESOURCE=http://localhost:8003/mcp MCP_PORT=8003 uv run finance-mcp      # :8003/mcp
```

The identity server then needs the `http://localhost` URIs in `OAUTH_RESOURCES` and in the
client's policy. It accepts http only when it isn't running in production mode.

## Notes

- Each agent requires every scope it asks for, so a token without them can't call it at all.
- Exchanged tokens last 5 minutes (`access=5m`). nextidp caches them until a minute before they
  expire, never past the token they came from.
- The containers run as uid 1001 with a read-only filesystem and no capabilities.
