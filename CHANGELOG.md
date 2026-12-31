# Changelog

## 1.14.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.13.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.12.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.11.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.10.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.9.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.8.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.7.1 — work-in-progress checkpoint

### Fixed
- FileTree component: changed node type filter from "file" to "module" to match AST parser output; updated parse status display

Partial code published for continued development. Known issues: STATUS.md.

## 1.6.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.5.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.4.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

### Added
- AST parser support for `try/except/finally` blocks (`try` node type)
- AST parser support for `with` and `async with` statements (`with` node type)
- `try` nodes capture: handler count, exception types, else/finally presence
- `with` nodes capture: context manager expressions with `as` variables
- New tests: `test_try_except_finally`, `test_async_with`

## 1.3.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

### Added
- AST parser support for `super()` method calls with `super: true` metadata
- Super call resolution across inheritance chains (including multiple inheritance)
- New tests for super() call parsing in various contexts (nested functions, lambdas, comprehensions)

## 1.2.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

### Added
- AST parser support for lambda functions (`lambda` node type)
- AST parser support for comprehensions: list (`listcomp`), set (`setcomp`), dict (`dictcomp`), generator (`genexp`)
- New tests for lambda and comprehension parsing
## 1.1.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

## 1.0.0 — work-in-progress checkpoint

Partial code published for continued development. Known issues: STATUS.md.

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-10-21

### Added
- FastAPI backend with health endpoints (`/health`, `/health/ready`)
- Graph API stubs (`GET /api/v1/graph`, `POST /api/v1/graph/parse`, `GET /api/v1/graph/export`)
- SQLite database with SQLAlchemy async ORM
- React + TypeScript + Vite frontend with health dashboard
- Docker Compose stack: backend, frontend (nginx), Keycloak
- Keycloak realm import with viewer/analyst/admin roles
- GitHub Actions CI workflow (backend tests, frontend build/test, Docker builds)
- pytest backend tests with httpx/ASGI transport
- vitest frontend test scaffold
- Portfolio metadata (portfolio.json)

### Infrastructure
- Non-root Dockerfiles with healthchecks
- .env.example with all configuration options
- .gitignore excluding venv, node_modules, databases, agent metadata
- MIT LICENSE with author attribution
