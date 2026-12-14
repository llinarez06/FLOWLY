import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useCallback, useEffect, useMemo, useRef, useState, type FocusEvent } from 'react';
import { can, useAuth } from '../core/auth';
import { Icon, type IconName } from '../components/Icon';
import { FlowlyMark, FlowlyWordmark } from '../components/FlowlyLogo';
import { HelpChatbot } from '../components/HelpChatbot';
import { ModuleGuide } from '../components/ModuleGuide';
import { NotificationBell } from '../components/NotificationBell';

type NavItem = {
  to: string;
  icon: IconName;
  label: string;
  ready: boolean;
  module?: string;
  platformOnly?: boolean;
};

type NavSection = {
  label: string;
  items: NavItem[];
};

const NAV_SECTIONS: NavSection[] = [
  {
    label: 'Operación',
    items: [
      { to: '/', icon: 'layout-dashboard', label: 'Panel de control', ready: true },
      { to: '/tasks', icon: 'inbox', label: 'Tareas y bandeja', ready: true, module: 'tareas' },
      { to: '/cases', icon: 'folder', label: 'Casos y expedientes', ready: true, module: 'entidades' },
      { to: '/documents', icon: 'file-text', label: 'Documentos', ready: true, module: 'documentos' },
      { to: '/alerts', icon: 'bell', label: 'Alertas', ready: true, module: 'alertas' },
      { to: '/hr', icon: 'user', label: 'Recursos humanos', ready: true, module: 'entidades' },
      { to: '/pos', icon: 'shopping-cart', label: 'POS / Caja', ready: true, module: 'pos' },
    ],
  },
  {
    label: 'Análisis y control',
    items: [
      { to: '/reports', icon: 'bar-chart-3', label: 'Reportes y dashboards', ready: true, module: 'reportes' },
      { to: '/audit', icon: 'fingerprint', label: 'Auditoría', ready: true, module: 'auditoria' },
      { to: '/payments', icon: 'banknote', label: 'Pagos y tesorería', ready: true, module: 'pagos' },
    ],
  },
  {
    label: 'Configuración',
    items: [
      { to: '/tenants', icon: 'building-2', label: 'Organizaciones', ready: true, platformOnly: true },
      { to: '/companies', icon: 'building-2', label: 'Empresas', ready: true, module: 'pagos' },
      { to: '/branches', icon: 'building-2', label: 'Sucursales / Tiendas', ready: true, module: 'sucursales' },
      { to: '/warehouses', icon: 'database', label: 'Almacenes', ready: true, module: 'pagos' },
      { to: '/users', icon: 'users', label: 'Usuarios', ready: true, module: 'usuarios' },
      { to: '/rbac/roles', icon: 'shield-check', label: 'Roles y permisos', ready: true, module: 'rbac' },
      { to: '/workflows', icon: 'workflow', label: 'Workflows', ready: true, module: 'workflows' },
      { to: '/taxonomy', icon: 'sliders-horizontal', label: 'Definiciones de caso', ready: true, module: 'taxonomia' },
      { to: '/dictionaries', icon: 'database', label: 'Diccionarios documentales', ready: true, module: 'diccionarios' },
    ],
  },
];

