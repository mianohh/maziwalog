import { ArrowUpRight, CircleDollarSign, Clock3, Smartphone } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../auth/useAuth";
import { ReceiptPreview } from "../components/PrintDocuments";
import { EmptyState, ErrorState, InlineAlert, LoadingState, PageHeader, Panel, StatusPill } from "../components/ui";
import { createStkPush, getFarmers, getPayments, getPaymentStatus } from "../services/api";
import { formatKES } from "../services/formatters";

export default function Payments() {
  const { user } = useAuth();
  const [farmers, setFarmers] = useState([]);
  const [payments, setPayments] = useState([]);
  const [memberNumber, setMemberNumber] = useState("");
  const [phone, setPhone] = useState("");
  const [amount, setAmount] = useState("");
  const [currentPayment, setCurrentPayment] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [receipt, setReceipt] = useState(null);
  const workspaces = user.coolers || user.memberships?.map((membership) => membership.cooler) || [];
  const cooler = workspaces.find((workspace) => String(workspace.id) === String(user.active_cooler_id));

  const load = useCallback(async () => {
    try {
      const [farmerRows, paymentRows] = await Promise.all([getFarmers(), getPayments()]);
      setFarmers(farmerRows.filter((farmer) => farmer.is_active));
      setPayments(paymentRows);
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void Promise.resolve().then(load); }, [load]);

  const checkoutRequestId = currentPayment?.checkout_request_id;
  useEffect(() => {
    if (!checkoutRequestId || currentPayment?.status !== "PENDING") return undefined;
    let active = true;
    let timer;
    let attempts = 0;
    async function poll() {
      try {
        const status = await getPaymentStatus(checkoutRequestId);
        if (!active) return;
        setCurrentPayment(status);
        if (status.status === "SUCCESS") {
          setNotice("M-Pesa confirmed the payment.");
          await load();
        } else if (status.status === "PENDING" && attempts < 45) {
          attempts += 1;
          timer = window.setTimeout(poll, 4000);
        }
      } catch (requestError) {
        if (active) setError(requestError.message);
      }
    }
    timer = window.setTimeout(poll, 2500);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [checkoutRequestId, currentPayment?.status, load]);

  function chooseFarmer(event) {
    const selected = event.target.value;
    setMemberNumber(selected);
    const farmer = farmers.find((item) => item.member_number === selected);
    if (farmer) setPhone(farmer.phone_number);
  }

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await createStkPush({ member_number: memberNumber, phone, amount });
      setCurrentPayment(result);
      setNotice("STK prompt sent. Ask the farmer to approve it on their phone.");
      setAmount("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-stack">
      <PageHeader eyebrow="Co-op till" title="M-Pesa" description="Record shop repayments after the member approves the prompt on their phone." />
      {error && <ErrorState error={error} onRetry={() => { setLoading(true); setError(""); load(); }} />}
      {notice && <InlineAlert tone="success">{notice}</InlineAlert>}
      {receipt && <ReceiptPreview kind="payment" record={receipt} cooler={cooler} onClose={() => setReceipt(null)} />}
      <div className="split-content">
        <Panel title="Send a payment prompt" description="The farmer approves the payment on their handset." className="form-panel">
          <form className="form-stack" onSubmit={submit}>
            <label className="field-label" htmlFor="member_number">Farmer account</label>
            <select id="member_number" value={memberNumber} onChange={chooseFarmer} required>
              <option value="">Select a farmer</option>
              {farmers.map((farmer) => <option key={farmer.id} value={farmer.member_number}>{farmer.full_name} · {farmer.member_number}</option>)}
            </select>
            <label className="field-label" htmlFor="payment-phone">M-Pesa phone number</label>
            <input id="payment-phone" type="tel" inputMode="tel" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="0712 345 678" required />
            <label className="field-label" htmlFor="payment-amount">Amount (KES)</label>
            <input id="payment-amount" type="number" min="1" max="70000" step="1" value={amount} onChange={(event) => setAmount(event.target.value)} placeholder="0" required />
            <p className="form-help">This request is recorded against the farmer’s store-credit balance after M-Pesa confirms it.</p>
            <button className="button button-primary button-wide" type="submit" disabled={saving || !farmers.length}><ArrowUpRight size={16} />{saving ? "Sending request…" : "Send STK prompt"}</button>
            {!farmers.length && !loading && <p className="form-help">Add an active farmer before requesting a payment.</p>}
          </form>
          {currentPayment && <div className={`payment-status status-${currentPayment.status?.toLowerCase()}`}><span className="payment-status-icon"><Clock3 size={18} /></span><span><b>{currentPayment.status_display || currentPayment.status}</b><small>{currentPayment.mpesa_receipt_number || currentPayment.result_desc || currentPayment.checkout_request_id}</small></span><StatusPill value={currentPayment.status} /></div>}
        </Panel>
        <Panel title="Payment flow" description="A clear audit trail from request to confirmation">
          <div className="payment-flow">
            <div className="flow-step"><span>01</span><Smartphone size={17} /><div><b>Prompt sent</b><small>Safaricom sends an STK request to the selected phone.</small></div></div>
            <div className="flow-line" />
            <div className="flow-step"><span>02</span><CircleDollarSign size={17} /><div><b>Farmer approves</b><small>The farmer enters their M-Pesa PIN on their own device.</small></div></div>
            <div className="flow-line" />
            <div className="flow-step"><span>03</span><Clock3 size={17} /><div><b>Ledger updated</b><small>Confirmation and receipt are saved to the cooperative record.</small></div></div>
          </div>
        </Panel>
      </div>
      <Panel title="Recent payment requests" description="Latest M-Pesa transactions for this cooperative">
        {loading ? <LoadingState label="Loading payment history…" /> : payments.length ? (
          <div className="table-scroll"><table className="data-table payments-table"><thead><tr><th>Farmer</th><th>Phone</th><th>Date</th><th>Receipt</th><th className="number">Amount</th><th>Status</th><th /></tr></thead><tbody>{payments.map((item) => <tr key={item.checkout_request_id}><td><b>{item.farmer_name || "Co-op account"}</b><small>{item.member_number || item.account_reference}</small></td><td>{item.phone_number}</td><td>{new Date(item.created_at).toLocaleString("en-KE", { dateStyle: "medium", timeStyle: "short" })}</td><td>{item.mpesa_receipt_number || "—"}</td><td className="number amount-cell">{formatKES(item.amount_kes)}</td><td><StatusPill value={item.status} /></td><td>{item.status === "SUCCESS" && <button className="button button-outline button-small" onClick={() => setReceipt(item)}>Print</button>}</td></tr>)}</tbody></table></div>
        ) : <EmptyState title="No payment requests yet" description="Payment requests and M-Pesa receipts will appear here." />}
      </Panel>
    </div>
  );
}
