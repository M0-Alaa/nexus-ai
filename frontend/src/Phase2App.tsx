import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AuthProvider } from "./auth";
import { useAuth } from "./auth-context";
import { AppLayout } from "./layout";
import { CustomersPage, DashboardPage, OrdersPage, WorkspacePage } from "./pages";
import { LoginPage, RegisterPage } from "./public-pages";
import { KnowledgeBasePage } from "./knowledge-base";

function RequireAuth({ children }: { children: ReactNode }) {
  const { initializing, session } = useAuth();
  if (initializing) return <div className="page-loading">Loading your workspace…</div>;
  if (!session) return <Navigate to="/login" replace />;
  return children;
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { initializing, session } = useAuth();
  if (initializing) return <div className="page-loading">Loading Nexus AI…</div>;
  if (session) return <Navigate to="/dashboard" replace />;
  return children;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
      <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
      <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/customers" element={<CustomersPage />} />
        <Route path="/orders" element={<OrdersPage />} />
        <Route path="/knowledge-base" element={<KnowledgeBasePage />} />
        <Route path="/workspace" element={<WorkspacePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}

export default function Phase2App() {
  return <BrowserRouter><AuthProvider><AppRoutes /></AuthProvider></BrowserRouter>;
}
