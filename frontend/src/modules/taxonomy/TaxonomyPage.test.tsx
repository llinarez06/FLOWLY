import { fireEvent, render, screen, waitFor } from '@testing-library/react';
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

import { TaxonomyPage } from './TaxonomyPage';
import { ToastHost } from '../../components/ToastHost';
import { toast } from '../../core/toast';

beforeEach(() => {
  vi.clearAllMocks();
  toast.clear();
  apiMock.apiGet.mockImplementation((path: string) => {
    if (path === '/case-definitions') {
      return Promise.resolve([
        {
          id: 'def-prov',
          nombre: 'Proveedor',
          descripcion: 'Expedientes de proveedores',
          campos: [],
          activo: true,
          created_at: '2026-12-01T10:00:00Z',
          updated_at: '2026-12-01T10:00:00Z',
          categorias: [],
        },
      ]);
    }
    return Promise.resolve([]);
  });
});

describe('TaxonomyPage', () => {
  it('permite tildar Guardar factura de proveedor al crear una categoría', async () => {
    apiMock.apiPost.mockResolvedValue({
      id: 'cat-1',
      definicion_id: 'def-prov',
      nombre: 'Facturas de proveedor',
      descripcion: null,
      campos: [],
      orden: 0,
      guardar_factura_proveedor: true,
    });

    render(
      <>
        <ToastHost />
        <TaxonomyPage />
      </>,
    );

    const provBtn = await screen.findByRole('button', { name: /Proveedor/i });
    fireEvent.click(provBtn);
    const newCatBtn = await screen.findByRole('button', { name: /\+ Nueva categoría/i });
    fireEvent.click(newCatBtn);

    fireEvent.change(screen.getByLabelText('Nombre'), {
      target: { value: 'Facturas de proveedor' },
    });
    const checkbox = screen.getByLabelText(/Guardar factura de proveedor/i);
    expect(checkbox).not.toBeChecked();
    fireEvent.click(checkbox);
    expect(checkbox).toBeChecked();

    fireEvent.click(screen.getByRole('button', { name: /Guardar categoría/i }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/case-definitions/def-prov/categories',
        expect.objectContaining({
          nombre: 'Facturas de proveedor',
          guardar_factura_proveedor: true,
        }),
      ),
    );
    expect(await screen.findByText('Guardado correctamente')).toBeInTheDocument();
  });
});
