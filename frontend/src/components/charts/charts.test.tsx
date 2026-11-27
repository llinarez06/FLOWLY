import { fireEvent, render, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { DonutChart } from './DonutChart';
import { BarList } from './BarList';
import { buildKpis, buildSeries } from '../../modules/dashboard/demoData';

test('DonutChart muestra etiqueta y cifra por estado, y el clic selecciona', () => {
  const onSelect = vi.fn();
  render(
    <DonutChart
      slices={[
        { key: 'a', label: 'Vigente', value: 75, color: '#1baf7a' },
        { key: 'b', label: 'Vencido', value: 25, color: '#dc2626' },
      ]}
      active={null}
      onSelect={onSelect}
      centerLabel="Total"
    />,
  );
  expect(screen.getByText('75%')).toBeTruthy();
  fireEvent.click(screen.getByText('Vencido'));
  expect(onSelect).toHaveBeenCalledWith('b');
});

test('BarList limita el ancho de la barra entre 0 y 100 %', () => {
  const { container } = render(<BarList items={[{ key: 'x', label: 'X', value: 140 }]} />);
  const fill = container.querySelector<HTMLElement>('.bar-fill');
  expect(fill?.style.width).toBe('100%');
});

test('los datos de demostración son determinísticos', () => {
  const a = buildSeries('30d');
  const b = buildSeries('30d');
  expect(a).toEqual(b);
  expect(buildKpis('30d', a)[0]?.value).toBe(a.loaded.reduce((x, y) => x + y, 0));
});
