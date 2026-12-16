"""Pruebas unitarias de validación de entradas, transiciones de estado,
parámetros de fecha y validadores comunes (sin base de datos).

La validación ocurre ANTES de abrir la conexión: si llegara a la base, la
respuesta sería 503 (no configurada en testing), así que un 400 prueba que el
dato se rechazó sin tocar PostgreSQL.
"""
from datetime import date
from decimal import Decimal

import pytest

from controllers import parametros
from models.pedido import (
    CANCELADO, ESTADOS, TRANSICIONES, Pedido, transicion_valida,
)
from services import validacion


def _error(respuesta):
    return respuesta.get_json()["error"]


# ---------------------------------------------------------------------------
# Transiciones de pedido (RF-33)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("actual, nuevo, valida", [
    ("pendiente", "confirmado", True), ("confirmado", "en_preparacion", True),
    ("en_preparacion", "enviado", True), ("enviado", "entregado", True),
    ("pendiente", "cancelado", True), ("confirmado", "cancelado", True), ("en_preparacion", "cancelado", True),
    ("enviado", "cancelado", False), ("entregado", "cancelado", False), ("cancelado", "pendiente", False),
    ("pendiente", "enviado", False), ("pendiente", "entregado", False), ("confirmado", "pendiente", False),
    ("entregado", "enviado", False), ("pendiente", "pendiente", False),
])
def test_transiciones(actual, nuevo, valida):
    assert transicion_valida(actual, nuevo) is valida


def test_estados_finales_y_origenes_de_cancelacion():
    assert TRANSICIONES["entregado"] == () and TRANSICIONES["cancelado"] == ()
    origenes = {origen for origen, destinos in TRANSICIONES.items() if CANCELADO in destinos}
    assert origenes == {"pendiente", "confirmado", "en_preparacion"}
    assert set(TRANSICIONES) == set(ESTADOS)


def test_vista_de_gestion_incluye_verificacion_de_stock():
    from datetime import datetime, timezone
    from models.pedido import DetallePedido
    ahora = datetime(2026, 12, 1, tzinfo=timezone.utc)
    pedido = Pedido(1, 7, 3, ahora, "pendiente", "10.00", "10.00", "Valle", "Tuluá", "Calle 1",
                    detalles=[DetallePedido(1, 2, 5, 1, "10.00", "10.00")],
                    cliente={"id_usuario": 7, "nombre": "Ana"})
    datos = pedido.to_dict_gestion(stock_actual={5: (4, True)})
    assert datos["transiciones_permitidas"] == ["confirmado", "cancelado"]
    assert datos["detalles"][0]["stock_actual"] == 4 and datos["detalles"][0]["variante_activa"] is True
    assert datos["cliente"]["id_usuario"] == 7


# ---------------------------------------------------------------------------
# Validadores comunes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("valor, esperado", [
    ("450000.00", Decimal("450000.00")), (450000, Decimal("450000.00")), ("0", Decimal("0.00")),
    (" 12.5 ", Decimal("12.50")), (19.99, Decimal("19.99")),
])
def test_dinero_valido(valor, esperado):
    errores = {}
    assert validacion.dinero({"precio": valor}, "precio", "El precio", errores) == esperado
    assert errores == {}


@pytest.mark.parametrize("valor", ["-1", "1.001", "abc", "NaN", "Infinity", True, [], "1000000000000.00", None])
def test_dinero_invalido(valor):
    errores = {}
    assert validacion.dinero({"precio": valor}, "precio", "El precio", errores) is None
    assert "precio" in errores


@pytest.mark.parametrize("valor, valido", [
    ("https://cdn.ejemplo.test/casco.jpg", True), ("http://img.test/a.png", True),
    ("javascript:alert(1)", False), ("ftp://x.test/a", False), ("/img/a.png", False),
    ("https://x.test/a b.png", False), (None, True), ("", True),
])
def test_url_de_imagen(valor, valido):
    errores = {}
    validacion.url_http({"imagen": valor}, "imagen", "La imagen", errores)
    assert ("imagen" not in errores) is valido


# ---------------------------------------------------------------------------
# Parámetros de fecha
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("consulta, esperado", [
    ({}, (date(2026, 11, 13), date(2026, 12, 12))),
    ({"desde": "2026-12-01"}, (date(2026, 12, 1), date(2026, 12, 12))),
    ({"hasta": "2026-06-30"}, (date(2026, 6, 1), date(2026, 6, 30))),
    ({"desde": "2026-01-01", "hasta": "2026-01-01"}, (date(2026, 1, 1), date(2026, 1, 1))),
    ({"desde": "2027-01-05"}, (date(2027, 1, 5), date(2027, 1, 5))),
])
def test_rango_de_fechas(app, consulta, esperado):
    with app.test_request_context(query_string=consulta):
        assert parametros.rango_fechas(hoy=date(2026, 12, 12)) == esperado


