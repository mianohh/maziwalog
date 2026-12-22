import { useState } from "react";
import { formatKES, formatLitres } from "../services/formatters";

function filenamePart(value) {
  return String(value || "receipt")
    .replace(/[^a-zA-Z0-9-]+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
}

function printTimestamp() {
  const now = new Date();
  const pad = (value, width = 2) => String(value).padStart(width, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}_${pad(now.getHours())}-${pad(now.getMinutes())}-${pad(now.getSeconds())}-${pad(now.getMilliseconds(), 3)}`;
}

function printDocument(name) {
  const previousTitle = document.title;
  document.title = `${filenamePart(name)}_${printTimestamp()}`;

  // ## The preview is a dark fixed overlay: printing the page as-is drags the
  // ## backdrop and every app surface onto the paper. Clone ONLY the paper
  // ## sheet into a print-only root and hide the app while the dialog is up.
  // ## Two frames let React flush state (e.g. the REPRINT badge) first.
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      const source = document.querySelector(
        ".print-preview-wrap, .statement-preview-wrap",
      );
      // ## Replace any clone a previous print may have left behind.
      document.getElementById("print-root")?.remove();
      const root = document.createElement("div");
      root.id = "print-root";
      if (source) {
        const clone = source.cloneNode(true);
        clone
          .querySelectorAll(".print-preview-actions")
          .forEach((node) => node.remove());
        root.appendChild(clone);
      }
      document.body.appendChild(root);

      const cleanup = () => {
        root.remove();
        document.title = previousTitle;
        window.removeEventListener("afterprint", cleanup);
      };
      window.addEventListener("afterprint", cleanup, { once: true });

      try {
        window.print();
      } catch (error) {
        cleanup();
        throw error;
      }
    });
  });
}

function documentDate(value) {
  if (!value) return "-";
  const date = new Date(`${String(value).slice(0, 10)}T00:00:00`);
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}

function documentTime(value) {
  if (!value) return "-";
  return new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(new Date(value));
}

function paperPhone(value) {
  const digits = String(value || "").replace(/\D/g, "");
  const match = digits.match(/^254(\d{3})(\d{3})(\d{3})$/);
  return match ? `254 ${match[1]} ${match[2]} ${match[3]}` : value || "-";
}

function serialPrefix(cooler) {
  return cooler?.account_prefix || "MZ";
}

function PrintActions({ onPrint, onClose, copy, onCopyChange }) {
  return (
    <div className="print-preview-actions">
      {onCopyChange && (
        <label>
          Copy
          <select value={copy} onChange={(event) => onCopyChange(event.target.value)}>
            <option value="Member copy">Member copy</option>
            <option value="Office copy">Office copy</option>
          </select>
        </label>
      )}
      <button className="button button-primary" onClick={onPrint}>Print</button>
      {onClose && <button className="button button-outline" onClick={onClose}>Close preview</button>}
    </div>
  );
}

function ReceiptMasthead({ cooler, title }) {
  return (
    <header className="receipt-masthead">
      <span>{cooler?.society_name || cooler?.name || "Dairy collection centre"}</span>
      <strong>{cooler?.name || "Collection centre"}</strong>
      <span>{title}</span>
      <small>{[cooler?.county && `${cooler.county} County`, cooler?.till_or_paybill && `Till ${cooler.till_or_paybill}`].filter(Boolean).join(" · ")}</small>
    </header>
  );
}

function CanSlip({ record, cooler, copy, reprint }) {
  const serial = `${serialPrefix(cooler)}-IN-${String(record.collection_date).replaceAll("-", "")}-${String(record.id).padStart(4, "0")}`;
  const rejected = Number(record.rejected_litres || 0);

  return (
    <article className="paper-document paper-slip">
      {reprint && <div className="paper-reprint">REPRINT</div>}
      <ReceiptMasthead cooler={cooler} title="Milk collection slip" />
      <div className="paper-meta">
        <span>Slip<br /><b className="receipt-code">{serial}</b></span>
        <span>{documentDate(record.collection_date)}<br /><b>{record.session}</b></span>
      </div>
      <div className="paper-member">
        <strong>{record.farmer_name}</strong>
        <span>{record.member_number}</span>
      </div>
      <table className="paper-figures">
        <tbody>
          <tr><th>Accepted</th><td>{formatLitres(record.accepted_litres)}</td></tr>
          <tr><th>Rejected</th><td>{formatLitres(record.rejected_litres)}</td></tr>
          {rejected > 0 && <tr><th>Reason</th><td>{record.rejection_reason || "-"}</td></tr>}
        </tbody>
      </table>
      <p className="paper-quality">{rejected > 0 ? "Quality check failed" : "Quality check passed"}</p>
      <p className="paper-notice">Rejected litres are not paid. This slip is not a payout and not a tax invoice.</p>
      <div className="paper-signoff"><span>Received by <i />{record.recorded_by || " "}</span><b>{documentTime(record.created_at)}</b></div>
      <footer className="paper-copy-label">{copy}</footer>
    </article>
  );
}

function CreditNote({ record, cooler, shopBalance, reprint }) {
  const serial = `${serialPrefix(cooler)}-SC-${String(record.transaction_date).replaceAll("-", "")}-${String(record.id).padStart(4, "0")}`;

  return (
    <article className="paper-document paper-slip">
      {reprint && <div className="paper-reprint">REPRINT</div>}
      <ReceiptMasthead cooler={cooler} title="Agrovet credit note" />
      <div className="paper-meta">
        <span>Note<br /><b className="receipt-code">{serial}</b></span>
        <span>{documentDate(record.transaction_date)}</span>
      </div>
      <div className="paper-member">
        <strong>{record.farmer_name}</strong>
        <span>{record.member_number}</span>
      </div>
      <table className="paper-line-items">
        <thead><tr><th>Item</th><th>Qty</th><th>Unit price</th><th>Amount</th></tr></thead>
        <tbody>
          <tr>
            <td>{record.item_name}</td>
            <td>{record.quantity}</td>
            <td>{formatKES(record.unit_price_kes, 2)}</td>
            <td>{formatKES(record.total_amount_kes)}</td>
          </tr>
        </tbody>
      </table>
      <div className="paper-total"><span>Charged to the shop book</span><strong>{formatKES(record.total_amount_kes)}</strong></div>
      {shopBalance != null && <div className="paper-balance"><span>Shop balance</span><strong>{formatKES(shopBalance)}</strong></div>}
      <p className="paper-notice">This will be deducted from a later milk payout unless it is paid to the cooler till first. Not a cash receipt.</p>
      <div className="paper-signature">Member signature <i /></div>
      <div className="paper-issuer">Issued by {record.recorded_by || " "}</div>
      <footer className="paper-copy-label">Member copy</footer>
    </article>
  );
}

function TillAcknowledgement({ record, cooler, reprint }) {
  return (
    <article className="paper-document paper-slip">
      {reprint && <div className="paper-reprint">REPRINT</div>}
      <ReceiptMasthead cooler={cooler} title="Till acknowledgement" />
      <h2 className="paper-receipt-title">Shop payment received</h2>
      <div className="paper-total"><span>Amount</span><strong>{formatKES(record.amount_kes)}</strong></div>
      <dl className="paper-details">
        <dt>Phone</dt><dd>{paperPhone(record.phone_number)}</dd>
        <dt>Account reference</dt><dd>{record.member_number || record.account_reference}</dd>
        <dt>M-Pesa receipt</dt><dd className="receipt-code">{record.mpesa_receipt_number || "-"}</dd>
        <dt>Result</dt><dd>Accepted</dd>
        <dt>Time</dt><dd>{new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" }).format(new Date(record.updated_at || record.created_at))}</dd>
      </dl>
      <p className="paper-notice">Confirmation follows the Safaricom message on the handset. This paper only records it.</p>
    </article>
  );
}

export function ReceiptPreview({ kind, record, cooler, shopBalance, onClose, reprint = false }) {
  const [copy, setCopy] = useState("Member copy");
  const [hasPrinted, setHasPrinted] = useState(false);
  if (!record) return null;

  function print() {
    setHasPrinted(true);
    const kindName = {
      slip: "Milk-Intake",
      credit: "Agrovet-Credit",
      payment: "M-Pesa-Payment",
    }[kind] || "Receipt";
    const recordId =
      record.id ?? record.mpesa_receipt_number ?? record.checkout_request_id;
    printDocument(
      `${cooler?.account_prefix || "MZ"}_${kindName}_${recordId || "record"}`,
    );
  }
  const isReprint = reprint || hasPrinted;

  return (
    <section className="print-preview-wrap" aria-label="Print preview">
      <PrintActions onPrint={print} onClose={onClose} copy={copy} onCopyChange={kind === "slip" ? setCopy : undefined} />
      {kind === "slip" && <CanSlip record={record} cooler={cooler} copy={copy} reprint={isReprint} />}
      {kind === "credit" && <CreditNote record={record} cooler={cooler} shopBalance={shopBalance} reprint={isReprint} />}
      {kind === "payment" && <TillAcknowledgement record={record} cooler={cooler} reprint={isReprint} />}
    </section>
  );
}

function groupedIntakes(intakes = []) {
  const byDay = new Map();
  for (const intake of intakes) {
    const row = byDay.get(intake.collection_date) || {
      date: intake.collection_date,
      morning: null,
      evening: null,
      rejected: 0,
    };
    row[intake.session.toLowerCase()] = Number(intake.accepted_litres);
    row.rejected += Number(intake.rejected_litres);
    byDay.set(intake.collection_date, row);
  }
  return [...byDay.values()].sort((a, b) => a.date.localeCompare(b.date));
}

export function StatementPaperPreview({
  statement,
  cooler,
  preparedBy,
  onClose,
  receipt,
  onReceiptChange,
  onCloseStatement,
  closing = false,
}) {
  const [hasPrinted, setHasPrinted] = useState(false);
  if (!statement) return null;
  const days = groupedIntakes(statement.intakes);
  const credits = statement.credits || [];
  const serial = `${serialPrefix(cooler)}-ST-${statement.year}-${String(statement.month).padStart(2, "0")}-${statement.member_number.replace(/\D/g, "")}`;
  const carriedBalance = statement.shop_balance_after_kes;
  const statusText = statement.payout_status === "PAID"
    ? `Paid from till ${cooler?.till_or_paybill || "-"}. Receipt ${statement.coop_mpesa_payout_receipt || "-"}.`
    : statement.payout_status === "DEBT_CARRYOVER"
      ? "No cash payout. The remaining shop balance carries forward."
      : "Not yet paid. The cooler pays from its own till. Write the M-Pesa receipt on the office copy when it is sent.";

  return (
    <section className="statement-preview-wrap" aria-label="Statement print preview">
      <div className="print-preview-actions">
        <button className="button button-primary" onClick={() => { setHasPrinted(true); printDocument(`${serial}_${statement.id ?? statement.member_number}`); }}>Print</button>
        {statement.payout_status === "PENDING" && Number(statement.net_payout_kes) > 0 && (
          <>
            <label>
              Till receipt
              <input value={receipt || ""} onChange={(event) => onReceiptChange?.(event.target.value)} />
            </label>
            <button className="button button-outline" onClick={onCloseStatement} disabled={closing || !receipt?.trim()}>
              {closing ? "Closing…" : "Close"}
            </button>
          </>
        )}
        {onClose && <button className="button button-outline" onClick={onClose}>Back</button>}
      </div>
      <article className="paper-document paper-statement">
        {hasPrinted && <div className="paper-reprint">REPRINT</div>}
        <header className="statement-masthead">
          <div>
            <span className="statement-society">{cooler?.society_name || cooler?.name || "Dairy collection centre"}</span>
            <h2>{cooler?.name || "Collection centre"}</h2>
            <p>{[cooler?.county && `${cooler.county} County`, cooler?.till_or_paybill && `Till ${cooler.till_or_paybill}`].filter(Boolean).join(" · ")}</p>
          </div>
          <div className="statement-id">
            <strong>Statement</strong>
            <span>{statement.month_name}</span>
            <code>{serial}</code>
          </div>
        </header>
        <section className="statement-member">
          <strong>{statement.farmer_name}</strong>
          <span>{statement.member_number}</span>
          <span>{paperPhone(statement.phone_number)}</span>
        </section>
        <table className="paper-table">
          <thead><tr><th>Day</th><th>Morning</th><th>Evening</th><th>Rejected</th></tr></thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.date}>
                <td>{documentDate(day.date)}</td>
                <td className="paper-number">{day.morning == null ? "-" : formatLitres(day.morning)}</td>
                <td className="paper-number">{day.evening == null ? "-" : formatLitres(day.evening)}</td>
                <td className="paper-number">{formatLitres(day.rejected)}</td>
              </tr>
            ))}
            {!days.length && <tr><td colSpan="4">No collection records for this month.</td></tr>}
          </tbody>
          <tfoot><tr><th>Total litres</th><td colSpan="2" className="paper-number">{formatLitres(statement.total_accepted_litres)} accepted</td><td className="paper-number">{formatLitres(days.reduce((sum, day) => sum + day.rejected, 0))}</td></tr></tfoot>
        </table>
        {credits.length > 0 && (
          <table className="paper-table paper-credit-table">
            <thead><tr><th>Date</th><th>Item</th><th>Qty</th><th>Amount</th></tr></thead>
            <tbody>{credits.map((credit) => <tr key={credit.id}><td>{documentDate(credit.transaction_date)}</td><td>{credit.item_name}</td><td className="paper-number">{credit.quantity}</td><td className="paper-number">{formatKES(credit.total_amount_kes)}</td></tr>)}</tbody>
            <tfoot><tr><th colSpan="3">Shop issues this month</th><td className="paper-number">{formatKES(credits.reduce((sum, credit) => sum + Number(credit.total_amount_kes), 0))}</td></tr></tfoot>
          </table>
        )}
        <p className="statement-rate">
          Rate {formatKES(statement.applied_rate_kes, 2)} per litre
        </p>
        <section className="statement-reconciliation">
          <dl>
            <dt>Accepted litres</dt><dd>{formatLitres(statement.total_accepted_litres)}</dd>
            <dt>Gross milk</dt><dd>{formatKES(statement.gross_earnings_kes)}</dd>
            {Number(statement.carried_forward_kes) !== 0 && (
              <>
                <dt>Brought forward from earlier months</dt>
                <dd>{formatKES(statement.carried_forward_kes)}</dd>
              </>
            )}
            <dt>Shop balance deducted</dt><dd>{formatKES(statement.store_credit_deducted_kes)}</dd>
            <dt className="statement-net-label">Net payout</dt><dd className="statement-net">{formatKES(statement.net_payout_kes)}</dd>
          </dl>
          <p>Still on the shop book after this milk <strong>{formatKES(carriedBalance ?? 0)}</strong></p>
        </section>
        <p className="statement-status-copy">{statusText}</p>
        <div className="statement-signatures">
          <span><i />Prepared by{preparedBy && statement.payout_status !== "PENDING" ? <small>{preparedBy}</small> : null}</span>
          <span><i />Checked by</span>
          <span><i />Member</span>
        </div>
        <footer className="statement-footer">
          <span>Prepared for {statement.member_number}. Cash moves on the cooler’s own till. This statement is the reconciliation, not an instruction to Safaricom.</span>
          <span>MaziwaLog · 1 of 1</span>
        </footer>
      </article>
    </section>
  );
}
