import { ClipboardCheck, FileText, RefreshCw, Wallet } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { StatementPaperPreview } from "../components/PrintDocuments";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, Panel, StatusPill } from "../components/ui";
import { generateStatements, getStatements, markStatementPaid } from "../services/api";
import { formatKES, formatLitres } from "../services/formatters";

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];
const CURRENT_DATE = new Date();

export default function Statements() {
  const [year, setYear] = useState(String(CURRENT_DATE.getFullYear()));
  const [month, setMonth] = useState(String(CURRENT_DATE.getMonth() + 1));
  const [data, setData] = useState(null);
  const [receipts, setReceipts] = useState({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [printStatement, setPrintStatement] = useState(null);

  const load = useCallback(async () => {
    try {
      setData(await getStatements(year, month));
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }, [year, month]);

  useEffect(() => { void Promise.resolve().then(load); }, [load]);

  async function generate() {
    setBusy("generate");
    setError("");
    setNotice("");
    try {
      const result = await generateStatements(year, month);
      setNotice(`${result.generated} statement${result.generated === 1 ? "" : "s"} generated for ${MONTHS[Number(month) - 1]} ${year}.`);
      setLoading(true);
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy("");
    }
  }

  async function markPaid(statementId) {
    setBusy(`paid-${statementId}`);
    setError("");
    setNotice("");
    try {
      await markStatementPaid(statementId, receipts[statementId] || "");
      setNotice("Payout receipt recorded.");
      setReceipts((current) => ({ ...current, [statementId]: "" }));
      setPrintStatement(null);
      setLoading(true);
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy("");
    }
  }

  const rows = data?.statements || [];
  const years = Array.from({ length: 5 }, (_, index) => CURRENT_DATE.getFullYear() - index);

  return (
    <div className="page-stack">
      <PageHeader eyebrow="Month-end reconciliation" title="Statements" description="Reconcile accepted milk, shop credit, and payout receipts." actions={<button className="button button-primary" onClick={generate} disabled={busy === "generate"}><RefreshCw size={16} />{busy === "generate" ? "Generating…" : "Generate statements"}</button>} />
      {error && <ErrorState error={error} onRetry={() => { setLoading(true); setError(""); load(); }} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {data?.prior_month_open && <InlineAlert>Close the prior month before printing this statement.</InlineAlert>}
      <Panel className="filter-panel-row">
        <div className="period-picker">
          <div><label className="field-label" htmlFor="statement-month">Statement month</label><select id="statement-month" value={month} onChange={(event) => { setLoading(true); setMonth(event.target.value); }}>{MONTHS.map((name, index) => <option key={name} value={index + 1}>{name}</option>)}</select></div>
          <div><label className="field-label" htmlFor="statement-year">Year</label><select id="statement-year" value={year} onChange={(event) => { setLoading(true); setYear(event.target.value); }}>{years.map((value) => <option key={value}>{value}</option>)}</select></div>
          <p>Statements can be regenerated after intake or credit corrections.</p>
        </div>
      </Panel>
      {data && (
        <div className="stats-grid">
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-blue"><FileText size={18} /></div><div className="stat-copy"><span>Accepted milk</span><strong>{formatLitres(data.totals.litres)}</strong></div></div>
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-green"><ClipboardCheck size={18} /></div><div className="stat-copy"><span>Gross earnings</span><strong>{formatKES(data.totals.gross)}</strong></div></div>
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-amber"><Wallet size={18} /></div><div className="stat-copy"><span>Store credit deducted</span><strong>{formatKES(data.totals.credit)}</strong></div></div>
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-purple"><Wallet size={18} /></div><div className="stat-copy"><span>Net payout</span><strong>{formatKES(data.totals.net)}</strong></div></div>
        </div>
      )}
      <Panel title={`${MONTHS[Number(month) - 1]} ${year}`} description="Review each farmer’s reconciliation and record co-op payout receipts.">
        {loading ? <LoadingState label="Loading monthly statements…" /> : rows.length ? (
          <div className="table-scroll">
            <table className="data-table statement-table">
              <thead><tr><th>Farmer</th><th className="number">Litres</th><th className="number">Gross</th><th className="number">Credit</th><th className="number">Net payout</th><th>Status / receipt</th><th /></tr></thead>
              <tbody>{rows.map((statement) => (
                <tr key={statement.id}>
                  <td><b>{statement.farmer_name}</b><small>{statement.member_number}</small></td>
                  <td className="number">{formatLitres(statement.total_accepted_litres)}</td>
                  <td className="number">{formatKES(statement.gross_earnings_kes)}</td>
                  <td className="number">{formatKES(statement.store_credit_deducted_kes)}</td>
                  <td className="number amount-cell">{formatKES(statement.net_payout_kes)}</td>
                  <td className="statement-status">
                    <StatusPill value={statement.payout_status} />
                    {statement.coop_mpesa_payout_receipt ? <small>{statement.coop_mpesa_payout_receipt}</small> : statement.payout_status === "PENDING" && Number(statement.net_payout_kes) > 0 && (
                      <div className="receipt-entry">
                        <input
                          aria-label={`M-Pesa receipt for ${statement.farmer_name}`}
                          placeholder="Receipt code"
                          value={receipts[statement.id] || ""}
                          onChange={(event) => setReceipts((current) => ({ ...current, [statement.id]: event.target.value }))}
                        />
                        <button className="button button-outline button-small" onClick={() => markPaid(statement.id)} disabled={busy === `paid-${statement.id}` || !receipts[statement.id]?.trim()}>
                          {busy === `paid-${statement.id}` ? "…" : "Close"}
                        </button>
                      </div>
                    )}
                  </td>
                  <td className="table-action"><button className="button button-outline button-small" onClick={() => setPrintStatement(statement)} disabled={data.prior_month_open} title={data.prior_month_open ? "Close the prior month before printing" : "Preview and print statement"}><FileText size={14} />Print</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <EmptyState title="No statements for this month" description="Generate the statements to calculate earnings from accepted milk and store credit." action={<button className="button button-primary button-small" onClick={generate} disabled={busy === "generate"}>Generate statements</button>} />}
      </Panel>
      {printStatement && !data?.prior_month_open && (
        <StatementPaperPreview
          key={printStatement.id}
          statement={printStatement}
          cooler={data?.cooler}
          preparedBy={data?.prepared_by}
          receipt={receipts[printStatement.id]}
          onReceiptChange={(value) => setReceipts((current) => ({ ...current, [printStatement.id]: value }))}
          onCloseStatement={() => markPaid(printStatement.id)}
          closing={busy === `paid-${printStatement.id}`}
          onClose={() => setPrintStatement(null)}
        />
      )}
    </div>
  );
}
