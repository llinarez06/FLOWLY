import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAuth } from '../../core/auth';

const apiMock = vi.hoisted(() => ({
  apiPost: vi.fn(),
  apiPatch: vi.fn(),
  ApiError: class ApiError extends Error {
    status = 400;
  },
}));

vi.mock('../../core/api', () => apiMock);

import { DeliveryNotesTab } from './DeliveryNotesTab';
import type {
  BankAccount,
  DeliveryNote,
  FiscalInvoice,
  PaymentRecord,
  Product,
  TreasuryOrder,
} from '../../core/treasury';

const sampleProduct: Product = {
  id: 'prod-1',
  almacen_id: null,
  almacen_nombre: null,
  almacen_ubicacion: null,
  sku: 'PRD-001',
  nombre: 'Computadora de 16gb',
  descripcion: null,
  categoria: 'Tecnología',
  unidad: 'unidad',
  stock_actual: '99.000',
  stock_minimo: '5.000',
  costo_unitario: '400.00',
  precio_venta: '600.00',
  condicion_fiscal: 'gravable',
  porcentaje_retencion: '0.00',
  aplica_iva: true,
  activo: true,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
};

const sampleOrder: TreasuryOrder = {
  id: 'ord-1',
  modo: 'venta',
  codigo: 'OV-0001',
  caso_id: null,
  contraparte_nombre: 'Empresas Polar',
  contraparte_rif: 'J-36363363-8',
  fecha_emision: '2026-12-10',
  fecha_vencimiento: '2026-12-25',
  estado: 'pendiente',
  moneda: 'VES',
  subtotal: '600.00',
  monto_exento: '0.00',
  monto_iva: '96.00',
  total: '696.00',
  items: [
    {
      producto_id: 'prod-1',
      sku: 'PRD-001',
      nombre: 'Computadora de 16gb',
      unidad: 'unidad',
      cantidad: '1.000',
      precio_unitario: '600.00',
      costo_unitario: '400.00',
      aplica_iva: true,
      subtotal: '600.00',
      iva: '96.00',
      total: '696.00',
    },
  ],
  notas: null,
  created_at: '2026-12-10T14:30:00Z',
  updated_at: '2026-12-10T14:30:00Z',
};

const sampleInvoice: FiscalInvoice = {
  id: 'inv-1',
  modo: 'venta',
  orden_id: 'ord-1',
  caso_id: null,
  numero_factura: '00-000001',
  numero_control: '00-000001',
  fecha_emision: '2026-12-11',
  fecha_vencimiento: '2026-12-26',
  emisor_nombre: 'Flowly C.A.',
  emisor_rif: 'J-12345678-9',
  emisor_direccion: 'Caracas',
  receptor_nombre: 'Empresas Polar',
  receptor_rif: 'J-36363363-8',
  receptor_direccion: 'Boleíta Norte',
  moneda: 'VES',
  alicuota_iva: '16.00',
  subtotal_gravado: '600.00',
  subtotal_exento: '0.00',
  monto_iva: '96.00',
  total: '696.00',
  saldo_pendiente: '0.00',
  estado_pago: 'pagada',
  items: sampleOrder.items,
  campos_dinamicos: {},
  pie_legal: '',
  created_at: '2026-12-11T15:00:00Z',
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
  saldo_inicial: '10000.00',
  saldo_actual: '10696.00',
  activa: true,
  created_at: '2026-12-01T10:00:00Z',
};

const samplePayment: PaymentRecord = {
  id: 'pay-1',
  tipo: 'cobro_cliente',
  factura_id: 'inv-1',
  numero_factura: '00-000001',
  contraparte_nombre: 'Empresas Polar',
  cuenta_banco_id: 'acc-bk-1',
  cuenta_banco_codigo: '1.1.02.01',
  cuenta_banco_nombre: 'Banesco',
  fecha_pago: '2026-12-11',
  monto: '696.00',
  metodo: 'pago_movil',
  referencia: 'PM-123',
  notas: null,
  asiento_id: 'je-1',
  created_at: '2026-12-11T16:00:00Z',
};

const sampleNote: DeliveryNote = {
  id: 'dn-1',
  modo: 'venta',
  numero_nota: 'NE-000001',
  orden_id: 'ord-1',
  factura_id: 'inv-1',
  caso_id: null,
  contraparte_nombre: 'Empresas Polar',
  contraparte_rif: 'J-36363363-8',
  direccion_entrega: 'Boleíta Norte',
  transportista: '',
  recibido_por: '',
  fecha_emision: '2026-12-14',
  fecha_entrega: null,
  estado: 'entregada',
  afecta_inventario: true,
  items: [
    {
      producto_id: 'prod-1',
      sku: 'PRD-001',
      nombre: 'Computadora de 16gb',
      unidad: 'unidad',
      cantidad: '1.000',
      observacion: '',
    },
  ],
  observaciones: null,
  created_at: '2026-12-14T10:00:00Z',
  updated_at: '2026-12-14T10:00:00Z',
};

