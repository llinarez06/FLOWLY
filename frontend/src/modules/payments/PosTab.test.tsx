import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  apiPost: vi.fn(),
  ApiError: class ApiError extends Error {
    status = 400;
  },
}));

vi.mock('../../core/api', () => apiMock);

import { PosTab } from './PosTab';
import type { Case } from '../../core/taxonomy';
import type { BankAccount, Branch, Product, Warehouse } from '../../core/treasury';

const whChacao: Warehouse = {
  id: 'wh-1',
  empresa_id: 'comp-1',
  empresa_nombre: 'Flowly C.A.',
  codigo: 'ALM-01',
  nombre: 'Almacén Chacao',
  ubicacion: 'Chacao',
  descripcion: null,
  activo: true,
  productos_count: 1,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
};

const whValencia: Warehouse = {
  id: 'wh-2',
  empresa_id: 'comp-1',
  empresa_nombre: 'Flowly C.A.',
  codigo: 'ALM-02',
  nombre: 'Almacén Valencia',
  ubicacion: 'Valencia',
  descripcion: null,
  activo: true,
  productos_count: 1,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
};

const branchChacao: Branch = {
  id: 'br-1',
  empresa_id: 'comp-1',
  empresa_nombre: 'Flowly C.A.',
  almacen_id: 'wh-1',
  almacen_nombre: 'Almacén Chacao',
  almacen_ubicacion: 'Chacao',
  codigo: 'TDA-01',
  nombre: 'Tienda Chacao',
  tipo: 'tienda',
  ubicacion: 'Sambil Chacao',
  telefono: '',
  responsable: 'Ana',
  activa: true,
  usuarios_count: 2,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
};

const prodChacao: Product = {
  id: 'p-1',
  sku: 'SKU-CH',
  nombre: 'Laptop Pro Chacao',
  descripcion: null,
  categoria: 'Tecnología',
  unidad: 'unidad',
  almacen_id: 'wh-1',
  almacen_nombre: 'Almacén Chacao',
  almacen_ubicacion: 'Chacao',
  stock_actual: '10.000',
  stock_minimo: '2.000',
  costo_unitario: '500.00',
  precio_venta: '1000.00',
  condicion_fiscal: 'exento',
  porcentaje_retencion: '0.00',
  aplica_iva: false,
  activo: true,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
};

const prodValencia: Product = {
  ...prodChacao,
  id: 'p-2',
  sku: 'SKU-VAL',
  nombre: 'Impresora Valencia',
  almacen_id: 'wh-2',
  almacen_nombre: 'Almacén Valencia',
  almacen_ubicacion: 'Valencia',
};

const customerCase: Case = {
  id: 'case-1',
  definicion_id: 'def-1',
  definicion_nombre: 'Cliente',
  codigo: 'CLI-001',
  nombre: 'Empresas Polar',
  activa: true,
  datos: { rif: 'J-36363363-8' },
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
};

const sampleBank: BankAccount = {
  id: 'bk-1',
  empresa_id: 'comp-1',
  empresa_nombre: 'Flowly C.A.',
  cuenta_contable_id: 'acc-bk-1',
  cuenta_contable_codigo: '1.1.02.01',
  cuenta_contable_nombre: 'Banesco',
  banco_nombre: 'Banesco',
  numero_cuenta: '0134-0001',
  tipo_cuenta: 'corriente',
  titular: 'Flowly C.A.',
  moneda: 'VES',
  saldo_inicial: '1000.00',
  saldo_actual: '1000.00',
  activa: true,
  created_at: '2026-12-01T10:00:00Z',
};

describe('PosTab', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('filtra stock al almacén de la sucursal del usuario y procesa venta Cashea con inicial y cuotas', async () => {
    apiMock.apiPost.mockResolvedValue({
      order: { id: 'o-1', codigo: 'OV-0001' },
      invoice: {
        id: 'inv-1',
        numero_factura: '00-000010',
        receptor_nombre: 'Empresas Polar',
        moneda: 'VES',
        total: '1000.00',
        saldo_pendiente: '600.00',
      },
      payment: { id: 'pay-1', monto: '400.00', metodo: 'cashea' },
      sucursal_id: 'br-1',
      sucursal_nombre: 'Tienda Chacao',
      almacen_id: 'wh-1',
      almacen_nombre: 'Almacén Chacao',
      stock_rebajado: true,
    });

    const onRefresh = vi.fn().mockResolvedValue(undefined);
    const onNotice = vi.fn();

    render(
      <MemoryRouter>
        <PosTab
          companyId="comp-1"
          companyName="Flowly C.A."
          currency="VES"
          userBranchId="br-1"
          branches={[branchChacao]}
          warehouses={[whChacao, whValencia]}
          products={[prodChacao, prodValencia]}
          cases={[customerCase]}
          banks={[sampleBank]}
          accounts={[]}
          fiscalConfig={null}
          onRefresh={onRefresh}
          onNotice={onNotice}
          onOpenInvoice={vi.fn()}
          onGoToCxc={vi.fn()}
        />
      </MemoryRouter>,
    );

    // Solo debe verse el producto del almacén asignado a Tienda Chacao
    expect(screen.getByText('Laptop Pro Chacao')).toBeInTheDocument();
    expect(screen.queryByText('Impresora Valencia')).not.toBeInTheDocument();

    // Agregar al carrito
    fireEvent.click(screen.getByRole('button', { name: /Agregar/i }));

    // Seleccionar cliente registrado
    fireEvent.change(screen.getByLabelText(/Cliente registrado/i), {
      target: { value: 'case-1' },
    });

    // Seleccionar modalidad Cashea (40% inicial, 3 cuotas por defecto)
    fireEvent.click(screen.getByRole('button', { name: /^Cashea$/i }));

    expect((screen.getByLabelText(/Inicial \(%\)/i) as HTMLInputElement).value).toBe('40');
    expect((screen.getByLabelText(/Cuotas/i) as HTMLInputElement).value).toBe('3');

    // Emitir venta POS
    fireEvent.click(screen.getByRole('button', { name: /Cobrar inicial/i }));

    await waitFor(() => expect(apiMock.apiPost).toHaveBeenCalledTimes(1));
    expect(apiMock.apiPost).toHaveBeenCalledWith(
      '/treasury/pos/checkout?empresa_id=comp-1',
      expect.objectContaining({
        sucursal_id: 'br-1',
        almacen_id: 'wh-1',
        caso_id: 'case-1',
        condicion_pago: 'cashea',
        porcentaje_pago_inicial: 40,
        cantidad_cuotas: 3,
        cobrar_inicial_ahora: true,
        metodo_pago: 'cashea',
        cuenta_banco_id: 'acc-bk-1',
        items: [{ producto_id: 'p-1', cantidad: 1 }],
      }),
    );
  });
});
