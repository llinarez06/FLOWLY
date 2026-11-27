import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../core/auth';
import { toast } from '../../core/toast';
import { Icon } from '../../components/Icon';
import { FlowlyMark } from '../../components/FlowlyLogo';

function validate(password: string): string[] {
  const problems: string[] = [];
  if (password.length < 10) problems.push('Al menos 10 caracteres');
  if (!/[a-z]/.test(password)) problems.push('Una minúscula');
  if (!/[A-Z]/.test(password)) problems.push('Una mayúscula');
  if (!/[0-9]/.test(password)) problems.push('Un dígito');
  if (!/[^A-Za-z0-9]/.test(password)) problems.push('Un carácter especial');
  return problems;
}

export function ChangePasswordPage() {
  const changePassword = useAuth((s) => s.changePassword);
  const mustChangePassword = useAuth((s) => s.mustChangePassword);
  const logout = useAuth((s) => s.logout);
  const navigate = useNavigate();

  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    const problems = validate(next);
    if (problems.length) {
      setError(`La contraseña nueva no cumple: ${problems.join(', ')}.`);
      return;
    }
    if (next !== confirm) {
      setError('La confirmación no coincide con la contraseña nueva.');
      return;
    }

    setLoading(true);
    try {
      await changePassword(current, next);
      toast.success('Contraseña actualizada correctamente.');
      navigate('/', { replace: true });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Error';
      setError(msg);
      toast.error(msg, 'Error al cambiar contraseña');
    } finally {
      setLoading(false);
    }
  }

  async function onLogout() {
    await logout();
    navigate('/login', { replace: true });
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={onSubmit}>
        <div className="brand">
          <FlowlyMark size={44} className="flowly-mark-lg" />
          <span className="wordmark">
            Cambiar contraseña
            <small>Flowly · Tu cuenta exige una contraseña segura</small>
          </span>
        </div>

        <div className="form-stack">
          <div>
            <label htmlFor="current">Contraseña actual</label>
            <input
              id="current"
              type="password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              autoComplete="current-password"
              required
            />
          </div>

          <div>
            <label htmlFor="next">Contraseña nueva</label>
            <input
              id="next"
              type="password"
              value={next}
              onChange={(e) => setNext(e.target.value)}
              autoComplete="new-password"
              required
            />
          </div>

          <div>
            <label htmlFor="confirm">Confirmar contraseña</label>
            <input
              id="confirm"
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              autoComplete="new-password"
              required
            />
          </div>

          <p className="muted" style={{ fontSize: 'var(--fs-micro)' }}>
            Mínimo 10 caracteres, con mayúscula, minúscula, número y carácter especial.
          </p>

          {error && <div className="error">{error}</div>}

          <button className="primary" type="submit" disabled={loading}>
            {loading ? (
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
                <Icon name="loader" size={16} /> Guardando…
              </span>
            ) : (
              'Guardar contraseña'
            )}
          </button>

          {!mustChangePassword && (
            <button type="button" className="ghost" onClick={() => navigate('/', { replace: true })}>
              Volver
            </button>
          )}

          <button type="button" className="ghost" onClick={onLogout}>
            Cerrar sesión
          </button>
        </div>
      </form>
    </div>
  );
}
