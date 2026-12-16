# Practice Desk

Phase 1 implements accounts, practices, membership, client access and a React UI served by FastAPI. The document processing and chat phases have not started. Use synthetic data only.

## Run with Docker Compose

From this directory in PowerShell, with Docker Compose v2 and Python 3.11 available, create the local environment file once. Keep it out of version control.

```powershell
if (!(Test-Path .env)) { python -c "import secrets;print('POSTGRES_PASSWORD='+secrets.token_hex(32))" | Set-Content -Encoding ascii .env }
docker compose up --build -d web
docker compose logs web
Invoke-RestMethod http://127.0.0.1:3000/health
docker compose --profile test run --rm --build tests
```

Open http://127.0.0.1:3000 and http://127.0.0.1:3000/docs. The local app uses a persistent PostgreSQL volume. The test database uses a separate temporary filesystem. Stop with `docker compose --profile test down`. Do not use the volume deletion option if you want to keep local data.

## Native setup

Use Node 22.16 or newer in the Node 22 series, Python 3.11, and two PostgreSQL databases with pgvector available. Set DATABASE_URL and TEST_DATABASE_URL in your shell to separate PostgreSQL URIs. Use disposable test data. Run from this directory in PowerShell.

```powershell
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
python -m venv .venv
$python = (Resolve-Path .venv/Scripts/python.exe).Path
Set-Location backend
& $python -m pip install -r requirements-test.txt
& $python -m alembic upgrade head
& $python -m alembic check
$original = $env:DATABASE_URL
try {
  $env:DATABASE_URL = $env:TEST_DATABASE_URL
  & $python -m alembic upgrade head
  & $python -m pytest -q
} finally { $env:DATABASE_URL = $original }
$env:COOKIE_SECURE = "false"
& $python -m uvicorn app.main:app --port 3000 --no-access-log
```

For a two-session browser test, use a fresh PowerShell window in the repository root with Chrome installed and the local server running. This creates synthetic accounts and workspaces. Use a disposable local instance.

```powershell
Set-Location frontend
npm.cmd ci
node smoke.mjs
```

## Verify manually

1. Create an account. A new account has no memberships.
2. Create a practice, then two clients. Select the second client.
3. Generate an accountant invitation for another email. Pass the single-use code privately. It expires after 24 hours. There is no outbound email integration.
4. In a separate browser profile sign up with that email and join using the code. Only the second client should appear.
5. Refresh the owner's member list, revoke the assignment, then refresh the accountant session. The client disappears. A direct request for its URL must return 404.
6. Sign out and sign back in. Confirm that the server retained the membership and revoked assignment.

## API and authorization

OpenAPI is served at /openapi.json. All writes require the X-Desk header with value 1. Same-origin browser requests send the HttpOnly session cookie automatically. Swagger's interactive writes need that header too. Sessions expire in 12 hours. Passwords use Argon2id. Invitation and session tokens are stored as SHA-256 digests.

- POST /api/signup and /api/login accept email and password (10–128 characters). POST /api/logout revokes the current session. GET /api/me lists authorized firms.
- POST /api/firms accepts name and grants the creator ownership of a new practice.
- Under /api/firms/{firm_id}, GET or POST /clients lists accessible clients or creates one. GET /clients/{client_id} requires access to that workspace.
- Managers can GET /members and POST /invitations with email, role and optional client_id. Client users need one client. Only owners can invite admins. Admins have firm-wide access.
- POST /api/accept accepts token for the signed-in invitee. The token is delivered manually and should be treated as a secret. Email address ownership is not independently verified.
- PUT or DELETE /api/firms/{firm_id}/clients/{client_id}/members/{member_id} assigns or revokes access. Client users can hold one assignment per firm.
- Anonymous requests return 401, out-of-scope resources 404, unsupported managerial actions 403 and conflicting assignments 409.

## Deployment

The Render blueprint targets the final Docker stage. Connect a public GitHub repository, provision a Neon database with permission to enable vector, and create the Blueprint from render.yaml. Enter DATABASE_URL through the provider's secret settings with TLS enabled. Keep COOKIE_SECURE true for HTTPS. Never commit credentials. Verify /health and the browser workflow on the deployed address. The live URL is pending.

## Tools and limitations

Developed with OpenAI Codex using FastAPI, Pydantic, SQLAlchemy, Alembic, Psycopg, PostgreSQL, pgvector, Argon2, React, TypeScript, Vite, Tailwind, pytest and Playwright. No model receives account data. The current app has no email verification, account recovery or production abuse controls. Use synthetic test accounts and do not reuse real passwords. Hosting and Docker execution still require verification.
