"""Permission catalog (pure domain, no BD).

Roles are stored empty; the administrator ticks the boxes over this
catalog to build a role's permission set. New modules added in future
sprints extend this catalog only.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModulePermissions:
    module: str
    label: str
    actions: tuple[str, ...]


# Actions common to nearly every module
CRUD_ACTIONS: tuple[str, ...] = ("crear", "leer", "editar", "eliminar")

CATALOG: tuple[ModulePermissions, ...] = (
    ModulePermissions("tenants", "Tenants", ("crear", "leer", "editar")),
    ModulePermissions("usuarios", "Usuarios", (*CRUD_ACTIONS, "resetear_password")),
    ModulePermissions("rbac", "Roles y permisos", (*CRUD_ACTIONS, "asignar")),
    ModulePermissions("taxonomia", "Taxonomía documental", (*CRUD_ACTIONS, "publicar")),
    ModulePermissions("entidades", "Casos y expedientes", CRUD_ACTIONS),
    ModulePermissions("diccionarios", "Diccionarios documentales", (*CRUD_ACTIONS, "publicar")),
    ModulePermissions(
        "documentos",
        "Documentos",
        (*CRUD_ACTIONS, "descargar", "versionar"),
    ),
    ModulePermissions(
        "productos",
        "Productos y docs obligatorios",
        (*CRUD_ACTIONS, "configurar_obligatorios"),
    ),
    ModulePermissions("tareas", "Tareas y bandeja", (*CRUD_ACTIONS, "reasignar")),
    ModulePermissions(
        "workflows", "Workflows (procesos BPM)", (*CRUD_ACTIONS, "iniciar", "cancelar")
    ),
    ModulePermissions("alertas", "Alertas", (*CRUD_ACTIONS, "configurar_reglas")),
    ModulePermissions("rrhh", "Recursos humanos", (*CRUD_ACTIONS, "aprobar_movimiento")),
    ModulePermissions("pagos", "Pagos y tesoreria", (*CRUD_ACTIONS, "aprobar", "conciliar")),
    ModulePermissions(
        "reportes", "Reportes y dashboards", ("leer", "exportar", "crear_definicion")
    ),
    ModulePermissions("auditoria", "Auditoria", ("leer", "exportar")),
)


CATALOG_BY_MODULE: dict[str, ModulePermissions] = {m.module: m for m in CATALOG}


def is_known(module: str, action: str) -> bool:
    m = CATALOG_BY_MODULE.get(module)
    return m is not None and action in m.actions


def catalog_as_dict() -> list[dict[str, object]]:
    """Serializable form for the frontend role editor."""
    return [{"module": m.module, "label": m.label, "actions": list(m.actions)} for m in CATALOG]
