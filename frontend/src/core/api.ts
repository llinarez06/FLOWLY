/**
 * Thin fetch wrapper.
 * - Attaches the current access token
 * - Attempts a silent refresh on 401 (Sprint 2 will make it queue-aware)
 * - Sets Content-Type: application/json only for JSON bodies (never for FormData)
 * - Throws { status, problem } on non-2xx with RFC-7807 body
 */
import { useAuth } from './auth';

const BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.PROD ? '/api/v1' : 'http://localhost:8000/api/v1');

function fallbackErrorMessage(status: number): string {
  if (status === 413) return 'El archivo es demasiado grande para procesarlo.';
  if (status === 429) return 'Demasiadas solicitudes seguidas. Espera un momento e intenta de nuevo.';
  if (status === 502 || status === 503) {
    return 'El servicio está temporalmente no disponible. Intenta nuevamente en unos segundos.';
  }
  if (status === 504) return 'La operación tardó demasiado en responder. Intenta con un archivo más pequeño.';
  return status ? `Error del servidor (HTTP ${status})` : 'Error de comunicación con el servidor';
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public problem: Record<string, unknown>,
  ) {
    super(
      String(
        problem.detail ?? problem.title ?? problem.error ?? fallbackErrorMessage(status),
      ),
    );
    this.name = 'ApiError';
  }
}

async function raw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const isFormData =
    typeof FormData !== 'undefined' && init.body instanceof FormData;
  if (!isFormData && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const token = useAuth.getState().accessToken;
  if (token) headers.set('Authorization', `Bearer ${token}`);
  try {
    return await fetch(`${BASE_URL}${path}`, { ...init, headers });
  } catch {
    // El navegador no recibió respuesta (servidor detenido, red o CORS):
    // en vez de «TypeError: Failed to fetch» se explica qué revisar.
    throw new ApiError(0, {
      title: 'Sin conexión con el servidor',
      detail:
        'No se pudo contactar al servidor. Verifique que el backend esté en ejecución ' +
        '(docker compose ps) y vuelva a intentar.',
    });
  }
}

async function handle<T>(resp: Response): Promise<T> {
  if (resp.status === 204) return undefined as T;
  const body = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new ApiError(resp.status, body);
  return body as T;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let resp = await raw(path, init);
  if (resp.status === 401 && useAuth.getState().refreshToken) {
    const refreshed = await useAuth.getState().silentRefresh();
    if (refreshed) resp = await raw(path, init);
  }
  const result = await handle<T>(resp);
  const method = (init.method || 'GET').toUpperCase();
  if (
    method !== 'GET' &&
    !path.startsWith('/notifications') &&
    !path.startsWith('/auth/') &&
    typeof window !== 'undefined'
  ) {
    window.dispatchEvent(new Event('flowly:notifications-refresh'));
  }
  return result;
}

export const apiPost = <T,>(path: string, body?: unknown) =>
  api<T>(path, {
    method: 'POST',
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
export const apiGet = <T,>(path: string) => api<T>(path);
export const apiPut = <T,>(path: string, body?: unknown) =>
  api<T>(path, {
    method: 'PUT',
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
export const apiPatch = <T,>(path: string, body?: unknown) =>
  api<T>(path, {
    method: 'PATCH',
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
export const apiDelete = <T,>(path: string) => api<T>(path, { method: 'DELETE' });

/** Multipart upload: do NOT set Content-Type; the browser adds the boundary. */
export const apiForm = <T,>(path: string, form: FormData, method: 'POST' | 'PUT' = 'POST') =>
  api<T>(path, { method, body: form });

/** Binary download (returns a Blob, e.g. for document files). */
export async function download(path: string): Promise<Blob> {
  let resp = await raw(path, { method: 'GET' });
  if (resp.status === 401 && useAuth.getState().refreshToken) {
    const refreshed = await useAuth.getState().silentRefresh();
    if (refreshed) resp = await raw(path, { method: 'GET' });
  }
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new ApiError(resp.status, body);
  }
  return resp.blob();
}

/** POST que devuelve un archivo (p. ej. exportación CSV de un reporte). */
export async function downloadPost(path: string, body: unknown): Promise<Blob> {
  const init: RequestInit = { method: 'POST', body: JSON.stringify(body) };
  let resp = await raw(path, init);
  if (resp.status === 401 && useAuth.getState().refreshToken) {
    const refreshed = await useAuth.getState().silentRefresh();
    if (refreshed) resp = await raw(path, init);
  }
  if (!resp.ok) {
    const problem = await resp.json().catch(() => ({}));
    throw new ApiError(resp.status, problem);
  }
  return resp.blob();
}
