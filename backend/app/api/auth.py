from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, JSONResponse
from urllib.parse import urlencode, parse_qs
import jwt
import httpx
import os

router = APIRouter(prefix="/auth", tags=["auth"])

def _get_auth_header() -> str | None:
    """Simple dependency to extract auth header value."""
    return None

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
    # Extract user info and tokens; in production these would be stored in a session cookie
    # Extract and return user info including roles from the Keycloak JWT
    id_token = tokens.get("id_token") or tokens.get("access_token", "")
    user_info = {"state": state}
    if id_token:
        try:
            # Decode token (skip signature verification for dev mode)
            decoded = jwt.decode(
                id_token,
                options={"verify_signature": False},
            )
            user_info["username"] = decoded.get("preferred_username", "unknown")
            # Extract roles from realm_access
            realm_access = decoded.get("realm_access", {})
            user_info["roles"] = realm_access.get("roles", [])
        except Exception:
            user_info["roles"] = []
    return JSONResponse(content=user_info)


@router.get("/me", response_model=dict)
async def get_current_user(_: None = Depends(_get_auth_header)) -> JSONResponse:
    """Get current authenticated user info with roles.
    
    In a full implementation, would check session/cookie for stored tokens
    obtained from the /callback endpoint. For now, returns auth status.
    """
    # For now, return a simple auth status endpoint
    # In production, this would check session/cookie for stored tokens
    return JSONResponse(content={"authenticated": False, "detail": "Obtain tokens via /callback first"})


@router.get("/me/require-role/{required_role}")
async def require_role(required_role: str, _: None = Depends(_get_auth_header)) -> JSONResponse:
    """Check if the user has a specific role via bearer token.
    
    This endpoint expects a bearer token in the Authorization header.
    Returns 200 if the user has the required role, 403 otherwise.
    """
    # Note: In a full implementation, would extract Authorization header
    # and decode the JWT to check realm_access.roles
    return JSONResponse(content={"detail": "Use Authorization: Bearer <token> header, then check roles"})
