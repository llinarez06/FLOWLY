import { useEffect, useMemo, useState } from 'react';
import { ApiError, apiPatch, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import { isoDayFromToday } from '../../core/ops';
import { formatDate } from '../../core/taxonomy';
import {
  BANK_ACCOUNT_TYPE_LABEL,
  BANK_MOVEMENT_LABEL,
  METHOD_LABEL,
  fmtMoney,
  toNum,
  type Account,
  type BankAccount,
  type BankAccountType,
  type BankMovement,
  type BankMovementType,
  type PaymentRecord,
  type TreasuryCompany,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type Props = {
  companyId: string;
  companies: TreasuryCompany[];
  accounts: Account[];
  banks: BankAccount[];
  bankMovements: BankMovement[];
  payments: PaymentRecord[];
  currency: string;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
};

export function BanksTab({
  companyId,
  companies,
  accounts,
  banks,
  bankMovements,
  payments,
  currency,
  onRefresh,
  onNotice,
}: Props) {
  const companyQuery = companyId ? `?empresa_id=${encodeURIComponent(companyId)}` : '';
  const activeCompany = useMemo(
    () => companies.find((c) => c.id === companyId) ?? companies[0] ?? null,
    [companies, companyId],
  );
  const [selectedBankId, setSelectedBankId] = useState<string>('todos');

  useEffect(() => {
    setSelectedBankId('todos');
  }, [companyId]);

  // Modal: Nueva / editar cuenta bancaria
  const [editingBank, setEditingBank] = useState<BankAccount | 'new' | null>(null);
  const [bkEmpresaId, setBkEmpresaId] = useState('');
  const [bkName, setBkName] = useState('');
  const [bkNumber, setBkNumber] = useState('');
  const [bkType, setBkType] = useState<BankAccountType>('corriente');
  const [bkHolder, setBkHolder] = useState('');
  const [bkCurrency, setBkCurrency] = useState(currency);
  const [bkInitial, setBkInitial] = useState('0');
  const [bkAccId, setBkAccId] = useState('');
  const [bkActive, setBkActive] = useState(true);
  const [bkSaving, setBkSaving] = useState(false);
  const [bkError, setBkError] = useState<string | null>(null);

  // Modal: Registrar movimiento bancario (depósito, retiro, transferencia)
  const [movOpen, setMovOpen] = useState(false);
  const [movTipo, setMovTipo] = useState<BankMovementType>('deposito');
  const [movBankId, setMovBankId] = useState('');
  const [movDestId, setMovDestId] = useState('');
  const [movAmount, setMovAmount] = useState('');
  const [movDate, setMovDate] = useState(() => isoDayFromToday(0));
  const [movRef, setMovRef] = useState('');
  const [movDesc, setMovDesc] = useState('');
  const [movContraId, setMovContraId] = useState('');
  const [movSaving, setMovSaving] = useState(false);
  const [movError, setMovError] = useState<string | null>(null);

  const bankAccountsLedger = useMemo(
    () => accounts.filter((a) => a.es_banco_caja && a.activa),
    [accounts],
  );
  const activeBanks = useMemo(() => banks.filter((b) => b.activa), [banks]);

  const totalBalance = useMemo(() => {
    const seen = new Set<string>();
    let sum = 0;
    for (const b of activeBanks) {
      if (seen.has(b.cuenta_contable_id)) continue;
      seen.add(b.cuenta_contable_id);
      sum += toNum(b.saldo_actual);
    }
    return sum;
  }, [activeBanks]);

  // Extracto unificado (movimientos bancarios directos + pagos a proveedores + cobros)
  const ledgerRows = useMemo(() => {
    const selectedBank = banks.find((b) => b.id === selectedBankId);

    const direct = bankMovements
      .filter((m) =>
        selectedBankId === 'todos'
          ? true
          : m.banco_id === selectedBankId || m.banco_destino_id === selectedBankId,
      )
      .map((m) => ({
        id: `bm-${m.id}`,
        fecha: m.fecha,
        created_at: m.created_at,
        banco:
          m.tipo === 'transferencia' && m.banco_destino_nombre
            ? `${m.banco_nombre} → ${m.banco_destino_nombre}`
            : m.banco_nombre,
        tipoLabel: BANK_MOVEMENT_LABEL[m.tipo].label,
        pill: BANK_MOVEMENT_LABEL[m.tipo].pill,
        sign: BANK_MOVEMENT_LABEL[m.tipo].sign,
        descripcion: m.descripcion,
        referencia: m.referencia,
        monto: m.monto,
      }));

    const fromPayments = payments
      .filter((p) =>
        selectedBank ? p.cuenta_banco_id === selectedBank.cuenta_contable_id : true,
      )
      .map((p) => ({
        id: `pay-${p.id}`,
        fecha: p.fecha_pago,
        created_at: p.created_at,
        banco: `${p.cuenta_banco_codigo} · ${p.cuenta_banco_nombre}`,
        tipoLabel: p.tipo === 'pago_proveedor' ? 'Pago a proveedor' : 'Cobro de cliente',
        pill: p.tipo === 'cobro_cliente' ? 'ok' : 'alert',
        sign: p.tipo === 'cobro_cliente' ? '+' : '-',
        descripcion: `${p.contraparte_nombre} · ${p.numero_factura} (${METHOD_LABEL[p.metodo]})`,
        referencia: p.referencia,
        monto: p.monto,
      }));

    return [...direct, ...fromPayments].sort((a, b) =>
      b.created_at.localeCompare(a.created_at),
    );
  }, [bankMovements, payments, banks, selectedBankId]);

  function openNewBank() {
    setEditingBank('new');
    setBkEmpresaId(activeCompany?.id ?? '');
    setBkName('');
    setBkNumber('');
    setBkType('corriente');
    setBkHolder(activeCompany?.nombre ?? '');
    setBkCurrency(currency);
    setBkInitial('0');
    setBkAccId('');
    setBkActive(true);
    setBkError(null);
  }

  function openEditBank(b: BankAccount) {
    setEditingBank(b);
    setBkEmpresaId(b.empresa_id ?? '');
    setBkName(b.banco_nombre);
    setBkNumber(b.numero_cuenta);
    setBkType(b.tipo_cuenta);
    setBkHolder(b.titular);
    setBkCurrency(b.moneda);
    setBkInitial(String(toNum(b.saldo_inicial)));
    setBkAccId(b.cuenta_contable_id);
    setBkActive(b.activa);
    setBkError(null);
  }

  async function saveBank() {
    if (!bkName.trim()) {
      setBkError('Indique el nombre del banco o caja.');
      return;
    }
    setBkSaving(true);
    setBkError(null);
    try {
      if (editingBank === 'new') {
        const created = await apiPost<BankAccount>(`/treasury/banks${companyQuery}`, {
          empresa_id: bkEmpresaId || companyId || null,
          cuenta_contable_id: bkAccId || null,
          banco_nombre: bkName.trim(),
          numero_cuenta: bkNumber.trim(),
          tipo_cuenta: bkType,
          titular: bkHolder.trim(),
          moneda: bkCurrency.trim().toUpperCase() || currency,
          saldo_inicial: Math.max(0, Number(bkInitial) || 0),
        });
        onNotice(
          `Cuenta bancaria «${created.banco_nombre}» creada y vinculada a ${created.cuenta_contable_codigo}.`,
        );
      } else if (editingBank) {
        await apiPatch<BankAccount>(`/treasury/banks/${editingBank.id}`, {
          empresa_id: bkEmpresaId || null,
          banco_nombre: bkName.trim(),
          numero_cuenta: bkNumber.trim(),
          tipo_cuenta: bkType,
          titular: bkHolder.trim(),
          activa: bkActive,
        });
        onNotice(`Cuenta bancaria «${bkName.trim()}» actualizada.`);
      }
      setEditingBank(null);
      await onRefresh();
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo guardar la cuenta bancaria';
      setBkError(msg);
      toast.error(msg, 'Error al guardar cuenta bancaria');
    } finally {
      setBkSaving(false);
    }
  }

  function openNewMovement(defaultTipo: BankMovementType = 'deposito') {
    setMovTipo(defaultTipo);
    setMovBankId(
      selectedBankId !== 'todos' ? selectedBankId : (activeBanks[0]?.id ?? ''),
    );
    setMovDestId(activeBanks[1]?.id ?? '');
    setMovAmount('');
    setMovDate(isoDayFromToday(0));
    setMovRef('');
    setMovDesc('');
    setMovContraId('');
    setMovError(null);
    setMovOpen(true);
  }

  async function saveMovement() {
    if (!movBankId) {
      setMovError('Seleccione la cuenta bancaria.');
      return;
    }
    if (movTipo === 'transferencia' && (!movDestId || movDestId === movBankId)) {
      setMovError('Seleccione una cuenta bancaria destino distinta a la de origen.');
      return;
    }
    const amount = Number(movAmount);
    if (!Number.isFinite(amount) || amount <= 0) {
      setMovError('Indique un monto mayor a cero.');
      return;
    }
    if (!movDesc.trim()) {
      setMovError('Indique una descripción o concepto del movimiento.');
      return;
    }
    setMovSaving(true);
    setMovError(null);
    try {
      await apiPost<BankMovement>('/treasury/bank-movements', {
        banco_id: movBankId,
        banco_destino_id: movTipo === 'transferencia' ? movDestId : null,
        tipo: movTipo,
        fecha: movDate || null,
        monto: amount,
        referencia: movRef.trim(),
        descripcion: movDesc.trim(),
        cuenta_contrapartida_id: movTipo !== 'transferencia' ? movContraId || null : null,
      });
      setMovOpen(false);
      await onRefresh();
      onNotice(
        `Movimiento bancario (${BANK_MOVEMENT_LABEL[movTipo].label}) registrado y contabilizado en el libro diario.`,
      );
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo registrar el movimiento';
      setMovError(msg);
      toast.error(msg, 'Error al registrar movimiento');
    } finally {
      setMovSaving(false);
    }
  }

  return (
    <div className="stack">
      <div className="card">
        <div className="section-head">
          <div>
            <h3 className="block-title">Manejo de bancos y cajas</h3>
            <p className="card-sub">
              Gestione cuentas bancarias por empresa, saldos en tiempo real sincronizados con
              contabilidad, depósitos, retiros y transferencias entre cuentas.
            </p>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="ghost btn-inline"
              disabled={activeBanks.length === 0}
              onClick={() => openNewMovement('deposito')}
            >
              <Icon name="arrow-left-right" size={15} /> Registrar movimiento
            </button>
            <button type="button" className="primary btn-inline" onClick={openNewBank}>
              <Icon name="plus" size={15} /> Nueva cuenta bancaria
            </button>
          </div>
        </div>

        <div className="bank-cards-grid">
          {banks.map((b) => {
            const isSelected = selectedBankId === b.id;
            return (
              <div
                key={b.id}
                className={`bank-card${isSelected ? ' selected' : ''}${b.activa ? '' : ' inactive'}`}
                onClick={() => setSelectedBankId(isSelected ? 'todos' : b.id)}
              >
                <div className="bank-card-top">
                  <div>
                    <div className="cell-main">{b.banco_nombre}</div>
                    <div className="cell-sub mono">{b.numero_cuenta || 'Sin número'}</div>
                  </div>
                  <span className={`pill ${b.activa ? 'ok' : 'neutral'} subtle`}>
                    {BANK_ACCOUNT_TYPE_LABEL[b.tipo_cuenta]}
                  </span>
                </div>
                <div className="bank-card-balance mono">
                  {fmtMoney(b.saldo_actual, b.moneda)}
                </div>
                <div className="bank-card-foot">
                  <span className="cell-sub">
                    {b.empresa_nombre || b.titular || 'Titular general'} ·{' '}
                    <span className="mono">{b.cuenta_contable_codigo}</span>
                  </span>
                  <button
                    type="button"
                    className="ghost"
                    onClick={(e) => {
                      e.stopPropagation();
                      openEditBank(b);
                    }}
                  >
                    Editar
                  </button>
                </div>
              </div>
            );
          })}
          {banks.length === 0 && (
            <div className="empty">
              No hay cuentas bancarias registradas. Agregue la primera con «Nueva cuenta bancaria».
            </div>
          )}
        </div>

        <div className="fiscal-summary-strip" style={{ marginTop: '0.85rem' }}>
          <span>
            Cuentas activas: <strong>{activeBanks.length}</strong>
          </span>
          <span>
            Disponibilidad total consolidada:{' '}
            <strong className="mono">{fmtMoney(totalBalance, currency)}</strong>
          </span>
          {selectedBankId !== 'todos' && (
            <button
              type="button"
              className="ghost"
              onClick={() => setSelectedBankId('todos')}
            >
              Ver movimientos de todos los bancos
            </button>
          )}
        </div>
      </div>

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Extracto y movimientos bancarios</h3>
            <p className="card-sub">
              Incluye depósitos, retiros, transferencias internas, pagos a proveedores y cobros de
              clientes que afectan las cuentas bancarias.
            </p>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="ghost btn-inline"
              disabled={activeBanks.length < 2}
              onClick={() => openNewMovement('transferencia')}
            >
              <Icon name="arrow-left-right" size={14} /> Transferir entre bancos
            </button>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Banco / Cuenta</th>
                <th>Operación</th>
                <th>Descripción</th>
                <th>Referencia</th>
                <th className="num">Monto</th>
              </tr>
            </thead>
            <tbody>
              {ledgerRows.map((row) => (
                <tr key={row.id}>
                  <td>{formatDate(row.fecha)}</td>
                  <td className="cell-main">{row.banco}</td>
                  <td>
                    <span className={`pill ${row.pill} subtle`}>{row.tipoLabel}</span>
                  </td>
                  <td>{row.descripcion}</td>
                  <td className="mono">{row.referencia || '—'}</td>
                  <td className="num cell-main">
                    {row.sign} {fmtMoney(row.monto, currency)}
                  </td>
                </tr>
              ))}
              {ledgerRows.length === 0 && (
                <tr>
                  <td colSpan={6} className="empty">
                    Aún no existen movimientos bancarios registrados para esta cuenta.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal: Nueva / Editar cuenta bancaria */}
      {editingBank && (
        <Modal
          kicker="Manejo de bancos"
          title={
            editingBank === 'new'
              ? 'Nueva cuenta bancaria o caja'
              : `Editar · ${editingBank.banco_nombre}`
          }
          onClose={() => setEditingBank(null)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setEditingBank(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={bkSaving}
                onClick={() => void saveBank()}
              >
                <Icon name="save" size={15} /> {bkSaving ? 'Guardando…' : 'Guardar cuenta'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="bk-name">Banco / Entidad *</label>
                <input
                  id="bk-name"
                  placeholder="Ej. Banco Mercantil Cta. Corriente"
                  value={bkName}
                  onChange={(e) => setBkName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="bk-num">Número de cuenta</label>
                <input
                  id="bk-num"
                  placeholder="Ej. 0105-0021-45-1000987654"
                  value={bkNumber}
                  onChange={(e) => setBkNumber(e.target.value)}
                />
              </div>
            </div>
            <div className="form-row three">
              <div className="field">
                <label htmlFor="bk-type">Tipo de cuenta</label>
                <select
                  id="bk-type"
                  value={bkType}
                  onChange={(e) => setBkType(e.target.value as BankAccountType)}
                >
                  {(Object.keys(BANK_ACCOUNT_TYPE_LABEL) as BankAccountType[]).map((t) => (
                    <option key={t} value={t}>
                      {BANK_ACCOUNT_TYPE_LABEL[t]}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="bk-cur">Moneda</label>
                <input
                  id="bk-cur"
                  disabled={editingBank !== 'new'}
                  value={bkCurrency}
                  onChange={(e) => setBkCurrency(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="bk-ini">Saldo inicial</label>
                <input
                  id="bk-ini"
                  type="number"
                  min="0"
                  step="0.01"
                  disabled={editingBank !== 'new'}
                  value={bkInitial}
                  onChange={(e) => setBkInitial(e.target.value)}
                />
              </div>
            </div>
            <div className="form-row">
              <div className="field">
                <label htmlFor="bk-comp">Empresa titular</label>
                <select
                  id="bk-comp"
                  value={bkEmpresaId}
                  onChange={(e) => {
                    setBkEmpresaId(e.target.value);
                    const c = companies.find((x) => x.id === e.target.value);
                    if (c && !bkHolder) setBkHolder(c.nombre);
                  }}
                >
                  <option value="">— General —</option>
                  {companies.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.nombre}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="bk-holder">Titular</label>
                <input
                  id="bk-holder"
                  placeholder="Razón social titular"
                  value={bkHolder}
                  onChange={(e) => setBkHolder(e.target.value)}
                />
              </div>
            </div>
            {editingBank === 'new' ? (
              <div className="field">
                <label htmlFor="bk-acc">Cuenta contable asociada</label>
                <select
                  id="bk-acc"
                  value={bkAccId}
                  onChange={(e) => setBkAccId(e.target.value)}
                >
                  <option value="">
                    Crear subcuenta contable automáticamente (1.1.02.XX) — Recomendado
                  </option>
                  {bankAccountsLedger.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.codigo} · {a.nombre}
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <label className="inline-check">
                <input
                  type="checkbox"
                  checked={bkActive}
                  onChange={(e) => setBkActive(e.target.checked)}
                />{' '}
                Cuenta bancaria activa
              </label>
            )}
            {bkError && <div className="error">{bkError}</div>}
          </div>
        </Modal>
      )}

      {/* Modal: Registrar movimiento bancario */}
      {movOpen && (
        <Modal
          kicker="Tesorería bancaria"
          title="Registrar movimiento bancario"
          onClose={() => setMovOpen(false)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setMovOpen(false)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={movSaving}
                onClick={() => void saveMovement()}
              >
                <Icon name="check" size={15} />{' '}
                {movSaving ? 'Contabilizando…' : 'Registrar movimiento'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="bm-type">Tipo de operación</label>
                <select
                  id="bm-type"
                  value={movTipo}
                  onChange={(e) => setMovTipo(e.target.value as BankMovementType)}
                >
                  <option value="deposito">Depósito / Ingreso a banco</option>
                  <option value="retiro">Retiro / Comisión / Egreso</option>
                  <option value="transferencia">Transferencia entre bancos</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="bm-date">Fecha</label>
                <input
                  id="bm-date"
                  type="date"
                  value={movDate}
                  onChange={(e) => setMovDate(e.target.value)}
                />
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="bm-bank">
                  {movTipo === 'transferencia' ? 'Banco origen *' : 'Cuenta bancaria *'}
                </label>
                <select
                  id="bm-bank"
                  value={movBankId}
                  onChange={(e) => setMovBankId(e.target.value)}
                >
                  {activeBanks.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.banco_nombre} (Saldo: {fmtMoney(b.saldo_actual, b.moneda)})
                    </option>
                  ))}
                </select>
              </div>
              {movTipo === 'transferencia' ? (
                <div className="field">
                  <label htmlFor="bm-dest">Banco destino *</label>
                  <select
                    id="bm-dest"
                    value={movDestId}
                    onChange={(e) => setMovDestId(e.target.value)}
                  >
                    <option value="">Seleccione banco destino…</option>
                    {activeBanks
                      .filter((b) => b.id !== movBankId)
                      .map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.banco_nombre} (Saldo: {fmtMoney(b.saldo_actual, b.moneda)})
                        </option>
                      ))}
                  </select>
                </div>
              ) : (
                <div className="field">
                  <label htmlFor="bm-contra">Cuenta contable contrapartida (opcional)</label>
                  <select
                    id="bm-contra"
                    value={movContraId}
                    onChange={(e) => setMovContraId(e.target.value)}
                  >
                    <option value="">
                      Por defecto ({movTipo === 'deposito' ? '3.1.01 Capital' : '5.1.02 Gastos'})
                    </option>
                    {accounts.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.codigo} · {a.nombre}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="bm-amount">Monto *</label>
                <input
                  id="bm-amount"
                  type="number"
                  min="0.01"
                  step="0.01"
                  placeholder="0.00"
                  value={movAmount}
                  onChange={(e) => setMovAmount(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="bm-ref">Referencia bancaria</label>
                <input
                  id="bm-ref"
                  placeholder="Ej. DEP-77410"
                  value={movRef}
                  onChange={(e) => setMovRef(e.target.value)}
                />
              </div>
            </div>

            <div className="field">
              <label htmlFor="bm-desc">Concepto / Descripción *</label>
              <input
                id="bm-desc"
                placeholder="Ej. Fondeo para pagos a proveedores de diciembre"
                value={movDesc}
                onChange={(e) => setMovDesc(e.target.value)}
              />
            </div>

            {movError && <div className="error">{movError}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
