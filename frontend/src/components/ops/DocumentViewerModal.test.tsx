import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, test, vi } from 'vitest';
import { vigenciaEstado, type ExpiringItem } from '../../core/ops';

const apiMock = vi.hoisted(() => ({
  download: vi.fn(),
  apiGet: vi.fn(),
  apiForm: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

import { DocumentViewerModal, fromDocumentRecord } from './DocumentViewerModal';
import type { DocumentRecord } from '../../core/taxonomy';

const item: ExpiringItem = {
  documento_id: 'doc-1',
  documento_nombre: 'Constancia de RIF',
  file_name: 'rif.png',
  mime_type: 'image/png',
  version: 1,
  categoria_nombre: 'Fiscal',
  caso_id: 'caso-1',
  caso_codigo: 'PROV-001',
  caso_nombre: 'Comercial Oriente',
  fecha_vencimiento: '2026-11-01',
  vencimiento_origen: 'ocr',
  dias_restantes: -5,
  nivel: 'vencido',
  estado_revision: 'aprobado',
  ocr_tipo: 'rif',
  numero_documento: 'J-12345678-9',
  tiene_tarea_abierta: false,
};

beforeEach(() => {
  vi.clearAllMocks();
  globalThis.URL.createObjectURL = vi.fn(() => 'blob:preview');
  globalThis.URL.revokeObjectURL = vi.fn();
  apiMock.download.mockResolvedValue(new Blob(['png'], { type: 'image/png' }));
  apiMock.apiGet.mockResolvedValue([]);
});

test('el estado del panel sale de los días y de la revisión en curso', () => {
  const base = { tiene_tarea_abierta: false, estado_revision: 'pendiente' };
  expect(vigenciaEstado({ ...base, dias_restantes: -1 })).toBe('Vencido');
  expect(vigenciaEstado({ ...base, dias_restantes: 0 })).toBe('Por vencer');
  expect(vigenciaEstado({ ...base, dias_restantes: 30 })).toBe('Por vencer');
  expect(vigenciaEstado({ ...base, dias_restantes: 31 })).toBe('Vigente');
  expect(vigenciaEstado({ ...base, dias_restantes: 90, tiene_tarea_abierta: true })).toBe(
    'En trámite',
  );
  expect(vigenciaEstado({ ...base, dias_restantes: -3, tiene_tarea_abierta: true })).toBe(
    'Vencido',
  );
});

test('muestra la imagen del documento vigente', async () => {
  render(
    <DocumentViewerModal
      item={{ ...item, dias_restantes: 40, nivel: 'vigente' }}
      estado="Vigente"
      pill="ok"
      onClose={() => {}}
      onUpdated={() => {}}
    />,
  );
  const img = await screen.findByRole('img', { name: /Constancia de RIF/ });
  expect(img).toHaveAttribute('src', 'blob:preview');
  expect(apiMock.download).toHaveBeenCalledWith('/documents/doc-1/preview');
  expect(screen.getByRole('button', { name: /Actualizar documento/ })).toBeInTheDocument();
});

test('un documento vencido abre el formulario y sube la nueva versión', async () => {
  const onUpdated = vi.fn();
  apiMock.apiForm.mockResolvedValue({
    version: 2,
    file_name: 'rif-2027.png',
    mime_type: 'image/png',
    fecha_vencimiento: '2027-11-20',
    estado_revision: 'pendiente',
    vencimiento_origen: 'manual',
  });
  render(
    <DocumentViewerModal
      item={item}
      estado="Vencido"
      pill="reject"
      onClose={() => {}}
      onUpdated={onUpdated}
    />,
  );

  const save = screen.getByRole('button', { name: /Guardar nueva versión/ });
  fireEvent.click(save);
  expect(await screen.findByText(/Seleccione el archivo actualizado/)).toBeInTheDocument();

  const file = new File(['png'], 'rif-2027.png', { type: 'image/png' });
  fireEvent.change(screen.getByLabelText('Archivo actualizado'), { target: { files: [file] } });
  fireEvent.change(screen.getByLabelText('Nueva fecha de vencimiento'), {
    target: { value: '2000-01-01' },
  });
  fireEvent.click(save);
  expect(await screen.findByText(/posterior a hoy/)).toBeInTheDocument();
  expect(apiMock.apiForm).not.toHaveBeenCalled();

  fireEvent.change(screen.getByLabelText('Nueva fecha de vencimiento'), {
    target: { value: '2027-11-20' },
  });
  fireEvent.click(save);

  await waitFor(() => expect(onUpdated).toHaveBeenCalled());
  const [path, form] = apiMock.apiForm.mock.calls[0] as [string, FormData];
  expect(path).toBe('/documents/doc-1/replace');
  expect(form.get('fecha_vencimiento')).toBe('2027-11-20');
  expect((form.get('file') as File).name).toBe('rif-2027.png');
  expect(await screen.findByText(/actualizado a la versión 2/)).toBeInTheDocument();
});

test('previsualiza un DocumentRecord PDF sin fecha de vencimiento sin abrir edición', async () => {
  apiMock.download.mockResolvedValue(new Blob(['%PDF-1.4'], { type: 'application/pdf' }));
  const record: DocumentRecord = {
    id: 'doc-pdf-1',
    caso_id: 'caso-9',
    categoria_id: 'cat-1',
    categoria_nombre: 'Contratos',
    caso_codigo: 'CLI-009',
    nombre: 'Contrato marco 2026',
    file_name: 'contrato.pdf',
    mime_type: 'application/pdf',
    size_bytes: 20480,
    datos: {},
    estado_revision: 'aprobado',
    fecha_vencimiento: null,
    version: 3,
    created_by: null,
    created_at: '2026-11-20T10:00:00Z',
    updated_at: '2026-11-20T10:00:00Z',
  };

  render(
    <DocumentViewerModal
      item={fromDocumentRecord(record, 'Empresa Alfa')}
      autoEditOnExpired={false}
      onClose={() => {}}
      onUpdated={() => {}}
    />,
  );

  const iframe = await screen.findByTitle(/Documento Contrato marco 2026/);
  expect(iframe).toHaveAttribute('src', 'blob:preview#navpanes=0&view=FitH');
  expect(apiMock.download).toHaveBeenCalledWith('/documents/doc-pdf-1/preview');
  expect(screen.getByText('Sin vencimiento')).toBeInTheDocument();
  expect(screen.getByText('Aprobado')).toBeInTheDocument();
  expect(screen.getByText('20.0 KB')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Guardar nueva versión/ })).toBeNull();
});
