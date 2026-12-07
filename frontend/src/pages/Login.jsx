import { ArrowRight, Milk } from "lucide-react";
import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import BrandLockup from "../components/BrandLockup";
import { BACKEND_URL } from "../services/api";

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

export default function Login() {
  const { user, signIn, authError } = useAuth();
  const navigate   = useNavigate();
  const location   = useLocation();
  const [email,       setEmail]       = useState("");
  const [password,    setPassword]    = useState("");
  const [error,       setError]       = useState("");
  const [submitting,  setSubmitting]  = useState(false);

  if (user) return <Navigate to="/app" replace />;

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await signIn(email.trim(), password);
      navigate("/app", { replace: true });
    } catch (err) {
      setError(err.message || "We couldn't sign you in. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  const formError = location.state?.notice || error || authError;

  return (
    <main className="auth-solo">
      {/* Brand above the card */}
      <div className="auth-solo-brand">
        <Link to="/" aria-label="MaziwaLog home">
          <BrandLockup />
        </Link>
        <h1 className="auth-solo-title">Welcome back</h1>
        <p className="auth-solo-sub">Sign in to your dairy cooler workspace</p>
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
        {formError && (
          <div className="alert alert-error" role="alert" style={{ marginBottom: 4 }}>
            {formError}
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} className="form-stack" style={{ padding: 0 }}>
          <label className="field-label" htmlFor="email">Email address</label>
          <input
            id="email" type="email" autoComplete="email"
            value={email} onChange={(e) => setEmail(e.target.value)}
            required placeholder="you@example.com"
          />

          <div className="field-label-row">
            <label className="field-label" htmlFor="password">Password</label>
            <Link to="/password-reset">Forgot password?</Link>
          </div>
          <input
            id="password" type="password" autoComplete="current-password"
            value={password} onChange={(e) => setPassword(e.target.value)}
            required placeholder="••••••••"
          />

          <button
            className="button button-primary button-wide auth-submit"
            type="submit"
            disabled={submitting}
          >
            {submitting ? "Signing in…" : <><span>Sign in</span><ArrowRight size={16} /></>}
          </button>
        </form>
      </div>

      {/* Footer link */}
      <p className="auth-solo-footer">
        No account? <Link to="/signup">Create one</Link>
      </p>
    </main>
  );
}
