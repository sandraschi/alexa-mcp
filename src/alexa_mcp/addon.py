"""Alexa+ add-on: a small, separate MCP server that Alexa+ can call ("ask the fleet").

Alexa+ for Builders makes Alexa+ an MCP client. Its rules (Amazon developer docs, Dec 2026): Streamable HTTP;
OAuth 2.1 authorization code with PKCE S256 and the ``resource`` parameter; no Dynamic Client Registration (the
Alexa client is registered up front); unauthenticated requests get a 401 *without* a ``WWW-Authenticate``
header; metadata at ``/.well-known/oauth-protected-resource`` and ``/.well-known/oauth-authorization-server``;
answers within about 500 ms.

This module meets them with FastMCP's OAuth provider:

* one owner: authorizing sends the owner to a password page (``ALEXA_ADDON_PASSWORD``) instead of approving
  silently, so linking Alexa needs Sandra's password once;
* pre-registered clients only (``ALEXA_ADDON_CLIENT_ID``, ``ALEXA_ADDON_CLIENT_SECRET``,
  ``ALEXA_ADDON_REDIRECT_URIS`` from the Alexa developer console), registration endpoint off;
* tokens saved to ``<data dir>/addon_tokens.json`` so a restart does not unlink Alexa;
* a curated, read-only tool set: fleet health and recent Alexa sessions. No shell, no files, no purchases.

Run ``alexa-mcp-addon`` (binds 127.0.0.1:10929) behind an HTTPS tunnel such as Tailscale Funnel, with
``ALEXA_ADDON_BASE_URL`` set to the public https URL. It refuses to start while a setting is missing.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import secrets
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from fastmcp import FastMCP
from fastmcp.server.auth.auth import ClientRegistrationOptions, RevocationOptions
from fastmcp.server.auth.providers.in_memory import InMemoryOAuthProvider
from mcp.server.auth.provider import AccessToken, AuthorizationParams, AuthorizeError, RefreshToken
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .session_archive import list_sessions

logger = logging.getLogger("alexa-mcp-addon")

DEFAULT_PORT = 10929
LOGIN_PATH = "/addon/login"
PENDING_SECONDS = 600
MAX_LOGIN_TRIES = 5
HEALTH_TIMEOUT_S = 0.4


@dataclass(frozen=True)
class AddonConfig:
    """Everything the add-on needs, read from the environment."""

    base_url: str
    password: str
    client_id: str
    client_secret: str
    redirect_uris: tuple[str, ...]
    client_auth: str
    state_file: Path
    health: tuple[tuple[str, str], ...]
    host: str
    port: int

    @classmethod
    def from_env(cls) -> AddonConfig:
        """Read the settings; raise SystemExit naming every missing one."""
        need = {
            "ALEXA_ADDON_BASE_URL": "public https URL of this server (e.g. the Tailscale Funnel address)",
            "ALEXA_ADDON_PASSWORD": "owner password asked once when Alexa is linked",
            "ALEXA_ADDON_CLIENT_ID": "client id of the Alexa add-on's account linking",
            "ALEXA_ADDON_CLIENT_SECRET": "client secret of the Alexa add-on's account linking",
            "ALEXA_ADDON_REDIRECT_URIS": "comma-separated redirect URLs Amazon gives for account linking",
        }
        missing = [f"{k} ({why})" for k, why in need.items() if not os.getenv(k, "").strip()]
        if missing:
            raise SystemExit("alexa-mcp-addon is not configured; set:\n  " + "\n  ".join(missing))
        base = os.environ["ALEXA_ADDON_BASE_URL"].strip().rstrip("/")
        if not base.startswith("https://") and not base.startswith("http://127.0.0.1"):
            raise SystemExit("ALEXA_ADDON_BASE_URL must be https (Alexa+ only calls https endpoints)")
        data = Path(os.getenv("ALEXA_MCP_DATA_DIR", str(Path.home() / ".alexa-mcp")))
        return cls(
            base_url=base,
            password=os.environ["ALEXA_ADDON_PASSWORD"],
            client_id=os.environ["ALEXA_ADDON_CLIENT_ID"].strip(),
            client_secret=os.environ["ALEXA_ADDON_CLIENT_SECRET"].strip(),
            redirect_uris=tuple(u.strip() for u in os.environ["ALEXA_ADDON_REDIRECT_URIS"].split(",") if u.strip()),
            client_auth=os.getenv("ALEXA_ADDON_CLIENT_AUTH", "client_secret_post").strip(),
            state_file=data / "addon_tokens.json",
            health=parse_health(os.getenv("ALEXA_ADDON_HEALTH", "alexa-mcp=http://127.0.0.1:10801/api/health")),
            host=os.getenv("ALEXA_ADDON_HOST", "127.0.0.1"),
            port=int(os.getenv("ALEXA_ADDON_PORT", str(DEFAULT_PORT))),
        )


def parse_health(spec: str) -> tuple[tuple[str, str], ...]:
    """Parse ``name=url,name=url`` into pairs, skipping malformed entries."""
    pairs = []
    for item in spec.split(","):
        name, sep, url = item.partition("=")
        if sep and name.strip() and url.strip().startswith(("http://", "https://")):
            pairs.append((name.strip(), url.strip()))
    return tuple(pairs)


class OwnerOAuthProvider(InMemoryOAuthProvider):
    """Single-owner authorization server with pre-registered clients and saved tokens."""

    def __init__(self, config: AddonConfig) -> None:
        super().__init__(
            base_url=config.base_url,
            client_registration_options=ClientRegistrationOptions(enabled=False),
            revocation_options=RevocationOptions(enabled=True),
        )
        self.config = config
        self.pending: dict[str, tuple[OAuthClientInformationFull, AuthorizationParams, float, int]] = {}
        self.clients[config.client_id] = OAuthClientInformationFull(
            client_id=config.client_id,
            client_secret=config.client_secret,
            redirect_uris=[AnyUrl(u) for u in config.redirect_uris],
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            token_endpoint_auth_method=config.client_auth,
            client_name="Alexa+",
        )
        self._load()

    # -- the owner approves on a password page instead of an automatic grant

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        """Park the request and send the owner to the login page."""
        if client.client_id not in self.clients:
            raise AuthorizeError(error="unauthorized_client", error_description="Client not registered.")
        now = time.time()
        self.pending = {k: v for k, v in self.pending.items() if v[2] > now}
        request_id = secrets.token_urlsafe(24)
        self.pending[request_id] = (client, params, now + PENDING_SECONDS, 0)
        return f"{self.config.base_url}{LOGIN_PATH}?request={request_id}"

    def pending_client(self, request_id: str) -> str | None:
        """Name of the client waiting on this request, or None when unknown or expired."""
        entry = self.pending.get(request_id)
        if entry is None or entry[2] < time.time():
            return None
        return entry[0].client_name or entry[0].client_id

    async def approve(self, request_id: str, password: str) -> str | None:
        """Check the owner password; on success return the client redirect carrying the code."""
        entry = self.pending.get(request_id)
        if entry is None or entry[2] < time.time():
            self.pending.pop(request_id, None)
            return None
        client, params, expires, tries = entry
        if not secrets.compare_digest(password.encode(), self.config.password.encode()):
            if tries + 1 >= MAX_LOGIN_TRIES:
                self.pending.pop(request_id, None)
            else:
                self.pending[request_id] = (client, params, expires, tries + 1)
            return None
        self.pending.pop(request_id, None)
        return await super().authorize(client, params)

    # -- tokens survive a restart

    async def exchange_authorization_code(self, client, authorization_code) -> OAuthToken:  # noqa: ANN001
        """Issue tokens for a code, then save them."""
        token = await super().exchange_authorization_code(client, authorization_code)
        self._save()
        return token

    async def exchange_refresh_token(self, client, refresh_token, scopes) -> OAuthToken:  # noqa: ANN001
        """Rotate tokens, then save them."""
        token = await super().exchange_refresh_token(client, refresh_token, scopes)
        self._save()
        return token

    async def revoke_token(self, token) -> None:  # noqa: ANN001
        """Revoke, then save."""
        await super().revoke_token(token)
        self._save()

    def _save(self) -> None:
        state = {
            "access": {k: v.model_dump(mode="json") for k, v in self.access_tokens.items()},
            "refresh": {k: v.model_dump(mode="json") for k, v in self.refresh_tokens.items()},
            "a2r": self._access_to_refresh_map,
            "r2a": self._refresh_to_access_map,
        }
        path = self.config.state_file
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        tmp.replace(path)

    def _load(self) -> None:
        path = self.config.state_file
        if not path.is_file():
            return
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            now = time.time()
            for k, v in state.get("access", {}).items():
                token = AccessToken.model_validate(v)
                if token.expires_at is None or token.expires_at > now:
                    self.access_tokens[k] = token
            for k, v in state.get("refresh", {}).items():
                self.refresh_tokens[k] = RefreshToken.model_validate(v)
            self._access_to_refresh_map.update(state.get("a2r", {}))
            self._refresh_to_access_map.update(state.get("r2a", {}))
        except (OSError, ValueError) as err:
            logger.warning("addon token file unreadable, starting unlinked: %s", err)


class NoChallengeOn401:
    """ASGI middleware: drop ``WWW-Authenticate`` from 401 responses, as Alexa+ requires."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass the request on, filtering the header from 401 starts."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def filtered(message: Message) -> None:
            if message["type"] == "http.response.start" and message.get("status") == 401:
                message = dict(message)
                message["headers"] = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"www-authenticate"]
            await send(message)

        await self.app(scope, receive, filtered)


