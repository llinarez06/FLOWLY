"""Servicio de notificaciones: alertas operativas vivas + eventos persistentes.

Todas las consultas se filtran por ``tenant_id`` (además de FORCE RLS) y por los
permisos RBAC efectivos del usuario autenticado.
"""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser
from app.modules.cases.models import Case
from app.modules.documents.models import Document
from app.modules.notifications.models import Notification, NotificationRead
from app.modules.rbac.service import effective_permissions
from app.modules.tasks.models import OPEN_STATES, Task
from app.modules.treasury.models import DeliveryNote, FiscalInvoice, Product, TreasuryOrder

_SEV_RANK = {"critical": 0, "warning": 1, "info": 2}
_NOTIF_CACHE_TTL_SECONDS = 10.0
_notif_cache_lock = threading.Lock()
_notif_cache: dict[tuple[UUID, UUID], tuple[float, list[dict[str, Any]]]] = {}


def invalidate_notifications_cache(tenant_id: UUID | None = None) -> None:
    """Invalida la caché de notificaciones del tenant tras mutaciones o lecturas."""
    with _notif_cache_lock:
        if tenant_id is None:
            _notif_cache.clear()
        else:
            stale = [k for k in _notif_cache if k[0] == tenant_id]
            for k in stale:
                _notif_cache.pop(k, None)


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
    invalidate_notifications_cache(tenant_id)
    return notif


def _fmt_money(amount: Decimal, currency: str) -> str:
    return f"{currency} {amount:,.2f}"


