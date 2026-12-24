"""Finance View API: its own resource, protected by the finance:view scope."""

from mcp_auth.api import create_api, serve
from mcp_auth.settings import FINANCE_VIEW, VIEW_SCOPE

app = create_api("Finance View API", FINANCE_VIEW, VIEW_SCOPE)


def main() -> None:
    serve(app, FINANCE_VIEW)


if __name__ == "__main__":
    main()
