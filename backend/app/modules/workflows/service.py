"""Workflows: definición, inicio de procesos y avance por acciones.

Cada paso activo de una instancia existe como UNA tarea abierta en la bandeja
del actor responsable. Completar esa tarea con una acción mueve la instancia
al siguiente paso (creando la nueva tarea) o la finaliza.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.domain.workflow import WorkflowError, get_step, transition, validate_definition
from app.modules.audit import service as audit
from app.modules.cases import service as cases
from app.modules.documents import service as documents
from app.modules.rbac import service as rbac
from app.modules.tasks import service as tasks
from app.modules.tasks.models import Task
from app.modules.taxonomy import service as taxonomy
from app.modules.users import service as users
from app.modules.workflows.models import WorkflowDefinition, WorkflowInstance
from app.modules.workflows.schemas import WorkflowBase


def _bad_request(errors: list[str]) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail="; ".join(errors))


def _validate(db: Session, tenant_id: UUID, payload: WorkflowBase) -> list[dict[str, Any]]:
    pasos = [p.model_dump(mode="json") for p in payload.pasos]
    errors = validate_definition(pasos, payload.paso_inicial)
    if errors:
        raise _bad_request(errors)
    for paso, stored in zip(payload.pasos, pasos, strict=True):
        a = paso.asignacion
        stored["asignacion"]["nombre"] = "Quien inicia el proceso"
        if a.tipo in {"rol", "usuario"}:
            try:
                tasks.validate_assignee(
                    db,
                    tenant_id,
                    a.id if a.tipo == "usuario" else None,
                    a.id if a.tipo == "rol" else None,
                )
            except HTTPException as exc:
                raise _bad_request([f"Paso «{paso.nombre}»: {exc.detail}"]) from exc
            assert a.id is not None
            if a.tipo == "usuario":
                user = users.get_user(db, tenant_id, a.id)
                stored["asignacion"]["nombre"] = user.full_name if user else ""
            else:
                role = rbac.get_role(db, a.id)
                stored["asignacion"]["nombre"] = role.name if role else ""
    if (
        payload.definicion_caso_id
        and taxonomy.get_definition(db, tenant_id, payload.definicion_caso_id) is None
    ):
        raise _bad_request(["La definición de caso no existe"])
    return pasos


def list_definitions(db: Session, tenant_id: UUID) -> Sequence[WorkflowDefinition]:
    return (
        db.execute(
            select(WorkflowDefinition)
            .where(WorkflowDefinition.tenant_id == tenant_id)
            .order_by(WorkflowDefinition.nombre)
        )
        .scalars()
        .all()
    )


def get_definition_or_404(db: Session, tenant_id: UUID, workflow_id: UUID) -> WorkflowDefinition:
    wf = db.execute(
        select(WorkflowDefinition).where(
            WorkflowDefinition.id == workflow_id, WorkflowDefinition.tenant_id == tenant_id
        )
    ).scalar_one_or_none()
    if wf is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Workflow no encontrado")
    return wf


def _name_taken(db: Session, tenant_id: UUID, nombre: str, exclude: UUID | None = None) -> bool:
    stmt = select(WorkflowDefinition.id).where(
        WorkflowDefinition.tenant_id == tenant_id,
        func.lower(WorkflowDefinition.nombre) == nombre.lower(),
    )
    if exclude:
        stmt = stmt.where(WorkflowDefinition.id != exclude)
    return db.execute(stmt).first() is not None


def create_definition(db: Session, actor: CurrentUser, payload: WorkflowBase) -> WorkflowDefinition:
    pasos = _validate(db, actor.tenant_id, payload)
    if _name_taken(db, actor.tenant_id, payload.nombre):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Ya existe un workflow con ese nombre")
    wf = WorkflowDefinition(
        tenant_id=actor.tenant_id,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
        definicion_caso_id=payload.definicion_caso_id,
        pasos=pasos,
        paso_inicial=payload.paso_inicial,
        activo=payload.activo,
        version=1,
    )
    db.add(wf)
    db.flush()
    audit.record_by(
        db,
        actor,
        "workflow.creado",
        "workflow",
        entidad_id=wf.id,
        descripcion=f"Creó el workflow «{wf.nombre}» ({len(pasos)} pasos)",
    )
    db.commit()
    return wf


def update_definition(
    db: Session, actor: CurrentUser, wf: WorkflowDefinition, payload: WorkflowBase
) -> WorkflowDefinition:
    pasos = _validate(db, actor.tenant_id, payload)
    if _name_taken(db, actor.tenant_id, payload.nombre, exclude=wf.id):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Ya existe un workflow con ese nombre")
    wf.nombre = payload.nombre
    wf.descripcion = payload.descripcion
    wf.definicion_caso_id = payload.definicion_caso_id
    wf.pasos = pasos
    wf.paso_inicial = payload.paso_inicial
    wf.activo = payload.activo
    wf.version += 1
    audit.record_by(
        db,
        actor,
        "workflow.actualizado",
        "workflow",
        entidad_id=wf.id,
        descripcion=f"Actualizó el workflow «{wf.nombre}» a la versión {wf.version}",
    )
    db.commit()
    return wf


def _snapshot(wf: WorkflowDefinition) -> dict[str, Any]:
    return {
        "nombre": wf.nombre,
        "version": wf.version,
        "paso_inicial": wf.paso_inicial,
        "pasos": wf.pasos,
    }


def _open_step_task(
    db: Session, instance: WorkflowInstance, step_key: str, actor: CurrentUser
) -> Task:
    paso = get_step(instance.snapshot, step_key)
    asignacion = paso.get("asignacion") or {}
    usuario_id: UUID | None = None
    rol_id: UUID | None = None
    if asignacion.get("tipo") == "usuario":
        usuario_id = UUID(str(asignacion["id"]))
    elif asignacion.get("tipo") == "rol":
        rol_id = UUID(str(asignacion["id"]))
    else:  # iniciador
        usuario_id = instance.iniciado_por or actor.id
    documento = f" · {instance.documento_nombre}" if instance.documento_nombre else ""
    return tasks.create_task(
        db,
        tenant_id=instance.tenant_id,
        tipo="paso_workflow",
        titulo=f"{paso['nombre']} · {instance.caso_codigo}{documento}",
        descripcion=paso.get("instrucciones"),
        actor=actor,
        caso_id=instance.caso_id,
        documento_id=instance.documento_id,
        instancia_id=instance.id,
        paso_key=step_key,
        asignado_usuario_id=usuario_id,
        asignado_rol_id=rol_id,
        prioridad=paso.get("prioridad", "media"),
        sla_horas=paso.get("sla_horas"),
        acciones=[
            {
                "key": a["key"],
                "etiqueta": a["etiqueta"],
                "resultado": a.get("resultado"),
                "requiere_comentario": a.get("requiere_comentario", False),
                "destino": a["destino"],
            }
            for a in paso["acciones"]
        ],
    )


def get_instance_or_404(db: Session, tenant_id: UUID, instance_id: UUID) -> WorkflowInstance:
    instance = (
        db.execute(
            select(WorkflowInstance).where(
                WorkflowInstance.id == instance_id, WorkflowInstance.tenant_id == tenant_id
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if instance is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Proceso no encontrado")
    return instance


def start(
    db: Session,
    actor: CurrentUser,
    *,
    workflow_id: UUID,
    caso_id: UUID,
    documento_id: UUID | None,
) -> WorkflowInstance:
    wf = get_definition_or_404(db, actor.tenant_id, workflow_id)
    if not wf.activo:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="El workflow está inactivo")
    case = cases.get_case_or_404(db, actor.tenant_id, caso_id)
    if wf.definicion_caso_id and wf.definicion_caso_id != case.definicion_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="El workflow no aplica a la definición de este expediente",
        )
    if documento_id is not None:
        document = documents.get_document_or_404(db, actor.tenant_id, documento_id)
        if document.caso_id != case.id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, detail="El documento no pertenece al expediente"
            )
    running = db.execute(
        select(WorkflowInstance.id).where(
            WorkflowInstance.tenant_id == actor.tenant_id,
            WorkflowInstance.workflow_id == wf.id,
            WorkflowInstance.caso_id == case.id,
            WorkflowInstance.documento_id.is_(None)
            if documento_id is None
            else WorkflowInstance.documento_id == documento_id,
            WorkflowInstance.estado == "en_curso",
        )
    ).first()
    if running is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Ya hay un proceso en curso de este workflow"
        )

    instance = WorkflowInstance(
        tenant_id=actor.tenant_id,
        workflow_id=wf.id,
        caso_id=case.id,
        documento_id=documento_id,
        estado="en_curso",
        paso_actual=wf.paso_inicial,
        snapshot=_snapshot(wf),
        iniciado_por=actor.id,
    )
    db.add(instance)
    db.flush()
    db.refresh(instance)
    audit.record_by(
        db,
        actor,
        "workflow.iniciado",
        "workflow_instancia",
        entidad_id=instance.id,
        caso_id=case.id,
        documento_id=documento_id,
        descripcion=f"Inició «{wf.nombre}» en {case.codigo}",
        detalles={"version": wf.version, "paso": wf.paso_inicial},
    )
    _open_step_task(db, instance, wf.paso_inicial, actor)
    if documento_id is not None:
        doc = documents.get_document_or_404(db, actor.tenant_id, documento_id)
        if doc.estado_revision == "pendiente":
            documents.set_review_state(db, doc, "en_revision", actor)
    db.commit()
    return get_instance_or_404(db, actor.tenant_id, instance.id)


def complete_task(
    db: Session, actor: CurrentUser, task: Task, action_key: str, comentario: str | None
) -> Task:
    """Cierra una tarea de workflow y avanza el proceso."""
    if task.instancia_id is None:
        return tasks.complete(db, task, actor, action_key, comentario)
    instance = get_instance_or_404(db, actor.tenant_id, task.instancia_id)
    if instance.estado != "en_curso" or instance.paso_actual != task.paso_key:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="El proceso ya avanzó o finalizó")
    accion = tasks.close_task(db, task, actor, action_key, comentario)
    try:
        siguiente, _ = transition(instance.snapshot, instance.paso_actual or "", action_key)
    except WorkflowError as exc:
        raise _bad_request([str(exc)]) from exc

    if accion.get("resultado") and instance.documento is not None:
        documents.set_review_state(
            db,
            instance.documento,
            accion["resultado"],
            actor,
            comentario=comentario,
            tarea_id=task.id,
        )

    origen = instance.paso_actual
    if siguiente is None:
        instance.estado = "completado"
        instance.paso_actual = None
        instance.finalizado_at = datetime.now(UTC)
        audit.record_by(
            db,
            actor,
            "workflow.finalizado",
            "workflow_instancia",
            entidad_id=instance.id,
            caso_id=instance.caso_id,
            documento_id=instance.documento_id,
            tarea_id=task.id,
            descripcion=f"Finalizó «{instance.workflow_nombre}» con «{accion.get('etiqueta')}»",
            detalles={"desde": origen, "accion": action_key},
        )
    else:
        instance.paso_actual = siguiente
        audit.record_by(
            db,
            actor,
            "workflow.avanzado",
            "workflow_instancia",
            entidad_id=instance.id,
            caso_id=instance.caso_id,
            documento_id=instance.documento_id,
            tarea_id=task.id,
            descripcion=(
                f"«{instance.workflow_nombre}»: "
                f"{get_step(instance.snapshot, origen or '')['nombre']}"
                f" → {get_step(instance.snapshot, siguiente)['nombre']}"
            ),
            detalles={"desde": origen, "hacia": siguiente, "accion": action_key},
        )
        _open_step_task(db, instance, siguiente, actor)
    db.commit()
    return tasks.get_task_or_404(db, actor.tenant_id, task.id)


def cancel(db: Session, actor: CurrentUser, instance: WorkflowInstance, motivo: str | None) -> None:
    if instance.estado != "en_curso":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="El proceso no está en curso")
    instance.estado = "cancelado"
    instance.finalizado_at = datetime.now(UTC)
    tasks.cancel_open_tasks_for_instance(db, instance.id)
    audit.record_by(
        db,
        actor,
        "workflow.cancelado",
        "workflow_instancia",
        entidad_id=instance.id,
        caso_id=instance.caso_id,
        documento_id=instance.documento_id,
        descripcion=f"Canceló «{instance.workflow_nombre}»",
        detalles={"motivo": motivo},
    )
    db.commit()


def list_instances(
    db: Session,
    tenant_id: UUID,
    *,
    caso_id: UUID | None = None,
    estado: str | None = None,
    limit: int = 200,
) -> Sequence[WorkflowInstance]:
    stmt = select(WorkflowInstance).where(WorkflowInstance.tenant_id == tenant_id)
    if caso_id:
        stmt = stmt.where(WorkflowInstance.caso_id == caso_id)
    if estado:
        stmt = stmt.where(WorkflowInstance.estado == estado)
    stmt = stmt.order_by(WorkflowInstance.created_at.desc()).limit(limit)
    return db.execute(stmt).unique().scalars().all()


def instance_tasks(db: Session, tenant_id: UUID, instance_id: UUID) -> Sequence[Task]:
    return (
        db.execute(
            select(Task)
            .where(Task.tenant_id == tenant_id, Task.instancia_id == instance_id)
            .order_by(Task.created_at.asc())
        )
        .unique()
        .scalars()
        .all()
    )