def test_rango_de_fechas_desde_un_cuerpo_json(app):
    with app.test_request_context():
        assert parametros.rango_fechas(fuente={"desde": "2026-02-01", "hasta": "2026-02-28"}) == (
            date(2026, 2, 1), date(2026, 2, 28))
        with pytest.raises(Exception) as exc:
            parametros.rango_fechas(fuente={"desde": 20260201})
        assert exc.value.detalles == {"parametro": "desde"}


# ---------------------------------------------------------------------------
# Validación de cuerpos en los endpoints (rechazo antes de la base de datos)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cuerpo, campo", [
    ({"nombre": "Casco", "referencia": "CAS-1", "precio": "1"}, "id_categoria"),
    ({"id_categoria": 1, "referencia": "CAS-1", "precio": "1"}, "nombre"),
    ({"id_categoria": 1, "nombre": "Casco", "precio": "1"}, "referencia"),
    ({"id_categoria": 1, "nombre": "Casco", "referencia": "CAS 1", "precio": "1"}, "referencia"),
    ({"id_categoria": 1, "nombre": "Casco", "referencia": "CAS-1"}, "precio"),
    ({"id_categoria": 1, "nombre": "Casco", "referencia": "CAS-1", "precio": "-5"}, "precio"),
    ({"id_categoria": 1, "nombre": "Casco", "referencia": "CAS-1", "precio": "1", "imagen": "data:x"}, "imagen"),
    ({"id_categoria": 1, "nombre": "Casco", "referencia": "CAS-1", "precio": "1", "variantes": []}, "variantes"),
    ({"id_categoria": 1, "nombre": "Casco", "referencia": "CAS-1", "precio": "1",
      "variantes": [{"talla": "M"}]}, "variantes[0].sku"),
    ({"id_categoria": 1, "nombre": "Casco", "referencia": "CAS-1", "precio": "1",
      "variantes": [{"sku": "A", "stock_inicial": -1}]}, "variantes[0].stock_inicial"),
    ({"id_categoria": 1, "nombre": "Casco", "referencia": "CAS-1", "precio": "1",
      "variantes": [{"sku": "A"}, {"sku": "a"}]}, "variantes"),
])
def test_crear_producto_invalido(client, cabeceras, cuerpo, campo):
    respuesta = client.post("/api/admin/productos", json=cuerpo, headers=cabeceras["administrador"])
    assert respuesta.status_code == 400, respuesta.get_json()
    assert campo in _error(respuesta)["detalles"]["campos"]


@pytest.mark.parametrize("ruta, cuerpo", [
    ("/api/admin/productos", {"id_categoria": 1, "nombre": "C", "referencia": "R", "precio": "1", "stock": 9}),
    ("/api/admin/productos/1", {"id_producto": 2}),
    ("/api/admin/variantes/1", {"stock": 50}),
    ("/api/admin/categorias", {"nombre": "X", "id_categoria": 3}),
    ("/api/inventario/movimientos", {"id_variante": 1, "tipo": "entrada", "cantidad": 1, "motivo": "x",
                                     "stock_nuevo": 9}),
    ("/api/gestion/pedidos/1/estado", {"estado": "confirmado", "id_usuario_actualizacion": 1}),
    ("/api/admin/usuarios/9", {"contrasena": "x"}),
])
def test_campos_no_permitidos(client, cabeceras, ruta, cuerpo):
    metodo = client.post if ruta in ("/api/admin/productos", "/api/admin/categorias", "/api/inventario/movimientos") \
        else client.patch
    respuesta = metodo(ruta, json=cuerpo, headers=cabeceras["administrador"])
    assert respuesta.status_code == 400 and _error(respuesta)["codigo"] == "campo_no_permitido"


