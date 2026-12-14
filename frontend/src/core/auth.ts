/**
 * Zustand auth store — kept small on purpose.
 * Tokens live in memory (not localStorage) to reduce XSS blast radius;
 * the refresh token is re-used in-tab via zustand persistence to sessionStorage
 * so a refresh survives page reload but not a browser restart.
 *
 * `bootstrap()` restores the session after a reload: if there is a persisted
 * refresh token but no access token, it performs a silent refresh and reloads
 * the profile before the router decides where to send the user.
 */
import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';

const BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.PROD ? '/api/v1' : 'http://localhost:8000/api/v1');

// StrictMode (dev) ejecuta bootstrap() dos veces. Sin deduplicación, las dos
// llamadas usan el mismo refresh token, la primera lo rota y la segunda recibe
// 401, cerrando la sesión. Compartimos la promesa en vuelo.
let refreshInFlight: Promise<boolean> | null = null;

type LoginResponse = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  must_change_password: boolean;
};

export type Me = {
  id: string;
  tenant_id: string;
  tenant_slug?: string;
  tenant_name?: string;
  email: string;
  full_name: string;
  role_ids: string[];
  is_super_admin: boolean;
  is_platform_admin?: boolean;
  sucursal_id?: string | null;
  sucursal_codigo?: string | null;
  sucursal_nombre?: string | null;
  sucursal_tipo?: string | null;
  sucursal_empresa_id?: string | null;
  sucursal_empresa_nombre?: string | null;
  permissions?: Record<string, string[]>;
};

export function can(me: Me | null, module: string, action = 'leer'): boolean {
  if (!me) return false;
  if (me.is_super_admin) return true;
  if (!me.permissions) return false;
  return Boolean(me.permissions[module]?.includes(action));
}

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  me: Me | null;
  mustChangePassword: boolean;
  booted: boolean;
  login: (tenantSlug: string, email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  silentRefresh: () => Promise<boolean>;
  loadMe: () => Promise<void>;
  bootstrap: () => Promise<void>;
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
}

export const useAuth = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      me: null,
      mustChangePassword: false,
      booted: false,

      async login(tenantSlug, email, password) {
        const resp = await fetch(`${BASE_URL}/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ tenant_slug: tenantSlug, email, password }),
        });
        if (!resp.ok) {
          const body = await resp.json().catch(() => ({}));
          throw new Error(body.detail || 'Credenciales inválidas');
        }
        const t: LoginResponse = await resp.json();
        set({
          accessToken: t.access_token,
          refreshToken: t.refresh_token,
          mustChangePassword: t.must_change_password,
        });
        await get().loadMe();
      },

      async logout() {
        const rt = get().refreshToken;
        const at = get().accessToken;
        if (rt) {
          const headers: Record<string, string> = { 'Content-Type': 'application/json' };
          if (at) headers.Authorization = `Bearer ${at}`;
          await fetch(`${BASE_URL}/auth/logout`, {
            method: 'POST',
            headers,
            body: JSON.stringify({ refresh_token: rt }),
          }).catch(() => undefined);
        }
        set({ accessToken: null, refreshToken: null, me: null, mustChangePassword: false });
      },

      async silentRefresh() {
        if (refreshInFlight) return refreshInFlight;
        const run = (async () => {
          const rt = get().refreshToken;
          if (!rt) return false;
          const resp = await fetch(`${BASE_URL}/auth/refresh`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ refresh_token: rt }),
          });
          if (!resp.ok) {
            set({ accessToken: null, refreshToken: null, me: null, mustChangePassword: false });
            return false;
          }
          const t: LoginResponse = await resp.json();
          set({
            accessToken: t.access_token,
            refreshToken: t.refresh_token,
            mustChangePassword: t.must_change_password,
          });
          return true;
        })();
        refreshInFlight = run;
        try {
          return await run;
        } finally {
          refreshInFlight = null;
        }
      },

      async loadMe() {
        const at = get().accessToken;
        if (!at) return;
        const resp = await fetch(`${BASE_URL}/auth/me`, {
          headers: { Authorization: `Bearer ${at}` },
        });
        if (resp.ok) set({ me: (await resp.json()) as Me });
      },

      async bootstrap() {
        try {
          if (!get().accessToken && get().refreshToken) {
            await get().silentRefresh();
          }
          if (get().accessToken) {
            await get().loadMe();
          }
        } catch {
          // fallo de red o refresh inválido → se trata como sesión no iniciada
        } finally {
          set({ booted: true });
        }
      },

      async changePassword(currentPassword, newPassword) {
        const at = get().accessToken;
        if (!at) throw new Error('Sesión no válida. Inicia sesión de nuevo.');

        const sendChange = (token: string) =>
          fetch(`${BASE_URL}/auth/change-password`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
            body: JSON.stringify({
              current_password: currentPassword,
              new_password: newPassword,
            }),
          });

        let resp = await sendChange(at);
        let body: Record<string, unknown> = {};
        if (!resp.ok) {
          body = await resp.json().catch(() => ({}));
          const detail = body.detail;
          const isExpiredToken =
            resp.status === 401 &&
            (detail === 'Token inválido' ||
              (typeof detail === 'string' && detail.startsWith('Sesión expirada')));
          if (isExpiredToken && get().refreshToken) {
            const ok = await get().silentRefresh();
            const refreshedAt = get().accessToken;
            if (ok && refreshedAt) {
              resp = await sendChange(refreshedAt);
              body = resp.ok ? {} : await resp.json().catch(() => ({}));
            }
          }
        }
        if (!resp.ok) {
          const detail = body.detail;
          throw new Error(
            typeof detail === 'string' ? detail : 'No se pudo cambiar la contraseña',
          );
        }
        // El backend invalida las sesiones previas y devuelve un par de tokens nuevo.
        const t = (await resp.json().catch(() => null)) as LoginResponse | null;
        if (t?.access_token && t?.refresh_token) {
          set({
            accessToken: t.access_token,
            refreshToken: t.refresh_token,
            mustChangePassword: false,
          });
        } else {
          set({ mustChangePassword: false });
        }
        await get().loadMe();
      },
    }),
    {
      name: 'gdd-auth',
      storage: createJSONStorage(() => sessionStorage),
      partialize: (s) => ({
        refreshToken: s.refreshToken,
        mustChangePassword: s.mustChangePassword,
      }),
    },
  ),
);