export function Layout() {
  const me = useAuth((s) => s.me);
  const loadMe = useAuth((s) => s.loadMe);
  const logout = useAuth((s) => s.logout);
  const navigate = useNavigate();
  const location = useLocation();
  // Por defecto el menú es una barra de íconos que se expande al pasar el mouse.
  // El botón del borde lo fija abierto (preferencia guardada en el navegador).
  const [pinned, setPinned] = useState(() => {
    if (typeof window === 'undefined') return false;
    try {
      return window.localStorage.getItem('gdd.sidebar.pinned') === '1';
    } catch {
      return false;
    }
  });
  const [peek, setPeek] = useState(false);
  const peekTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    try {
      window.localStorage.setItem('gdd.sidebar.pinned', pinned ? '1' : '0');
    } catch {
      // almacenamiento no disponible: la preferencia dura solo esta sesión
    }
  }, [pinned]);

  useEffect(() => () => window.clearTimeout(peekTimer.current), []);

  // Pequeña demora al abrir (evita abrirlo al cruzar el cursor) y al cerrar
  // (evita parpadeos al rozar el borde).
  const schedulePeek = useCallback((open: boolean, delay: number) => {
    window.clearTimeout(peekTimer.current);
    peekTimer.current = window.setTimeout(() => setPeek(open), delay);
  }, []);

  const canHover = () =>
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(hover: hover) and (min-width: 901px)').matches;

  function onSidebarEnter() {
    if (!pinned && canHover()) schedulePeek(true, 120);
  }

  function onSidebarLeave() {
    if (!pinned) schedulePeek(false, 240);
  }

  // Navegación con teclado: el menú se abre mientras el foco esté dentro.
  function onSidebarFocus() {
    if (!pinned) schedulePeek(true, 0);
  }

  function onSidebarBlur(e: FocusEvent<HTMLElement>) {
    if (!pinned && !e.currentTarget.contains(e.relatedTarget as Node | null)) {
      schedulePeek(false, 0);
    }
  }

  function togglePinned() {
    window.clearTimeout(peekTimer.current);
    setPeek(false);
    setPinned((current) => !current);
  }

  const collapsed = !pinned && !peek;

  const [mobileOpen, setMobileOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement | null>(null);

  // En móvil el menú es un panel lateral: se cierra al navegar o con Escape.
  useEffect(() => {
    setMobileOpen(false);
    setUserMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileOpen]);

  useEffect(() => {
    if (!userMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setUserMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKey);
    };
  }, [userMenuOpen]);

  useEffect(() => {
    if (!me) void loadMe();
  }, [me, loadMe]);

  async function onLogout() {
    await logout();
    navigate('/login', { replace: true });
  }

  const initial = (me?.full_name || me?.email || '?').trim().charAt(0).toUpperCase();

  const currentLabel = useMemo(() => {
    const items = NAV_SECTIONS.flatMap((section) => section.items).sort(
      (a, b) => b.to.length - a.to.length,
    );
    const match = items.find(
      (item) =>
        item.to === location.pathname ||
        (item.to !== '/' && location.pathname.startsWith(`${item.to}/`)),
    );
    return match?.label ?? 'Panel de control';
  }, [location.pathname]);

  const visibleSections = useMemo(() => {
    const enforcePerms = Boolean(me && !me.is_super_admin && me.permissions);
    return NAV_SECTIONS.map((section) => ({
      ...section,
      items: section.items.filter((item) => {
        if (item.platformOnly) return Boolean(me?.is_platform_admin);
        if (!enforcePerms) return true;
        return !item.module || can(me, item.module, 'leer');
      }),
    })).filter((section) => section.items.length > 0);
  }, [me]);

  return (
    <div
      className={`layout${pinned ? '' : ' rail'}${peek ? ' peek' : ''}${collapsed ? ' collapsed' : ''}${mobileOpen ? ' nav-open' : ''}`}
    >
      <div className="nav-backdrop" onClick={() => setMobileOpen(false)} aria-hidden="true" />
      <aside
        className="sidebar"
        aria-label="Navegación principal"
        onMouseEnter={onSidebarEnter}
        onMouseLeave={onSidebarLeave}
        onFocus={onSidebarFocus}
        onBlur={onSidebarBlur}
      >
        <button
          type="button"
          className="sidebar-toggle"
          onClick={togglePinned}
          aria-label={pinned ? 'Mostrar el menú solo al pasar el mouse' : 'Fijar el menú abierto'}
          aria-pressed={pinned}
          title={pinned ? 'Mostrar el menú solo al pasar el mouse' : 'Fijar el menú abierto'}
        >
          <Icon name={pinned ? 'chevron-left' : 'chevron-right'} size={15} />
        </button>

        <div className="brand">
          <FlowlyMark size={36} />
          <FlowlyWordmark subtitle="Gestión y tesorería" />
        </div>

        <nav>
          {visibleSections.map((section) => (
            <div className="nav-section" key={section.label}>
              <div className="section-label">{section.label}</div>
              {section.items.map((item) =>
                item.ready ? (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === '/'}
                    title={item.label}
                    className={({ isActive }) => (isActive ? 'active' : '')}
                  >
                    <Icon name={item.icon} size={18} />
                    <span className="lbl">{item.label}</span>
                  </NavLink>
                ) : (
                  <a key={item.to} className="disabled" title={`${item.label} — próximamente`}>
                    <Icon name={item.icon} size={18} />
                    <span className="lbl">{item.label}</span>
                    <span className="badge-pronto">Pronto</span>
                  </a>
                ),
              )}
            </div>
          ))}
        </nav>

        <div className="footer">
          <span className="sidebar-version">
            <span className="dot" /> Flowly · v0.1.0
          </span>
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="icon-btn menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="Abrir menú"
              aria-expanded={mobileOpen}
            >
              <Icon name="menu" size={18} />
            </button>
            <div className="topbar-breadcrumb">
              <span className="crumb-root">Flowly</span>
              <Icon name="chevron-right" size={13} />
              <strong>{currentLabel}</strong>
            </div>
          </div>
          <div className="topbar-actions">
            <span className="topbar-pill">
              <Icon name="shield-check" size={14} />{' '}
              <span className="pill-text">Entorno seguro</span>
            </span>
            <NotificationBell />
            <div className="topbar-user-menu" ref={userMenuRef}>
              <button
                type="button"
                className="topbar-user"
                onClick={() => setUserMenuOpen((open) => !open)}
                aria-haspopup="menu"
                aria-expanded={userMenuOpen}
                aria-label="Menú de usuario"
              >
                <span className="avatar">{initial}</span>
                <span className="meta">
                  <span className="name">{me?.full_name || me?.email || 'Usuario'}</span>
                  {me?.email && me?.full_name && <span className="mail">{me.email}</span>}
                </span>
                <Icon name="chevron-down" size={14} className="ico chev" />
              </button>
              {userMenuOpen && (
                <div className="user-dropdown" role="menu">
                  <div className="user-dropdown-head">
                    <span className="name">{me?.full_name || me?.email || 'Usuario'}</span>
                    {me?.email && me?.full_name && <span className="mail">{me.email}</span>}
                  </div>
                  <button
                    type="button"
                    role="menuitem"
                    className="user-dropdown-item logout"
                    onClick={() => {
                      setUserMenuOpen(false);
                      void onLogout();
                    }}
                  >
                    <Icon name="log-out" size={16} />
                    <span>Cerrar sesión</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
        <div className="content">
          <ModuleGuide />
          <Outlet />
        </div>
      </main>
      <HelpChatbot />
    </div>
  );
}
