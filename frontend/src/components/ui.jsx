import { AlertCircle, LoaderCircle } from "lucide-react";

export function PageHeader({ eyebrow, title, description, actions }) {
  return (
    <div className="page-header">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="page-header-actions">{actions}</div>}
    </div>
  );
}

export function StatCard({ icon: Icon, label, value, note, tone = "green" }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon tone-${tone}`}><Icon size={19} strokeWidth={1.8} /></div>
      <div className="stat-copy">
        <span>{label}</span>
        <strong>{value}</strong>
        {note && <small>{note}</small>}
      </div>
    </article>
  );
}

export function Panel({ title, description, action, children, className = "" }) {
  return (
    <section className={`panel ${className}`}>
      {(title || action) && (
        <div className="panel-heading">
          <div>
            {title && <h2>{title}</h2>}
            {description && <p>{description}</p>}
          </div>
          {action && <div>{action}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function LoadingState({ label = "Loading your records…" }) {
  return <div className="state-card"><LoaderCircle className="spin" size={22} /><span>{label}</span></div>;
}

/**
 * Shaped placeholders for data that is still on its way.
 *
 * ## A spinner hides the layout; these reserve the space instead.
 */
export function Skeleton({ className = "", style }) {
  return <span className={`skeleton ${className}`} style={style} aria-hidden="true" />;
}

export function StatSkeleton({ count = 4, className = "" }) {
  return (
    <div className={`stats-grid ${className}`} aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div className="stat-card skeleton-card" key={index}>
          <Skeleton className="skeleton-icon" />
          <div className="skeleton-copy">
            <Skeleton className="skeleton-label" />
            <Skeleton className="skeleton-value" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 6, columns = 4, label = "Loading records…" }) {
  return (
    <div className="skeleton-table" role="status">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, row) => (
        <div className="skeleton-row" key={row}>
          {Array.from({ length: columns }, (_, column) => (
            <Skeleton key={column} />
          ))}
        </div>
      ))}
    </div>
  );
}

/**
 * A failed load or action.
 *
 * ## ``actionLabel`` matters: pages that only clear a local error say
 * ## "Dismiss", pages that re-fetch say "Try again" — a button that claims
 * ## to retry but only hides the message is a lie.
 */
export function ErrorState({ error, onRetry, actionLabel = "Try again" }) {
  return (
    <div className="state-card state-error" role="alert">
      <AlertCircle size={21} />
      <span>{error || "Something went wrong while loading this section."}</span>
      {onRetry && <button className="button button-outline button-small" onClick={onRetry}>{actionLabel}</button>}
    </div>
  );
}

export function StatusPill({ value }) {
  const tone = String(value || "").toLowerCase().replaceAll("_", "-");
  return <span className={`status-pill status-${tone}`}>{String(value || "Unknown").replaceAll("_", " ")}</span>;
}

export function EmptyState({ title, description, action }) {
  return (
    <div className="empty-state">
      <p>{description || `${title}.`}</p>
      {action}
    </div>
  );
}

export function InlineAlert({ children, tone = "error" }) {
  if (!children) return null;
  return <div className={`alert alert-${tone}`} role={tone === "error" ? "alert" : "status"}>{children}</div>;
}