@pytest.mark.parametrize("cuerpo, campo", [
    ({"tipo": "entrada", "cantidad": 1, "motivo": "x"}, "id_variante"),
    ({"id_variante": 1, "cantidad": 1, "motivo": "x"}, "tipo"),
    ({"id_variante": 1, "tipo": "entrada", "cantidad": 0, "motivo": "x"}, "cantidad"),
    ({"id_variante": 1, "tipo": "salida", "cantidad": -2, "motivo": "x"}, "cantidad"),
    ({"id_variante": 1, "tipo": "entrada", "cantidad": 1.5, "motivo": "x"}, "cantidad"),
    ({"id_variante": 1, "tipo": "entrada", "cantidad": "3", "motivo": "x"}, "cantidad"),
    ({"id_variante": 1, "tipo": "ajuste", "cantidad": 0, "motivo": "x"}, "cantidad"),
    ({"id_variante": 1, "tipo": "entrada", "cantidad": 1_000_001, "motivo": "x"}, "cantidad"),
    ({"id_variante": 1, "tipo": "entrada", "cantidad": 1}, "motivo"),
    ({"id_variante": 1, "tipo": "entrada", "cantidad": 1, "motivo": "x" * 256}, "motivo"),
])
def test_movimiento_invalido(client, cabeceras, cuerpo, campo):
    respuesta = client.post("/api/inventario/movimientos", json=cuerpo, headers=cabeceras["empleado"])
    assert respuesta.status_code == 400
    assert campo in _error(respuesta)["detalles"]["campos"]


def test_empleado_autorizado_para_ajustes_y_cliente_no(client, cabeceras):
    """HU-19 / RF-30: el ajuste del empleado supera autorización y validación (503: sin base en pruebas)."""
    cuerpo = {"id_variante": 1, "tipo": "ajuste", "cantidad": -1, "motivo": "Conteo"}
    assert client.post("/api/inventario/movimientos", json=cuerpo, headers=cabeceras["empleado"]).status_code == 503
    assert client.post("/api/inventario/movimientos", json=cuerpo, headers=cabeceras["cliente"]).status_code == 403


@pytest.mark.parametrize("cuerpo", [{}, {"estado": "perdido"}, {"estado": 3}])
def test_cambio_de_estado_invalido(client, cabeceras, cuerpo):
    respuesta = client.patch("/api/gestion/pedidos/1/estado", json=cuerpo, headers=cabeceras["empleado"])
    assert respuesta.status_code == 400 and "estado" in _error(respuesta)["detalles"]["campos"]


@pytest.mark.parametrize("ruta, parametro", [
    ("/api/reportes/ventas?desde=2026-02-30", "desde"),
    ("/api/reportes/ventas?agrupacion=anual", "agrupacion"),
    ("/api/reportes/productos-mas-vendidos?limite=500", "limite"),
    ("/api/reportes/resumen-pedidos?desde=2024-01-01&hasta=2026-12-31", "hasta"),
    ("/api/gestion/pedidos?estado=perdido", "estado"),
    ("/api/inventario/movimientos?tipo=traslado", "tipo"),
    ("/api/inventario?incluir_inactivas=quizas", "incluir_inactivas"),
    ("/api/pedidos?estado=x", "estado"),
    ("/api/admin/productos?activo=si", "activo"),
    ("/api/reportes/factura/pdf", "tipo"),
])
def test_parametros_invalidos(client, cabeceras, ruta, parametro):
    respuesta = client.get(ruta, headers=cabeceras["administrador"])
    assert respuesta.status_code == 400, respuesta.get_json()
    assert _error(respuesta)["detalles"]["parametro"] == parametro


@pytest.mark.parametrize("cuerpo, campo", [
    ({}, "tipo"), ({"tipo": "factura"}, "tipo"), ({"tipo": "ventas", "campo_extra": 1}, "campo_extra"),
])
def test_envio_por_correo_invalido(client, cabeceras, cuerpo, campo):
    respuesta = client.post("/api/reportes/enviar", json=cuerpo, headers=cabeceras["administrador"])
    assert respuesta.status_code == 400 and campo in _error(respuesta)["detalles"]["campos"]


def test_crear_usuario_requiere_rol_valido(client, cabeceras):
    respuesta = client.post("/api/admin/usuarios", headers=cabeceras["administrador"], json={
        "nombre": "Eva", "apellido": "B", "correo": "eva@x.test", "contrasena": "Clave2026", "rol": "jefe"})
    assert respuesta.status_code == 400 and "rol" in _error(respuesta)["detalles"]["campos"]


def test_admin_no_se_modifica_a_si_mismo(client, cabeceras):
    respuesta = client.patch("/api/admin/usuarios/3", headers=cabeceras["administrador"], json={"activo": False})
    assert respuesta.status_code == 409 and _error(respuesta)["codigo"] == "operacion_sobre_si_mismo"
