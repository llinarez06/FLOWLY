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

import { CompaniesPage } from './CompaniesPage';
import { ToastHost } from '../../components/ToastHost';
import { useToast } from '../../core/toast';

const MOCK_COMPANIES = [
  {
    id: 'comp-1',
    nombre: 'BitConsulting Demo, C.A.',
    rif: 'J-40123456-7',
    direccion_fiscal: 'Av. Francisco de Miranda, Caracas',
    telefono: '+58 212 555-0100',
    correo: 'admin@bitconsulting.com',
    moneda: 'VES',
    activa: true,
    created_at: '2026-12-01T10:00:00Z',
  },
  {
    id: 'comp-2',
    nombre: 'Distribuidora Andina, C.A.',
    rif: 'J-50998877-1',
    direccion_fiscal: 'Mérida, Venezuela',
    telefono: '+58 274 555-0199',
    correo: 'tesoreria@andina.com',
    moneda: 'USD',
    activa: true,
    created_at: '2026-12-02T10:00:00Z',
  },
];

beforeEach(() => {
  vi.clearAllMocks();
  useToast.getState().clear();
  apiMock.apiGet.mockResolvedValue(MOCK_COMPANIES);
});

function renderCompanies() {
  return render(
    <MemoryRouter>
      <ToastHost />
      <CompaniesPage />
    </MemoryRouter>,
  );
}

describe('CompaniesPage', () => {
  it('lista las empresas configuradas y permite crear una nueva empresa con notificación de confirmación', async () => {
    apiMock.apiPost.mockResolvedValue({
      id: 'comp-3',
      nombre: 'Inversiones Caribe, S.A.',
      rif: 'J-51234567-8',
      direccion_fiscal: 'Lechería, Anzoátegui',
      telefono: '+58 281 555-0300',
      correo: 'pagos@caribe.com',
      moneda: 'USD',
      activa: true,
      created_at: '2026-12-03T12:00:00Z',
    });

    renderCompanies();

    expect(await screen.findByText('BitConsulting Demo, C.A.')).toBeInTheDocument();
    expect(screen.getByText('Distribuidora Andina, C.A.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Nueva empresa/i }));

    fireEvent.change(screen.getByLabelText(/Razón social/i), {
      target: { value: 'Inversiones Caribe, S.A.' },
    });
    fireEvent.change(screen.getByLabelText(/RIF/i), {
      target: { value: 'J-51234567-8' },
    });
    fireEvent.change(screen.getByLabelText(/Moneda base/i), {
      target: { value: 'USD' },
    });
    fireEvent.change(screen.getByLabelText(/Dirección fiscal/i), {
      target: { value: 'Lechería, Anzoátegui' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Crear empresa/i }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/companies',
        expect.objectContaining({
          nombre: 'Inversiones Caribe, S.A.',
          rif: 'J-51234567-8',
          moneda: 'USD',
          direccion_fiscal: 'Lechería, Anzoátegui',
        }),
      ),
    );

    expect(await screen.findByText('Inversiones Caribe, S.A.')).toBeInTheDocument();
    expect(await screen.findByText(/Inversiones Caribe, S.A.» creada/i)).toBeInTheDocument();
  });

  it('permite editar y desactivar una empresa existente', async () => {
    apiMock.apiPatch.mockResolvedValue({
      ...MOCK_COMPANIES[1],
      activa: false,
    });

    renderCompanies();
    await screen.findByText('Distribuidora Andina, C.A.');

    const deactivateButtons = screen.getAllByRole('button', { name: 'Desactivar' });
    fireEvent.click(deactivateButtons[1]!);

    await waitFor(() =>
      expect(apiMock.apiPatch).toHaveBeenCalledWith('/treasury/companies/comp-2', {
        activa: false,
      }),
    );

    expect(await screen.findByText(/Distribuidora Andina, C.A.» desactivada/i)).toBeInTheDocument();
  });
});
