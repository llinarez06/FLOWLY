import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
  apiPatch: vi.fn(),
  apiDelete: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

import { UsersPage } from './UsersPage';
import { ToastHost } from '../../components/ToastHost';
import { useAuth } from '../../core/auth';
import { useToast } from '../../core/toast';

const MOCK_ROLES = [
  {
    id: 'role-admin',
    name: 'super_admin',
    description: 'Rol de sistema',
    permissions: { modulos: {}, restricciones: {}, scoped: {} },
    is_system: true,
    user_count: 1,
  },
  {
    id: 'role-tes',
    name: 'Analista Tesorería',
    description: 'Gestiona compras y pagos',
    permissions: {
      modulos: { pagos: { leer: true, crear: true } },
      restricciones: {},
      scoped: {},
    },
    is_system: false,
    user_count: 1,
  },
];

const MOCK_CATALOG = [
  { module: 'pagos', label: 'Pagos y tesorería', actions: ['crear', 'leer'], section: 'Análisis' },
];

const MOCK_USERS = [
  {
    id: 'u-1',
    email: 'admin@demo.bitconsulting.com',
    full_name: 'Super Administrador',
    active: true,
    must_change_password: false,
    role_ids: ['role-admin'],
    is_super_admin: true,
    is_locked: false,
    failed_login_attempts: 0,
    locked_until: null,
    last_login_at: '2026-12-07T10:00:00Z',
    password_changed_at: null,
    created_at: '2026-12-01T10:00:00Z',
  },
  {
    id: 'u-2',
    email: 'analista@demo.bitconsulting.com',
    full_name: 'Carlos Gómez',
    active: true,
    must_change_password: true,
    role_ids: ['role-tes'],
    is_super_admin: false,
    is_locked: true,
    failed_login_attempts: 5,
    locked_until: '2026-12-07T15:00:00Z',
    last_login_at: null,
    password_changed_at: null,
    created_at: '2026-12-02T10:00:00Z',
  },
];

beforeEach(() => {
  vi.clearAllMocks();
  useToast.getState().clear();
  useAuth.setState({
    me: {
      id: 'u-1',
      tenant_id: 't-1',
      email: 'admin@demo.bitconsulting.com',
      full_name: 'Super Administrador',
      role_ids: ['role-admin'],
      is_super_admin: true,
    },
  });
  apiMock.apiGet.mockImplementation((path: string) => {
    if (path === '/users') return Promise.resolve(MOCK_USERS);
    if (path === '/rbac/roles') return Promise.resolve(MOCK_ROLES);
    if (path === '/rbac/catalog') return Promise.resolve(MOCK_CATALOG);
    return Promise.resolve([]);
  });
});

function renderUsers() {
  return render(
    <MemoryRouter>
      <ToastHost />
      <UsersPage />
    </MemoryRouter>,
  );
}

describe('UsersPage', () => {
  it('lista usuarios y permite crear un usuario nuevo asignando un rol con vista previa de permisos', async () => {
    apiMock.apiPost.mockResolvedValue({
      id: 'u-3',
      email: 'maria@demo.bitconsulting.com',
      full_name: 'María Pérez',
      active: true,
      must_change_password: true,
      role_ids: ['role-tes'],
      is_super_admin: false,
      is_locked: false,
      failed_login_attempts: 0,
      locked_until: null,
      last_login_at: null,
      password_changed_at: null,
      created_at: '2026-12-07T12:00:00Z',
    });

    renderUsers();
    expect(await screen.findByText('Carlos Gómez')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Nuevo usuario/i }));
    fireEvent.change(screen.getByLabelText(/Nombre completo/i), {
      target: { value: 'María Pérez' },
    });
    fireEvent.change(screen.getByLabelText(/Correo electrónico/i), {
      target: { value: 'maria@demo.bitconsulting.com' },
    });
    fireEvent.change(screen.getByLabelText(/Contraseña temporal/i), {
      target: { value: 'Segura#2026Xy' },
    });
    fireEvent.click(screen.getByLabelText(/Analista Tesorería/i));

    expect(screen.getByText(/Pagos y tesorería \(2\)/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Crear usuario/i }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith('/users', {
        email: 'maria@demo.bitconsulting.com',
        full_name: 'María Pérez',
        password: 'Segura#2026Xy',
        role_ids: ['role-tes'],
        sucursal_id: null,
      }),
    );
    expect(await screen.findByText(/María Pérez» creado/i)).toBeInTheDocument();
  });

  it('permite desbloquear una cuenta bloqueada por intentos fallidos', async () => {
    apiMock.apiPost.mockResolvedValue({
      ...MOCK_USERS[1],
      is_locked: false,
      failed_login_attempts: 0,
      locked_until: null,
    });

    renderUsers();
    expect(await screen.findByText('Bloqueado')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Desbloquear' }));

    await waitFor(() => expect(apiMock.apiPost).toHaveBeenCalledWith('/users/u-2/unlock'));
    expect(await screen.findByText(/Carlos Gómez» desbloqueada/i)).toBeInTheDocument();
  });
});
