import { tour } from "./api/client";
import {
  MemoryRouter,
  BrowserRouter,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";
import Layout from "./components/Layout";
import { AuthProvider, useAuth } from "./context/AuthContext";
import AdminPage from "./pages/AdminPage";
import AuditTrailPage from "./pages/AuditTrailPage";
import CaseDetailPage from "./pages/CaseDetailPage";
import CasesPage from "./pages/CasesPage";
import DashboardPage from "./pages/DashboardPage";
import EvidenceDetailPage from "./pages/EvidenceDetailPage";
import EvidenceListPage from "./pages/EvidenceListPage";
import EvidenceRegisterPage from "./pages/EvidenceRegisterPage";
import HowItWorksPage from "./pages/HowItWorksPage";
import LoginPage from "./pages/LoginPage";
import ReportsPage from "./pages/ReportsPage";
import CustodyPage from "./pages/CustodyPage";

function ProtectedRoute({ children, roles }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center subtle text-sm">
        Verifying session...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (roles && !roles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }
  return children;
}

const Router = tour ? MemoryRouter : BrowserRouter;
export default function App() {
  return (
    <AuthProvider>
      <Router>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="cases" element={<CasesPage />} />
            <Route path="cases/:caseId" element={<CaseDetailPage />} />
            <Route path="evidence" element={<EvidenceListPage />} />
            <Route
              path="evidence/register"
              element={
                <ProtectedRoute
                  roles={["ADMIN", "INVESTIGATOR", "EVIDENCE_CUSTODIAN"]}
                >
                  <EvidenceRegisterPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="evidence/:evidenceId"
              element={<EvidenceDetailPage />}
            />
            <Route path="audit" element={<AuditTrailPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="custody" element={<CustodyPage />} />
            <Route path="how-it-works" element={<HowItWorksPage />} />
            <Route
              path="admin"
              element={
                <ProtectedRoute roles={["ADMIN"]}>
                  <AdminPage />
                </ProtectedRoute>
              }
            />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Router>
    </AuthProvider>
  );
}
