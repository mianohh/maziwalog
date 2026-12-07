import { Navigate, Route, Routes } from "react-router-dom";
import "./FieldCircular.css";
import AppLayout from "./components/AppLayout";
import { useAuth } from "./auth/useAuth";
import Dashboard from "./pages/Dashboard";
import Farmers from "./pages/Farmers";
import Intake from "./pages/Intake";
import Credits from "./pages/Credits";
import Statements from "./pages/Statements";
import Settings from "./pages/Settings";
import FarmerPortal from "./pages/FarmerPortal";
import Payments from "./pages/Payments";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import Signup from "./pages/Signup";
import PasswordReset from "./pages/PasswordReset";
import WorkspaceSetup from "./pages/WorkspaceSetup";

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

function RoleRoute({ children, allowedRoles }) {
  const { user } = useAuth();
  if (user.is_staff || allowedRoles.includes(user.role)) return children;
  return <Navigate to={user.role === "FARMER" ? "/app/farmer" : "/app"} replace />;
}

function DashboardHome() {
  const { user } = useAuth();
  if (user.role === "FARMER") return <FarmerPortal />;
  if (user.role === "CLERK") return <Navigate to="/app/intake" replace />;
  return <Dashboard />;
}

export default function App() {
  return (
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
        <Route path="intake" element={<RoleRoute allowedRoles={["MANAGER", "CLERK"]}><Intake /></RoleRoute>} />
        <Route path="farmers" element={<RoleRoute allowedRoles={["MANAGER", "CLERK"]}><Farmers /></RoleRoute>} />
        <Route path="credits" element={<RoleRoute allowedRoles={["MANAGER", "CLERK"]}><Credits /></RoleRoute>} />
        <Route path="payments" element={<RoleRoute allowedRoles={["MANAGER", "CLERK"]}><Payments /></RoleRoute>} />
        <Route path="statements" element={<RoleRoute allowedRoles={["MANAGER"]}><Statements /></RoleRoute>} />
        <Route path="settings" element={<RoleRoute allowedRoles={["MANAGER"]}><Settings /></RoleRoute>} />
        <Route path="farmer" element={<RoleRoute allowedRoles={["FARMER"]}><FarmerPortal /></RoleRoute>} />
      </Route>
      <Route path="/dashboard" element={<Navigate to="/app" replace />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
