"""Motor de correo automático y plantillas desde Workflows para Pagos y tesorería.

Características de seguridad y resiliencia:
- Contraseña SMTP cifrada en reposo con Fernet (derivada de ``SECRET_KEY``); nunca
  se devuelve en texto plano a la interfaz.
- Interpolación segura ``{{variable}}`` sin evaluación de código (sin SSTI) y
  escape HTML automático en el correo HTML.
- Envío asíncrono en hilo en segundo plano con timeout de 12 s para que ningún
  proceso de tesorería se bloquee ni falle por problemas de red/SMTP.
- Registro completo de envíos, omisiones y errores en ``workflow_email_logs``.
"""

from __future__ import annotations

import base64
import hashlib
import html
import re
import smtplib
import threading
import time
from collections.abc import Mapping
from email.message import EmailMessage
from typing import Any
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import session_scope
from app.core.logging import log
from app.modules.audit import service as audit
from app.modules.audit.service import Actor
from app.modules.workflows.models import WorkflowEmailLog, WorkflowEmailRule, WorkflowSmtpConfig

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VAR_RE = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")

EMAIL_DATA_KEYS = (
    "correo",
    "email",
    "correo_electronico",
    "correo_proveedor",
    "correo_cliente",
    "e_mail",
    "mail",
)

TEMPLATE_VARIABLES: list[dict[str, str]] = [
    {"key": "empresa", "label": "Empresa emisora"},
    {"key": "empresa_rif", "label": "RIF de la empresa"},
    {"key": "contraparte", "label": "Proveedor / Cliente"},
    {"key": "contraparte_rif", "label": "RIF / Cédula contraparte"},
    {"key": "codigo", "label": "N.º Orden / Factura / Nota"},
    {"key": "fecha", "label": "Fecha de emisión / pago"},
    {"key": "vencimiento", "label": "Fecha de vencimiento"},
    {"key": "moneda", "label": "Moneda"},
    {"key": "total", "label": "Monto total"},
    {"key": "estado", "label": "Estado"},
    {"key": "referencia", "label": "Referencia / Control"},
    {"key": "metodo", "label": "Método de pago"},
    {"key": "banco", "label": "Banco / Plataforma"},
    {"key": "direccion_entrega", "label": "Dirección de entrega"},
    {"key": "items_resumen", "label": "Resumen de productos"},
]

