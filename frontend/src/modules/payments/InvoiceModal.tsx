import { Link } from 'react-router-dom';
import { formatDate } from '../../core/taxonomy';
import {
  fmtMoney,
  fmtQty,
  type DynamicInvoiceField,
  type FiscalInvoice,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type Props = {
  invoice: FiscalInvoice;
  dynamicFields: DynamicInvoiceField[];
  onClose: () => void;
};

/** Pop-up imprimible de factura fiscal generada dinámicamente. */
export function InvoiceModal({ invoice, dynamicFields, onClose }: Props) {
  const fieldLabels = new Map(dynamicFields.map((f) => [f.key, f.label]));
  const dynamicEntries = Object.entries(invoice.campos_dinamicos ?? {}).filter(
    ([, v]) => v !== null && v !== undefined && String(v).trim() !== '',
  );

  return (
    <Modal
      kicker={invoice.modo === 'venta' ? 'Factura fiscal de venta' : 'Factura fiscal de compra'}
      title={`Factura ${invoice.numero_factura}`}
      onClose={onClose}
      wide
      footer={
        <>
          {invoice.caso_id && invoice.documento_id && (
            <Link
              to={`/cases/${invoice.caso_id}`}
              className="ghost btn-inline"
              onClick={onClose}
            >
              <Icon name="folder" size={15} /> Ver en expediente
              {invoice.documento_categoria_nombre ? ` (${invoice.documento_categoria_nombre})` : ''}
            </Link>
          )}
          <span className="spacer" />
          <button type="button" className="ghost" onClick={onClose}>
            Cerrar
          </button>
          <button type="button" className="primary btn-inline" onClick={() => window.print()}>
            <Icon name="file-text" size={15} /> Imprimir / Guardar PDF
          </button>
        </>
      }
    >
      <div className="fiscal-sheet">
        <div className="fiscal-head">
          <div>
            <div className="fiscal-eyebrow">DOCUMENTO FISCAL</div>
            <h4 className="fiscal-issuer">{invoice.emisor_nombre}</h4>
            {invoice.emisor_rif && <div className="mono small">RIF: {invoice.emisor_rif}</div>}
            {invoice.emisor_direccion && (
              <div className="muted small">{invoice.emisor_direccion}</div>
            )}
          </div>
          <div className="fiscal-meta">
            <div>
              <span className="muted small">Nº Factura</span>
              <strong className="mono">{invoice.numero_factura}</strong>
            </div>
            <div>
              <span className="muted small">Nº Control</span>
              <strong className="mono">{invoice.numero_control || '—'}</strong>
            </div>
            <div>
              <span className="muted small">Emisión</span>
              <span>{formatDate(invoice.fecha_emision)}</span>
            </div>
            {invoice.fecha_vencimiento && (
              <div>
                <span className="muted small">Vencimiento</span>
                <span>{formatDate(invoice.fecha_vencimiento)}</span>
              </div>
            )}
          </div>
        </div>

        <div className="fiscal-party">
          <div>
            <span className="field-label">Receptor / Cliente</span>
            <strong>{invoice.receptor_nombre}</strong>
            {invoice.receptor_rif && (
              <div className="mono small">RIF / Cédula: {invoice.receptor_rif}</div>
            )}
            {invoice.receptor_direccion && (
              <div className="muted small">{invoice.receptor_direccion}</div>
            )}
          </div>
          <div className="fiscal-status-box">
            <span
              className={`pill ${
                invoice.estado_pago === 'pagada'
                  ? 'ok'
                  : invoice.estado_pago === 'parcial'
                    ? 'progress'
                    : 'alert'
              }`}
            >
              <span className="dot" />
              {invoice.estado_pago === 'pagada'
                ? 'Pagada'
                : invoice.estado_pago === 'parcial'
                  ? 'Abono parcial'
                  : 'Pendiente'}
            </span>
            <span className="muted small">
              Saldo pendiente:{' '}
              <strong className="mono">{fmtMoney(invoice.saldo_pendiente, invoice.moneda)}</strong>
            </span>
            {invoice.orden_codigo && (
              <span className="muted small">
                Orden: <strong className="mono">{invoice.orden_codigo}</strong>
              </span>
            )}
            {invoice.modo === 'venta' && (
              <span className="muted small">
                Condición:{' '}
                <strong>
                  {invoice.condicion_pago === 'credito'
                    ? `Crédito (${invoice.cantidad_cuotas ?? 0} cuotas · Inicial ${invoice.porcentaje_pago_inicial ?? '0'}%)`
                    : 'Al contado'}
                </strong>
              </span>
            )}
          </div>
        </div>

        {dynamicEntries.length > 0 && (
          <dl className="fiscal-dynamic">
            {dynamicEntries.map(([key, value]) => (
              <div key={key}>
                <dt>{fieldLabels.get(key) ?? key}</dt>
                <dd>{String(value)}</dd>
              </div>
            ))}
          </dl>
        )}

        <table className="data compact">
          <thead>
            <tr>
              <th>Código</th>
              <th>Descripción</th>
              <th className="num">Cantidad</th>
              <th className="num">P. Unitario</th>
              <th className="num">IVA</th>
              <th className="num">Total</th>
            </tr>
          </thead>
          <tbody>
            {invoice.items.map((item, idx) => (
              <tr key={`${item.producto_id}-${idx}`}>
                <td className="mono">{item.sku}</td>
                <td>
                  {item.nombre}
                  {!item.aplica_iva && <span className="muted small"> (Exento)</span>}
                </td>
                <td className="num">
                  {fmtQty(item.cantidad)} {item.unidad}
                </td>
                <td className="num">{fmtMoney(item.precio_unitario, invoice.moneda)}</td>
                <td className="num">{fmtMoney(item.iva, invoice.moneda)}</td>
                <td className="num">{fmtMoney(item.total, invoice.moneda)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="fiscal-totals">
          <div>
            <span>Base imponible gravada</span>
            <span className="mono">{fmtMoney(invoice.subtotal_gravado, invoice.moneda)}</span>
          </div>
          <div>
            <span>Monto exento</span>
            <span className="mono">{fmtMoney(invoice.subtotal_exento, invoice.moneda)}</span>
          </div>
          <div>
            <span>IVA ({invoice.alicuota_iva}%)</span>
            <span className="mono">{fmtMoney(invoice.monto_iva, invoice.moneda)}</span>
          </div>
          <div className="fiscal-grand">
            <strong>Total documento</strong>
            <strong className="mono">{fmtMoney(invoice.total, invoice.moneda)}</strong>
          </div>
        </div>

        {invoice.pie_legal && <p className="fiscal-legal">{invoice.pie_legal}</p>}
      </div>
    </Modal>
  );
}
