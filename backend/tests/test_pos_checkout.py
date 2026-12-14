"""Tests de integración del módulo POS / Caja para sucursales y tiendas."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient


def _create_customer_case(client: TestClient, headers: dict[str, str]) -> str:
    def_res = client.post(
        "/api/v1/case-definitions",
        headers=headers,
        json={
            "nombre": "Cliente POS",
            "descripcion": "Clientes de tienda",
            "campos": [
                {"key": "rif", "label": "RIF / Cédula", "type": "text", "required": False},
                {"key": "direccion", "label": "Dirección", "type": "text", "required": False},
            ],
        },
    )
    assert def_res.status_code in (200, 201), def_res.text
    def_id = def_res.json()["id"]
    case_res = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "definicion_id": def_id,
            "codigo": "CLI-001",
            "nombre": "Distribuidora Alfa C.A.",
            "datos": {"rif": "J-40123456-7", "direccion": "Av. Francisco de Miranda, Caracas"},
        },
    )
    assert case_res.status_code == 201, case_res.text
    return case_res.json()["id"]


def test_pos_checkout_contado_enforces_warehouse_and_deducts_stock(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    headers = auth_headers

    # 1. Crear dos almacenes y vincular sucursal al Almacén A
    wh_a = client.post(
        "/api/v1/treasury/warehouses",
        headers=headers,
        json={"codigo": "ALM-CH", "nombre": "Almacén Chacao", "ubicacion": "Chacao"},
    ).json()
    wh_b = client.post(
        "/api/v1/treasury/warehouses",
        headers=headers,
        json={"codigo": "ALM-VAL", "nombre": "Almacén Valencia", "ubicacion": "Valencia"},
    ).json()

    branch_res = client.post(
        "/api/v1/treasury/branches",
        headers=headers,
        json={
            "codigo": "TDA-01",
            "nombre": "Tienda Chacao",
            "tipo": "tienda",
            "ubicacion": "C.C. Sambil Chacao",
            "almacen_id": wh_a["id"],
        },
    )
    assert branch_res.status_code == 201, branch_res.text
    branch = branch_res.json()
    assert branch["almacen_id"] == wh_a["id"]
    assert branch["almacen_nombre"] == "Almacén Chacao"

    # 2. Productos: uno en Almacén A y otro en Almacén B
    prod_a = client.post(
        "/api/v1/treasury/products",
        headers=headers,
        json={
            "sku": "POS-001",
            "nombre": "Teclado Mecánico",
            "almacen_id": wh_a["id"],
            "stock_actual": "20",
            "costo_unitario": "50.00",
            "precio_venta": "100.00",
            "aplica_iva": False,
        },
    ).json()
    prod_b = client.post(
        "/api/v1/treasury/products",
        headers=headers,
        json={
            "sku": "POS-002",
            "nombre": "Monitor 27",
            "almacen_id": wh_b["id"],
            "stock_actual": "10",
            "costo_unitario": "120.00",
            "precio_venta": "250.00",
            "aplica_iva": False,
        },
    ).json()

    bank = client.post(
        "/api/v1/treasury/banks",
        headers=headers,
        json={
            "banco_nombre": "Caja Tienda Chacao",
            "numero_cuenta": "CAJA-01",
            "tipo_cuenta": "caja",
            "titular": "Empresa Test",
            "moneda": "VES",
            "saldo_inicial": "1000.00",
        },
    ).json()

    caso_id = _create_customer_case(client, headers)

    # 3. Intentar vender producto de otro almacén desde Tienda Chacao -> 400
    bad_res = client.post(
        "/api/v1/treasury/pos/checkout",
        headers=headers,
        json={
            "sucursal_id": branch["id"],
            "caso_id": caso_id,
            "items": [{"producto_id": prod_b["id"], "cantidad": "1"}],
            "condicion_pago": "contado",
            "metodo_pago": "efectivo",
            "cuenta_banco_id": bank["cuenta_contable_id"],
        },
    )
    assert bad_res.status_code == 400
    assert "no pertenece al almacén" in bad_res.json()["detail"]

    # 4. Venta al contado válida (3 x 100 = 300)
    ok_res = client.post(
        "/api/v1/treasury/pos/checkout",
        headers=headers,
        json={
            "sucursal_id": branch["id"],
            "caso_id": caso_id,
            "items": [{"producto_id": prod_a["id"], "cantidad": "3"}],
            "condicion_pago": "contado",
            "metodo_pago": "efectivo",
            "cuenta_banco_id": bank["cuenta_contable_id"],
            "referencia": "CAJA-1001",
        },
    )
    assert ok_res.status_code == 201, ok_res.text
    data = ok_res.json()
    assert data["stock_rebajado"] is True
    assert data["sucursal_nombre"] == "Tienda Chacao"
    assert data["almacen_nombre"] == "Almacén Chacao"
    assert data["invoice"]["estado_pago"] == "pagada"
    assert Decimal(data["invoice"]["saldo_pendiente"]) == Decimal("0.00")
    assert Decimal(data["invoice"]["total"]) == Decimal("300.00")
    assert data["payment"] is not None
    assert data["payment"]["metodo"] == "efectivo"
    assert Decimal(data["payment"]["monto"]) == Decimal("300.00")

    # Stock rebajado inmediatamente: 20 -> 17
    prods = client.get("/api/v1/treasury/products", headers=headers).json()
    p_after = next(p for p in prods if p["id"] == prod_a["id"])
    assert Decimal(p_after["stock_actual"]) == Decimal("17.000")

    # Banco incrementado: 1000 -> 1300
    banks = client.get("/api/v1/treasury/banks", headers=headers).json()
    b_after = next(b for b in banks if b["id"] == bank["id"])
    assert Decimal(b_after["saldo_actual"]) == Decimal("1300.00")


def test_pos_checkout_cashea_and_credito_enter_cxc_for_installment_collection(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    headers = auth_headers

    prod = client.post(
        "/api/v1/treasury/products",
        headers=headers,
        json={
            "sku": "POS-CASH-01",
            "nombre": "Teléfono Smartphone",
            "stock_actual": "15",
            "costo_unitario": "300.00",
            "precio_venta": "500.00",
            "aplica_iva": False,
        },
    ).json()

    bank = client.post(
        "/api/v1/treasury/banks",
        headers=headers,
        json={
            "banco_nombre": "Banesco POS",
            "numero_cuenta": "0134-0099",
            "tipo_cuenta": "corriente",
            "titular": "Empresa Test",
            "moneda": "VES",
            "saldo_inicial": "0.00",
        },
    ).json()

    # 1. Venta Cashea: 2 x 500 = 1000 | Inicial 40% (400 cobrada en caja) + 3 cuotas de 200 en CxC
    cashea_res = client.post(
        "/api/v1/treasury/pos/checkout",
        headers=headers,
        json={
            "contraparte_nombre": "María Pérez",
            "contraparte_rif": "V-19123456",
            "items": [{"producto_id": prod["id"], "cantidad": "2"}],
            "condicion_pago": "cashea",
            "porcentaje_pago_inicial": "40",
            "cantidad_cuotas": 3,
            "cobrar_inicial_ahora": True,
            "metodo_pago": "cashea",
            "cuenta_banco_id": bank["cuenta_contable_id"],
            "referencia": "CSH-7788",
        },
    )
    assert cashea_res.status_code == 201, cashea_res.text
    cashea = cashea_res.json()
    inv = cashea["invoice"]
    assert inv["condicion_pago"] == "cashea"
    assert inv["estado_pago"] == "parcial"
    assert Decimal(inv["total"]) == Decimal("1000.00")
    assert Decimal(inv["saldo_pendiente"]) == Decimal("600.00")
    assert cashea["payment"]["metodo"] == "cashea"
    assert Decimal(cashea["payment"]["monto"]) == Decimal("400.00")

    # Plan de cuotas FIFO: inicial pagada + 3 cuotas pendientes de 200
    tranches = inv["plan_cuotas"]
    assert len(tranches) == 4
    assert tranches[0]["estado"] == "pagada"
    assert all(t["estado"] == "pendiente" for t in tranches[1:])

    # Stock rebajado directamente: 15 -> 13
    prods = client.get("/api/v1/treasury/products", headers=headers).json()
    assert Decimal(next(p for p in prods if p["id"] == prod["id"])["stock_actual"]) == Decimal(
        "13.000"
    )

    # Cobrar Cuota 1 desde CxC y Cobros (/treasury/payments)
    cxc_pay = client.post(
        "/api/v1/treasury/payments",
        headers=headers,
        json={
            "factura_id": inv["id"],
            "cuenta_banco_id": bank["cuenta_contable_id"],
            "monto": "200.00",
            "metodo": "pago_movil",
            "referencia": "PM-CUOTA-1",
        },
    )
    assert cxc_pay.status_code == 201, cxc_pay.text
    assert cxc_pay.json()["cuota_numero"] == 1

    invs = client.get("/api/v1/treasury/invoices", headers=headers).json()
    inv_after = next(i for i in invs if i["id"] == inv["id"])
    assert Decimal(inv_after["saldo_pendiente"]) == Decimal("400.00")
    assert inv_after["plan_cuotas"][1]["estado"] == "pagada"

    # 2. Venta a Crédito sin cobro inicial en caja -> todo entra pendiente a CxC y stock rebaja
    cred_res = client.post(
        "/api/v1/treasury/pos/checkout",
        headers=headers,
        json={
            "contraparte_nombre": "Carlos Ruiz",
            "contraparte_rif": "V-15222333",
            "items": [{"producto_id": prod["id"], "cantidad": "1"}],
            "condicion_pago": "credito",
            "porcentaje_pago_inicial": "20",
            "cantidad_cuotas": 2,
            "cobrar_inicial_ahora": False,
            "metodo_pago": "transferencia",
        },
    )
    assert cred_res.status_code == 201, cred_res.text
    cred = cred_res.json()
    assert cred["payment"] is None
    assert cred["invoice"]["condicion_pago"] == "credito"
    assert cred["invoice"]["estado_pago"] == "pendiente"
    assert Decimal(cred["invoice"]["saldo_pendiente"]) == Decimal("500.00")

    prods = client.get("/api/v1/treasury/products", headers=headers).json()
    assert Decimal(next(p for p in prods if p["id"] == prod["id"])["stock_actual"]) == Decimal(
        "12.000"
    )