DEFAULT_RULES: tuple[dict[str, Any], ...] = (
    {
        "proceso": "orden_compra",
        "nombre": "Orden de compra creada",
        "asunto": "Nueva Orden de Compra {{codigo}} — {{empresa}}",
        "cuerpo": (
            "Estimado(a) {{contraparte}},\n\n"
            "Le notificamos que {{empresa}} ({{empresa_rif}}) ha generado la Orden de Compra "
            "{{codigo}} con fecha {{fecha}}.\n\n"
            "Detalle de la orden:\n"
            "- Productos: {{items_resumen}}\n"
            "- Monto total: {{moneda}} {{total}}\n"
            "- Vencimiento / entrega estimada: {{vencimiento}}\n\n"
            "Por favor confirmar recepción y tiempo de despacho respondiendo a este correo.\n\n"
            "Atentamente,\n{{empresa}}"
        ),
        "adjuntar_pdf": False,
    },
    {
        "proceso": "orden_venta",
        "nombre": "Orden de venta creada",
        "asunto": "Confirmación de Orden de Venta {{codigo}} — {{empresa}}",
        "cuerpo": (
            "Estimado(a) {{contraparte}},\n\n"
            "Confirmamos el registro de su Orden de Venta {{codigo}} emitida por {{empresa}} "
            "el {{fecha}}.\n\n"
            "Resumen:\n"
            "- Productos: {{items_resumen}}\n"
            "- Total: {{moneda}} {{total}}\n"
            "- Estado: {{estado}}\n\n"
            "Gracias por su confianza.\n{{empresa}}"
        ),
        "adjuntar_pdf": False,
    },
    {
        "proceso": "factura_venta",
        "nombre": "Facturación fiscal emitida (venta)",
        "asunto": "Factura Fiscal {{codigo}} — {{empresa}}",
        "cuerpo": (
            "Estimado(a) {{contraparte}},\n\n"
            "Adjuntamos y notificamos la emisión de la Factura Fiscal {{codigo}} "
            "(N.º Control: {{referencia}}) correspondiente a {{empresa}}.\n\n"
            "Resumen del comprobante:\n"
            "- Fecha de emisión: {{fecha}}\n"
            "- Vencimiento: {{vencimiento}}\n"
            "- Total facturado: {{moneda}} {{total}}\n"
            "- Detalle: {{items_resumen}}\n\n"
            "Atentamente,\nDepartamento de Facturación y Tesorería — {{empresa}}"
        ),
        "adjuntar_pdf": True,
    },
    {
        "proceso": "factura_compra",
        "nombre": "Factura de compra registrada (proveedor)",
        "asunto": "Recepción de Factura {{codigo}} registrada — {{empresa}}",
        "cuerpo": (
            "Estimado(a) {{contraparte}},\n\n"
            "Confirmamos la recepción y registro contable de su factura {{codigo}} "
            "(Control: {{referencia}}) en {{empresa}} por un total de {{moneda}} {{total}}, "
            "con fecha de vencimiento {{vencimiento}}.\n\n"
            "Atentamente,\nCuentas por Pagar — {{empresa}}"
        ),
        "adjuntar_pdf": True,
    },
    {
        "proceso": "nota_entrega",
        "nombre": "Nota de entrega emitida",
        "asunto": "Nota de Entrega {{codigo}} — {{empresa}}",
        "cuerpo": (
            "Estimado(a) {{contraparte}},\n\n"
            "Se ha generado la Nota de Entrega {{codigo}} con fecha {{fecha}}.\n\n"
            "Datos de entrega:\n"
            "- Dirección: {{direccion_entrega}}\n"
            "- Productos: {{items_resumen}}\n"
            "- Estado: {{estado}}\n\n"
            "Adjuntamos el soporte PDF correspondiente.\n\n"
            "Atentamente,\nLogística y Despacho — {{empresa}}"
        ),
        "adjuntar_pdf": True,
    },
    {
        "proceso": "pago_proveedor",
        "nombre": "Pago a proveedor registrado",
        "asunto": "Notificación de Pago · Factura {{codigo}} — {{empresa}}",
        "cuerpo": (
            "Estimado(a) {{contraparte}},\n\n"
            "Le informamos que {{empresa}} ha registrado un pago correspondiente a la factura "
            "{{codigo}}.\n\n"
            "Datos del pago:\n"
            "- Fecha: {{fecha}}\n"
            "- Monto abonado: {{moneda}} {{total}}\n"
            "- Método: {{metodo}}\n"
            "- Banco / Plataforma: {{banco}}\n"
            "- N.º de referencia: {{referencia}}\n\n"
            "Atentamente,\nTesorería — {{empresa}}"
        ),
        "adjuntar_pdf": False,
    },
)

VALID_PROCESSES: frozenset[str] = frozenset(r["proceso"] for r in DEFAULT_RULES)


def _fernet() -> Fernet:
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plain: str) -> str:
    if not plain:
        return ""
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


