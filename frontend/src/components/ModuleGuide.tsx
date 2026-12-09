import { useEffect, useId, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Icon } from './Icon';
import { getModuleGuide } from './moduleGuides';

/**
 * Barra superior interactiva «¿Cómo funciona?» presente en todos los módulos.
 * Inicia compacta para no estorbar la operación diaria y, al hacer clic,
 * despliega la guía paso a paso de cómo usar el módulo activo.
 */
export function ModuleGuide() {
  const { pathname } = useLocation();
  const guide = getModuleGuide(pathname);
  const [open, setOpen] = useState(false);
  const panelId = useId();

  // Al cambiar de módulo, vuelve a mostrarse en estado compacto.
  useEffect(() => {
    setOpen(false);
  }, [guide.id]);

  return (
    <section
      className={`card module-guide${open ? ' open' : ' compact'}`}
      aria-label={`Cómo funciona ${guide.title}`}
    >
      <button
        type="button"
        className="module-guide-toggle"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-controls={panelId}
      >
        <div className="module-guide-lead">
          <span className="icon-chip tone-total" aria-hidden="true">
            <Icon name={guide.icon} size={16} />
          </span>
          <div className="module-guide-heading">
            <span className="module-guide-kicker">
              ¿Cómo funciona <strong>{guide.title}</strong>?
            </span>
            <span className="module-guide-summary">{guide.summary}</span>
          </div>
        </div>
        <span className="module-guide-cta">
          <Icon name="sparkles" size={14} />
          <span>{open ? 'Ocultar guía' : 'Ver cómo funciona'}</span>
          <Icon name={open ? 'chevron-up' : 'chevron-down'} size={15} />
        </span>
      </button>

      {open && (
        <div id={panelId} className="module-guide-body">
          <p className="module-guide-purpose">{guide.purpose}</p>

          <ol className="module-guide-grid">
            {guide.steps.map((step) => (
              <li key={step.title} className="module-guide-step">
                <span className="module-guide-step-ico" aria-hidden="true">
                  <Icon name={step.icon} size={15} />
                </span>
                <strong>{step.title}</strong>
                <p>{step.body}</p>
              </li>
            ))}
          </ol>

          <div className="module-guide-meta">
            <div className="module-guide-actions" aria-label="Qué puedes hacer en este módulo">
              <span className="module-guide-meta-label">Qué puedes hacer aquí:</span>
              {guide.actions.map((action) => (
                <span key={action} className="module-guide-pill">
                  <Icon name="check" size={12} />
                  {action}
                </span>
              ))}
            </div>

            {guide.related && guide.related.length > 0 && (
              <div className="module-guide-related" aria-label="Módulos relacionados">
                <span className="module-guide-meta-label">Relacionado:</span>
                {guide.related.map((rel) => (
                  <Link key={rel.to} to={rel.to} className="module-guide-link">
                    {rel.label}
                    <Icon name="arrow-up-right" size={12} />
                  </Link>
                ))}
              </div>
            )}
          </div>

          <p className="module-guide-tip">
            <Icon name="sparkles" size={14} />
            <span>
              <strong>Consejo:</strong> {guide.tip}
            </span>
          </p>
        </div>
      )}
    </section>
  );
}
