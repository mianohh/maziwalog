const API_BASE = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1"
).replace(/\/+$/, "");

export const BACKEND_URL = (
  import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const TOKEN_KEY = "maziwalog.token";
const COOLER_KEY = "maziwalog.cooler";
const inFlightGetRequests = new Map();

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY);
}

export function getCoolerId() {
  return sessionStorage.getItem(COOLER_KEY);
}

export function setCoolerId(id) {
  if (id) {
    sessionStorage.setItem(COOLER_KEY, String(id));
  } else {
    sessionStorage.removeItem(COOLER_KEY);
  }
}

async function errorMessage(response) {
  const body = await response.json().catch(() => null);
  if (!body) return `Request failed (${response.status}).`;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail)) return body.detail.join(" ");
  if (typeof body === "string") return body;

  return Object.entries(body)
    .map(([field, messages]) => {
      const text = Array.isArray(messages) ? messages.join(" ") : String(messages);
      return field === "non_field_errors" ? text : `${field}: ${text}`;
    })
    .join(" ");
}

export function apiRequest(path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("Accept", "application/json");

  const token = getToken();
  const coolerId = getCoolerId();
  if (token) headers.set("Authorization", `Token ${token}`);
  if (coolerId) headers.set("X-Cooler-ID", coolerId);
  if (options.body !== undefined) headers.set("Content-Type", "application/json");

  const method = (options.method || "GET").toUpperCase();
  const request = async () => {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      credentials: "include",
      body:
        options.body === undefined ? undefined : JSON.stringify(options.body),
    });
    if (!response.ok) {
      const error = new Error(await errorMessage(response));
      error.status = response.status;
      throw error;
    }
    if (response.status === 204) return null;
    return response.json();
  };

  if (method !== "GET" || !token) return request();

  const key = JSON.stringify([path, token, coolerId]);
  const pendingRequest = inFlightGetRequests.get(key);
  if (pendingRequest) return pendingRequest;

  const pending = request();
  inFlightGetRequests.set(key, pending);
  const clearPending = () => {
    if (inFlightGetRequests.get(key) === pending) {
      inFlightGetRequests.delete(key);
    }
  };
  pending.then(clearPending, clearPending);
  return pending;
}

export function login(email, password) {
  return apiRequest("/auth/token/", {
    method: "POST",
    body: { email, password },
  });
}

export function getRegistrationOptions() {
  return apiRequest("/auth/registration-options/");
}

export function registerAccount(data) {
  return apiRequest("/auth/register/", { method: "POST", body: data });
}

export function completeWorkspaceSetup(data) {
  return apiRequest("/auth/workspace-setup/", { method: "POST", body: data });
}

export function approveClerkAccess(email) {
  return apiRequest("/auth/approve-clerk/", {
    method: "POST",
    body: { email },
  });
}

/**
 * Superuser administration of cooler super admins.
 *
 * ## The backend gates every one of these on ``is_superuser`` — a staff
 * account without it gets a 403 regardless of what the SPA renders.
 */
export function getCoolerAdmins() {
  return apiRequest("/admin/cooler-admins/");
}

export function createCoolerAdmin(data) {
  return apiRequest("/admin/cooler-admins/", { method: "POST", body: data });
}

export function revokeCoolerAdmin(id) {
  return apiRequest(`/admin/cooler-admins/${id}/`, { method: "DELETE" });
}

export function requestPasswordReset(email) {
  return apiRequest("/auth/password-reset/", {
    method: "POST",
    body: { email },
  });
}

export function confirmPasswordReset(uid, token, data) {
  return apiRequest(
    `/auth/password-reset/confirm/${encodeURIComponent(uid)}/${encodeURIComponent(token)}/`,
    { method: "POST", body: data },
  );
}

export function getSessionToken() {
  return apiRequest("/auth/session-token/");
}

export function getCurrentUser() {
  return apiRequest("/auth/me/");
}

export function logoutRequest() {
  return apiRequest("/auth/logout/", { method: "POST" });
}

export function getDashboard() {
  return apiRequest("/dashboard/");
}

/**
 * Fetch the farmer register.
 *
 * ## No arguments returns a plain array for the dropdowns; a ``page`` param
 * switches to the paged envelope with server-side ``search``.
 */
export function getFarmers(params) {
  const entries = Object.entries(params || {}).filter(
    ([, value]) => value !== undefined && value !== null && value !== "",
  );
  const query = new URLSearchParams(entries).toString();
  return apiRequest(`/farmers/${query ? `?${query}` : ""}`);
}

export function createFarmer(data) {
  return apiRequest("/farmers/", { method: "POST", body: data });
}

export function getIntakes(filters = {}) {
  const query = new URLSearchParams(filters).toString();
  return apiRequest(`/intake/${query ? `?${query}` : ""}`);
}

export function createIntake(data) {
  return apiRequest("/intake/", { method: "POST", body: data });
}

export function getCredits() {
  return apiRequest("/store-credit/");
}

export function createCredit(data) {
  return apiRequest("/store-credit/", { method: "POST", body: data });
}

export function getStatements(year, month) {
  const query = new URLSearchParams({ year, month });
  return apiRequest(`/statements/?${query}`);
}

export function getStatementDetail(id) {
  return apiRequest(`/statements/${id}/detail/`);
}

export function generateStatements(year, month) {
  return apiRequest("/statements/", {
    method: "POST",
    body: { year: Number(year), month: Number(month) },
  });
}

export function markStatementPaid(id, receipt) {
  return apiRequest(`/statements/${id}/mark-paid/`, {
    method: "POST",
    body: { receipt },
  });
}

export async function downloadStatementPdf(id) {
  const token = getToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Token ${token}`);
  const coolerId = getCoolerId();
  if (coolerId) headers.set("X-Cooler-ID", coolerId);
  const response = await fetch(`${API_BASE}/statements/${id}/pdf/`, {
    headers,
    credentials: "include",
  });
  if (!response.ok) {
    const error = new Error(await errorMessage(response));
    error.status = response.status;
    throw error;
  }
  return response.blob();
}

export function getRates() {
  return apiRequest("/cooler/rates/");
}

export function createRate(data) {
  return apiRequest("/cooler/rates/", { method: "POST", body: data });
}

export function getFarmerPortal() {
  return apiRequest("/farmer/portal/");
}

export function createStkPush(data) {
  return apiRequest("/payments/stk-push/", { method: "POST", body: data });
}

export function getPayments() {
  return apiRequest("/payments/");
}

export function getPaymentStatus(checkoutRequestId) {
  return apiRequest(
    `/payments/status/${encodeURIComponent(checkoutRequestId)}/`,
  );
}
