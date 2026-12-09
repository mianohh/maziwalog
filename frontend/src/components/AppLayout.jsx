import {
  Building2,
  ChevronDown,
  ClipboardList,
  Gauge,
  LayoutGrid,
  LogOut,
  Menu,
  Phone,
  ShieldCheck,
  ShoppingCart,
  Sprout,
  Users,
  X,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import { BACKEND_URL } from "../services/api";
import BrandLockup from "./BrandLockup";

// Django admin lives on the API origin, not the SPA origin, so it has to be
// a plain <a> rather than a react-router <Link>.
const ADMIN_URL = `${BACKEND_URL}/admin/`;

const routeLabels = {
  "/app":             "Dashboard",
  "/app/intake":      "Milk Intake",
  "/app/farmers":     "Members",
  "/app/credits":     "Agrovet",
  "/app/payments":    "M-Pesa",
  "/app/statements":  "Statements",
  "/app/settings":    "Settings",
  "/app/farmer":      "My Milk",
};

function SideNavItem({ to, end, label, Icon, onClick }) {
  return (
    <NavLink
      to={to}
      end={end}
      onClick={onClick}
      className={({ isActive }) => `sidebar-link${isActive ? " active" : ""}`}
    >
      {Icon && <Icon size={15} strokeWidth={1.9} className="nav-icon" />}
      <span>{label}</span>
    </NavLink>
  );
}

export default function AppLayout() {
  const { user, signOut, selectWorkspace } = useAuth();
  const [mobileOpen, setMobileOpen]             = useState(false);
  const [workspaceError, setWorkspaceError]     = useState("");
  const [workspaceChanging, setWorkspaceChanging] = useState(false);
  const location = useLocation();
  const navigate  = useNavigate();

  const workspaces    = user.coolers || user.memberships?.map((m) => m.cooler) || [];
  const activeWorkspace = workspaces.find((w) => String(w.id) === String(user.active_cooler_id));
  const canSwitchWorkspace = user.is_staff || workspaces.length > 1;

  const isFarmer = user.role === "FARMER";
  const isClerk  = user.role === "CLERK";
  const canManage = !isFarmer && !isClerk;

  const opsItems = [
    ...(canManage  ? [{ to: "/app",          label: "Dashboard",   Icon: LayoutGrid,     end: true }] : []),
    { to: "/app/intake",   label: "Milk Intake", Icon: ClipboardList },
    { to: "/app/farmers",  label: "Members",     Icon: Users },
    { to: "/app/credits",  label: "Agrovet",     Icon: ShoppingCart },
  ];
  const financeItems = canManage ? [
    { to: "/app/statements", label: "Statements", Icon: Sprout },
  ] : [];
  const paymentItems = [
    { to: "/app/payments", label: "M-Pesa", Icon: Phone },
  ];
  const settingsItems = canManage ? [
    { to: "/app/settings", label: "Settings", Icon: Gauge },
  ] : [];
  const farmerItems = isFarmer ? [
    { to: "/app/farmer", label: "My Milk", Icon: Sprout },
  ] : [];

  const close = () => setMobileOpen(false);

  async function handleWorkspaceChange(e) {
    setWorkspaceError("");
    setWorkspaceChanging(true);
    try { await selectWorkspace(e.target.value); }
    catch (err) { setWorkspaceError(err.message); }
    finally { setWorkspaceChanging(false); }
  }

  async function handleSignOut() {
    try {
      await signOut();
      navigate("/", { replace: true });
    } catch (err) {
      navigate("/login", {
        replace: true,
        state: { notice: `Signed out locally. Remote sign-out failed: ${err.message}` },
      });
    }
  }

  return (
    <div className="workspace-shell">
      {mobileOpen && (
        <button className="mobile-scrim" onClick={close} aria-label="Close navigation" />
      )}

      {/* ── Sidebar ── */}
      <aside className={`sidebar${mobileOpen ? " sidebar-open" : ""}`} aria-label="Primary navigation">
        <div className="sidebar-brand">
          <NavLink to="/" onClick={close} aria-label="MaziwaLog home">
            <BrandLockup
              cooler={activeWorkspace?.name}
              county={activeWorkspace?.county}
            />
          </NavLink>
          <button
            className="icon-button mobile-close"
            onClick={close}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        {isFarmer ? (
          <>
            <div className="sidebar-label">My Account</div>
            <nav className="sidebar-nav">
              {farmerItems.map((item) => (
                <SideNavItem key={item.to} {...item} onClick={close} />
              ))}
            </nav>
          </>
        ) : (
          <>
            <div className="sidebar-label">Operations</div>
            <nav className="sidebar-nav">
              {opsItems.map((item) => (
                <SideNavItem key={item.to} {...item} onClick={close} />
              ))}
            </nav>

            {financeItems.length > 0 && (
              <>
                <div className="sidebar-label">Finance</div>
                <nav className="sidebar-nav">
                  {financeItems.map((item) => (
                    <SideNavItem key={item.to} {...item} onClick={close} />
                  ))}
                </nav>
              </>
            )}

            <div className="sidebar-label">Payments</div>
            <nav className="sidebar-nav">
              {paymentItems.map((item) => (
                <SideNavItem key={item.to} {...item} onClick={close} />
              ))}
            </nav>

            {settingsItems.length > 0 && (
              <>
                <div className="sidebar-label">Settings</div>
                <nav className="sidebar-nav">
                  {settingsItems.map((item) => (
                    <SideNavItem key={item.to} {...item} onClick={close} />
                  ))}
                </nav>
              </>
            )}

            {user.is_staff && (
              <>
                <div className="sidebar-label">Administration</div>
                <nav className="sidebar-nav">
                  <a
                    className="sidebar-link"
                    href={ADMIN_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={close}
                  >
                    <ShieldCheck size={15} strokeWidth={1.9} className="nav-icon" />
                    <span>Django Admin</span>
                  </a>
                </nav>
              </>
            )}
          </>
        )}

        {/* ── Bottom user row ── */}
        <div className="sidebar-bottom">
          <div className="sidebar-user">
            <div className="sidebar-user-copy">
              <b>{user.full_name || user.email}</b>
              <span>{user.role === "STAFF" ? "Administrator" : user.role?.toLowerCase()}</span>
            </div>
            <button
              className="icon-button"
              onClick={handleSignOut}
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      {/* ── Main workspace ── */}
      <div className="workspace-main">
        {/* Topbar */}
        <header className="topbar">
          <button
            className="icon-button mobile-menu"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            aria-expanded={mobileOpen}
          >
            <Menu size={20} />
          </button>

          <div className="mobile-brand">
            <BrandLockup cooler={activeWorkspace?.name} county={activeWorkspace?.county} compact />
          </div>

          <div className="breadcrumb">
            <span>Workspace</span>
            <b>/</b>
            <strong>{routeLabels[location.pathname] || "MaziwaLog"}</strong>
          </div>

          <div className="topbar-right">
            {canSwitchWorkspace && workspaces.length > 0 && (
              <label className="workspace-select-wrap">
                <Building2 className="workspace-leading-icon" size={14} aria-hidden="true" />
                <span className="workspace-select-label">{user.is_staff ? "Admin" : "Co-op"}</span>
                <select
                  value={user.active_cooler_id || ""}
                  onChange={handleWorkspaceChange}
                  aria-label="Active cooler workspace"
                  disabled={workspaceChanging}
                >
                  <option value="" disabled>Select a workspace</option>
                  {workspaces.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}{w.county ? ` · ${w.county}` : ""}
                    </option>
                  ))}
                </select>
                <ChevronDown size={13} />
              </label>
            )}
            {!canSwitchWorkspace && workspaces.length === 1 && (
              <div className="workspace-chip">
                <span className="workspace-dot" />
                {workspaces[0].name}
              </div>
            )}
          </div>
        </header>

        {workspaceError && (
          <div className="workspace-notice alert-error alert" role="alert">
            {workspaceError}
          </div>
        )}

        <main className="workspace-content" key={user.active_cooler_id || "no-cooler"}>
          {!workspaces.length || !user.active_cooler_id ? (
            <section className="empty-workspace">
              <div className="empty-icon"><Users size={22} /></div>
              <span className="eyebrow">Workspace access</span>
              <h1>
                {workspaces.length
                  ? "Select a cooler workspace."
                  : user.is_staff
                  ? "No cooler workspaces yet."
                  : "You're not linked to a cooperative yet."}
              </h1>
              <p>
                {workspaces.length
                  ? "Choose an available cooperative from the workspace selector above."
                  : user.is_staff
                  ? "Create a cooler workspace in the Django admin to start managing cooperative work."
                  : "Ask your cooperative manager to add you, or complete your account setup."}
              </p>
              {!workspaces.length && user.is_staff && (
                <a
                  className="button button-primary"
                  href={ADMIN_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Open Django Admin
                </a>
              )}
              {!workspaces.length && !user.is_staff && (
                <Link className="button button-primary" to="/setup">
                  Complete account setup
                </Link>
              )}
            </section>
          ) : (
            <Outlet />
          )}
        </main>
      </div>
    </div>
  );
}
