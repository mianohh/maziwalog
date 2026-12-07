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

export function ErrorState({ error, onRetry }) {
  return (
    <div className="state-card state-error" role="alert">
      <AlertCircle size={21} />
      <span>{error || "Something went wrong while loading this section."}</span>
      {onRetry && <button className="button button-outline button-small" onClick={onRetry}>Try again</button>}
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