def parse_email_list(raw: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[,;\s]+", raw or ""):
        addr = part.strip().lower()
        if addr and EMAIL_RE.match(addr) and addr not in seen:
            seen.add(addr)
            out.append(addr)
    return out


def extract_case_email(datos: Mapping[str, Any] | None) -> str | None:
    if not datos:
        return None
    lowered = {str(k).strip().lower(): v for k, v in datos.items()}
    for key in EMAIL_DATA_KEYS:
        val = lowered.get(key)
        if isinstance(val, str):
            addr = val.strip()
            if EMAIL_RE.match(addr):
                return addr
    # Búsqueda secundaria por clave parcial que contenga 'correo' o 'email'
    for k, val in lowered.items():
        if ("correo" in k or "email" in k) and isinstance(val, str):
            addr = val.strip()
            if EMAIL_RE.match(addr):
                return addr
    return None


def render_template(template: str, variables: Mapping[str, Any]) -> str:
    def _sub(match: re.Match[str]) -> str:
        key = match.group(1)
        val = variables.get(key)
        if val is None or str(val).strip() == "":
            return "—"
        return str(val)

    return VAR_RE.sub(_sub, template)


def build_html_email(subject: str, plain_body: str, empresa: str) -> str:
    paragraphs = [
        f"<p style='margin:0 0 12px 0;line-height:1.55;color:#1e293b;'>"
        f"{html.escape(block).replace(chr(10), '<br/>')}</p>"
        for block in plain_body.strip().split("\n\n")
        if block.strip()
    ]
    body_html = "".join(paragraphs) or "<p>Notificación automática de Flowly.</p>"
    safe_subject = html.escape(subject)
    safe_empresa = html.escape(empresa or "Flowly · Gestión y tesorería")
    return (
        "<!doctype html><html><body style='margin:0;padding:24px;background:#f1f5f9;"
        "font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Arial,sans-serif;'>"
        "<div style='max-width:620px;margin:0 auto;background:#ffffff;border-radius:12px;"
        "overflow:hidden;border:1px solid #e2e8f0;'>"
        "<div style='background:linear-gradient(135deg,#0f766e,#0d9488);padding:20px 26px;'>"
        f"<div style='color:#ccfbf1;font-size:12px;letter-spacing:.04em;text-transform:uppercase;'>"
        f"{safe_empresa}</div>"
        f"<h1 style='margin:6px 0 0 0;color:#ffffff;font-size:18px;font-weight:600;'>"
        f"{safe_subject}</h1></div>"
        f"<div style='padding:24px 26px;font-size:14px;'>{body_html}</div>"
        "<div style='padding:14px 26px;background:#f8fafc;border-top:1px solid #e2e8f0;"
        "font-size:11px;color:#64748b;'>"
        "Enviado automáticamente por Flowly · Gestión documental y tesorería.</div>"
        "</div></body></html>"
    )


def _send_smtp_message(
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    use_tls: bool,
    use_ssl: bool,
    from_email: str,
    from_name: str,
    reply_to: str,
    recipients: list[str],
    subject: str,
    plain_body: str,
    empresa: str,
    attachment: tuple[str, bytes, str] | None = None,
) -> None:
    msg = EmailMessage()
    sender = f"{from_name} <{from_email}>" if from_name else from_email
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(plain_body, subtype="plain", charset="utf-8")
    msg.add_alternative(build_html_email(subject, plain_body, empresa), subtype="html")
    if attachment is not None:
        fname, data, mime = attachment
        maintype, _, subtype = mime.partition("/")
        msg.add_attachment(
            data,
            maintype=maintype or "application",
            subtype=subtype or "octet-stream",
            filename=fname,
        )

    timeout = 12
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, timeout=timeout) as smtp:
            if username:
                smtp.login(username, password)
            smtp.send_message(msg, to_addrs=recipients)
    else:
        with smtplib.SMTP(host, port, timeout=timeout) as smtp:
            smtp.ehlo()
            if use_tls:
                smtp.starttls()
                smtp.ehlo()
            if username:
                smtp.login(username, password)
            smtp.send_message(msg, to_addrs=recipients)


