import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
  apiPatch: vi.fn(),
  apiPut: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

import { PaymentsPage } from './PaymentsPage';

const MOCK_SUMMARY = {
  moneda: 'VES',
  cxp_pendiente: '1160.00',
  cxp_facturas_abiertas: 1,
  cxc_pendiente: '0.00',
  cxc_facturas_abiertas: 0,
  inventario_valor: '14000.00',
  inventario_productos: 1,
  inventario_stock_bajo: 0,
  saldo_bancos_caja: '25000.00',
  ordenes_compra_pendientes: 0,
  ordenes_venta_pendientes: 0,
  asientos_total: 2,
  presupuesto_asignado: '15000.00',
  presupuesto_ejecutado: '0.00',
  presupuesto_disponible: '15000.00',
  bancos_activos: 1,
};

const MOCK_ACCOUNTS = [
  {
    id: 'acc-bank',
    codigo: '1.1.02',
    nombre: 'Bancos Nacionales',
    tipo: 'activo',
    naturaleza: 'deudora',
    es_banco_caja: true,
    moneda: 'VES',
    activa: true,
    debe_total: '25000.00',
    haber_total: '0.00',
    saldo: '25000.00',
  },
  {
    id: 'acc-cxp',
    codigo: '2.1.01',
    nombre: 'Cuentas por Pagar Proveedores',
    tipo: 'pasivo',
    naturaleza: 'acreedora',
    es_banco_caja: false,
    moneda: 'VES',
    activa: true,
    debe_total: '0.00',
    haber_total: '1160.00',
    saldo: '1160.00',
  },
];

const MOCK_COMPANIES = [
  {
    id: 'comp-1',
    nombre: 'BitConsulting Demo, C.A.',
    rif: 'J-40123456-7',
    direccion_fiscal: 'Caracas, Venezuela',
    telefono: '+58 212 555-0100',
    correo: 'admin@bitconsulting.com',
    moneda: 'VES',
    activa: true,
    created_at: '2026-12-01T10:00:00Z',
  },
  {
    id: 'comp-2',
    nombre: 'Distribuidora Norte, C.A.',
    rif: 'J-50998877-1',
    direccion_fiscal: 'Valencia, Carabobo',
    telefono: '+58 241 555-0200',
    correo: 'finanzas@norte.com',
    moneda: 'USD',
    activa: true,
    created_at: '2026-12-02T10:00:00Z',
  },
];

const MOCK_SUMMARY_COMP2 = {
  ...MOCK_SUMMARY,
  moneda: 'USD',
  cxp_pendiente: '0.00',
  cxp_facturas_abiertas: 0,
  cxc_pendiente: '320.00',
  cxc_facturas_abiertas: 1,
  inventario_valor: '500.00',
  inventario_productos: 1,
  saldo_bancos_caja: '4500.00',
};

const MOCK_PRODUCTS_COMP2 = [
  {
    id: 'prod-2',
    sku: 'NOR-001',
    nombre: 'Servidor Rack Empresa 2',
    descripcion: 'Equipo exclusivo empresa 2',
    categoria: 'Infraestructura',
    unidad: 'unidad',
    stock_actual: '4.000',
    stock_minimo: '1.000',
    costo_unitario: '125.00',
    precio_venta: '210.00',
    aplica_iva: true,
    activo: true,
    created_at: '2026-12-02T10:00:00Z',
    updated_at: '2026-12-02T10:00:00Z',
  },
];

const MOCK_BANKS = [
  {
    id: 'bank-1',
    empresa_id: 'comp-1',
    empresa_nombre: 'BitConsulting Demo, C.A.',
    cuenta_contable_id: 'acc-bank',
    cuenta_contable_codigo: '1.1.02',
    cuenta_contable_nombre: 'Bancos Nacionales',
    banco_nombre: 'Banesco · Cuenta Corriente',
    numero_cuenta: '0134-0012-34-0001234567',
    tipo_cuenta: 'corriente',
    titular: 'BitConsulting Demo, C.A.',
    moneda: 'VES',
    saldo_inicial: '25000.00',
    saldo_actual: '25000.00',
    activa: true,
    created_at: '2026-12-01T10:00:00Z',
  },
];

