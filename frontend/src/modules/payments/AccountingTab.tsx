import { useEffect, useState } from 'react';
import { ApiError, apiPatch, apiPost, apiPut } from '../../core/api';
import { toast } from '../../core/toast';
import { formatDate } from '../../core/taxonomy';
import {
  ACCOUNT_TYPE_LABEL,
  PROCESS_LABEL,
  fmtMoney,
  toNum,
  type Account,
  type AccountNature,
  type AccountType,
  type AccountingMapping,
  type JournalEntry,
  type MappingProcess,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type Props = {
  companyId: string;
  accounts: Account[];
  mappings: AccountingMapping[];
  entries: JournalEntry[];
  currency: string;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
};

type SubTab = 'cuentas' | 'mapeo' | 'diario';

type DraftLine = { cuenta_id: string; descripcion: string; debe: string; haber: string };

export function AccountingTab({
  companyId,
  accounts,
  mappings,
  entries,
  currency,
  onRefresh,
  onNotice,
}: Props) {
  const companyQuery = companyId ? `?empresa_id=${encodeURIComponent(companyId)}` : '';
  const [sub, setSub] = useState<SubTab>('cuentas');
  const [editingAcc, setEditingAcc] = useState<Account | 'new' | null>(null);
  const [accCode, setAccCode] = useState('');
  const [accName, setAccName] = useState('');
  const [accType, setAccType] = useState<AccountType>('activo');
  const [accNature, setAccNature] = useState<AccountNature>('deudora');
  const [accBank, setAccBank] = useState(false);
  const [accCurrency, setAccCurrency] = useState(currency);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [mapDrafts, setMapDrafts] = useState<
    Record<string, { debe: string; haber: string; impuesto: string }>
  >({});

  useEffect(() => {
    setMapDrafts({});
  }, [companyId]);

  const [manualOpen, setManualOpen] = useState(false);
  const [manDesc, setManDesc] = useState('');
  const [manRef, setManRef] = useState('');
  const [manLines, setManLines] = useState<DraftLine[]>([
    { cuenta_id: '', descripcion: '', debe: '', haber: '' },
    { cuenta_id: '', descripcion: '', debe: '', haber: '' },
  ]);

  function openNewAccount() {
    setEditingAcc('new');
    setAccCode('');
    setAccName('');
    setAccType('activo');
    setAccNature('deudora');
    setAccBank(false);
    setAccCurrency(currency);
    setError(null);
  }

  function openEditAccount(acc: Account) {
    setEditingAcc(acc);
    setAccCode(acc.codigo);
    setAccName(acc.nombre);
    setAccType(acc.tipo);
    setAccNature(acc.naturaleza);
    setAccBank(acc.es_banco_caja);
    setAccCurrency(acc.moneda);
    setError(null);
  }

  async function saveAccount() {
    if (!accName.trim() || (editingAcc === 'new' && !accCode.trim())) {
      setError('Código y nombre de la cuenta son obligatorios.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      if (editingAcc === 'new') {
        await apiPost(`/treasury/accounts${companyQuery}`, {
          codigo: accCode.trim(),
          nombre: accName.trim(),
          tipo: accType,
          naturaleza: accNature,
          es_banco_caja: accBank,
          moneda: accCurrency.trim() || currency,
        });
        onNotice(`Cuenta ${accCode.trim()} · ${accName.trim()} creada.`);
      } else if (editingAcc) {
        await apiPatch(`/treasury/accounts/${editingAcc.id}`, {
          nombre: accName.trim(),
          tipo: accType,
          naturaleza: accNature,
          es_banco_caja: accBank,
          moneda: accCurrency.trim() || currency,
        });
        onNotice(`Cuenta ${editingAcc.codigo} actualizada.`);
      }
      setEditingAcc(null);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar en contabilidad');
    } finally {
      setSaving(false);
    }
  }

  function mappingValue(m: AccountingMapping) {
    return (
      mapDrafts[m.proceso] ?? {
        debe: m.cuenta_debe_id,
        haber: m.cuenta_haber_id,
        impuesto: m.cuenta_impuesto_id ?? '',
      }
    );
  }

  function setMapField(m: AccountingMapping, field: 'debe' | 'haber' | 'impuesto', val: string) {
    const cur = mappingValue(m);
    setMapDrafts((prev) => ({ ...prev, [m.proceso]: { ...cur, [field]: val } }));
  }

  async function saveMapping(m: AccountingMapping) {
    const cur = mappingValue(m);
    setSaving(true);
    setError(null);
    try {
      await apiPut(`/treasury/mappings${companyQuery}`, {
        proceso: m.proceso as MappingProcess,
        descripcion: m.descripcion,
        cuenta_debe_id: cur.debe,
        cuenta_haber_id: cur.haber,
        cuenta_impuesto_id: cur.impuesto || null,
        activo: true,
      });
      onNotice(`Mapeo contable de «${PROCESS_LABEL[m.proceso] ?? m.proceso}» guardado.`);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar en contabilidad');
    } finally {
      setSaving(false);
    }
  }

  async function saveManualEntry() {
    if (!manDesc.trim()) {
      setError('Indique una descripción para el asiento.');
      return;
    }
    const payloadLines = manLines
      .filter((l) => l.cuenta_id && (Number(l.debe) > 0 || Number(l.haber) > 0))
      .map((l) => ({
        cuenta_id: l.cuenta_id,
        descripcion: l.descripcion.trim(),
        debe: Number(l.debe) || 0,
        haber: Number(l.haber) || 0,
      }));
    if (payloadLines.length < 2) {
      setError('El asiento debe incluir al menos 2 líneas con cuenta y monto.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await apiPost(`/treasury/journal${companyQuery}`, {
        descripcion: manDesc.trim(),
        referencia_codigo: manRef.trim() || null,
        lineas: payloadLines,
      });
      setManualOpen(false);
      setManDesc('');
      setManRef('');
      setManLines([
        { cuenta_id: '', descripcion: '', debe: '', haber: '' },
        { cuenta_id: '', descripcion: '', debe: '', haber: '' },
      ]);
      onNotice('Asiento contable manual registrado.');
      await onRefresh();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar en contabilidad');
    } finally {
      setSaving(false);
    }
  }

  const totalDebeManual = manLines.reduce((acc, l) => acc + (Number(l.debe) || 0), 0);
  const totalHaberManual = manLines.reduce((acc, l) => acc + (Number(l.haber) || 0), 0);

  return (
    <div className="stack">
      <div className="toolbar">
        <div className="segmented" role="tablist" aria-label="Vistas contables">
          <button
            type="button"
            className={sub === 'cuentas' ? 'on' : ''}
            onClick={() => setSub('cuentas')}
          >
            Plan de cuentas ({accounts.length})
          </button>
          <button
            type="button"
            className={sub === 'mapeo' ? 'on' : ''}
            onClick={() => setSub('mapeo')}
          >
            Mapeo contable ({mappings.length})
          </button>
          <button
            type="button"
            className={sub === 'diario' ? 'on' : ''}
            onClick={() => setSub('diario')}
          >
            Libro diario ({entries.length})
          </button>
        </div>
        {sub === 'cuentas' && (
          <button type="button" className="primary btn-inline" onClick={openNewAccount}>
            <Icon name="plus" size={15} /> Nueva cuenta
          </button>
        )}
        {sub === 'diario' && (
          <button
            type="button"
            className="primary btn-inline"
            onClick={() => {
              setError(null);
              setManualOpen(true);
            }}
          >
            <Icon name="plus" size={15} /> Asiento manual
          </button>
        )}
      </div>

      {error && !editingAcc && !manualOpen && <div className="error">{error}</div>}

      {sub === 'cuentas' && (
        <div className="card table-card">
          <div className="table-head">
            <div>
              <h3>Plan de cuentas y saldos en tiempo real</h3>
              <p className="card-sub">
                Los saldos se calculan automáticamente a partir de todos los asientos generados por
                compras, pagos, ventas, cobros y ajustes.
              </p>
            </div>
          </div>
          <div className="table-scroll">
            <table className="data">
              <thead>
                <tr>
                  <th>Código</th>
                  <th>Cuenta</th>
                  <th>Tipo</th>
                  <th>Naturaleza</th>
                  <th className="num">Debe</th>
                  <th className="num">Haber</th>
                  <th className="num">Saldo</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {accounts.map((acc) => (
                  <tr key={acc.id}>
                    <td className="mono">{acc.codigo}</td>
                    <td>
                      <div className="cell-main">{acc.nombre}</div>
                      {acc.es_banco_caja && (
                        <span className="pill progress subtle">Banco / Caja</span>
                      )}
                    </td>
                    <td>{ACCOUNT_TYPE_LABEL[acc.tipo] ?? acc.tipo}</td>
                    <td>{acc.naturaleza === 'deudora' ? 'Deudora' : 'Acreedora'}</td>
                    <td className="num">{fmtMoney(acc.debe_total, acc.moneda)}</td>
                    <td className="num">{fmtMoney(acc.haber_total, acc.moneda)}</td>
                    <td className="num">
                      <strong className={toNum(acc.saldo) < 0 ? 'warn-text' : ''}>
                        {fmtMoney(acc.saldo, acc.moneda)}
                      </strong>
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <button
                        type="button"
                        className="ghost"
                        onClick={() => openEditAccount(acc)}
                      >
                        <Icon name="sliders-horizontal" size={15} /> Editar
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {sub === 'mapeo' && (
        <div className="card table-card">
          <div className="table-head">
            <div>
              <h3>Mapeo contable por proceso</h3>
              <p className="card-sub">
                Defina qué cuentas del plan se afectan en el Debe, Haber e IVA en cada proceso
                operativo. En pagos y cobros la cuenta de banco/caja se elige al registrar el pago.
              </p>
            </div>
          </div>
          <div className="table-scroll">
            <table className="data">
              <thead>
                <tr>
                  <th>Proceso</th>
                  <th>Cuenta Debe</th>
                  <th>Cuenta Haber</th>
                  <th>Cuenta Impuesto (IVA)</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {mappings.map((m) => {
                  const val = mappingValue(m);
                  return (
                    <tr key={m.id}>
                      <td>
                        <div className="cell-main">{PROCESS_LABEL[m.proceso] ?? m.proceso}</div>
                        <div className="cell-sub">{m.descripcion}</div>
                      </td>
                      <td>
                        <select
                          aria-label={`Cuenta Debe ${m.proceso}`}
                          value={val.debe}
                          onChange={(e) => setMapField(m, 'debe', e.target.value)}
                        >
                          {accounts.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.codigo} · {a.nombre}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <select
                          aria-label={`Cuenta Haber ${m.proceso}`}
                          value={val.haber}
                          onChange={(e) => setMapField(m, 'haber', e.target.value)}
                        >
                          {accounts.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.codigo} · {a.nombre}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <select
                          aria-label={`Cuenta IVA ${m.proceso}`}
                          value={val.impuesto}
                          onChange={(e) => setMapField(m, 'impuesto', e.target.value)}
                        >
                          <option value="">Sin cuenta de impuesto</option>
                          {accounts.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.codigo} · {a.nombre}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td style={{ textAlign: 'right' }}>
                        <button
                          type="button"
                          className="primary"
                          disabled={saving}
                          onClick={() => void saveMapping(m)}
                        >
                          Guardar
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {sub === 'diario' && (
        <div className="stack">
          {entries.map((entry) => (
            <article className="card journal-card" key={entry.id}>
              <div className="journal-head">
                <div>
                  <strong className="mono">Asiento #{entry.numero}</strong>{' '}
                  <span className="pill neutral subtle">{entry.proceso}</span>
                  <div className="cell-main" style={{ marginTop: 4 }}>
                    {entry.descripcion}
                  </div>
                </div>
                <div className="journal-meta">
                  <span>{formatDate(entry.fecha)}</span>
                  {entry.referencia_codigo && (
                    <span className="mono small">Ref: {entry.referencia_codigo}</span>
                  )}
                  <strong className="mono">
                    Debe {fmtMoney(entry.total_debe, currency)} · Haber{' '}
                    {fmtMoney(entry.total_haber, currency)}
                  </strong>
                </div>
              </div>
              <table className="data compact">
                <thead>
                  <tr>
                    <th>Código</th>
                    <th>Cuenta</th>
                    <th>Detalle</th>
                    <th className="num">Debe</th>
                    <th className="num">Haber</th>
                  </tr>
                </thead>
                <tbody>
                  {entry.lineas.map((l) => (
                    <tr key={l.id}>
                      <td className="mono">{l.cuenta_codigo}</td>
                      <td>{l.cuenta_nombre}</td>
                      <td className="cell-sub">{l.descripcion}</td>
                      <td className="num">
                        {toNum(l.debe) > 0 ? fmtMoney(l.debe, currency) : '—'}
                      </td>
                      <td className="num">
                        {toNum(l.haber) > 0 ? fmtMoney(l.haber, currency) : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </article>
          ))}
          {entries.length === 0 && (
            <div className="card">
              <p className="empty">Aún no existen asientos contables registrados.</p>
            </div>
          )}
        </div>
      )}

      {editingAcc && (
        <Modal
          kicker="Plan de cuentas"
          title={editingAcc === 'new' ? 'Nueva cuenta contable' : `Editar ${editingAcc.codigo}`}
          onClose={() => setEditingAcc(null)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setEditingAcc(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary"
                disabled={saving}
                onClick={() => void saveAccount()}
              >
                {saving ? 'Guardando…' : 'Guardar cuenta'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="acc-code">Código contable</label>
                <input
                  id="acc-code"
                  placeholder="Ej. 1.1.06"
                  value={accCode}
                  disabled={editingAcc !== 'new'}
                  onChange={(e) => setAccCode(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="acc-currency">Moneda</label>
                <input
                  id="acc-currency"
                  value={accCurrency}
                  onChange={(e) => setAccCurrency(e.target.value)}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="acc-name">Nombre de la cuenta</label>
              <input
                id="acc-name"
                placeholder="Ej. Banco Mercantil Cta. Corriente"
                value={accName}
                onChange={(e) => setAccName(e.target.value)}
              />
            </div>
            <div className="form-row">
              <div className="field">
                <label htmlFor="acc-type">Tipo</label>
                <select
                  id="acc-type"
                  value={accType}
                  onChange={(e) => {
                    const nextType = e.target.value as AccountType;
                    setAccType(nextType);
                    setAccNature(
                      nextType === 'activo' || nextType === 'gasto' ? 'deudora' : 'acreedora',
                    );
                  }}
                >
                  {(Object.keys(ACCOUNT_TYPE_LABEL) as AccountType[]).map((t) => (
                    <option key={t} value={t}>
                      {ACCOUNT_TYPE_LABEL[t]}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="acc-nature">Naturaleza</label>
                <select
                  id="acc-nature"
                  value={accNature}
                  onChange={(e) => setAccNature(e.target.value as AccountNature)}
                >
                  <option value="deudora">Deudora</option>
                  <option value="acreedora">Acreedora</option>
                </select>
              </div>
            </div>
            <label className="inline-check">
              <input
                type="checkbox"
                checked={accBank}
                onChange={(e) => setAccBank(e.target.checked)}
              />{' '}
              Es cuenta de Banco o Caja (disponible para cargar pagos y cobros)
            </label>
            {error && <div className="error">{error}</div>}
          </div>
        </Modal>
      )}

      {manualOpen && (
        <Modal
          kicker="Libro diario"
          title="Nuevo asiento contable manual"
          onClose={() => setManualOpen(false)}
          wide
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setManualOpen(false)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary"
                disabled={saving}
                onClick={() => void saveManualEntry()}
              >
                {saving ? 'Guardando…' : 'Registrar asiento'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="man-desc">Descripción</label>
                <input
                  id="man-desc"
                  placeholder="Ej. Aporte de capital en banco"
                  value={manDesc}
                  onChange={(e) => setManDesc(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="man-ref">Referencia (opcional)</label>
                <input
                  id="man-ref"
                  placeholder="Ej. DEP-9081"
                  value={manRef}
                  onChange={(e) => setManRef(e.target.value)}
                />
              </div>
            </div>
            {manLines.map((line, idx) => (
              <div className="journal-line-row" key={idx}>
                <select
                  aria-label="Cuenta contable"
                  value={line.cuenta_id}
                  onChange={(e) =>
                    setManLines((ls) =>
                      ls.map((x, i) => (i === idx ? { ...x, cuenta_id: e.target.value } : x)),
                    )
                  }
                >
                  <option value="">Seleccione cuenta…</option>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.codigo} · {a.nombre}
                    </option>
                  ))}
                </select>
                <input
                  placeholder="Detalle"
                  value={line.descripcion}
                  onChange={(e) =>
                    setManLines((ls) =>
                      ls.map((x, i) => (i === idx ? { ...x, descripcion: e.target.value } : x)),
                    )
                  }
                />
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  placeholder="Debe"
                  value={line.debe}
                  onChange={(e) =>
                    setManLines((ls) =>
                      ls.map((x, i) =>
                        i === idx ? { ...x, debe: e.target.value, haber: '' } : x,
                      ),
                    )
                  }
                />
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  placeholder="Haber"
                  value={line.haber}
                  onChange={(e) =>
                    setManLines((ls) =>
                      ls.map((x, i) =>
                        i === idx ? { ...x, haber: e.target.value, debe: '' } : x,
                      ),
                    )
                  }
                />
                <button
                  type="button"
                  className="ghost danger-text"
                  disabled={manLines.length <= 2}
                  onClick={() => setManLines((ls) => ls.filter((_, i) => i !== idx))}
                >
                  <Icon name="x" size={14} />
                </button>
              </div>
            ))}
            <div className="actions-row">
              <button
                type="button"
                className="ghost"
                onClick={() =>
                  setManLines((ls) => [
                    ...ls,
                    { cuenta_id: '', descripcion: '', debe: '', haber: '' },
                  ])
                }
              >
                <Icon name="plus" size={14} /> Línea
              </button>
              <span className="spacer" />
              <span className="mono small">
                Debe: {fmtMoney(totalDebeManual, currency)} · Haber:{' '}
                {fmtMoney(totalHaberManual, currency)}
              </span>
            </div>
            {error && <div className="error">{error}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
