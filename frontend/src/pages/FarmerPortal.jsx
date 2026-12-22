import { ArrowDownToLine, ArrowUpRight, CheckCircle2, Clock3, Droplets, Milk, Wallet } from "lucide-react";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, Panel, StatusPill } from "../components/ui";
import { createStkPush, getFarmerPortal } from "../services/api";
import { useWorkspaceId } from "../services/queryKeys";
import { useStkPoll } from "../hooks/useStkPoll";
import { formatDate, formatKES, formatLitres } from "../services/formatters";

export default function FarmerPortal() {
  const workspaceId = useWorkspaceId();
  const queryClient = useQueryClient();
  const [paymentError, setPaymentError] = useState("");
  const [notice, setNotice] = useState("");
  const [phone, setPhone] = useState(null);
  const [amount, setAmount] = useState(null);
  const [payment, setPayment] = useState(null);

  const portalQuery = useQuery({
    queryKey: ["farmer-portal", workspaceId],
    queryFn: getFarmerPortal,
  });

  const startPayment = useMutation({
    mutationFn: createStkPush,
    onSuccess: (result) => {
      setPayment(result);
      setNotice("Payment prompt sent. Enter your M-Pesa PIN on your phone.");
    },
    onError: (requestError) => setPaymentError(requestError.message),
  });

  useStkPoll(payment, {
    onStatus: (status) => {
      setPayment(status);
      if (status.status === "SUCCESS") {
        setNotice("Payment confirmed. Your balance will reflect the repayment.");
        queryClient.invalidateQueries({ queryKey: ["farmer-portal", workspaceId] });
      }
    },
    onError: (requestError) => setPaymentError(requestError.message),
  });

  if (portalQuery.isPending) return <LoadingState label="Loading your farmer portal…" />;
  if (portalQuery.error) return <ErrorState error={portalQuery.error.message} onRetry={() => portalQuery.refetch()} />;

  const data = portalQuery.data;
  if (!data) return null;

  const summary = data.summary;
  // ## The inputs show the account defaults until the member edits them;
  // ## resolve them at submit time so an untouched field can never post
  // ## null (or the string "null") to the STK push.
  const defaultPhone = data.farmer.phone_number;
  const defaultAmount = String(Math.floor(Number(summary.unpaid_credit_kes) || 0));

  return (
    <div className="page-stack">
      <PageHeader eyebrow={`${data.farmer.cooler_name || "Your cooperative"} · ${data.farmer.member_number}`} title="My milk" description="Your deliveries, shop credit, and payout summary for this month." />
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {paymentError && <InlineAlert>{paymentError}</InlineAlert>}
      <div className="farmer-hero">
        <div className="farmer-hero-copy"><span className="eyebrow">Your current balance</span><strong>{formatKES(summary.net_kes)}</strong><span>Estimated net payout this month</span></div>
        <div className="farmer-hero-detail"><div><Droplets size={18} /><span><b>{formatLitres(summary.accepted_litres)}</b><small>Accepted milk</small></span></div><div><Wallet size={18} /><span><b>{formatKES(summary.unpaid_credit_kes)}</b><small>Store credit remaining</small></span></div><div><Milk size={18} /><span><b>{formatKES(summary.rate_per_litre_kes, 2)}</b><small>Rate per litre</small></span></div></div>
      </div>
      <div className="farmer-columns">
        <div className="page-stack">
          <Panel title="Recent milk deliveries" description="Your latest collection records">
            {data.intakes.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>Date</th><th>Session</th><th className="number">Accepted</th><th className="number">Rejected</th></tr></thead><tbody>{data.intakes.map((row) => <tr key={row.id}><td>{formatDate(row.collection_date)}</td><td><span className="session-tag">{row.session.toLowerCase()}</span></td><td className="number">{formatLitres(row.accepted_litres)}</td><td className="number">{formatLitres(row.rejected_litres)}</td></tr>)}</tbody></table></div> : <EmptyState title="No deliveries yet" description="Your milk collection records will appear here." />}
          </Panel>
          <Panel title="Monthly statements" description="Your latest payout reconciliations">
            {data.statements.length ? <div className="statement-cards">{data.statements.map((statement) => <div className="farmer-statement" key={statement.id}><div className="statement-period"><span className="period-icon"><Clock3 size={16} /></span><span><b>{statement.month_name}</b><small>{formatLitres(statement.total_accepted_litres)} accepted</small></span></div><div className="statement-value"><b>{formatKES(statement.net_payout_kes)}</b><StatusPill value={statement.payout_status} /></div></div>)}</div> : <EmptyState title="No statements available" description="Your cooperative will publish statements after month-end reconciliation." />}
          </Panel>
        </div>
        <div className="page-stack">
          <Panel title="Pay store credit" description="Request a secure M-Pesa prompt to repay your cooperative balance.">
            <form className="form-stack" onSubmit={(event) => { event.preventDefault(); setPaymentError(""); setNotice(""); startPayment.mutate({ phone: phone ?? defaultPhone, amount: amount ?? defaultAmount }); }}>
              <label className="field-label" htmlFor="phone">M-Pesa number</label><input id="phone" type="tel" inputMode="tel"               value={phone ?? defaultPhone} onChange={(event) => setPhone(event.target.value)} required />
              <label className="field-label" htmlFor="amount">Amount (KES)</label><input id="amount" type="number" min="1" max="70000" step="1"               value={amount ?? defaultAmount} onChange={(event) => setAmount(event.target.value)} required />
              <p className="form-help">Outstanding credit: {formatKES(summary.unpaid_credit_kes)}. You’ll approve the transaction on your phone.</p>
              <button className="button button-primary button-wide" type="submit" disabled={startPayment.isPending || !Number(amount ?? defaultAmount)}><ArrowUpRight size={16} />{startPayment.isPending ? "Sending prompt…" : "Request payment prompt"}</button>
            </form>
            {/* ## Live region: the PENDING -> SUCCESS transition is the one
                moment a screen-reader user must be told about. */}
            {payment && <div className={`payment-status status-${payment.status?.toLowerCase()}`} role="status"><span className="payment-status-icon">{payment.status === "SUCCESS" ? <CheckCircle2 size={18} /> : <Clock3 size={18} />}</span><span><b>{payment.status_display || payment.status}</b><small>{payment.status === "PENDING" ? "Waiting for confirmation from M-Pesa…" : payment.mpesa_receipt_number || payment.result_desc || payment.checkout_request_id}</small></span><StatusPill value={payment.status} /></div>}
          </Panel>
          <Panel title="Store credit history" description="Recent supplies issued to your account">
            {data.credits.length ? <div className="credit-activity">{data.credits.map((credit) => <div className="credit-activity-row" key={credit.id}><span className="credit-item-icon"><Wallet size={16} /></span><span><b>{credit.item_name}</b><small>{formatDate(credit.transaction_date)} · {credit.quantity} × {formatKES(credit.unit_price_kes, 2)}</small></span><strong>{formatKES(credit.total_amount_kes)}</strong></div>)}</div> : <EmptyState title="No credit activity" description="Store purchases will appear here." />}
          </Panel>
          <Panel title="Account details">
            <div className="account-details"><span>Member number</span><b>{data.farmer.member_number}</b><span>Phone number</span><b>{data.farmer.phone_number}</b></div>
            <button className="button button-outline button-wide" onClick={() => portalQuery.refetch()}><ArrowDownToLine size={15} /> Refresh account</button>
          </Panel>
        </div>
      </div>
    </div>
  );
}
