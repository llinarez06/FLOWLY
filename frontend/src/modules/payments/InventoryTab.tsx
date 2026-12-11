import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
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
  type TaxCondition,
  type Warehouse,
} from '../../core/treasury';
import { Icon } from '../../components/Icon';
import { Modal } from '../../components/Modal';

type Props = {
  companyId: string;
  products: Product[];
  warehouses: Warehouse[];
  initialWarehouseFilter?: string;
  movements: InventoryMovement[];
  currency: string;
  onRefresh: () => Promise<void>;
  onNotice: (msg: string) => void;
};

export function InventoryTab({
  companyId,
  products,
  warehouses,
  initialWarehouseFilter = '',
  movements,
  currency,
  onRefresh,
  onNotice,
}: Props) {
  const companyQuery = companyId ? `?empresa_id=${encodeURIComponent(companyId)}` : '';
  const [query, setQuery] = useState('');
  const [warehouseFilter, setWarehouseFilter] = useState(initialWarehouseFilter);
  const [categoryFilter, setCategoryFilter] = useState('');

  useEffect(() => {
    setWarehouseFilter(initialWarehouseFilter);
  }, [initialWarehouseFilter, companyId]);

  const [editing, setEditing] = useState<Product | 'new' | null>(null);
  const [sku, setSku] = useState('');
  const [nombre, setNombre] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [categoria, setCategoria] = useState('General');
  const [unidad, setUnidad] = useState('unidad');
  const [almacenId, setAlmacenId] = useState('');
  const [stockInicial, setStockInicial] = useState('0');
  const [stockMinimo, setStockMinimo] = useState('5');
  const [costo, setCosto] = useState('0');
  const [precio, setPrecio] = useState('0');
  const [condicionFiscal, setCondicionFiscal] = useState<TaxCondition>('gravable');
  const [porcentajeRetencion, setPorcentajeRetencion] = useState('0');
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [adjusting, setAdjusting] = useState<Product | null>(null);
  const [adjTipo, setAdjTipo] = useState<'ajuste_entrada' | 'ajuste_salida'>('ajuste_entrada');
  const [adjCantidad, setAdjCantidad] = useState('1');
  const [adjCosto, setAdjCosto] = useState('');
  const [adjNotas, setAdjNotas] = useState('');

  const activeWarehouses = useMemo(() => warehouses.filter((w) => w.activo), [warehouses]);

  const categories = useMemo(() => {
    const set = new Set<string>();
    for (const p of products) {
      if (p.categoria && p.categoria.trim()) set.add(p.categoria.trim());
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b, 'es'));
  }, [products]);

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    return products.filter((p) => {
      if (warehouseFilter === '__none__' && p.almacen_id) return false;
      if (warehouseFilter && warehouseFilter !== '__none__' && p.almacen_id !== warehouseFilter) {
        return false;
      }
      if (categoryFilter && p.categoria.trim().toLowerCase() !== categoryFilter.toLowerCase()) {
        return false;
      }
      if (!term) return true;
      return [p.sku, p.nombre, p.categoria, p.almacen_nombre ?? '', p.almacen_ubicacion ?? ''].some(
        (v) => v.toLowerCase().includes(term),
      );
    });
  }, [products, query, warehouseFilter, categoryFilter]);

  const hasFilters = Boolean(query.trim() || warehouseFilter || categoryFilter);

  function openNew() {
    setEditing('new');
    setSku(`PRD-${String(products.length + 1).padStart(3, '0')}`);
    setNombre('');
    setDescripcion('');
    setCategoria('General');
    setUnidad('unidad');
    setAlmacenId(
      warehouseFilter && warehouseFilter !== '__none__'
        ? warehouseFilter
        : activeWarehouses[0]?.id ?? '',
    );
    setStockInicial('0');
    setStockMinimo('5');
    setCosto('0');
    setPrecio('0');
    setCondicionFiscal('gravable');
    setPorcentajeRetencion('0');
    setFormError(null);
  }

  function openEdit(p: Product) {
    const cond: TaxCondition =
      p.condicion_fiscal === 'exento' || !p.aplica_iva ? 'exento' : 'gravable';
    setEditing(p);
    setSku(p.sku);
    setNombre(p.nombre);
    setDescripcion(p.descripcion ?? '');
    setCategoria(p.categoria);
    setUnidad(p.unidad);
    setAlmacenId(p.almacen_id ?? '');
    setStockMinimo(String(toNum(p.stock_minimo)));
    setCosto(String(toNum(p.costo_unitario)));
    setPrecio(String(toNum(p.precio_venta)));
    setCondicionFiscal(cond);
    setPorcentajeRetencion(cond === 'exento' ? '0' : String(toNum(p.porcentaje_retencion)));
    setFormError(null);
  }

  function onTaxConditionChange(next: TaxCondition) {
    setCondicionFiscal(next);
    if (next === 'exento') {
      setPorcentajeRetencion('0');
    }
  }

  async function saveProduct() {
    if (!nombre.trim() || (editing === 'new' && !sku.trim())) {
      setFormError('SKU y nombre del producto son obligatorios.');
      return;
    }
    const retVal = condicionFiscal === 'gravable' ? Number(porcentajeRetencion) || 0 : 0;
    if (condicionFiscal === 'gravable' && (retVal < 0 || retVal > 100)) {
      setFormError('El porcentaje de retención debe estar entre 0 y 100 %.');
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      const isGravable = condicionFiscal === 'gravable';
      if (editing === 'new') {
        await apiPost(`/treasury/products${companyQuery}`, {
          sku: sku.trim(),
          nombre: nombre.trim(),
          descripcion: descripcion.trim() || null,
          categoria: categoria.trim() || 'General',
          unidad: unidad.trim() || 'unidad',
          almacen_id: almacenId || null,
          stock_actual: Number(stockInicial) || 0,
          stock_minimo: Number(stockMinimo) || 0,
          costo_unitario: Number(costo) || 0,
          precio_venta: Number(precio) || 0,
          condicion_fiscal: condicionFiscal,
          porcentaje_retencion: retVal,
          aplica_iva: isGravable,
        });
        onNotice(`Producto «${nombre.trim()}» agregado al inventario.`);
      } else if (editing) {
        await apiPatch(`/treasury/products/${editing.id}`, {
          nombre: nombre.trim(),
          descripcion: descripcion.trim() || null,
          categoria: categoria.trim() || 'General',
          unidad: unidad.trim() || 'unidad',
          almacen_id: almacenId || null,
          stock_minimo: Number(stockMinimo) || 0,
          costo_unitario: Number(costo) || 0,
          precio_venta: Number(precio) || 0,
          condicion_fiscal: condicionFiscal,
          porcentaje_retencion: retVal,
          aplica_iva: isGravable,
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
              Clasifica tus productos por almacén, categoría y condición fiscal (Exento o Gravable
              con retención). {filtered.length} de {products.length} producto(s).
            </p>
          </div>
          <div className="table-tools">
            <label className="search-input" htmlFor="inv-search">
              <Icon name="search" size={15} />
              <input
                id="inv-search"
                placeholder="Filtrar por producto o SKU…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <select
              aria-label="Filtrar por almacén"
              value={warehouseFilter}
              onChange={(e) => setWarehouseFilter(e.target.value)}
            >
              <option value="">Todos los almacenes</option>
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.codigo} · {w.nombre}
                </option>
              ))}
              <option value="__none__">Sin almacén</option>
            </select>
            <select
              aria-label="Filtrar por categoría"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="">Todas las categorías</option>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            {hasFilters && (
              <button
                type="button"
                className="ghost btn-inline"
                onClick={() => {
                  setQuery('');
                  setWarehouseFilter('');
                  setCategoryFilter('');
                }}
              >
                <Icon name="x" size={14} /> Limpiar
              </button>
            )}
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
                <th>Almacén</th>
                <th>Categoría</th>
                <th>Condición fiscal</th>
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
                const isExento = p.condicion_fiscal === 'exento' || !p.aplica_iva;
                const retPct = toNum(p.porcentaje_retencion);
                return (
                  <tr key={p.id}>
                    <td className="mono">{p.sku}</td>
                    <td>
                      <div className="cell-main">{p.nombre}</div>
                      <div className="cell-sub">{p.unidad}</div>
                    </td>
                    <td>
                      {p.almacen_nombre ? (
                        <>
                          <div className="cell-main">{p.almacen_nombre}</div>
                          {p.almacen_ubicacion && (
                            <div className="cell-sub">{p.almacen_ubicacion}</div>
                          )}
                        </>
                      ) : (
                        <span className="muted">Sin asignar</span>
                      )}
                    </td>
                    <td>{p.categoria}</td>
                    <td>
                      {isExento ? (
                        <span className="pill neutral subtle">Exento</span>
                      ) : (
                        <div>
                          <span className="pill ok subtle">Gravable</span>
                          <div className="cell-sub">Retención: {retPct}%</div>
                        </div>
                      )}
                    </td>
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
                  <td colSpan={10} className="empty">
                    {hasFilters
                      ? 'Ningún producto coincide con los filtros seleccionados.'
                      : 'Sin productos registrados. Crea el primero para operar compras y ventas.'}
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
            <div className="form-row">
              <div className="field">
                <label htmlFor="prod-name">Nombre del producto</label>
                <input
                  id="prod-name"
                  value={nombre}
                  onChange={(e) => setNombre(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="prod-wh">Almacén</label>
                <select
                  id="prod-wh"
                  value={almacenId}
                  onChange={(e) => setAlmacenId(e.target.value)}
                >
                  <option value="">Sin almacén asignado</option>
                  {activeWarehouses.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.codigo} · {w.nombre} ({w.ubicacion})
                    </option>
                  ))}
                </select>
                {activeWarehouses.length === 0 && (
                  <small className="muted">
                    No hay almacenes en esta empresa.{' '}
                    <Link to="/warehouses">Crear almacén en Configuración</Link>
                  </small>
                )}
              </div>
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
            <div className="form-row">
              <div className="field">
                <label htmlFor="prod-tax">Condición fiscal</label>
                <select
                  id="prod-tax"
                  value={condicionFiscal}
                  onChange={(e) => onTaxConditionChange(e.target.value as TaxCondition)}
                >
                  <option value="gravable">Gravable</option>
                  <option value="exento">Exento</option>
                </select>
              </div>
              {condicionFiscal === 'gravable' ? (
                <div className="field">
                  <label htmlFor="prod-ret">Porcentaje de retención (%)</label>
                  <input
                    id="prod-ret"
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    value={porcentajeRetencion}
                    placeholder="Ej. 75"
                    onChange={(e) => setPorcentajeRetencion(e.target.value)}
                  />
                </div>
              ) : (
                <div className="field">
                  <label>Porcentaje de retención</label>
                  <p className="muted" style={{ paddingTop: '0.55rem' }}>
                    Producto exento: no aplica porcentaje de retención.
                  </p>
                </div>
              )}
            </div>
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