def _build_items(db: Session, current: CurrentUser) -> list[dict[str, Any]]:
    cache_key = (current.tenant_id, current.id)
    now_mono = time.monotonic()
    with _notif_cache_lock:
        cached = _notif_cache.get(cache_key)
        if cached is not None and cached[0] > now_mono:
            return [dict(item) for item in cached[1]]

    perms = effective_permissions(db, current.role_ids, is_super_admin=current.is_super_admin)

    def can_read(module: str) -> bool:
        return current.is_super_admin or "leer" in perms.get(module, set())

    now = datetime.now(UTC)
    today = now.date()
    tid = current.tenant_id
    items: list[dict[str, Any]] = []

    # 1. Tareas y bandejas pendientes (consulta escalar sin hidratar relaciones ORM)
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
            select(
                Task.id,
                Task.titulo,
                Task.prioridad,
                Task.vence_en,
                Task.asignado_usuario_id,
                Task.created_at,
            )
            .where(
                Task.tenant_id == tid,
                Task.estado.in_(OPEN_STATES),
                or_(*assignee_filters),
            )
            .order_by(Task.vence_en.asc().nullslast(), Task.created_at.desc())
            .limit(20)
        )
        for task_id, titulo, prioridad, vence_en, asignado_uid, created_at in db.execute(task_stmt):
            overdue = vence_en is not None and vence_en < now
            sev = "critical" if overdue or prioridad == "urgente" else "warning"
            if overdue and vence_en is not None:
                msg = f"Tarea vencida ({prioridad}) · pendiente en tu bandeja"
            elif asignado_uid is None:
                msg = f"En cola de bandeja ({prioridad}) · lista para tomar"
            else:
                msg = f"Asignada a ti ({prioridad}) · pendiente de resolución"
            items.append(
                {
                    "key": f"task:{task_id}",
                    "categoria": "tareas_pendientes",
                    "modulo": "tareas",
                    "severidad": sev,
                    "titulo": f"Tarea pendiente: {titulo}",
                    "mensaje": msg,
                    "ruta": "/tasks",
                    "actor_nombre": "",
                    "created_at": vence_en or created_at,
                }
            )

    # 2. Documentos vencidos y próximos a vencer (<= 15 días)
    if can_read("alertas") or can_read("documentos"):
        horizon = today + timedelta(days=15)
        doc_stmt = (
            select(
                Document.id,
                Document.nombre,
                Document.caso_id,
                Document.fecha_vencimiento,
                Document.updated_at,
                Document.created_at,
                Case.codigo,
            )
            .outerjoin(Case, Case.id == Document.caso_id)
            .where(
                Document.tenant_id == tid,
                Document.fecha_vencimiento.is_not(None),
                Document.fecha_vencimiento <= horizon,
            )
            .order_by(Document.fecha_vencimiento.asc())
            .limit(20)
        )
        for doc_id, doc_nombre, caso_id, vence, updated_at, created_at, caso_cod in db.execute(
            doc_stmt
        ):
            assert vence is not None
            days_left = (vence - today).days
            caso_lbl = caso_cod or "Expediente"
            if days_left < 0:
                sev = "critical"
                titulo = f"Documento vencido: {doc_nombre}"
                msg = (
                    f"{caso_lbl} · venció hace {abs(days_left)} día(s) "
                    f"({vence.isoformat()})"
                )
            else:
                sev = "warning"
                titulo = f"Documento por vencer: {doc_nombre}"
                msg = f"{caso_lbl} · vence en {days_left} día(s) ({vence.isoformat()})"
            items.append(
                {
                    "key": f"doc_exp:{doc_id}:{vence.isoformat()}",
                    "categoria": "documentos_vencidos",
                    "modulo": "alertas",
                    "severidad": sev,
                    "titulo": titulo,
                    "mensaje": msg,
                    "ruta": f"/cases/{caso_id}",
                    "actor_nombre": "",
                    "created_at": updated_at or created_at,
                }
            )

    # 3-6. Tesorería: consultas escalares sin cargar relaciones ni selectin
    if can_read("pagos"):
        # 3. Órdenes de compra por pagar / facturar
        po_stmt = (
            select(
                TreasuryOrder.id,
                TreasuryOrder.codigo,
                TreasuryOrder.contraparte_nombre,
                TreasuryOrder.total,
                TreasuryOrder.moneda,
                TreasuryOrder.fecha_vencimiento,
                TreasuryOrder.created_at,
            )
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
        for ord_id, codigo, contraparte, total, moneda, vence_ord, created_at in db.execute(
            po_stmt
        ):
            overdue = vence_ord is not None and vence_ord < today
            items.append(
                {
                    "key": f"po:{ord_id}",
                    "categoria": "ordenes_compra",
                    "modulo": "pagos",
                    "severidad": "critical" if overdue else "warning",
                    "titulo": f"Orden de compra por pagar: {codigo}",
                    "mensaje": (
                        f"Proveedor {contraparte} · {_fmt_money(total, moneda)}"
                        + (
                            f" · vencida ({vence_ord.isoformat()})"
                            if overdue and vence_ord
                            else ""
                        )
                    ),
                    "ruta": "/payments",
                    "actor_nombre": "",
                    "created_at": created_at,
                }
            )

        # 4. CxP y pagos pendientes (facturas con saldo pendiente > 0)
        inv_stmt = (
            select(
                FiscalInvoice.id,
                FiscalInvoice.modo,
                FiscalInvoice.numero_factura,
                FiscalInvoice.emisor_nombre,
                FiscalInvoice.receptor_nombre,
                FiscalInvoice.saldo_pendiente,
                FiscalInvoice.moneda,
                FiscalInvoice.fecha_vencimiento,
                FiscalInvoice.created_at,
            )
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
        for (
            inv_id,
            modo,
            num_fac,
            emisor,
            receptor,
            saldo,
            moneda,
            vence_inv,
            created_at,
        ) in db.execute(inv_stmt):
            is_cxp = modo == "compra"
            overdue = vence_inv is not None and vence_inv < today
            counterparty = emisor if is_cxp else receptor
            label = "CxP por pagar" if is_cxp else "Cobro pendiente (CxC)"
            if is_cxp and overdue:
                sev = "critical"
            elif is_cxp or overdue:
                sev = "warning"
            else:
                sev = "info"
            items.append(
                {
                    "key": f"ap:{inv_id}:{saldo}",
                    "categoria": "cxp_pagos",
                    "modulo": "pagos",
                    "severidad": sev,
                    "titulo": f"{label}: {num_fac}",
                    "mensaje": (
                        f"{counterparty} · saldo {_fmt_money(saldo, moneda)}"
                        + (f" · vence {vence_inv.isoformat()}" if vence_inv else "")
                    ),
                    "ruta": "/payments",
                    "actor_nombre": "",
                    "created_at": created_at,
                }
            )

        # 5. Inventario con bajo stock (stock_actual <= stock_minimo)
        prod_stmt = (
            select(
                Product.id,
                Product.sku,
                Product.nombre,
                Product.unidad,
                Product.stock_actual,
                Product.stock_minimo,
                Product.created_at,
            )
            .where(
                Product.tenant_id == tid,
                Product.activo.is_(True),
                Product.stock_actual <= Product.stock_minimo,
            )
            .order_by(Product.stock_actual.asc(), Product.nombre.asc())
            .limit(20)
        )
        for prod_id, sku, nombre, unidad, stock_act, stock_min, created_at in db.execute(prod_stmt):
            agotado = stock_act <= Decimal("0")
            items.append(
                {
                    "key": f"stock:{prod_id}:{stock_act}",
                    "categoria": "inventario_bajo",
                    "modulo": "pagos",
                    "severidad": "critical" if agotado else "warning",
                    "titulo": f"Sin stock: {nombre}" if agotado else f"Bajo stock: {nombre}",
                    "mensaje": (
                        f"SKU {sku} · actual {stock_act:g} {unidad} (mínimo {stock_min:g})"
                    ),
                    "ruta": "/payments",
                    "actor_nombre": "",
                    "created_at": created_at,
                }
            )

        # 6. Notas de entrega pendientes
        dn_stmt = (
            select(
                DeliveryNote.id,
                DeliveryNote.modo,
                DeliveryNote.numero_nota,
                DeliveryNote.contraparte_nombre,
                DeliveryNote.fecha_emision,
                DeliveryNote.created_at,
            )
            .where(DeliveryNote.tenant_id == tid, DeliveryNote.estado == "pendiente")
            .order_by(DeliveryNote.fecha_emision.asc(), DeliveryNote.created_at.desc())
            .limit(15)
        )
        for dn_id, dn_modo, num_nota, contraparte, fecha_em, created_at in db.execute(dn_stmt):
            tipo_lbl = "recepción" if dn_modo == "compra" else "despacho"
            items.append(
                {
                    "key": f"dn:{dn_id}",
                    "categoria": "notas_entrega",
                    "modulo": "pagos",
                    "severidad": "warning",
                    "titulo": f"Nota de entrega pendiente: {num_nota}",
                    "mensaje": (
                        f"Pendiente de {tipo_lbl} · {contraparte} ({fecha_em.isoformat()})"
                    ),
                    "ruta": "/payments",
                    "actor_nombre": "",
                    "created_at": created_at,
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

    with _notif_cache_lock:
        _notif_cache[cache_key] = (now_mono + _NOTIF_CACHE_TTL_SECONDS, [dict(i) for i in items])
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
        invalidate_notifications_cache(current.tenant_id)

    refreshed = list_for_user(db, current, limit=1)
    return {"unread_total": int(refreshed["unread_total"]), "marked": len(unique_keys)}
