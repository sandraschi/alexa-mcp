"""Tests for alexa_mcp.auth."""

import base64

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from alexa_mcp.auth import authenticate


def _make_app() -> FastAPI:
    """Minimal FastAPI app that requires authentication."""
    app = FastAPI()

    @app.get("/protected", dependencies=[Depends(authenticate)])
    async def protected() -> dict[str, bool]:
        return {"ok": True}

    return app


@pytest.fixture()
def auth_client() -> TestClient:
    """Client for the protected test app."""
    return TestClient(_make_app(), raise_server_exceptions=False)


@pytest.fixture()
def creds(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configure a mock web login."""
    monkeypatch.setenv("ALEXA_WEB_USER", "joe.mocky")
    monkeypatch.setenv("ALEXA_WEB_PASS", "mock-pass-1")


def _basic(user: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def test_correct_credentials_allowed(auth_client: TestClient, creds: None) -> None:
    resp = auth_client.get("/protected", headers={"Authorization": _basic("joe.mocky", "mock-pass-1")})
    assert resp.status_code == 200


def test_wrong_password_rejected(auth_client: TestClient, creds: None) -> None:
    resp = auth_client.get("/protected", headers={"Authorization": _basic("joe.mocky", "wrongpass")})
    assert resp.status_code == 401


def test_wrong_username_rejected(auth_client: TestClient, creds: None) -> None:
    resp = auth_client.get("/protected", headers={"Authorization": _basic("attacker", "mock-pass-1")})
    assert resp.status_code == 401


def test_no_credentials_rejected(auth_client: TestClient, creds: None) -> None:
    resp = auth_client.get("/protected")
    assert resp.status_code == 401


def test_custom_env_credentials(auth_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALEXA_WEB_USER", "alice")
    monkeypatch.setenv("ALEXA_WEB_PASS", "s3cr3t!")

    resp = auth_client.get("/protected", headers={"Authorization": _basic("alice", "s3cr3t!")})
    assert resp.status_code == 200


def test_non_ascii_password_is_refused_not_crashed(auth_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # HTTP Basic is decoded as ASCII by FastAPI, so such a password cannot be sent; it must fail cleanly (401)
    monkeypatch.setenv("ALEXA_WEB_USER", "hannes")
    monkeypatch.setenv("ALEXA_WEB_PASS", "Gr\u00fc\u00df Gott")

    resp = auth_client.get("/protected", headers={"Authorization": _basic("hannes", "Gruss Gott")})
    assert resp.status_code == 401


def test_unset_env_refuses_with_503(auth_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # the old built-in fallback login must never work again: unset means locked
    monkeypatch.delenv("ALEXA_WEB_USER", raising=False)
    monkeypatch.delenv("ALEXA_WEB_PASS", raising=False)

    resp = auth_client.get("/protected", headers={"Authorization": _basic("sandra", "vienna2026")})
    assert resp.status_code == 503
    assert "ALEXA_WEB_PASS" in resp.json()["detail"]


def test_empty_password_refuses(auth_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALEXA_WEB_USER", "joe.mocky")
    monkeypatch.setenv("ALEXA_WEB_PASS", "")

    resp = auth_client.get("/protected", headers={"Authorization": _basic("joe.mocky", "")})
    assert resp.status_code == 503
