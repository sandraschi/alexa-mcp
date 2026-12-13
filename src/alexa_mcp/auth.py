"""Authentication for the Alexa MCP web interface.

There are no built-in credentials. Set ``ALEXA_WEB_USER`` and ``ALEXA_WEB_PASS`` in the environment (see
``.env.example``); until both are set every protected route answers 503 and says what to set, so the dashboard
can never run with a password that is known from the source code.
"""

import os
from secrets import compare_digest

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

security = HTTPBasic()

NOT_CONFIGURED = (
    "Web login is not configured: set ALEXA_WEB_USER and ALEXA_WEB_PASS in the environment (see .env.example)."
)


def configured_credentials() -> tuple[str, str] | None:
    """Return the expected user and password, or None when either is missing."""
    user = os.getenv("ALEXA_WEB_USER", "").strip()
    password = os.getenv("ALEXA_WEB_PASS", "")
    if not user or not password:
        return None
    return user, password


def authenticate(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    """Check HTTP Basic credentials against ALEXA_WEB_USER and ALEXA_WEB_PASS."""
    expected = configured_credentials()
    if expected is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=NOT_CONFIGURED)
    # compare bytes: compare_digest refuses non-ASCII str
    user_ok = compare_digest(credentials.username.encode(), expected[0].encode())
    pass_ok = compare_digest(credentials.password.encode(), expected[1].encode())
    if not (user_ok and pass_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username
