import { ArrowRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import BrandLockup from "../components/BrandLockup";
import { BACKEND_URL, getRegistrationOptions } from "../services/api";

const googleAuthEnabled = import.meta.env.VITE_GOOGLE_AUTH_ENABLED !== "false";

/* Exact Google logo SVG from the Django project */
function GoogleLogo() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
    </svg>
  );
}

const initialForm = {
  full_name: "", email: "", account_type: "FARMER",
  cooler_id: "", phone_number: "", password: "", password_confirmation: "",
};

export default function Signup() {
  const { user, signUp }  = useAuth();
  const navigate          = useNavigate();
  const [coolers,         setCoolers]         = useState([]);
  const [form,            setForm]            = useState(initialForm);
  const [loadingCoolers,  setLoadingCoolers]  = useState(true);
  const [submitting,      setSubmitting]      = useState(false);
  const [error,           setError]           = useState("");

  useEffect(() => {
    getRegistrationOptions()
      .then((opts) => {
        const list = opts?.coolers || [];
        setCoolers(list);
        setForm((f) => ({ ...f, cooler_id: f.cooler_id || String(list[0]?.id || "") }));
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoadingCoolers(false));
  }, []);

  if (user) return <Navigate to="/app" replace />;

  const update = (e) => setForm((f) => ({ ...f, [e.target.name]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await signUp(form);
      navigate("/app", { replace: true });
    } catch (err) {
      setError(err.message || "We couldn't create your account.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-solo">
      {/* Brand above the card */}
      <div className="auth-solo-brand">
        <Link to="/" aria-label="MaziwaLog home">
          <BrandLockup />
        </Link>
        <h1 className="auth-solo-title">Create your account</h1>
        <p className="auth-solo-sub">Join a cooler workspace as manager, clerk, or farmer</p>
      </div>

      {/* Card */}
      <div className="auth-solo-card">
        {/* Google */}
        {googleAuthEnabled && (
          <a
            className="auth-google-btn"
            href={`${BACKEND_URL}/accounts/google/login/?process=login`}
          >
            <GoogleLogo />
            Continue with Google
          </a>
        )}

        {/* Divider */}
        {googleAuthEnabled && (
          <div className="auth-divider"><span>or</span></div>
        )}

        {/* Error */}
        {error && (
          <div className="alert alert-error" role="alert" style={{ marginBottom: 4 }}>
            {error}
          </div>
        )}

        {!loadingCoolers && !coolers.length ? (
          <div className="alert alert-warning" role="status">
            No active cooler workspaces are available for registration yet.
          </div>
        ) : (
          <form onSubmit={submit} className="form-stack" style={{ padding: 0 }}>
            <label className="field-label" htmlFor="sg-name">Full name</label>
            <input
              id="sg-name" name="full_name" value={form.full_name} onChange={update}
              autoComplete="name" required maxLength={150} placeholder="Jane Kamau"
            />

            <label className="field-label" htmlFor="sg-email">Email address</label>
            <input
              id="sg-email" name="email" type="email" value={form.email} onChange={update}
              autoComplete="email" required placeholder="jane@example.com"
            />

            <label className="field-label" htmlFor="sg-cooler">Cooperative</label>
            <select
              id="sg-cooler" name="cooler_id" value={form.cooler_id}
              onChange={update} required disabled={loadingCoolers}
            >
              {coolers.map((c) => (
                <option key={c.id} value={c.id}>{c.name} · {c.county}</option>
              ))}
            </select>

            <label className="field-label" htmlFor="sg-phone">Phone number</label>
            <input
              id="sg-phone" name="phone_number" type="tel" autoComplete="tel"
              placeholder="0712 345 678" value={form.phone_number}
              onChange={update} required
            />

            <label className="field-label" htmlFor="sg-pass">Password</label>
            <input
              id="sg-pass" name="password" type="password"
              autoComplete="new-password" value={form.password}
              onChange={update} required placeholder="••••••••"
            />

            <label className="field-label" htmlFor="sg-pass2">Confirm password</label>
            <input
              id="sg-pass2" name="password_confirmation" type="password"
              autoComplete="new-password" value={form.password_confirmation}
              onChange={update} required placeholder="••••••••"
            />

            <button
              className="button button-primary button-wide auth-submit"
              type="submit"
              disabled={submitting || loadingCoolers || !coolers.length}
            >
              {submitting
                ? "Creating account…"
                : <><span>Create account</span><ArrowRight size={16} /></>}
            </button>
          </form>
        )}
      </div>

      {/* Footer link */}
      <p className="auth-solo-footer">
        Already registered? <Link to="/login">Sign in</Link>
      </p>
    </main>
  );
}
