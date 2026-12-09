import {
  ArrowRight,
  CheckCircle2,
  CreditCard,
  FileText,
  Lock,
  Phone,
  Shield,
  Sun,
  Users,
} from "lucide-react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import BrandLockup from "../components/BrandLockup";

const CURRENT_YEAR = new Date().getFullYear();

const FEATURES = [
  {
    Icon: FileText,
    title: "Fast milk intake",
    body: "Morning and evening weigh-ins with accepted/rejected litres and mandatory quality reasons. A signed slip prints on the spot.",
  },
  {
    Icon: CreditCard,
    title: "Agrovet store credit",
    body: "Supplies charged on credit and deducted automatically at month-end payout. A signed credit note per transaction.",
  },
  {
    Icon: Phone,
    title: "Daraja M-Pesa",
    body: "STK Push repayment, real-time status polling, and idempotent receipt capture — via the co-op's own Till/Paybill.",
  },
  {
    Icon: FileText,
    title: "Month-end statements",
    body: "Litres × rate minus credit equals a printable, auditable net payout statement that members can trust and sign.",
  },
];

const STEPS = [
  {
    n: "01",
    title: "Record the delivery",
    body: "Pick the farmer, choose AM or PM session, enter accepted and rejected litres. Rejections require a reason code.",
  },
  {
    n: "02",
    title: "Track credit and earnings",
    body: "Store credit charges and M-Pesa repayments post to the same ledger so balances stay current all month.",
  },
  {
    n: "03",
    title: "Reconcile and pay",
    body: "Generate month-end statements, settle via the co-op's own Till/Paybill, attach the receipt, print and sign.",
  },
];

const TRUST_ITEMS = [
  {
    Icon: Lock,
    title: "Tenant isolation",
    body: "One cooler workspace can never see another's ledger.",
  },
  {
    Icon: Shield,
    title: "Non-custodial payments",
    body: "Funds settle via the co-op's own Till/Paybill — MaziwaLog never holds money.",
  },
  {
    Icon: Sun,
    title: "Daylight legible",
    body: "High-contrast tables and explicit units designed for bright collection-yard light.",
  },
  {
    Icon: Users,
    title: "Role-based access",
    body: "Manager, Clerk, and Farmer views separated cleanly — each person sees exactly what they need.",
  },
];

const CHECKLIST = [
  "One cooler workspace can never see another's data.",
  "Non-custodial — funds flow via the co-op's own Till/Paybill.",
  "High-contrast tables legible under bright collection-yard light.",
  "Numpad-friendly intake and large touch targets for field clerks.",
];

