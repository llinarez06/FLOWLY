import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { EmailAutomationTab } from './EmailAutomationTab';
import * as api from '../../core/api';

vi.mock('../../core/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../core/api')>();
  return {
    ...actual,
    apiGet: vi.fn(),
    apiPost: vi.fn(),
    apiPut: vi.fn(),
  };
});

describe('EmailAutomationTab', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('permite configurar SMTP, activar una plantilla de tesorería y previsualizar el correo', async () => {
    const smtp = {
      activo: false,
      host: '',
      port: 587,
      username: '',
      has_password: false,
      use_tls: true,
      use_ssl: false,
      from_email: '',
      from_name: 'Flowly · Tesorería',
      reply_to: '',
      updated_at: null,
    };
    const rules = [
      {
        id: 'r-1',
        proceso: 'orden_compra',
        nombre: 'Orden de compra creada',
        activo: false,
        asunto: 'Nueva Orden de Compra {{codigo}} — {{empresa}}',
        cuerpo: 'Estimado {{contraparte}}, total {{moneda}} {{total}}.',
        enviar_a_contraparte: true,
        copia_emails: '',
        adjuntar_pdf: false,
        updated_at: '2026-12-13T00:00:00Z',
      },
      {
        id: 'r-2',
        proceso: 'factura_venta',
        nombre: 'Facturación fiscal emitida (venta)',
        activo: false,
        asunto: 'Factura Fiscal {{codigo}} — {{empresa}}',
        cuerpo: 'Adjuntamos su factura {{codigo}}.',
        enviar_a_contraparte: true,
        copia_emails: '',
        adjuntar_pdf: true,
        updated_at: '2026-12-13T00:00:00Z',
      },
    ];

    vi.mocked(api.apiGet).mockImplementation(async (path: string) => {
      if (path === '/workflows/email/config') return smtp;
      if (path === '/workflows/email/rules') return rules;
      if (path === '/workflows/email/variables')
        return [
          { key: 'codigo', label: 'Código' },
          { key: 'empresa', label: 'Empresa' },
        ];
      if (path === '/workflows/email/logs') return [];
      return [];
    });

    vi.mocked(api.apiPut).mockImplementation(async (path: string, body: unknown) => {
      if (path === '/workflows/email/config') {
        return { ...(body as object), has_password: true, updated_at: '2026-12-13T00:00:00Z' };
      }
      return { ...rules[0]!, ...(body as object) };
    });

    vi.mocked(api.apiPost).mockResolvedValue({
      asunto: 'Nueva Orden de Compra OC-00014 — Mi Empresa Demo C.A.',
      cuerpo_texto: 'Estimado Distribuidora Proveedor Alfa C.A., total VES 14.500,00.',
    });

    render(<EmailAutomationTab />);

    expect(await screen.findByText('Servidor de correo automático (SMTP)')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Servidor SMTP \(Host\)/i), {
      target: { value: 'smtp.gmail.com' },
    });
    fireEvent.change(screen.getByLabelText(/Correo remitente/i), {
      target: { value: 'tesoreria@miempresa.com' },
    });
    fireEvent.click(screen.getByLabelText(/Activar envío automático/i));
    fireEvent.click(screen.getByRole('button', { name: /Guardar SMTP/i }));

    await waitFor(() =>
      expect(api.apiPut).toHaveBeenCalledWith(
        '/workflows/email/config',
        expect.objectContaining({
          activo: true,
          host: 'smtp.gmail.com',
          from_email: 'tesoreria@miempresa.com',
        }),
      ),
    );

    fireEvent.click(screen.getByLabelText(/Notificación activa/i));
    fireEvent.change(screen.getByLabelText(/Correos en copia/i), {
      target: { value: 'compras@miempresa.com' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Vista previa/i }));
    expect(await screen.findByText(/OC-00014/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Guardar plantilla/i }));
    await waitFor(() =>
      expect(api.apiPut).toHaveBeenCalledWith(
        '/workflows/email/rules/orden_compra',
        expect.objectContaining({
          activo: true,
          copia_emails: 'compras@miempresa.com',
        }),
      ),
    );
  });
});
