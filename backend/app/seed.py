"""Idempotent seed: demo tenant, super_admin, dictionaries and demo cases.

Runs at container startup after alembic upgrade.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import session_scope, set_current_tenant
from app.core.logging import configure_logging, log
from app.core.security import hash_password
from app.domain.workflow import validate_definition
from app.modules.cases.repository import get_by_code as get_case_by_code
from app.modules.cases.service import create_case
from app.modules.dictionaries.models import Dictionary
from app.modules.dictionaries.schemas import DictionaryItemInput
from app.modules.dictionaries.service import (
    create_dictionary,
    list_dictionaries,
)
from app.modules.rbac.repository import assign_role_to_user
from app.modules.rbac.service import ensure_super_admin_role
from app.modules.taxonomy.schemas import (
    FieldDefinition,
    FieldType,
    TableColumn,
    TableColumnType,
)
from app.modules.taxonomy.service import create_category, create_definition, list_definitions
from app.modules.tenants.repository import create as create_tenant
from app.modules.tenants.repository import get_by_slug
from app.modules.treasury.service import seed_demo_treasury
from app.modules.users.repository import create as create_user
from app.modules.users.repository import get_by_email


def _items(values: list[str]) -> list[DictionaryItemInput]:
    return [
        DictionaryItemInput(valor=value, orden=index, activo=True)
        for index, value in enumerate(values)
    ]


def _seed_dictionaries(db: Session, tenant_id: UUID) -> dict[str, Dictionary]:
    specs: dict[str, tuple[str, list[str]]] = {
        "Tipo de documento": (
            "Documentos que se pueden cargar en un expediente.",
            [
                "Contrato",
                "Poder",
                "Acta constitutiva",
                "Certificado",
                "Póliza",
                "Licencia",
                "Declaración",
                "Otro",
            ],
        ),
        "Tipo de contrato": (
            "Modalidades de contratación.",
            ["Indefinido", "Temporal", "Por obra", "Pasantía"],
        ),
        "Departamento": (
            "Áreas de la organización.",
            [
                "Administración",
                "Comercial",
                "Finanzas",
                "Legal",
                "Operaciones",
                "Recursos Humanos",
                "Tecnología",
            ],
        ),
        "Cargo": (
            "Cargos o posiciones.",
            ["Analista", "Asistente", "Coordinador", "Gerente", "Director"],
        ),
        "Género": (
            "Opciones de género para datos personales.",
            ["Femenino", "Masculino", "Otro", "Prefiere no decir"],
        ),
    }
    existing = {dictionary.nombre: dictionary for dictionary in list_dictionaries(db, tenant_id)}
    result: dict[str, Dictionary] = {}
    for nombre, (descripcion, values) in specs.items():
        dictionary = existing.get(nombre)
        if dictionary is None:
            dictionary = create_dictionary(
                db,
                tenant_id=tenant_id,
                nombre=nombre,
                descripcion=descripcion,
                activo=True,
                items=_items(values),
            )
            log.info("seed.dictionary.created", nombre=nombre)
        result[nombre] = dictionary
    return result


def _create_proveedor(db: Session, tenant_id: UUID, dictionaries: dict[str, Dictionary]) -> None:
    definition = create_definition(
        db,
        tenant_id=tenant_id,
        nombre="Proveedor",
        descripcion="Taxonomía de ejemplo para alta y gestión de proveedores.",
        fields=[
            FieldDefinition(key="rif", label="RIF", type=FieldType.text, required=True, order=0),
            FieldDefinition(
                key="fecha_constitucion",
                label="Fecha de constitución",
                type=FieldType.date,
                order=1,
            ),
            FieldDefinition(
                key="activo", label="Proveedor activo", type=FieldType.checkbox, order=2
            ),
        ],
    )

    create_category(
        db,
        definition,
        nombre="Legal",
        descripcion="Documentos legales y societarios.",
        orden=0,
        fields=[
            FieldDefinition(
                key="tipo_documento",
                label="Tipo de documento",
                type=FieldType.dictionary,
                required=True,
                dictionary_id=dictionaries["Tipo de documento"].id,
                order=0,
            ),
            FieldDefinition(key="vigencia", label="Vigencia", type=FieldType.date, order=1),
            FieldDefinition(
                key="observaciones", label="Observaciones", type=FieldType.text, order=2
            ),
        ],
    )
    create_category(
        db,
        definition,
        nombre="Fiscal",
        descripcion="Declaraciones y solvencias.",
        orden=1,
        fields=[
            FieldDefinition(
                key="periodo",
                label="Periodo fiscal",
                type=FieldType.text,
                required=True,
                order=0,
            ),
            FieldDefinition(key="monto", label="Monto declarado", type=FieldType.number, order=1),
            FieldDefinition(
                key="declarado",
                label="Declaración presentada",
                type=FieldType.checkbox,
                order=2,
            ),
        ],
    )
    create_category(
        db,
        definition,
        nombre="Comercial",
        descripcion="Condiciones comerciales y anexos.",
        orden=2,
        fields=[
            FieldDefinition(
                key="condiciones",
                label="Condiciones",
                type=FieldType.table,
                order=0,
                columns=[
                    TableColumn(
                        key="concepto",
                        label="Concepto",
                        type=TableColumnType.text,
                        required=True,
                    ),
                    TableColumn(key="monto", label="Monto", type=TableColumnType.number),
                    TableColumn(key="vigente", label="Vigente", type=TableColumnType.checkbox),
                ],
            ),
        ],
    )

    if get_case_by_code(db, tenant_id, "PROV-001") is None:
        create_case(
            db,
            tenant_id=tenant_id,
            definicion_id=definition.id,
            codigo="PROV-001",
            nombre="Alimentos ABC",
            datos={
                "rif": "J-12345678-9",
                "fecha_constitucion": "2020-01-15",
                "activo": True,
            },
        )
        log.info("seed.case.created", codigo="PROV-001")


def _create_empleado(db: Session, tenant_id: UUID, dictionaries: dict[str, Dictionary]) -> None:
    definition = create_definition(
        db,
        tenant_id=tenant_id,
        nombre="Empleado",
        descripcion=(
            "Definición de ejemplo para Recursos Humanos. "
            "Sus categorías y formularios son totalmente configurables."
        ),
        fields=[
            FieldDefinition(
                key="cedula", label="Cédula", type=FieldType.text, required=True, order=0
            ),
            FieldDefinition(
                key="fecha_ingreso", label="Fecha de ingreso", type=FieldType.date, order=1
            ),
            FieldDefinition(
                key="departamento",
                label="Departamento",
                type=FieldType.dictionary,
                required=True,
                dictionary_id=dictionaries["Departamento"].id,
                order=2,
            ),
            FieldDefinition(
                key="cargo",
                label="Cargo",
                type=FieldType.dictionary,
                dictionary_id=dictionaries["Cargo"].id,
                order=3,
            ),
            FieldDefinition(
                key="activo", label="Empleado activo", type=FieldType.checkbox, order=4
            ),
        ],
    )

    create_category(
        db,
        definition,
        nombre="Datos personales",
        descripcion="Información personal y de contacto.",
        orden=0,
        fields=[
            FieldDefinition(
                key="fecha_nacimiento", label="Fecha de nacimiento", type=FieldType.date, order=0
            ),
            FieldDefinition(
                key="genero",
                label="Género",
                type=FieldType.dictionary,
                dictionary_id=dictionaries["Género"].id,
                order=1,
            ),
            FieldDefinition(key="direccion", label="Dirección", type=FieldType.text, order=2),
            FieldDefinition(key="telefono", label="Teléfono", type=FieldType.text, order=3),
            FieldDefinition(key="correo", label="Correo", type=FieldType.text, order=4),
        ],
    )
    create_category(
        db,
        definition,
        nombre="Contrato y cargo",
        descripcion="Condiciones laborales y asignación.",
        orden=1,
        fields=[
            FieldDefinition(
                key="tipo_contrato",
                label="Tipo de contrato",
                type=FieldType.dictionary,
                required=True,
                dictionary_id=dictionaries["Tipo de contrato"].id,
                order=0,
            ),
            FieldDefinition(key="salario", label="Salario", type=FieldType.number, order=1),
            FieldDefinition(key="fecha_fin", label="Fecha de fin", type=FieldType.date, order=2),
            FieldDefinition(
                key="observaciones", label="Observaciones", type=FieldType.text, order=3
            ),
        ],
    )
    create_category(
        db,
        definition,
        nombre="Documentos laborales",
        descripcion="Contratos, certificados y soportes del empleado.",
        orden=2,
        fields=[
            FieldDefinition(
                key="tipo_documento",
                label="Tipo de documento",
                type=FieldType.dictionary,
                required=True,
                dictionary_id=dictionaries["Tipo de documento"].id,
                order=0,
            ),
            FieldDefinition(key="vigencia", label="Vigencia", type=FieldType.date, order=1),
            FieldDefinition(
                key="observaciones", label="Observaciones", type=FieldType.text, order=2
            ),
        ],
    )

    if get_case_by_code(db, tenant_id, "EMP-001") is None:
        create_case(
            db,
            tenant_id=tenant_id,
            definicion_id=definition.id,
            codigo="EMP-001",
            nombre="Ana Pérez",
            datos={
                "cedula": "V-12345678",
                "fecha_ingreso": "2024-03-01",
                "departamento": "Recursos Humanos",
                "cargo": "Analista",
                "activo": True,
            },
        )
        log.info("seed.case.created", codigo="EMP-001")


def _seed_demo_taxonomy(db: Session, tenant_id: UUID) -> None:
    """Demo editable: diccionarios, definiciones y categorías de ejemplo."""
    dictionaries = _seed_dictionaries(db, tenant_id)
    existing = {definition.nombre for definition in list_definitions(db, tenant_id)}
    if "Proveedor" not in existing:
        _create_proveedor(db, tenant_id, dictionaries)
    if "Empleado" not in existing:
        _create_empleado(db, tenant_id, dictionaries)


def _seed_demo_workflow(db: Session, tenant_id: UUID, admin_role_id: UUID) -> None:
    """Workflow de ejemplo: revisión por cola de rol y aprobación por quien lo inicia."""
    from sqlalchemy import select

    from app.modules.workflows.models import WorkflowDefinition

    nombre = "Validación documental de expediente"
    exists = db.execute(
        select(WorkflowDefinition.id).where(
            WorkflowDefinition.tenant_id == tenant_id, WorkflowDefinition.nombre == nombre
        )
    ).first()
    if exists:
        return
    pasos = [
        {
            "key": "revision",
            "nombre": "Revisión documental",
            "tipo": "revision",
            "asignacion": {"tipo": "rol", "id": str(admin_role_id), "nombre": "super_admin"},
            "sla_horas": 24,
            "prioridad": "alta",
            "instrucciones": "Verifique vigencia, legibilidad y coincidencia del RIF/cédula.",
            "acciones": [
                {
                    "key": "conforme",
                    "etiqueta": "Conforme",
                    "destino": "aprobacion",
                    "resultado": None,
                    "requiere_comentario": False,
                },
                {
                    "key": "rechazar",
                    "etiqueta": "Rechazar",
                    "destino": "__fin__",
                    "resultado": "rechazado",
                    "requiere_comentario": True,
                },
            ],
        },
        {
            "key": "aprobacion",
            "nombre": "Aprobación final",
            "tipo": "aprobacion",
            "asignacion": {"tipo": "iniciador", "id": None, "nombre": "Quien inicia el proceso"},
            "sla_horas": 48,
            "prioridad": "media",
            "instrucciones": None,
            "acciones": [
                {
                    "key": "aprobar",
                    "etiqueta": "Aprobar",
                    "destino": "__fin__",
                    "resultado": "aprobado",
                    "requiere_comentario": False,
                },
                {
                    "key": "devolver",
                    "etiqueta": "Devolver a revisión",
                    "destino": "revision",
                    "resultado": None,
                    "requiere_comentario": True,
                },
            ],
        },
    ]
    assert not validate_definition(pasos, "revision")
    db.add(
        WorkflowDefinition(
            tenant_id=tenant_id,
            nombre=nombre,
            descripcion="Revisión por el equipo y aprobación final de quien inicia el proceso.",
            pasos=pasos,
            paso_inicial="revision",
            activo=True,
            version=1,
        )
    )
    db.flush()
    log.info("seed.workflow.created", nombre=nombre)


def run() -> None:
    configure_logging()
    if settings.is_production:
        raise RuntimeError("El seed demo está bloqueado en producción (APP_ENV=production).")
    if not settings.SEED_ADMIN_PASSWORD.strip():
        raise RuntimeError(
            "Defina SEED_ADMIN_PASSWORD en el entorno (.env) antes de ejecutar app.seed."
        )
    with session_scope() as db:
        tenant = get_by_slug(db, settings.SEED_TENANT_SLUG)
        if tenant is None:
            tenant = create_tenant(
                db, slug=settings.SEED_TENANT_SLUG, name=settings.SEED_TENANT_NAME
            )
            log.info("seed.tenant.created", slug=tenant.slug)

        set_current_tenant(db, tenant.id)
        role = ensure_super_admin_role(db, tenant.id)

        admin = get_by_email(db, tenant.id, settings.SEED_ADMIN_EMAIL)
        if admin is None:
            admin = create_user(
                db,
                tenant_id=tenant.id,
                email=settings.SEED_ADMIN_EMAIL,
                password_hash=hash_password(settings.SEED_ADMIN_PASSWORD),
                full_name="Super Administrador",
                must_change_password=True,
            )
            assign_role_to_user(db, admin.id, role.id)
            log.info("seed.admin.created", email=admin.email)
        else:
            log.info("seed.admin.exists", email=admin.email)

        _seed_demo_taxonomy(db, tenant.id)
        _seed_demo_workflow(db, tenant.id, role.id)
        seed_demo_treasury(db, tenant.id)


if __name__ == "__main__":
    run()
