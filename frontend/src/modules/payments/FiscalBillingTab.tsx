import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, apiPut } from '../../core/api';
import { toast } from '../../core/toast';
import { slugKey } from '../../core/ops';
import { formatDate } from '../../core/taxonomy';
import {
  fmtMoney,
  type DynamicInvoiceField,
  type FiscalConfig,
  type FiscalInvoice,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { InvoiceModal } from './InvoiceModal';

type Props = {
  companyId: string;
  config: FiscalConfig | null;
  invoices: FiscalInvoice[];
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
};

export function FiscalBillingTab({ companyId, config, invoices, onRefresh, onNotice }: Props) {
  const companyQuery = companyId ? `?empresa_id=${encodeURIComponent(companyId)}` : '';
  const [filterMode, setFilterMode] = useState<'todas' | 'venta' | 'compra'>('todas');
  const [viewing, setViewing] = useState<FiscalInvoice | null>(null);
  const [builderOpen, setBuilderOpen] = useState(false);

  const [razon, setRazon] = useState('');
  const [rif, setRif] = useState('');
  const [direccion, setDireccion] = useState('');
  const [telefono, setTelefono] = useState('');
  const [prefijo, setPrefijo] = useState('FAC');
  const [serie, setSerie] = useState('00');
  const [iva, setIva] = useState('16');
  const [moneda, setMoneda] = useState('VES');
  const [pie, setPie] = useState('');
  const [fields, setFields] = useState<DynamicInvoiceField[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!config) return;
    setRazon(config.razon_social);
    setRif(config.rif);
    setDireccion(config.direccion_fiscal);
    setTelefono(config.telefono);
    setPrefijo(config.prefijo_factura);
    setSerie(config.serie_control);
    setIva(String(Number(config.alicuota_iva)));
    setMoneda(config.moneda_defecto);
    setPie(config.pie_legal);
    setFields(config.campos_dinamicos ?? []);
  }, [config]);

  function addDynamicField() {
    const idx = fields.length + 1;
    setFields((prev) => [
      ...prev,
      {
        key: `campo_fiscal_${idx}`,
        label: `Campo fiscal ${idx}`,
        type: 'text',
        required: false,
        default_value: '',
      },
    ]);
  }

  function updateField(index: number, patch: Partial<DynamicInvoiceField>) {
    setFields((prev) =>
      prev.map((f, i) => {
        if (i !== index) return f;
        const next = { ...f, ...patch };
        if (patch.label !== undefined) next.key = slugKey(patch.label);
        return next;
      }),
    );
  }

  async function saveConfig() {
    if (!razon.trim() || !rif.trim()) {
      setError('Razón social y RIF fiscal son obligatorios.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await apiPut(`/treasury/fiscal-config${companyQuery}`, {
        razon_social: razon.trim(),
        rif: rif.trim(),
        direccion_fiscal: direccion.trim(),
        telefono: telefono.trim(),
        prefijo_factura: prefijo.trim() || 'FAC',
        serie_control: serie.trim() || '00',
        alicuota_iva: Number(iva) || 0,
        moneda_defecto: moneda.trim() || 'VES',
        pie_legal: pie.trim(),
        campos_dinamicos: fields,
      });
      onNotice('Plantilla dinámica de facturación fiscal guardada.');
      await onRefresh();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setError(msg);
      toast.error(msg, 'Error al guardar plantilla fiscal');
    } finally {
      setSaving(false);
    }
  }

  const shownInvoices = invoices.filter((inv) =>
    filterMode === 'todas' ? true : inv.modo === filterMode,
  );

  return (
    <div className="stack">
      <div className="card">
        <div className="section-head">
          <div>
            <h3 className="block-title">Constructor dinámico de facturación fiscal</h3>
            <p className="card-sub">
              Configure emisor, correlativos fiscales, alícuota de IVA y los campos dinámicos que
              aparecen en cada factura generada.
            </p>
          </div>
          <button
            type="button"
            className="ghost btn-inline"
            onClick={() => setBuilderOpen((o) => !o)}
          >
            <Icon name="sliders-horizontal" size={15} />
            {builderOpen ? 'Ocultar constructor' : 'Configurar plantilla fiscal'}
          </button>
        </div>

        {!builderOpen && config && (
          <div className="fiscal-summary-strip">
            <span>
              <strong>{config.razon_social}</strong> · <span className="mono">{config.rif}</span>
            </span>
            <span>
              Correlativo próximo:{' '}
              <strong className="mono">
                {config.prefijo_factura}-{String(config.siguiente_numero).padStart(6, '0')}
              </strong>{' '}
              · Control{' '}
              <strong className="mono">
                {config.serie_control}-{String(config.siguiente_control).padStart(6, '0')}
              </strong>
            </span>
            <span>
              IVA: <strong>{config.alicuota_iva}%</strong> ·{' '}
              <strong>{config.campos_dinamicos.length}</strong> campos dinámicos
            </span>
          </div>
        )}

        {builderOpen && (
          <div className="form-stack" style={{ marginTop: '1rem' }}>
            <div className="form-row three">
              <div className="field">
                <label htmlFor="fc-razon">Razón social del emisor</label>
                <input
                  id="fc-razon"
                  value={razon}
                  onChange={(e) => setRazon(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="fc-rif">RIF del emisor</label>
                <input id="fc-rif" value={rif} onChange={(e) => setRif(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="fc-tel">Teléfono</label>
                <input
                  id="fc-tel"
                  value={telefono}
                  onChange={(e) => setTelefono(e.target.value)}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="fc-dir">Dirección fiscal</label>
              <input
                id="fc-dir"
                value={direccion}
                onChange={(e) => setDireccion(e.target.value)}
              />
            </div>
            <div className="form-row four">
              <div className="field">
                <label htmlFor="fc-pref">Prefijo factura</label>
                <input
                  id="fc-pref"
                  value={prefijo}
                  onChange={(e) => setPrefijo(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="fc-serie">Serie control</label>
                <input id="fc-serie" value={serie} onChange={(e) => setSerie(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="fc-iva">Alícuota IVA (%)</label>
                <input
                  id="fc-iva"
                  type="number"
                  min="0"
                  max="100"
                  step="0.01"
                  value={iva}
                  onChange={(e) => setIva(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="fc-mon">Moneda</label>
                <input
                  id="fc-mon"
                  value={moneda}
                  onChange={(e) => setMoneda(e.target.value)}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="fc-pie">Pie legal / leyenda SENIAT</label>
              <textarea
                id="fc-pie"
                rows={2}
                value={pie}
                onChange={(e) => setPie(e.target.value)}
              />
            </div>

            <div className="columns-editor">
              <div className="columns-head">
                <span>Campos dinámicos de la factura</span>
                <button type="button" className="ghost" onClick={addDynamicField}>
                  <Icon name="plus" size={14} /> Agregar campo fiscal
                </button>
              </div>
              {fields.map((f, idx) => (
                <div className="action-row" key={idx}>
                  <input
                    aria-label="Etiqueta del campo"
                    placeholder="Etiqueta"
                    value={f.label}
                    onChange={(e) => updateField(idx, { label: e.target.value })}
                  />
                  <select
                    aria-label="Tipo de campo"
                    value={f.type}
                    onChange={(e) =>
                      updateField(idx, { type: e.target.value as DynamicInvoiceField['type'] })
                    }
                  >
                    <option value="text">Texto</option>
                    <option value="number">Número</option>
                    <option value="date">Fecha</option>
                  </select>
                  <input
                    aria-label="Valor por defecto"
                    placeholder="Valor por defecto"
                    value={f.default_value}
                    onChange={(e) => updateField(idx, { default_value: e.target.value })}
                  />
                  <label className="inline-check">
                    <input
                      type="checkbox"
                      checked={f.required}
                      onChange={(e) => updateField(idx, { required: e.target.checked })}
                    />{' '}
                    Obligatorio
                  </label>
                  <button
                    type="button"
                    className="ghost danger-text"
                    aria-label="Eliminar campo"
                    onClick={() => setFields((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    <Icon name="x" size={14} />
                  </button>
                </div>
              ))}
            </div>

            {error && <div className="error">{error}</div>}
            <div className="actions-row">
              <button
                type="button"
                className="primary btn-inline"
                disabled={saving}
                onClick={() => void saveConfig()}
              >
                <Icon name="save" size={15} /> {saving ? 'Guardando…' : 'Guardar plantilla fiscal'}
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Facturas fiscales generadas</h3>
            <p className="card-sub">
              Haga clic en «Ver factura» para previsualizar el comprobante fiscal o imprimirlo en
              PDF.
            </p>
          </div>
          <div className="status-chips">
            {(
              [
                ['todas', 'Todas'],
                ['venta', 'Ventas emitidas'],
                ['compra', 'Compras recibidas'],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                className={`status-chip${filterMode === k ? ' on' : ''}`}
                onClick={() => setFilterMode(k)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>Factura / Control</th>
                <th>Tipo</th>
                <th>Contraparte</th>
                <th>Emisión</th>
                <th className="num">IVA</th>
                <th className="num">Total</th>
                <th>Estado</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {shownInvoices.map((inv) => (
                <tr key={inv.id} className="row-click" onClick={() => setViewing(inv)}>
                  <td>
                    <div className="cell-main mono">{inv.numero_factura}</div>
                    <div className="cell-sub mono">Ctrl: {inv.numero_control || '—'}</div>
                  </td>
                  <td>
                    <span className={`pill ${inv.modo === 'venta' ? 'ok' : 'progress'} subtle`}>
                      {inv.modo === 'venta' ? 'Venta' : 'Compra'}
                    </span>
                  </td>
                  <td>
                    <div className="cell-main">
                      {inv.modo === 'venta' ? inv.receptor_nombre : inv.emisor_nombre}
                    </div>
                    <div className="cell-sub mono">
                      {inv.modo === 'venta' ? inv.receptor_rif : inv.emisor_rif}
                    </div>
                    {inv.caso_id && inv.documento_id && (
                      <div className="cell-sub" onClick={(e) => e.stopPropagation()}>
                        <Link to={`/cases/${inv.caso_id}`} className="link-inline">
                          Archivada en {inv.documento_categoria_nombre ?? 'expediente'}
                        </Link>
                      </div>
                    )}
                  </td>
                  <td>{formatDate(inv.fecha_emision)}</td>
                  <td className="num">{fmtMoney(inv.monto_iva, inv.moneda)}</td>
                  <td className="num">{fmtMoney(inv.total, inv.moneda)}</td>
                  <td>
                    <span
                      className={`pill ${
                        inv.estado_pago === 'pagada'
                          ? 'ok'
                          : inv.estado_pago === 'parcial'
                            ? 'progress'
                            : 'alert'
                      }`}
                    >
                      <span className="dot" />
                      {inv.estado_pago === 'pagada'
                        ? 'Pagada'
                        : inv.estado_pago === 'parcial'
                          ? 'Parcial'
                          : 'Pendiente'}
                    </span>
                  </td>
                  <td style={{ textAlign: 'right' }} onClick={(e) => e.stopPropagation()}>
                    <button type="button" className="ghost" onClick={() => setViewing(inv)}>
                      <Icon name="eye" size={15} /> Ver factura
                    </button>
                  </td>
                </tr>
              ))}
              {shownInvoices.length === 0 && (
                <tr>
                  <td colSpan={8} className="empty">
                    Aún no se han generado facturas fiscales. Facture una orden de compra o venta
                    para emitir la primera.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {viewing && (
        <InvoiceModal
          invoice={viewing}
          dynamicFields={config?.campos_dinamicos ?? []}
          onClose={() => setViewing(null)}
        />
      )}
    </div>
  );
}
