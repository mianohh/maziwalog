import { AlertTriangle, Check, Milk, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../auth/useAuth";
import { ReceiptPreview } from "../components/PrintDocuments";
import { ErrorState, InlineAlert, LoadingState, PageHeader, Panel } from "../components/ui";
import { createIntake, getFarmers, getIntakes } from "../services/api";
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
  const [farmers, setFarmers] = useState([]);
  const [entries, setEntries] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [receipt, setReceipt] = useState(null);
  const workspaces = user.coolers || user.memberships?.map((membership) => membership.cooler) || [];
  const cooler = workspaces.find((workspace) => String(workspace.id) === String(user.active_cooler_id));

  const load = useCallback(async (date) => {
    try {
      const [farmerRows, intakeRows] = await Promise.all([
        getFarmers(),
        getIntakes(date ? { date } : {}),
      ]);
      setFarmers(farmerRows);
      setEntries(intakeRows);
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void Promise.resolve().then(() => load(form.collection_date)); }, [form.collection_date, load]);

  function update(event) {
    const { name, value } = event.target;
    if (name === "collection_date") setLoading(true);
    setForm((current) => ({ ...current, [name]: value }));
  }

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const created = await createIntake({
        ...form,
        accepted_litres: form.accepted_litres,
        rejected_litres: form.rejected_litres || "0",
      });
      setReceipt({ record: created, reprint: false });
      setNotice("Milk delivery recorded in the ledger.");
      setForm((current) => ({
        ...emptyForm(),
        collection_date: current.collection_date,
        session: current.session === "MORNING" ? "EVENING" : "MORNING",
      }));
      setLoading(true);
      await load(form.collection_date);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  const acceptedTotal = entries.reduce((sum, row) => sum + Number(row.accepted_litres), 0);
  const rejectedTotal = entries.reduce((sum, row) => sum + Number(row.rejected_litres), 0);

  return (
    <div className="page-stack">
      <PageHeader eyebrow="Collection ledger" title="Milk intake" description="Record each farmer delivery as it arrives at the collection point." />
      {error && <ErrorState error={error} onRetry={() => { setLoading(true); setError(""); load(form.collection_date); }} />}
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
            {!farmers.length && !loading && <p className="form-help">Register a farmer before recording an intake.</p>}
          </form>
        </Panel>

        <div className="ledger-column">
          <div className="metric-pair">
            <div className="mini-metric"><span>Accepted today</span><strong>{formatLitres(acceptedTotal)}</strong><Milk size={18} /></div>
            <div className="mini-metric"><span>Rejected today</span><strong>{formatLitres(rejectedTotal)}</strong><AlertTriangle size={18} /></div>
          </div>
          <Panel title="Daily ledger" description={`Deliveries for ${formatDate(form.collection_date)}`} action={<button className="icon-button" onClick={() => { setLoading(true); load(form.collection_date); }} aria-label="Refresh ledger"><RefreshCw size={16} /></button>}>
            {loading ? <LoadingState label="Loading intake ledger…" /> : entries.length ? (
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
