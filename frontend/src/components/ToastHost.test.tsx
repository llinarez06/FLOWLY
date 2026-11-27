import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import { toast } from '../core/toast';
import { ToastHost } from './ToastHost';

describe('ToastHost', () => {
  beforeEach(() => {
    toast.clear();
  });

  it('muestra notificaciones de éxito y error al guardar y permite cerrarlas', () => {
    render(<ToastHost />);

    act(() => {
      toast.success('Cambios en «Proveedor» guardados correctamente.');
    });
    expect(screen.getByRole('status')).toHaveTextContent('Guardado correctamente');
    expect(
      screen.getByText('Cambios en «Proveedor» guardados correctamente.'),
    ).toBeInTheDocument();

    act(() => {
      toast.error('Ya existe una definición con ese nombre.', 'Error al guardar definición');
    });
    expect(screen.getByRole('alert')).toHaveTextContent('Error al guardar definición');
    expect(screen.getByText('Ya existe una definición con ese nombre.')).toBeInTheDocument();

    const closeButtons = screen.getAllByRole('button', { name: 'Cerrar notificación' });
    fireEvent.click(closeButtons[0]!);
    expect(screen.queryByText('Cambios en «Proveedor» guardados correctamente.')).toBeNull();
  });
});
