# Product development plan

Each round completes one feature or repair. Future items are planned, not implemented claims.

## Current round

multi-language

## Roadmap

### skeleton — FastAPI + React skeleton with health endpoint

Status: done

Acceptance:
- Backend health endpoint returns 200 with version
- Frontend builds and loads
- Docker compose brings up backend + frontend
- Basic tests pass

Implementation: `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/core/database.py`, `backend/app/api/health.py`, `backend/app/api/graph.py`, `backend/tests/test_health.py`, `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/api/client.ts`, `frontend/src/test-setup.ts`, `frontend/src/App.test.tsx`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `compose.yaml`, `keycloak/realm.json`, `.env.example`, `.gitignore`, `portfolio.json`, `README.md`, `CHANGELOG.md`, `LICENSE`, `.github/workflows/ci.yml`

Tests: `backend/tests/test_health.py`, `frontend/src/App.test.tsx`

### ast-parsing — Deterministic AST parsing for Python files

Status: done

Acceptance:
- Parse Python files into nodes (functions, classes, imports, lambdas, comprehensions, try/except/finally, with/async with)
- Extract edges (calls, imports, inheritance, containment)
- Store in SQLite with pagination

Implementation: `backend/app/services/ast_parser.py`, `backend/app/models/graph.py`, `backend/app/core/database.py`, `backend/app/api/graph.py`

Tests: `backend/tests/test_ast_parser.py`, `backend/tests/test_health.py`

### graph-api — Graph query API with filtering

Status: done

Acceptance:
- Query nodes by type/name
- Query edges by type
- Export graph as JSON/GraphML

Implementation: `backend/app/api/graph.py`, `backend/app/models/graph.py`, `backend/app/core/database.py`, `frontend/src/api/client.ts`

Tests: `backend/tests/test_health.py`

### frontend-dashboard — React dashboard with graph visualization

Status: done

Acceptance:
- File tree with parse status
- Graph view with nodes/edges
- Search and filter

Implementation: `frontend/src/components/FileTree.tsx`

Tests: `frontend/src/components/FileTree.test.tsx`

### oidc-auth — Keycloak OIDC authentication

Status: done

Acceptance:
- Login/logout flow with Keycloak OIDC
- Protected API endpoints (auth router registered)
- Role-based access (Keycloak roles integration)

Implementation: `backend/app/api/auth.py - Keycloak OIDC login/logout/callback endpoints`, `backend/app/main.py - auth router included at /api/v1/auth`, `frontend/src/App.tsx - Login/logout buttons with Keycloak redirect`

Tests: `backend/tests/test_auth.py - OIDC endpoint tests`

### multi-language — Support for TypeScript/JavaScript, SQL, YAML

Status: in_progress

Acceptance:
- Parse YAML configs
- Parse TS/JS files (planned)
- Parse SQL schemas (planned)

### llm-explanations — Optional LLM-powered edge explanations

Status: planned

Acceptance:
- Configurable provider adapters
- Advisory labels on LLM output
- Grounded in actual graph data

