"""Tests de orden de venta: factura/nota automáticas, autorización RBAC, stock y crédito CxC."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from app.domain.permissions import is_known
from app.modules.treasury.models import build_credit_schedule


def _login_user(
    client: TestClient, tenant_slug: str, email: str, password: str
) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": tenant_slug, "email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    if data.get("must_change_password"):
        ch = client.post(
            "/api/v1/auth/change-password",
            headers=headers,
            json={"current_password": password, "new_password": "Fl0wly!Secure#7741"},
        )
        assert ch.status_code == 200, ch.text
        res2 = client.post(
            "/api/v1/auth/login",
            json={"tenant_slug": tenant_slug, "email": email, "password": "Fl0wly!Secure#7741"},
        )
        assert res2.status_code == 200, res2.text
        headers = {"Authorization": f"Bearer {res2.json()['access_token']}"}
    return headers


def _create_user_with_role(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    role_name: str,
    pagos_perms: dict[str, bool],
    email: str,
    full_name: str,
) -> dict[str, str]:
    me = client.get("/api/v1/auth/me", headers=admin_headers)
    assert me.status_code == 200, me.text
    tenant_slug = me.json()["tenant_slug"]

    role_res = client.post(
        "/api/v1/rbac/roles",
        headers=admin_headers,
        json={"name": role_name, "description": f"Rol de prueba {role_name}"},
    )
    assert role_res.status_code == 201, role_res.text
    role_id = role_res.json()["id"]

    perm_res = client.put(
        f"/api/v1/rbac/roles/{role_id}/permissions",
        headers=admin_headers,
        json={
            "modulos": {"pagos": pagos_perms},
            "restricciones": {},
            "scoped": {},
        },
    )
    assert perm_res.status_code == 200, perm_res.text

    user_res = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": email,
            "full_name": full_name,
            "password": "Fl0wly!Init#8391",
            "role_ids": [role_id],
        },
    )
    assert user_res.status_code == 201, user_res.text
    return _login_user(client, tenant_slug, email, "Fl0wly!Init#8391")


def test_permission_catalog_includes_autorizar_entrega() -> None:
    assert is_known("pagos", "autorizar_entrega") is True


def test_credit_schedule_formats_percentage_without_scientific_notation_and_reconciles_cents() -> (
    None
):
    sched = build_credit_schedule(
        total=Decimal("1000.00"),
        saldo_pendiente=Decimal("1000.00"),
        estado_pago="pendiente",
        condicion_pago="credito",
        porcentaje_pago_inicial=Decimal("30.00"),
        monto_pago_inicial=Decimal("300.00"),
        cantidad_cuotas=3,
        fecha_emision=date(2026, 12, 14),
        fecha_vencimiento=None,
    )
    assert sched[0]["etiqueta"] == "Pago inicial (30%)"
    assert sum(Decimal(str(t["monto"])) for t in sched) == Decimal("1000.00")

    small_high_n = build_credit_schedule(
        total=Decimal("10.00"),
        saldo_pendiente=Decimal("0.00"),
        estado_pago="pagada",
        condicion_pago="credito",
        porcentaje_pago_inicial=Decimal("0.00"),
        monto_pago_inicial=Decimal("0.00"),
        cantidad_cuotas=60,
        fecha_emision=date(2026, 12, 14),
        fecha_vencimiento=None,
    )
    assert len(small_high_n) == 60
    assert sum(Decimal(str(t["monto"])) for t in small_high_n) == Decimal("10.00")
    assert all(t["estado"] == "pagada" for t in small_high_n)


def test_sales_order_auto_invoice_delivery_note_rbac_stock_and_credit_cxc(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    # 1. Crear producto con stock 50 y cuenta bancaria
    prod = client.post(
        "/api/v1/treasury/products",
        headers=auth_headers,
        json={
            "sku": "SKU-VENTA-CRED",
            "nombre": "Servidor Torre Pro",
            "unidad": "unidad",
            "stock_actual": "50",
            "costo_unitario": "120.00",
            "precio_venta": "200.00",
            "aplica_iva": False,
        },
    ).json()

    bank = client.post(
        "/api/v1/treasury/banks",
        headers=auth_headers,
        json={
            "banco_nombre": "Banco Cobros",
            "numero_cuenta": "0134-0001-00000010",
            "tipo_cuenta": "corriente",
            "titular": "Empresa Demo",
            "moneda": "VES",
            "saldo_inicial": "0.00",
        },
    ).json()

    # 2. Roles/usuarios: operador SIN autorizar_entrega y supervisor CON autorizar_entrega
    operator_headers = _create_user_with_role(
        client,
        auth_headers,
        role_name="Operador Tienda Ventas",
        pagos_perms={"leer": True, "crear": True, "editar": True},
        email="operador.tienda@demo.bitconsulting.com",
        full_name="Operador Tienda",
    )
    supervisor_headers = _create_user_with_role(
        client,
        auth_headers,
        role_name="Supervisor Despacho",
        pagos_perms={"leer": True, "editar": True, "autorizar_entrega": True},
        email="supervisor.despacho@demo.bitconsulting.com",
        full_name="Supervisor Despacho",
    )

    # 3. Validar error cuando venta a crédito no define cuotas
    bad_credit = client.post(
        "/api/v1/treasury/orders",
        headers=operator_headers,
        json={
            "modo": "venta",
            "contraparte_nombre": "Cliente Crédito C.A.",
            "contraparte_rif": "J-22222222-2",
            "condicion_pago": "credito",
            "cantidad_cuotas": 0,
            "porcentaje_pago_inicial": "30",
            "items": [
                {
                    "producto_id": prod["id"],
                    "cantidad": "5",
                    "precio_unitario": "200.00",
                    "aplica_iva": False,
                }
            ],
        },
    )
    assert bad_credit.status_code == 400

    # 4. Orden de venta a crédito (total 1000, inicial 30% = 300, 3 cuotas de 233.33/233.33/233.34)
    ord_res = client.post(
        "/api/v1/treasury/orders",
        headers=operator_headers,
        json={
            "modo": "venta",
            "contraparte_nombre": "Cliente Crédito C.A.",
            "contraparte_rif": "J-22222222-2",
            "condicion_pago": "credito",
            "cantidad_cuotas": 3,
            "porcentaje_pago_inicial": "30",
            "direccion_entrega": "Av. Principal Las Mercedes",
            "facturar_inmediato": False,  # debe facturar automáticamente igual en modo venta
            "items": [
                {
                    "producto_id": prod["id"],
                    "cantidad": "5",
                    "precio_unitario": "200.00",
                    "aplica_iva": False,
                }
            ],
        },
    )
    assert ord_res.status_code == 201, ord_res.text
    order = ord_res.json()
    assert order["estado"] == "facturada"
    assert order["condicion_pago"] == "credito"
    assert order["cantidad_cuotas"] == 3
    assert Decimal(order["porcentaje_pago_inicial"]) == Decimal("30.00")
    assert Decimal(order["monto_pago_inicial"]) == Decimal("300.00")
    assert order["factura_id"] is not None
    assert order["nota_entrega_id"] is not None
    assert order["nota_entrega_autorizada"] is False

    # 5. Stock NO debe haber bajado todavía (sigue en 50.000)
    prods = client.get("/api/v1/treasury/products", headers=auth_headers).json()
    assert Decimal(next(p for p in prods if p["id"] == prod["id"])["stock_actual"]) == Decimal(
        "50.000"
    )

    # 6. Verificar nota de entrega generada automáticamente
    notes = client.get("/api/v1/treasury/delivery-notes?modo=venta", headers=auth_headers).json()
    note = next(n for n in notes if n["id"] == order["nota_entrega_id"])
    assert note["orden_id"] == order["id"]
    assert note["factura_id"] == order["factura_id"]
    assert note["orden_codigo"] == order["codigo"]
    assert note["numero_factura"] == order["numero_factura"]
    assert note["requiere_autorizacion"] is True
    assert note["autorizada"] is False
    assert note["afecta_inventario"] is False
    assert note["estado"] == "pendiente"

    # 7. No se puede confirmar entrega sin autorización previa
    premature_confirm = client.patch(
        f"/api/v1/treasury/delivery-notes/{note['id']}",
        headers=operator_headers,
        json={"estado": "entregada", "recibido_por": "Juan"},
    )
    assert premature_confirm.status_code == 400

    # 8. Operador SIN permiso autorizar_entrega recibe 403 y stock sigue en 50
    forbidden_auth = client.post(
        f"/api/v1/treasury/delivery-notes/{note['id']}/authorize",
        headers=operator_headers,
        json={},
    )
    assert forbidden_auth.status_code == 403
    prods = client.get("/api/v1/treasury/products", headers=auth_headers).json()
    assert Decimal(next(p for p in prods if p["id"] == prod["id"])["stock_actual"]) == Decimal(
        "50.000"
    )

    # 9. Supervisor CON autorizar_entrega autoriza -> rebaja stock 50 -> 45 y registra costo_venta
    auth_res = client.post(
        f"/api/v1/treasury/delivery-notes/{note['id']}/authorize",
        headers=supervisor_headers,
        json={"transportista": "Fletes Express", "observaciones": "Verificado en almacén"},
    )
    assert auth_res.status_code == 200, auth_res.text
    auth_note = auth_res.json()
    assert auth_note["autorizada"] is True
    assert auth_note["afecta_inventario"] is True
    assert auth_note["estado"] == "en_transito"
    assert auth_note["autorizado_por_nombre"] == "Supervisor Despacho"
    assert auth_note["autorizado_at"] is not None

    prods = client.get("/api/v1/treasury/products", headers=auth_headers).json()
    assert Decimal(next(p for p in prods if p["id"] == prod["id"])["stock_actual"]) == Decimal(
        "45.000"
    )

    inv_movs = client.get("/api/v1/treasury/inventory/movements", headers=auth_headers).json()
    assert any(
        m["tipo"] == "salida_venta"
        and m["referencia_tipo"] == "nota_entrega"
        and m["referencia_codigo"] == note["numero_nota"]
        and Decimal(m["cantidad"]) == Decimal("5.000")
        for m in inv_movs
    )

    journal = client.get("/api/v1/treasury/journal", headers=auth_headers).json()
    assert any(
        j["proceso"] == "costo_venta" and j["referencia_codigo"] == note["numero_nota"]
        for j in journal
    )

    # Re-autorizar debe fallar (400) y no rebajar stock dos veces
    reauth_res = client.post(
        f"/api/v1/treasury/delivery-notes/{note['id']}/authorize",
        headers=supervisor_headers,
        json={},
    )
    assert reauth_res.status_code == 400
    prods = client.get("/api/v1/treasury/products", headers=auth_headers).json()
    assert Decimal(next(p for p in prods if p["id"] == prod["id"])["stock_actual"]) == Decimal(
        "45.000"
    )

    # 10. CxC al cliente: verificar cronograma (Inicial 300 + 3 cuotas) y gestionar cobros
    invoices = client.get("/api/v1/treasury/invoices?modo=venta", headers=auth_headers).json()
    inv = next(i for i in invoices if i["id"] == order["factura_id"])
    assert inv["orden_codigo"] == order["codigo"]
    assert inv["condicion_pago"] == "credito"
    assert len(inv["plan_cuotas"]) == 4  # 0 (inicial) + 1, 2, 3
    assert inv["plan_cuotas"][0]["numero"] == 0
    assert inv["plan_cuotas"][0]["etiqueta"] == "Pago inicial (30%)"
    assert Decimal(inv["plan_cuotas"][0]["monto"]) == Decimal("300.00")
    assert Decimal(inv["plan_cuotas"][1]["monto"]) == Decimal("233.33")
    assert Decimal(inv["plan_cuotas"][2]["monto"]) == Decimal("233.33")
    assert Decimal(inv["plan_cuotas"][3]["monto"]) == Decimal("233.34")

    # Cobrar pago inicial (300.00)
    pay0 = client.post(
        "/api/v1/treasury/payments",
        headers=operator_headers,
        json={
            "factura_id": inv["id"],
            "cuenta_banco_id": bank["cuenta_contable_id"],
            "monto": "300.00",
            "metodo": "transferencia",
            "referencia": "INIT-001",
            "cuota_numero": 0,
        },
    )
    assert pay0.status_code == 201, pay0.text
    p0 = pay0.json()
    assert p0["cuota_numero"] == 0
    assert p0["etiqueta_cuota"] == "Pago inicial"
    assert p0["orden_codigo"] == order["codigo"]

    invoices_after_init = client.get(
        "/api/v1/treasury/invoices?modo=venta", headers=auth_headers
    ).json()
    inv_after_init = next(i for i in invoices_after_init if i["id"] == inv["id"])
    assert inv_after_init["estado_pago"] == "parcial"
    assert Decimal(inv_after_init["saldo_pendiente"]) == Decimal("700.00")
    assert inv_after_init["plan_cuotas"][0]["estado"] == "pagada"
    assert inv_after_init["plan_cuotas"][1]["estado"] == "pendiente"

    # Cobrar cuota 1 sin pasar cuota_numero (debe inferir cuota 1 automáticamente)
    pay1 = client.post(
        "/api/v1/treasury/payments",
        headers=operator_headers,
        json={
            "factura_id": inv["id"],
            "cuenta_banco_id": bank["cuenta_contable_id"],
            "monto": "233.33",
            "metodo": "pago_movil",
            "referencia": "CUOTA-01",
        },
    )
    assert pay1.status_code == 201, pay1.text
    assert pay1.json()["cuota_numero"] == 1
    assert pay1.json()["etiqueta_cuota"] == "Cuota 1 de 3"

    # Liquidar el saldo restante (466.67)
    pay_rest = client.post(
        "/api/v1/treasury/payments",
        headers=operator_headers,
        json={
            "factura_id": inv["id"],
            "cuenta_banco_id": bank["cuenta_contable_id"],
            "monto": "466.67",
            "metodo": "transferencia",
            "referencia": "LIQ-FINAL",
        },
    )
    assert pay_rest.status_code == 201, pay_rest.text

    invoices_paid = client.get("/api/v1/treasury/invoices?modo=venta", headers=auth_headers).json()
    inv_paid = next(i for i in invoices_paid if i["id"] == inv["id"])
    assert inv_paid["estado_pago"] == "pagada"
    assert Decimal(inv_paid["saldo_pendiente"]) == Decimal("0.00")
    assert all(tramo["estado"] == "pagada" for tramo in inv_paid["plan_cuotas"])


def test_return_before_authorization_does_not_add_phantom_stock_and_purchase_order_unchanged(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    prod = client.post(
        "/api/v1/treasury/products",
        headers=auth_headers,
        json={
            "sku": "SKU-NO-PHANTOM",
            "nombre": "Monitor 27",
            "unidad": "unidad",
            "stock_actual": "20",
            "costo_unitario": "100.00",
            "precio_venta": "150.00",
            "aplica_iva": False,
        },
    ).json()

    # Venta al contado: stock sigue en 20 antes de autorizar
    sale = client.post(
        "/api/v1/treasury/orders",
        headers=auth_headers,
        json={
            "modo": "venta",
            "contraparte_nombre": "Cliente Contado",
            "contraparte_rif": "V-12345678",
            "condicion_pago": "contado",
            "items": [{"producto_id": prod["id"], "cantidad": "4", "aplica_iva": False}],
        },
    ).json()
    assert sale["condicion_pago"] == "contado"
    assert sale["cantidad_cuotas"] == 0
    assert sale["nota_entrega_autorizada"] is False

    # Marcar devolución ANTES de autorizar -> NO debe sumar +4 fantasma al stock (sigue en 20.000)
    ret = client.patch(
        f"/api/v1/treasury/delivery-notes/{sale['nota_entrega_id']}",
        headers=auth_headers,
        json={"estado": "devuelta", "motivo_devolucion": "Cliente canceló antes de despacho"},
    )
    assert ret.status_code == 200, ret.text
    prods = client.get("/api/v1/treasury/products", headers=auth_headers).json()
    assert Decimal(next(p for p in prods if p["id"] == prod["id"])["stock_actual"]) == Decimal(
        "20.000"
    )

    # Orden de compra sin facturar_inmediato sigue quedando pendiente (regresión compra)
    purchase = client.post(
        "/api/v1/treasury/orders",
        headers=auth_headers,
        json={
            "modo": "compra",
            "contraparte_nombre": "Proveedor Global",
            "contraparte_rif": "J-99999999-9",
            "facturar_inmediato": False,
            "items": [{"producto_id": prod["id"], "cantidad": "10", "aplica_iva": False}],
        },
    )
    assert purchase.status_code == 201, purchase.text
    po = purchase.json()
    assert po["estado"] == "pendiente"
    assert po["factura_id"] is None
    assert po["nota_entrega_id"] is None