const MOCK_BUDGETS = [
  {
    id: 'bud-1',
    empresa_id: 'comp-1',
    empresa_nombre: 'BitConsulting Demo, C.A.',
    empresa_rif: 'J-40123456-7',
    nombre: 'Presupuesto Proveedores 2026-12',
    periodo: '2026-12',
    categoria: 'Inventario y proveedores',
    moneda: 'VES',
    monto_asignado: '15000.00',
    monto_ejecutado: '0.00',
    monto_disponible: '15000.00',
    porcentaje_ejecutado: 0,
    fecha_inicio: '2026-12-01',
    fecha_fin: '2026-12-31',
    estado: 'activo',
    notas: null,
    created_at: '2026-12-01T10:00:00Z',
  },
];

const MOCK_PRODUCTS = [
  {
    id: 'prod-1',
    sku: 'PRD-001',
    nombre: 'Laptop Corporativa 14"',
    descripcion: 'Equipo oficina',
    categoria: 'Tecnología',
    unidad: 'unidad',
    stock_actual: '10.000',
    stock_minimo: '2.000',
    costo_unitario: '450.00',
    precio_venta: '650.00',
    aplica_iva: true,
    activo: true,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
  },
];

const MOCK_FISCAL_CONFIG = {
  id: 'cfg-1',
  razon_social: 'Flowly Demo C.A.',
  rif: 'J-40123456-7',
  direccion_fiscal: 'Caracas, Venezuela',
  telefono: '+58 212 555-0100',
  prefijo_factura: 'FAC',
  serie_control: '00',
  siguiente_numero: 1,
  siguiente_control: 1,
  alicuota_iva: '16.00',
  moneda_defecto: 'VES',
  pie_legal: 'Documento fiscal emitido conforme a normativa vigente.',
  campos_dinamicos: [
    {
      key: 'condicion_pago',
      label: 'Condición de pago',
      type: 'text',
      required: false,
      default_value: 'Contado',
    },
  ],
};

const MOCK_INVOICES = [
  {
    id: 'inv-compra-1',
    modo: 'compra',
    orden_id: 'ord-1',
    caso_id: null,
    numero_factura: 'F-PROV-001',
    numero_control: '00-000010',
    fecha_emision: '2026-12-01',
    fecha_vencimiento: '2026-12-16',
    emisor_nombre: 'Proveedor Alfa C.A.',
    emisor_rif: 'J-30111222-3',
    emisor_direccion: '',
    receptor_nombre: 'Flowly Demo C.A.',
    receptor_rif: 'J-40123456-7',
    receptor_direccion: 'Caracas',
    moneda: 'VES',
    alicuota_iva: '16.00',
    subtotal_gravado: '1000.00',
    subtotal_exento: '0.00',
    monto_iva: '160.00',
    total: '1160.00',
    saldo_pendiente: '1160.00',
    estado_pago: 'pendiente',
    items: [],
    campos_dinamicos: {},
    pie_legal: '',
    created_at: '2026-12-01T12:00:00Z',
  },
];

const MOCK_CASES = [
  {
    id: 'case-prov-1',
    definicion_id: 'def-prov',
    definicion_nombre: 'Proveedor',
    codigo: 'PROV-001',
    nombre: 'Distribuidora Proveedor C.A.',
    datos: { rif: 'J-40998877-6' },
    activa: true,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
  },
];

