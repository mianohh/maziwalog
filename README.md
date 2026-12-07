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

## API areas

- `/api/v1/auth/` — token login, registration/workspace setup, password
  recovery, current identity, session-to-token exchange, and logout.
- `/api/v1/dashboard/`, `/farmers/`, `/intake/`, `/store-credit/`,
  `/statements/`, `/cooler/rates/`, and `/payments/` — role-aware cooperative
  workflows.
- `/api/v1/farmer/portal/` and `/api/v1/farmers/<member-number>/summary/` —
  farmer self-service and monthly summaries.