# ---------------------------------------------------------------------------
# CRUD configuración SMTP, plantillas e historial
# ---------------------------------------------------------------------------
def _serialize_smtp(cfg: WorkflowSmtpConfig | None) -> dict[str, Any]:
    if cfg is None:
        return {
            "activo": False,
            "host": "",
            "port": 587,
            "username": "",
            "has_password": False,
            "use_tls": True,
            "use_ssl": False,
            "from_email": "",
            "from_name": "Flowly · Tesorería",
            "reply_to": "",
            "updated_at": None,
        }
    return {
        "activo": cfg.activo,
        "host": cfg.host,
        "port": cfg.port,
        "username": cfg.username,
        "has_password": bool(cfg.password_enc),
        "use_tls": cfg.use_tls,
        "use_ssl": cfg.use_ssl,
        "from_email": cfg.from_email,
        "from_name": cfg.from_name,
        "reply_to": cfg.reply_to,
        "updated_at": cfg.updated_at,
    }


def get_smtp_config(db: Session, tenant_id: UUID) -> dict[str, Any]:
    cfg = db.execute(
        select(WorkflowSmtpConfig).where(WorkflowSmtpConfig.tenant_id == tenant_id)
    ).scalar_one_or_none()
    return _serialize_smtp(cfg)


_EMAIL_RULE_CACHE_TTL_SECONDS = 30.0
_email_rule_cache_lock = threading.Lock()
_email_rule_cache: dict[tuple[UUID, str], tuple[float, bool]] = {}


def invalidate_email_rule_cache(tenant_id: UUID | None = None) -> None:
    """Invalida la caché de reglas/SMTP activas al guardar cambios."""
    with _email_rule_cache_lock:
        if tenant_id is None:
            _email_rule_cache.clear()
        else:
            stale = [k for k in _email_rule_cache if k[0] == tenant_id]
            for k in stale:
                _email_rule_cache.pop(k, None)


def has_active_treasury_email_rule(db: Session, tenant_id: UUID, proceso: str) -> bool:
    """Indica si el tenant tiene SMTP activo y la regla del proceso habilitada (TTL 30s)."""
    key = (tenant_id, proceso)
    now = time.monotonic()
    with _email_rule_cache_lock:
        cached = _email_rule_cache.get(key)
        if cached is not None and cached[0] > now:
            return cached[1]

    cfg_ok = (
        db.execute(
            select(WorkflowSmtpConfig.id).where(
                WorkflowSmtpConfig.tenant_id == tenant_id,
                WorkflowSmtpConfig.activo.is_(True),
                WorkflowSmtpConfig.host != "",
                WorkflowSmtpConfig.from_email != "",
            )
        ).scalar_one_or_none()
        is not None
    )
    active = False
    if cfg_ok:
        active = (
            db.execute(
                select(WorkflowEmailRule.id).where(
                    WorkflowEmailRule.tenant_id == tenant_id,
                    WorkflowEmailRule.proceso == proceso,
                    WorkflowEmailRule.activo.is_(True),
                )
            ).scalar_one_or_none()
            is not None
        )
    with _email_rule_cache_lock:
        _email_rule_cache[key] = (now + _EMAIL_RULE_CACHE_TTL_SECONDS, active)
    return active


def save_smtp_config(
    db: Session,
    tenant_id: UUID,
    actor: Actor,
    *,
    activo: bool,
    host: str,
    port: int,
    username: str,
    password: str | None,
    use_tls: bool,
    use_ssl: bool,
    from_email: str,
    from_name: str,
    reply_to: str,
) -> dict[str, Any]:
    cfg = db.execute(
        select(WorkflowSmtpConfig).where(WorkflowSmtpConfig.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if cfg is None:
        cfg = WorkflowSmtpConfig(tenant_id=tenant_id)
        db.add(cfg)

    clean_host = host.strip()
    clean_from = from_email.strip()
    if activo and (not clean_host or not clean_from):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Para activar el envío automático indique servidor SMTP (host) y correo remitente"
            ),
        )
    if clean_from and not EMAIL_RE.match(clean_from):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo remitente no tiene un formato válido",
        )
    clean_reply = reply_to.strip()
    if clean_reply and not EMAIL_RE.match(clean_reply):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo Reply-To no tiene un formato válido",
        )

    cfg.activo = activo
    cfg.host = clean_host
    cfg.port = port
    cfg.username = username.strip()
    if password is not None and password != "":
        cfg.password_enc = encrypt_secret(password)
    cfg.use_tls = use_tls
    cfg.use_ssl = use_ssl
    cfg.from_email = clean_from
    cfg.from_name = from_name.strip() or "Flowly · Tesorería"
    cfg.reply_to = clean_reply
    db.flush()
    audit.record_by(
        db,
        actor,
        "workflow.smtp_actualizado",
        "workflow",
        entidad_id=cfg.id,
        descripcion=(
            f"Actualizó configuración SMTP ({cfg.host or 'sin host'} · "
            f"{'activo' if cfg.activo else 'inactivo'})"
        ),
    )
    db.commit()
    db.refresh(cfg)
    invalidate_email_rule_cache(tenant_id)
    return _serialize_smtp(cfg)


