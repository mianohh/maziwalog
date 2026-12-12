export function formatKES(value, decimals = 2) {
  const amount = Number(value || 0);
  return `KES ${new Intl.NumberFormat("en-KE", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Number.isFinite(amount) ? amount : 0)}`;
}

export function formatLitres(value) {
  return `${new Intl.NumberFormat("en-KE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(value || 0))} L`;
}

export function formatDate(value, options = { day: "numeric", month: "short", year: "numeric" }) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("en-KE", options).format(new Date(`${value}T00:00:00`));
}

/** Today's local date as YYYY-MM-DD — the value format a date input wants. */
export function todayISO() {
  return new Date().toLocaleDateString("en-CA");
}
