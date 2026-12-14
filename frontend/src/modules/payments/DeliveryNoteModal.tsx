import { Link } from 'react-router-dom';
import { formatDate } from '../../core/taxonomy';
import {
  DELIVERY_STATUS_META,
  fmtQty,
  type DeliveryNote,
  type FiscalConfig,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type Props = {
  note: DeliveryNote;
  config: FiscalConfig | null;
  onClose: () => void;
};

/** Pop-up imprimible de Nota de entrega con bloques de conformidad y firmas. */
export function DeliveryNoteModal({ note, config, onClose }: Props) {
  const meta = DELIVERY_STATUS_META[note.estado];

  return (
    <Modal
      kicker={
        note.modo === 'venta'
          ? 'Nota de entrega · Despacho (Venta)'
          : 'Nota de entrega · Recepción (Compra)'
      }
      title={`Nota de entrega ${note.numero_nota}`}
      onClose={onClose}
      wide
      footer={
        <>
          {note.caso_id && note.documento_id && (
            <Link
              to={`/cases/${note.caso_id}`}
              className="ghost btn-inline"
              onClick={onClose}
            >
              <Icon name="folder" size={15} /> Ver en expediente
              {note.documento_categoria_nombre ? ` (${note.documento_categoria_nombre})` : ''}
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
            <div className="fiscal-eyebrow">
              {note.modo === 'venta' ? 'DESPACHO DE MERCANCÍA' : 'RECEPCIÓN DE PROVEEDOR'}
            </div>
            <h4 className="fiscal-issuer">{config?.razon_social ?? 'Flowly Empresa'}</h4>
            {config?.rif && <div className="mono small">RIF: {config.rif}</div>}
            {config?.direccion_fiscal && (
              <div className="muted small">{config.direccion_fiscal}</div>
            )}
          </div>
          <div className="fiscal-meta">
            <div>
              <span className="muted small">Nº Nota</span>
              <strong className="mono">{note.numero_nota}</strong>
            </div>
            <div>
              <span className="muted small">Emisión</span>
              <span>{formatDate(note.fecha_emision)}</span>
            </div>
            <div>
              <span className="muted small">Entrega</span>
              <span>{note.fecha_entrega ? formatDate(note.fecha_entrega) : 'Pendiente'}</span>
            </div>
            <div>
              <span className="muted small">Estado</span>
              <span className={`pill ${meta.pill}`}>
                <span className="dot" /> {meta.label}
              </span>
            </div>
          </div>
        </div>

        <div className="fiscal-party">
          <div>
            <span className="field-label">
              {note.modo === 'venta' ? 'Destinatario / Cliente' : 'Proveedor'}
            </span>
            <strong>{note.contraparte_nombre}</strong>
            {note.contraparte_rif && (
              <div className="mono small">RIF / Cédula: {note.contraparte_rif}</div>
            )}
            {note.direccion_entrega && (
              <div className="muted small">Dirección de entrega: {note.direccion_entrega}</div>
            )}
          </div>
          <div className="fiscal-status-box">
            {note.transportista && (
              <span className="muted small">
                Transportista: <strong>{note.transportista}</strong>
              </span>
            )}
            {note.recibido_por && (
              <span className="muted small">
                Recibido por: <strong>{note.recibido_por}</strong>
              </span>
            )}
            {note.orden_codigo && (
              <span className="muted small">
                Orden: <strong className="mono">{note.orden_codigo}</strong>
              </span>
            )}
            {note.numero_factura && (
              <span className="muted small">
                Factura: <strong className="mono">{note.numero_factura}</strong>
              </span>
            )}
            {note.estado === 'devuelta' ? (
              <span className="pill reject subtle">Devolución procesada (inventario y dinero)</span>
            ) : note.requiere_autorizacion && !note.autorizada ? (
              <span className="pill alert subtle">
                Pendiente de autorización (sin rebaja de inventario)
              </span>
            ) : note.requiere_autorizacion && note.autorizada ? (
              <span className="pill ok subtle">
                Autorizada{note.autorizado_por_nombre ? ` por ${note.autorizado_por_nombre}` : ''} ·
                Inventario rebajado
              </span>
            ) : (
              note.afecta_inventario && (
                <span className="pill ok subtle">Inventario actualizado al emitir</span>
              )
            )}
          </div>
        </div>

        <table className="data compact">
          <thead>
            <tr>
              <th>SKU</th>
              <th>Producto / Descripción</th>
              <th className="num">Cantidad</th>
              <th>Unidad</th>
              <th>Observación</th>
            </tr>
          </thead>
          <tbody>
            {note.items.map((item, idx) => (
              <tr key={`${item.sku}-${idx}`}>
                <td className="mono">{item.sku || '—'}</td>
                <td className="cell-main">{item.nombre}</td>
                <td className="num">{fmtQty(item.cantidad)}</td>
                <td>{item.unidad}</td>
                <td className="muted small">{item.observacion || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {note.observaciones && (
          <div className="fiscal-summary-strip">
            <span>
              <strong>Observaciones:</strong> {note.observaciones}
            </span>
          </div>
        )}

        <div className="delivery-signatures">
          <div>
            <div className="sig-line" />
            <strong>Despachado por</strong>
            <span className="muted small">Nombre, firma y fecha</span>
          </div>
          <div>
            <div className="sig-line" />
            <strong>Transportista</strong>
            <span className="muted small">{note.transportista || 'Nombre / C.I. / Placa'}</span>
          </div>
          <div>
            <div className="sig-line" />
            <strong>Recibido conforme</strong>
            <span className="muted small">{note.recibido_por || 'Nombre / C.I. / Sello'}</span>
          </div>
        </div>
      </div>
    </Modal>
  );
}
