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
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import { canManage, isFarmer, isSuperUser } from "../auth/roles";
import { useActiveCooler } from "../hooks/useActiveCooler";
import BrandLockup from "./BrandLockup";

const routeLabels = {
  "/app":             "Dashboard",
  "/app/intake":      "Milk Intake",
  "/app/farmers":     "Members",
  "/app/credits":     "Agrovet",
  "/app/payments":    "M-Pesa",
  "/app/statements":  "Statements",
  "/app/settings":    "Settings",
  "/app/admin":       "Cooler Admins",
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

  const { workspaces, cooler: activeWorkspace } = useActiveCooler();
  const canSwitchWorkspace = user.is_staff || workspaces.length > 1;

  // ## Six <nav> landmarks share one label pattern; each needs its own
  // ## accessible name so a screen reader can tell "Operations" from
  // ## "Payments" when jumping between landmarks.
  const navLabels = {
    account: "My Account navigation",
    operations: "Operations navigation",
    finance: "Finance navigation",
    payments: "Payments navigation",
    settings: "Settings navigation",
    administration: "Administration navigation",
  };

  // ## Move focus to the panel after a route change, otherwise it stays on
  // ## the link that just unmounted and the next Tab starts from the top of
  // ## the document. The first render is skipped so a cold load still starts
  // ## at the top of the page.
  const mainRef = useRef(null);
  const firstRenderRef = useRef(true);
  useEffect(() => {
    if (firstRenderRef.current) {
      firstRenderRef.current = false;
      return;
    }
    mainRef.current?.focus({ preventScroll: true });
  }, [location.pathname]);

  const showFarmerNav    = isFarmer(user);
  const showManagerItems = canManage(user);
  const showAdminItems   = isSuperUser(user);

  const opsItems = [
    ...(showManagerItems ? [{ to: "/app",          label: "Dashboard",   Icon: LayoutGrid,     end: true }] : []),
    { to: "/app/intake",   label: "Milk Intake", Icon: ClipboardList },
    { to: "/app/farmers",  label: "Members",     Icon: Users },
    { to: "/app/credits",  label: "Agrovet",     Icon: ShoppingCart },
  ];
  const financeItems = showManagerItems ? [
    { to: "/app/statements", label: "Statements", Icon: Sprout },
  ] : [];
  const paymentItems = [
    { to: "/app/payments", label: "M-Pesa", Icon: Phone },
  ];
  const settingsItems = showManagerItems ? [
    { to: "/app/settings", label: "Settings", Icon: Gauge },
  ] : [];
  const farmerItems = showFarmerNav ? [
    { to: "/app/farmer", label: "My Milk", Icon: Sprout },
  ] : [];
  const adminItems = showAdminItems ? [
    { to: "/app/admin", label: "Cooler admins", Icon: ShieldCheck },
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
      // ## Leave the workspace route before the user is cleared: clearing it
      // ## while /app is still mounted races ProtectedRoute's redirect to
      // ## /login against the navigate below, and sign-out could land on the
      // ## login screen instead of the landing page.
      navigate("/", { replace: true });
      await signOut();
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

      {/* ## Sidebar */}
      <aside
        id="workspace-sidebar"
        className={`sidebar${mobileOpen ? " sidebar-open" : ""}`}
        aria-label="Primary navigation"
      >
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

        {showFarmerNav ? (
          <>
            <div className="sidebar-label">My Account</div>
            <nav className="sidebar-nav" aria-label={navLabels.account}>
              {farmerItems.map((item) => (
                <SideNavItem key={item.to} {...item} onClick={close} />
              ))}
            </nav>
          </>
        ) : (
          <>
            <div className="sidebar-label">Operations</div>
            <nav className="sidebar-nav" aria-label={navLabels.operations}>
              {opsItems.map((item) => (
                <SideNavItem key={item.to} {...item} onClick={close} />
              ))}
            </nav>

            {financeItems.length > 0 && (
              <>
                <div className="sidebar-label">Finance</div>
                <nav className="sidebar-nav" aria-label={navLabels.finance}>
                  {financeItems.map((item) => (
                    <SideNavItem key={item.to} {...item} onClick={close} />
                  ))}
                </nav>
              </>
            )}

            <div className="sidebar-label">Payments</div>
            <nav className="sidebar-nav" aria-label={navLabels.payments}>
              {paymentItems.map((item) => (
                <SideNavItem key={item.to} {...item} onClick={close} />
              ))}
            </nav>

            {settingsItems.length > 0 && (
              <>
                <div className="sidebar-label">Settings</div>
                <nav className="sidebar-nav" aria-label={navLabels.settings}>
                  {settingsItems.map((item) => (
                    <SideNavItem key={item.to} {...item} onClick={close} />
                  ))}
                </nav>
              </>
            )}

            {adminItems.length > 0 && (
              <>
                <div className="sidebar-label">Administration</div>
                <nav className="sidebar-nav" aria-label={navLabels.administration}>
                  {adminItems.map((item) => (
                    <SideNavItem key={item.to} {...item} onClick={close} />
                  ))}
                </nav>
              </>
            )}
          </>
        )}

        {/* ## Bottom user row */}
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

      {/* ## Main workspace */}
      <div className="workspace-main">
        {/* ## Topbar */}
        <header className="topbar">
          <button
            className="icon-button mobile-menu"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            aria-expanded={mobileOpen}
            aria-controls="workspace-sidebar"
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
                <span className="workspace-chip-name">{workspaces[0].name}</span>
              </div>
            )}
          </div>
        </header>

        {workspaceError && (
          <div className="workspace-notice alert-error alert" role="alert">
            {workspaceError}
          </div>
        )}

        {/* ## tabIndex=-1 makes the panel focusable by script (see the
            route-change effect above) without adding it to the tab order. */}
        <main
          ref={mainRef}
          tabIndex={-1}
          className="workspace-content"
          key={user.active_cooler_id || "no-cooler"}
        >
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
