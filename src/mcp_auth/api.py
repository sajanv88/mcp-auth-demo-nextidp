"""A finance API: one resource on the identity server, one scope, and a /health endpoint that
needs an access token for this resource with that scope.

nextidp checks each JWT locally against the issuer's keys: signature, `typ` at+jwt, issuer,
audience (this API's resource URI), expiry and the scope. A missing or bad token is a 401, a
missing scope a 403 (both with RFC 6750's WWW-Authenticate), and a token that can't be checked
right now, for example while the identity server is down, a 503.
"""

from typing import Annotated

import uvicorn
from fastapi import FastAPI, Security
from nextidp import AccessToken
from nextidp.fastapi import Idp

from mcp_auth.settings import Service


def create_api(title: str, service: Service, scope: str) -> FastAPI:
    idp = Idp(audience=service.resource)  # issuer from IDP_ISSUER
    app = FastAPI(title=title, lifespan=idp.lifespan)
    idp.install(app)

    @app.get("/health")
    async def health(
        token: Annotated[AccessToken, Security(idp.require_token, scopes=[scope])],
    ) -> dict[str, object]:
        return {
            "status": "ok",
            "service": title,
            "resource": service.resource,
            "caller": {
                "subject": token.subject,
                "client_id": token.client_id,
                "is_service": token.is_service,
                "scopes": list(token.scopes),
                # Set when another service (the MCP server) exchanged the person's token.
                "act": token.claims.get("act"),
            },
        }

    return app


def serve(app: FastAPI, service: Service) -> None:
    uvicorn.run(app, host=service.host, port=service.port)
