import { ArrowDownLeft, Boxes, CircleDollarSign, Plus } from "lucide-react";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../auth/useAuth";
import { ReceiptPreview } from "../components/PrintDocuments";
import { EmptyState, ErrorState, InlineAlert, PageHeader, Panel, TableSkeleton } from "../components/ui";
import { createCredit, getCredits, getFarmers } from "../services/api";
import { useWorkspaceId } from "../services/queryKeys";
import { formatDate, formatKES } from "../services/formatters";

const today = () => new Date().toLocaleDateString("en-CA");
const emptyForm = () => ({ member_number: "", item_name: "", quantity: "1", unit_price_kes: "", transaction_date: today() });

export default function Credits() {
  const { user } = useAuth();
  const workspaceId = useWorkspaceId();
  const queryClient = useQueryClient();
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [receipt, setReceipt] = useState(null);
  const workspaces = user.coolers || user.memberships?.map((membership) => membership.cooler) || [];
  const cooler = workspaces.find((workspace) => String(workspace.id) === String(user.active_cooler_id));

  // Shared with Intake, Payments and the register, so switching between those
  // pages reuses one response instead of refetching the register each time.
  const farmersQuery = useQuery({
    queryKey: ["farmers", "picker", workspaceId],
    queryFn: getFarmers,
  });
  const creditsQuery = useQuery({
    queryKey: ["credits", workspaceId],
    queryFn: getCredits,
  });

  const recordCredit = useMutation({
    mutationFn: createCredit,
    onSuccess: (credit) => {
      // Written straight into the cache: the ledger updates without waiting
      // on a follow-up GET.
      queryClient.setQueryData(["credits", workspaceId], (current) => ({
        ...current,
        transactions: [credit, ...(current?.transactions || [])],
        total_kes: String(Number(current?.total_kes || 0) + Number(credit.total_amount_kes)),
      }));
      setReceipt({
        record: credit,
        shopBalance: credit.shop_balance_kes,
        reprint: false,
      });
      setForm(emptyForm());
      setNotice(`KES ${Number(credit.total_amount_kes).toLocaleString("en-KE")} credit recorded.`);
    },
    onError: (requestError) => setError(requestError.message),
  });

  const farmers = (farmersQuery.data || []).filter((farmer) => farmer.is_active);
  const credits = creditsQuery.data?.transactions || [];
  const total = creditsQuery.data?.total_kes || "0";
  const queryError = farmersQuery.error?.message || creditsQuery.error?.message;
  const saving = recordCredit.isPending;

  const calculatedTotal = useMemo(
    () => Number(form.quantity || 0) * Number(form.unit_price_kes || 0),
    [form.quantity, form.unit_price_kes],
  );

  function update(event) {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    recordCredit.mutate(form);
  }

  function retry() {
    setError("");
    farmersQuery.refetch();
    creditsQuery.refetch();
  }

  return (
    <div className="page-stack">
      <PageHeader eyebrow="Agrovet and dairy-meal ledger" title="Agrovet" description="Record dairy meal, salt, and minerals on the shop book. This is credit, not a till sale." />
      {error && <ErrorState error={error} onRetry={() => setError("")} />}
      {!error && queryError && <ErrorState error={queryError} onRetry={retry} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {receipt && <ReceiptPreview kind="credit" record={receipt.record} cooler={cooler} shopBalance={receipt.shopBalance} reprint={receipt.reprint} onClose={() => setReceipt(null)} />}
      <div className="stats-grid stats-grid-compact">
        <div className="stat-card stat-card-inline"><div className="stat-icon tone-amber"><CircleDollarSign size={19} /></div><div className="stat-copy"><span>Total credit issued</span><strong>{formatKES(total)}</strong><small>All recorded transactions</small></div></div>
        <div className="stat-card stat-card-inline"><div className="stat-icon tone-blue"><Boxes size={19} /></div><div className="stat-copy"><span>Credit transactions</span><strong>{credits.length}</strong><small>Latest 200 entries</small></div></div>
      </div>
      <div className="split-content">
        <Panel title="Issue store credit" description="The total is calculated from quantity × unit price." className="form-panel">
          <form className="form-stack" onSubmit={submit}>
            <label className="field-label" htmlFor="member_number">Farmer</label>
            <select id="member_number" name="member_number" value={form.member_number} onChange={update} required>
              <option value="">Select a farmer</option>
              {farmers.map((farmer) => <option value={farmer.member_number} key={farmer.id}>{farmer.full_name} · {farmer.member_number}</option>)}
            </select>
            <label className="field-label" htmlFor="item_name">Item or supply</label>
            <input id="item_name" name="item_name" value={form.item_name} onChange={update} placeholder="Dairy meal, mineral salts…" required maxLength={120} />
            <div className="form-two-col">
              <div><label className="field-label" htmlFor="quantity">Quantity</label><input id="quantity" name="quantity" type="number" step="0.01" min="0.01" value={form.quantity} onChange={update} required /></div>
              <div><label className="field-label" htmlFor="unit_price_kes">Unit price (KES)</label><input id="unit_price_kes" name="unit_price_kes" type="number" step="0.01" min="0" value={form.unit_price_kes} onChange={update} placeholder="0.00" required /></div>
            </div>
            <div><label className="field-label" htmlFor="transaction_date">Date issued</label><input id="transaction_date" name="transaction_date" type="date" value={form.transaction_date} onChange={update} required /></div>
            <div className="total-preview"><span>Transaction total</span><strong>{formatKES(calculatedTotal, 2)}</strong></div>
            <button className="button button-primary button-wide" type="submit" disabled={saving || !farmers.length}><Plus size={16} />{saving ? "Recording credit…" : "Record credit"}</button>
            {!farmers.length && !farmersQuery.isPending && <p className="form-help">Add an active farmer before issuing store credit.</p>}
          </form>
        </Panel>

        <Panel title="Recent transactions" description="Credit issued by this cooperative">
          {creditsQuery.isPending ? <TableSkeleton rows={6} columns={5} label="Loading credit ledger…" /> : credits.length ? (
            <div className="table-scroll">
              <table className="data-table credit-table">
                <thead><tr><th>Farmer</th><th>Item</th><th>Date</th><th className="number">Amount</th><th /></tr></thead>
                <tbody>{credits.map((credit) => (
                  <tr key={credit.id}>
                    <td><b>{credit.farmer_name}</b><small>{credit.member_number}</small></td>
                    <td>{credit.item_name}<small>{credit.quantity} × {formatKES(credit.unit_price_kes, 2)}</small></td>
                    <td>{formatDate(credit.transaction_date)}</td>
                    <td className="number amount-cell">{formatKES(credit.total_amount_kes)}</td>
                    <td><button className="button button-outline button-small" onClick={() => setReceipt({ record: credit, shopBalance: credit.shop_balance_kes, reprint: true })}>Print</button></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          ) : <EmptyState title="No credit entries" description="Issued supplies will appear here once they are recorded." />}
          {!creditsQuery.isPending && credits.length > 0 && <div className="panel-footnote"><ArrowDownLeft size={14} /> Credit is included in month-end reconciliation</div>}
        </Panel>
      </div>
    </div>
  );
}
