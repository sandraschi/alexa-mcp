"""The Alexa+ add-on against Amazon's stated rules, end to end with a test client (no network)."""

import base64
import hashlib
import json
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from starlette.testclient import TestClient

from alexa_mcp import addon

BASE = "http://127.0.0.1:10929"
REDIRECT = "https://example.test/alexa/callback"


def _config(tmp: Path) -> addon.AddonConfig:
    return addon.AddonConfig(
        base_url=BASE,
        password="mock-owner-pass",
        client_id="alexa-mock-client",
        client_secret="alexa-mock-secret",
        redirect_uris=(REDIRECT,),
        client_auth="client_secret_post",
        state_file=tmp / "addon_tokens.json",
        health=(("nowhere", "http://127.0.0.1:9/health"),),
        host="127.0.0.1",
        port=10929,
    )


@pytest.fixture()
def config(tmp_path: Path) -> addon.AddonConfig:
    """Add-on settings with mock credentials in a temporary folder."""
    return _config(tmp_path)


@pytest.fixture()
def client(config: addon.AddonConfig) -> TestClient:
    """Start the add-on app for one test."""
    with TestClient(addon.http_app(config), base_url=BASE) as c:
        yield c


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _authorize(client: TestClient, challenge: str) -> str:
    resp = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": "alexa-mock-client",
            "redirect_uri": REDIRECT,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st-123",
            "resource": f"{BASE}/mcp",
        },
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303, 307), resp.text
    location = resp.headers["location"]
    assert location.startswith(f"{BASE}{addon.LOGIN_PATH}?request=")
    return parse_qs(urlparse(location).query)["request"][0]


def _link(client: TestClient) -> dict:
    verifier, challenge = _pkce()
    request_id = _authorize(client, challenge)
    resp = client.post(
        addon.LOGIN_PATH, data={"request": request_id, "password": "mock-owner-pass"}, follow_redirects=False
    )
    assert resp.status_code == 302
    back = urlparse(resp.headers["location"])
    assert f"{back.scheme}://{back.netloc}{back.path}" == REDIRECT
    query = parse_qs(back.query)
    assert query["state"] == ["st-123"]
    token = client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": query["code"][0],
            "redirect_uri": REDIRECT,
            "client_id": "alexa-mock-client",
            "client_secret": "alexa-mock-secret",
            "code_verifier": verifier,
            "resource": f"{BASE}/mcp",
        },
    )
    assert token.status_code == 200, token.text
    return token.json()


def _rpc(client: TestClient, token: str, method: str, params: dict, rid: int, session: str | None) -> tuple:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if session:
        headers["mcp-session-id"] = session
    body = {"jsonrpc": "2.0", "method": method, "params": params}
    if rid:
        body["id"] = rid
    resp = client.post("/mcp", content=json.dumps(body), headers=headers)
    payload = None
    if resp.headers.get("content-type", "").startswith("text/event-stream"):
        for line in resp.text.splitlines():
            if line.startswith("data:"):
                payload = json.loads(line[5:])
    elif resp.content:
        payload = resp.json()
    return resp, payload


def test_metadata_offers_s256_and_no_registration(client: TestClient) -> None:
    meta = client.get("/.well-known/oauth-authorization-server").json()
    assert "S256" in meta["code_challenge_methods_supported"]
    assert "registration_endpoint" not in meta
    prm = client.get("/.well-known/oauth-protected-resource/mcp")
    assert prm.status_code == 200
    assert prm.json()["resource"].rstrip("/").endswith("/mcp")


def test_unauthenticated_call_is_a_bare_401(client: TestClient) -> None:
    resp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert resp.status_code == 401
    assert "www-authenticate" not in {k.lower() for k in resp.headers}


def test_linking_needs_the_owner_password(client: TestClient) -> None:
    _verifier, challenge = _pkce()
    request_id = _authorize(client, challenge)
    page = client.get(addon.LOGIN_PATH, params={"request": request_id})
    assert page.status_code == 200
    assert "Alexa+" in page.text
    wrong = client.post(addon.LOGIN_PATH, data={"request": request_id, "password": "nope"}, follow_redirects=False)
    assert wrong.status_code == 401
    assert "Wrong password" in wrong.text


def test_five_wrong_passwords_end_the_request(client: TestClient) -> None:
    _verifier, challenge = _pkce()
    request_id = _authorize(client, challenge)
    for _ in range(addon.MAX_LOGIN_TRIES):
        client.post(addon.LOGIN_PATH, data={"request": request_id, "password": "nope"}, follow_redirects=False)
    late = client.post(
        addon.LOGIN_PATH, data={"request": request_id, "password": "mock-owner-pass"}, follow_redirects=False
    )
    assert late.status_code == 410


def test_full_link_then_tools(client: TestClient) -> None:
    tokens = _link(client)
    assert tokens["token_type"].lower() == "bearer"
    assert tokens.get("refresh_token")
    init_params = {
        "protocolVersion": "2025-11-25",
        "capabilities": {},
        "clientInfo": {"name": "alexa-plus-test", "version": "0"},
    }
    resp, payload = _rpc(client, tokens["access_token"], "initialize", init_params, 1, None)
    assert resp.status_code == 200, resp.text
    session = resp.headers.get("mcp-session-id")
    _rpc(client, tokens["access_token"], "notifications/initialized", {}, 0, session)
    resp, payload = _rpc(client, tokens["access_token"], "tools/list", {}, 2, session)
    assert resp.status_code == 200, resp.text
    names = {t["name"] for t in payload["result"]["tools"]}
    assert names == {"fleet_status", "recent_alexa_sessions"}
    resp, payload = _rpc(
        client, tokens["access_token"], "tools/call", {"name": "fleet_status", "arguments": {}}, 3, session
    )
    assert resp.status_code == 200, resp.text
    assert "down: nowhere" in json.dumps(payload["result"])


def test_tokens_survive_a_restart(config: addon.AddonConfig) -> None:
    with TestClient(addon.http_app(config), base_url=BASE) as c:
        tokens = _link(c)
    again = addon.OwnerOAuthProvider(config)
    assert tokens["access_token"] in again.access_tokens
    assert tokens["refresh_token"] in again.refresh_tokens


def test_unknown_clients_cannot_start_linking(client: TestClient) -> None:
    _verifier, challenge = _pkce()
    resp = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": "someone-else",
            "redirect_uri": REDIRECT,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "x",
        },
        follow_redirects=False,
    )
    assert resp.status_code in (400, 401)


def test_missing_settings_stop_the_server(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ALEXA_ADDON_BASE_URL", "ALEXA_ADDON_PASSWORD", "ALEXA_ADDON_CLIENT_ID"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit, match="ALEXA_ADDON_PASSWORD"):
        addon.AddonConfig.from_env()


def test_health_spec_parsing() -> None:
    assert addon.parse_health("a=http://x/h, bad, b=ftp://y, c=https://z/ok") == (
        ("a", "http://x/h"),
        ("c", "https://z/ok"),
    )
