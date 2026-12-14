import { Suspense, lazy, useEffect, type ReactNode } from 'react';
import { Navigate, Route, Routes, useParams } from 'react-router-dom';
import { LoginPage } from './modules/auth/LoginPage';
import { ChangePasswordPage } from './modules/auth/ChangePasswordPage';
import { Layout } from './shell/Layout';
import { useAuth } from './core/auth';
import { Icon } from './components/Icon';
import { ToastHost } from './components/ToastHost';

// PERF-05: code splitting por módulo (reduce el bundle inicial en >50 %).
const Dashboard = lazy(() =>
  import('./modules/dashboard/Dashboard').then((m) => ({ default: m.Dashboard })),
);
const RoleEditor = lazy(() =>
  import('./modules/rbac/RoleEditor').then((m) => ({ default: m.RoleEditor })),
);
const DictionariesPage = lazy(() =>
  import('./modules/dictionaries/DictionariesPage').then((m) => ({ default: m.DictionariesPage })),
);
const TaxonomyPage = lazy(() =>
  import('./modules/taxonomy/TaxonomyPage').then((m) => ({ default: m.TaxonomyPage })),
);
const CasesPage = lazy(() =>
  import('./modules/cases/CasesPage').then((m) => ({ default: m.CasesPage })),
);
const CaseDetailPage = lazy(() =>
  import('./modules/cases/CaseDetailPage').then((m) => ({ default: m.CaseDetailPage })),
);
const DocumentsPage = lazy(() =>
  import('./modules/documents/DocumentsPage').then((m) => ({ default: m.DocumentsPage })),
);
const TasksPage = lazy(() =>
  import('./modules/tasks/TasksPage').then((m) => ({ default: m.TasksPage })),
);
const WorkflowsPage = lazy(() =>
  import('./modules/workflows/WorkflowsPage').then((m) => ({ default: m.WorkflowsPage })),
);
const AlertsPage = lazy(() =>
  import('./modules/alerts/AlertsPage').then((m) => ({ default: m.AlertsPage })),
);
const ReportsPage = lazy(() =>
  import('./modules/reports/ReportsPage').then((m) => ({ default: m.ReportsPage })),
);
const AuditPage = lazy(() =>
  import('./modules/audit/AuditPage').then((m) => ({ default: m.AuditPage })),
);
const PaymentsPage = lazy(() =>
  import('./modules/payments/PaymentsPage').then((m) => ({ default: m.PaymentsPage })),
);
const PosPage = lazy(() =>
  import('./modules/payments/PosPage').then((m) => ({ default: m.PosPage })),
);
const CompaniesPage = lazy(() =>
  import('./modules/companies/CompaniesPage').then((m) => ({ default: m.CompaniesPage })),
);
const BranchesPage = lazy(() =>
  import('./modules/branches/BranchesPage').then((m) => ({ default: m.BranchesPage })),
);
const WarehousesPage = lazy(() =>
  import('./modules/warehouses/WarehousesPage').then((m) => ({ default: m.WarehousesPage })),
);
const UsersPage = lazy(() =>
  import('./modules/users/UsersPage').then((m) => ({ default: m.UsersPage })),
);
const TenantsPage = lazy(() =>
  import('./modules/tenants/TenantsPage').then((m) => ({ default: m.TenantsPage })),
);

function BootScreen() {
  return (
    <div className="login-wrap">
      <Icon name="loader" size={28} />
    </div>
  );
}

function ModuleFallback() {
  return (
    <div style={{ display: 'grid', placeItems: 'center', padding: '3rem', color: 'var(--accent)' }}>
      <Icon name="loader" size={24} />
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

function LazyRoute({ children }: { children: ReactNode }) {
  return <Suspense fallback={<ModuleFallback />}>{children}</Suspense>;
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
          <Route
            index
            element={
              <LazyRoute>
                <Dashboard />
              </LazyRoute>
            }
          />
          <Route
            path="taxonomy"
            element={
              <LazyRoute>
                <TaxonomyPage />
              </LazyRoute>
            }
          />
          <Route
            path="dictionaries"
            element={
              <LazyRoute>
                <DictionariesPage />
              </LazyRoute>
            }
          />
          <Route
            path="cases"
            element={
              <LazyRoute>
                <CasesPage />
              </LazyRoute>
            }
          />
          <Route
            path="cases/:id"
            element={
              <LazyRoute>
                <CaseDetailPage />
              </LazyRoute>
            }
          />
          <Route
            path="hr"
            element={
              <LazyRoute>
                <CasesPage
                  presetDefinitionName="Empleado"
                  title="Recursos humanos"
                  subtitle="Expedientes laborales configurados con la definición Empleado y sus categorías."
                />
              </LazyRoute>
            }
          />
          <Route
            path="documents"
            element={
              <LazyRoute>
                <DocumentsPage />
              </LazyRoute>
            }
          />
          <Route
            path="users"
            element={
              <LazyRoute>
                <UsersPage />
              </LazyRoute>
            }
          />
          <Route
            path="tenants"
            element={
              <LazyRoute>
                <TenantsPage />
              </LazyRoute>
            }
          />
          <Route
            path="rbac/roles"
            element={
              <LazyRoute>
                <RoleEditor />
              </LazyRoute>
            }
          />
          <Route
            path="tasks"
            element={
              <LazyRoute>
                <TasksPage />
              </LazyRoute>
            }
          />
          <Route
            path="workflows"
            element={
              <LazyRoute>
                <WorkflowsPage />
              </LazyRoute>
            }
          />
          <Route
            path="alerts"
            element={
              <LazyRoute>
                <AlertsPage />
              </LazyRoute>
            }
          />
          <Route
            path="reports"
            element={
              <LazyRoute>
                <ReportsPage />
              </LazyRoute>
            }
          />
          <Route
            path="audit"
            element={
              <LazyRoute>
                <AuditPage />
              </LazyRoute>
            }
          />
          <Route
            path="payments"
            element={
              <LazyRoute>
                <PaymentsPage />
              </LazyRoute>
            }
          />
          <Route
            path="pos"
            element={
              <LazyRoute>
                <PosPage />
              </LazyRoute>
            }
          />
          <Route
            path="companies"
            element={
              <LazyRoute>
                <CompaniesPage />
              </LazyRoute>
            }
          />
          <Route
            path="branches"
            element={
              <LazyRoute>
                <BranchesPage />
              </LazyRoute>
            }
          />
          <Route
            path="warehouses"
            element={
              <LazyRoute>
                <WarehousesPage />
              </LazyRoute>
            }
          />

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
