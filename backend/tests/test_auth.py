import pytest
from httpx import AsyncClient, ASGITransport
from app.main import create_app


@pytest.fixture(scope="function")
def client():
    app = create_app()
    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")
    yield client
    import asyncio
    asyncio.run(client.aclose())


@pytest.mark.asyncio
async def test_auth_login_endpoint_returns_redirect(client: AsyncClient):
    """Test that the /api/v1/auth/login endpoint returns a redirect to Keycloak."""
    response = await client.get("/api/v1/auth/login")
    assert response.status_code == 307  # Redirect status
    location = response.headers.get("location", "")
    assert "keycloak" in location.lower() or location.startswith("http://localhost:8080")


@pytest.mark.asyncio
async def test_auth_logout_endpoint_returns_redirect(client: AsyncClient):
    """Test that the /api/v1/auth/logout endpoint returns a redirect to Keycloak."""
    response = await client.get("/api/v1/auth/logout")
    assert response.status_code == 307  # Redirect status to Keycloak logout
    location = response.headers.get("location", "")
    assert "keycloak" in location.lower() or "logout" in location.lower()


@pytest.mark.asyncio
async def test_auth_routes_registered(client: AsyncClient):
    """Test that all auth routes are registered in the FastAPI app."""
    # Verify routes exist by checking the app's route list
    from app.main import app as fastapi_app
    auth_routes = [r.path for r in fastapi_app.routes if hasattr(r, "path") and "/auth" in r.path]
    assert any("/auth/login" in r for r in auth_routes), "Login route not registered"
    assert any("/auth/logout" in r for r in auth_routes), "Logout route not registered"
    assert any("/auth/callback" in r for r in auth_routes), "Callback route not registered"
