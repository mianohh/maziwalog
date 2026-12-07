import { CalendarClock, Gauge, MapPin, Plus, Store, UserRoundCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, Panel } from "../components/ui";
import { approveClerkAccess, createRate, getRates } from "../services/api";
import { formatDate, formatKES } from "../services/formatters";

const today = () => new Date().toLocaleDateString("en-CA");

export default function Settings() {
  const [data, setData] = useState(null);
  const [rate, setRate] = useState("");
  const [effectiveDate, setEffectiveDate] = useState(today());
  const [clerkEmail, setClerkEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [approvingClerk, setApprovingClerk] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      setData(await getRates());
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void Promise.resolve().then(load); }, [load]);

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await createRate({ effective_date: effectiveDate, rate_per_litre_kes: rate });
      setRate("");
      setNotice("Milk rate added to the cooperative schedule.");
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function submitClerkApproval(event) {
    event.preventDefault();
    setApprovingClerk(true);
    setError("");
    setNotice("");
    try {
      const result = await approveClerkAccess(clerkEmail);
      setClerkEmail("");
      setNotice(result.detail);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setApprovingClerk(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader eyebrow="Cooperative rates" title="Rate" description="Review the collection centre and set the rate used in monthly reconciliation." />
      {error && <ErrorState error={error} onRetry={() => { setLoading(true); setError(""); load(); }} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {loading ? <LoadingState label="Loading workspace settings…" /> : data && (
        <>
          <div className="workspace-profile">
            <div className="workspace-profile-mark">
              <img className="brand-can" src="/logo-mark.png" alt="" />
            </div>
            <div className="workspace-profile-main">
              <span className="eyebrow">Active cooperative</span>
              <h2>{data.cooler.name}</h2>
              <p><MapPin size={14} /> {data.cooler.county}, Kenya</p>
            </div>
            <div className="workspace-profile-meta">
              <span><Store size={15} /> Till / Paybill</span>
              <strong>{data.cooler.till_or_paybill || "Not set"}</strong>
            </div>
            <div className="workspace-profile-meta">
              <span><Gauge size={15} /> Current milk rate</span>
              <strong>{formatKES(data.current_rate, 2)} / L</strong>
            </div>
          </div>
          <div className="split-content">
            <Panel title="Add a milk rate" description="The rate effective on a collection date is used for that month’s statement." className="form-panel">
              <form className="form-stack" onSubmit={submit}>
                <label className="field-label" htmlFor="effective_date">Effective from</label>
                <input id="effective_date" type="date" value={effectiveDate} onChange={(event) => setEffectiveDate(event.target.value)} required />
                <label className="field-label" htmlFor="rate_per_litre_kes">Rate per litre (KES)</label>
                <input id="rate_per_litre_kes" type="number" step="0.01" min="0" value={rate} onChange={(event) => setRate(event.target.value)} placeholder="e.g. 50.00" required />
                <div className="setting-note"><CalendarClock size={16} /><span>Each effective date can only have one rate.</span></div>
                <button className="button button-primary button-wide" type="submit" disabled={saving}><Plus size={16} />{saving ? "Saving rate…" : "Add rate"}</button>
              </form>
            </Panel>
            <Panel title="Rate history" description="Newest effective date first">
              {data.rates.length ? (
                <div className="rate-list">{data.rates.map((item) => (
                  <div className="rate-row" key={item.id}>
                    <span className="rate-icon"><Gauge size={17} /></span>
                    <span className="rate-row-copy"><b>{formatDate(item.effective_date)}</b><small>Effective date</small></span>
                    <strong>{formatKES(item.rate_per_litre_kes, 2)}<small> / litre</small></strong>
                  </div>
                ))}</div>
              ) : <EmptyState title="No rates recorded" description="Add a rate to calculate farmer earnings." />}
            </Panel>
          </div>
          <Panel title="Approve a collection clerk" description="A person must first join this cooperative as a farmer. Enter their account email to grant clerk access for this workspace.">
            <form className="form-stack" onSubmit={submitClerkApproval}>
              <label className="field-label" htmlFor="clerk-email">Account email</label>
              <input id="clerk-email" type="email" autoComplete="email" value={clerkEmail} onChange={(event) => setClerkEmail(event.target.value)} required />
              <button className="button button-outline" type="submit" disabled={approvingClerk}>
                <UserRoundCheck size={16} />{approvingClerk ? "Approving access…" : "Approve clerk access"}
              </button>
            </form>
          </Panel>
        </>
      )}
    </div>
  );
}