export default function Landing() {
  const { user, loading } = useAuth();
  const [searchParams] = useSearchParams();
  const handoff = searchParams.get("handoff");

  // ## The OAuth callback lands here because /setup has no static file; the
  // ## SPA completes the route itself once the session has been exchanged.
  if (handoff) {
    if (loading) return null;
    return <Navigate to={user ? "/setup" : "/login"} replace />;
  }

  return (
    <div className="lp-root">

      {/* ## NAVBAR */}
      <nav className="lp-nav" aria-label="Site navigation">
        <div className="lp-nav-inner">
          <Link to="/" aria-label="MaziwaLog home">
            <BrandLockup />
          </Link>
          <div className="lp-nav-links">
            <a className="lp-nav-link" href="#features">Features</a>
            <a className="lp-nav-link" href="#how-it-works">How it works</a>
            <a className="lp-nav-link" href="#security">Security</a>
          </div>
          <div className="lp-nav-ctas">
            {user ? (
              <Link className="button button-primary" to="/app">
                Open desk <ArrowRight size={15} />
              </Link>
            ) : (
              <>
                <Link className="button button-outline" to="/login">Sign in</Link>
                <Link className="button button-primary" to="/signup">Get started</Link>
              </>
            )}
          </div>
        </div>
      </nav>

      {/* ## HERO — full-width photo, centered copy */}
      <header className="lp-hero">
        <div className="lp-hero-inner">
          <div className="lp-eyebrow-pill">Kenyan Dairy Cooperatives</div>
          <h1 className="lp-hero-h1">
            Every litre tracked.<br />Every shilling accounted for.
          </h1>
          <p className="lp-hero-lead">
            MaziwaLog replaces paper ledgers with a single accountable record for
            milk intake, agrovet store credit, and M-Pesa reconciliation — built
            for Kenyan dairy coolers.
          </p>
          <div className="lp-hero-actions">
            {user ? (
              <Link className="button button-primary button-large" to="/app">
                Open dashboard <ArrowRight size={16} />
              </Link>
            ) : (
              <>
                <Link className="button button-primary button-large" to="/signup">
                  Get started free
                </Link>
                <Link className="button lp-btn-light button-large" to="/login">
                  Sign in
                </Link>
              </>
            )}
          </div>
          <div className="lp-trust-strip">
            <span><Shield size={14} /> Strict tenant isolation</span>
            <span><Phone size={14} /> Daraja M-Pesa</span>
            <span><FileText size={14} /> PDF statements</span>
            <span><Lock size={14} /> Role-based access</span>
          </div>
        </div>
      </header>

      {/* ## FEATURES */}
      <section className="lp-section" id="features">
        <div className="lp-container">
          <div className="lp-section-head">
            <div className="lp-section-label">What's included</div>
            <h2 className="lp-section-h2">One ledger for the whole cooler</h2>
            <p className="lp-section-sub">
              Built for intake clerks, cooperative managers, and registered farmers.
            </p>
          </div>
          <div className="lp-features-grid">
            {FEATURES.map(({ Icon, title, body }) => (
              <div className="lp-card" key={title}>
                <div className="lp-card-icon">
                  <Icon size={22} strokeWidth={1.7} />
                </div>
                <h3 className="lp-card-title">{title}</h3>
                <p className="lp-card-body">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ## ABOUT PHOTO + CHECKLIST */}
      <section className="lp-section lp-section-alt">
        <div className="lp-container">
          <div className="lp-about-row">
            <div className="lp-about-photo-wrap">
              <img
                src="/landing/milk-cooling-tank.jpg"
                alt="A milk cooling tank at a Kenyan dairy collection centre."
                className="lp-about-photo"
                loading="lazy"
              />
            </div>
            <div className="lp-about-copy">
              <div className="lp-section-label">Designed for the field</div>
              <h2 className="lp-section-h2">
                Replacing handwritten passbooks with transparent governance.
              </h2>
              <p className="lp-about-para">
                MaziwaLog disciplines the administration of Kenyan dairy cooler
                banking, giving the Chairperson, Treasurer, Secretary, and every
                registered farmer a shared, tamper-resistant financial record —
                accessible from any device.
              </p>
              <ul className="lp-checklist">
                {CHECKLIST.map((item) => (
                  <li key={item}>
                    <CheckCircle2 size={16} strokeWidth={2} />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* ## HOW IT WORKS */}
      <section className="lp-section" id="how-it-works">
        <div className="lp-container">
          <div className="lp-section-head">
            <div className="lp-section-label">Process</div>
            <h2 className="lp-section-h2">From the dock to the payout</h2>
            <p className="lp-section-sub">Three clear steps, same numbers end to end.</p>
          </div>
          <div className="lp-steps-grid">
            {STEPS.map(({ n, title, body }) => (
              <div className="lp-card" key={n}>
                <div className="lp-step-num">{n}</div>
                <h3 className="lp-card-title">{title}</h3>
                <p className="lp-card-body">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ## TRUST BAND (dark pine) */}
      <section className="lp-dark-band" id="security">
        <div className="lp-container">
          <div className="lp-dark-row">
            <div className="lp-dark-copy">
              <h2 className="lp-dark-h2">
                Built for field conditions<br />and real money.
              </h2>
              <p className="lp-dark-sub">
                Fast entry, legible totals, and every shilling traceable to a
                farmer and a Daraja receipt.
              </p>
              {!user && (
                <Link className="button button-primary lp-dark-cta" to="/signup">
                  Start for free
                </Link>
              )}
            </div>
            <div className="lp-trust-items">
              {TRUST_ITEMS.map(({ Icon, title, body }) => (
                <div className="lp-trust-item" key={title}>
                  <Icon size={22} strokeWidth={1.7} className="lp-trust-icon" />
                  <div>
                    <strong>{title}</strong>
                    <small>{body}</small>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ## CLOSING CTA (dark pine) */}
      <section className="lp-cta-band">
        <div className="lp-container lp-cta-inner">
          <h2 className="lp-dark-h2">Ready to retire the paper slip?</h2>
          <p className="lp-cta-sub">
            Open your cooler workspace and start recording deliveries today.
          </p>
          {user ? (
            <Link className="button button-primary button-large" to="/app">
              Open dashboard <ArrowRight size={16} />
            </Link>
          ) : (
            <div className="lp-cta-actions">
              <Link className="button button-primary button-large" to="/signup">
                Create account
              </Link>
              <Link className="button lp-btn-light button-large" to="/login">
                Sign in
              </Link>
            </div>
          )}
        </div>
      </section>

      {/* ## FOOTER */}
      <footer className="lp-footer">
        <div className="lp-container">
          <div className="lp-footer-row">
            <div className="lp-footer-brand">
              <BrandLockup />
              <p className="lp-footer-tagline">
                Multi-tenant dairy cooler ledger for Kenyan cooperatives.<br />
                Non-custodial M-Pesa settlement.
              </p>
            </div>
            <div className="lp-footer-col">
              <span className="lp-footer-col-title">Platform</span>
              <a href="#features">Features</a>
              <a href="#how-it-works">How it works</a>
              <a href="#security">Security</a>
            </div>
            <div className="lp-footer-col">
              <span className="lp-footer-col-title">Account</span>
              <Link to="/login">Sign in</Link>
              <Link to="/signup">Create account</Link>
              <Link to="/password-reset">Reset password</Link>
            </div>
          </div>
          <div className="lp-footer-bottom">
            <span>© {CURRENT_YEAR} MaziwaLog</span>
            <span>Payouts via the co-op's own M-Pesa Till/Paybill</span>
          </div>
        </div>
      </footer>

    </div>
  );
}
