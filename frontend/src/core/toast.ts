import { create } from 'zustand';

export type ToastTone = 'ok' | 'error';

export type ToastItem = {
  id: number;
  tone: ToastTone;
  title: string;
  message: string;
};

type ToastState = {
  items: ToastItem[];
  push: (tone: ToastTone, message: string, title?: string) => number;
  dismiss: (id: number) => void;
  clear: () => void;
};

let nextId = 1;
const timers = new Map<number, ReturnType<typeof setTimeout>>();

export const useToast = create<ToastState>((set, get) => ({
  items: [],
  push: (tone, message, title) => {
    const clean = message.trim();
    if (!clean) return 0;
    const id = nextId++;
    const resolvedTitle =
      title ?? (tone === 'ok' ? 'Guardado correctamente' : 'Ocurrió un error');
    set((state) => ({
      items: [...state.items.slice(-3), { id, tone, title: resolvedTitle, message: clean }],
    }));
    const ms = tone === 'error' ? 6500 : 4500;
    const handle = setTimeout(() => {
      timers.delete(id);
      get().dismiss(id);
    }, ms);
    timers.set(id, handle);
    return id;
  },
  dismiss: (id) => {
    const t = timers.get(id);
    if (t) {
      clearTimeout(t);
      timers.delete(id);
    }
    set((state) => ({ items: state.items.filter((item) => item.id !== id) }));
  },
  clear: () => {
    for (const t of timers.values()) clearTimeout(t);
    timers.clear();
    set({ items: [] });
  },
}));

export const toast = {
  success: (message: string, title?: string) => useToast.getState().push('ok', message, title),
  error: (message: string, title?: string) => useToast.getState().push('error', message, title),
  dismiss: (id: number) => useToast.getState().dismiss(id),
  clear: () => useToast.getState().clear(),
};
