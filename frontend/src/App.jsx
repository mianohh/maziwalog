import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import { useAuth } from "./auth/useAuth";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import Signup from "./pages/Signup";
import PasswordReset from "./pages/PasswordReset";

// ## Only public entry pages ship in the first bundle.
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Farmers = lazy(() => import("./pages/Farmers"));
const Intake = lazy(() => import("./pages/Intake"));
const Credits = lazy(() => import("./pages/Credits"));
const Statements = lazy(() => import("./pages/Statements"));
const Settings = lazy(() => import("./pages/Settings"));
const CoolerAdmins = lazy(() => import("./pages/CoolerAdmins"));
const FarmerPortal = lazy(() => import("./pages/FarmerPortal"));
const Payments = lazy(() => import("./pages/Payments"));
const WorkspaceSetup = lazy(() => import("./pages/WorkspaceSetup"));

function LoadingScreen() {
  return (
    <main className="loading-screen">
      <img className="brand-can" src="/logo-mark.png" alt="" />
      <span className="spinner" />
      <p>Loading your workspace…</p>
    </main>
  );
}

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingScreen />;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

// ## A cooler super admin carries manager-level powers inside its own cooler,
// ## so every manager route accepts it alongside the manager role.
const MANAGER_ROLES = ["MANAGER", "COOLER_ADMIN"];
const STAFF_ROLES = ["MANAGER", "CLERK", "COOLER_ADMIN"];

function RoleRoute({ children, allowedRoles }) {
  const { user } = useAuth();
  if (user.is_staff || allowedRoles.includes(user.role)) return children;
  return <Navigate to={user.role === "FARMER" ? "/app/farmer" : "/app"} replace />;
}

// ## Cooler-admin grants are minted by a real superuser only. The API
// ## enforces the same rule; this just keeps the screen out of everyone else's
// ## way.
function SuperuserRoute({ children }) {
  const { user } = useAuth();
  if (user.is_superuser) return children;
  return <Navigate to="/app" replace />;
}

function DashboardHome() {
  const { user } = useAuth();
  if (user.role === "FARMER") return <FarmerPortal />;
  if (user.role === "CLERK") return <Navigate to="/app/intake" replace />;
  return <Dashboard />;
}

export default function App() {
  return (
    <Suspense fallback={<LoadingScreen />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="/password-reset" element={<PasswordReset />} />
        <Route path="/password-reset/confirm/:uid/:token" element={<PasswordReset />} />
        <Route
          path="/setup"
          element={
            <ProtectedRoute>
              <WorkspaceSetup />
            </ProtectedRoute>
          }
        />
        <Route
          path="/app"
          element={
            <ProtectedRoute>
              <AppLayout />
            </ProtectedRoute>
          }
        >
          <Route index element={<DashboardHome />} />
          <Route path="intake" element={<RoleRoute allowedRoles={STAFF_ROLES}><Intake /></RoleRoute>} />
          <Route path="farmers" element={<RoleRoute allowedRoles={STAFF_ROLES}><Farmers /></RoleRoute>} />
          <Route path="credits" element={<RoleRoute allowedRoles={STAFF_ROLES}><Credits /></RoleRoute>} />
          <Route path="payments" element={<RoleRoute allowedRoles={STAFF_ROLES}><Payments /></RoleRoute>} />
          <Route path="statements" element={<RoleRoute allowedRoles={MANAGER_ROLES}><Statements /></RoleRoute>} />
          <Route path="settings" element={<RoleRoute allowedRoles={MANAGER_ROLES}><Settings /></RoleRoute>} />
          <Route
            path="admin"
            element={<SuperuserRoute><CoolerAdmins /></SuperuserRoute>}
          />
          <Route path="farmer" element={<RoleRoute allowedRoles={["FARMER"]}><FarmerPortal /></RoleRoute>} />
        </Route>
        <Route path="/dashboard" element={<Navigate to="/app" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
