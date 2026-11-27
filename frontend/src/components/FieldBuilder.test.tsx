import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { FieldBuilder } from './FieldBuilder';
import type { FieldDefinition } from '../core/taxonomy';

function Harness({ initial = [] }: { initial?: FieldDefinition[] }) {
  const [fields, setFields] = useState<FieldDefinition[]>(initial);
  return <FieldBuilder fields={fields} onChange={setFields} />;
}

test('la clave interna se genera desde el nombre del campo', () => {
  render(<Harness />);

  fireEvent.click(screen.getByRole('button', { name: /Agregar campo/i }));
  fireEvent.change(screen.getByLabelText('Nombre del campo'), {
    target: { value: 'Código interno' },
  });

  expect(screen.getByLabelText('Clave interna')).toHaveValue('codigo_interno');
});

test('dos builders en la misma pantalla no comparten ids', () => {
  const field: FieldDefinition = {
    key: 'rif',
    label: 'RIF',
    type: 'text',
    options: [],
    columns: [],
    order: 0,
  };
  const { container } = render(
    <>
      <Harness initial={[field]} />
      <Harness initial={[field]} />
    </>,
  );

  const ids = [...container.querySelectorAll('[id]')].map((element) => element.id);
  expect(ids.length).toBeGreaterThan(0);
  expect(new Set(ids).size).toBe(ids.length);
});

test('escribir el nombre no remonta el campo ni pierde el foco', () => {
  render(<Harness />);
  fireEvent.click(screen.getByRole('button', { name: /Agregar campo/i }));

  const input = screen.getByLabelText('Nombre del campo');
  input.focus();
  for (const value of ['V', 'Ve', 'Ven', 'Vencimiento']) {
    fireEvent.change(screen.getByLabelText('Nombre del campo'), { target: { value } });
  }

  expect(screen.getByLabelText('Nombre del campo')).toBe(input);
  expect(document.activeElement).toBe(input);
  expect(input).toHaveValue('Vencimiento');
  expect(screen.getByLabelText('Clave interna')).toHaveValue('vencimiento');
});

test('escribir el nombre de una columna no la remonta', () => {
  const field: FieldDefinition = {
    key: 'tabla',
    label: 'Tabla',
    type: 'table',
    options: [],
    columns: [{ key: 'columna_1', label: 'Columna 1', type: 'text', required: false, options: [] }],
    order: 0,
  };
  render(<Harness initial={[field]} />);

  const input = screen.getByLabelText('Nombre de columna');
  input.focus();
  for (const value of ['M', 'Mo', 'Monto']) {
    fireEvent.change(screen.getByLabelText('Nombre de columna'), { target: { value } });
  }

  expect(screen.getByLabelText('Nombre de columna')).toBe(input);
  expect(document.activeElement).toBe(input);
});
