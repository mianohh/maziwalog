import { ArrowDownToLine, ArrowUpRight, CheckCircle2, Clock3, Droplets, Milk, Wallet } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, Panel, StatusPill } from "../components/ui";
import { createStkPush, getFarmerPortal, getPaymentStatus } from "../services/api";
import { formatDate, formatKES, formatLitres } from "../services/formatters";

export default function FarmerPortal() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [paymentError, setPaymentError] = useState("");
  const [notice, setNotice] = useState("");
  const [phone, setPhone] = useState("");
  const [amount, setAmount] = useState("");
  const [startingPayment, setStartingPayment] = useState(false);
  const [payment, setPayment] = useState(null);

  const load = useCallback(async () => {
    try {
      const portal = await getFarmerPortal();
      setData(portal);
      setPhone((current) => current || portal.farmer.phone_number);
      setAmount((current) => current || String(Math.floor(Number(portal.summary.unpaid_credit_kes))));
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void Promise.resolve().then(load); }, [load]);

  const checkoutRequestId = payment?.checkout_request_id;
  useEffect(() => {
    if (!checkoutRequestId || payment?.status !== "PENDING") return undefined;
    let active = true;
    let timer;
    let attempts = 0;

    async function poll() {
      try {
        const status = await getPaymentStatus(checkoutRequestId);
        if (!active) return;
        setPayment(status);
        if (status.status === "SUCCESS") {
          setNotice("Payment confirmed. Your balance will reflect the repayment.");
          await load();
        } else if (status.status === "PENDING" && attempts < 45) {
          attempts += 1;
          timer = window.setTimeout(poll, 4000);
        }
      } catch (requestError) {
        if (active) setPaymentError(requestError.message);
      }
    }

    timer = window.setTimeout(poll, 2500);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [checkoutRequestId, payment?.status, load]);

  async function startPayment(event) {
    event.preventDefault();
    setStartingPayment(true);
    setPaymentError("");
    setNotice("");
    try {
      const result = await createStkPush({ phone, amount: String(amount) });
      setPayment(result);
      setNotice("Payment prompt sent. Enter your M-Pesa PIN on your phone.");
    } catch (requestError) {
      setPaymentError(requestError.message);
    } finally {
      setStartingPayment(false);
    }
  }

  if (loading) return <LoadingState label="Loading your farmer portal…" />;
  if (error) return <ErrorState error={error} onRetry={() => { setLoading(true); setError(""); load(); }} />;
  if (!data) return null;

  const summary = data.summary;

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
            <form className="form-stack" onSubmit={startPayment}>
              <label className="field-label" htmlFor="phone">M-Pesa number</label><input id="phone" type="tel" inputMode="tel" value={phone} onChange={(event) => setPhone(event.target.value)} required />
              <label className="field-label" htmlFor="amount">Amount (KES)</label><input id="amount" type="number" min="1" max="70000" step="1" value={amount} onChange={(event) => setAmount(event.target.value)} required />
              <p className="form-help">Outstanding credit: {formatKES(summary.unpaid_credit_kes)}. You’ll approve the transaction on your phone.</p>
              <button className="button button-primary button-wide" type="submit" disabled={startingPayment || !Number(amount)}><ArrowUpRight size={16} />{startingPayment ? "Sending prompt…" : "Request payment prompt"}</button>
            </form>
            {payment && <div className={`payment-status status-${payment.status?.toLowerCase()}`}><span className="payment-status-icon">{payment.status === "SUCCESS" ? <CheckCircle2 size={18} /> : <Clock3 size={18} />}</span><span><b>{payment.status_display || payment.status}</b><small>{payment.status === "PENDING" ? "Waiting for confirmation from M-Pesa…" : payment.mpesa_receipt_number || payment.result_desc || payment.checkout_request_id}</small></span><StatusPill value={payment.status} /></div>}
          </Panel>
          <Panel title="Store credit history" description="Recent supplies issued to your account">
            {data.credits.length ? <div className="credit-activity">{data.credits.map((credit) => <div className="credit-activity-row" key={credit.id}><span className="credit-item-icon"><Wallet size={16} /></span><span><b>{credit.item_name}</b><small>{formatDate(credit.transaction_date)} · {credit.quantity} × {formatKES(credit.unit_price_kes, 2)}</small></span><strong>{formatKES(credit.total_amount_kes)}</strong></div>)}</div> : <EmptyState title="No credit activity" description="Store purchases will appear here." />}
          </Panel>
          <Panel title="Account details">
            <div className="account-details"><span>Member number</span><b>{data.farmer.member_number}</b><span>Phone number</span><b>{data.farmer.phone_number}</b></div>
            <button className="button button-outline button-wide" onClick={() => { setLoading(true); load(); }}><ArrowDownToLine size={15} /> Refresh account</button>
          </Panel>
        </div>
      </div>
    </div>
  );
}
