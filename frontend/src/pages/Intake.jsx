import { AlertTriangle, Check, Milk, RefreshCw } from "lucide-react";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../auth/useAuth";
import { ReceiptPreview } from "../components/PrintDocuments";
import { ErrorState, InlineAlert, PageHeader, Panel, TableSkeleton } from "../components/ui";
import { createIntake, getFarmers, getIntakes } from "../services/api";
import { useWorkspaceId } from "../services/queryKeys";
import { formatDate, formatLitres } from "../services/formatters";

const today = () => new Date().toLocaleDateString("en-CA");
const emptyForm = () => ({
  member_number: "",
  collection_date: today(),
  session: "MORNING",
  accepted_litres: "",
  rejected_litres: "0",
  rejection_reason: "",
});

export default function Intake() {
  const { user } = useAuth();
  const workspaceId = useWorkspaceId();
  const queryClient = useQueryClient();
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [receipt, setReceipt] = useState(null);
  const workspaces = user.coolers || user.memberships?.map((membership) => membership.cooler) || [];
  const cooler = workspaces.find((workspace) => String(workspace.id) === String(user.active_cooler_id));

  // The register does not depend on the collection date, so it keeps its own
  // key: picking another day refetches only that day's ledger.
  const farmersQuery = useQuery({
    queryKey: ["farmers", "picker", workspaceId],
    queryFn: getFarmers,
  });
  const ledgerQuery = useQuery({
    queryKey: ["intakes", workspaceId, form.collection_date],
    queryFn: () => getIntakes({ date: form.collection_date }),
  });

  const recordIntake = useMutation({
    mutationFn: createIntake,
    onSuccess: async (created) => {
      setReceipt({ record: created, reprint: false });
      setNotice("Milk delivery recorded in the ledger.");
      setForm((current) => ({
        ...emptyForm(),
        collection_date: current.collection_date,
        session: current.session === "MORNING" ? "EVENING" : "MORNING",
      }));
      await queryClient.invalidateQueries({ queryKey: ["intakes", workspaceId] });
    },
    onError: (requestError) => setError(requestError.message),
  });

  const farmers = farmersQuery.data || [];
  const entries = ledgerQuery.data || [];
  const queryError = farmersQuery.error?.message || ledgerQuery.error?.message;
  const saving = recordIntake.isPending;

  function update(event) {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    recordIntake.mutate({
      ...form,
      accepted_litres: form.accepted_litres,
      rejected_litres: form.rejected_litres || "0",
    });
  }

  function retry() {
    setError("");
    farmersQuery.refetch();
    ledgerQuery.refetch();
  }

  const acceptedTotal = entries.reduce((sum, row) => sum + Number(row.accepted_litres), 0);
  const rejectedTotal = entries.reduce((sum, row) => sum + Number(row.rejected_litres), 0);

  return (
    <div className="page-stack">
      <PageHeader eyebrow="Collection ledger" title="Milk intake" description="Record each farmer delivery as it arrives at the collection point." />
      {error && <ErrorState error={error} onRetry={() => setError("")} />}
      {!error && queryError && <ErrorState error={queryError} onRetry={retry} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {receipt && <ReceiptPreview kind="slip" record={receipt.record} cooler={cooler} reprint={receipt.reprint} onClose={() => setReceipt(null)} />}
      <div className="intake-layout">
        <Panel title="Record a delivery" description="One entry per farmer, collection date, and session." className="form-panel">
          <form className="form-stack" onSubmit={submit}>
            <label className="field-label" htmlFor="member_number">Farmer</label>
            <select id="member_number" name="member_number" value={form.member_number} onChange={update} required>
              <option value="">Select a farmer</option>
              {farmers.filter((farmer) => farmer.is_active).map((farmer) => (
                <option key={farmer.id} value={farmer.member_number}>{farmer.full_name} · {farmer.member_number}</option>
              ))}
            </select>
            <div className="form-two-col">
              <div><label className="field-label" htmlFor="collection_date">Collection date</label><input id="collection_date" name="collection_date" type="date" value={form.collection_date} onChange={update} required /></div>
              <div><label className="field-label" htmlFor="session">Session</label><select id="session" name="session" value={form.session} onChange={update}><option value="MORNING">Morning</option><option value="EVENING">Evening</option></select></div>
            </div>
            <div className="form-two-col">
              <div><label className="field-label" htmlFor="accepted_litres">Accepted litres</label><input id="accepted_litres" name="accepted_litres" type="number" min="0" step="0.01" value={form.accepted_litres} onChange={update} placeholder="0.00" required /></div>
              <div><label className="field-label" htmlFor="rejected_litres">Rejected litres</label><input id="rejected_litres" name="rejected_litres" type="number" min="0" step="0.01" value={form.rejected_litres} onChange={update} placeholder="0.00" /></div>
            </div>
            {Number(form.rejected_litres) > 0 && (
              <div><label className="field-label" htmlFor="rejection_reason">Quality reason</label><select id="rejection_reason" name="rejection_reason" value={form.rejection_reason} onChange={update} required><option value="">Choose a reason</option><option>High Acidity</option><option>Water Adulteration</option><option>Sour/Curdled</option><option>Foreign Matter</option></select></div>
            )}
            <button className="button button-primary button-wide" type="submit" disabled={saving || !farmers.length}>
              <Check size={16} /> {saving ? "Saving delivery…" : "Save delivery"}
            </button>
            {!farmers.length && !farmersQuery.isPending && <p className="form-help">Register a farmer before recording an intake.</p>}
          </form>
        </Panel>

        <div className="ledger-column">
          <div className="metric-pair">
            <div className="mini-metric"><span>Accepted today</span><strong>{formatLitres(acceptedTotal)}</strong><Milk size={18} /></div>
            <div className="mini-metric"><span>Rejected today</span><strong>{formatLitres(rejectedTotal)}</strong><AlertTriangle size={18} /></div>
          </div>
          <Panel title="Daily ledger" description={`Deliveries for ${formatDate(form.collection_date)}`} action={<button className="icon-button" onClick={() => ledgerQuery.refetch()} aria-label="Refresh ledger"><RefreshCw size={16} /></button>}>
            {ledgerQuery.isPending ? <TableSkeleton rows={6} columns={6} label="Loading intake ledger…" /> : entries.length ? (
              <div className="table-scroll">
                <table className="data-table intake-table">
                  <thead><tr><th>Farmer</th><th>Session</th><th className="number">Accepted</th><th className="number">Rejected</th><th>Recorded by</th><th /></tr></thead>
                  <tbody>{entries.map((row) => (
                    <tr key={row.id}>
                      <td><b>{row.farmer_name}</b><small>{row.member_number}</small></td>
                      <td><span className="session-tag">{row.session.toLowerCase()}</span></td>
                      <td className="number">{formatLitres(row.accepted_litres)}</td>
                      <td className="number">{formatLitres(row.rejected_litres)}</td>
                      <td>{row.recorded_by || "—"}</td>
                      <td><button className="button button-outline button-small" onClick={() => setReceipt({ record: row, reprint: true })}>Print</button></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <div className="table-empty">No deliveries recorded for this date.</div>}
          </Panel>
        </div>
      </div>
    </div>
  );
}
