/**
 * Tipos y utilidades de los módulos operativos: tareas, workflows, alertas,
 * reportes y auditoría.
 */

export type TaskAction = {
  key: string;
  etiqueta: string;
  resultado?: 'aprobado' | 'rechazado' | null;
  requiere_comentario?: boolean;
  destino?: string;
};

export type Task = {
  id: string;
  tipo: 'revision_documento' | 'paso_workflow' | 'manual';
  titulo: string;
  descripcion: string | null;
  caso_id: string | null;
  caso_codigo: string | null;
  caso_nombre: string | null;
  documento_id: string | null;
  documento_nombre: string | null;
  instancia_id: string | null;
  paso_key: string | null;
  asignado_usuario_id: string | null;
  asignado_usuario_nombre: string | null;
  asignado_rol_id: string | null;
  asignado_rol_nombre: string | null;
  estado: 'pendiente' | 'en_progreso' | 'completada' | 'cancelada';
  prioridad: Priority;
  vence_en: string | null;
  vencida: boolean;
  acciones: TaskAction[];
  resultado: string | null;
  comentario: string | null;
  completada_por_nombre: string | null;
  completada_at: string | null;
  created_at: string;
};

export type Priority = 'baja' | 'media' | 'alta' | 'critica';

export type InboxSummary = { mias: number; cola: number; vencidas: number; vencen_hoy: number };

export type Assignee = { id: string; nombre: string; email?: string | null };
export type Assignees = { usuarios: Assignee[]; roles: Assignee[] };

export type StepAction = {
  key: string;
  etiqueta: string;
  destino: string;
  resultado: 'aprobado' | 'rechazado' | null;
  requiere_comentario: boolean;
};

export type WorkflowStep = {
  key: string;
  nombre: string;
  tipo: 'revision' | 'aprobacion' | 'tarea';
  asignacion: { tipo: 'rol' | 'usuario' | 'iniciador'; id: string | null; nombre?: string };
  sla_horas: number | null;
  prioridad: Priority;
  instrucciones: string | null;
  acciones: StepAction[];
};

export type Workflow = {
  id: string;
  nombre: string;
  descripcion: string | null;
  definicion_caso_id: string | null;
  pasos: WorkflowStep[];
  paso_inicial: string;
  activo: boolean;
  version: number;
  created_at: string;
  updated_at: string;
};

export type WorkflowInstance = {
  id: string;
  workflow_id: string;
  workflow_nombre: string;
  caso_id: string;
  caso_codigo: string;
  caso_nombre: string;
  documento_id: string | null;
  documento_nombre: string | null;
  estado: 'en_curso' | 'completado' | 'cancelado';
  paso_actual: string | null;
  paso_actual_nombre: string | null;
  paso_inicial: string;
  pasos: WorkflowStep[];
  created_at: string;
  finalizado_at: string | null;
  tareas?: Task[];
};

export type ExpiringItem = {
  documento_id: string;
  documento_nombre: string;
  file_name: string;
  mime_type: string;
  version: number;
  categoria_nombre: string;
  caso_id: string;
  caso_codigo: string;
  caso_nombre: string;
  fecha_vencimiento: string;
  vencimiento_origen: string | null;
  dias_restantes: number;
  nivel: 'vencido' | 'critico' | 'proximo' | 'aviso' | 'vigente';
  estado_revision: string;
  ocr_tipo: string | null;
  numero_documento: string | null;
  tiene_tarea_abierta: boolean;
};

export type ExpiringResponse = {
  fecha_referencia: string;
  dias: number;
  resumen: Record<'vencido' | 'critico' | 'proximo' | 'aviso' | 'vigente', number>;
  total: number;
  documentos_sin_fecha: number;
  items: ExpiringItem[];
};

