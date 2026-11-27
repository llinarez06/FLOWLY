import { useMemo, useState } from 'react';
import { ApiError, apiPatch, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import { isoDayFromToday } from '../../core/ops';
import { formatDate } from '../../core/taxonomy';
import {
  fmtMoney,
  toNum,
  type SupplierBudget,
  type TreasuryCompany,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type Props = {
  companies: TreasuryCompany[];
  budgets: SupplierBudget[];
  currency: string;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
};

export function BudgetsTab({ companies, budgets, currency, onRefresh, onNotice }: Props) {
  const [companyFilter, setCompanyFilter] = useState<string>('todas');

  // Modal: Nueva empresa
  const [compOpen, setCompOpen] = useState(false);
  const [compName, setCompName] = useState('');
  const [compRif, setCompRif] = useState('');
  const [compCurrency, setCompCurrency] = useState(currency);
  const [compSaving, setCompSaving] = useState(false);
  const [compError, setCompError] = useState<string | null>(null);

  // Modal: Cargar / editar presupuesto
  const [editingBudget, setEditingBudget] = useState<SupplierBudget | 'new' | null>(null);
  const [bEmpresaId, setBEmpresaId] = useState('');
  const [bNombre, setBNombre] = useState('');
  const [bPeriodo, setBPeriodo] = useState(() => new Date().toISOString().slice(0, 7));
  const [bCategoria, setBCategoria] = useState('Proveedores generales');
  const [bMoneda, setBMoneda] = useState(currency);
  const [bMonto, setBMonto] = useState('');
  const [bInicio, setBInicio] = useState(() => isoDayFromToday(0));
  const [bFin, setBFin] = useState(() => isoDayFromToday(30));
  const [bEstado, setBEstado] = useState<'activo' | 'cerrado'>('activo');
  const [bNotas, setBNotas] = useState('');
  const [bSaving, setBSaving] = useState(false);
  const [bError, setBError] = useState<string | null>(null);

  const visibleBudgets = useMemo(() => {
    if (companyFilter === 'todas') return budgets;
    return budgets.filter((b) => b.empresa_id === companyFilter);
  }, [budgets, companyFilter]);

  const totals = useMemo(() => {
    const active = visibleBudgets.filter((b) => b.estado === 'activo');
    const assigned = active.reduce((acc, b) => acc + toNum(b.monto_asignado), 0);
    const executed = active.reduce((acc, b) => acc + toNum(b.monto_ejecutado), 0);
    const available = Math.max(0, assigned - executed);
    const pct = assigned > 0 ? Math.min(100, Math.round((executed / assigned) * 1000) / 10) : 0;
    return { assigned, executed, available, pct, count: active.length };
  }, [visibleBudgets]);

  function openNewCompany() {
    setCompName('');
    setCompRif('');
    setCompCurrency(currency);
    setCompError(null);
    setCompOpen(true);
  }

  async function saveCompany() {
    if (!compName.trim()) {
      setCompError('Indique la razón social o nombre de la empresa.');
      return;
    }
    setCompSaving(true);
    setCompError(null);
    try {
      const created = await apiPost<TreasuryCompany>('/treasury/companies', {
        nombre: compName.trim(),
        rif: compRif.trim(),
        moneda: compCurrency.trim().toUpperCase() || currency,
      });
      setCompOpen(false);
      await onRefresh();
      onNotice(`Empresa «${created.nombre}» registrada para presupuestos y bancos.`);
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo registrar la empresa';
      setCompError(msg);
      toast.error(msg, 'Error al guardar empresa');
    } finally {
      setCompSaving(false);
    }
  }

  function openNewBudget() {
    const defaultCompany =
      companyFilter !== 'todas' ? companyFilter : (companies[0]?.id ?? '');
    setEditingBudget('new');
    setBEmpresaId(defaultCompany);
    setBNombre('');
    setBPeriodo(new Date().toISOString().slice(0, 7));
    setBCategoria('Proveedores generales');
    setBMoneda(currency);
    setBMonto('');
    setBInicio(isoDayFromToday(0));
    setBFin(isoDayFromToday(30));
    setBEstado('activo');
    setBNotas('');
    setBError(null);
  }

  function openEditBudget(b: SupplierBudget) {
    setEditingBudget(b);
    setBEmpresaId(b.empresa_id);
    setBNombre(b.nombre);
    setBPeriodo(b.periodo);
    setBCategoria(b.categoria);
    setBMoneda(b.moneda);
    setBMonto(String(toNum(b.monto_asignado)));
    setBInicio(b.fecha_inicio);
    setBFin(b.fecha_fin ?? '');
    setBEstado(b.estado);
    setBNotas(b.notas ?? '');
    setBError(null);
  }

  async function saveBudget() {
    if (!bEmpresaId) {
      setBError('Seleccione la empresa titular del presupuesto.');
      return;
    }
    if (!bNombre.trim() || !bPeriodo.trim()) {
      setBError('Indique nombre de la partida y período.');
      return;
    }
    const amount = Number(bMonto);
    if (!Number.isFinite(amount) || amount <= 0) {
      setBError('Indique un monto presupuestado mayor a cero.');
      return;
    }
    setBSaving(true);
    setBError(null);
    try {
      if (editingBudget === 'new') {
        const created = await apiPost<SupplierBudget>('/treasury/budgets', {
          empresa_id: bEmpresaId,
          nombre: bNombre.trim(),
          periodo: bPeriodo.trim(),
          categoria: bCategoria.trim() || 'Proveedores',
          moneda: bMoneda.trim().toUpperCase() || currency,
          monto_asignado: amount,
          fecha_inicio: bInicio || null,
          fecha_fin: bFin || null,
          notas: bNotas.trim() || null,
        });
        onNotice(
          `Presupuesto «${created.nombre}» cargado para ${created.empresa_nombre} por ${fmtMoney(created.monto_asignado, created.moneda)}.`,
        );
      } else if (editingBudget) {
        await apiPatch<SupplierBudget>(`/treasury/budgets/${editingBudget.id}`, {
          nombre: bNombre.trim(),
          periodo: bPeriodo.trim(),
          categoria: bCategoria.trim() || 'Proveedores',
          monto_asignado: amount,
          fecha_fin: bFin || null,
          estado: bEstado,
          notas: bNotas.trim() || null,
        });
        onNotice(`Presupuesto «${bNombre.trim()}» actualizado.`);
      }
      setEditingBudget(null);
      await onRefresh();
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo guardar el presupuesto';
      setBError(msg);
      toast.error(msg, 'Error al guardar presupuesto');
    } finally {
      setBSaving(false);
    }
  }

  return (
    <div className="stack">
      <div className="card">
        <div className="section-head">
          <div>
            <h3 className="block-title">Presupuesto de empresas para pago a proveedores</h3>
            <p className="card-sub">
              Administre empresas y cargue partidas presupuestarias mensuales o por proyecto. Al
              cargar un pago a proveedor puede descontarlo automáticamente del presupuesto elegido.
            </p>
          </div>
          <div className="actions-row">
            <button type="button" className="ghost btn-inline" onClick={openNewCompany}>
              <Icon name="building-2" size={15} /> Nueva empresa
            </button>
            <button
              type="button"
              className="primary btn-inline"
              disabled={companies.length === 0}
              onClick={openNewBudget}
            >
              <Icon name="plus" size={15} /> Cargar presupuesto
            </button>
          </div>
        </div>

        <div className="status-chips" style={{ marginTop: '0.85rem' }}>
          <button
            type="button"
            className={`status-chip${companyFilter === 'todas' ? ' on' : ''}`}
            onClick={() => setCompanyFilter('todas')}
          >
            Todas las empresas ({companies.length})
          </button>
          {companies.map((c) => (
            <button
              key={c.id}
              type="button"
              className={`status-chip${companyFilter === c.id ? ' on' : ''}`}
              onClick={() => setCompanyFilter(c.id)}
            >
              {c.nombre}
              {c.rif ? ` · ${c.rif}` : ''}
            </button>
          ))}
        </div>

        <div className="fiscal-summary-strip" style={{ marginTop: '0.85rem' }}>
          <span>
            Partidas activas: <strong>{totals.count}</strong>
          </span>
          <span>
            Presupuestado:{' '}
            <strong className="mono">{fmtMoney(totals.assigned, currency)}</strong>
          </span>
          <span>
            Ejecutado en pagos:{' '}
            <strong className="mono">{fmtMoney(totals.executed, currency)}</strong>
          </span>
          <span>
            Disponible:{' '}
            <strong className="mono ok-text">{fmtMoney(totals.available, currency)}</strong> (
            {totals.pct}% ejecutado)
          </span>
        </div>
      </div>

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Partidas presupuestarias por empresa</h3>
            <p className="card-sub">
              Controle el techo de pagos a proveedores y amplíe o cierre presupuestos según la
              ejecución real.
            </p>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>Empresa</th>
                <th>Partida / Categoría</th>
                <th>Período / Vigencia</th>
                <th className="num">Presupuestado</th>
                <th className="num">Ejecutado</th>
                <th className="num">Disponible</th>
                <th style={{ minWidth: 160 }}>Ejecución</th>
                <th>Estado</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {visibleBudgets.map((b) => {
                const pct = Math.min(100, b.porcentaje_ejecutado);
                const tone = pct >= 90 ? 'reject' : pct >= 70 ? 'alert' : 'ok';
                return (
                  <tr key={b.id}>
                    <td>
                      <div className="cell-main">{b.empresa_nombre}</div>
                      {b.empresa_rif && <div className="cell-sub mono">{b.empresa_rif}</div>}
                    </td>
                    <td>
                      <div className="cell-main">{b.nombre}</div>
                      <div className="cell-sub">{b.categoria}</div>
                    </td>
                    <td>
                      <div className="mono">{b.periodo}</div>
                      <div className="cell-sub">
                        {formatDate(b.fecha_inicio)}
                        {b.fecha_fin ? ` → ${formatDate(b.fecha_fin)}` : ''}
                      </div>
                    </td>
                    <td className="num">{fmtMoney(b.monto_asignado, b.moneda)}</td>
                    <td className="num">{fmtMoney(b.monto_ejecutado, b.moneda)}</td>
                    <td className="num cell-main">{fmtMoney(b.monto_disponible, b.moneda)}</td>
                    <td>
                      <div className="budget-meter">
                        <div className="budget-track">
                          <div
                            className={`budget-fill ${tone}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="mono small">{b.porcentaje_ejecutado.toFixed(1)}%</span>
                      </div>
                    </td>
                    <td>
                      <span className={`pill ${b.estado === 'activo' ? 'ok' : 'neutral'}`}>
                        <span className="dot" />
                        {b.estado === 'activo' ? 'Activo' : 'Cerrado'}
                      </span>
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <button
                        type="button"
                        className="ghost"
                        onClick={() => openEditBudget(b)}
                      >
                        Editar / Ampliar
                      </button>
                    </td>
                  </tr>
                );
              })}
              {visibleBudgets.length === 0 && (
                <tr>
                  <td colSpan={9} className="empty">
                    No hay presupuestos cargados para esta selección. Use «Cargar presupuesto» para
                    asignar fondos de pago a proveedores.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal: Nueva empresa */}
      {compOpen && (
        <Modal
          kicker="Multi-empresa"
          title="Registrar nueva empresa"
          onClose={() => setCompOpen(false)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setCompOpen(false)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={compSaving}
                onClick={() => void saveCompany()}
              >
                <Icon name="save" size={15} /> {compSaving ? 'Guardando…' : 'Guardar empresa'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="field">
              <label htmlFor="comp-name">Razón social / Nombre de la empresa *</label>
              <input
                id="comp-name"
                placeholder="Ej. Grupo Industrial Andino C.A."
                value={compName}
                onChange={(e) => setCompName(e.target.value)}
              />
            </div>
            <div className="form-row">
              <div className="field">
                <label htmlFor="comp-rif">RIF</label>
                <input
                  id="comp-rif"
                  placeholder="Ej. J-41234567-8"
                  value={compRif}
                  onChange={(e) => setCompRif(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="comp-cur">Moneda base</label>
                <input
                  id="comp-cur"
                  value={compCurrency}
                  onChange={(e) => setCompCurrency(e.target.value)}
                />
              </div>
            </div>
            {compError && <div className="error">{compError}</div>}
          </div>
        </Modal>
      )}

      {/* Modal: Cargar / Editar presupuesto */}
      {editingBudget && (
        <Modal
          kicker="Presupuesto de proveedores"
          title={
            editingBudget === 'new'
              ? 'Cargar presupuesto para pago a proveedores'
              : `Editar presupuesto · ${editingBudget.nombre}`
          }
          onClose={() => setEditingBudget(null)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setEditingBudget(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={bSaving}
                onClick={() => void saveBudget()}
              >
                <Icon name="save" size={15} /> {bSaving ? 'Guardando…' : 'Guardar presupuesto'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="field">
              <label htmlFor="bud-company">Empresa *</label>
              <select
                id="bud-company"
                value={bEmpresaId}
                disabled={editingBudget !== 'new'}
                onChange={(e) => setBEmpresaId(e.target.value)}
              >
                <option value="">Seleccione empresa…</option>
                {companies.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre} {c.rif ? `(${c.rif})` : ''}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-row">
              <div className="field">
                <label htmlFor="bud-name">Nombre de la partida *</label>
                <input
                  id="bud-name"
                  placeholder="Ej. Presupuesto Proveedores Enero 2027"
                  value={bNombre}
                  onChange={(e) => setBNombre(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="bud-period">Período *</label>
                <input
                  id="bud-period"
                  placeholder="Ej. 2026-12 o Q1-2027"
                  value={bPeriodo}
                  onChange={(e) => setBPeriodo(e.target.value)}
                />
              </div>
            </div>
            <div className="form-row three">
              <div className="field">
                <label htmlFor="bud-cat">Categoría</label>
                <input
                  id="bud-cat"
                  placeholder="Ej. Mercancía y materias primas"
                  value={bCategoria}
                  onChange={(e) => setBCategoria(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="bud-amount">Monto asignado *</label>
                <input
                  id="bud-amount"
                  type="number"
                  min="0.01"
                  step="0.01"
                  placeholder="0.00"
                  value={bMonto}
                  onChange={(e) => setBMonto(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="bud-cur">Moneda</label>
                <input
                  id="bud-cur"
                  value={bMoneda}
                  disabled={editingBudget !== 'new'}
                  onChange={(e) => setBMoneda(e.target.value)}
                />
              </div>
            </div>
            <div className="form-row">
              <div className="field">
                <label htmlFor="bud-start">Fecha de inicio</label>
                <input
                  id="bud-start"
                  type="date"
                  disabled={editingBudget !== 'new'}
                  value={bInicio}
                  onChange={(e) => setBInicio(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="bud-end">Fecha de cierre (opcional)</label>
                <input
                  id="bud-end"
                  type="date"
                  value={bFin}
                  onChange={(e) => setBFin(e.target.value)}
                />
              </div>
            </div>
            {editingBudget !== 'new' && (
              <div className="field">
                <label htmlFor="bud-state">Estado</label>
                <select
                  id="bud-state"
                  value={bEstado}
                  onChange={(e) => setBEstado(e.target.value as 'activo' | 'cerrado')}
                >
                  <option value="activo">Activo (disponible para pagos a proveedores)</option>
                  <option value="cerrado">Cerrado (no admite nuevos pagos)</option>
                </select>
              </div>
            )}
            <div className="field">
              <label htmlFor="bud-notes">Observaciones (opcional)</label>
              <input
                id="bud-notes"
                placeholder="Aprobación de gerencia, alcance de la partida…"
                value={bNotas}
                onChange={(e) => setBNotas(e.target.value)}
              />
            </div>
            {bError && <div className="error">{bError}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
