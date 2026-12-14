import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { apiGet, apiPost } from '../core/api';
import { useAuth } from '../core/auth';
import { Icon, type IconName } from './Icon';

export type NotificationCategory =
  | 'tareas_pendientes'
  | 'documentos_vencidos'
  | 'ordenes_compra'
  | 'cxp_pagos'
  | 'inventario_bajo'
  | 'notas_entrega'
  | 'documento_cargado'
  | 'caso_creado';

export type NotificationItem = {
  key: string;
  categoria: NotificationCategory;
  modulo: string;
  severidad: 'critical' | 'warning' | 'info';
  titulo: string;
  mensaje: string;
  ruta: string;
  leida: boolean;
  actor_nombre: string;
  created_at: string;
};

export type NotificationsResponse = {
  unread_total: number;
  total: number;
  resumen: Record<NotificationCategory, number>;
  items: NotificationItem[];
};

type FilterKey = 'all' | 'unread' | 'tareas' | 'documentos' | 'tesoreria' | 'inventario';

const CATEGORY_META: Record<NotificationCategory, { label: string; icon: IconName }> = {
  tareas_pendientes: { label: 'Tarea pendiente', icon: 'inbox' },
  documentos_vencidos: { label: 'Vencimiento', icon: 'triangle-alert' },
  ordenes_compra: { label: 'Orden de compra', icon: 'clipboard-check' },
  cxp_pagos: { label: 'CxP / Pago', icon: 'banknote' },
  inventario_bajo: { label: 'Bajo stock', icon: 'target' },
  notas_entrega: { label: 'Nota de entrega', icon: 'file-text' },
  documento_cargado: { label: 'Documento cargado', icon: 'upload' },
  caso_creado: { label: 'Nuevo expediente', icon: 'folder' },
};

const FILTER_TABS: { key: FilterKey; label: string }[] = [
  { key: 'all', label: 'Todas' },
  { key: 'unread', label: 'No leídas' },
  { key: 'tareas', label: 'Tareas' },
  { key: 'documentos', label: 'Docs y casos' },
  { key: 'tesoreria', label: 'Pagos y CxP' },
  { key: 'inventario', label: 'Stock' },
];

function fmtRelative(iso: string): string {
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return '';
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return 'ahora';
  const min = Math.floor(diffSec / 60);
  if (min < 60) return `hace ${min} min`;
  const hrs = Math.floor(min / 60);
  if (hrs < 24) return `hace ${hrs} h`;
  const days = Math.floor(hrs / 24);
  if (days === 1) return 'ayer';
  return `hace ${days} d`;
}

function matchesFilter(item: NotificationItem, filter: FilterKey): boolean {
  if (filter === 'all') return true;
  if (filter === 'unread') return !item.leida;
  if (filter === 'tareas') return item.categoria === 'tareas_pendientes';
  if (filter === 'documentos') {
    return (
      item.categoria === 'documentos_vencidos' ||
      item.categoria === 'documento_cargado' ||
      item.categoria === 'caso_creado'
    );
  }
  if (filter === 'tesoreria') {
    return (
      item.categoria === 'ordenes_compra' ||
      item.categoria === 'cxp_pagos' ||
      item.categoria === 'notas_entrega'
    );
  }
  if (filter === 'inventario') return item.categoria === 'inventario_bajo';
  return true;
}

