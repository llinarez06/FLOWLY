# Módulos operativos

Tareas y bandeja · Workflows BPM · OCR · Alertas · Reportes y dashboards · Auditoría.
Todos respetan RBAC (módulo.acción) y el aislamiento por tenant (RLS).

## 1. Tareas y bandeja (`/tasks`)

Una tarea se asigna a **un usuario** o a la **cola de un rol**. Las tareas de
cola las puede tomar cualquier miembro del rol; al completarlas sin tomarlas,
se toman automáticamente.

| Tipo | Origen | Acciones |
|---|---|---|
| `revision_documento` | «Asignar revisión» en un documento o desde Alertas | Aprobar / Rechazar (comentario obligatorio) → cambia `estado_revision` del documento |
| `paso_workflow` | Cada paso activo de un proceso | Las definidas en el paso (aprobar, devolver, rechazar…) |
| `manual` | «Nueva tarea» | Completar |

Endpoints: `GET /tasks?alcance=bandeja|mias|cola|creadas|historial|todas`,
`GET /tasks/summary`, `POST /tasks/review`, `POST /tasks`,
`POST /tasks/{id}/claim|release|complete|reassign`, `GET /tasks/assignees`.

Permisos: `tareas.leer`, `tareas.crear`, `tareas.editar` (tomar/cerrar),
`tareas.reasignar` (reasignar y ver «Todas»).

## 2. Workflows BPM (`/workflows`)

Un workflow es un grafo de pasos. Cada paso define:

- **Responsable:** cola de un rol, un usuario o «quien inicia el proceso».
- **SLA** en horas (fecha límite de la tarea) y prioridad.
- **Acciones:** cada una lleva a otro paso o al fin, y puede marcar el
  documento como aprobado o rechazado; el comentario puede ser obligatorio.

Reglas de validación (dominio puro, `app/domain/workflow.py`): claves únicas,
destinos existentes, todos los pasos alcanzables desde el inicio y al menos un
camino al fin. Al iniciar un proceso se guarda una **copia** de la definición:
editar el workflow no altera los procesos en curso (la versión sube en cada
guardado).

Endpoints: `GET/POST /workflows`, `GET/PUT /workflows/{id}`,
`GET/POST /workflows/instances`, `GET /workflows/instances/{id}`,
`POST /workflows/instances/{id}/cancel`.

Permisos: `workflows.leer|crear|editar|iniciar|cancelar`.

## 3. OCR de cédula y RIF

- Motor: **Tesseract local** en español (incluido en la imagen Docker). Los PDF
  con capa de texto (p. ej. el RIF descargado del SENIAT) se leen sin OCR.
- Interpreta (dominio puro, `app/domain/id_documents.py`): tipo de documento,
  número (`V-14.523.987`, `J-31234567-8`) y fecha de vencimiento en formatos
  `DD/MM/AAAA`, `MM/AAAA` (último día del mes) y «15 de marzo de 2027»;
  corrige confusiones típicas (O→0, I→1, S→5).
- Confianza `alta` si la fecha sigue a una etiqueta de vencimiento; `media` si
  se infiere (la fecha más tardía); advertencias si está vencido o es ilegible.

Uso: `POST /ocr/preview` (sin guardar, para prellenar la carga), carga con
`ocr=true`, o `POST /documents/{id}/ocr` sobre un documento existente. Una
fecha fijada a mano (`PUT /documents/{id}/expiry`) nunca la sobrescribe el OCR.

## 4. Alertas de vencimiento (`/alerts`)

`GET /alerts/expiring?dias=30` agrupa los documentos con fecha de vencimiento
en: vencido, ≤ 7 días, 8–15, 16–30. La fecha proviene de OCR, de un campo
fecha de la categoría cuya clave contenga `venc` o `vigen`, o de la fecha
manual. Desde la tabla se asigna la revisión. Permiso: `alertas.leer`.

## 5. Reportes y dashboards (`/reports`)

**Constructor de reportes:** fuente (expedientes, documentos, tareas), columnas
base y de metadata (del expediente y del documento, según la taxonomía),
filtros tipados (texto, número, fecha con «últimos/próximos N días», sí/no),
orden, agrupación con conteo/suma/promedio/mín/máx, exportación CSV (UTF‑8 con
BOM, separador `;` para Excel) y reportes guardados.

**Dashboard estratégico:** expedientes activos y completos, % de documentos
aprobados, vencidos y por vencer, crecimiento mensual, estado de revisión y
completitud por definición.

**Dashboard operativo:** tareas abiertas, fuera de SLA, % de cumplimiento de
SLA, tiempo medio de resolución, actividad diaria, carga por responsable y
pasos de workflow donde se acumulan los procesos.

Endpoints: `GET /reports/dashboard`, `GET /reports/fields`, `POST /reports/run`,
`POST /reports/export`, `GET/POST/PUT/DELETE /reports/definitions`.
Permisos: `reportes.leer|exportar|crear_definicion`.

## 6. Auditoría (`/audit`)

Cada operación relevante registra un evento con actor, acción, expediente,
documento, tarea, IP, user‑agent, `request_id` y detalles. Incluye consultas y
descargas (las consultas repetidas del mismo usuario se agrupan cada 10 min).

- **Inmutable:** un *trigger* de PostgreSQL bloquea UPDATE, DELETE y TRUNCATE.
- **Verificable:** cada evento guarda `hash = sha256(hash_anterior + evento)`;
  `GET /audit/verify` recorre la cadena del tenant y reporta la primera
  alteración.
- **Trazabilidad:** `GET /audit/cases/{id}/trail` y
  `GET /audit/documents/{id}/trail` devuelven la línea de tiempo y el resumen
  de quién revisó, con primera y última intervención.

Permisos: `auditoria.leer|exportar`.