export type FieldType = 'texto' | 'numero' | 'fecha' | 'booleano';
export type ReportField = { id: string; etiqueta: string; tipo: FieldType; grupo: string };
export type ReportFilter = { campo: string; operador: string; valor: unknown };
export type ReportConfig = {
  columnas: string[];
  filtros: ReportFilter[];
  orden?: { campo: string; direccion: 'asc' | 'desc' } | null;
  agrupar_por?: string | null;
  agregacion?: { tipo: string; campo?: string | null } | null;
};
export type ReportSource =
  | 'casos'
  | 'documentos'
  | 'tareas'
  | 'tesoreria_ordenes'
  | 'tesoreria_facturas'
  | 'tesoreria_pagos'
  | 'tesoreria_inventario'
  | 'tesoreria_bancos'
  | 'tesoreria_entregas';
export type ReportResult = {
  modo: 'detalle' | 'agrupado';
  columnas: { id: string; etiqueta: string; tipo: FieldType }[];
  filas: unknown[][];
  total: number;
  truncado: boolean;
};
export type SavedReport = {
  id: string;
  nombre: string;
  descripcion: string | null;
  fuente: ReportSource;
  definicion_caso_id: string | null;
  config: ReportConfig;
  created_at: string;
  updated_at: string;
};

export type Dashboard = {
  generado_en: string;
  estrategico: {
    expedientes_total: number;
    expedientes_activos: number;
    expedientes_completos: number;
    pct_expedientes_completos: number;
    documentos_total: number;
    documentos_aprobados: number;
    pct_documentos_aprobados: number;
    documentos_rechazados: number;
    documentos_en_revision: number;
    documentos_pendientes: number;
    documentos_vencidos: number;
    documentos_por_vencer_30d: number;
    almacenamiento_mb: number;
    completitud_por_definicion: {
      definicion: string;
      expedientes: number;
      completos: number;
      pct_completos: number;
      completitud_media: number;
    }[];
    crecimiento_mensual: { mes: string; documentos: number }[];
  };
  operativo: {
    dias: number;
    tareas_abiertas: number;
    tareas_vencidas: number;
    tareas_sin_asignar: number;
    tareas_completadas: number;
    pct_cumplimiento_sla: number;
    horas_promedio_resolucion: number;
    carga_por_responsable: { responsable: string; abiertas: number; vencidas: number }[];
    actividad_diaria: { fecha: string; cargas: number; tareas_completadas: number }[];
    procesos_por_paso: { workflow: string; paso: string; en_curso: number }[];
    procesos: { en_curso: number; completados: number; cancelados: number };
  };
};

export type AuditEvent = {
  id: string;
  seq: number;
  actor_id: string | null;
  actor_nombre: string;
  accion: string;
  entidad_tipo: string;
  entidad_id: string | null;
  caso_id: string | null;
  documento_id: string | null;
  tarea_id: string | null;
  descripcion: string;
  detalles: Record<string, unknown>;
  ip: string | null;
  user_agent: string | null;
  request_id: string | null;
  created_at: string;
  hash: string;
};

export type Trail = {
  eventos: AuditEvent[];
  actores: {
    actor_id: string | null;
    actor_nombre: string;
    acciones: Record<string, number>;
    primera_vez: string;
    ultima_vez: string;
    reviso: boolean;
  }[];
};

export const PRIORITY_LABEL: Record<Priority, string> = {
  baja: 'Baja',
  media: 'Media',
  alta: 'Alta',
  critica: 'Crítica',
};

export const PRIORITY_PILL: Record<Priority, string> = {
  baja: 'neutral',
  media: 'progress',
  alta: 'alert',
  critica: 'reject',
};

export const TASK_STATE_LABEL: Record<Task['estado'], string> = {
  pendiente: 'Pendiente',
  en_progreso: 'En progreso',
  completada: 'Completada',
  cancelada: 'Cancelada',
};

export const TASK_TYPE_LABEL: Record<Task['tipo'], string> = {
  revision_documento: 'Revisión de documento',
  paso_workflow: 'Paso de workflow',
  manual: 'Tarea manual',
};

export const REVIEW_LABEL: Record<string, { label: string; pill: string }> = {
  pendiente: { label: 'Sin revisar', pill: 'neutral' },
  en_revision: { label: 'En revisión', pill: 'progress' },
  aprobado: { label: 'Aprobado', pill: 'ok' },
  rechazado: { label: 'Rechazado', pill: 'reject' },
};

