"""Tests de optimizaciones de arquitectura y rendimiento (SQL summary, índices, GZip, cachés)."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.tenants.models import Tenant
from app.modules.tenants.service import update_tenant


def test_sql_summary_matches_real_treasury_state_and_pagination_bounds(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    headers = auth_headers

    # 1. Crear producto con stock bajo (stock 2 <= mínimo 5) y producto normal (stock 10 > mínimo 2)
    p1 = client.post(
        "/api/v1/treasury/products",
        headers=headers,
        json={
            "sku": "PERF-LOW-1",
            "nombre": "Switch 24P",
            "unidad": "unidad",
            "stock_actual": "2",
            "stock_minimo": "5",
            "costo_unitario": "100.00",
            "precio_venta": "150.00",
            "aplica_iva": False,
        },
    ).json()
    p2 = client.post(
        "/api/v1/treasury/products",
        headers=headers,
        json={
            "sku": "PERF-OK-2",
            "nombre": "Router Empresarial",
            "unidad": "unidad",
            "stock_actual": "10",
            "stock_minimo": "2",
            "costo_unitario": "50.00",
            "precio_venta": "90.00",
            "aplica_iva": False,
        },
    ).json()

    # 2. Crear banco con saldo inicial 5000.00
    bank = client.post(
        "/api/v1/treasury/banks",
        headers=headers,
        json={
            "banco_nombre": "Banco Perf",
            "numero_cuenta": "0102-0001-00009999",
            "tipo_cuenta": "corriente",
            "titular": "Empresa Perf",
            "moneda": "VES",
            "saldo_inicial": "5000.00",
        },
    ).json()

    # 3. Obtener empresa activa y crear 2 presupuestos
    companies = client.get("/api/v1/treasury/companies", headers=headers).json()
    emp_id = companies[0]["id"]
    for idx in range(2):
        b_res = client.post(
            "/api/v1/treasury/budgets",
            headers=headers,
            json={
                "empresa_id": emp_id,
                "nombre": f"Presupuesto {idx + 1}",
                "periodo": "2026-Q4",
                "monto_asignado": "1000.00",
            },
        )
        assert b_res.status_code == 201, b_res.text

    # 4. Orden de compra pendiente (1) + Orden de venta auto-facturada (CxC = 450.00)
    po = client.post(
        "/api/v1/treasury/orders",
        headers=headers,
        json={
            "modo": "compra",
            "contraparte_nombre": "Proveedor Perf",
            "contraparte_rif": "J-11111111-1",
            "facturar_inmediato": False,
            "items": [{"producto_id": p1["id"], "cantidad": "3", "aplica_iva": False}],
        },
    )
    assert po.status_code == 201, po.text

    so = client.post(
        "/api/v1/treasury/orders",
        headers=headers,
        json={
            "modo": "venta",
            "contraparte_nombre": "Cliente Perf",
            "contraparte_rif": "J-22222222-2",
            "items": [{"producto_id": p2["id"], "cantidad": "5", "aplica_iva": False}],
        },
    )
    assert so.status_code == 201, so.text

    # 5. Validar KPIs agregados en SQL (llamando dos veces para cubrir cache read-path sin commit)
    s1 = client.get("/api/v1/treasury/summary", headers=headers).json()
    s2 = client.get("/api/v1/treasury/summary", headers=headers).json()
    assert s1 == s2
    assert Decimal(s1["cxc_pendiente"]) == Decimal("450.00")
    assert s1["cxc_facturas_abiertas"] == 1
    assert Decimal(s1["cxp_pendiente"]) == Decimal("0.00")
    assert s1["cxp_facturas_abiertas"] == 0
    # Inventario: 2*100 + 10*50 = 700.00 (nota de venta aún sin autorizar)
    assert Decimal(s1["inventario_valor"]) == Decimal("700.00")
    assert s1["inventario_productos"] == 2
    assert s1["inventario_stock_bajo"] == 1
    assert Decimal(s1["saldo_bancos_caja"]) == Decimal("5000.00")
    assert s1["ordenes_compra_pendientes"] == 1
    assert s1["ordenes_venta_pendientes"] == 0
    assert Decimal(s1["presupuesto_asignado"]) == Decimal("2000.00")
    assert Decimal(s1["presupuesto_disponible"]) == Decimal("2000.00")
    assert s1["bancos_activos"] >= 3  # 2 por defecto + Banco Perf
    assert bank["id"] is not None

    # 6. Verificar paginación en budgets y delivery-notes
    buds_page = client.get("/api/v1/treasury/budgets?limit=1&offset=0", headers=headers).json()
    assert len(buds_page) == 1
    dn_page = client.get("/api/v1/treasury/delivery-notes?limit=1&offset=0", headers=headers).json()
    assert len(dn_page) == 1


def test_gzip_middleware_compresses_large_api_responses(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    headers = {**auth_headers, "Accept-Encoding": "gzip"}
    resp = client.get("/api/v1/rbac/catalog", headers=headers)
    assert resp.status_code == 200
    assert len(resp.content) >= 1000
    assert resp.headers.get("content-encoding") == "gzip"


def test_tenant_active_cache_invalidates_immediately_on_suspension(
    client: TestClient,
    db: Session,
    tenant_and_admin: tuple[Tenant, object],
    auth_headers: dict[str, str],
) -> None:
    tenant, _ = tenant_and_admin
    # Primera consulta calienta la caché de tenant activo
    ok = client.get("/api/v1/auth/me", headers=auth_headers)
    assert ok.status_code == 200

    # Suspender tenant debe invalidar la caché de inmediato (SEC-02)
    db_tenant = db.get(Tenant, tenant.id)
    assert db_tenant is not None
    update_tenant(db, db_tenant, name=None, active=False)

    rejected = client.get("/api/v1/auth/me", headers=auth_headers)
    assert rejected.status_code == 401


def test_notifications_scalar_queries_and_mark_read_cache_invalidation(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    # Crear producto con stock agotado para generar alerta viva
    prod = client.post(
        "/api/v1/treasury/products",
        headers=auth_headers,
        json={
            "sku": "PERF-NOTIF-0",
            "nombre": "Tóner Agotado",
            "unidad": "unidad",
            "stock_actual": "0",
            "stock_minimo": "3",
            "costo_unitario": "20.00",
            "precio_venta": "35.00",
            "aplica_iva": False,
        },
    )
    assert prod.status_code == 201, prod.text

    res1 = client.get("/api/v1/notifications?limit=20", headers=auth_headers)
    assert res1.status_code == 200, res1.text
    data1 = res1.json()
    stock_items = [it for it in data1["items"] if it["categoria"] == "inventario_bajo"]
    assert len(stock_items) >= 1
    target_key = stock_items[0]["key"]
    assert stock_items[0]["leida"] is False

    # Marcar como leída debe reflejarse inmediatamente sin esperar TTL
    mark = client.post(
        "/api/v1/notifications/read",
        headers=auth_headers,
        json={"keys": [target_key], "mark_all": False},
    )
    assert mark.status_code == 200, mark.text

    res2 = client.get("/api/v1/notifications?limit=20", headers=auth_headers)
    assert res2.status_code == 200
    after = next(it for it in res2.json()["items"] if it["key"] == target_key)
    assert after["leida"] is True
