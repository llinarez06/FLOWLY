import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Product, Warehouse } from '../../core/treasury';
import { InventoryTab } from './InventoryTab';

const apiMock = vi.hoisted(() => ({
  apiPost: vi.fn(),
  apiPatch: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

const WAREHOUSES: Warehouse[] = [
  {
    id: 'wh-1',
    empresa_id: 'comp-1',
    empresa_nombre: 'Empresa 1',
    codigo: 'ALM-01',
    nombre: 'Central',
    ubicacion: 'Caracas',
    descripcion: null,
    activo: true,
    productos_count: 1,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  },
  {
    id: 'wh-2',
    empresa_id: 'comp-1',
    empresa_nombre: 'Empresa 1',
    codigo: 'ALM-02',
    nombre: 'Sucursal Este',
    ubicacion: 'Valencia',
    descripcion: null,
    activo: true,
    productos_count: 1,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  },
];

const PRODUCTS: Product[] = [
  {
    id: 'p-1',
    sku: 'PRD-001',
    nombre: 'Harina Maíz',
    descripcion: null,
    categoria: 'Alimentos',
    unidad: 'kg',
    almacen_id: 'wh-1',
    almacen_nombre: 'Central',
    almacen_ubicacion: 'Caracas',
    stock_actual: '20',
    stock_minimo: '5',
    costo_unitario: '10',
    precio_venta: '15',
    condicion_fiscal: 'exento',
    porcentaje_retencion: '0.00',
    aplica_iva: false,
    activo: true,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  },
  {
    id: 'p-2',
    sku: 'PRD-002',
    nombre: 'Monitor LED',
    descripcion: null,
    categoria: 'Tecnología',
    unidad: 'und',
    almacen_id: 'wh-2',
    almacen_nombre: 'Sucursal Este',
    almacen_ubicacion: 'Valencia',
    stock_actual: '8',
    stock_minimo: '2',
    costo_unitario: '120',
    precio_venta: '180',
    condicion_fiscal: 'gravable',
    porcentaje_retencion: '75.00',
    aplica_iva: true,
    activo: true,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  },
];

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.apiPost.mockResolvedValue({});
});

describe('InventoryTab', () => {
  it('permite filtrar por producto, almacén y categoría', () => {
    render(
      <MemoryRouter>
        <InventoryTab
          companyId="comp-1"
          products={PRODUCTS}
          warehouses={WAREHOUSES}
          movements={[]}
          currency="VES"
          onRefresh={vi.fn().mockResolvedValue(undefined)}
          onNotice={vi.fn()}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText('Harina Maíz')).toBeInTheDocument();
    expect(screen.getByText('Monitor LED')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Filtrar por almacén'), { target: { value: 'wh-2' } });
    expect(screen.queryByText('Harina Maíz')).toBeNull();
    expect(screen.getByText('Monitor LED')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Filtrar por almacén'), { target: { value: '' } });
    fireEvent.change(screen.getByLabelText('Filtrar por categoría'), {
      target: { value: 'Alimentos' },
    });
    expect(screen.getByText('Harina Maíz')).toBeInTheDocument();
    expect(screen.queryByText('Monitor LED')).toBeNull();
  });

  it('oculta retención en Exento y la solicita en Gravable al crear producto', async () => {
    render(
      <MemoryRouter>
        <InventoryTab
          companyId="comp-1"
          products={PRODUCTS}
          warehouses={WAREHOUSES}
          movements={[]}
          currency="VES"
          onRefresh={vi.fn().mockResolvedValue(undefined)}
          onNotice={vi.fn()}
        />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole('button', { name: /Nuevo producto/i }));
    fireEvent.change(screen.getByLabelText('Nombre del producto'), {
      target: { value: 'Impresora Fiscal' },
    });
    fireEvent.change(screen.getByLabelText('Almacén'), { target: { value: 'wh-2' } });

    // Por defecto es Gravable: muestra Porcentaje de retención
    const retInput = screen.getByLabelText('Porcentaje de retención (%)');
    fireEvent.change(retInput, { target: { value: '75' } });

    // Al cambiar a Exento desaparece el campo de retención
    fireEvent.change(screen.getByLabelText('Condición fiscal'), { target: { value: 'exento' } });
    expect(screen.queryByLabelText('Porcentaje de retención (%)')).toBeNull();
    expect(screen.getByText(/Producto exento: no aplica porcentaje de retención/i)).toBeInTheDocument();

    // Volver a Gravable y asignar 75 %
    fireEvent.change(screen.getByLabelText('Condición fiscal'), { target: { value: 'gravable' } });
    fireEvent.change(screen.getByLabelText('Porcentaje de retención (%)'), {
      target: { value: '75' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar producto' }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/products?empresa_id=comp-1',
        expect.objectContaining({
          nombre: 'Impresora Fiscal',
          almacen_id: 'wh-2',
          condicion_fiscal: 'gravable',
          porcentaje_retencion: 75,
          aplica_iva: true,
        }),
      ),
    );
  });
});
