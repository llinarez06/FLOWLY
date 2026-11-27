# Taxonomía documental (Case Definition → Categorías → Casos → Documentos)

## 1. Concepto

```
Case Definition (definición de caso)
├── campos de metadata del caso
├── Categoría A
│   ├── campos de metadata de la categoría
│   └── documentos (archivo + metadata)
├── Categoría B
└── ...
        │
        ▼
Caso / Expediente (instancia de una Case Definition)
├── metadata del caso (validada contra los campos de la definición)
└── documentos agrupados por categoría
```

- La **Case Definition** es la plantilla de taxonomía. Define qué metadata se pide al crear un caso y qué categorías existen.
- Cada **Categoría** pertenece a una definición y define su propia metadata (la que se completa al cargar un documento).
- Un **Caso/Expediente** es una instancia concreta de una definición (ej. el proveedor «Alimentos ABC»).
- Un **Documento** pertenece a un caso y a una categoría de su definición, y guarda el archivo + la metadata validada.

## 2. Tipos de campo

| Tipo | Uso | Valor JSON |
|---|---|---|
| `text` | Texto libre | `"J-12345678-9"` |
| `number` | Numérico (entero o decimal) | `1500.5` |
| `date` | Fecha | `"2026-11-09"` |
| `datetime` | Fecha y hora ISO 8601 | `"2026-11-09T14:30"` |
| `dictionary` | Desplegable con opciones manuales o un diccionario configurable | `"Contrato"` |
| `table` | Tabla con columnas configurables | `[{"concepto":"Servicio","monto":250}]` |
| `checkbox` | Booleano | `true` |

Una tabla define sus columnas con `key`, `label`, `type`, `required` y `options` (si la columna es diccionario). Las columnas no pueden ser de tipo tabla (sin anidamiento).

Los campos y columnas de tipo `dictionary` pueden apuntar a un diccionario reutilizable con `dictionary_id`. Si no se indica, se usan sus `options` manuales.

## 2.1 Diccionarios documentales

Los diccionarios son listas reutilizables (por ejemplo «Tipo de documento», «Departamento» o «Cargo»). Se configuran desde `/dictionaries` y se referencian desde los formularios de case definition y categorías.

- Un diccionario tiene `nombre`, `descripcion`, `activo` y una lista ordenada de elementos.
- Cada elemento tiene `valor`, `orden` y `activo`.
- Al validar metadata, el backend resuelve las opciones activas del diccionario antes de comprobar el valor recibido.
- Cambiar los elementos de un diccionario afecta a todos los formularios que lo referencian.

## 3. Modelo de datos

| Tabla | Descripción |
|---|---|
| `diccionarios` | Listas reutilizables: `nombre`, `descripcion`, `activo`. |
| `diccionario_items` | Valores de cada diccionario: `valor`, `orden`, `activo`. |
| `definiciones_caso` | Case definitions: `nombre`, `descripcion`, `campos` (JSONB), `activo`. |
| `categorias_caso` | Categorías: `definicion_id`, `nombre`, `descripcion`, `campos` (JSONB), `orden`. |
| `casos` | Instancias: `definicion_id`, `codigo`, `nombre`, `datos` (JSONB), `activa`. |
| `documentos` | Archivos: `caso_id`, `categoria_id`, `storage_key`, `file_name`, `mime_type`, `size_bytes`, `datos` (JSONB). |

Los campos se guardan como JSONB (`campos`) para mantener la definición versionable y consultable con GIN. La metadata capturada se guarda en `datos` (JSONB), validada contra `campos`.

Todas las tablas tienen `tenant_id` y RLS de PostgreSQL.

## 4. API

| Método | Ruta | Permiso |
|---|---|---|
| `GET` | `/api/v1/dictionaries` | `diccionarios.leer` |
| `POST` | `/api/v1/dictionaries` | `diccionarios.crear` |
| `GET` | `/api/v1/dictionaries/{id}` | `diccionarios.leer` |
| `PATCH` | `/api/v1/dictionaries/{id}` | `diccionarios.editar` |
| `DELETE` | `/api/v1/dictionaries/{id}` | `diccionarios.eliminar` (desactiva) |
| `GET` | `/api/v1/case-definitions` | `taxonomia.leer` |
| `POST` | `/api/v1/case-definitions` | `taxonomia.crear` |
| `GET` | `/api/v1/case-definitions/{id}` | `taxonomia.leer` |
| `PATCH` | `/api/v1/case-definitions/{id}` | `taxonomia.editar` |
| `DELETE` | `/api/v1/case-definitions/{id}` | `taxonomia.eliminar` (desactiva) |
| `POST` | `/api/v1/case-definitions/{id}/categories` | `taxonomia.crear` |
| `PATCH` | `/api/v1/case-definitions/{id}/categories/{cat}` | `taxonomia.editar` |
| `DELETE` | `/api/v1/case-definitions/{id}/categories/{cat}` | `taxonomia.eliminar` |
| `GET` | `/api/v1/cases` | `entidades.leer` |
| `POST` | `/api/v1/cases` | `entidades.crear` |
| `GET` | `/api/v1/cases/{id}` | `entidades.leer` |
| `PATCH` | `/api/v1/cases/{id}` | `entidades.editar` |
| `DELETE` | `/api/v1/cases/{id}` | `entidades.eliminar` (desactiva) |
| `GET` | `/api/v1/cases/{id}/documents` | `documentos.leer` |
| `POST` | `/api/v1/cases/{id}/categories/{cat}/documents` | `documentos.crear` |
| `GET` | `/api/v1/documents` | `documentos.leer` |
| `GET` | `/api/v1/documents/{id}/download` | `documentos.descargar` |
| `DELETE` | `/api/v1/documents/{id}` | `documentos.eliminar` |