export function NotificationBell() {
  const token = useAuth((s) => s.accessToken);
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState<FilterKey>('all');
  const [data, setData] = useState<NotificationsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const inFlightRef = useRef(false);

  const load = useCallback(
    async (silent = true) => {
      if (!token || inFlightRef.current) return;
      inFlightRef.current = true;
      if (!silent) setLoading(true);
      try {
        const resp = await apiGet<NotificationsResponse>('/notifications?limit=80');
        setData(resp);
      } catch {
        // silencioso: no interrumpir la navegación si falla el polling
      } finally {
        inFlightRef.current = false;
        if (!silent) setLoading(false);
      }
    },
    [token],
  );

  useEffect(() => {
    void load(true);
  }, [load]);

  // Refresco periódico (45 s) y con debounce (300 ms) al recibir ráfagas de mutaciones.
  useEffect(() => {
    if (!token) return;
    let debounceTimer: number | null = null;
    const onRefresh = () => {
      if (debounceTimer !== null) window.clearTimeout(debounceTimer);
      debounceTimer = window.setTimeout(() => {
        debounceTimer = null;
        void load(true);
      }, 300);
    };
    window.addEventListener('flowly:notifications-refresh', onRefresh);
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void load(true);
    }, 45_000);
    return () => {
      window.removeEventListener('flowly:notifications-refresh', onRefresh);
      window.clearInterval(timer);
      if (debounceTimer !== null) window.clearTimeout(debounceTimer);
    };
  }, [token, load]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const items = useMemo(() => data?.items ?? [], [data]);
  const unreadTotal = data?.unread_total ?? 0;
  const hasCriticalUnread = useMemo(
    () => items.some((it) => !it.leida && it.severidad === 'critical'),
    [items],
  );
  const visibleItems = useMemo(
    () => items.filter((it) => matchesFilter(it, filter)),
    [items, filter],
  );

  async function onOpenToggle() {
    const next = !open;
    setOpen(next);
    if (next) void load(false);
  }

  async function markOneAndNavigate(item: NotificationItem) {
    setOpen(false);
    if (!item.leida) {
      setData((prev) =>
        prev
          ? {
              ...prev,
              unread_total: Math.max(0, prev.unread_total - 1),
              items: prev.items.map((it) => (it.key === item.key ? { ...it, leida: true } : it)),
            }
          : prev,
      );
      try {
        await apiPost('/notifications/read', { keys: [item.key], mark_all: false });
      } catch {
        // se sincroniza en el siguiente refresco
      }
    }
    navigate(item.ruta || '/');
  }

  async function markAllRead() {
    if (unreadTotal <= 0) return;
    setData((prev) =>
      prev
        ? {
            ...prev,
            unread_total: 0,
            items: prev.items.map((it) => ({ ...it, leida: true })),
          }
        : prev,
    );
    try {
      await apiPost('/notifications/read', { keys: [], mark_all: true });
    } catch {
      void load(true);
    }
  }

  return (
    <div className="notif-wrap" ref={wrapRef}>
      <button
        type="button"
        className={`notif-trigger${unreadTotal > 0 ? ' has-unread' : ''}${hasCriticalUnread ? ' critical' : ''}`}
        onClick={() => void onOpenToggle()}
        aria-label={
          unreadTotal > 0
            ? `Notificaciones (${unreadTotal} sin leer)`
            : 'Notificaciones'
        }
        aria-haspopup="dialog"
        aria-expanded={open}
        title="Notificaciones"
      >
        <Icon name="bell" size={20} />
        {unreadTotal > 0 && (
          <span className="notif-badge">{unreadTotal > 99 ? '99+' : unreadTotal}</span>
        )}
      </button>

      {open && (
        <div className="notif-panel" role="dialog" aria-label="Centro de notificaciones">
          <header className="notif-head">
            <div className="notif-head-title">
              <strong>Notificaciones</strong>
              {unreadTotal > 0 && (
                <span className="notif-head-count">{unreadTotal} sin leer</span>
              )}
            </div>
            <div className="notif-head-actions">
              <button
                type="button"
                className="notif-action-btn"
                onClick={() => void load(false)}
                title="Actualizar notificaciones"
                aria-label="Actualizar notificaciones"
              >
                <Icon name="refresh" size={14} className={loading ? 'spin' : undefined} />
              </button>
              {unreadTotal > 0 && (
                <button
                  type="button"
                  className="notif-mark-all"
                  onClick={() => void markAllRead()}
                >
                  Marcar todas
                </button>
              )}
            </div>
          </header>

          <div className="notif-filters" role="tablist" aria-label="Filtrar notificaciones">
            {FILTER_TABS.map((tab) => (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={filter === tab.key}
                className={`notif-filter-chip${filter === tab.key ? ' on' : ''}`}
                onClick={() => setFilter(tab.key)}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="notif-list">
            {loading && !data ? (
              <p className="notif-empty">Cargando notificaciones…</p>
            ) : visibleItems.length === 0 ? (
              <p className="notif-empty">
                {filter === 'unread'
                  ? 'Estás al día: no tienes notificaciones sin leer.'
                  : 'Sin notificaciones en esta categoría.'}
              </p>
            ) : (
              visibleItems.map((item) => {
                const meta = CATEGORY_META[item.categoria] ?? {
                  label: item.modulo,
                  icon: 'bell' as IconName,
                };
                return (
                  <button
                    key={item.key}
                    type="button"
                    className={`notif-item sev-${item.severidad}${item.leida ? ' read' : ' unread'}`}
                    onClick={() => void markOneAndNavigate(item)}
                  >
                    <span className={`notif-item-ico sev-${item.severidad}`} aria-hidden="true">
                      <Icon name={meta.icon} size={15} />
                    </span>
                    <div className="notif-item-body">
                      <div className="notif-item-top">
                        <span className="notif-item-cat">{meta.label}</span>
                        <span className="notif-item-when">{fmtRelative(item.created_at)}</span>
                      </div>
                      <span className="notif-item-title">{item.titulo}</span>
                      {item.mensaje && <span className="notif-item-msg">{item.mensaje}</span>}
                    </div>
                    {!item.leida && <span className="notif-dot" aria-label="Sin leer" />}
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
