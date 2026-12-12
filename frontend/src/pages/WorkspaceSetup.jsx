import { ArrowLeft, ArrowRight, KeyRound, Milk } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import BrandLockup from "../components/BrandLockup";
import { getRegistrationOptions } from "../services/api";

export default function WorkspaceSetup() {
  const { user, completeWorkspaceSetup } = useAuth();
  const navigate = useNavigate();
  const [coolers, setCoolers] = useState([]);
  const [coolerId, setCoolerId] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [loadingCoolers, setLoadingCoolers] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    void Promise.resolve()
      .then(getRegistrationOptions)
      .then((options) => {
        const list = options?.coolers || [];
        setCoolers(list);
        setCoolerId(String(list[0]?.id || ""));
      })
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoadingCoolers(false));
  }, []);

  if (user?.is_staff || user?.memberships?.length) return <Navigate to="/app" replace />;

  async function submit(event) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await completeWorkspaceSetup({ cooler_id: coolerId, phone_number: phoneNumber });
      navigate("/app", { replace: true });
    } catch (requestError) {
      setError(requestError.message || "We couldn’t complete your account setup.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-side">
        <Link className="auth-wordmark" to="/">
          <BrandLockup />
        </Link>
        <div className="auth-quote">
          <div className="auth-illustration"><Milk size={32} strokeWidth={1.4} /></div>
          <p>“Good records build trust from the collection point to the final payout.”</p>
          <span>One clear ledger for your cooperative.</span>
        </div>
        <div className="auth-side-footer">Every litre tracked. Every shilling accounted for.</div>
      </div>
      <section className="auth-main">
        <Link className="back-link" to="/"><ArrowLeft size={16} /> Back to home</Link>
        <div className="auth-card">
          <div className="auth-kicker"><KeyRound size={15} /> Account setup</div>
          <h1>Choose your workspace</h1>
          <p className="auth-subtitle">Finish setting up your farmer workspace. A manager can approve clerk access when needed.</p>
          {error && <div className="alert alert-error" role="alert">{error}</div>}
          {!loadingCoolers && !coolers.length ? (
            <div className="alert alert-error" role="status">There are no active cooler workspaces available. Contact your cooperative manager.</div>
          ) : (
            <form onSubmit={submit} className="form-stack">
              <label className="field-label" htmlFor="setup-cooler">Cooperative</label>
              <select id="setup-cooler" value={coolerId} onChange={(event) => setCoolerId(event.target.value)} required disabled={loadingCoolers}>
                {coolers.map((cooler) => <option key={cooler.id} value={cooler.id}>{cooler.name} · {cooler.county}</option>)}
              </select>
              <label className="field-label" htmlFor="setup-phone">Phone number</label>
              <input
                id="setup-phone"
                type="tel"
                autoComplete="tel"
                placeholder="0712 345 678"
                value={phoneNumber}
                onChange={(event) => setPhoneNumber(event.target.value)}
                required
              />
              <button className="button button-primary auth-submit" type="submit" disabled={submitting || loadingCoolers || !coolers.length}>
                {submitting ? "Saving workspace…" : "Finish setup"}
                {!submitting && <ArrowRight size={17} />}
              </button>
            </form>
          )}
        </div>
        <div className="auth-footnote">Your cooperative data is private to your workspace.</div>
      </section>
    </main>
  );
}