describe('DeliveryNotesTab', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('muestra la fecha de creación en el desplegable de órdenes y facturas y emite con afecta_inventario=true', async () => {
    apiMock.apiPost.mockResolvedValue({ ...sampleNote, id: 'dn-new', numero_nota: 'NE-000002' });
    const onRefresh = vi.fn().mockResolvedValue(undefined);
    const onNotice = vi.fn();

    render(
      <MemoryRouter>
        <DeliveryNotesTab
          companyId="comp-1"
          mode="venta"
          notes={[]}
          orders={[sampleOrder]}
          invoices={[sampleInvoice]}
          products={[sampleProduct]}
          cases={[]}
          banks={[sampleBank]}
          payments={[samplePayment]}
          currency="VES"
          fiscalConfig={null}
          onRefresh={onRefresh}
          onNotice={onNotice}
        />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole('button', { name: /Nueva nota de entrega/i }));

    const sourceSelect = screen.getByLabelText(/Cargar desde orden o factura/i);
    const optionTexts = Array.from(sourceSelect.querySelectorAll('option')).map(
      (o) => o.textContent ?? '',
    );
    expect(optionTexts.some((t) => t.includes('00-000001') && t.includes('2026'))).toBe(true);
    expect(optionTexts.some((t) => t.includes('OV-0001') && t.includes('2026'))).toBe(true);

    // Seleccionar factura y emitir
    fireEvent.change(sourceSelect, { target: { value: 'inv:inv-1' } });
    fireEvent.click(screen.getByRole('button', { name: /Emitir nota de entrega/i }));

    await waitFor(() => expect(apiMock.apiPost).toHaveBeenCalledTimes(1));
    expect(apiMock.apiPost).toHaveBeenCalledWith(
      '/treasury/delivery-notes?empresa_id=comp-1',
      expect.objectContaining({
        afecta_inventario: true,
        factura_id: 'inv-1',
        contraparte_nombre: 'Empresas Polar',
      }),
    );
  });

  it('permite marcar devolución incluso después de entregada enviando estado devuelta y monto', async () => {
    apiMock.apiPatch.mockResolvedValue({ ...sampleNote, estado: 'devuelta' });
    const onRefresh = vi.fn().mockResolvedValue(undefined);
    const onNotice = vi.fn();

    render(
      <MemoryRouter>
        <DeliveryNotesTab
          companyId="comp-1"
          mode="venta"
          notes={[sampleNote]}
          orders={[sampleOrder]}
          invoices={[sampleInvoice]}
          products={[sampleProduct]}
          cases={[]}
          banks={[sampleBank]}
          payments={[samplePayment]}
          currency="VES"
          fiscalConfig={null}
          onRefresh={onRefresh}
          onNotice={onNotice}
        />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole('button', { name: /Devolución/i }));

    const amountInput = screen.getByLabelText(/Monto a devolver/i) as HTMLInputElement;
    expect(amountInput.value).toBe('696.00');

    fireEvent.change(screen.getByLabelText(/Motivo de devolución/i), {
      target: { value: 'Equipo defectuoso' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Registrar devolución/i }));

    await waitFor(() => expect(apiMock.apiPatch).toHaveBeenCalledTimes(1));
    expect(apiMock.apiPatch).toHaveBeenCalledWith(
      '/treasury/delivery-notes/dn-1',
      expect.objectContaining({
        estado: 'devuelta',
        monto_devolucion: 696,
        cuenta_banco_id: 'acc-bk-1',
        motivo_devolucion: 'Equipo defectuoso',
      }),
    );
  });

  it('muestra autorización de nota de entrega solo a roles con pagos:autorizar_entrega y dispara POST /authorize', async () => {
    const pendingAuthNote: DeliveryNote = {
      ...sampleNote,
      id: 'dn-pending-auth',
      numero_nota: 'NE-000002',
      orden_codigo: 'OV-0001',
      numero_factura: '00-000001',
      estado: 'pendiente',
      afecta_inventario: false,
      requiere_autorizacion: true,
      autorizada: false,
    };

    // 1. Perfil operador sin permiso autorizar_entrega
    useAuth.setState({
      me: {
        id: 'u-op',
        tenant_id: 't-1',
        email: 'op@demo.com',
        full_name: 'Operador Tienda',
        role_ids: ['r-op'],
        is_super_admin: false,
        permissions: { pagos: ['leer', 'crear'] },
      },
    });

    const onRefresh = vi.fn().mockResolvedValue(undefined);
    const onNotice = vi.fn();

    const { rerender } = render(
      <MemoryRouter>
        <DeliveryNotesTab
          companyId="comp-1"
          mode="venta"
          notes={[pendingAuthNote]}
          orders={[sampleOrder]}
          invoices={[sampleInvoice]}
          products={[sampleProduct]}
          cases={[]}
          banks={[sampleBank]}
          payments={[]}
          currency="VES"
          fiscalConfig={null}
          onRefresh={onRefresh}
          onNotice={onNotice}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText(/Pendiente de autorización/i)).toBeInTheDocument();
    expect(screen.getByText(/Requiere rol autorizado/i)).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /Autorizar y rebajar stock/i }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Confirmar entrega/i })).not.toBeInTheDocument();

    // 2. Perfil supervisor con permiso autorizar_entrega
    useAuth.setState({
      me: {
        id: 'u-sup',
        tenant_id: 't-1',
        email: 'sup@demo.com',
        full_name: 'Supervisor Despacho',
        role_ids: ['r-sup'],
        is_super_admin: false,
        permissions: { pagos: ['leer', 'editar', 'autorizar_entrega'] },
      },
    });
    apiMock.apiPost.mockResolvedValue({
      ...pendingAuthNote,
      estado: 'en_transito',
      autorizada: true,
      afecta_inventario: true,
      autorizado_por_nombre: 'Supervisor Despacho',
    });

    rerender(
      <MemoryRouter>
        <DeliveryNotesTab
          companyId="comp-1"
          mode="venta"
          notes={[pendingAuthNote]}
          orders={[sampleOrder]}
          invoices={[sampleInvoice]}
          products={[sampleProduct]}
          cases={[]}
          banks={[sampleBank]}
          payments={[]}
          currency="VES"
          fiscalConfig={null}
          onRefresh={onRefresh}
          onNotice={onNotice}
        />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole('button', { name: /Autorizar y rebajar stock/i }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/delivery-notes/dn-pending-auth/authorize',
        {},
      ),
    );
    expect(onRefresh).toHaveBeenCalled();
    useAuth.setState({ me: null });
  });
});
