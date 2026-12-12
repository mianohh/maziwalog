import { ArrowRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import BrandLockup from "../components/BrandLockup";
import GoogleAuthButton from "../components/GoogleAuthButton";
import { getRegistrationOptions } from "../services/api";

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
      <div className="auth-solo-brand">
        <Link to="/" aria-label="MaziwaLog home">
          <BrandLockup />
        </Link>
        <h1 className="auth-solo-title">Create your account</h1>
        <p className="auth-solo-sub">Join a cooler workspace as manager, clerk, or farmer</p>
      </div>

      <div className="auth-solo-card">
        <GoogleAuthButton />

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

      <p className="auth-solo-footer">
        Already registered? <Link to="/login">Sign in</Link>
      </p>
    </main>
  );
}
