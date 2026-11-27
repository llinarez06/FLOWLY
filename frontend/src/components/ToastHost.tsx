import { useToast } from '../core/toast';
import { Icon } from './Icon';

/** Contenedor global de notificaciones flotantes (éxito y error al guardar). */
export function ToastHost() {
  const items = useToast((s) => s.items);
  const dismiss = useToast((s) => s.dismiss);

  if (items.length === 0) return null;

  return (
    <div className="toast-host" aria-label="Notificaciones del sistema">
      {items.map((item) => (
        <div
          key={item.id}
          className={`toast-card ${item.tone}`}
          role={item.tone === 'error' ? 'alert' : 'status'}
          aria-live={item.tone === 'error' ? 'assertive' : 'polite'}
        >
          <span className="toast-ico">
            <Icon name={item.tone === 'ok' ? 'circle-check' : 'circle-x'} size={18} />
          </span>
          <div className="toast-body">
            <strong>{item.title}</strong>
            <p>{item.message}</p>
          </div>
          <button
            type="button"
            className="toast-close"
            aria-label="Cerrar notificación"
            onClick={() => dismiss(item.id)}
          >
            <Icon name="x" size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
