# Practice Desk

A multi-tenant document review app for accounting practices. Upload synthetic invoices and agreements, follow durable jobs, inspect evidence and ask questions within one authorized workspace. There is no billing integration.

**Review status.** The local Windows run used PostgreSQL 16.2, pgvector 0.6.2 and local Tesseract and RapidOCR recognition. See [evaluation](EVALUATION.md) for the tested scope. No hosted URL is claimed. Paid services are unnecessary for local mode. The Docker, managed hosting and live Google paths require independent verification.

See [deployment steps](DEPLOY.md) for the Neon and Render demo.

## Quick start with Docker

Use Python 3.11 to generate the local secret and Docker Compose v2 for the app. Run in PowerShell at the repository root. Preserve an existing .env.

```powershell
if (!(Test-Path .env)) { python -c "import secrets;print('POSTGRES_PASSWORD='+secrets.token_hex(32))" | Set-Content -Encoding ascii .env }
docker compose up --build -d web
docker compose logs -f web
```

After startup, stop following logs with Ctrl+C. Visit http://127.0.0.1:3000 and create an account and practice. The UI and API share an origin. Check the health endpoint and run the independent test profile.

```powershell
Invoke-RestMethod http://127.0.0.1:3000/health
docker compose --profile test run --rm --build tests
docker compose --profile test down
```

The Compose database persists in a named volume. The test database is separate and temporary. No ERP data, real personal records or credentials belong in uploads. Use dedicated test passwords.

## Native Windows development and complete fixture tests

Prerequisites include Python 3.11, Node 22.16 or newer in the 22 series, PostgreSQL with the vector extension installable, two empty databases, English and orientation trained data for Tesseract, and Chrome for the optional browser check. Set DATABASE_URL, TEST_DATABASE_URL and TESSDATA_PREFIX in the current environment. Use PostgreSQL URIs and the folder containing eng.traineddata and osd.traineddata. Never point the tests at a live database.

Extract the organizer's ZIP outside the repository. FIXTURES must point at the directory containing four numbered subdirectories. The tests skip fixture-dependent cases if this variable is absent. No organizer documents are in the repository.

```powershell
Expand-Archive -LiteralPath "$HOME/Downloads/UBI_SDE_Dense_Demo_Fixtures_Candidate.zip" -DestinationPath ../demo-input
$env:FIXTURES=(Resolve-Path ../demo-input/UBI_SDE_Dense_Demo_Fixtures).Path
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
python -m venv .venv
$python=(Resolve-Path .venv/Scripts/python.exe).Path
Set-Location backend
& $python -m pip install -r requirements-test.txt
& $python -m alembic upgrade head
& $python -m alembic check
$original=$env:DATABASE_URL
try {
  $env:DATABASE_URL=$env:TEST_DATABASE_URL
  & $python -m alembic upgrade head
  & $python -m pytest -q -s
} finally { $env:DATABASE_URL=$original }
$env:COOKIE_SECURE='false'
$env:HOST='127.0.0.1'
$env:DEMO_FAILURE='1'
& $python start.py
```

Use a new PowerShell window from the repository root for the browser workflow. It creates synthetic users and a practice on a disposable running app. Without SMOKE_FILE it runs the identity checks only.

```powershell
$env:SMOKE_URL='http://127.0.0.1:3000'
$env:SMOKE_FILE=(Get-ChildItem ../demo-input/*/*/01_text*.pdf).FullName
Set-Location frontend
npm.cmd ci
node smoke.mjs
```

The API can also run separately via `python -m uvicorn app.main:app --port 3000 --no-access-log` and the worker via `python -m app.worker` from backend. Use the same database for both processes. One worker is sufficient for a small demonstration.

## Seed the demonstration

Set DEMO_OWNER_PASSWORD, DEMO_ACCOUNTANT_PASSWORD, DEMO_CLIENT_PASSWORD and DEMO_INDEPENDENT_PASSWORD through protected environment variables, each distinct and at least 12 characters. The accounts use the addresses owner@example.com, accountant@example.com, client@example.com and independent@example.com respectively. Pass temporary credentials through the private submission form only.