def ensure_default_rules(db: Session, tenant_id: UUID) -> list[WorkflowEmailRule]:
    existing = {
        r.proceso: r
        for r in db.execute(
            select(WorkflowEmailRule).where(WorkflowEmailRule.tenant_id == tenant_id)
        ).scalars()
    }
    created_any = False
    for spec in DEFAULT_RULES:
        if spec["proceso"] not in existing:
            rule = WorkflowEmailRule(
                tenant_id=tenant_id,
                proceso=spec["proceso"],
                nombre=spec["nombre"],
                activo=False,
                asunto=spec["asunto"],
                cuerpo=spec["cuerpo"],
                enviar_a_contraparte=True,
                copia_emails="",
                adjuntar_pdf=spec["adjuntar_pdf"],
            )
            db.add(rule)
            existing[spec["proceso"]] = rule
            created_any = True
    if created_any:
        db.commit()
    order = [spec["proceso"] for spec in DEFAULT_RULES]
    return [existing[p] for p in order if p in existing]


def update_email_rule(
    db: Session,
    tenant_id: UUID,
    actor: Actor,
    proceso: str,
    *,
    activo: bool,
    nombre: str,
    asunto: str,
    cuerpo: str,
    enviar_a_contraparte: bool,
    copia_emails: str,
    adjuntar_pdf: bool,
) -> WorkflowEmailRule:
    if proceso not in VALID_PROCESSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"Proceso inválido: {proceso}"
        )
    ensure_default_rules(db, tenant_id)
    rule = db.execute(
        select(WorkflowEmailRule).where(
            WorkflowEmailRule.tenant_id == tenant_id,
            WorkflowEmailRule.proceso == proceso,
        )
    ).scalar_one()
    rule.activo = activo
    rule.nombre = nombre.strip() or rule.nombre
    rule.asunto = asunto.strip()
    rule.cuerpo = cuerpo.strip()
    rule.enviar_a_contraparte = enviar_a_contraparte
    rule.copia_emails = ", ".join(parse_email_list(copia_emails))
    rule.adjuntar_pdf = adjuntar_pdf
    audit.record_by(
        db,
        actor,
        "workflow.plantilla_correo_actualizada",
        "workflow",
        entidad_id=rule.id,
        descripcion=(
            f"Actualizó plantilla automática «{rule.nombre}» "
            f"({'activa' if rule.activo else 'inactiva'})"
        ),
    )
    db.commit()
    db.refresh(rule)
    invalidate_email_rule_cache(tenant_id)
    return rule


def sample_variables(proceso: str) -> dict[str, str]:
    return {
        "empresa": "Mi Empresa Demo C.A.",
        "empresa_rif": "J-40123456-7",
        "contraparte": "Distribuidora Proveedor Alfa C.A.",
        "contraparte_rif": "J-50998877-1",
        "codigo": "OC-00014" if "orden" in proceso else "FAC-000028",
        "fecha": "2026-12-13",
        "vencimiento": "2026-12-28",
        "moneda": "VES",
        "total": "14.500,00",
        "estado": "emitida",
        "referencia": "00-000128",
        "metodo": "Pago Móvil",
        "banco": "Banesco",
        "direccion_entrega": "Av. Francisco de Miranda, Chacao, Caracas",
        "items_resumen": "2x Laptop Corporativa, 4x Monitor 27",
    }


