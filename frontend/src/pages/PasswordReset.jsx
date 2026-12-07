import { ArrowLeft, ArrowRight, KeyRound } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import BrandLockup from "../components/BrandLockup";
import { confirmPasswordReset, requestPasswordReset } from "../services/api";

export default function PasswordReset() {
  const { uid, token } = useParams();
  const navigate       = useNavigate();
  const isConfirmation = Boolean(uid && token);

  const [email,                 setEmail]                = useState("");
  const [password,              setPassword]             = useState("");
  const [passwordConfirmation,  setPasswordConfirmation] = useState("");
  const [submitting,            setSubmitting]           = useState(false);
  const [error,                 setError]                = useState("");
  const [notice,                setNotice]               = useState("");

  async function submit(event) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    setNotice("");
    try {
      if (isConfirmation) {
        const result = await confirmPasswordReset(uid, token, { password, password_confirmation: passwordConfirmation });
        setNotice(result.detail);
      } else {
        const result = await requestPasswordReset(email.trim());
        setNotice(result.detail);
      }
    } catch (requestError) {
      setError(requestError.message || "We couldn't complete that request.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-solo">
      {/* Brand */}
      <div className="auth-solo-brand">
        <Link to="/" aria-label="MaziwaLog home">
          <BrandLockup />
        </Link>
        <h1 className="auth-solo-title">
          {isConfirmation ? "Choose a new password" : "Reset your password"}
        </h1>
        <p className="auth-solo-sub">
          {isConfirmation
            ? "Use a strong password you haven't used before."
            : "Enter your account email and we'll send a secure reset link."}
        </p>
      </div>

      {/* Card */}
      <div className="auth-solo-card">
        {error  && <div className="alert alert-error"   role="alert"   style={{ marginBottom: 4 }}>{error}</div>}
        {notice && <div className="alert alert-success" role="status"  style={{ marginBottom: 4 }}>{notice}</div>}

        {notice && isConfirmation ? (
          <button
            className="button button-primary button-wide"
            onClick={() => navigate("/login", { replace: true })}
          >
            Continue to sign in <ArrowRight size={16} />
          </button>
        ) : !notice && (
          <form onSubmit={submit} className="form-stack" style={{ padding: 0 }}>
            {isConfirmation ? (
              <>
                <label className="field-label" htmlFor="new-password">New password</label>
                <input
                  id="new-password" type="password" autoComplete="new-password"
                  value={password} onChange={(e) => setPassword(e.target.value)} required
                />
                <label className="field-label" htmlFor="new-password-confirmation">Confirm new password</label>
                <input
                  id="new-password-confirmation" type="password" autoComplete="new-password"
                  value={passwordConfirmation}
                  onChange={(e) => setPasswordConfirmation(e.target.value)} required
                />
              </>
            ) : (
              <>
                <label className="field-label" htmlFor="reset-email">Email address</label>
                <input
                  id="reset-email" type="email" autoComplete="email"
                  value={email} onChange={(e) => setEmail(e.target.value)} required
                  placeholder="you@example.com"
                />
              </>
            )}
            <button
              className="button button-primary button-wide auth-submit"
              type="submit"
              disabled={submitting}
            >
              {submitting ? "Please wait…"
                : isConfirmation
                  ? <><span>Reset password</span><ArrowRight size={16} /></>
                  : <><span>Send reset link</span><ArrowRight size={16} /></>}
            </button>
          </form>
        )}
      </div>

      {/* Footer link */}
      <p className="auth-solo-footer">
        <Link to="/login"><ArrowLeft size={13} style={{ display:"inline", verticalAlign:"middle" }} /> Back to sign in</Link>
      </p>
    </main>
  );
}
