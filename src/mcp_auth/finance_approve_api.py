"""Finance Approve API: its own resource, protected by the finance:approve scope."""

from mcp_auth.api import create_api, serve
from mcp_auth.settings import APPROVE_SCOPE, FINANCE_APPROVE

app = create_api("Finance Approve API", FINANCE_APPROVE, APPROVE_SCOPE)


def main() -> None:
    serve(app, FINANCE_APPROVE)


if __name__ == "__main__":
    main()
