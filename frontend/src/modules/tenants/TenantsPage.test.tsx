import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
  apiPatch: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

import { TenantsPage } from './TenantsPage';
import { ToastHost } from '../../components/ToastHost';
import { useAuth } from '../../core/auth';
import { useToast } from '../../core/toast';

beforeEach(() => {
  vi.clearAllMocks();
  useToast.getState().clear();
  useAuth.setState({
    me: {
      id: 'u-1',
      tenant_id: 't-1',
      tenant_slug: 'plataforma',
      tenant_name: 'Flowly Plataforma',
      email: 'admin@flowly.app',
      full_name: 'Super Administrador',
      role_ids: ['r-1'],
      is_super_admin: true,
      is_platform_admin: true,
    },
  });
  apiMock.apiGet.mockResolvedValue([
    {
      id: 't-1',
      slug: 'plataforma',
      name: 'Flowly Plataforma',
      active: true,
      created_at: '2026-12-01T10:00:00Z',
    },
  ]);
});

describe('TenantsPage', () => {
  it('permite crear una organización cliente con su administrador inicial y muestra credenciales', async () => {
    apiMock.apiPost.mockResolvedValue({
      id: 't-2',
      slug: 'andina',
      name: 'Distribuidora Andina',
      active: true,
      created_at: '2026-12-07T15:00:00Z',
    });

    render(
      <MemoryRouter>
        <ToastHost />
        <TenantsPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Flowly Plataforma')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Nueva organización/i }));
    fireEvent.change(screen.getByLabelText(/Nombre de la empresa cliente/i), {
      target: { value: 'Distribuidora Andina' },
    });
    fireEvent.change(screen.getByLabelText(/Código de ingreso/i), {
      target: { value: 'andina' },
    });
    fireEvent.change(screen.getByLabelText(/Nombre del administrador inicial/i), {
      target: { value: 'Carlos Mendoza' },
    });
    fireEvent.change(screen.getByLabelText(/Correo del administrador/i), {
      target: { value: 'admin@andina.com' },
    });
    fireEvent.change(screen.getByLabelText(/Contraseña temporal/i), {
      target: { value: 'K9#mVz4!qR2p' },
    });

    fireEvent.click(screen.getByRole('button', { name: /Crear organización y administrador/i }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith('/tenants', {
        name: 'Distribuidora Andina',
        slug: 'andina',
        admin_full_name: 'Carlos Mendoza',
        admin_email: 'admin@andina.com',
        admin_password: 'K9#mVz4!qR2p',
      }),
    );

    expect(await screen.findByText(/Credenciales de Distribuidora Andina/i)).toBeInTheDocument();
  });
});