export const LEVEL_META: Record<ExpiringItem['nivel'], { label: string; pill: string }> = {
  vencido: { label: 'Vencido', pill: 'reject' },
  critico: { label: '≤ 7 días', pill: 'alert' },
  proximo: { label: '8–15 días', pill: 'alert' },
  aviso: { label: '16–30 días', pill: 'progress' },
  vigente: { label: 'Vigente', pill: 'ok' },
};

export const OCR_TYPE_LABEL: Record<string, string> = {
  cedula: 'Cédula',
  rif: 'RIF',
  desconocido: 'No identificado',
};

export const ACTION_LABEL: Record<string, string> = {
  'caso.creado': 'Expediente creado',
  'caso.actualizado': 'Expediente actualizado',
  'caso.consultado': 'Expediente consultado',
  'caso.desactivado': 'Expediente desactivado',
  'documento.cargado': 'Documento cargado',
  'documento.rechazado_seguridad': 'Carga bloqueada por seguridad',
  'documento.visualizado': 'Ficha consultada',
  'documento.previsualizado': 'Documento visualizado',
  'documento.actualizado': 'Documento actualizado (nueva versión)',
  'documento.editado': 'Documento editado',
  'documento.descargado': 'Documento descargado',
  'documento.ocr': 'Lectura OCR',
  'documento.ocr_fallido': 'OCR no disponible',
  'documento.vencimiento': 'Vencimiento modificado',
  'documento.en_revision': 'Enviado a revisión',
  'documento.revisado': 'Documento revisado',
  'documento.integridad': 'Integridad verificada',
  'documento.eliminado': 'Documento eliminado',
  'tarea.creada': 'Tarea asignada',
  'tarea.tomada': 'Tarea tomada',
  'tarea.liberada': 'Tarea devuelta a la cola',
  'tarea.reasignada': 'Tarea reasignada',
  'tarea.completada': 'Tarea completada',
  'workflow.creado': 'Workflow creado',
  'workflow.actualizado': 'Workflow actualizado',
  'workflow.iniciado': 'Proceso iniciado',
  'workflow.avanzado': 'Proceso avanzó',
  'workflow.finalizado': 'Proceso finalizado',
  'workflow.cancelado': 'Proceso cancelado',
  'reporte.guardado': 'Reporte guardado',
  'reporte.eliminado': 'Reporte eliminado',
  'reporte.exportado': 'Reporte exportado',
  'auditoria.exportada': 'Auditoría exportada',
  'tesoreria.cuenta_creada': 'Cuenta contable creada',
  'tesoreria.mapeo_actualizado': 'Mapeo contable actualizado',
  'tesoreria.config_fiscal_actualizada': 'Plantilla fiscal actualizada',
  'tesoreria.orden_compra_creada': 'Orden de compra creada',
  'tesoreria.orden_venta_creada': 'Orden de venta creada',
  'tesoreria.factura_compra_emitida': 'Factura de compra registrada',
  'tesoreria.factura_venta_emitida': 'Factura fiscal emitida',
  'tesoreria.pago_proveedor': 'Pago a proveedor registrado',
  'tesoreria.cobro_cliente': 'Cobro a cliente registrado',
  'tesoreria.asiento_manual': 'Asiento contable manual',
  'tesoreria.empresa_creada': 'Empresa registrada en tesorería',
  'tesoreria.empresa_actualizada': 'Empresa actualizada',
  'tesoreria.banco_creado': 'Cuenta bancaria registrada',
  'tesoreria.banco_actualizado': 'Cuenta bancaria actualizada',
  'tesoreria.movimiento_bancario': 'Movimiento bancario registrado',
  'tesoreria.presupuesto_cargado': 'Presupuesto de proveedores cargado',
  'tesoreria.presupuesto_actualizado': 'Presupuesto actualizado',
  'tesoreria.nota_entrega_creada': 'Nota de entrega emitida',
  'tesoreria.nota_entrega_actualizada': 'Nota de entrega actualizada',
  'tesoreria.nota_entrega_devuelta': 'Devolución de nota de entrega registrada',
  'tesoreria.venta_pos': 'Venta registrada en POS / Caja',
  'inventario.producto_creado': 'Producto creado en inventario',
  'inventario.ajuste': 'Ajuste de inventario',
};

