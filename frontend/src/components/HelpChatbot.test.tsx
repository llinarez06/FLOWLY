import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  apiPost: vi.fn(),
}));

vi.mock('../core/api', () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  ...apiMock,
}));

import { HelpChatbot } from './HelpChatbot';

beforeEach(() => {
  vi.clearAllMocks();
});

describe('HelpChatbot', () => {
  it('abre el panel, muestra preguntas contextuales de la ruta y consulta a Gemini vía backend', async () => {
    apiMock.apiPost.mockResolvedValue({
      reply: '1. Ve a **Pagos y tesorería**.\n2. Elige la **Empresa activa** arriba.',
      model: 'gemini-3.5-flash-lite',
      suggestions: ['¿Cómo creo una factura fiscal?'],
    });

    render(
      <MemoryRouter initialEntries={['/payments']}>
        <HelpChatbot />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole('button', { name: /Abrir asistente de ayuda Flowly/i }));
    expect(screen.getByRole('dialog', { name: /Asistente de ayuda Flowly/i })).toBeInTheDocument();

    const quickBtn = screen.getByRole('button', {
      name: /¿Cómo cambio de empresa en Pagos y tesorería\?/i,
    });
    fireEvent.click(quickBtn);

    await waitFor(() =>
      expect(apiMock.apiPost).toHaveBeenCalledWith('/assistant/chat', {
        message: '¿Cómo cambio de empresa en Pagos y tesorería?',
        history: [],
        current_path: '/payments',
      }),
    );

    expect(await screen.findByText(/Elige la/i)).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: '¿Cómo creo una factura fiscal?' }),
    ).toBeInTheDocument();
  });

  it('permite escribir una pregunta manual y limpiar la conversación', async () => {
    apiMock.apiPost.mockResolvedValue({
      reply: 'Usa el botón **Leer cédula / RIF con OCR** al subir el documento.',
      model: 'gemini-3.5-flash-lite',
      suggestions: [],
    });

    render(
      <MemoryRouter initialEntries={['/cases']}>
        <HelpChatbot />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole('button', { name: /Abrir asistente de ayuda Flowly/i }));
    const input = screen.getByLabelText('Pregunta para el asistente');
    fireEvent.change(input, { target: { value: '¿Cómo aplico OCR?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Enviar pregunta' }));

    expect(await screen.findByText(/Leer cédula \/ RIF con OCR/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Nueva conversación' }));
    expect(screen.queryByText(/Leer cédula \/ RIF con OCR/i)).not.toBeInTheDocument();
  });
});
