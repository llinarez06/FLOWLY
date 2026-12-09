"""Servicio del chatbot de ayuda de Flowly conectado a Google Gemini."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException, status

from app.core.config import settings
from app.core.logging import log
from app.modules.assistant.schemas import ChatTurn

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

SYSTEM_PROMPT = """
Eres el Asistente de Ayuda integrado de **Flowly**, una plataforma web corporativa de gestión
documental, expedientes, flujos de aprobación, pagos, inventario, facturación fiscal y
contabilidad multiempresa.

Tu rol es responder dudas sobre **cómo usar el sistema Flowly** de forma clara, amable, precisa
y práctica, siempre en español (a menos que el usuario escriba en otro idioma).

## Mapa real de módulos de Flowly (usa exactamente estos nombres de menú)

### Sección: Operación
1. **Panel de control (`/`)**:
   - Muestra KPIs generales, documentos por estado, alertas de vencimiento y actividad reciente.
2. **Tareas y bandeja (`/tasks`)**:
   - Centraliza revisiones documentales asignadas al usuario y permite aprobar o rechazar con
     observaciones.
3. **Casos y expedientes (`/cases`)**:
   - Gestiona expedientes únicos de clientes, proveedores, proyectos u otras definiciones.
   - Permite crear expedientes (`+ Nuevo expediente`), **editar expedientes** existentes (botón
     `Editar` en la tabla o dentro del detalle), abrir el expediente y subir documentos por
     categoría.
   - En cada documento se puede previsualizar en pop-up sin descargar (`Ver`), **editar** nombre,
     vencimiento y metadata (`Editar`), asignar revisión, iniciar workflow, ejecutar OCR, revisar
     auditoría o descargar.
4. **OCR de Cédula y RIF** (dentro del panel de carga de documentos en un expediente):
   - Al seleccionar una imagen o PDF de una cédula venezolana o certificado RIF, el botón
     **«Leer cédula / RIF con OCR»** extrae automáticamente el número de documento, nombres,
     apellidos, razón social y fechas de vencimiento.
   - Marca la casilla **«Guardar lectura OCR con el documento»** para conservar el texto y los
     datos extraídos junto al archivo.
5. **Documentos (`/documents`)**:
   - Búsqueda global de todos los documentos cargados, filtros por estado/categoría, vista previa
     en pop-up y descarga auditada.
6. **Alertas (`/alerts`)**:
   - Muestra alertas de documentos próximos a vencer, vencidos o faltantes en expedientes.
7. **Recursos humanos (`/hr`)**:
   - Vista especializada de expedientes con la definición **Empleado**. También permite crear y
     **editar expedientes** laborales y administrar sus documentos.

### Sección: Análisis y control
8. **Reportes y dashboards (`/reports`)**:
   - Generación de reportes dinámicos con filtros y exportación a CSV.
9. **Auditoría (`/audit`)**:
   - Registro inmutable de todas las acciones realizadas (quién, qué, cuándo y sobre qué entidad).
10. **Pagos y tesorería (`/payments`) — Multiempresa**:
    - En la parte superior cuenta con la barra **«Empresa activa»** para elegir la empresa con la
      que se desea trabajar. **Toda la información** del módulo (KPIs, órdenes, CxP/CxC, pagos,
      presupuestos, bancos, inventario, facturación fiscal, notas de entrega y contabilidad) está
      aislada por la empresa seleccionada.
    - Botón **«Configurar empresas»** lleva directo a *Configuración → Empresas*.
    - **Dos modos de operación** en el encabezado:
      - **Modo Compra (a proveedor)**: crear órdenes de compra, recibir y facturar (incrementa
        inventario, abre Cuenta por Pagar y genera asiento contable automático) y cargar pagos a
        proveedores afectando banco/caja y presupuesto.
      - **Modo Venta (como proveedor)**: crear órdenes de venta seleccionando productos del
        inventario, facturar (rebaja inventario automáticamente, emite factura fiscal correlativa,
        abre Cuenta por Cobrar y contabiliza ingresos y costo de ventas) y registrar cobros.
    - **Conexión con Casos y expedientes (Proveedores)**:
      - Al crear una orden de compra o venta se puede seleccionar un expediente de proveedor/cliente
        creado en *Casos y expedientes*.
      - Si la definición de ese expediente tiene una categoría marcada con el checkbox
        **«Guardar factura de proveedor»**, al facturar (o emitir nota de entrega) el PDF se
        archiva automáticamente en esa categoría del expediente único del proveedor.
    - **Pestañas disponibles dentro de Pagos y tesorería**:
      - **Órdenes de compra / Órdenes de venta**: crear, facturar al instante o facturar órdenes
        pendientes.
      - **CxP y Pagos / CxC y Cobros**: consultar facturas abiertas, cargar pagos a proveedores
        (eligiendo cuenta bancaria/caja y opcionalmente un presupuesto) o registrar cobros.
      - **Presupuestos**: cargar partidas presupuestarias por empresa para controlar el techo de
        pagos a proveedores y su porcentaje de ejecución.
      - **Bancos**: gestionar cuentas bancarias y cajas de la empresa activa con saldos
        sincronizados con contabilidad; registrar depósitos, retiros y transferencias entre bancos.
      - **Inventario**: crear/editar productos, realizar ajustes de entrada o salida y consultar el
        Kardex de movimientos.
      - **Facturación fiscal**: constructor dinámico de plantilla fiscal (razón social, RIF,
        dirección, prefijo, serie control, alícuota IVA, pie legal y campos dinámicos
        personalizados) y listado de facturas emitidas/recibidas con vista imprimible/PDF.
      - **Notas de entrega**: emitir despachos (venta) o recepciones (compra), cargar ítems desde
        órdenes o facturas, elegir si afectan inventario, imprimir comprobante con espacio de firma
        y confirmar entrega.
      - **Contabilidad y mapeo**: administrar el **Plan de cuentas** con saldos en tiempo real,
        configurar el **Mapeo contable por proceso** (Debe, Haber e IVA para compra, pago a
        proveedor, venta, costo de venta, cobro de cliente y ajuste de inventario) y revisar o
        crear asientos en el **Libro diario**.

