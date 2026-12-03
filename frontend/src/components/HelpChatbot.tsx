import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
import { useLocation } from 'react-router-dom';
import { ApiError, apiPost } from '../core/api';
import { Icon } from './Icon';

type ChatMessage = {
  id: string;
  role: 'user' | 'assistant';
  content: string;
};

type ChatApiResponse = {
  reply: string;
  model: string;
  suggestions: string[];
};

const QUICK_BY_ROUTE: Array<{ prefix: string; label: string; prompts: string[] }> = [
  {
    prefix: '/payments',
    label: 'Pagos y tesorería',
    prompts: [
      '¿Cómo cambio de empresa en Pagos y tesorería?',
      '¿Cómo hago una venta que rebaje inventario?',
      '¿Cómo cargo un pago a proveedor afectando banco y presupuesto?',
    ],
  },
  {
    prefix: '/companies',
    label: 'Empresas',
    prompts: [
      '¿Qué se crea automáticamente al registrar una empresa?',
      '¿Cómo abro la tesorería de una empresa?',
      '¿Cómo desactivo una empresa sin perder sus datos?',
    ],
  },
  {
    prefix: '/cases',
    label: 'Casos y expedientes',
    prompts: [
      '¿Cómo aplico OCR a una cédula o RIF?',
      '¿Cómo edito un expediente o documento cargado?',
      '¿Cómo archivo facturas en el expediente del proveedor?',
    ],
  },
  {
    prefix: '/hr',
    label: 'Recursos humanos',
    prompts: [
      '¿Cómo creo y edito el expediente de un empleado?',
      '¿Cómo leo la cédula de un empleado con OCR?',
      '¿Cómo configuro fechas de vencimiento de documentos?',
    ],
  },
  {
    prefix: '/taxonomy',
    label: 'Definiciones de caso',
    prompts: [
      '¿Para qué sirve Guardar factura de proveedor en una categoría?',
      '¿Cómo agrego campos dinámicos a una definición?',
      '¿Cómo creo una nueva categoría documental?',
    ],
  },
  {
    prefix: '/workflows',
    label: 'Workflows',
    prompts: [
      '¿Cómo diseño un flujo de aprobación paso a paso?',
      '¿Cómo inicio un workflow desde un documento?',
    ],
  },
];

const DEFAULT_PROMPTS = [
  '¿Cómo uso Pagos y tesorería multiempresa?',
  '¿Cómo aplico OCR a una cédula o RIF?',
  '¿Cómo configuro categorías para guardar facturas de proveedores?',
  '¿Cómo creo y edito un expediente?',
];

function renderInline(text: string): ReactNode[] {
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return tokens.map((tok, i) => {
    if (tok.startsWith('**') && tok.endsWith('**') && tok.length > 4) {
      return <strong key={i}>{tok.slice(2, -2)}</strong>;
    }
    if (tok.startsWith('`') && tok.endsWith('`') && tok.length > 2) {
      return (
        <code key={i} className="chatbot-code">
          {tok.slice(1, -1)}
        </code>
      );
    }
    return tok;
  });
}

function renderFormattedReply(text: string): ReactNode {
  const lines = text.split(/\r?\n/);
  const blocks: ReactNode[] = [];
  let listItems: string[] = [];
  let listOrdered = false;

  const flushList = (keyPrefix: number) => {
    if (listItems.length === 0) return;
    const Tag = listOrdered ? 'ol' : 'ul';
    blocks.push(
      <Tag className="chatbot-list" key={`list-${keyPrefix}`}>
        {listItems.map((item, idx) => (
          <li key={idx}>{renderInline(item)}</li>
        ))}
      </Tag>,
    );
    listItems = [];
  };

  lines.forEach((raw, idx) => {
    const line = raw.trim();
    if (!line) {
      flushList(idx);
      return;
    }
    const ulMatch = /^[-*•]\s+(.*)$/.exec(line);
    const olMatch = /^\d+\.\s+(.*)$/.exec(line);
    if (ulMatch) {
      if (listItems.length > 0 && listOrdered) flushList(idx);
      listOrdered = false;
      listItems.push(ulMatch[1] ?? '');
      return;
    }
    if (olMatch) {
      if (listItems.length > 0 && !listOrdered) flushList(idx);
      listOrdered = true;
      listItems.push(olMatch[1] ?? '');
      return;
    }
    flushList(idx);
    const headingMatch = /^#{1,3}\s+(.*)$/.exec(line);
    if (headingMatch) {
      blocks.push(
        <p className="chatbot-heading" key={`h-${idx}`}>
          {renderInline(headingMatch[1] ?? '')}
        </p>,
      );
      return;
    }
    blocks.push(
      <p className="chatbot-p" key={`p-${idx}`}>
        {renderInline(line)}
      </p>,
    );
  });
  flushList(lines.length);
  return blocks;
}

