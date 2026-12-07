import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
  apiPut: vi.fn(),
  apiDelete: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

import { RoleEditor } from './RoleEditor';
import { ToastHost } from '../../components/ToastHost';
import { useAuth } from '../../core/auth';
import { useToast } from '../../core/toast';

const MOCK_CATALOG = [
  {
    module: 'entidades',
    label: 'Casos y expedientes',
    actions: ['crear', 'leer'],
    section: 'Operación',
    description: 'Expedientes de clientes y proveedores.',
  },
  {
    module: 'pagos',
    label: 'Pagos y tesorería',
    actions: ['leer', 'aprobar'],
    section: 'Análisis y control',
    description: 'Órdenes, facturas y bancos.',
  },
];

const MOCK_ROLES = [
  {
    id: 'r-1',
    name: 'Operador',
    description: 'Acceso básico',
    permissions: { modulos: { entidades: { leer: true } }, restricciones: {}, scoped: {} },
    is_system: false,
    user_count: 0,
    created_at: '2026-12-01T10:00:00Z',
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
      role_ids: ['r-sys'],
      is_super_admin: true,
    },
  });
  apiMock.apiGet.mockImplementation((path: string) => {
    if (path === '/rbac/catalog') return Promise.resolve(MOCK_CATALOG);
    if (path === '/rbac/roles') return Promise.resolve(MOCK_ROLES);
    return Promise.resolve([]);
  });
});

describe('RoleEditor', () => {
  it('agrupa módulos por sección, permite marcar permisos y guardar cambios', async () => {
    apiMock.apiPut.mockResolvedValue({
      ...MOCK_ROLES[0],
      permissions: {
        modulos: { entidades: { leer: true, crear: true } },
        restricciones: {},
        scoped: {},
      },
    });

    render(
      <MemoryRouter>
        <ToastHost />
        <RoleEditor />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Operación')).toBeInTheDocument();
    expect(screen.getByText('Análisis y control')).toBeInTheDocument();

    const crearCheck = screen.getByLabelText('Crear');
    fireEvent.click(crearCheck);
    fireEvent.click(screen.getByRole('button', { name: /Guardar permisos/i }));

    await waitFor(() =>
      expect(apiMock.apiPut).toHaveBeenCalledWith(
        '/rbac/roles/r-1/permissions',
        expect.objectContaining({
          modulos: { entidades: { leer: true, crear: true } },
        }),
      ),
    );
    expect(await screen.findByText(/Operador» guardados/i)).toBeInTheDocument();
  });
});
