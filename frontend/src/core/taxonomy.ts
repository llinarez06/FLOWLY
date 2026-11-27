/** Tipos compartidos de taxonomía documental (case definitions). */

export type FieldType =
  | 'text'
  | 'number'
  | 'date'
  | 'datetime'
  | 'dictionary'
  | 'table'
  | 'checkbox';

export type TableColumnType = Exclude<FieldType, 'table'>;

export type TableColumn = {
  key: string;
  label: string;
  type: TableColumnType;
  required?: boolean;
  options?: string[];
  dictionary_id?: string | null;
};

export type FieldDefinition = {
  key: string;
  label: string;
  type: FieldType;
  required?: boolean;
  options?: string[];
  columns?: TableColumn[];
  dictionary_id?: string | null;
  order?: number;
  help_text?: string | null;
};

export type Category = {
  id: string;
  definicion_id: string;
  nombre: string;
  descripcion: string | null;
  campos: FieldDefinition[];
  orden: number;
  guardar_factura_proveedor?: boolean;
  created_at: string;
  updated_at: string;
};

export type CaseDefinition = {
  id: string;
  nombre: string;
  descripcion: string | null;
  campos: FieldDefinition[];
  activo: boolean;
  created_at: string;
  updated_at: string;
  categorias: Category[];
};

export type Case = {
  id: string;
  definicion_id: string;
  definicion_nombre: string;
  codigo: string;
  nombre: string;
  datos: Record<string, unknown>;
  activa: boolean;
  created_at: string;
  updated_at: string;
};

export type CaseDetail = Case & {
  campos_definicion: FieldDefinition[];
  categorias: Category[];
};

export type OcrResult = {
  tipo: 'cedula' | 'rif' | 'desconocido';
  numero: string | null;
  fecha_vencimiento: string | null;
  fecha_expedicion: string | null;
  confianza: 'alta' | 'media' | 'baja';
  fechas_detectadas: string[];
  advertencias: string[];
  metodo?: string;
};

export type DocumentRecord = {
  id: string;
  caso_id: string;
  categoria_id: string;
  categoria_nombre: string;
  caso_codigo: string;
  nombre: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  datos: Record<string, unknown>;
  sha256?: string | null;
  storage_driver?: string;
  estado_revision: 'pendiente' | 'en_revision' | 'aprobado' | 'rechazado';
  revisado_por?: string | null;
  revisado_at?: string | null;
  fecha_vencimiento?: string | null;
  vencimiento_origen?: 'ocr' | 'manual' | 'metadata' | null;
  ocr_estado?: string | null;
  ocr_tipo?: string | null;
  ocr_datos?: OcrResult | Record<string, never>;
  ocr_at?: string | null;
  version?: number;
  created_by: string | null;
  created_at: string;
  updated_at: string;
};

export const FIELD_TYPE_LABELS: Record<FieldType, string> = {
  text: 'Texto',
  number: 'Numérico',
  date: 'Fecha',
  datetime: 'Fecha y hora',
  dictionary: 'Diccionario (desplegable)',
  table: 'Tabla',
  checkbox: 'Checkbox',
};

export function slugify(label: string): string {
  const base = label
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
  if (!base) return 'campo';
  return /^[0-9]/.test(base) ? `campo_${base}` : base;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatDate(iso: string): string {
  const value = iso.includes('T') ? new Date(iso) : new Date(`${iso}T00:00:00`);
  if (Number.isNaN(value.getTime())) return iso;
  return value.toLocaleDateString('es-VE', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

export function formatDateTime(iso: string): string {
  const value = new Date(iso);
  if (Number.isNaN(value.getTime())) return iso;
  return value.toLocaleString('es-VE', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function fieldDisplayValue(field: FieldDefinition, value: unknown): string {
  if (value === null || value === undefined || value === '') return '—';
  if (field.type === 'checkbox') return value ? 'Sí' : 'No';
  if (field.type === 'date') return formatDate(String(value));
  if (field.type === 'datetime') return formatDateTime(String(value));
  if (field.type === 'table') {
    return Array.isArray(value) ? `${value.length} fila(s)` : '—';
  }
  return String(value);
}

/** Validaciones de UI antes de enviar el builder al backend. */
export function validateFieldDefinitions(fields: FieldDefinition[]): string[] {
  const issues: string[] = [];
  const keys = new Set<string>();
  for (const field of fields) {
    const label = field.label.trim() || '(sin nombre)';
    if (!field.label.trim()) issues.push('Todos los campos deben tener nombre.');
    if (!field.key.trim()) issues.push(`El campo ${label} no tiene clave.`);
    if (keys.has(field.key)) issues.push(`Clave duplicada: ${field.key}`);
    keys.add(field.key);
    if (field.type === 'dictionary' && !field.dictionary_id && (field.options ?? []).length === 0) {
      issues.push(`El campo ${label} necesita un diccionario o al menos una opción.`);
    }
    if (field.type !== 'dictionary' && field.dictionary_id) {
      issues.push(`Solo los campos de tipo diccionario pueden usar un diccionario: ${label}.`);
    }
    if (field.type === 'table') {
      const columns = field.columns ?? [];
      if (columns.length === 0) issues.push(`La tabla ${label} necesita columnas.`);
      const columnKeys = new Set<string>();
      for (const column of columns) {
        if (!column.label.trim()) issues.push(`La tabla ${label} tiene una columna sin nombre.`);
        if (columnKeys.has(column.key)) {
          issues.push(`Columna duplicada en ${label}: ${column.key}`);
        }
        columnKeys.add(column.key);
        if (
          column.type === 'dictionary' &&
          !column.dictionary_id &&
          (column.options ?? []).length === 0
        ) {
          issues.push(
            `La columna ${column.label || column.key} necesita un diccionario o al menos una opción.`,
          );
        }
        if (column.type !== 'dictionary' && column.dictionary_id) {
          issues.push(
            `Solo las columnas de tipo diccionario pueden usar un diccionario: ${column.label || column.key}.`,
          );
        }
      }
    }
  }
  return issues;
}

