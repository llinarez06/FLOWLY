import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../core/auth';
import { Icon } from '../../components/Icon';
import { FlowlyMark, FlowlyWordmark } from '../../components/FlowlyLogo';

export function LoginPage() {
  const login = useAuth((s) => s.login);
  const navigate = useNavigate();
  const [tenant, setTenant] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(tenant, email, password);
      navigate('/', { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-shell">
        <aside className="login-aside" aria-hidden="true">
          <span className="hero-eyebrow">
            <FlowlyMark size={24} className="flowly-mark-sm" />
            Flowly
          </span>
          <h1>Expedientes, operaciones y tesorería, bajo control.</h1>
          <p>
            Taxonomía configurable, vencimientos, pagos, contabilidad y permisos por módulo en un
            solo lugar.
          </p>
          <ul className="login-features">
            <li>
              <span className="icon-chip tone-total">
                <Icon name="folder" size={16} />
              </span>
              Expediente único por cliente, proveedor y empleado
            </li>
            <li>
              <span className="icon-chip tone-alert">
                <Icon name="bell" size={16} />
              </span>
              Alertas de vencimiento y documentos faltantes
            </li>
            <li>
              <span className="icon-chip tone-neutral">
                <Icon name="banknote" size={16} />
              </span>
              Pagos y tesorería: bancos, presupuestos, inventario, facturación fiscal y contabilidad
            </li>
            <li>
              <span className="icon-chip tone-ok">
                <Icon name="shield-check" size={16} />
              </span>
              Roles y permisos configurables por módulo
            </li>
          </ul>
        </aside>
        <form className="login-card" onSubmit={onSubmit}>
          <div className="brand">
            <FlowlyMark size={44} className="flowly-mark-lg" />
            <FlowlyWordmark subtitle="Gestión y tesorería" />
          </div>

          <div className="form-stack">
            <div>
              <label htmlFor="tenant">Empresa / Tenant</label>
              <input
                id="tenant"
                placeholder="Ej. miempresa"
                value={tenant}
                onChange={(e) => setTenant(e.target.value.toLowerCase().trim())}
                autoComplete="organization"
                required
              />
            </div>

            <div>
              <label htmlFor="email">Correo</label>
              <input
                id="email"
                type="email"
                placeholder="usuario@empresa.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="username"
                required
              />
            </div>

            <div>
              <label htmlFor="password">Contraseña</label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
              />
            </div>

            {error && <div className="error">{error}</div>}

            <button className="primary block" type="submit" disabled={loading}>
              {loading ? (
                <span
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <Icon name="loader" size={16} /> Ingresando…
                </span>
              ) : (
                <span
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  Ingresar <Icon name="arrow-right" size={16} />
                </span>
              )}
            </button>
            <p className="login-foot">
              <Icon name="lock" size={13} /> Conexión cifrada · sesión con rotación de tokens
            </p>
          </div>
        </form>
      </div>
    </div>
  );
}