export function HelpChatbot() {
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);

  const routeMeta = useMemo(() => {
    const match = QUICK_BY_ROUTE.find(
      (r) => location.pathname === r.prefix || location.pathname.startsWith(`${r.prefix}/`),
    );
    return match ?? { prefix: '/', label: 'Flowly', prompts: DEFAULT_PROMPTS };
  }, [location.pathname]);

  useEffect(() => {
    if (!open) return;
    endRef.current?.scrollIntoView?.({ behavior: 'smooth' });
  }, [open, messages, sending]);

  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  async function sendQuestion(rawText: string) {
    const text = rawText.trim();
    if (!text || sending) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      role: 'user',
      content: text,
    };
    const historyPayload = messages.slice(-12).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setError(null);
    setSending(true);

    try {
      const res = await apiPost<ChatApiResponse>('/assistant/chat', {
        message: text,
        history: historyPayload,
        current_path: location.pathname,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          role: 'assistant',
          content: res.reply,
        },
      ]);
      if (Array.isArray(res.suggestions) && res.suggestions.length > 0) {
        setSuggestions(res.suggestions);
      }
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : 'No se pudo consultar al asistente. Intente nuevamente.';
      setError(msg);
    } finally {
      setSending(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void sendQuestion(input);
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void sendQuestion(input);
    }
  }

  function resetChat() {
    setMessages([]);
    setSuggestions([]);
    setError(null);
    inputRef.current?.focus();
  }

  const activeChips = messages.length === 0 ? routeMeta.prompts : suggestions;

  return (
    <div className="chatbot-root">
      {open && (
        <section
          className="chatbot-panel"
          role="dialog"
          aria-label="Asistente de ayuda Flowly"
        >
          <header className="chatbot-head">
            <div className="chatbot-head-info">
              <span className="chatbot-avatar" aria-hidden="true">
                <Icon name="sparkles" size={16} />
              </span>
              <div>
                <strong>Asistente Flowly</strong>
                <span className="chatbot-sub">Ayuda guiada · {routeMeta.label}</span>
              </div>
            </div>
            <div className="chatbot-head-actions">
              {messages.length > 0 && (
                <button
                  type="button"
                  className="icon-btn"
                  title="Nueva conversación"
                  aria-label="Nueva conversación"
                  onClick={resetChat}
                  disabled={sending}
                >
                  <Icon name="rotate-ccw" size={15} />
                </button>
              )}
              <button
                type="button"
                className="icon-btn"
                title="Cerrar asistente"
                aria-label="Cerrar asistente"
                onClick={() => setOpen(false)}
              >
                <Icon name="x" size={16} />
              </button>
            </div>
          </header>

          <div className="chatbot-body" role="log" aria-live="polite">
            <div className="chatbot-msg assistant">
              <div className="chatbot-bubble">
                <p className="chatbot-p">
                  ¡Hola! Soy el asistente de ayuda de <strong>Flowly</strong>. Pregúntame paso a
                  paso cómo usar cualquier módulo: expedientes, OCR, workflows, empresas o Pagos y
                  tesorería.
                </p>
              </div>
            </div>

            {messages.map((m) => (
              <div key={m.id} className={`chatbot-msg ${m.role}`}>
                <div className="chatbot-bubble">
                  {m.role === 'assistant' ? (
                    renderFormattedReply(m.content)
                  ) : (
                    <p className="chatbot-p">{m.content}</p>
                  )}
                </div>
              </div>
            ))}

            {sending && (
              <div className="chatbot-msg assistant">
                <div className="chatbot-bubble typing">
                  <Icon name="loader" size={14} />
                  <span>Pensando respuesta…</span>
                </div>
              </div>
            )}

            {error && (
              <div className="error chatbot-error" role="alert">
                {error}
              </div>
            )}

            {!sending && activeChips.length > 0 && (
              <div className="chatbot-chips" aria-label="Preguntas sugeridas">
                {activeChips.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    className="chatbot-chip"
                    onClick={() => void sendQuestion(prompt)}
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            )}

            <div ref={endRef} />
          </div>

          <form className="chatbot-foot" onSubmit={handleSubmit}>
            <textarea
              ref={inputRef}
              rows={1}
              maxLength={2000}
              placeholder="Escribe tu pregunta sobre Flowly…"
              aria-label="Pregunta para el asistente"
              value={input}
              disabled={sending}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
            />
            <button
              type="submit"
              className="primary chatbot-send"
              disabled={sending || !input.trim()}
              aria-label="Enviar pregunta"
            >
              <Icon name={sending ? 'loader' : 'arrow-right'} size={16} />
            </button>
          </form>
        </section>
      )}

      <button
        type="button"
        className={`chatbot-fab${open ? ' open' : ''}`}
        aria-expanded={open}
        aria-label={open ? 'Cerrar asistente de ayuda Flowly' : 'Abrir asistente de ayuda Flowly'}
        onClick={() => setOpen((v) => !v)}
      >
        <Icon name={open ? 'x' : 'sparkles'} size={18} />
        <span>{open ? 'Cerrar ayuda' : 'Asistente'}</span>
      </button>
    </div>
  );
}
