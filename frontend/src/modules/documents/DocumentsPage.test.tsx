import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, expect, test, vi } from 'vitest';
import type { DocumentRecord } from '../../core/taxonomy';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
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

import { DocumentsPage } from './DocumentsPage';

const doc: DocumentRecord = {
  id: 'doc-10',
  caso_id: 'caso-1',
  categoria_id: 'cat-1',
  categoria_nombre: 'Identidad',
  caso_codigo: 'EMP-001',
  nombre: 'Cédula de identidad',
  file_name: 'cedula.png',
  mime_type: 'image/png',
  size_bytes: 15360,
  datos: {},
  estado_revision: 'pendiente',
  fecha_vencimiento: null,
  version: 1,
  created_by: null,
  created_at: '2026-11-25T12:00:00Z',
  updated_at: '2026-11-25T12:00:00Z',
};

beforeEach(() => {
  vi.clearAllMocks();
  globalThis.URL.createObjectURL = vi.fn(() => 'blob:doc-preview');
  globalThis.URL.revokeObjectURL = vi.fn();
  apiMock.apiGet.mockImplementation((path: string) => {
    if (path === '/documents') return Promise.resolve([doc]);
    return Promise.resolve([]);
  });
  apiMock.download.mockResolvedValue(new Blob(['png'], { type: 'image/png' }));
});

test('abre el pop-up de previsualización en Documentos sin descargar el archivo', async () => {
  render(
    <MemoryRouter>
      <DocumentsPage />
    </MemoryRouter>,
  );

  const viewBtn = await screen.findByRole('button', { name: 'Ver Cédula de identidad' });
  fireEvent.click(viewBtn);

  const img = await screen.findByRole('img', { name: /Cédula de identidad/ });
  expect(img).toHaveAttribute('src', 'blob:doc-preview');
  expect(apiMock.download).toHaveBeenCalledWith('/documents/doc-10/preview');
  expect(apiMock.download).not.toHaveBeenCalledWith('/documents/doc-10/download');
});
