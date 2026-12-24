"""Settings shared by the two finance APIs and the MCP server, read from the environment
(and from a .env file in the working directory, when there is one).

Each resource URI must match an entry in the identity server's OAUTH_RESOURCES exactly:
it is the `aud` every access token for that service carries.
"""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

VIEW_SCOPE = "finance:view"
APPROVE_SCOPE = "finance:approve"


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default


@dataclass(frozen=True)
class Service:
    resource: str
    """The URI the identity server knows this service by (the token's audience)."""
    url: str
    """Where the service listens, for callers."""
    host: str
    port: int


FINANCE_VIEW = Service(
    resource=_env("FINANCE_VIEW_RESOURCE", "http://localhost:8001"),
    url=_env("FINANCE_VIEW_URL", "http://localhost:8001"),
    host=_env("FINANCE_VIEW_HOST", "127.0.0.1"),
    port=int(_env("FINANCE_VIEW_PORT", "8001")),
)

FINANCE_APPROVE = Service(
    resource=_env("FINANCE_APPROVE_RESOURCE", "http://localhost:8002"),
    url=_env("FINANCE_APPROVE_URL", "http://localhost:8002"),
    host=_env("FINANCE_APPROVE_HOST", "127.0.0.1"),
    port=int(_env("FINANCE_APPROVE_PORT", "8002")),
)

MCP = Service(
    resource=_env("MCP_RESOURCE", "http://localhost:8000/mcp"),
    url=_env("MCP_RESOURCE", "http://localhost:8000/mcp"),
    host=_env("MCP_HOST", "127.0.0.1"),
    port=int(_env("MCP_PORT", "8000")),
)

# One codebase, two agents: each MCP server process is an agent with its own resource and the
# scopes it asks the person for at sign-in. The "Finance Viewer" agent asks for finance:view only,
# so the identity server refuses it a token for the Finance Approve API.
MCP_AGENT_NAME = _env("MCP_AGENT_NAME", "Finance Approver")
MCP_SCOPES = _env("MCP_SCOPES", f"{VIEW_SCOPE} {APPROVE_SCOPE}").split()