const MOCK_CASE_DEFS = [
  {
    id: 'def-prov',
    nombre: 'Proveedor',
    descripcion: 'Expedientes de proveedores',
    campos: [],
    activo: true,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    categorias: [
      {
        id: 'cat-fac',
        definicion_id: 'def-prov',
        nombre: 'Facturas fiscales',
        descripcion: 'Facturas del proveedor',
        campos: [],
        orden: 0,
        guardar_factura_proveedor: true,
        created_at: '2026-12-01T10:00:00Z',
        updated_at: '2026-12-01T10:00:00Z',
      },
    ],
  },
];

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  apiMock.apiGet.mockImplementation((path: string) => {
    const isComp2 = path.includes('empresa_id=comp-2');
    if (path === '/treasury/companies') return Promise.resolve(MOCK_COMPANIES);
    if (path.startsWith('/treasury/summary')) {
      return Promise.resolve(isComp2 ? MOCK_SUMMARY_COMP2 : MOCK_SUMMARY);
    }
    if (path.startsWith('/treasury/accounts')) return Promise.resolve(MOCK_ACCOUNTS);
    if (path.startsWith('/treasury/mappings')) return Promise.resolve([]);
    if (path.startsWith('/treasury/fiscal-config')) return Promise.resolve(MOCK_FISCAL_CONFIG);
    if (path.startsWith('/treasury/products')) {
      return Promise.resolve(isComp2 ? MOCK_PRODUCTS_COMP2 : MOCK_PRODUCTS);
    }
    if (path.startsWith('/treasury/inventory/movements')) return Promise.resolve([]);
    if (path.startsWith('/treasury/orders')) return Promise.resolve([]);
    if (path.startsWith('/treasury/invoices')) {
      return Promise.resolve(isComp2 ? [] : MOCK_INVOICES);
    }
    if (path.startsWith('/treasury/payments')) return Promise.resolve([]);
    if (path.startsWith('/treasury/journal')) return Promise.resolve([]);
    if (path.startsWith('/treasury/banks')) return Promise.resolve(isComp2 ? [] : MOCK_BANKS);
    if (path.startsWith('/treasury/bank-movements')) return Promise.resolve([]);
    if (path.startsWith('/treasury/budgets')) return Promise.resolve(isComp2 ? [] : MOCK_BUDGETS);
    if (path.startsWith('/treasury/delivery-notes')) return Promise.resolve([]);
    if (path === '/cases') return Promise.resolve(MOCK_CASES);
    if (path === '/case-definitions') return Promise.resolve(MOCK_CASE_DEFS);
    return Promise.resolve([]);
  });
});

function renderPayments() {
  return render(
    <MemoryRouter>
      <PaymentsPage />
    </MemoryRouter>,
  );
}

