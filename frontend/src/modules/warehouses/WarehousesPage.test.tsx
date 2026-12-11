import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { WarehousesPage } from './WarehousesPage';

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

const COMPANIES = [
  {
    id: 'comp-1',
    nombre: 'Distribuidora Andina, C.A.',
    rif: 'J-40123456-7',
    direccion_fiscal: 'Caracas',
    telefono: '',
    correo: '',
    moneda: 'VES',
    activa: true,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  },
];

const WAREHOUSES = [
  {
    id: 'wh-1',
    empresa_id: 'comp-1',
    empresa_nombre: 'Distribuidora Andina, C.A.',
    codigo: 'ALM-01',
    nombre: 'Almacén Central',
    ubicacion: 'La Yaguara, Galpón 4',
    descripcion: 'Principal',
    activo: true,
    productos_count: 3,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  },
];

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.apiGet.mockImplementation((path: string) => {
    if (path.startsWith('/treasury/companies')) return Promise.resolve(COMPANIES);
    if (path.startsWith('/treasury/warehouses')) return Promise.resolve(WAREHOUSES);
    return Promise.resolve([]);
  });
  apiMock.apiPost.mockResolvedValue({
    ...WAREHOUSES[0],
    id: 'wh-2',
    codigo: 'ALM-02',
    nombre: 'Almacén Valencia',
    ubicacion: 'Zona Industrial Sur',
    productos_count: 0,
  });
});

describe('WarehousesPage', () => {
  it('lista almacenes por empresa y permite crear un nuevo almacén con ubicación', async () => {
    render(
      <MemoryRouter>
        <WarehousesPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Almacén Central')).toBeInTheDocument();
    expect(screen.getByText('La Yaguara, Galpón 4')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Nuevo almacén/i }));
    fireEvent.change(screen.getByLabelText('Nombre del almacén'), {
      target: { value: 'Almacén Valencia' },
    });
    fireEvent.change(screen.getByLabelText('Ubicación'), {
      target: { value: 'Zona Industrial Sur' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar almacén' }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/warehouses?empresa_id=comp-1',
        expect.objectContaining({
          codigo: 'ALM-02',
          nombre: 'Almacén Valencia',
          ubicacion: 'Zona Industrial Sur',
        }),
      ),
    );
  });
});