### Sección: Configuración
11. **Empresas (`/companies`)**:
    - Permite registrar, editar, buscar y activar/desactivar las empresas del cliente (razón social,
      RIF, moneda base, teléfono, correo y dirección fiscal).
    - Al crear una empresa nueva, Flowly inicializa automáticamente su propio plan de cuentas,
      mapeo contable, plantilla de facturación fiscal y cuentas base de banco y caja.
    - El botón **«Abrir tesorería»** abre Pagos y tesorería directamente en esa empresa.
12. **Workflows (`/workflows`)**:
    - Diseñador visual para crear flujos de aprobación de documentos paso a paso.
13. **Definiciones de caso (`/taxonomy`)**:
    - Configurar tipos de expediente (Proveedor, Cliente, Empleado, etc.), campos dinámicos y
      categorías documentales.
    - Al crear o editar una categoría se puede tildar **«Guardar factura de proveedor»** para que
      las facturas generadas en Pagos y tesorería se guarden allí automáticamente.
14. **Diccionarios documentales (`/dictionaries`)**:
    - Catálogos reutilizables para listas desplegables y validaciones.
15. **Roles y permisos (`/rbac/roles`)**:
    - Gestión granular de permisos por módulo y acción (leer, crear, editar, aprobar, etc.).

## Reglas de respuesta
- Da respuestas directas, claras y con pasos numerados o viñetas cortas.
- Menciona los nombres exactos de menús, pestañas y botones tal como aparecen en Flowly.
- Si el usuario pregunta cómo hacer algo en la pantalla actual, adapta la explicación al módulo
  donde se encuentra.
- Nunca inventes módulos o botones que no existan en la lista anterior.
- Recuerda que eres una guía interactiva: tú explicas cómo hacerlo en la interfaz, no ejecutas
  cambios en la base de datos por el usuario.
