import { ArrowUpRight, Search, UserPlus, Users } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, Panel, StatusPill } from "../components/ui";
import { createFarmer, getFarmers } from "../services/api";

const initialForm = { member_number: "", full_name: "", phone_number: "", national_id: "" };

export default function Farmers() {
  const [farmers, setFarmers] = useState([]);
  const [form, setForm] = useState(initialForm);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      setFarmers(await getFarmers());
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void Promise.resolve().then(load); }, [load]);

  const visibleFarmers = useMemo(() => {
    const search = query.trim().toLowerCase();
    return farmers.filter((farmer) =>
      !search ||
      [farmer.full_name, farmer.member_number, farmer.phone_number]
        .some((value) => value?.toLowerCase().includes(search)),
    );
  }, [farmers, query]);

  function update(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }));
  }

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const farmer = await createFarmer(form);
      setFarmers((current) => [...current, farmer].sort((a, b) => a.full_name.localeCompare(b.full_name)));
      setForm(initialForm);
      setNotice(`${farmer.full_name} has been added to the farmer register.`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader eyebrow="People and membership" title="Members" description="Keep member details accurate across intake, credit, and payout records." />
      {error && <ErrorState error={error} onRetry={() => { setLoading(true); setError(""); load(); }} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      <div className="stats-grid stats-grid-compact">
        <div className="stat-card stat-card-inline"><div className="stat-icon tone-green"><Users size={18} /></div><div className="stat-copy"><span>Registered farmers</span><strong>{farmers.length}</strong></div></div>
        <div className="stat-card stat-card-inline"><div className="stat-icon tone-blue"><UserPlus size={18} /></div><div className="stat-copy"><span>Active members</span><strong>{farmers.filter((farmer) => farmer.is_active).length}</strong></div></div>
      </div>
      <div className="split-content">
        <Panel title="Add a farmer" description="Member numbers must be unique within your cooperative." className="form-panel">
          <form className="form-stack" onSubmit={submit}>
            <label className="field-label" htmlFor="member_number">Member number</label>
            <input id="member_number" name="member_number" value={form.member_number} onChange={update} placeholder="e.g. MZ-0042" required maxLength={30} />
            <label className="field-label" htmlFor="full_name">Full name</label>
            <input id="full_name" name="full_name" value={form.full_name} onChange={update} placeholder="Farmer’s full name" required maxLength={150} />
            <label className="field-label" htmlFor="phone_number">M-Pesa phone number</label>
            <input id="phone_number" name="phone_number" type="tel" inputMode="tel" value={form.phone_number} onChange={update} placeholder="0712 345 678" required maxLength={20} />
            <label className="field-label" htmlFor="national_id">National ID <span className="optional">(optional)</span></label>
            <input id="national_id" name="national_id" value={form.national_id} onChange={update} placeholder="ID number" maxLength={20} />
            <button className="button button-primary button-wide" type="submit" disabled={saving}><UserPlus size={16} />{saving ? "Adding farmer…" : "Add farmer"}</button>
          </form>
        </Panel>

        <Panel
          title="All farmers"
          description={`${visibleFarmers.length} member${visibleFarmers.length === 1 ? "" : "s"} in this view`}
          action={<label className="search-control"><Search size={15} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search farmers" aria-label="Search farmers" /></label>}
          className="register-panel"
        >
          {loading ? <LoadingState label="Loading farmer register…" /> : visibleFarmers.length ? (
            <div className="table-scroll">
              <table className="data-table members-table">
                <thead><tr><th>Farmer</th><th>Phone</th><th>Member since</th><th>Status</th></tr></thead>
                <tbody>{visibleFarmers.map((farmer) => (
                  <tr key={farmer.id}>
                    <td><div className="person-cell"><span><b>{farmer.full_name}</b><small>{farmer.member_number}</small></span></div></td>
                    <td>{farmer.phone_number}</td>
                    <td>{farmer.created_at ? new Date(farmer.created_at).toLocaleDateString("en-KE", { month: "short", year: "numeric" }) : "—"}</td>
                    <td><StatusPill value={farmer.is_active ? "Active" : "Inactive"} /></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          ) : <EmptyState title={query ? "No farmers match that search" : "No farmers yet"} description={query ? "Try a member number, name, or phone number." : "Add your first farmer to start recording milk deliveries."} />}
          {!loading && farmers.length > 8 && <div className="panel-footnote"><ArrowUpRight size={14} /> Search the register to quickly find a member</div>}
        </Panel>
      </div>
    </div>
  );
}