On a fresh migrated database run `python -m app.seed` inside backend before opening registration. The first three sorted fixture directories determine the client names and supply documents. Without local files, provide DEMO_CLIENTS as three pipe-separated names in the same order and upload through the browser. The accountant gets the first and third clients, the client user gets the first, and the independent owner gets a different firm. The script does not overwrite an existing account. SEED_DEMO=1 enables startup seeding and skips an existing owner. Disable it after the first successful seed and remove unnecessary seed secrets. Changing environment variables does not rotate existing passwords.

## Configuration and limits

- See [.env.example](.env.example). Compose substitutes its variables. Native Python reads process environment variables directly.
- PDF, PNG and JPEG are recognized from bytes. A PDF header is provisional until the worker verifies the trailer, parser repair state, password state, page count and actual content. Unsupported or oversized files get explicit errors. A damaged PDF can be accepted and then fail extraction.
- A request accepts 1–10 files, at most 20 MiB each, up to 100 PDF pages per file or 25 million pixels per standalone image. The browser groups larger selections. The workspace holds at most 50 PDFs plus images. Use an upstream request size limit and storage quotas in production.
- Without GEMINI_API_KEY the system uses Tesseract with a RapidOCR colour-ink pass on full-page embedded scans, deterministic 768-dimensional hashed character trigrams, pgvector cosine search, Postgres full-text search and extractive answers. Local vectors encode spelling similarity, not learned semantics. There is no simulated model response.
- With a key, scans are sent to Gemini for difficult text and handwriting, passages are embedded in batches, and general questions can send selected passages and their headings for evidence selection. Keep the key server-side. Configure VISION_MODEL, CHAT_MODEL and EMBEDDING_MODEL. Check [model pricing](https://ai.google.dev/gemini-api/docs/pricing) and [active project limits](https://aistudio.google.com/rate-limit) before use. No RPM or daily quota is assumed. Reindex in a fresh workspace after changing the embedding model.
- A transient stage may run three times with backoff. One active stage per firm is the default. DEMO_FAILURE=1 lets owners and admins inject one retry on new uploads. Jobs, files, grants, turns and indexes survive process restarts. The in-memory cache and active browser conversation ID do not.
- See [API and data contracts](LLD/README.md), [OpenAPI](LLD/openapi.json), [extraction schema](LLD/extraction.schema.json), [architecture](HLD/README.md), [implementation](IMPLEMENTATION.md), [demo](DEMO.md), [audit](AUDIT.md) and [interview guide](INTERVIEW.md).

## Deploy

1. Create an isolated Neon PostgreSQL database. Confirm the role can enable vector. Use a TLS connection string from the console. Avoid printing it. Reserve a separate disposable database for tests.
2. Connect Render to the repository. The [blueprint](render.yaml) specifies a Docker web service and /health. Add DATABASE_URL via the provider secret manager. Leave secure cookies enabled. The container migrates the schema before starting the supervisor. Configure optional Gemini settings before indexing.
3. Seed the empty database using a local process with the protected deployment URI and synthetic inputs before allowing review access. Alternatively configure SEED_DEMO, DEMO_CLIENTS and the four password variables at first launch, then upload in the UI.
4. Verify the external /health route, upload and inspect a new document, then test a cross-firm denial in another browser. Record the actual live URL and exact Git SHA. Remove demo injection after review. Keep the service reachable for the review period.
5. The [Render free service documentation](https://render.com/docs/free) describes sleep after 15 minutes without inbound traffic. Queued work pauses while asleep. The next request wakes the service and expired leases are reclaimable. For guaranteed background progress use an always-on worker. Monitor database volume and memory, especially during large scans.

## Tools, disclosure and limitations

OpenAI Codex assisted with design, implementation, test generation, fixture inspection and documentation. Tools included Python, PowerShell, FastAPI, SQLAlchemy, Alembic, Psycopg, Pydantic, Argon2, PyMuPDF, Pillow, OpenCV, Tesseract via tesserocr, NumPy, pgvector, optional Gemini REST APIs, React, Vite, Tailwind, TypeScript, Playwright, pytest, Ruff, Prettier and GitHub Desktop. Review dependency licenses before distribution, particularly PyMuPDF.

The prototype does not verify mailbox ownership or provide password resets, abuse protection, production monitoring or regulatory controls. Invite codes require private delivery. Free-form handwriting, rotated identifiers, complex tables, arbitrary languages and ambiguous conflicts require manual verification. The viewer exposes evidence rather than a guarantee of accounting correctness.
