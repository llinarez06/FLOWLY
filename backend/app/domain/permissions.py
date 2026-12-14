"""Permission catalog (pure domain, no BD).

Roles are stored empty; the administrator ticks the boxes over this
catalog to build a role's permission set. New modules added in future
sprints extend this catalog only.

``section`` / ``description`` drive the role editor UI. ``hidden`` modules are
still valid in stored permission sets but are not shown in the editor
(platform-only or not-yet-released modules).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModulePermissions:
    module: str
    label: str
    actions: tuple[str, ...]
    section: str = "Operación"
    description: str = ""
    hidden: bool = False


# Actions common to nearly every module
CRUD_ACTIONS: tuple[str, ...] = ("crear", "leer", "editar", "eliminar")

OPERACION = "Operación"
ANALISIS = "Análisis y control"
CONFIG = "Configuración"

CATALOG: tuple[ModulePermissions, ...] = (
    ModulePermissions(
        "tareas",
        "Tareas y bandeja",
        (*CRUD_ACTIONS, "reasignar"),
        OPERACION,
        "Bandeja de revisiones y aprobaciones asignadas.",
    ),
    ModulePermissions(
        "entidades",
        "Casos y expedientes",
        CRUD_ACTIONS,
        OPERACION,
        "Expedientes de clientes, proveedores y empleados (incluye Recursos humanos).",
    ),
    ModulePermissions(
        "documentos",
        "Documentos",
        (*CRUD_ACTIONS, "descargar", "versionar"),
        OPERACION,
        "Carga, vista previa, OCR, versiones y descarga de documentos.",
    ),
    ModulePermissions(
        "alertas",
        "Alertas",
        (*CRUD_ACTIONS, "configurar_reglas"),
        OPERACION,
        "Alertas de vencimientos y documentos faltantes.",
    ),
    ModulePermissions(
        "rrhh",
        "Recursos humanos",
        (*CRUD_ACTIONS, "aprobar_movimiento"),
        OPERACION,
        "Movimientos de personal (los expedientes usan Casos y expedientes).",
    ),
    ModulePermissions(
        "pos",
        "POS / Caja",
        ("leer", "vender"),
        OPERACION,
        "Punto de venta de la sucursal o tienda: carrito, cobro, Cashea y crédito.",
    ),
    ModulePermissions(
        "reportes",
        "Reportes y dashboards",
        ("leer", "exportar", "crear_definicion"),
        ANALISIS,
        "Reportes dinámicos y exportación CSV.",
    ),
    ModulePermissions(
        "auditoria",
        "Auditoría",
        ("leer", "exportar"),
        ANALISIS,
        "Registro inmutable de acciones del sistema.",
    ),
    ModulePermissions(
        "pagos",
        "Pagos y tesorería",
        (*CRUD_ACTIONS, "aprobar", "conciliar", "autorizar_entrega"),
        ANALISIS,
        "Órdenes, facturación fiscal, CxP/CxC, bancos, inventario, contabilidad y Empresas.",
    ),
    ModulePermissions(
        "productos",
        "Productos y docs obligatorios",
        (*CRUD_ACTIONS, "configurar_obligatorios"),
        ANALISIS,
        "Próximamente.",
        hidden=True,
    ),
    ModulePermissions(
        "usuarios",
        "Usuarios",
        (*CRUD_ACTIONS, "resetear_password"),
        CONFIG,
        "Alta, edición, bloqueo y reseteo de contraseña de usuarios.",
    ),
    ModulePermissions(
        "sucursales",
        "Sucursales y tiendas",
        CRUD_ACTIONS,
        CONFIG,
        "Alta y gestión de sucursales, tiendas y puntos de venta por empresa.",
    ),
    ModulePermissions(
        "rbac",
        "Roles y permisos",
        (*CRUD_ACTIONS, "asignar"),
        CONFIG,
        "Definición de roles y su permisología por módulo.",
    ),
    ModulePermissions(
        "workflows",
        "Workflows",
        (*CRUD_ACTIONS, "iniciar", "cancelar"),
        CONFIG,
        "Diseño e inicio de flujos de aprobación.",
    ),
    ModulePermissions(
        "taxonomia",
        "Definiciones de caso",
        (*CRUD_ACTIONS, "publicar"),
        CONFIG,
        "Tipos de expediente, campos dinámicos y categorías documentales.",
    ),
    ModulePermissions(
        "diccionarios",
        "Diccionarios documentales",
        (*CRUD_ACTIONS, "publicar"),
        CONFIG,
        "Catálogos reutilizables para listas y validaciones.",
    ),
    ModulePermissions(
        "tenants",
        "Tenants",
        ("crear", "leer", "editar"),
        CONFIG,
        "Administración de plataforma (solo super_admin del tenant de plataforma).",
        hidden=True,
    ),
)


CATALOG_BY_MODULE: dict[str, ModulePermissions] = {m.module: m for m in CATALOG}


def is_known(module: str, action: str) -> bool:
    m = CATALOG_BY_MODULE.get(module)
    return m is not None and action in m.actions


def all_permissions() -> dict[str, set[str]]:
    """Every module/action of the catalog (effective set of a super_admin)."""
    return {m.module: set(m.actions) for m in CATALOG}


def catalog_as_dict() -> list[dict[str, object]]:
    """Serializable form for the frontend role editor."""
    return [
        {
            "module": m.module,
            "label": m.label,
            "actions": list(m.actions),
            "section": m.section,
            "description": m.description,
        }
        for m in CATALOG
        if not m.hidden
    ]
