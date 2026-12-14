"""Tests de notas de entrega: rebaja automática de stock, confirmación y devolución."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient


def test_delivery_note_auto_deducts_stock_confirm_no_stock_and_return_refunds(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    headers = auth_headers

    # 1. Crear producto con stock inicial 100
    prod_res = client.post(
        "/api/v1/treasury/products",
        headers=headers,
        json={
            "sku": "PRD-NE-001",
            "nombre": "Laptop Corporativa",
            "categoria": "Tecnología",
            "unidad": "unidad",
            "stock_actual": "100",
            "stock_minimo": "5",
            "costo_unitario": "400.00",
            "precio_venta": "600.00",
            "condicion_fiscal": "gravable",
            "porcentaje_retencion": "0",
            "aplica_iva": True,
        },
    )
    assert prod_res.status_code == 201, prod_res.text
    prod = prod_res.json()
    prod_id = prod["id"]

    # 2. Crear banco con saldo inicial 10000
    bank_res = client.post(
        "/api/v1/treasury/banks",
        headers=headers,
        json={
            "banco_nombre": "Banco Principal",
            "numero_cuenta": "0102-0001-00000001",
            "tipo_cuenta": "corriente",
            "titular": "Empresa Test",
            "moneda": "VES",
            "saldo_inicial": "10000.00",
        },
    )
    assert bank_res.status_code == 201, bank_res.text
    bank = bank_res.json()
    bank_ledger_id = bank["cuenta_contable_id"]

    # 3. Emitir nota de entrega (sin enviar afecta_inventario: debe ser automático = True)
    dn_res = client.post(
        "/api/v1/treasury/delivery-notes",
        headers=headers,
        json={
            "modo": "venta",
            "contraparte_nombre": "Empresas Polar",
            "contraparte_rif": "J-36363363-8",
            "direccion_entrega": "Boleíta Norte",
            "fecha_emision": date.today().isoformat(),
            "estado": "pendiente",
            "items": [
                {
                    "producto_id": prod_id,
                    "cantidad": "60",
                    "observacion": "Lote 232323",
                }
            ],
        },
    )
    assert dn_res.status_code == 201, dn_res.text
    dn = dn_res.json()
    assert dn["afecta_inventario"] is True
    assert dn["estado"] == "pendiente"

    # Stock debe haber bajado inmediatamente de 100 -> 40
    prods = client.get("/api/v1/treasury/products", headers=headers).json()
    p_after_emit = next(p for p in prods if p["id"] == prod_id)
    assert Decimal(p_after_emit["stock_actual"]) == Decimal("40.000")

    # 4. Confirmar entrega -> NO debe modificar el stock nuevamente
    confirm_res = client.patch(
        f"/api/v1/treasury/delivery-notes/{dn['id']}",
        headers=headers,
        json={
            "estado": "entregada",
            "recibido_por": "María Gómez",
            "fecha_entrega": date.today().isoformat(),
        },
    )
    assert confirm_res.status_code == 200, confirm_res.text
    assert confirm_res.json()["estado"] == "entregada"

    prods = client.get("/api/v1/treasury/products", headers=headers).json()
    p_after_confirm = next(p for p in prods if p["id"] == prod_id)
    assert Decimal(p_after_confirm["stock_actual"]) == Decimal("40.000")

    # 5. Marcar Devolución -> devuelve los 60 productos al inventario y reembolsa dinero del banco
    return_res = client.patch(
        f"/api/v1/treasury/delivery-notes/{dn['id']}",
        headers=headers,
        json={
            "estado": "devuelta",
            "monto_devolucion": "3600.00",
            "cuenta_banco_id": bank_ledger_id,
            "motivo_devolucion": "Cliente devolvió la mercancía",
        },
    )
    assert return_res.status_code == 200, return_res.text
    returned_dn = return_res.json()
    assert returned_dn["estado"] == "devuelta"
    assert "Cliente devolvió la mercancía" in (returned_dn["observaciones"] or "")

    # Stock debe haber regresado a 100
    prods = client.get("/api/v1/treasury/products", headers=headers).json()
    p_after_return = next(p for p in prods if p["id"] == prod_id)
    assert Decimal(p_after_return["stock_actual"]) == Decimal("100.000")

    # Banco debe haber rebajado 3600.00 (10000 - 3600 = 6400)
    banks = client.get("/api/v1/treasury/banks", headers=headers).json()
    b_after_return = next(b for b in banks if b["id"] == bank["id"])
    assert Decimal(b_after_return["saldo_actual"]) == Decimal("6400.00")

    # Movimiento bancario de retiro debe existir
    bank_movs = client.get("/api/v1/treasury/bank-movements", headers=headers).json()
    assert any(
        m["tipo"] == "retiro"
        and m["referencia"] == dn["numero_nota"]
        and Decimal(m["monto"]) == Decimal("3600.00")
        for m in bank_movs
    )

    # Movimiento de kardex devolucion_entrada debe existir
    inv_movs = client.get("/api/v1/treasury/inventory/movements", headers=headers).json()
    assert any(
        m["tipo"] == "devolucion_entrada"
        and m["referencia_codigo"] == dn["numero_nota"]
        and Decimal(m["cantidad"]) == Decimal("60.000")
        for m in inv_movs
    )

    # No se puede cambiar estado de una nota ya devuelta
    retry_res = client.patch(
        f"/api/v1/treasury/delivery-notes/{dn['id']}",
        headers=headers,
        json={"estado": "entregada"},
    )
    assert retry_res.status_code == 400


def test_delivery_note_return_with_paid_invoice_refunds_automatically(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    headers = auth_headers

    # Producto con stock 50
    prod = client.post(
        "/api/v1/treasury/products",
        headers=headers,
        json={
            "sku": "PRD-NE-INV",
            "nombre": "Impresora Fiscal",
            "unidad": "unidad",
            "stock_actual": "50",
            "costo_unitario": "100.00",
            "precio_venta": "200.00",
            "aplica_iva": False,
        },
    ).json()

    bank = client.post(
        "/api/v1/treasury/banks",
        headers=headers,
        json={
            "banco_nombre": "Banco Ventas",
            "numero_cuenta": "0105-0001-00000002",
            "tipo_cuenta": "corriente",
            "titular": "Empresa Test",
            "moneda": "VES",
            "saldo_inicial": "1000.00",
        },
    ).json()

    # Crear orden de venta: factura y nota de entrega automáticas (sin rebajar stock aún)
    ord_res = client.post(
        "/api/v1/treasury/orders",
        headers=headers,
        json={
            "modo": "venta",
            "contraparte_nombre": "Cliente Uno C.A.",
            "contraparte_rif": "J-11111111-1",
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
    assert order["nota_entrega_id"] is not None
    assert order["nota_entrega_autorizada"] is False

    # Stock sigue en 50 hasta que se autorice la nota de entrega
    prods_before_auth = client.get("/api/v1/treasury/products", headers=headers).json()
    p_before = next(p for p in prods_before_auth if p["id"] == prod["id"])
    assert Decimal(p_before["stock_actual"]) == Decimal("50.000")

    invoices = client.get("/api/v1/treasury/invoices", headers=headers).json()
    inv = next(i for i in invoices if i["orden_id"] == order["id"])
    assert Decimal(inv["total"]) == Decimal("1000.00")

    # Autorizar la nota de entrega generada automáticamente -> rebaja stock 50 -> 45
    auth_dn_res = client.post(
        f"/api/v1/treasury/delivery-notes/{order['nota_entrega_id']}/authorize",
        headers=headers,
        json={},
    )
    assert auth_dn_res.status_code == 200, auth_dn_res.text
    dn = auth_dn_res.json()
    assert dn["autorizada"] is True
    assert dn["afecta_inventario"] is True

    prods_after_auth = client.get("/api/v1/treasury/products", headers=headers).json()
    p_after_auth = next(p for p in prods_after_auth if p["id"] == prod["id"])
    assert Decimal(p_after_auth["stock_actual"]) == Decimal("45.000")

    # Cobrar factura (banco sube 1000 -> 2000)
    pay_res = client.post(
        "/api/v1/treasury/payments",
        headers=headers,
        json={
            "factura_id": inv["id"],
            "cuenta_banco_id": bank["cuenta_contable_id"],
            "monto": "1000.00",
            "metodo": "pago_movil",
            "referencia": "PM-999",
        },
    )
    assert pay_res.status_code == 201, pay_res.text

    banks = client.get("/api/v1/treasury/banks", headers=headers).json()
    assert Decimal(next(b for b in banks if b["id"] == bank["id"])["saldo_actual"]) == Decimal(
        "2000.00"
    )

    # Marcar devolución SIN pasar monto_devolucion -> reembolsa automáticamente los Bs 1000 cobrados
    ret_res = client.patch(
        f"/api/v1/treasury/delivery-notes/{dn['id']}",
        headers=headers,
        json={"estado": "devuelta", "motivo_devolucion": "Anulación total"},
    )
    assert ret_res.status_code == 200, ret_res.text
    assert ret_res.json()["estado"] == "devuelta"

    # Banco regresa a 1000.00 (devolvió los 1000 cobrados)
    banks = client.get("/api/v1/treasury/banks", headers=headers).json()
    assert Decimal(next(b for b in banks if b["id"] == bank["id"])["saldo_actual"]) == Decimal(
        "1000.00"
    )

    # Factura queda anulada con saldo pendiente 0.00
    invs_after = client.get("/api/v1/treasury/invoices", headers=headers).json()
    inv_after = next(i for i in invs_after if i["id"] == inv["id"])
    assert inv_after["estado_pago"] == "anulada"
    assert Decimal(inv_after["saldo_pendiente"]) == Decimal("0.00")

    # Stock regresa +5 (45 -> 50)
    prods = client.get("/api/v1/treasury/products", headers=headers).json()
    p_after = next(p for p in prods if p["id"] == prod["id"])
    assert Decimal(p_after["stock_actual"]) == Decimal("50.000")
