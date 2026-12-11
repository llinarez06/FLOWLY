import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ModuleGuide } from './ModuleGuide';
import { getModuleGuide } from './moduleGuides';

function RouteSwitcher() {
  const navigate = useNavigate();
  return (
    <div>
      <ModuleGuide />
      <button type="button" onClick={() => navigate('/payments')}>
        Ir a pagos
      </button>
    </div>
  );
}

describe('ModuleGuide', () => {
  it('inicia compacta, se despliega al hacer clic y se cierra al volver a hacer clic', () => {
    render(
      <MemoryRouter initialEntries={['/cases']}>
        <ModuleGuide />
      </MemoryRouter>,
    );

    const toggle = screen.getByRole('button', { name: /Cómo funciona Casos y expedientes/i });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('1. Elige el tipo de expediente')).toBeNull();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('1. Elige el tipo de expediente')).toBeInTheDocument();
    expect(screen.getByText(/Consejo:/i)).toBeInTheDocument();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('1. Elige el tipo de expediente')).toBeNull();
  });

  it('cambia de guía y vuelve a estado compacto al navegar a otro módulo', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="*" element={<RouteSwitcher />} />
        </Routes>
      </MemoryRouter>,
    );

    const dashToggle = screen.getByRole('button', { name: /Cómo funciona Panel de control/i });
    fireEvent.click(dashToggle);
    expect(dashToggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('1. Cambia el período de análisis')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Ir a pagos' }));
    const payToggle = screen.getByRole('button', { name: /Cómo funciona Pagos y tesorería/i });
    expect(payToggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('1. Selecciona la empresa activa')).toBeNull();

    fireEvent.click(payToggle);
    expect(screen.getByText('1. Selecciona la empresa activa')).toBeInTheDocument();
  });

  it('cubre todas las rutas de módulos con 4 pasos y consejo práctico', () => {
    const routes = [
      '/',
      '/tasks',
      '/cases',
      '/cases/abc-123',
      '/hr',
      '/documents',
      '/alerts',
      '/reports',
      '/audit',
      '/payments',
      '/companies',
      '/branches',
      '/warehouses',
      '/tenants',
      '/users',
      '/rbac/roles',
      '/workflows',
      '/taxonomy',
      '/dictionaries',
    ];
    const ids = new Set<string>();
    for (const r of routes) {
      const guide = getModuleGuide(r);
      expect(guide.title.length).toBeGreaterThan(2);
      expect(guide.steps).toHaveLength(4);
      expect(guide.tip.length).toBeGreaterThan(10);
      ids.add(guide.id);
    }
    expect(ids.size).toBe(routes.length);
  });
});
