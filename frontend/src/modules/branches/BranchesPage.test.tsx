import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { BranchesPage } from './BranchesPage';
import * as api from '../../core/api';

vi.mock('../../core/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../core/api')>();
  return {
    ...actual,
    apiGet: vi.fn(),
    apiPost: vi.fn(),
    apiPatch: vi.fn(),
  };
});

describe('BranchesPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('lista sucursales/tiendas por empresa y permite crear una nueva tienda', async () => {
    const companies = [
      {
        id: 'emp-1',
        nombre: 'Distribuidora Norte C.A.',
        rif: 'J-12345678-9',
        direccion_fiscal: 'Caracas',
        telefono: '',
        correo: '',
        moneda: 'VES',
        activa: true,
      },
    ];
    let branches = [
      {
        id: 'br-1',
        empresa_id: 'emp-1',
        empresa_nombre: 'Distribuidora Norte C.A.',
        codigo: 'SUC-01',
        nombre: 'Sucursal Principal',
        tipo: 'sucursal',
        ubicacion: 'Av. Francisco de Miranda',
        telefono: '0212-5550101',
        responsable: 'Carlos Pérez',
        activa: true,
        usuarios_count: 2,
        created_at: '2026-12-11T00:00:00Z',
        updated_at: '2026-12-11T00:00:00Z',
      },
    ];

    vi.mocked(api.apiGet).mockImplementation(async (path: string) => {
      if (path.startsWith('/treasury/companies')) return companies;
      if (path.startsWith('/treasury/branches')) return branches;
      return [];
    });

    vi.mocked(api.apiPost).mockImplementation(async (_path: string, body: unknown) => {
      const b = body as Record<string, unknown>;
      const created = {
        id: 'br-2',
        empresa_id: 'emp-1',
        empresa_nombre: 'Distribuidora Norte C.A.',
        codigo: String(b.codigo),
        nombre: String(b.nombre),
        tipo: String(b.tipo),
        ubicacion: String(b.ubicacion),
        telefono: String(b.telefono ?? ''),
        responsable: String(b.responsable ?? ''),
        activa: true,
        usuarios_count: 0,
        created_at: '2026-12-11T00:00:00Z',
        updated_at: '2026-12-11T00:00:00Z',
      };
      branches = [...branches, created];
      return created;
    });

    render(
      <MemoryRouter>
        <BranchesPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Sucursal Principal')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /nueva sucursal \/ tienda/i }));
    fireEvent.change(screen.getByLabelText(/^tipo \*/i), { target: { value: 'tienda' } });
    fireEvent.change(screen.getByLabelText(/nombre de la sucursal o tienda/i), {
      target: { value: 'Tienda Chacao' },
    });
    fireEvent.change(screen.getByLabelText(/ubicación física/i), {
      target: { value: 'C.C. Sambil, Local L-14' },
    });
    fireEvent.click(screen.getByRole('button', { name: /crear sucursal \/ tienda/i }));

    await waitFor(() => {
      expect(api.apiPost).toHaveBeenCalledWith(
        '/treasury/branches?empresa_id=emp-1',
        expect.objectContaining({
          nombre: 'Tienda Chacao',
          tipo: 'tienda',
          ubicacion: 'C.C. Sambil, Local L-14',
        }),
      );
    });
    expect(await screen.findByText('Tienda Chacao')).toBeInTheDocument();
  });
});
