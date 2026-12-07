import { Navigate, Route, Routes, useParams } from 'react-router-dom';
import { useEffect, type ReactNode } from 'react';
import { LoginPage } from './modules/auth/LoginPage';
import { ChangePasswordPage } from './modules/auth/ChangePasswordPage';
import { RoleEditor } from './modules/rbac/RoleEditor';
import { Dashboard } from './modules/dashboard/Dashboard';
import { DictionariesPage } from './modules/dictionaries/DictionariesPage';
import { TaxonomyPage } from './modules/taxonomy/TaxonomyPage';
import { CasesPage } from './modules/cases/CasesPage';
import { CaseDetailPage } from './modules/cases/CaseDetailPage';
import { DocumentsPage } from './modules/documents/DocumentsPage';
import { Layout } from './shell/Layout';
import { TasksPage } from './modules/tasks/TasksPage';
import { WorkflowsPage } from './modules/workflows/WorkflowsPage';
import { AlertsPage } from './modules/alerts/AlertsPage';
import { ReportsPage } from './modules/reports/ReportsPage';
import { AuditPage } from './modules/audit/AuditPage';
import { PaymentsPage } from './modules/payments/PaymentsPage';
import { CompaniesPage } from './modules/companies/CompaniesPage';
import { UsersPage } from './modules/users/UsersPage';
import { TenantsPage } from './modules/tenants/TenantsPage';
import { useAuth } from './core/auth';
import { Icon } from './components/Icon';
import { ToastHost } from './components/ToastHost';

function BootScreen() {
  return (
    <div className="login-wrap">
      <Icon name="loader" size={28} />
    </div>
  );
}

function RequireAuth({ children }: { children: ReactNode }) {
  const token = useAuth((s) => s.accessToken);
  const booted = useAuth((s) => s.booted);
  if (!booted) return <BootScreen />;
  if (!token) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function RequirePasswordChanged({ children }: { children: ReactNode }) {
  const must = useAuth((s) => s.mustChangePassword);
  if (must) return <Navigate to="/change-password" replace />;
  return <>{children}</>;
}

function LegacyCaseRedirect() {
  const { id } = useParams<{ id: string }>();
  return <Navigate to={id ? `/cases/${id}` : '/cases'} replace />;
}

export default function App() {
  const bootstrap = useAuth((s) => s.bootstrap);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  return (
    <>
      <ToastHost />
      <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/change-password"
        element={
          <RequireAuth>
            <ChangePasswordPage />
          </RequireAuth>
        }
      />
      <Route
        path="/"
        element={
          <RequireAuth>
            <RequirePasswordChanged>
              <Layout />
            </RequirePasswordChanged>
          </RequireAuth>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="taxonomy" element={<TaxonomyPage />} />
        <Route path="dictionaries" element={<DictionariesPage />} />
        <Route path="cases" element={<CasesPage />} />
        <Route path="cases/:id" element={<CaseDetailPage />} />
        <Route
          path="hr"
          element={
            <CasesPage
              presetDefinitionName="Empleado"
              title="Recursos humanos"
              subtitle="Expedientes laborales configurados con la definición Empleado y sus categorías."
            />
          }
        />
        <Route path="documents" element={<DocumentsPage />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="tenants" element={<TenantsPage />} />
        <Route path="rbac/roles" element={<RoleEditor />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="workflows" element={<WorkflowsPage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="payments" element={<PaymentsPage />} />
        <Route path="companies" element={<CompaniesPage />} />

        {/* Compatibilidad con rutas anteriores */}
        <Route path="entities" element={<Navigate to="/cases" replace />} />
        <Route path="entities/types" element={<Navigate to="/taxonomy" replace />} />
        <Route path="entities/:id" element={<LegacyCaseRedirect />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}
