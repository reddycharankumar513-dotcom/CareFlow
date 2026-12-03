# CareFlow on Vercel Services (configuration awaiting confirmation)

Vercel Services is currently Beta. This proposal deploys two services in one project; names, public ingress and binding direction must be confirmed before publication/deployment.

## Proposed topology

Browser -> frontend on the project domain -> Next.js Node Route Handler `/api/v1/[...path]` -> runtime `BACKEND_INTERNAL_URL` binding -> backend FastAPI `/api/v1/*`.

- `frontend`, root `frontend`, framework `nextjs`, owns the public website and public `/api/v1/*` proxy.
- `backend`, root `.`, framework `fastapi`, explicit entrypoint `backend.vercel_entry:app`, has no public rewrite and stays internal.
- Only `frontend` declares a binding, targeting `backend` with `{type:service, service:backend, format:url, env:BACKEND_INTERNAL_URL}`. Do not create an environment variable with that name manually.
- No binding is created for `ai_engine`: it is an imported Python package, not an HTTP service. Redis, PostgreSQL and object storage remain separately configured external infrastructure, not invented local Vercel services.

The backend root deliberately differs from the inferred snippet. Root `.` gives the Python bundle direct access to the existing sibling `ai_engine/` package. `backend/vercel_entry.py` makes backend/app imports explicit. The backend function excludes frontend/mobile/docs/test/local-data files. Root `requirements.txt` is a flat runtime manifest because the installed local Services requirements parser failed on nested `-r` includes; keep it aligned with backend base/production dependency manifests. `.python-version` pins Python 3.12. No source-package relocation or build-time file copying is used.

All public rewrites point to `frontend`, with the `/api/v1/(.*)` rule ahead of the catch-all. FastAPI sees its original `/api/v1/*` path. No prefix is stripped. `/docs`, `/redoc` and `/health` have no public backend route in this proposal. The existing OpenAPI schema is available through the API proxy at `/api/v1/openapi.json`.

## Application changes

The browser API client now always uses the same-origin `/api/v1` path; it never sees an internal service URL. The Next.js Route Handler reads the binding at request runtime, not at module import, build time or middleware. It forwards bearer authentication, tenant membership headers, Razorpay webhook signatures, query strings, JSON and unmodified binary bodies; FastAPI still checks authentication and tenant permissions. Binding reachability is not treated as authorization.

Responses are streamed and marked private/no-store. Internal redirects are converted to same-origin API paths; external redirects are blocked. Errors do not expose the internal hostname. Upload bodies are capped at 4 MiB to stay below the platform request limit; larger medical-document uploads require a separate direct-to-private-storage workflow.

The old `frontend/vercel.json` is removed. Build and install settings now live on the frontend service; function settings live on the backend service. There are no top-level build/runtime keys.

For standalone `npm run dev` or Docker only, set the server-only fallback `CAREFLOW_BACKEND_URL` (frontend `.env.example` shows port 8000; the current local project uses 8010). Docker Compose supplies `http://backend:8000`. This is a non-Vercel fallback variable, not a binding override; on Vercel, a missing binding fails with 503 rather than contacting localhost. The public `NEXT_PUBLIC_API_URL` override is no longer used. Next's dev script no longer pins a port so the Services orchestrator can allocate one. Services development uses `.next-services`, preserving the ordinary localhost app's `.next` output.

## Required cloud environment and data

Configure the Vercel project's Preview and Production environments before deploying:

- `APP_ENV=production` for both cloud environments.
- `DATABASE_URL`: persistent, separately provisioned PostgreSQL; standard postgres/postgresql URLs are normalized to the psycopg 3 driver. Use a pooler/SSL according to the chosen provider.
- `SECRET_KEY`: a private random value of at least 32 characters; development/default placeholders are rejected.
- `ASSISTANT_TRANSCRIPT_KEY`: a valid Fernet key for encrypted conversation state.
- Existing Firebase/provider/integration variables only for integrations that are actually enabled. Do not put any secrets in `NEXT_PUBLIC_*` variables.

The database provider, connection strings, region and environment separation are not chosen or provisioned by this change. Confirm those details before deployment. No cloud credentials have been created or published.

Vercel cold starts do not create tables or seed synthetic hospital accounts. Run existing Alembic migrations separately against the intended database with an appropriately privileged migration account, before serving traffic. Preserve a least-privileged runtime account. Local development and tests retain their existing SQLite/demo initialization. Do not use instance-local SQLite for cloud patient, stock or financial storage.

The existing manual/host-scheduled retention and inventory-scan commands are not automatically scheduled by adding Services. No new external notifications, payments or background service are enabled by this configuration.

## Local Services verification

Run from the repository root with installed Python/Node dependencies:

```powershell
vercel dev --local --listen 127.0.0.1:3100
```

Use a local root `.env` (gitignored) for development settings if needed, with `APP_ENV=development`, the intended SQLite development database and a development assistant encryption key. Do not set `BACKEND_INTERNAL_URL`; the CLI injects it. Do not run database-reset tests against files watched by the development server concurrently.

Check `/api/v1/openapi.json`, login with a synthetic development account, and then read `/api/v1/operations/inventory` with the returned bearer token and organization header. This exercises the public frontend handler and actual injected binding, not a direct request to a backend hostname. For a local CLI run without a Vercel account, `--local` does not pull cloud secrets or create a linked project.

Automated checks:

```powershell
# frontend
npm run test:proxy
npm run typecheck -- --incremental false
npm run build
# backend
python -m pytest -q -p no:cacheprovider
```

Sources: https://vercel.com/docs/services, https://vercel.com/docs/services/bindings, https://vercel.com/docs/services/config-reference, https://vercel.com/docs/frameworks/backend/fastapi, https://vercel.com/docs/functions/runtimes/python.

## Mobile clients

The Flutter client remains outside the two Vercel services. It consumes the public frontend API, never the backend binding. Configure its public base URL using `--dart-define=CAREFLOW_API_URL=https://your-project.vercel.app/api/v1`; the existing Android-emulator fallback remains available for standalone local development. Flutter SDK verification has not been performed in this environment.

## Local verification result

`vercel dev --local --listen 127.0.0.1:3100` detected and started both configured services. The actual public frontend handler returned 200 for OpenAPI, synthetic login, authenticated inventory and notifications. Stock/notice responses had `Cache-Control: private, no-store`, and the service's FastAPI logs confirmed the calls arrived via its allocated internal port. Public `/health` returned 404, as proposed. No cloud project was linked and no deployment was created. Automated tests, TypeScript, lint and production-build results are recorded in the progress tracker after completion.

## Deployed dependency packaging correction

The initial cloud build selected backend/pyproject.toml, which previously contained only tooling configuration, and installed no FastAPI dependency. Runtime logs confirmed ModuleNotFoundError for fastapi. That manifest now explicitly declares the full runtime dependency set and Python 3.12 requirement, with a regression check against the root requirements manifest. Keep both manifests aligned. Local dev success alone did not validate the cloud dependency selection.
