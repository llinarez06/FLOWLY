import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, expect, test, vi } from 'vitest';
import type { Case, CaseDefinition } from '../../core/taxonomy';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
  apiPatch: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

import { CasesPage } from './CasesPage';

const definitions: CaseDefinition[] = [
  {
    id: 'def-emp',
    nombre: 'Empleado',
    descripcion: 'Expedientes laborales',
    activo: true,
    created_at: '2026-11-20T10:00:00Z',
    updated_at: '2026-11-20T10:00:00Z',
    campos: [{ key: 'cargo', label: 'Cargo', type: 'text', required: false, order: 1 }],
    categorias: [],
  },
];

const cases: Case[] = [
  {
    id: 'caso-emp-1',
    definicion_id: 'def-emp',
    definicion_nombre: 'Empleado',
    codigo: 'EMP-001',
    nombre: 'Ana Pérez',
    datos: { cargo: 'Analista' },
    activa: true,
    created_at: '2026-11-20T10:00:00Z',
    updated_at: '2026-11-20T10:00:00Z',
  },
];

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.apiGet.mockImplementation((path: string) => {
    if (path === '/case-definitions') return Promise.resolve(definitions);
    if (path === '/cases') return Promise.resolve(cases);
    return Promise.resolve([]);
  });
  apiMock.apiPatch.mockResolvedValue({ ...cases[0], nombre: 'Ana María Pérez' });
});

test('permite editar un expediente desde Recursos humanos y Casos y expedientes', async () => {
  render(
    <MemoryRouter>
      <CasesPage presetDefinitionName="Empleado" title="Recursos humanos" />
    </MemoryRouter>,
  );

  const editBtn = await screen.findByRole('button', { name: /Editar/i });
  fireEvent.click(editBtn);

  const nameInput = screen.getByLabelText('Nombre del expediente');
  fireEvent.change(nameInput, { target: { value: 'Ana María Pérez' } });

  const cargoInput = screen.getByLabelText('Cargo');
  fireEvent.change(cargoInput, { target: { value: 'Coordinadora' } });

  fireEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }));

  await waitFor(() =>
    expect(apiMock.apiPatch).toHaveBeenCalledWith('/cases/caso-emp-1', {
      nombre: 'Ana María Pérez',
      activa: true,
      datos: { cargo: 'Coordinadora' },
    }),
  );
});
