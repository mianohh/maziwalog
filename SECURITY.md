# Security

MaziwaLog moves real money over M-Pesa and stores farmers' national IDs and
phone numbers. This file tells you what we protect, how to report a problem,
and what is already enforced so you can spend your time on what is not.

## Supported versions

Only the code on `main` (the code Render deploys to maziwalog.tech) receives
security fixes. There are no release branches and no backports, and this
repository publishes no versioned releases. If you are running something else,
upgrade to `main` before reporting a problem against it.

| Version | Supported |
|---------|-----------|
| `main` (deployed service) | ✅ |
| Any other branch, fork, or local checkout | ❌ |

## Reporting a vulnerability

**Preferred channel: GitHub private vulnerability reporting.** Open the
repository on GitHub → **Security** tab → **Report a vulnerability**. The
report reaches the maintainers privately and never appears as a public issue.

The same contact is published machine-readably at
`https://maziwalog.tech/.well-known/security.txt` (RFC 9116); that file is
served from `frontend/public/.well-known/` and should be refreshed before its
`Expires` date.

If you cannot use that channel, contact the repository maintainer through the
contact details on the repository's GitHub profile and ask for a private
channel. **Do not file a public issue, discussion, or pull request for a
vulnerability**, and do not include live credentials, tokens, or personal data
of real farmers in any message.

Please include:

- **What you found** - the affected endpoint, route, or file, and what an
  attacker can achieve with it.
- **Impact** - specifically whether money could be moved, mis-attributed, or
  double-counted, and whether another cooler's data could be read or written.
- **Reproduction** - exact steps and a minimal proof of concept. Use synthetic
  data only: never paste a real farmer's ID number, phone number, or M-Pesa
  receipt into a report.
- **Where you started** - the URL or code path, and the environment you tested
  against (the live service, a local build, or a fork).
- **Your assessment and timeline** - severity as you see it, and how you would
  like to be credited or whether you want to stay anonymous.
- **A way to reach you** for follow-up questions.

We aim to acknowledge a report within a few working days, confirm or reject the
finding as reported, and coordinate a fix and disclosure date with you before
anything is published. Fixes for confirmed issues land on `main` and ship with
the next deploy.

## Scope

In scope:

- The deployed service (maziwalog.tech): the React SPA, the REST API under
  `/api/v1/`, Django admin, Google sign-in (allauth), and the Daraja callback
  endpoint at `/payments/daraja/callback/`.
- This repository's code, its `render.yaml` blueprint, and its CI workflow,
  including how secrets and credentials are handled in each.
- Misconfiguration of the third parties we use (Safaricom Daraja, Google
  OAuth, TiDB Cloud, Render) as it affects this application.

Sensitive data classes this product handles, for scoping your work:

- **Money movement** - STK Push initiation, M-Pesa callback processing, month-end
  statements, agrovet store credit, and the co-op's Till/Paybill configuration.
- **National identifiers** - `Farmer.national_id`.
- **Phone numbers** - farmer and user MSISDNs in `2547XXXXXXXX` form, used as
  M-Pesa payment destinations.
- **Other personal data** - full names, member numbers, email addresses,
  delivery histories, and per-farmer credit and payout figures.
- **Credentials** - `SECRET_KEY`, `DARAJA_*`, `DARAJA_CALLBACK_SECRET`,
  `GOOGLE_CLIENT_*`, `TIDB_PASSWORD`, `EMAIL_HOST_PASSWORD`, API tokens, and
  session cookies.

### Explicit non-goals

- **No bounty program.** We do not currently pay for vulnerability reports.
  Reports are still welcome and will be credited on request.
- **No social engineering.** Attacking our staff, our users, or Safaricom,
  including vishing, phishing, SIM swap, or asking us to place or alter calls
  to Safaricom, is out of scope.
- **No physical access attacks.** Physical coercion, theft of devices, and
  attacks on a co-op's phones, networks, or collection-yard hardware are out
  of scope.
- **No third-party takedowns.** Vulnerabilities in Safaricom's, Google's,
  TiDB's, or Render's own platforms belong with those vendors; tell us how they
  affect us, but the finding itself is theirs.

Denial-of-service and volumetric testing against the live service is out of
scope; if you believe you can exhaust a resource, describe it rather than
demonstrating it.

## Security posture (what is already enforced)

So you can aim at the gaps rather than the floor:

- **The M-Pesa callback fails closed.** `DARAJA_CALLBACK_SECRET` is appended
  to every STK callback URL and is *required*: with no secret configured the
  webhook rejects every post with a 503 and logs an ERROR, and `DarajaClient`
  refuses to initiate a push at all rather than produce payments that can never
  be confirmed. The endpoint compares the presented secret with
  `secrets.compare_digest` (constant time) and is `csrf_exempt` only because
  Safaricom cannot send a CSRF token.
- **Workspace isolation is resolved server-side.** `ActiveCoolerMiddleware`
  reads the `X-Cooler-ID` header, verifies the caller holds an *active*
  membership in that cooler, and attaches `request.cooler` / `request.role`.
  An unknown or foreign cooler id yields no workspace, and domain views scope
  every queryset by `request.cooler`, so cross-tenant reads and writes 404.
- **Role permissions fail closed.** `HasRole` denies a request when a view
  forgot to declare `allowed_roles`, so an omission locks the endpoint instead
  of opening it. Anything that moves money or sets payout rules sits behind
  `MANAGER_LEVEL` (manager or one-cooler super admin); minting a cooler super
  admin requires a genuine Django superuser, not `is_staff`. STK pushes are
  throttled per caller (`stk-push`, 30/min) because each call sends a live PIN
  prompt to a phone number the caller supplies; anonymous auth endpoints are
  throttled too.
- **Production transport settings are on when `DEBUG=false`.** SSL redirect,
  `Secure` session and CSRF cookies, HSTS (default 3600s, subdomains included),
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, and the
  Render proxy HTTPS header. Production refuses to boot with an empty
  `ALLOWED_HOSTS`, without a `SECRET_KEY`, or while the key still holds the
  development placeholder.
- **Secrets stay out of git.** `.gitignore` blocks `.env` and key material;
  `backend/.env.example` holds placeholders only; Render generates
  `SECRET_KEY` itself and marks credential env vars `sync: false` so they are
  set by hand in the dashboard, never written back to the repository.
- **Accounts are hardened in small, specific ways.** Password reset answers
  identically whether or not the account exists (no enumeration) and is
  throttled; a successful reset revokes every outstanding API token; Django's
  four default password validators apply; sessions slide on activity for
  `SESSION_COOKIE_AGE_DAYS` (default 7 days).
- **CI runs the security-relevant checks on every push**: `manage.py check
  --deploy`, a migrations drift check, and the full test suite against a real
  MySQL - plus lint and a production build of the SPA.

If your finding shows one of these guarantees is weaker than described, that
is exactly the report we want.