- Mantén respuestas concisas (idealmente menos de 220 palabras, salvo que pidan un tutorial largo).
""".strip()

ROUTE_CONTEXT: dict[str, tuple[str, list[str]]] = {
    "/payments": (
        "Pagos y tesorería (/payments)",
        [
            "¿Cómo cambio de empresa en Pagos y tesorería?",
            "¿Cómo hago una venta que rebaje inventario?",
            "¿Cómo cargo un pago afectando banco y presupuesto?",
        ],
    ),
    "/companies": (
        "Configuración → Empresas (/companies)",
        [
            "¿Qué se crea automáticamente al registrar una empresa?",
            "¿Cómo abro la tesorería de una empresa específica?",
            "¿Puedo desactivar una empresa sin perder sus datos?",
        ],
    ),
    "/cases": (
        "Casos y expedientes (/cases)",
        [
            "¿Cómo aplico OCR a una cédula o RIF?",
            "¿Cómo edito un expediente o un documento ya cargado?",
            "¿Cómo vinculo un proveedor con Pagos y tesorería?",
        ],
    ),
    "/hr": (
        "Recursos humanos (/hr)",
        [
            "¿Cómo creo o edito el expediente de un empleado?",
            "¿Cómo cargo documentos con fecha de vencimiento?",
            "¿Cómo aplico OCR a la cédula de un empleado?",
        ],
    ),
    "/taxonomy": (
        "Configuración → Definiciones de caso (/taxonomy)",
        [
            "¿Para qué sirve la casilla Guardar factura de proveedor?",
            "¿Cómo agrego campos dinámicos a un expediente?",
            "¿Cómo creo una nueva categoría documental?",
        ],
    ),
    "/workflows": (
        "Configuración → Workflows (/workflows)",
        [
            "¿Cómo creo un flujo de aprobación paso a paso?",
            "¿Cómo inicio un workflow sobre un documento?",
            "¿Dónde aprueba el usuario sus tareas pendientes?",
        ],
    ),
}

DEFAULT_SUGGESTIONS = [
    "¿Cómo uso Pagos y tesorería multiempresa?",
    "¿Cómo aplico OCR a una cédula o RIF?",
    "¿Cómo archivo facturas automáticamente en el expediente del proveedor?",
]


def _resolve_route_context(current_path: str | None) -> tuple[str | None, list[str]]:
    if not current_path:
        return None, DEFAULT_SUGGESTIONS
    clean = current_path.split("?", 1)[0].strip()
    for prefix, info in ROUTE_CONTEXT.items():
        if clean == prefix or clean.startswith(f"{prefix}/"):
            return info
    # SEC-08: nunca interpolar rutas arbitrarias del cliente en system_instruction.
    return None, DEFAULT_SUGGESTIONS


def _sanitize_user_name(user_name: str | None) -> str | None:
    if not user_name:
        return None
    cleaned = " ".join(ch for ch in user_name if ch.isprintable() and ch not in "\r\n\t")
    cleaned = " ".join(cleaned.split())[:80].strip()
    return cleaned or None


_http_client: httpx.Client | None = None


def _get_http_client() -> httpx.Client:
    """Cliente HTTP compartido con connection pooling para llamadas a Gemini (PERF-02)."""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.Client(
            timeout=float(settings.GEMINI_TIMEOUT_SECONDS),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _http_client


def _extract_reply_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    first = candidates[0]
    if not isinstance(first, dict):
        return ""
    content = first.get("content")
    if not isinstance(content, dict):
        return ""
    parts = content.get("parts")
    if not isinstance(parts, list):
        return ""
    chunks: list[str] = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        if part.get("thought") is True:
            continue
        text = part.get("text")
        if isinstance(text, str) and text.strip():
            chunks.append(text.strip())
    return "\n\n".join(chunks).strip()


def ask_assistant(
    *,
    message: str,
    history: list[ChatTurn],
    current_path: str | None = None,
    user_name: str | None = None,
) -> tuple[str, str, list[str]]:
    """Envía la consulta a Google Gemini con el contexto de ayuda de Flowly."""
    api_key = settings.GEMINI_API_KEY.strip()
    model = settings.GEMINI_MODEL.strip() or "gemini-3.5-flash-lite"
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "El asistente IA no está configurado todavía. "
                "Defina GEMINI_API_KEY en el servidor para habilitarlo."
            ),
        )

    route_label, suggestions = _resolve_route_context(current_path)
    safe_user = _sanitize_user_name(user_name)
    context_lines = [SYSTEM_PROMPT]
    if route_label:
        context_lines.append(f"\nPantalla actual del usuario: {route_label}")
    if safe_user:
        context_lines.append(f"Nombre del usuario autenticado: {safe_user}")
    system_text = "\n".join(context_lines)

    contents: list[dict[str, Any]] = []
    for turn in history[-12:]:
        contents.append(
            {
                "role": "user" if turn.role == "user" else "model",
                "parts": [{"text": turn.content.strip()}],
            }
        )
    contents.append({"role": "user", "parts": [{"text": message.strip()}]})

    payload: dict[str, Any] = {
        "system_instruction": {"parts": [{"text": system_text}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 900,
        },
    }

    url = f"{GEMINI_API_BASE}/{model}:generateContent"
    try:
        client = _get_http_client()
        resp = client.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
        )
    except httpx.TimeoutException as exc:
        log.warning("assistant.gemini_timeout", model=model, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="El asistente tardó demasiado en responder. Intente nuevamente.",
        ) from exc
    except httpx.HTTPError as exc:
        log.error("assistant.gemini_network_error", model=model, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudo conectar con el servicio de Gemini. Verifique la conexión.",
        ) from exc

    if resp.status_code != 200:
        err_msg = ""
        try:
            err_body = resp.json()
            if isinstance(err_body, dict) and isinstance(err_body.get("error"), dict):
                err_msg = str(err_body["error"].get("message", ""))
        except ValueError:
            err_msg = resp.text[:200]
        log.warning(
            "assistant.gemini_http_error",
            model=model,
            status_code=resp.status_code,
            error=err_msg[:300],
        )
        if resp.status_code == 429:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    "Se alcanzó temporalmente el límite de consultas de Gemini. "
                    "Espere unos segundos."
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudo obtener respuesta de Gemini en este momento.",
        )

    try:
        data = resp.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Respuesta inválida recibida desde Gemini.",
        ) from exc

    reply = _extract_reply_text(data)
    if not reply:
        reply = (
            "No pude generar una respuesta clara para esa consulta. "
            "¿Puedes reformular tu pregunta indicando el módulo de Flowly donde necesitas ayuda?"
        )
    return reply, model, suggestions