describe('PaymentsPage', () => {
  it('permite alternar entre Modo Compra y Modo Venta y crear una venta con facturación inmediata', async () => {
    apiMock.apiPost.mockResolvedValue({
      id: 'ord-venta-1',
      modo: 'venta',
      codigo: 'OV-00001',
      estado: 'facturada',
      total: '754.00',
    });

    renderPayments();

    expect(await screen.findByText('Pagos y tesorería')).toBeInTheDocument();
    expect(screen.getByText('Cuentas por pagar')).toBeInTheDocument();
    expect(screen.getByText('Valor en inventario')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Modo Venta/i }));
    expect(screen.getByRole('heading', { name: 'Órdenes de Compra y Venta' })).toBeInTheDocument();

    fireEvent.click(
      screen.getAllByRole('button', { name: /Crear Orden de compra o venta/i })[0]!,
    );
    fireEvent.change(screen.getByLabelText(/Expediente de proveedor/i), {
      target: { value: 'case-prov-1' },
    });
    expect(screen.getByText(/el PDF se guardará automáticamente/i)).toBeInTheDocument();
    expect(screen.getByText(/se emite automáticamente la factura fiscal/i)).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole('button', { name: /Generar orden, factura y nota de entrega/i }),
    );

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/orders?empresa_id=comp-1',
        expect.objectContaining({
          modo: 'venta',
          caso_id: 'case-prov-1',
          contraparte_nombre: 'Distribuidora Proveedor C.A.',
          contraparte_rif: 'J-40998877-6',
          facturar_inmediato: true,
          items: [
            expect.objectContaining({
              producto_id: 'prod-1',
              cantidad: 1,
            }),
          ],
        }),
      ),
    );
  });

  it('permite cargar un pago a proveedor afectando banco y presupuesto de empresa', async () => {
    apiMock.apiPost.mockResolvedValue({
      id: 'pay-1',
      tipo: 'pago_proveedor',
      factura_id: 'inv-compra-1',
      numero_factura: 'F-PROV-001',
      contraparte_nombre: 'Proveedor Alfa C.A.',
      cuenta_banco_id: 'acc-bank',
      cuenta_banco_codigo: '1.1.02',
      cuenta_banco_nombre: 'Bancos Nacionales',
      presupuesto_id: 'bud-1',
      presupuesto_nombre: 'Presupuesto Proveedores 2026-12',
      fecha_pago: '2026-12-02',
      monto: '1160.00',
      metodo: 'transferencia',
      referencia: 'TRF-5501',
      notas: null,
      asiento_id: 'entry-1',
      created_at: '2026-12-02T14:00:00Z',
    });

    renderPayments();

    await screen.findByText('Pagos y tesorería');
    fireEvent.click(screen.getByRole('tab', { name: /CxP y Pagos/i }));

    expect(await screen.findByText('F-PROV-001')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Cargar pago/i }));

    fireEvent.change(screen.getByLabelText(/Presupuesto de empresa a afectar/i), {
      target: { value: 'bud-1' },
    });
    fireEvent.change(screen.getByLabelText(/Método de pago/i), {
      target: { value: 'zelle' },
    });
    fireEvent.change(screen.getByLabelText(/Número de referencia/i), {
      target: { value: 'ZELLE-5501' },
    });
    fireEvent.change(screen.getByLabelText(/Datos de pago del proveedor/i), {
      target: { value: 'pagos@proveedor-alfa.com' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Confirmar pago a proveedor/i }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/payments',
        expect.objectContaining({
          factura_id: 'inv-compra-1',
          cuenta_banco_id: 'acc-bank',
          presupuesto_id: 'bud-1',
          monto: 1160,
          metodo: 'zelle',
          banco_nombre: 'Zelle',
          proveedor_nombre: 'Proveedor Alfa C.A.',
          proveedor_datos: 'pagos@proveedor-alfa.com',
          referencia: 'ZELLE-5501',
        }),
      ),
    );
  });

  it('permite gestionar presupuestos de empresas y manejo de bancos desde los submódulos', async () => {
    apiMock.apiPost.mockResolvedValue({
      id: 'bud-2',
      empresa_id: 'comp-1',
      empresa_nombre: 'BitConsulting Demo, C.A.',
      nombre: 'Presupuesto Q1 2027',
      moneda: 'VES',
      monto_asignado: '12000.00',
    });

    renderPayments();
    await screen.findByText('Pagos y tesorería');

    // Submódulo Presupuestos
    fireEvent.click(screen.getByRole('tab', { name: /Presupuestos/i }));
    expect(
      await screen.findByText('Presupuesto de empresas para pago a proveedores'),
    ).toBeInTheDocument();
    expect(screen.getByText('Presupuesto Proveedores 2026-12')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Cargar presupuesto/i }));
    fireEvent.change(screen.getByLabelText(/Nombre de la partida/i), {
      target: { value: 'Presupuesto Q1 2027' },
    });
    fireEvent.change(screen.getByLabelText(/Monto asignado/i), {
      target: { value: '12000' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Guardar presupuesto/i }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/budgets',
        expect.objectContaining({
          empresa_id: 'comp-1',
          nombre: 'Presupuesto Q1 2027',
          monto_asignado: 12000,
        }),
      ),
    );

    // Submódulo Bancos
    fireEvent.click(screen.getByRole('tab', { name: /Bancos/i }));
    expect(await screen.findByText('Manejo de bancos y cajas')).toBeInTheDocument();
    expect(screen.getByText('Banesco · Cuenta Corriente')).toBeInTheDocument();

    // Inventario, Facturación fiscal y Contabilidad
    fireEvent.click(screen.getByRole('tab', { name: /Inventario/i }));
    expect(await screen.findByText('Laptop Corporativa 14"')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: /Facturación fiscal/i }));
    expect(
      await screen.findByText('Constructor dinámico de facturación fiscal'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: /Notas de entrega/i }));
    expect(await screen.findByRole('button', { name: /Nueva nota de entrega/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: /Contabilidad y mapeo/i }));
    expect(await screen.findByText('Bancos Nacionales')).toBeInTheDocument();
  });

  it('permite cambiar la empresa activa y recarga todos los datos filtrados por empresa_id', async () => {
    renderPayments();
    await screen.findByText('Pagos y tesorería');

    const selector = await screen.findByLabelText('Empresa activa');
    expect(selector).toHaveValue('comp-1');

    fireEvent.change(selector, { target: { value: 'comp-2' } });

    await waitFor(() =>
      expect(apiMock.apiGet).toHaveBeenCalledWith('/treasury/summary?empresa_id=comp-2'),
    );
    expect(apiMock.apiGet).toHaveBeenCalledWith('/treasury/products?empresa_id=comp-2');

    fireEvent.click(screen.getByRole('tab', { name: /Inventario/i }));
    expect(await screen.findByText('Servidor Rack Empresa 2')).toBeInTheDocument();
    expect(screen.queryByText('Laptop Corporativa 14"')).not.toBeInTheDocument();
  });

  it('crea orden de venta a crédito con inicial y cuotas y gestiona el cobro en CxC', async () => {
    const creditInvoice = {
      id: 'inv-venta-1',
      modo: 'venta',
      orden_id: 'ord-venta-1',
      orden_codigo: 'OV-0001',
      caso_id: null,
      numero_factura: '00-000010',
      numero_control: '00-000010',
      fecha_emision: '2026-12-14',
      fecha_vencimiento: '2027-03-14',
      emisor_nombre: 'BitConsulting Demo, C.A.',
      emisor_rif: 'J-40123456-7',
      emisor_direccion: 'Caracas',
      receptor_nombre: 'Cliente Crédito S.A.',
      receptor_rif: 'J-33333333-3',
      receptor_direccion: 'Av. Bolívar',
      moneda: 'VES',
      alicuota_iva: '16.00',
      subtotal_gravado: '1000.00',
      subtotal_exento: '0.00',
      monto_iva: '160.00',
      total: '1160.00',
      saldo_pendiente: '1160.00',
      estado_pago: 'pendiente',
      condicion_pago: 'credito',
      cantidad_cuotas: 3,
      porcentaje_pago_inicial: '25.00',
      monto_pago_inicial: '290.00',
      plan_cuotas: [
        {
          numero: 0,
          etiqueta: 'Pago inicial (25%)',
          fecha_vencimiento: '2026-12-14',
          monto: '290.00',
          monto_pagado: '0.00',
          saldo_pendiente: '290.00',
          estado: 'pendiente',
        },
        {
          numero: 1,
          etiqueta: 'Cuota 1 de 3',
          fecha_vencimiento: '2027-01-13',
          monto: '290.00',
          monto_pagado: '0.00',
          saldo_pendiente: '290.00',
          estado: 'pendiente',
        },
      ],
      items: [],
      campos_dinamicos: {},
      pie_legal: '',
      created_at: '2026-12-14T10:00:00Z',
    };

    const baseImpl = apiMock.apiGet.getMockImplementation();
    apiMock.apiGet.mockImplementation((path: string) => {
      if (path.startsWith('/treasury/invoices')) return Promise.resolve([creditInvoice]);
      return baseImpl ? baseImpl(path) : Promise.resolve([]);
    });

    apiMock.apiPost.mockImplementation((path: string) => {
      if (path.startsWith('/treasury/orders')) {
        return Promise.resolve({
          id: 'ord-venta-1',
          modo: 'venta',
          codigo: 'OV-0001',
          estado: 'facturada',
          condicion_pago: 'credito',
          cantidad_cuotas: 3,
          porcentaje_pago_inicial: '25.00',
          monto_pago_inicial: '290.00',
          factura_id: 'inv-venta-1',
          numero_factura: '00-000010',
          nota_entrega_id: 'dn-venta-1',
          numero_nota_entrega: 'NE-000001',
          nota_entrega_autorizada: false,
        });
      }
      return Promise.resolve({
        id: 'pay-cxc-1',
        tipo: 'cobro_cliente',
        factura_id: 'inv-venta-1',
        orden_codigo: 'OV-0001',
        numero_factura: '00-000010',
        cuota_numero: 0,
        etiqueta_cuota: 'Pago inicial',
        monto: '290.00',
      });
    });

    renderPayments();
    await screen.findByText('Pagos y tesorería');

    // Cambiar a modo Venta y abrir modal de nueva orden
    fireEvent.click(screen.getByRole('button', { name: /Modo Venta/i }));
    fireEvent.click(
      screen.getAllByRole('button', { name: /Crear Orden de compra o venta/i })[0]!,
    );

    fireEvent.change(screen.getByLabelText(/Nombre del cliente/i), {
      target: { value: 'Cliente Crédito S.A.' },
    });
    fireEvent.change(screen.getByLabelText(/Método de pago de la venta/i), {
      target: { value: 'credito' },
    });
    fireEvent.change(screen.getByLabelText(/Porcentaje de pago inicial/i), {
      target: { value: '25' },
    });
    fireEvent.change(screen.getByLabelText(/Cantidad de cuotas/i), {
      target: { value: '3' },
    });

    fireEvent.click(
      screen.getByRole('button', { name: /Generar orden, factura y nota de entrega/i }),
    );

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/orders?empresa_id=comp-1',
        expect.objectContaining({
          modo: 'venta',
          facturar_inmediato: true,
          condicion_pago: 'credito',
          cantidad_cuotas: 3,
          porcentaje_pago_inicial: 25,
        }),
      ),
    );

    // Cerrar visor de factura si se abrió automáticamente y gestionar cobro en CxC
    const closeBtns = screen.queryAllByRole('button', { name: /^Cerrar$/i });
    if (closeBtns.length > 0) fireEvent.click(closeBtns[0]);

    fireEvent.click(screen.getByRole('tab', { name: /CxC y Cobros/i }));
    expect(await screen.findByText(/Orden: OV-0001/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Registrar cobro/i }));
    expect(await screen.findByText(/Pago inicial \(25%\)/i)).toBeInTheDocument();

    const amountInput = screen.getByLabelText(/Monto \*/i) as HTMLInputElement;
    expect(amountInput.value).toBe('290');

    fireEvent.click(screen.getByRole('button', { name: /Confirmar cobro/i }));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith(
        '/treasury/payments',
        expect.objectContaining({
          factura_id: 'inv-venta-1',
          cuota_numero: 0,
          monto: 290,
        }),
      ),
    );
  });

  it('carga de forma diferida por pestaña sin disparar endpoints de contabilidad o bancos al abrir Órdenes', async () => {
    renderPayments();
    await screen.findByText('Pagos y tesorería');

    const initialCalls = apiMock.apiGet.mock.calls.map(([p]) => String(p));
    expect(initialCalls.some((p) => p.startsWith('/treasury/summary'))).toBe(true);
    expect(initialCalls.some((p) => p.startsWith('/treasury/journal'))).toBe(false);
    expect(initialCalls.some((p) => p.startsWith('/treasury/bank-movements'))).toBe(false);
    expect(initialCalls.some((p) => p.startsWith('/treasury/delivery-notes'))).toBe(false);

    fireEvent.click(screen.getByRole('tab', { name: /Contabilidad y mapeo/i }));
    await waitFor(() =>
      expect(apiMock.apiGet).toHaveBeenCalledWith(
        '/treasury/journal?limit=100&empresa_id=comp-1',
      ),
    );
  });
});