def _login_page(client: str, request_id: str, error: str = "") -> HTMLResponse:
    """High-contrast password page for linking Alexa."""
    note = f'<p class="err">{html.escape(error)}</p>' if error else ""
    body = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Link {html.escape(client)}</title>
<style>body{{font-family:system-ui,sans-serif;background:#fff;color:#111;max-width:28rem;margin:4rem auto;padding:0 1rem}}
input,button{{font-size:1.1rem;padding:.6rem;width:100%;box-sizing:border-box;margin:.4rem 0}}
button{{background:#111;color:#fff;border:0}}.err{{color:#a00;font-weight:600}}</style></head><body>
<h1>Link {html.escape(client)}</h1><p>{html.escape(client)} asks to use the fleet add-on on this server.
Enter the owner password to allow it.</p>{note}
<form method="post" action="{LOGIN_PATH}"><input type="hidden" name="request" value="{html.escape(request_id)}">
<input type="password" name="password" autocomplete="current-password" autofocus required>
<button type="submit">Allow</button></form></body></html>"""
    return HTMLResponse(body, status_code=401 if error else 200)


async def _probe(client: httpx.AsyncClient, name: str, url: str) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        resp = await client.get(url)
        up = resp.status_code < 500
        detail = f"HTTP {resp.status_code}"
    except httpx.HTTPError as err:
        up = False
        detail = type(err).__name__
    return {"name": name, "up": up, "detail": detail, "ms": round((time.perf_counter() - started) * 1000)}


def build(config: AddonConfig) -> tuple[FastMCP, OwnerOAuthProvider]:
    """Build the add-on server and its authorization provider."""
    provider = OwnerOAuthProvider(config)
    mcp = FastMCP(
        "alexa-fleet",
        instructions=(
            "Sandra's home server fleet. Use fleet_status to say which services are running and "
            "recent_alexa_sessions to recall what was asked of Alexa recently. Keep spoken answers short."
        ),
        auth=provider,
    )

    @mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
    async def fleet_status() -> dict[str, Any]:
        """Which fleet services are up right now (each checked with a short timeout)."""
        async with httpx.AsyncClient(timeout=HEALTH_TIMEOUT_S) as client:
            results = await asyncio.gather(*(_probe(client, n, u) for n, u in config.health))
        down = [r["name"] for r in results if not r["up"]]
        summary = (
            f"All {len(results)} services are up."
            if not down
            else f"{len(results) - len(down)} of {len(results)} up; down: {', '.join(down)}."
        )
        return {"summary": summary, "services": list(results)}

    @mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
    async def recent_alexa_sessions(limit: int = 5) -> dict[str, Any]:
        """List the last few things the fleet asked Alexa through the acoustic bridge, newest first."""
        sessions = list_sessions(limit=max(1, min(limit, 20)))
        items = [
            {"when": s.get("ts"), "asked": s.get("command"), "answer": s.get("response")}
            for s in sessions
            if isinstance(s, dict)
        ]
        return {"count": len(items), "sessions": items}

    @mcp.custom_route(LOGIN_PATH, methods=["GET", "POST"])
    async def login(request: Request) -> Response:
        if request.method == "GET":
            request_id = request.query_params.get("request", "")
            client = provider.pending_client(request_id)
            if client is None:
                return HTMLResponse("This link request has expired. Start linking again from the Alexa app.", 410)
            return _login_page(client, request_id)
        form = await request.form()
        request_id = str(form.get("request", ""))
        client = provider.pending_client(request_id)
        if client is None:
            return HTMLResponse("This link request has expired. Start linking again from the Alexa app.", 410)
        target = await provider.approve(request_id, str(form.get("password", "")))
        if target is None:
            if provider.pending_client(request_id) is None:
                return HTMLResponse("Too many wrong passwords. Start linking again from the Alexa app.", 410)
            return _login_page(client, request_id, "Wrong password.")
        return RedirectResponse(target, status_code=302)

    return mcp, provider


def http_app(config: AddonConfig):  # noqa: ANN201
    """Build the ASGI app: MCP at /mcp, OAuth endpoints and metadata, no 401 challenge header."""
    mcp, _provider = build(config)
    return mcp.http_app(path="/mcp", middleware=[Middleware(NoChallengeOn401)])


def main() -> None:
    """Entry point for ``alexa-mcp-addon``."""
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s | %(levelname)-8s | %(message)s")
    config = AddonConfig.from_env()
    import uvicorn

    logger.info("alexa-fleet add-on on %s:%s, public %s/mcp", config.host, config.port, config.base_url)
    uvicorn.run(http_app(config), host=config.host, port=config.port)


if __name__ == "__main__":
    main()
