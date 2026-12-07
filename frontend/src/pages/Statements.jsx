import { ClipboardCheck, FileText, RefreshCw, Wallet } from "lucide-react";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { StatementPaperPreview } from "../components/PrintDocuments";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, Panel, StatSkeleton, StatusPill, TableSkeleton } from "../components/ui";
import { generateStatements, getStatementDetail, getStatements, markStatementPaid } from "../services/api";
import { useWorkspaceId } from "../services/queryKeys";
import { formatKES, formatLitres } from "../services/formatters";

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];
const CURRENT_DATE = new Date();

export default function Statements() {
  const workspaceId = useWorkspaceId();
  const queryClient = useQueryClient();
  const [year, setYear] = useState(String(CURRENT_DATE.getFullYear()));
  const [month, setMonth] = useState(String(CURRENT_DATE.getMonth() + 1));
  const [receipts, setReceipts] = useState({});
  const [notice, setNotice] = useState("");
  const [printId, setPrintId] = useState(null);

  // No placeholderData here: showing last month's figures under this month's
  // heading would be worse than a skeleton for the moment it takes.
  const statementsQuery = useQuery({
    queryKey: ["statements", workspaceId, year, month],
    queryFn: () => getStatements(year, month),
  });

  // The list is a summary. Deliveries and shop issues are fetched only for the
  // single statement being printed, so the table never carries a month of
  // ledger rows for every member.
  const detailQuery = useQuery({
    queryKey: ["statement-detail", workspaceId, printId],
    queryFn: () => getStatementDetail(printId),
    enabled: printId !== null,
  });

  const generate = useMutation({
    mutationFn: () => generateStatements(year, month),
    onSuccess: (result) => {
      setNotice(`${result.generated} statement${result.generated === 1 ? "" : "s"} generated for ${MONTHS[Number(month) - 1]} ${year}.`);
      queryClient.invalidateQueries({ queryKey: ["statements", workspaceId] });
    },
  });

  const markPaid = useMutation({
    mutationFn: ({ id, receipt }) => markStatementPaid(id, receipt),
    onSuccess: (_, variables) => {
      setNotice("Payout receipt recorded.");
      setReceipts((current) => ({ ...current, [variables.id]: "" }));
      setPrintId(null);
      queryClient.invalidateQueries({ queryKey: ["statements", workspaceId] });
    },
  });

  const data = statementsQuery.data;
  const rows = data?.statements || [];
  const years = Array.from({ length: 5 }, (_, index) => CURRENT_DATE.getFullYear() - index);
  const busyGenerate = generate.isPending;
  const listRow = rows.find((row) => row.id === printId);
  const printStatement = listRow && detailQuery.data ? { ...listRow, ...detailQuery.data } : null;
  const queryError = statementsQuery.error?.message;
  const mutationError = generate.error?.message || markPaid.error?.message;

  return (
    <div className="page-stack">
      <PageHeader eyebrow="Month-end reconciliation" title="Statements" description="Reconcile accepted milk, shop credit, and payout receipts." actions={<button className="button button-primary" onClick={() => generate.mutate()} disabled={busyGenerate}><RefreshCw size={16} />{busyGenerate ? "Generating…" : "Generate statements"}</button>} />
      {mutationError && <ErrorState error={mutationError} onRetry={() => { generate.reset(); markPaid.reset(); }} />}
      {!mutationError && queryError && <ErrorState error={queryError} onRetry={() => statementsQuery.refetch()} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {data?.prior_month_open && <InlineAlert>Close the prior month before printing this statement.</InlineAlert>}
      <Panel className="filter-panel-row">
        <div className="period-picker">
          <div><label className="field-label" htmlFor="statement-month">Statement month</label><select id="statement-month" value={month} onChange={(event) => setMonth(event.target.value)}>{MONTHS.map((name, index) => <option key={name} value={index + 1}>{name}</option>)}</select></div>
          <div><label className="field-label" htmlFor="statement-year">Year</label><select id="statement-year" value={year} onChange={(event) => setYear(event.target.value)}>{years.map((value) => <option key={value}>{value}</option>)}</select></div>
          <p>Statements can be regenerated after intake or credit corrections.</p>
        </div>
      </Panel>
      {statementsQuery.isPending ? (
        <StatSkeleton />
      ) : data && (
        <div className="stats-grid">
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-blue"><FileText size={18} /></div><div className="stat-copy"><span>Accepted milk</span><strong>{formatLitres(data.totals.litres)}</strong></div></div>
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-green"><ClipboardCheck size={18} /></div><div className="stat-copy"><span>Gross earnings</span><strong>{formatKES(data.totals.gross)}</strong></div></div>
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-amber"><Wallet size={18} /></div><div className="stat-copy"><span>Store credit deducted</span><strong>{formatKES(data.totals.credit)}</strong></div></div>
          <div className="stat-card stat-card-inline"><div className="stat-icon tone-purple"><Wallet size={18} /></div><div className="stat-copy"><span>Net payout</span><strong>{formatKES(data.totals.net)}</strong></div></div>
        </div>
      )}
      <Panel title={`${MONTHS[Number(month) - 1]} ${year}`} description="Review each farmer’s reconciliation and record co-op payout receipts.">
        {statementsQuery.isPending ? <TableSkeleton rows={7} columns={7} label="Loading monthly statements…" /> : rows.length ? (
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
                        <button className="button button-outline button-small" onClick={() => markPaid.mutate({ id: statement.id, receipt: receipts[statement.id] || "" })} disabled={markPaid.isPending || !receipts[statement.id]?.trim()}>
                          {markPaid.isPending ? "…" : "Close"}
                        </button>
                      </div>
                    )}
                  </td>
                  <td className="table-action"><button className="button button-outline button-small" onClick={() => setPrintId(statement.id)} disabled={data.prior_month_open} title={data.prior_month_open ? "Close the prior month before printing" : "Preview and print statement"}><FileText size={14} />Print</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <EmptyState title="No statements for this month" description="Generate the statements to calculate earnings from accepted milk and store credit." action={<button className="button button-primary button-small" onClick={() => generate.mutate()} disabled={busyGenerate}>Generate statements</button>} />}
      </Panel>
      {printId !== null && !data?.prior_month_open && (
        detailQuery.isPending ? (
          <LoadingState label="Preparing statement…" />
        ) : printStatement && (
          <StatementPaperPreview
            key={printStatement.id}
            statement={printStatement}
            cooler={data?.cooler}
            preparedBy={data?.prepared_by}
            receipt={receipts[printStatement.id]}
            onReceiptChange={(value) => setReceipts((current) => ({ ...current, [printStatement.id]: value }))}
            onCloseStatement={() => markPaid.mutate({ id: printStatement.id, receipt: receipts[printStatement.id] || "" })}
            closing={markPaid.isPending}
            onClose={() => setPrintId(null)}
          />
        )
      )}
    </div>
  );
}