def preview_rule(asunto: str, cuerpo: str, proceso: str) -> dict[str, str]:
    sample = sample_variables(proceso)
    subj = render_template(asunto, sample)
    body = render_template(cuerpo, sample)
    return {
        "asunto": subj,
        "cuerpo_texto": body,
        "cuerpo_html": build_html_email(subj, body, sample["empresa"]),
    }


def list_email_logs(db: Session, tenant_id: UUID, *, limit: int = 50) -> list[WorkflowEmailLog]:
    return list(
        db.execute(
            select(WorkflowEmailLog)
            .where(WorkflowEmailLog.tenant_id == tenant_id)
            .order_by(WorkflowEmailLog.created_at.desc())
            .limit(limit)
        ).scalars()
    )


def send_test_email(
    db: Session,
    tenant_id: UUID,
    actor: Actor,
    *,
    to_email: str,
    proceso: str = "orden_compra",
) -> dict[str, Any]:
    clean_to = to_email.strip().lower()
    if not EMAIL_RE.match(clean_to):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Correo de destino inválido"
        )
    cfg = db.execute(
        select(WorkflowSmtpConfig).where(WorkflowSmtpConfig.tenant_id == tenant_id)
    ).scalar_one_or_none()
    if cfg is None or not cfg.host or not cfg.from_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Primero guarde la configuración SMTP (host y correo remitente)",
        )
    rules = ensure_default_rules(db, tenant_id)
    rule = next((r for r in rules if r.proceso == proceso), rules[0])
    preview = preview_rule(rule.asunto, rule.cuerpo, rule.proceso)
    subject = f"[PRUEBA] {preview['asunto']}"
    password = decrypt_secret(cfg.password_enc)

    try:
        _send_smtp_message(
            host=cfg.host,
            port=cfg.port,
            username=cfg.username,
            password=password,
            use_tls=cfg.use_tls,
            use_ssl=cfg.use_ssl,
            from_email=cfg.from_email,
            from_name=cfg.from_name,
            reply_to=cfg.reply_to,
            recipients=[clean_to],
            subject=subject,
            plain_body=preview["cuerpo_texto"],
            empresa=cfg.from_name,
        )
        entry = WorkflowEmailLog(
            tenant_id=tenant_id,
            proceso=rule.proceso,
            referencia_codigo="PRUEBA",
            destinatarios=clean_to,
            asunto=subject[:255],
            estado="enviado",
            detalle_error=None,
        )
        db.add(entry)
        audit.record_by(
            db,
            actor,
            "workflow.correo_prueba_enviado",
            "workflow",
            descripcion=f"Envió correo de prueba ({rule.proceso}) a {clean_to}",
        )
        db.commit()
        return {"ok": True, "detail": f"Correo de prueba enviado correctamente a {clean_to}."}
    except Exception as exc:
        err_msg = str(exc)[:500]
        entry = WorkflowEmailLog(
            tenant_id=tenant_id,
            proceso=rule.proceso,
            referencia_codigo="PRUEBA",
            destinatarios=clean_to,
            asunto=subject[:255],
            estado="error",
            detalle_error=err_msg,
        )
        db.add(entry)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo conectar o autenticar contra SMTP: {err_msg}",
        ) from exc


# ---------------------------------------------------------------------------
# Disparo automático desde Pagos y tesorería (no bloqueante)
# ---------------------------------------------------------------------------
def _record_log(
    tenant_id: UUID,
    *,
    proceso: str,
    referencia_codigo: str,
    destinatarios: str,
    asunto: str,
    estado: str,
    detalle_error: str | None = None,
) -> None:
    try:
        with session_scope(tenant_id) as s:
            s.add(
                WorkflowEmailLog(
                    tenant_id=tenant_id,
                    proceso=proceso,
                    referencia_codigo=referencia_codigo[:120],
                    destinatarios=destinatarios[:500],
                    asunto=asunto[:255],
                    estado=estado,
                    detalle_error=detalle_error[:1000] if detalle_error else None,
                )
            )
    except Exception as exc:
        log.warning("workflow_email.log_failed", error=str(exc))


