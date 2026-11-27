import { act, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Layout } from './Layout';
import { useAuth } from '../core/auth';

function renderLayout() {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <Routes>
        <Route path="/login" element={<div>Pantalla de acceso</div>} />
        <Route path="/" element={<Layout />}>
          <Route index element={<div>Contenido principal</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe('Layout sidebar', () => {
  beforeEach(() => {
    window.localStorage.clear();
    useAuth.setState({
      accessToken: 'test-token',
      refreshToken: null,
      booted: true,
      mustChangePassword: false,
      me: {
        id: '1',
        tenant_id: 't1',
        email: 'admin@demo.bitconsulting.com',
        full_name: 'Super Administrador',
        role_ids: [],
        is_super_admin: true,
      },
      loadMe: vi.fn().mockResolvedValue(undefined),
      logout: vi.fn().mockResolvedValue(undefined),
    });
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: query.includes('hover: hover'),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));
  });

  it('inicia colapsado en rail y al expandir con hover quita collapsed para empujar el contenido', () => {
    vi.useFakeTimers();
    try {
      const { container } = renderLayout();
      const layout = container.querySelector('.layout')!;
      const sidebar = container.querySelector('aside.sidebar')!;

      expect(layout).toHaveClass('rail', 'collapsed');
      expect(layout).not.toHaveClass('peek');

      fireEvent.mouseEnter(sidebar);
      act(() => {
        vi.advanceTimersByTime(150);
      });
      expect(layout).toHaveClass('rail', 'peek');
      expect(layout).not.toHaveClass('collapsed');

      fireEvent.mouseLeave(sidebar);
      act(() => {
        vi.advanceTimersByTime(260);
      });
      expect(layout).toHaveClass('rail', 'collapsed');
      expect(layout).not.toHaveClass('peek');
    } finally {
      vi.useRealTimers();
    }
  });

  it('fija y desfija el menú desde el botón lateral', () => {
    const { container } = renderLayout();
    const layout = container.querySelector('.layout')!;
    const toggle = container.querySelector('button.sidebar-toggle')!;

    fireEvent.click(toggle);
    expect(layout).not.toHaveClass('rail');
    expect(layout).not.toHaveClass('collapsed');
    expect(window.localStorage.getItem('gdd.sidebar.pinned')).toBe('1');

    fireEvent.click(toggle);
    expect(layout).toHaveClass('rail', 'collapsed');
    expect(window.localStorage.getItem('gdd.sidebar.pinned')).toBe('0');
  });

  it('expande con foco de teclado y colapsa al salir del sidebar', () => {
    vi.useFakeTimers();
    try {
      const { container } = renderLayout();
      const layout = container.querySelector('.layout')!;
      const sidebar = container.querySelector('aside.sidebar')!;
      const firstLink = sidebar.querySelector('nav a')!;

      expect(layout).toHaveClass('rail', 'collapsed');

      fireEvent.focus(firstLink);
      act(() => {
        vi.advanceTimersByTime(0);
      });
      expect(layout).toHaveClass('rail', 'peek');
      expect(layout).not.toHaveClass('collapsed');

      fireEvent.blur(sidebar, { relatedTarget: container.querySelector('main') });
      act(() => {
        vi.advanceTimersByTime(0);
      });
      expect(layout).toHaveClass('rail', 'collapsed');
      expect(layout).not.toHaveClass('peek');
    } finally {
      vi.useRealTimers();
    }
  });

  it('muestra Cerrar sesión en el menú del usuario arriba y no en el sidebar', async () => {
    const logoutMock = vi.fn().mockResolvedValue(undefined);
    useAuth.setState({ logout: logoutMock });

    const { container, getByRole, queryByRole, findByText } = renderLayout();
    const sidebar = container.querySelector('aside.sidebar')!;

    expect(sidebar.querySelector('svg.flowly-mark')).toBeTruthy();
    expect(sidebar.textContent).toContain('Flowly');
    expect(container.querySelector('.crumb-root')?.textContent).toBe('Flowly');
    expect(sidebar.textContent).not.toContain('Cerrar sesión');
    expect(queryByRole('menuitem', { name: 'Cerrar sesión' })).toBeNull();

    const userBtn = getByRole('button', { name: 'Menú de usuario' });
    fireEvent.click(userBtn);
    expect(userBtn).toHaveAttribute('aria-expanded', 'true');

    const logoutItem = getByRole('menuitem', { name: 'Cerrar sesión' });
    expect(logoutItem).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(queryByRole('menuitem', { name: 'Cerrar sesión' })).toBeNull();

    fireEvent.click(userBtn);
    fireEvent.click(getByRole('menuitem', { name: 'Cerrar sesión' }));

    await waitFor(() => expect(logoutMock).toHaveBeenCalledTimes(1));
    expect(await findByText('Pantalla de acceso')).toBeInTheDocument();
  });
});
