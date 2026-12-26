"""Finance MCP server, at MCP_RESOURCE (default http://localhost:8000/mcp).

An MCP client (Claude) that calls it without a token gets a 401 naming this server's protected
resource metadata, finds the identity server there, and signs the person in. The token it
then sends is meant for this MCP server alone, so the tools never pass it on: each exchanges
it (RFC 8693) for a token meant for one finance API, with this server's own confidential
client (IDP_CLIENT_ID, IDP_CLIENT_SECRET), and calls the API with that.
"""

from http import HTTPStatus
from urllib.parse import urlsplit

import httpx
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from nextidp.aio import Idp
from nextidp.errors import IdpError
from nextidp.mcp import TokenVerifier, auth_settings

from mcp_auth.settings import (
    APPROVE_SCOPE,
    FINANCE_APPROVE,
    FINANCE_VIEW,
    MCP,
    MCP_AGENT_NAME,
    MCP_SCOPES,
    VIEW_SCOPE,
    Service,
)

idp = Idp(audience=MCP.resource)  # IDP_ISSUER, IDP_CLIENT_ID, IDP_CLIENT_SECRET

# Claude asks for the scopes in scopes_supported when it signs the person in, and the exchange
# only passes on scopes the person's token already has: an agent that asks for finance:view
# alone can't get a token for the Finance Approve API. Every scope the agent asks for is
# required to call it at all.
_auth = auth_settings(idp, required_scopes=MCP_SCOPES).model_copy(
    update={"scopes_supported": MCP_SCOPES}
)

server = MCPServer(
    MCP_AGENT_NAME,
    instructions=(
        f"The {MCP_AGENT_NAME} agent: calls the Finance View and Finance Approve APIs as the "
        f"signed-in person, with the scopes they gave it ({', '.join(MCP_SCOPES)})."
    ),
    token_verifier=TokenVerifier(idp),
    auth=_auth,
)


async def _call_as_person(service: Service, scope: str, path: str) -> dict[str, object]:
    caller = get_access_token()
    if caller is None:
        raise ToolError("No signed-in person on this request.")
    try:
        token = await idp.exchange_token(caller.token, resource=service.resource, scopes=[scope])
    except IdpError as error:
        if error.status not in (HTTPStatus.BAD_REQUEST, HTTPStatus.FORBIDDEN):
            # Not a decision about the person: the identity server is down or failing, or it
            # doesn't accept this server's own client credentials (401).
            raise ToolError(
                f"Couldn't get a token for {service.resource}: this is a problem between the "
                f"{MCP_AGENT_NAME} agent and the identity server, not a denial. {error.message}"
            ) from error
        # The identity server's decision, not this server's: the person's token for this agent
        # has no `scope`, or the policy doesn't allow it.
        raise ToolError(
            f"Access denied: the {MCP_AGENT_NAME} agent may not call {service.resource} "
            f"(needs {scope}; this agent's token has {' '.join(caller.scopes) or 'no scopes'}). "
            f"Identity server: {error.message}"
        ) from error
    try:
        async with httpx.AsyncClient(base_url=service.url, timeout=10) as client:
            response = await client.get(path, headers={"Authorization": f"Bearer {token}"})
    except httpx.RequestError as error:
        raise ToolError(
            f"Couldn't reach {service.url}{path} ({type(error).__name__}). Is the API running?"
        ) from error
    if response.status_code != 200:
        raise ToolError(
            f"{service.url}{path} answered {response.status_code}: "
            f"{response.headers.get('www-authenticate') or response.text}"
        )
    body: dict[str, object] = response.json()
    return body


@server.tool()
async def whoami() -> dict[str, object]:
    """Who this MCP server sees calling it: the person, the MCP client and the token's scopes."""
    caller = get_access_token()
    if caller is None:
        raise ToolError("No signed-in person on this request.")
    return {
        "agent": MCP_AGENT_NAME,
        "subject": caller.subject,
        "client_id": caller.client_id,
        "scopes": caller.scopes,
        "expires_at": caller.expires_at,
    }


@server.tool()
async def finance_view_health() -> dict[str, object]:
    """Call the Finance View API's /health as the signed-in person (finance:view)."""
    return await _call_as_person(FINANCE_VIEW, VIEW_SCOPE, "/health")


@server.tool()
async def finance_approve_health() -> dict[str, object]:
    """Call the Finance Approve API's /health as the signed-in person (finance:approve)."""
    return await _call_as_person(FINANCE_APPROVE, APPROVE_SCOPE, "/health")


def _transport_security() -> TransportSecuritySettings:
    """DNS rebinding protection: this machine, plus MCP_RESOURCE's public host (behind a proxy)."""
    public = urlsplit(MCP.resource)
    return TransportSecuritySettings(
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", public.netloc],
        allowed_origins=[
            "http://127.0.0.1:*",
            "http://localhost:*",
            "http://[::1]:*",
            f"{public.scheme}://{public.netloc}",
        ],
    )


def main() -> None:
    server.run(
        "streamable-http",
        host=MCP.host,
        port=MCP.port,
        streamable_http_path=urlsplit(MCP.resource).path or "/mcp",
        transport_security=_transport_security(),
    )


if __name__ == "__main__":
    main()
