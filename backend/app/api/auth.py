from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, JSONResponse
from urllib.parse import urlencode, parse_qs
import httpx
import os

router = APIRouter(prefix="/auth", tags=["auth"])

KEYCLOAK_URL = os.getenv("KEYCLOAK_URL", "http://localhost:8080")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "prism-studio")
KEYCLOAK_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "prism-frontend")
KEYCLOAK_CLIENT_SECRET = os.getenv("KEYCLOAK_CLIENT_SECRET", "dev-secret-change-in-production")
KEYCLOAK_REDIRECT_URI = os.getenv("KEYCLOAK_REDIRECT_URI", "http://localhost:8000/auth/callback")


def _keycloak_auth_url(state: str | None = None) -> str:
    params: dict[str, str] = {
        "client_id": KEYCLOAK_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": KEYCLOAK_REDIRECT_URI,
        "scope": "openid email profile",
    }
    if state:
        params["state"] = state
    return f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/auth?{urlencode(params)}"


@router.get("/login")
async def login() -> RedirectResponse:
    """Redirect to Keycloak login page."""
    auth_url = _keycloak_auth_url()
    return RedirectResponse(url=auth_url)


@router.get("/logout")
async def logout(request: Request) -> RedirectResponse:
    """Redirect to Keycloak logout, clearing local session."""
    next_url = str(request.url_for("login"))  # redirect back to login page after Keycloak logout
    end_session_url = (
        f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/logout?"
        f"redirect_uri={KEYCLOAK_REDIRECT_URI}&post_logout_redirect_uri={next_url}"
    )
    return RedirectResponse(url=end_session_url)


@router.get("/callback")
async def callback(code: str, state: str | None = None) -> JSONResponse:
    """Exchange authorization code for tokens."""
    token_url = (
        f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/token"
    )
    token_data = {
        "grant_type": "authorization_code",
        "client_id": KEYCLOAK_CLIENT_ID,
        "client_secret": KEYCLOAK_CLIENT_SECRET,
        "code": code,
        "redirect_uri": KEYCLOAK_REDIRECT_URI,
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(token_url, data=token_data, timeout=30.0)
    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Keycloak token exchange failed: {resp.text}",
        )
    tokens = resp.json()
    # Return user info and tokens; in production these would be stored in a session cookie
    return JSONResponse(content={"tokens": tokens, "state": state})
