"""Servicio de notificaciones: alertas operativas vivas + eventos persistentes.

Todas las consultas se filtran por ``tenant_id`` (además de FORCE RLS) y por los
permisos RBAC efectivos del usuario autenticado.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload

from app.core.deps import CurrentUser
from app.modules.documents.models import Document
from app.modules.notifications.models import Notification, NotificationRead
from app.modules.rbac.service import effective_permissions
from app.modules.tasks.models import OPEN_STATES, Task
from app.modules.treasury.models import DeliveryNote, FiscalInvoice, Product, TreasuryOrder

_SEV_RANK = {"critical": 0, "warning": 1, "info": 2}


def emit(
    db: Session,
    *,
    tenant_id: UUID,
    modulo: str,
    categoria: str,
    titulo: str,
    mensaje: str = "",
    ruta: str = "/",
    severidad: str = "info",
    usuario_id: UUID | None = None,
    entidad_tipo: str | None = None,
    entidad_id: UUID | None = None,
    actor_nombre: str = "",
) -> Notification:
    """Registra una notificación persistente dentro de la transacción activa."""
    notif = Notification(
        tenant_id=tenant_id,
        usuario_id=usuario_id,
        modulo=modulo[:32],
        categoria=categoria[:40],
        severidad=severidad[:16],
        titulo=titulo[:200],
        mensaje=mensaje[:1000],
        ruta=ruta[:256],
        entidad_tipo=entidad_tipo[:32] if entidad_tipo else None,
        entidad_id=entidad_id,
        actor_nombre=actor_nombre[:200],
    )
    db.add(notif)
    db.flush()
    return notif


def _fmt_money(amount: Decimal, currency: str) -> str:
    return f"{currency} {amount:,.2f}"


def _build_items(db: Session, current: CurrentUser) -> list[dict[str, Any]]:
    perms = effective_permissions(db, current.role_ids, is_super_admin=current.is_super_admin)

    def can_read(module: str) -> bool:
        return current.is_super_admin or "leer" in perms.get(module, set())

    now = datetime.now(UTC)
    today = now.date()
    tid = current.tenant_id
    items: list[dict[str, Any]] = []

    # 1. Tareas y bandejas pendientes (asignadas al usuario, a sus roles o sin asignar)
    if can_read("tareas"):
        assignee_filters = [
            Task.asignado_usuario_id == current.id,
            and_(Task.asignado_usuario_id.is_(None), Task.asignado_rol_id.is_(None)),
        ]
        if current.role_ids:
            assignee_filters.append(
                and_(
                    Task.asignado_usuario_id.is_(None),
                    Task.asignado_rol_id.in_(list(current.role_ids)),
                )
            )
        task_stmt = (
            select(Task)
            .where(
                Task.tenant_id == tid,
                Task.estado.in_(OPEN_STATES),
                or_(*assignee_filters),
            )
            .order_by(Task.vence_en.asc().nullslast(), Task.created_at.desc())
            .limit(20)
        )
        for t in db.execute(task_stmt).unique().scalars():
            overdue = t.vence_en is not None and t.vence_en < now
            sev = "critical" if overdue or t.prioridad == "urgente" else "warning"
            if overdue and t.vence_en is not None:
                msg = f"Tarea vencida ({t.prioridad}) · pendiente en tu bandeja"
            elif t.asignado_usuario_id is None:
                msg = f"En cola de bandeja ({t.prioridad}) · lista para tomar"
            else:
                msg = f"Asignada a ti ({t.prioridad}) · pendiente de resolución"
            items.append(
                {
                    "key": f"task:{t.id}",
                    "categoria": "tareas_pendientes",
                    "modulo": "tareas",
                    "severidad": sev,
                    "titulo": f"Tarea pendiente: {t.titulo}",
                    "mensaje": msg,
                    "ruta": "/tasks",
                    "actor_nombre": "",
                    "created_at": t.vence_en or t.created_at,
                }
            )

    # 2. Documentos vencidos y próximos a vencer (<= 15 días)
    if can_read("alertas") or can_read("documentos"):
        horizon = today + timedelta(days=15)
        doc_stmt = (
            select(Document)
            .where(
                Document.tenant_id == tid,
                Document.fecha_vencimiento.is_not(None),
                Document.fecha_vencimiento <= horizon,
            )
            .options(joinedload(Document.caso), joinedload(Document.categoria))
            .order_by(Document.fecha_vencimiento.asc())
            .limit(20)
        )
        for doc in db.execute(doc_stmt).unique().scalars():
            assert doc.fecha_vencimiento is not None
            days_left = (doc.fecha_vencimiento - today).days
            caso_lbl = doc.caso.codigo if doc.caso else "Expediente"
            if days_left < 0:
                sev = "critical"
                titulo = f"Documento vencido: {doc.nombre}"
                msg = (
                    f"{caso_lbl} · venció hace {abs(days_left)} día(s) "
                    f"({doc.fecha_vencimiento.isoformat()})"
                )
            else:
                sev = "warning"
                titulo = f"Documento por vencer: {doc.nombre}"
                msg = (
                    f"{caso_lbl} · vence en {days_left} día(s) "
                    f"({doc.fecha_vencimiento.isoformat()})"
                )
            items.append(
                {
                    "key": f"doc_exp:{doc.id}:{doc.fecha_vencimiento.isoformat()}",
                    "categoria": "documentos_vencidos",
                    "modulo": "alertas",
                    "severidad": sev,
                    "titulo": titulo,
                    "mensaje": msg,
                    "ruta": f"/cases/{doc.caso_id}",
                    "actor_nombre": "",
                    "created_at": doc.updated_at or doc.created_at,
                }
            )

    # 3-6. Tesorería: Órdenes de compra, CxP/Pagos, Inventario bajo stock, Notas de entrega
    if can_read("pagos"):
        # 3. Órdenes de compra por pagar / facturar
        po_stmt = (
            select(TreasuryOrder)
            .where(
                TreasuryOrder.tenant_id == tid,
                TreasuryOrder.modo == "compra",
                TreasuryOrder.estado == "pendiente",
            )
            .order_by(
                TreasuryOrder.fecha_vencimiento.asc().nullslast(),
                TreasuryOrder.created_at.desc(),
            )
            .limit(15)
        )
        for order in db.execute(po_stmt).scalars():
            overdue = order.fecha_vencimiento is not None and order.fecha_vencimiento < today
            items.append(
                {
                    "key": f"po:{order.id}",
                    "categoria": "ordenes_compra",
                    "modulo": "pagos",
                    "severidad": "critical" if overdue else "warning",
                    "titulo": f"Orden de compra por pagar: {order.codigo}",
                    "mensaje": (
                        f"Proveedor {order.contraparte_nombre} · "
                        f"{_fmt_money(order.total, order.moneda)}"
                        + (
                            f" · vencida ({order.fecha_vencimiento.isoformat()})"
                            if overdue and order.fecha_vencimiento
                            else ""
                        )
                    ),
                    "ruta": "/payments",
                    "actor_nombre": "",
                    "created_at": order.created_at,
                }
            )

        # 4. CxP y pagos pendientes (facturas con saldo pendiente > 0)
        inv_stmt = (
            select(FiscalInvoice)
            .where(
                FiscalInvoice.tenant_id == tid,
                FiscalInvoice.saldo_pendiente > Decimal("0"),
                FiscalInvoice.estado_pago != "pagada",
            )
            .order_by(
                FiscalInvoice.fecha_vencimiento.asc().nullslast(),
                FiscalInvoice.created_at.desc(),
            )
            .limit(20)
        )
        for inv in db.execute(inv_stmt).scalars():
            is_cxp = inv.modo == "compra"
            overdue = inv.fecha_vencimiento is not None and inv.fecha_vencimiento < today
            counterparty = inv.emisor_nombre if is_cxp else inv.receptor_nombre
            label = "CxP por pagar" if is_cxp else "Cobro pendiente (CxC)"
            if is_cxp and overdue:
                sev = "critical"
            elif is_cxp or overdue:
                sev = "warning"
            else:
                sev = "info"
            items.append(
                {
                    "key": f"ap:{inv.id}:{inv.saldo_pendiente}",
                    "categoria": "cxp_pagos",
                    "modulo": "pagos",
                    "severidad": sev,
                    "titulo": f"{label}: {inv.numero_factura}",
                    "mensaje": (
                        f"{counterparty} · saldo {_fmt_money(inv.saldo_pendiente, inv.moneda)}"
                        + (
                            f" · vence {inv.fecha_vencimiento.isoformat()}"
                            if inv.fecha_vencimiento
                            else ""
                        )
                    ),
                    "ruta": "/payments",
                    "actor_nombre": "",
                    "created_at": inv.created_at,
                }
            )

        # 5. Inventario con bajo stock (stock_actual <= stock_minimo)
        prod_stmt = (
            select(Product)
            .where(
                Product.tenant_id == tid,
                Product.activo.is_(True),
                Product.stock_actual <= Product.stock_minimo,
            )
            .order_by(Product.stock_actual.asc(), Product.nombre.asc())
            .limit(20)
        )
        for prod in db.execute(prod_stmt).scalars():
            agotado = prod.stock_actual <= Decimal("0")
            items.append(
                {
                    "key": f"stock:{prod.id}:{prod.stock_actual}",
                    "categoria": "inventario_bajo",
                    "modulo": "pagos",
                    "severidad": "critical" if agotado else "warning",
                    "titulo": (
                        f"Sin stock: {prod.nombre}" if agotado else f"Bajo stock: {prod.nombre}"
                    ),
                    "mensaje": (
                        f"SKU {prod.sku} · actual {prod.stock_actual:g} {prod.unidad} "
                        f"(mínimo {prod.stock_minimo:g})"
                    ),
                    "ruta": "/payments",
                    "actor_nombre": "",
                    "created_at": prod.created_at,
                }
            )

        # 6. Notas de entrega pendientes
        dn_stmt = (
            select(DeliveryNote)
            .where(DeliveryNote.tenant_id == tid, DeliveryNote.estado == "pendiente")
            .order_by(DeliveryNote.fecha_emision.asc(), DeliveryNote.created_at.desc())
            .limit(15)
        )
        for dn in db.execute(dn_stmt).unique().scalars():
            tipo_lbl = "recepción" if dn.modo == "compra" else "despacho"
            items.append(
                {
                    "key": f"dn:{dn.id}",
                    "categoria": "notas_entrega",
                    "modulo": "pagos",
                    "severidad": "warning",
                    "titulo": f"Nota de entrega pendiente: {dn.numero_nota}",
                    "mensaje": (
                        f"Pendiente de {tipo_lbl} · {dn.contraparte_nombre} "
                        f"({dn.fecha_emision.isoformat()})"
                    ),
                    "ruta": "/payments",
                    "actor_nombre": "",
                    "created_at": dn.created_at,
                }
            )

    # 7 & 8. Eventos persistentes (documentos cargados, casos y expedientes creados)
    since = now - timedelta(days=30)
    ev_stmt = (
        select(Notification)
        .where(
            Notification.tenant_id == tid,
            Notification.created_at >= since,
            or_(Notification.usuario_id.is_(None), Notification.usuario_id == current.id),
        )
        .order_by(Notification.created_at.desc())
        .limit(30)
    )
    for ev in db.execute(ev_stmt).scalars():
        if not can_read(ev.modulo):
            continue
        items.append(
            {
                "key": f"ev:{ev.id}",
                "categoria": ev.categoria,
                "modulo": ev.modulo,
                "severidad": ev.severidad,
                "titulo": ev.titulo,
                "mensaje": ev.mensaje,
                "ruta": ev.ruta,
                "actor_nombre": ev.actor_nombre,
                "created_at": ev.created_at,
            }
        )

    return items


def list_for_user(db: Session, current: CurrentUser, *, limit: int = 80) -> dict[str, Any]:
    raw_items = _build_items(db, current)
    keys = [it["key"] for it in raw_items]
    read_keys: set[str] = set()
    if keys:
        read_keys = set(
            db.execute(
                select(NotificationRead.notif_key).where(
                    NotificationRead.tenant_id == current.tenant_id,
                    NotificationRead.usuario_id == current.id,
                    NotificationRead.notif_key.in_(keys),
                )
            )
            .scalars()
            .all()
        )

    resumen = {
        "tareas_pendientes": 0,
        "documentos_vencidos": 0,
        "ordenes_compra": 0,
        "cxp_pagos": 0,
        "inventario_bajo": 0,
        "notas_entrega": 0,
        "documento_cargado": 0,
        "caso_creado": 0,
    }
    unread_total = 0
    for it in raw_items:
        is_read = it["key"] in read_keys
        it["leida"] = is_read
        if not is_read:
            unread_total += 1
            cat = it["categoria"]
            if cat in resumen:
                resumen[cat] += 1

    raw_items.sort(
        key=lambda it: (
            1 if it["leida"] else 0,
            _SEV_RANK.get(it["severidad"], 9),
            -(it["created_at"].timestamp() if isinstance(it["created_at"], datetime) else 0.0),
        )
    )

    return {
        "unread_total": unread_total,
        "total": len(raw_items),
        "resumen": resumen,
        "items": raw_items[:limit],
    }


def mark_read(
    db: Session,
    current: CurrentUser,
    *,
    keys: list[str],
    mark_all: bool = False,
) -> dict[str, int]:
    target_keys: list[str]
    if mark_all:
        target_keys = [it["key"] for it in _build_items(db, current)]
    else:
        target_keys = [k.strip()[:128] for k in keys if k.strip()]

    unique_keys = list(dict.fromkeys(target_keys))
    if unique_keys:
        rows = [
            {"tenant_id": current.tenant_id, "usuario_id": current.id, "notif_key": k}
            for k in unique_keys
        ]
        stmt = (
            pg_insert(NotificationRead)
            .values(rows)
            .on_conflict_do_nothing(constraint="uq_notif_lectura_user_key")
        )
        db.execute(stmt)
        db.commit()

    refreshed = list_for_user(db, current, limit=1)
    return {"unread_total": int(refreshed["unread_total"]), "marked": len(unique_keys)}
