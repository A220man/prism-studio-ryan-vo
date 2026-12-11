from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, JSONResponse
from urllib.parse import urlencode, parse_qs
import jwt
import httpx
import os

router = APIRouter(prefix="/auth", tags=["auth"])

def _get_auth_header(request: Request) -> str | None:
    """Extract the Bearer token from the Authorization header."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[len("Bearer "):]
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
async def get_current_user(request: Request) -> JSONResponse:
    """Get current authenticated user info with roles.

    In a full implementation, would check session/cookie for stored tokens
    obtained from the /callback endpoint. For now, decodes the bearer token.
    """
    token = _get_auth_header(request)
    if not token:
        return JSONResponse(content={"authenticated": False, "detail": "Obtain tokens via /callback first"})
    try:
        decoded = jwt.decode(
            token,
            options={"verify_signature": False},
        )
        user_info = {
            "authenticated": True,
            "username": decoded.get("preferred_username", "unknown"),
        }
        realm_access = decoded.get("realm_access", {})
        user_info["roles"] = realm_access.get("roles", [])
        return JSONResponse(content=user_info)
    except Exception:
        return JSONResponse(content={"authenticated": True, "username": "unknown", "roles": []})


@router.get("/me/require-role/{required_role}")
async def require_role(required_role: str, request: Request) -> JSONResponse:
    """Check if the user has a specific role via bearer token.

    This endpoint expects a bearer token in the Authorization header.
    Returns 200 if the user has the required role, 403 otherwise.
    """
    token = _get_auth_header(request)
    if not token:
        return JSONResponse(content={"detail": "Missing or invalid authorization token"}, status_code=status.HTTP_401_UNAUTHORIZED)
    try:
        decoded = jwt.decode(
            token,
            options={"verify_signature": False},
        )
        user_roles = decoded.get("realm_access", {}).get("roles", [])
        if required_role in user_roles:
            return JSONResponse(content={"has_role": True, "username": decoded.get("preferred_username", "unknown")})
        return JSONResponse(content={"has_role": False, "detail": f"User does not have role: {required_role}"}, status_code=status.HTTP_403_FORBIDDEN)
    except Exception:
        return JSONResponse(content={"detail": "Invalid token"}, status_code=status.HTTP_401_UNAUTHORIZED)
