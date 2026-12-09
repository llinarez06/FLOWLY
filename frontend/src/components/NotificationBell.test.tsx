import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAuth } from '../core/auth';
import { NotificationBell, type NotificationsResponse } from './NotificationBell';

const apiMock = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
}));

vi.mock('../core/api', () => ({
  ...apiMock,
}));

const SAMPLE: NotificationsResponse = {
  unread_total: 3,
  total: 3,
  resumen: {
    tareas_pendientes: 1,
    documentos_vencidos: 1,
    ordenes_compra: 0,
    cxp_pagos: 0,
    inventario_bajo: 1,
    notas_entrega: 0,
    documento_cargado: 0,
    caso_creado: 0,
  },
  items: [
    {
      key: 'doc_exp:1:2026-12-01',
      categoria: 'documentos_vencidos',
      modulo: 'alertas',
      severidad: 'critical',
      titulo: 'Documento vencido: RIF',
      mensaje: 'PROV-001 · venció hace 8 día(s)',
      ruta: '/cases/c-1',
      leida: false,
      actor_nombre: '',
      created_at: new Date().toISOString(),
    },
    {
      key: 'task:1',
      categoria: 'tareas_pendientes',
      modulo: 'tareas',
      severidad: 'warning',
      titulo: 'Tarea pendiente: Revisar contrato',
      mensaje: 'Asignada a ti (alta)',
      ruta: '/tasks',
      leida: false,
      actor_nombre: '',
      created_at: new Date().toISOString(),
    },
    {
      key: 'stock:1:2',
      categoria: 'inventario_bajo',
      modulo: 'pagos',
      severidad: 'warning',
      titulo: 'Bajo stock: Papel Carta',
      mensaje: 'SKU PAP-001 · actual 2 und (mínimo 5)',
      ruta: '/payments',
      leida: false,
      actor_nombre: '',
      created_at: new Date().toISOString(),
    },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  useAuth.setState({ accessToken: 'tok-1', booted: true });
  apiMock.apiGet.mockResolvedValue(SAMPLE);
  apiMock.apiPost.mockResolvedValue({ unread_total: 0, marked: 3 });
});

describe('NotificationBell', () => {
  it('muestra contador, filtra por categoría, marca leída al hacer clic y navega', async () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<NotificationBell />} />
          <Route path="/tasks" element={<div>Pantalla Tareas</div>} />
        </Routes>
      </MemoryRouter>,
    );

    const bell = await screen.findByRole('button', { name: /Notificaciones \(3 sin leer\)/i });
    fireEvent.click(bell);

    expect(await screen.findByText('Documento vencido: RIF')).toBeInTheDocument();
    expect(screen.getByText('Bajo stock: Papel Carta')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Stock' }));
    expect(screen.queryByText('Documento vencido: RIF')).toBeNull();
    expect(screen.getByText('Bajo stock: Papel Carta')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Tareas' }));
    fireEvent.click(screen.getByText('Tarea pendiente: Revisar contrato'));

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith('/notifications/read', {
        keys: ['task:1'],
        mark_all: false,
      }),
    );
    expect(await screen.findByText('Pantalla Tareas')).toBeInTheDocument();
  });

  it('permite marcar todas como leídas', async () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <NotificationBell />
      </MemoryRouter>,
    );

    const bell = await screen.findByRole('button', { name: /Notificaciones \(3 sin leer\)/i });
    fireEvent.click(bell);

    fireEvent.click(await screen.findByRole('button', { name: 'Marcar todas' }));
    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith('/notifications/read', {
        keys: [],
        mark_all: true,
      }),
    );
  });
});