def dispatch_treasury_email(
    db: Session,
    tenant_id: UUID,
    *,
    proceso: str,
    referencia_codigo: str,
    variables: Mapping[str, Any],
    contraparte_email: str | None = None,
    attachment: tuple[str, bytes, str] | None = None,
) -> bool:
    """Evalúa SMTP + regla activa para el proceso y dispara el envío en segundo plano.

    Retorna True si el correo fue encolado para envío; False si estaba inactivo o sin destinatarios.
    Nunca lanza excepciones hacia el flujo principal de tesorería.
    """
    try:
        cfg = db.execute(
            select(WorkflowSmtpConfig).where(WorkflowSmtpConfig.tenant_id == tenant_id)
        ).scalar_one_or_none()
        if cfg is None or not cfg.activo or not cfg.host or not cfg.from_email:
            return False

        rule = db.execute(
            select(WorkflowEmailRule).where(
                WorkflowEmailRule.tenant_id == tenant_id,
                WorkflowEmailRule.proceso == proceso,
            )
        ).scalar_one_or_none()
        if rule is None or not rule.activo:
            return False

        recipients: list[str] = []
        if rule.enviar_a_contraparte and contraparte_email:
            recipients.extend(parse_email_list(contraparte_email))
        for cc in parse_email_list(rule.copia_emails):
            if cc not in recipients:
                recipients.append(cc)

        subject = render_template(rule.asunto, variables)
        plain_body = render_template(rule.cuerpo, variables)
        empresa = str(variables.get("empresa") or cfg.from_name or "Flowly")

        if not recipients:
            db.add(
                WorkflowEmailLog(
                    tenant_id=tenant_id,
                    proceso=proceso,
                    referencia_codigo=referencia_codigo[:120],
                    destinatarios="",
                    asunto=subject[:255],
                    estado="omitido",
                    detalle_error=(
                        "Sin correo de proveedor/cliente en el expediente ni correos en copia (CC)."
                    ),
                )
            )
            db.commit()
            return False

        send_kwargs: dict[str, Any] = {
            "host": cfg.host,
            "port": cfg.port,
            "username": cfg.username,
            "password": decrypt_secret(cfg.password_enc),
            "use_tls": cfg.use_tls,
            "use_ssl": cfg.use_ssl,
            "from_email": cfg.from_email,
            "from_name": cfg.from_name,
            "reply_to": cfg.reply_to,
            "recipients": recipients,
            "subject": subject,
            "plain_body": plain_body,
            "empresa": empresa,
            "attachment": attachment if rule.adjuntar_pdf else None,
        }
        dest_str = ", ".join(recipients)

        def _worker() -> None:
            try:
                _send_smtp_message(**send_kwargs)
                _record_log(
                    tenant_id,
                    proceso=proceso,
                    referencia_codigo=referencia_codigo,
                    destinatarios=dest_str,
                    asunto=subject,
                    estado="enviado",
                )
            except Exception as exc:
                log.warning("workflow_email.send_failed", proceso=proceso, error=str(exc))
                _record_log(
                    tenant_id,
                    proceso=proceso,
                    referencia_codigo=referencia_codigo,
                    destinatarios=dest_str,
                    asunto=subject,
                    estado="error",
                    detalle_error=str(exc),
                )

        t = threading.Thread(target=_worker, name=f"wf-email-{proceso}", daemon=True)
        t.start()
        return True
    except Exception as exc:
        log.warning("workflow_email.dispatch_failed", proceso=proceso, error=str(exc))
        return False