export function actionIcon(
  accion: string,
):
  | 'file-text'
  | 'eye'
  | 'download'
  | 'upload'
  | 'circle-check'
  | 'circle-x'
  | 'triangle-alert'
  | 'list-checks'
  | 'arrow-left-right'
  | 'shield-check'
  | 'folder'
  | 'scale'
  | 'bar-chart-3'
  | 'calendar'
  | 'sparkles' {
  if (accion.startsWith('caso.')) return accion === 'caso.consultado' ? 'eye' : 'folder';
  if (accion === 'documento.cargado') return 'upload';
  if (accion === 'documento.descargado') return 'download';
  if (accion === 'documento.visualizado') return 'eye';
  if (accion === 'documento.ocr') return 'sparkles';
  if (accion === 'documento.vencimiento') return 'calendar';
  if (accion === 'documento.revisado') return 'circle-check';
  if (accion === 'documento.integridad') return 'shield-check';
  if (accion.includes('rechazado') || accion.includes('eliminado') || accion.includes('fallido'))
    return 'circle-x';
  if (accion.startsWith('tarea.'))
    return accion === 'tarea.completada' ? 'circle-check' : 'list-checks';
  if (accion.startsWith('workflow.')) return 'arrow-left-right';
  if (accion.startsWith('reporte.')) return 'bar-chart-3';
  return 'scale';
}

export function relativeDue(iso: string | null): {
  text: string;
  tone: 'ok' | 'alert' | 'reject' | 'neutral';
} {
  if (!iso) return { text: 'Sin fecha límite', tone: 'neutral' };
  const diffH = (new Date(iso).getTime() - Date.now()) / 36e5;
  if (diffH < 0) {
    const h = Math.abs(diffH);
    return {
      text: h < 24 ? `Vencida hace ${Math.round(h)} h` : `Vencida hace ${Math.round(h / 24)} d`,
      tone: 'reject',
    };
  }
  if (diffH < 24) return { text: `Vence en ${Math.max(1, Math.round(diffH))} h`, tone: 'alert' };
  return { text: `Vence en ${Math.round(diffH / 24)} d`, tone: diffH < 72 ? 'alert' : 'ok' };
}

export function slugKey(text: string): string {
  return (
    text
      .normalize('NFD')
      .replace(/[̀-ͯ]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 64) || 'paso'
  );
}

export const fmtNum = (n: number) => n.toLocaleString('es-VE');

export type DocumentVersion = {
  id: string;
  version: number;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  sha256: string | null;
  fecha_vencimiento: string | null;
  cargado_at: string | null;
  reemplazado_por: string | null;
  reemplazado_at: string;
};

/** Estado de vigencia que muestra el panel de control. */
export type VigenciaEstado = 'Vigente' | 'Por vencer' | 'Vencido' | 'En trámite';

/**
 * Vencido manda sobre todo; un documento con revisión en curso está «En trámite»;
 * si no, «Por vencer» hasta 30 días y «Vigente» después.
 */
export function vigenciaEstado(
  item: Pick<ExpiringItem, 'dias_restantes' | 'tiene_tarea_abierta' | 'estado_revision'>,
): VigenciaEstado {
  if (item.dias_restantes < 0) return 'Vencido';
  if (item.tiene_tarea_abierta || item.estado_revision === 'en_revision') return 'En trámite';
  if (item.dias_restantes <= 30) return 'Por vencer';
  return 'Vigente';
}

export const PREVIEWABLE_MIME = [
  'image/png',
  'image/jpeg',
  'image/gif',
  'image/webp',
  'application/pdf',
];

/** Fecha local AAAA-MM-DD desplazada `days` días desde hoy. */
export function isoDayFromToday(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
