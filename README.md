# MaziwaLog

MaziwaLog is a dairy-cooperative ledger for milk intake, farmer credit, month-end
statements, and M-Pesa payment tracking.

## Architecture

- `backend/` is the Django API service, organised as a single app: domain
  models in `myapp/models.py`, business calculations in `myapp/services.py`,
  REST endpoints in `myapp/api/views.py`, serializers in
  `myapp/api/serializers.py`, and routes in `myapp/api/urls.py`. Django admin
  remains available for back-office setup, and OAuth/payment callbacks are
  service endpoints.
- `frontend/` is a React/Vite single-page application. Routes are declared in
  `src/App.jsx` with one component per page under `src/pages/`, shared UI
  under `src/components/`, and API calls in `src/services/api.js`. React Query
  caches workspace-scoped data. The auth provider keeps the API token and
  selected cooler workspace for the current browser session.
- Each request is scoped to the current cooler. The frontend sends the
  selected workspace in `X-Cooler-ID`; the backend validates it against active
  memberships for regular users. Django staff and superusers can switch among
  all coolers, while each request's business data remains cooler-scoped.

## Run locally

1. In `backend/`, create a virtual environment and install dependencies:

   ```sh
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   ```

2. Set the TiDB Cloud connection values in `backend/.env` (`TIDB_HOST`,
   `TIDB_PORT`, `TIDB_NAME`, `TIDB_USER`, `TIDB_PASSWORD`, and the TLS CA
   setting), then run:

   ```sh
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py runserver
   ```

3. In `frontend/`, configure the API URL and start Vite:

   ```sh
   cp .env.example .env.local
   npm ci
   npm run dev
   ```

   The frontend runs at `http://localhost:5173` and the API at
   `http://127.0.0.1:8000/api/v1/`.

Create the initial cooler in Django admin. Self-service registration and
workspace setup create farmer memberships; a manager can approve an existing
member for clerk access from workspace settings. A Django superuser can
administer workspaces at `/admin/`.

## Deploy to Render

The root `render.yaml` is a Render Blueprint for two services:

- Django API web service (`/health/` health check, pre-deploy migrations,
  Gunicorn, and WhiteNoise static files).
- React static site with SPA route rewrites.

The API uses the external TiDB Cloud database; Render does not provision it.
Deploy the Blueprint from the repository root after setting the TiDB connection
variables in the Render API service. The API and frontend URLs are declared in
`render.yaml`; update those values together if you rename either Render service
or attach custom domains. The Blueprint prompts for Google and
Daraja credentials; those can be left unset until those integrations are
configured. Set `DARAJA_CALLBACK_SECRET` to a random secret in the Render
environment before enabling M-Pesa; the API includes it in the callback URL
and verifies successful callbacks against Daraja before recording payment.
Google sign-in also requires the deployed API callback URL
(`/accounts/google/login/callback/`) to be registered with Google; the API then
redirects the signed-in browser to the React frontend.

Database migrations run during the Render pre-deploy step. After the first
deploy, create a Django superuser in the API service shell,
then use `/admin/` to create the first cooler and its milk rate. Configure
Google OAuth and an email provider separately if those services are required;
the default email backend writes messages to the service logs in development.

### Git layout before push

The Blueprint expects **one monorepo** containing `backend/` and `frontend/`.
If `backend/` is still a nested git repo, flatten it once before pushing:

```sh
# from the repository root (keep a backup of the nested history if you need it)
mv backend/.git backend/.git.nested
git add backend frontend render.yaml
git status   # backend/ files should be tracked, not listed as a gitlink
```

Never commit `backend/.env`, `backend/db.sqlite3`, or `backend/venv/`.


## API areas

- `/api/v1/auth/` — token login, registration/workspace setup, password
  recovery, current identity, session-to-token exchange, and logout.
- `/api/v1/dashboard/`, `/farmers/`, `/intake/`, `/store-credit/`,
  `/statements/`, `/cooler/rates/`, and `/payments/` — role-aware cooperative
  workflows.
- `/api/v1/farmer/portal/` and `/api/v1/farmers/<member-number>/summary/` —
  farmer self-service and monthly summaries.
