import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, expect, test, vi } from 'vitest';
import type { CaseDetail, DocumentRecord } from '../../core/taxonomy';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
  apiPatch: vi.fn(),
  apiDelete: vi.fn(),
  apiForm: vi.fn(),
  download: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

import { CaseDetailPage } from './CaseDetailPage';

const detail: CaseDetail = {
  id: 'caso-1',
  definicion_id: 'def-1',
  definicion_nombre: 'Empleado',
  codigo: 'EMP-001',
  nombre: 'Ana Pérez',
  datos: {},
  activa: true,
  created_at: '2026-11-20T10:00:00Z',
  updated_at: '2026-11-20T10:00:00Z',
  campos_definicion: [],
  categorias: [
    {
      id: 'cat-1',
      definicion_id: 'def-1',
      nombre: 'Documentos laborales',
      descripcion: 'Contratos y constancias',
      campos: [],
      orden: 0,
      created_at: '2026-11-20T10:00:00Z',
      updated_at: '2026-11-20T10:00:00Z',
    },
  ],
};

const doc: DocumentRecord = {
  id: 'doc-22',
  caso_id: 'caso-1',
  categoria_id: 'cat-1',
  categoria_nombre: 'Documentos laborales',
  caso_codigo: 'EMP-001',
  nombre: 'Contrato laboral',
  file_name: 'contrato.pdf',
  mime_type: 'application/pdf',
  size_bytes: 51200,
  datos: {},
  estado_revision: 'aprobado',
  fecha_vencimiento: null,
  version: 2,
  created_by: null,
  created_at: '2026-11-21T10:00:00Z',
  updated_at: '2026-11-21T10:00:00Z',
};

beforeEach(() => {
  vi.clearAllMocks();
  globalThis.URL.createObjectURL = vi.fn(() => 'blob:case-preview');
  globalThis.URL.revokeObjectURL = vi.fn();
  apiMock.apiGet.mockImplementation((path: string) => {
    if (path === '/cases/caso-1') return Promise.resolve(detail);
    if (path === '/cases/caso-1/documents') return Promise.resolve([doc]);
    return Promise.resolve([]);
  });
  apiMock.download.mockResolvedValue(new Blob(['%PDF-1.4'], { type: 'application/pdf' }));
});

test('abre el pop-up de previsualización desde una categoría del caso sin descargar', async () => {
  render(
    <MemoryRouter initialEntries={['/cases/caso-1']}>
      <Routes>
        <Route path="/cases/:id" element={<CaseDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );

  const viewBtn = await screen.findByRole('button', { name: /Ver$/ });
  fireEvent.click(viewBtn);

  const iframe = await screen.findByTitle(/Documento Contrato laboral/);
  expect(iframe).toHaveAttribute('src', 'blob:case-preview#navpanes=0&view=FitH');
  expect(apiMock.download).toHaveBeenCalledWith('/documents/doc-22/preview');
  expect(apiMock.download).not.toHaveBeenCalledWith('/documents/doc-22/download');
});

test('muestra resultado de OCR y errores dentro del panel de carga', async () => {
  apiMock.apiForm.mockResolvedValueOnce({
    tipo: 'cedula',
    numero: 'V-25.869.858',
    fecha_expedicion: '2019-10-18',
    fecha_vencimiento: '2029-10-31',
    confianza: 'alta',
    fechas_detectadas: ['1998-06-24', '2019-10-18', '2029-10-31'],
    advertencias: [],
    metodo: 'ocr',
  });

  render(
    <MemoryRouter initialEntries={['/cases/caso-1']}>
      <Routes>
        <Route path="/cases/:id" element={<CaseDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );

  fireEvent.click(await screen.findByRole('button', { name: /Cargar documento/i }));
  fireEvent.click(screen.getByRole('button', { name: /Leer cédula \/ RIF con OCR/i }));
  expect(screen.getByText(/Selecciona primero el archivo/i)).toBeInTheDocument();

  const file = new File(['jpg'], 'cedula.jpg', { type: 'image/jpeg' });
  fireEvent.change(screen.getByLabelText('Archivo'), { target: { files: [file] } });
  fireEvent.click(screen.getByRole('button', { name: /Leer cédula \/ RIF con OCR/i }));

  expect(await screen.findByText(/V-25\.869\.858/)).toBeInTheDocument();
  expect((screen.getByLabelText('Fecha de vencimiento') as HTMLInputElement).value).toBe(
    '2029-10-31',
  );
});

test('permite editar nombre, vencimiento y metadata de un documento en una categoría', async () => {
  apiMock.apiPatch.mockResolvedValue({ ...doc, nombre: 'Contrato laboral 2026' });

  render(
    <MemoryRouter initialEntries={['/cases/caso-1']}>
      <Routes>
        <Route path="/cases/:id" element={<CaseDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );

  const editBtn = await screen.findByTitle('Editar nombre, vencimiento y metadata');
  fireEvent.click(editBtn);

  fireEvent.change(screen.getByLabelText('Nombre visible'), {
    target: { value: 'Contrato laboral 2026' },
  });
  fireEvent.change(screen.getByLabelText('Fecha de vencimiento'), {
    target: { value: '2028-12-31' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }));

  await waitFor(() =>
    expect(apiMock.apiPatch).toHaveBeenCalledWith('/documents/doc-22', {
      nombre: 'Contrato laboral 2026',
      fecha_vencimiento: '2028-12-31',
      datos: {},
    }),
  );
});