### Ejemplo de metadata

```json
{
  "rif": "J-12345678-9",
  "fecha_constitucion": "2020-01-15",
  "activo": true,
  "referencias": [
    { "nombre": "Banco Norte", "monto": 5000, "vigente": true }
  ]
}
```

### Ejemplo de carga (multipart)

```bash
curl -X POST \
  "http://localhost:8000/api/v1/cases/$CASE_ID/categories/$CATEGORY_ID/documents" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@contrato.pdf" \
  -F 'nombre=Contrato firmado' \
  -F 'datos={"tipo_documento":"Contrato","vigencia":"2027-12-31"}'
```

## 5. Validación

- Las claves (`key`) son únicas por formulario y usan `^[a-z][a-z0-9_]*$`.
- Un campo `dictionary` exige opciones manuales o un `dictionary_id`.
- Un campo `table` exige al menos una columna; las columnas `dictionary` exigen opciones o diccionario.
- Un `dictionary_id` debe existir, estar activo y pertenecer al tenant.
- La metadata rechaza claves desconocidas y valida tipo, obligatoriedad y opciones.
- Los errores se devuelven como `400` con el detalle en español.
- Los documentos bloquean extensiones ejecutables/activas (`.exe`, `.bat`, `.sh`, `.js`, `.html`, `.svg`, etc.).
- Tamaño máximo: `MAX_UPLOAD_MB` (25 MB por defecto).

## 6. Storage

- Driver local: `STORAGE_LOCAL_ROOT` (volumen Docker `storage_data` en `/var/gdd/storage`).
- Ruta: `tenant_id/caso_id/categoria_id/<uuid>.<ext>`.
- Se protege contra path traversal y se borra el archivo físico al eliminar el documento.
- Para S3/MinIO se puede implementar otro driver detrás de `get_storage()`.

## 7. UI

- **Diccionarios documentales** (`/dictionaries`): listas reutilizables con nombre, descripción, elementos ordenables y estado activo/inactivo.
- **Definiciones de caso** (`/taxonomy`): builder de campos del caso, gestión de categorías y builder de campos por categoría, reordenamiento de campos/categorías y selección de diccionarios para campos desplegables.
- **Casos y expedientes** (`/cases`): crear caso eligiendo definición y completando la metadata del caso; listado con filtros.
- **Recursos humanos** (`/hr`): vista de expedientes de la definición «Empleado». La definición, sus campos y categorías se configuran desde `/taxonomy`; no es un módulo hardcodeado.
- **Detalle del caso** (`/cases/:id`): metadata del caso (editable), categorías con documentos, carga con metadata dinámica, descarga y eliminación.
- **Documentos** (`/documents`): listado global con búsqueda y descarga.

## 8. Migración

La migración `0003_taxonomy_documents` convierte el modelo anterior:

- `tipos_entidad` → `definiciones_caso` (`schema_expediente.campos` → `campos` tipados).
- `entidades` → `casos` (`tipo_entidad_id` → `definicion_id`).
- `carpetas` → `categorias_caso` (deduplicadas por definición).
- Crea `documentos` con RLS.

La migración `0004_dictionaries` crea `diccionarios` y `diccionario_items` con RLS.

## 9. Tests

`backend/tests/test_taxonomy_cases_documents.py` y `backend/tests/test_dictionaries.py` cubren:

- creación de definición con los 7 tipos de campo;
- creación, actualización y desactivación de diccionarios, incluyendo reemplazo y duplicados;
- uso de un diccionario como opciones de un campo y rechazo de valores no permitidos;
- validación de definiciones/categorías;
- creación de caso y limpieza de metadata (números, tablas);
- errores de metadata (obligatorio, tipo inválido, clave desconocida);
- carga, listado, descarga y borrado de documentos;
- validación de metadata de documento y extensiones bloqueadas;
- protección de categorías con documentos (409).
