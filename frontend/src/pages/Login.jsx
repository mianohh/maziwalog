import { ArrowRight } from "lucide-react";
import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import BrandLockup from "../components/BrandLockup";
import GoogleAuthButton from "../components/GoogleAuthButton";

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
      <div className="auth-solo-brand">
        <Link to="/" aria-label="MaziwaLog home">
          <BrandLockup />
        </Link>
        <h1 className="auth-solo-title">Welcome back</h1>
        <p className="auth-solo-sub">Sign in to your dairy cooler workspace</p>
      </div>

      <div className="auth-solo-card">
        <GoogleAuthButton />

        {formError && (
          <div className="alert alert-error" role="alert" style={{ marginBottom: 4 }}>
            {formError}
          </div>
        )}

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

      <p className="auth-solo-footer">
        No account? <Link to="/signup">Create one</Link>
      </p>
    </main>
  );
}
