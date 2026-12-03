import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiPatch, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import { isoDayFromToday } from '../../core/ops';
import { formatDate, type Case } from '../../core/taxonomy';
import {
  DELIVERY_STATUS_META,
  fmtQty,
  type DeliveryNote,
  type DeliveryNoteStatus,
  type FiscalConfig,
  type FiscalInvoice,
  type Product,
  type TreasuryMode,
  type TreasuryOrder,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';
import { DeliveryNoteModal } from './DeliveryNoteModal';

type Props = {
  companyId: string;
  mode: TreasuryMode;
  notes: DeliveryNote[];
  orders: TreasuryOrder[];
  invoices: FiscalInvoice[];
  products: Product[];
  cases: Case[];
  fiscalConfig: FiscalConfig | null;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
};

type DraftLine = {
  producto_id: string;
  sku: string;
  nombre: string;
  unidad: string;
  cantidad: string;
  observacion: string;
};

function extractCaseRif(item: Case): string {
  const d = item.datos ?? {};
  for (const k of ['rif', 'RIF', 'cedula', 'identificacion']) {
    const v = d[k];
    if (typeof v === 'string' && v.trim()) return v.trim();
  }
  return '';
}

export function DeliveryNotesTab({
  companyId,
  mode,
  notes,
  orders,
  invoices,
  products,
  cases,
  fiscalConfig,
  onRefresh,
  onNotice,
}: Props) {
  const companyQuery = companyId ? `?empresa_id=${encodeURIComponent(companyId)}` : '';
  const [filter, setFilter] = useState<'todas' | 'venta' | 'compra' | 'pendientes' | 'entregada'>(
    'todas',
  );
  const [viewing, setViewing] = useState<DeliveryNote | null>(null);

  // Modal: Nueva nota de entrega
  const [createOpen, setCreateOpen] = useState(false);
  const [dnMode, setDnMode] = useState<TreasuryMode>(mode);
  const [dnSourceKey, setDnSourceKey] = useState(''); // '' | 'ord:<id>' | 'inv:<id>'
  const [dnCasoId, setDnCasoId] = useState('');
  const [dnParty, setDnParty] = useState('');
  const [dnRif, setDnRif] = useState('');
  const [dnAddress, setDnAddress] = useState('');
  const [dnCarrier, setDnCarrier] = useState('');
  const [dnReceiver, setDnReceiver] = useState('');
  const [dnDate, setDnDate] = useState(() => isoDayFromToday(0));
  const [dnStatus, setDnStatus] = useState<DeliveryNoteStatus>('pendiente');
  const [dnAffectStock, setDnAffectStock] = useState(false);
  const [dnNotes, setDnNotes] = useState('');
  const [dnLines, setDnLines] = useState<DraftLine[]>([]);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Modal: Confirmar entrega / actualizar estado
  const [confirming, setConfirming] = useState<DeliveryNote | null>(null);
  const [cfStatus, setCfStatus] = useState<DeliveryNoteStatus>('entregada');
  const [cfReceiver, setCfReceiver] = useState('');
  const [cfCarrier, setCfCarrier] = useState('');
  const [cfDate, setCfDate] = useState(() => isoDayFromToday(0));
  const [cfObs, setCfObs] = useState('');

  const activeProducts = useMemo(() => products.filter((p) => p.activo), [products]);
  const productById = useMemo(() => new Map(products.map((p) => [p.id, p])), [products]);

  const shownNotes = useMemo(() => {
    return notes.filter((n) => {
      if (filter === 'venta') return n.modo === 'venta';
      if (filter === 'compra') return n.modo === 'compra';
      if (filter === 'pendientes') return n.estado === 'pendiente' || n.estado === 'en_transito';
      if (filter === 'entregada') return n.estado === 'entregada';
      return true;
    });
  }, [notes, filter]);

  function emptyLine(): DraftLine {
    const first = activeProducts[0];
    if (first) {
      return {
        producto_id: first.id,
        sku: first.sku,
        nombre: first.nombre,
        unidad: first.unidad,
        cantidad: '1',
        observacion: '',
      };
    }
    return {
      producto_id: '',
      sku: '',
      nombre: '',
      unidad: 'unidad',
      cantidad: '1',
      observacion: '',
    };
  }

  function openNew() {
    setDnMode(mode);
    setDnSourceKey('');
    setDnCasoId('');
    setDnParty('');
    setDnRif('');
    setDnAddress('');
    setDnCarrier('');
    setDnReceiver('');
    setDnDate(isoDayFromToday(0));
    setDnStatus('pendiente');
    setDnAffectStock(false);
    setDnNotes('');
    setDnLines([emptyLine()]);
    setFormError(null);
    setCreateOpen(true);
  }

  function onSelectSource(key: string) {
    setDnSourceKey(key);
    if (!key) return;
    if (key.startsWith('ord:')) {
      const ord = orders.find((o) => o.id === key.slice(4));
      if (!ord) return;
      setDnMode(ord.modo);
      setDnCasoId(ord.caso_id ?? '');
      setDnParty(ord.contraparte_nombre);
      setDnRif(ord.contraparte_rif);
      setDnAffectStock(false);
      setDnLines(
        ord.items.map((it) => ({
          producto_id: it.producto_id,
          sku: it.sku,
          nombre: it.nombre,
          unidad: it.unidad,
          cantidad: String(Number(it.cantidad)),
          observacion: '',
        })),
      );
    } else if (key.startsWith('inv:')) {
      const inv = invoices.find((i) => i.id === key.slice(4));
      if (!inv) return;
      setDnMode(inv.modo);
      setDnCasoId(inv.caso_id ?? '');
      setDnParty(inv.modo === 'venta' ? inv.receptor_nombre : inv.emisor_nombre);
      setDnRif(inv.modo === 'venta' ? inv.receptor_rif : inv.emisor_rif);
      setDnAddress(inv.modo === 'venta' ? inv.receptor_direccion : inv.emisor_direccion);
      setDnAffectStock(false);
      if (inv.items.length > 0) {
        setDnLines(
          inv.items.map((it) => ({
            producto_id: it.producto_id,
            sku: it.sku,
            nombre: it.nombre,
            unidad: it.unidad,
            cantidad: String(Number(it.cantidad)),
            observacion: '',
          })),
        );
      }
    }
  }

  function onSelectCase(caseId: string) {
    setDnCasoId(caseId);
    const c = cases.find((x) => x.id === caseId);
    if (c) {
      setDnParty(c.nombre);
      const rif = extractCaseRif(c);
      if (rif) setDnRif(rif);
    }
  }

  function updateLine(idx: number, patch: Partial<DraftLine>) {
    setDnLines((prev) =>
      prev.map((l, i) => {
        if (i !== idx) return l;
        const next = { ...l, ...patch };
        if (patch.producto_id !== undefined) {
          const p = productById.get(patch.producto_id);
          if (p) {
            next.sku = p.sku;
            next.nombre = p.nombre;
            next.unidad = p.unidad;
          }
        }
        return next;
      }),
    );
  }

  async function saveNewNote() {
    if (!dnParty.trim()) {
      setFormError('Indique el nombre del destinatario o proveedor.');
      return;
    }
    const items = dnLines
      .filter((l) => (l.producto_id || l.nombre.trim()) && Number(l.cantidad) > 0)
      .map((l) => ({
        producto_id: l.producto_id || null,
        sku: l.sku.trim(),
        nombre: l.nombre.trim(),
        unidad: l.unidad.trim() || 'unidad',
        cantidad: Number(l.cantidad),
        observacion: l.observacion.trim(),
      }));
    if (items.length === 0) {
      setFormError('Agregue al menos un ítem con cantidad mayor a cero.');
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      const ordenId = dnSourceKey.startsWith('ord:') ? dnSourceKey.slice(4) : null;
      const facturaId = dnSourceKey.startsWith('inv:') ? dnSourceKey.slice(4) : null;
      const created = await apiPost<DeliveryNote>(`/treasury/delivery-notes${companyQuery}`, {
        modo: dnMode,
        orden_id: ordenId,
        factura_id: facturaId,
        caso_id: dnCasoId || null,
        contraparte_nombre: dnParty.trim(),
        contraparte_rif: dnRif.trim(),
        direccion_entrega: dnAddress.trim(),
        transportista: dnCarrier.trim(),
        recibido_por: dnReceiver.trim(),
        fecha_emision: dnDate || null,
        estado: dnStatus,
        afecta_inventario: dnAffectStock,
        items,
        observaciones: dnNotes.trim() || null,
      });
      setCreateOpen(false);
      await onRefresh();
      onNotice(
        `Nota de entrega ${created.numero_nota} emitida${created.documento_categoria_nombre ? ` y archivada en «${created.documento_categoria_nombre}»` : ''}.`,
      );
      setViewing(created);
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo emitir la nota de entrega';
      setFormError(msg);
      toast.error(msg, 'Error al emitir nota de entrega');
    } finally {
      setSaving(false);
    }
  }

  function openConfirm(n: DeliveryNote) {
    setConfirming(n);
    setCfStatus(n.estado === 'pendiente' ? 'entregada' : n.estado);
    setCfReceiver(n.recibido_por);
    setCfCarrier(n.transportista);
    setCfDate(n.fecha_entrega ?? isoDayFromToday(0));
    setCfObs(n.observaciones ?? '');
    setFormError(null);
  }

  async function saveConfirm() {
    if (!confirming) return;
    setSaving(true);
    setFormError(null);
    try {
      await apiPatch<DeliveryNote>(`/treasury/delivery-notes/${confirming.id}`, {
        estado: cfStatus,
        recibido_por: cfReceiver.trim(),
        transportista: cfCarrier.trim(),
        fecha_entrega: cfDate || null,
        observaciones: cfObs.trim() || null,
      });
      setConfirming(null);
      await onRefresh();
      onNotice(`Nota de entrega ${confirming.numero_nota} actualizada.`);
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : 'No se pudo actualizar la nota';
      setFormError(msg);
      toast.error(msg, 'Error al actualizar nota');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="stack">
      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Notas de entrega</h3>
            <p className="card-sub">
              Emita notas de despacho (venta) o recepción (compra), vincúlelas a órdenes, facturas
              y expedientes, imprima comprobantes con firma y confirme la entrega.
            </p>
          </div>
          <div className="actions-row">
            <div className="status-chips">
              {(
                [
                  ['todas', 'Todas'],
                  ['venta', 'Despachos'],
                  ['compra', 'Recepciones'],
                  ['pendientes', 'Pendientes'],
                  ['entregada', 'Entregadas'],
                ] as const
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  type="button"
                  className={`status-chip${filter === k ? ' on' : ''}`}
                  onClick={() => setFilter(k)}
                >
                  {lbl}
                </button>
              ))}
            </div>
            <button type="button" className="primary btn-inline" onClick={openNew}>
              <Icon name="plus" size={15} /> Nueva nota de entrega
            </button>
          </div>
        </div>

        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>Nº Nota</th>
                <th>Tipo</th>
                <th>Contraparte / Expediente</th>
                <th>Emisión / Entrega</th>
                <th>Ítems</th>
                <th>Transportista / Receptor</th>
                <th>Estado</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {shownNotes.map((n) => {
                const st = DELIVERY_STATUS_META[n.estado];
                return (
                  <tr key={n.id} className="row-click" onClick={() => setViewing(n)}>
                    <td className="mono cell-main">{n.numero_nota}</td>
                    <td>
                      <span className={`pill ${n.modo === 'venta' ? 'ok' : 'progress'} subtle`}>
                        {n.modo === 'venta' ? 'Despacho · Venta' : 'Recepción · Compra'}
                      </span>
                    </td>
                    <td>
                      <div className="cell-main">{n.contraparte_nombre}</div>
                      {n.contraparte_rif && (
                        <div className="cell-sub mono">{n.contraparte_rif}</div>
                      )}
                      {n.caso_id && n.documento_id && (
                        <div className="cell-sub" onClick={(e) => e.stopPropagation()}>
                          <Link to={`/cases/${n.caso_id}`} className="link-inline">
                            Archivada en {n.documento_categoria_nombre ?? 'expediente'}
                          </Link>
                        </div>
                      )}
                    </td>
                    <td>
                      <div>{formatDate(n.fecha_emision)}</div>
                      {n.fecha_entrega && (
                        <div className="cell-sub">Entregada: {formatDate(n.fecha_entrega)}</div>
                      )}
                    </td>
                    <td>
                      <div className="cell-main">
                        {n.items.length} {n.items.length === 1 ? 'ítem' : 'ítems'}
                      </div>
                      <div className="cell-sub">
                        {n.items
                          .slice(0, 2)
                          .map((i) => `${fmtQty(i.cantidad)}× ${i.nombre}`)
                          .join(', ')}
                      </div>
                    </td>
                    <td>
                      <div>{n.transportista || '—'}</div>
                      {n.recibido_por && (
                        <div className="cell-sub">Recibe: {n.recibido_por}</div>
                      )}
                    </td>
                    <td>
                      <span className={`pill ${st.pill}`}>
                        <span className="dot" /> {st.label}
                      </span>
                    </td>
                    <td style={{ textAlign: 'right' }} onClick={(e) => e.stopPropagation()}>
                      <div className="actions-row" style={{ justifyContent: 'flex-end' }}>
                        <button type="button" className="ghost" onClick={() => setViewing(n)}>
                          <Icon name="eye" size={14} /> Ver
                        </button>
                        {n.estado !== 'entregada' && n.estado !== 'anulada' && (
                          <button
                            type="button"
                            className="primary btn-inline"
                            onClick={() => openConfirm(n)}
                          >
                            <Icon name="check" size={14} /> Confirmar entrega
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
              {shownNotes.length === 0 && (
                <tr>
                  <td colSpan={8} className="empty">
                    No hay notas de entrega registradas. Use «Nueva nota de entrega» para generar
                    un despacho o recepción con comprobante imprimible.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal: Nueva nota de entrega */}
      {createOpen && (
        <Modal
          kicker="Logística y despacho"
          title="Nueva nota de entrega"
          onClose={() => setCreateOpen(false)}
          wide
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setCreateOpen(false)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={saving}
                onClick={() => void saveNewNote()}
              >
                <Icon name="save" size={15} /> {saving ? 'Emitiendo…' : 'Emitir nota de entrega'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="mode-switch compact" role="group" aria-label="Tipo de nota de entrega">
              <button
                type="button"
                className={`mode-btn${dnMode === 'venta' ? ' active' : ''}`}
                onClick={() => setDnMode('venta')}
              >
                Despacho a cliente (Venta)
              </button>
              <button
                type="button"
                className={`mode-btn${dnMode === 'compra' ? ' active' : ''}`}
                onClick={() => setDnMode('compra')}
              >
                Recepción de proveedor (Compra)
              </button>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="dn-source">Cargar desde orden o factura (opcional)</label>
                <select
                  id="dn-source"
                  value={dnSourceKey}
                  onChange={(e) => onSelectSource(e.target.value)}
                >
                  <option value="">— Nota de entrega manual —</option>
                  {invoices.length > 0 && (
                    <optgroup label="Facturas emitidas / recibidas">
                      {invoices.map((i) => (
                        <option key={i.id} value={`inv:${i.id}`}>
                          {i.numero_factura} ·{' '}
                          {i.modo === 'venta' ? i.receptor_nombre : i.emisor_nombre} ({i.modo})
                        </option>
                      ))}
                    </optgroup>
                  )}
                  {orders.length > 0 && (
                    <optgroup label="Órdenes de compra / venta">
                      {orders.map((o) => (
                        <option key={o.id} value={`ord:${o.id}`}>
                          {o.codigo} · {o.contraparte_nombre} ({o.modo})
                        </option>
                      ))}
                    </optgroup>
                  )}
                </select>
              </div>
              <div className="field">
                <label htmlFor="dn-caso">Expediente vinculado (Casos y expedientes)</label>
                <select
                  id="dn-caso"
                  value={dnCasoId}
                  onChange={(e) => onSelectCase(e.target.value)}
                >
                  <option value="">— Sin expediente —</option>
                  {cases.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.codigo} · {c.nombre} ({c.definicion_nombre})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="dn-party">
                  {dnMode === 'venta' ? 'Cliente / Destinatario *' : 'Proveedor *'}
                </label>
                <input
                  id="dn-party"
                  placeholder="Razón social o nombre"
                  value={dnParty}
                  onChange={(e) => setDnParty(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="dn-rif">RIF / Cédula</label>
                <input
                  id="dn-rif"
                  placeholder="Ej. J-40123456-7"
                  value={dnRif}
                  onChange={(e) => setDnRif(e.target.value)}
                />
              </div>
            </div>

            <div className="field">
              <label htmlFor="dn-addr">Dirección de entrega</label>
              <input
                id="dn-addr"
                placeholder="Ej. Zona Industrial Boleíta Norte, Galpón 4, Caracas"
                value={dnAddress}
                onChange={(e) => setDnAddress(e.target.value)}
              />
            </div>

            <div className="form-row four">
              <div className="field">
                <label htmlFor="dn-carrier">Transportista / Chofer</label>
                <input
                  id="dn-carrier"
                  placeholder="Nombre o empresa"
                  value={dnCarrier}
                  onChange={(e) => setDnCarrier(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="dn-rec">Recibido por</label>
                <input
                  id="dn-rec"
                  placeholder="Persona que recibe"
                  value={dnReceiver}
                  onChange={(e) => setDnReceiver(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="dn-date">Fecha emisión</label>
                <input
                  id="dn-date"
                  type="date"
                  value={dnDate}
                  onChange={(e) => setDnDate(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="dn-status">Estado inicial</label>
                <select
                  id="dn-status"
                  value={dnStatus}
                  onChange={(e) => setDnStatus(e.target.value as DeliveryNoteStatus)}
                >
                  <option value="pendiente">Pendiente</option>
                  <option value="en_transito">En tránsito</option>
                  <option value="entregada">Entregada</option>
                </select>
              </div>
            </div>

            <div className="columns-editor">
              <div className="columns-head">
                <span>Ítems a entregar / recibir</span>
                <button
                  type="button"
                  className="ghost"
                  onClick={() => setDnLines((ls) => [...ls, emptyLine()])}
                >
                  <Icon name="plus" size={14} /> Agregar ítem
                </button>
              </div>
              {dnLines.map((line, idx) => (
                <div className="order-item-row" key={idx}>
                  <select
                    aria-label="Producto de entrega"
                    value={line.producto_id}
                    onChange={(e) => updateLine(idx, { producto_id: e.target.value })}
                  >
                    <option value="">Ítem libre / seleccione producto…</option>
                    {activeProducts.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.sku} · {p.nombre} (Stock: {fmtQty(p.stock_actual)})
                      </option>
                    ))}
                  </select>
                  <input
                    aria-label="Cantidad entrega"
                    type="number"
                    min="0.001"
                    step="1"
                    placeholder="Cant."
                    value={line.cantidad}
                    onChange={(e) => updateLine(idx, { cantidad: e.target.value })}
                  />
                  <input
                    aria-label="Unidad entrega"
                    placeholder="Unidad"
                    value={line.unidad}
                    onChange={(e) => updateLine(idx, { unidad: e.target.value })}
                  />
                  <input
                    aria-label="Observación ítem"
                    placeholder="Lote / serial / nota"
                    value={line.observacion}
                    onChange={(e) => updateLine(idx, { observacion: e.target.value })}
                  />
                  <button
                    type="button"
                    className="ghost danger-text"
                    disabled={dnLines.length <= 1}
                    onClick={() => setDnLines((ls) => ls.filter((_, i) => i !== idx))}
                  >
                    <Icon name="x" size={14} />
                  </button>
                </div>
              ))}
            </div>

            <label className="inline-check">
              <input
                type="checkbox"
                checked={dnAffectStock}
                onChange={(e) => setDnAffectStock(e.target.checked)}
              />{' '}
              {dnMode === 'venta'
                ? 'Rebajar inventario al emitir esta nota (desmarcar si ya se facturó)'
                : 'Ingresar al inventario al emitir esta nota (desmarcar si ya se facturó)'}
            </label>

            <div className="field">
              <label htmlFor="dn-obs">Observaciones (opcional)</label>
              <input
                id="dn-obs"
                placeholder="Horario de entrega, bultos, condiciones…"
                value={dnNotes}
                onChange={(e) => setDnNotes(e.target.value)}
              />
            </div>

            {formError && <div className="error">{formError}</div>}
          </div>
        </Modal>
      )}

      {/* Modal: Confirmar entrega */}
      {confirming && (
        <Modal
          kicker={`Nota ${confirming.numero_nota}`}
          title="Actualizar estado / Confirmar entrega"
          onClose={() => setConfirming(null)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setConfirming(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary btn-inline"
                disabled={saving}
                onClick={() => void saveConfirm()}
              >
                <Icon name="check" size={15} /> {saving ? 'Guardando…' : 'Guardar actualización'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="cf-status">Estado</label>
                <select
                  id="cf-status"
                  value={cfStatus}
                  onChange={(e) => setCfStatus(e.target.value as DeliveryNoteStatus)}
                >
                  <option value="pendiente">Pendiente</option>
                  <option value="en_transito">En tránsito</option>
                  <option value="entregada">Entregada</option>
                  <option value="anulada">Anulada</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="cf-date">Fecha de entrega</label>
                <input
                  id="cf-date"
                  type="date"
                  value={cfDate}
                  onChange={(e) => setCfDate(e.target.value)}
                />
              </div>
            </div>
            <div className="form-row">
              <div className="field">
                <label htmlFor="cf-rec">Recibido por (Nombre y C.I.)</label>
                <input
                  id="cf-rec"
                  placeholder="Ej. María Gómez · V-18.456.789"
                  value={cfReceiver}
                  onChange={(e) => setCfReceiver(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="cf-car">Transportista</label>
                <input
                  id="cf-car"
                  value={cfCarrier}
                  onChange={(e) => setCfCarrier(e.target.value)}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="cf-obs">Observaciones</label>
              <input
                id="cf-obs"
                value={cfObs}
                onChange={(e) => setCfObs(e.target.value)}
              />
            </div>
            {formError && <div className="error">{formError}</div>}
          </div>
        </Modal>
      )}

      {viewing && (
        <DeliveryNoteModal
          note={viewing}
          config={fiscalConfig}
          onClose={() => setViewing(null)}
        />
      )}
    </div>
  );
}
