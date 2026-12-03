import { useMemo, useState } from 'react';
import { ApiError, apiPatch, apiPost } from '../../core/api';
import { toast } from '../../core/toast';
import { formatDateTime } from '../../core/taxonomy';
import {
  MOVEMENT_LABEL,
  fmtMoney,
  fmtQty,
  toNum,
  type InventoryMovement,
  type Product,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type Props = {
  companyId: string;
  products: Product[];
  movements: InventoryMovement[];
  currency: string;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
};

export function InventoryTab({
  companyId,
  products,
  movements,
  currency,
  onRefresh,
  onNotice,
}: Props) {
  const companyQuery = companyId ? `?empresa_id=${encodeURIComponent(companyId)}` : '';
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState<Product | 'new' | null>(null);
  const [sku, setSku] = useState('');
  const [nombre, setNombre] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [categoria, setCategoria] = useState('General');
  const [unidad, setUnidad] = useState('unidad');
  const [stockInicial, setStockInicial] = useState('0');
  const [stockMinimo, setStockMinimo] = useState('5');
  const [costo, setCosto] = useState('0');
  const [precio, setPrecio] = useState('0');
  const [aplicaIva, setAplicaIva] = useState(true);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [adjusting, setAdjusting] = useState<Product | null>(null);
  const [adjTipo, setAdjTipo] = useState<'ajuste_entrada' | 'ajuste_salida'>('ajuste_entrada');
  const [adjCantidad, setAdjCantidad] = useState('1');
  const [adjCosto, setAdjCosto] = useState('');
  const [adjNotas, setAdjNotas] = useState('');

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return products;
    return products.filter((p) =>
      [p.sku, p.nombre, p.categoria].some((v) => v.toLowerCase().includes(term)),
    );
  }, [products, query]);

  function openNew() {
    setEditing('new');
    setSku(`PRD-${String(products.length + 1).padStart(3, '0')}`);
    setNombre('');
    setDescripcion('');
    setCategoria('General');
    setUnidad('unidad');
    setStockInicial('0');
    setStockMinimo('5');
    setCosto('0');
    setPrecio('0');
    setAplicaIva(true);
    setFormError(null);
  }

  function openEdit(p: Product) {
    setEditing(p);
    setSku(p.sku);
    setNombre(p.nombre);
    setDescripcion(p.descripcion ?? '');
    setCategoria(p.categoria);
    setUnidad(p.unidad);
    setStockMinimo(String(toNum(p.stock_minimo)));
    setCosto(String(toNum(p.costo_unitario)));
    setPrecio(String(toNum(p.precio_venta)));
    setAplicaIva(p.aplica_iva);
    setFormError(null);
  }

  async function saveProduct() {
    if (!nombre.trim() || (editing === 'new' && !sku.trim())) {
      setFormError('SKU y nombre del producto son obligatorios.');
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      if (editing === 'new') {
        await apiPost(`/treasury/products${companyQuery}`, {
          sku: sku.trim(),
          nombre: nombre.trim(),
          descripcion: descripcion.trim() || null,
          categoria: categoria.trim() || 'General',
          unidad: unidad.trim() || 'unidad',
          stock_actual: Number(stockInicial) || 0,
          stock_minimo: Number(stockMinimo) || 0,
          costo_unitario: Number(costo) || 0,
          precio_venta: Number(precio) || 0,
          aplica_iva: aplicaIva,
        });
        onNotice(`Producto «${nombre.trim()}» agregado al inventario.`);
      } else if (editing) {
        await apiPatch(`/treasury/products/${editing.id}`, {
          nombre: nombre.trim(),
          descripcion: descripcion.trim() || null,
          categoria: categoria.trim() || 'General',
          unidad: unidad.trim() || 'unidad',
          stock_minimo: Number(stockMinimo) || 0,
          costo_unitario: Number(costo) || 0,
          precio_venta: Number(precio) || 0,
          aplica_iva: aplicaIva,
        });
        onNotice(`Producto «${nombre.trim()}» actualizado.`);
      }
      setEditing(null);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setFormError(msg);
      toast.error(msg, 'Error al actualizar inventario');
    } finally {
      setSaving(false);
    }
  }

  function openAdjust(p: Product) {
    setAdjusting(p);
    setAdjTipo('ajuste_entrada');
    setAdjCantidad('1');
    setAdjCosto(String(toNum(p.costo_unitario)));
    setAdjNotas('');
    setFormError(null);
  }

  async function submitAdjust() {
    if (!adjusting) return;
    if ((Number(adjCantidad) || 0) <= 0) {
      setFormError('La cantidad debe ser mayor a cero.');
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      await apiPost(`/treasury/products/${adjusting.id}/adjust`, {
        tipo: adjTipo,
        cantidad: Number(adjCantidad),
        costo_unitario: adjCosto ? Number(adjCosto) : null,
        notas: adjNotas.trim() || null,
      });
      onNotice(`Stock de «${adjusting.nombre}» actualizado y contabilizado.`);
      setAdjusting(null);
      await onRefresh();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : String(err);
      setFormError(msg);
      toast.error(msg, 'Error al actualizar inventario');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="stack">
      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Catálogo e inventario de la empresa</h3>
            <p className="card-sub">
              Las compras incrementan existencias y las ventas como proveedor rebajan stock y
              generan costo de ventas automáticamente.
            </p>
          </div>
          <div className="table-tools">
            <label className="search-input" htmlFor="inv-search">
              <Icon name="search" size={15} />
              <input
                id="inv-search"
                placeholder="Buscar SKU, producto o categoría…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <button type="button" className="primary btn-inline" onClick={openNew}>
              <Icon name="plus" size={15} /> Nuevo producto
            </button>
          </div>
        </div>

        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Producto</th>
                <th>Categoría</th>
                <th className="num">Stock</th>
                <th className="num">Costo unit.</th>
                <th className="num">Precio venta</th>
                <th className="num">Valor total</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {filtered.map((p) => {
                const stock = toNum(p.stock_actual);
                const min = toNum(p.stock_minimo);
                const low = stock <= min;
                const valuation = stock * toNum(p.costo_unitario);
                return (
                  <tr key={p.id}>
                    <td className="mono">{p.sku}</td>
                    <td>
                      <div className="cell-main">{p.nombre}</div>
                      <div className="cell-sub">
                        {p.unidad} · {p.aplica_iva ? 'Gravado IVA' : 'Exento'}
                      </div>
                    </td>
                    <td>{p.categoria}</td>
                    <td className="num">
                      <span className={`pill ${low ? 'alert' : 'ok'} subtle`}>
                        <span className="dot" />
                        {fmtQty(stock)}
                      </span>
                      {low && <div className="cell-sub">Mín: {fmtQty(min)}</div>}
                    </td>
                    <td className="num">{fmtMoney(p.costo_unitario, currency)}</td>
                    <td className="num">{fmtMoney(p.precio_venta, currency)}</td>
                    <td className="num">{fmtMoney(valuation, currency)}</td>
                    <td style={{ textAlign: 'right' }}>
                      <div className="row-actions">
                        <button
                          type="button"
                          className="ghost"
                          onClick={() => openAdjust(p)}
                          title="Ajustar existencias"
                        >
                          <Icon name="arrow-left-right" size={15} /> Ajustar
                        </button>
                        <button
                          type="button"
                          className="ghost"
                          onClick={() => openEdit(p)}
                          title="Editar producto"
                        >
                          <Icon name="sliders-horizontal" size={15} /> Editar
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={8} className="empty">
                    Sin productos registrados. Crea el primero para operar compras y ventas.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card table-card">
        <div className="table-head">
          <div>
            <h3>Kardex — Movimientos de inventario</h3>
            <p className="card-sub">
              Historial de entradas por compra, salidas por venta y ajustes manuales.
            </p>
          </div>
        </div>
        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Producto</th>
                <th>Movimiento</th>
                <th className="num">Cantidad</th>
                <th className="num">Costo unit.</th>
                <th className="num">Stock final</th>
                <th>Referencia</th>
              </tr>
            </thead>
            <tbody>
              {movements.map((m) => {
                const meta = MOVEMENT_LABEL[m.tipo] ?? {
                  label: m.tipo,
                  pill: 'neutral',
                  sign: '',
                };
                return (
                  <tr key={m.id}>
                    <td>{formatDateTime(m.created_at)}</td>
                    <td>
                      <div className="cell-main">{m.producto_nombre}</div>
                      <div className="cell-sub mono">{m.producto_sku}</div>
                    </td>
                    <td>
                      <span className={`pill ${meta.pill} subtle`}>
                        <span className="dot" />
                        {meta.label}
                      </span>
                    </td>
                    <td className="num">
                      {meta.sign}
                      {fmtQty(m.cantidad)}
                    </td>
                    <td className="num">{fmtMoney(m.costo_unitario, currency)}</td>
                    <td className="num">{fmtQty(m.stock_resultante)}</td>
                    <td>
                      <span className="mono">{m.referencia_codigo ?? '—'}</span>
                      {m.notas && <div className="cell-sub">{m.notas}</div>}
                    </td>
                  </tr>
                );
              })}
              {movements.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty">
                    Aún no hay movimientos registrados en el kardex.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {editing && (
        <Modal
          kicker="Inventario"
          title={editing === 'new' ? 'Nuevo producto' : `Editar ${editing.sku}`}
          onClose={() => setEditing(null)}
          wide
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setEditing(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary"
                disabled={saving}
                onClick={() => void saveProduct()}
              >
                {saving ? 'Guardando…' : 'Guardar producto'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row three">
              <div className="field">
                <label htmlFor="prod-sku">SKU / Código</label>
                <input
                  id="prod-sku"
                  value={sku}
                  disabled={editing !== 'new'}
                  onChange={(e) => setSku(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="prod-cat">Categoría</label>
                <input
                  id="prod-cat"
                  value={categoria}
                  onChange={(e) => setCategoria(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="prod-unit">Unidad</label>
                <input
                  id="prod-unit"
                  value={unidad}
                  onChange={(e) => setUnidad(e.target.value)}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="prod-name">Nombre del producto</label>
              <input
                id="prod-name"
                value={nombre}
                onChange={(e) => setNombre(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="prod-desc">Descripción</label>
              <input
                id="prod-desc"
                value={descripcion}
                onChange={(e) => setDescripcion(e.target.value)}
              />
            </div>
            <div className="form-row four">
              {editing === 'new' && (
                <div className="field">
                  <label htmlFor="prod-stock">Stock inicial</label>
                  <input
                    id="prod-stock"
                    type="number"
                    min="0"
                    step="0.001"
                    value={stockInicial}
                    onChange={(e) => setStockInicial(e.target.value)}
                  />
                </div>
              )}
              <div className="field">
                <label htmlFor="prod-min">Stock mínimo</label>
                <input
                  id="prod-min"
                  type="number"
                  min="0"
                  step="0.001"
                  value={stockMinimo}
                  onChange={(e) => setStockMinimo(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="prod-cost">Costo unitario</label>
                <input
                  id="prod-cost"
                  type="number"
                  min="0"
                  step="0.01"
                  value={costo}
                  onChange={(e) => setCosto(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="prod-price">Precio de venta</label>
                <input
                  id="prod-price"
                  type="number"
                  min="0"
                  step="0.01"
                  value={precio}
                  onChange={(e) => setPrecio(e.target.value)}
                />
              </div>
            </div>
            <label className="inline-check">
              <input
                type="checkbox"
                checked={aplicaIva}
                onChange={(e) => setAplicaIva(e.target.checked)}
              />{' '}
              Aplica IVA en compras y ventas
            </label>
            {formError && <div className="error">{formError}</div>}
          </div>
        </Modal>
      )}

      {adjusting && (
        <Modal
          kicker={`${adjusting.sku} · Stock actual: ${fmtQty(adjusting.stock_actual)}`}
          title={`Ajustar inventario: ${adjusting.nombre}`}
          onClose={() => setAdjusting(null)}
          footer={
            <>
              <button type="button" className="ghost" onClick={() => setAdjusting(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="primary"
                disabled={saving}
                onClick={() => void submitAdjust()}
              >
                {saving ? 'Aplicando…' : 'Aplicar ajuste'}
              </button>
            </>
          }
        >
          <div className="form-stack">
            <div className="form-row">
              <div className="field">
                <label htmlFor="adj-tipo">Tipo de ajuste</label>
                <select
                  id="adj-tipo"
                  value={adjTipo}
                  onChange={(e) =>
                    setAdjTipo(e.target.value as 'ajuste_entrada' | 'ajuste_salida')
                  }
                >
                  <option value="ajuste_entrada">Entrada de inventario (+)</option>
                  <option value="ajuste_salida">Salida / merma de inventario (-)</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="adj-qty">Cantidad</label>
                <input
                  id="adj-qty"
                  type="number"
                  min="0.001"
                  step="0.001"
                  value={adjCantidad}
                  onChange={(e) => setAdjCantidad(e.target.value)}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor="adj-cost">Costo unitario</label>
              <input
                id="adj-cost"
                type="number"
                min="0"
                step="0.01"
                value={adjCosto}
                onChange={(e) => setAdjCosto(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="adj-notes">Motivo / observación</label>
              <input
                id="adj-notes"
                value={adjNotas}
                placeholder="Ej. Conteo físico mensual"
                onChange={(e) => setAdjNotas(e.target.value)}
              />
            </div>
            {formError && <div className="error">{formError}</div>}
          </div>
        </Modal>
      )}
    </div>
  );
}
