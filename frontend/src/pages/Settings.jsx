import { CalendarClock, Gauge, MapPin, Plus, Store, UserRoundCheck } from "lucide-react";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, Panel, TableSkeleton } from "../components/ui";
import { approveClerkAccess, createRate, getRates } from "../services/api";
import { useWorkspaceId } from "../services/queryKeys";
import { formatDate, formatKES } from "../services/formatters";

const today = () => new Date().toLocaleDateString("en-CA");

export default function Settings() {
  const workspaceId = useWorkspaceId();
  const queryClient = useQueryClient();
  const [rate, setRate] = useState("");
  const [effectiveDate, setEffectiveDate] = useState(today());
  const [clerkEmail, setClerkEmail] = useState("");
  const [notice, setNotice] = useState("");

  // Only the profile card and rate history come from the server; the two forms
  // below are usable straight away instead of waiting behind a spinner.
  const ratesQuery = useQuery({
    queryKey: ["rates", workspaceId],
    queryFn: getRates,
  });

  const addRate = useMutation({
    mutationFn: createRate,
    onSuccess: () => {
      setRate("");
      setNotice("Milk rate added to the cooperative schedule.");
      queryClient.invalidateQueries({ queryKey: ["rates", workspaceId] });
    },
  });

  const approveClerk = useMutation({
    mutationFn: approveClerkAccess,
    onSuccess: (result) => {
      setClerkEmail("");
      setNotice(result.detail);
    },
  });

  const data = ratesQuery.data;
  const queryError = ratesQuery.error?.message;
  const mutationError = [addRate.error, approveClerk.error]
    .map((error) => error?.message)
    .find(Boolean);

  function submit(event) {
    event.preventDefault();
    setNotice("");
    addRate.mutate({ effective_date: effectiveDate, rate_per_litre_kes: rate });
  }

  function submitClerkApproval(event) {
    event.preventDefault();
    setNotice("");
    approveClerk.mutate(clerkEmail);
  }

  return (
    <div className="page-stack">
      <PageHeader eyebrow="Cooperative rates" title="Rate" description="Review the collection centre and set the rate used in monthly reconciliation." />
      {mutationError && <ErrorState error={mutationError} onRetry={() => { addRate.reset(); approveClerk.reset(); }} />}
      {!mutationError && queryError && <ErrorState error={queryError} onRetry={() => ratesQuery.refetch()} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {ratesQuery.isPending ? (
        <LoadingState label="Loading workspace settings…" />
      ) : data && (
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
      )}
      <div className="split-content">
        <Panel title="Add a milk rate" description="The rate effective on a collection date is used for that month’s statement." className="form-panel">
          <form className="form-stack" onSubmit={submit}>
            <label className="field-label" htmlFor="effective_date">Effective from</label>
            <input id="effective_date" type="date" value={effectiveDate} onChange={(event) => setEffectiveDate(event.target.value)} required />
            <label className="field-label" htmlFor="rate_per_litre_kes">Rate per litre (KES)</label>
            <input id="rate_per_litre_kes" type="number" step="0.01" min="0" value={rate} onChange={(event) => setRate(event.target.value)} placeholder="e.g. 50.00" required />
            <div className="setting-note"><CalendarClock size={16} /><span>Each effective date can only have one rate.</span></div>
            <button className="button button-primary button-wide" type="submit" disabled={addRate.isPending}><Plus size={16} />{addRate.isPending ? "Saving rate…" : "Add rate"}</button>
          </form>
        </Panel>
        <Panel title="Rate history" description="Newest effective date first">
          {ratesQuery.isPending ? (
            <TableSkeleton rows={4} columns={2} label="Loading rate history…" />
          ) : data.rates.length ? (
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
          <button className="button button-outline" type="submit" disabled={approveClerk.isPending}>
            <UserRoundCheck size={16} />{approveClerk.isPending ? "Approving access…" : "Approve clerk access"}
          </button>
        </form>
      </Panel>
    </div>
  );
}
