import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { WorkflowStep } from '../../core/ops';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
  apiPut: vi.fn(),
}));

vi.mock('../../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 400;
  },
  ...apiMock,
}));

import {
  WorkflowsPage,
  appendConnectedStep,
  findUnreachableSteps,
} from './WorkflowsPage';

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  apiMock.apiGet.mockImplementation((path: string) => {
    if (path === '/tasks/assignees') return Promise.resolve({ usuarios: [], roles: [] });
    return Promise.resolve([]);
  });
});

describe('WorkflowsPage helpers', () => {
  it('conecta automáticamente la acción principal del paso anterior al agregar un paso nuevo', () => {
    const step1: WorkflowStep = {
      key: 'paso_1',
      nombre: 'Paso 1',
      tipo: 'revision',
      asignacion: { tipo: 'iniciador', id: null },
      sla_horas: 24,
      prioridad: 'media',
      instrucciones: null,
      acciones: [
        {
          key: 'aprobar',
          etiqueta: 'Aprobar',
          destino: '__fin__',
          resultado: 'aprobado',
          requiere_comentario: false,
        },
        {
          key: 'rechazar',
          etiqueta: 'Rechazar',
          destino: '__fin__',
          resultado: 'rechazado',
          requiere_comentario: true,
        },
      ],
    };

    const next = appendConnectedStep([step1]);
    expect(next).toHaveLength(2);
    expect(next[0]!.acciones[0]!.destino).toBe('paso_2');
    expect(next[0]!.acciones[0]!.resultado).toBeNull();
    expect(next[0]!.acciones[1]!.destino).toBe('__fin__');
    expect(next[1]!.key).toBe('paso_2');
    expect(findUnreachableSteps(next, 'paso_1').size).toBe(0);
  });

  it('detecta pasos sin conexión desde el inicio', () => {
    const pasos = appendConnectedStep(appendConnectedStep([]));
    pasos[0]!.acciones[0]!.destino = '__fin__';
    expect([...findUnreachableSteps(pasos, 'paso_1')]).toEqual(['paso_2']);
  });
});

describe('WorkflowsPage UI', () => {
  it('conecta pasos nuevos automáticamente y advierte si un paso queda desconectado', async () => {
    render(
      <MemoryRouter>
        <WorkflowsPage />
      </MemoryRouter>,
    );

    const addBtn = await screen.findByRole('button', { name: /Agregar paso/i });
    fireEvent.click(addBtn);
    expect(screen.getByDisplayValue('Paso 2')).toBeInTheDocument();
    expect(screen.queryByText(/Paso sin conexión desde el inicio/)).toBeNull();

    const destSelects = screen.getAllByLabelText('Lleva a');
    expect((destSelects[0] as HTMLSelectElement).value).toBe('paso_2');

    fireEvent.change(destSelects[0]!, { target: { value: '__fin__' } });
    expect(screen.getByText(/Paso sin conexión desde el inicio/)).toBeInTheDocument();
  });
});
