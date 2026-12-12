"""Integración (PostgreSQL real): reportes (RF-34, RF-35), PDF, envío por
correo y administración de usuarios.

La base de pruebas es compartida por todas las pruebas, por lo que los
totales del día se comprueban por DIFERENCIA (antes/después de un pedido) y
los "sin resultados" con un rango del año 2000, sin datos.
"""
import base64
from decimal import Decimal

import pytest

from controllers.parametros import hoy_en_colombia
from dao.reporte_dao import ReporteDAO
from services import correo_service
from tests.integracion.test_bd_direcciones_carrito import (  # noqa: F401
    DIRECCION, nueva_sesion, producto_prueba, sesion,
)

RANGO_VACIO = "desde=2000-01-01&hasta=2000-01-31"


def _hoy():
    hoy = hoy_en_colombia().isoformat()
    return f"desde={hoy}&hasta={hoy}"


def _pedido(cliente_http, cabeceras, producto, cantidad_a=2):
    cliente_http.post("/api/carrito/items", headers=cabeceras, json={
        "id_producto": producto["id_producto"], "id_variante": producto["A"], "cantidad": cantidad_a})
    id_direccion = cliente_http.post("/api/direcciones", headers=cabeceras, json=DIRECCION).get_json()["direccion"]["id_direccion"]
    respuesta = cliente_http.post("/api/pedidos", headers=cabeceras, json={"id_direccion": id_direccion})
    assert respuesta.status_code == 201
    return respuesta.get_json()["pedido"]


@pytest.mark.parametrize("ruta", [
    "/api/reportes/resumen-pedidos", "/api/reportes/pedidos-por-estado", "/api/reportes/ventas",
    "/api/reportes/productos-mas-vendidos", "/api/reportes/ventas-por-categoria",
    "/api/reportes/clientes-frecuentes", "/api/reportes/movimientos-inventario",
])
def test_reportes_sin_resultados(cliente_http, admin, ruta):
    respuesta = cliente_http.get(f"{ruta}?{RANGO_VACIO}", headers=admin[0])
    assert respuesta.status_code == 200, respuesta.get_json()
    datos = respuesta.get_json()
    assert datos["rango"] == {"desde": "2000-01-01", "hasta": "2000-01-31"}
    if "totales" in datos:
        assert datos["totales"]["total_pedidos"] == 0 and datos["totales"]["ventas_total"] == "0.00"
    for clave in ("productos", "categorias", "clientes"):
        if clave in datos:
            assert datos[clave] == []
    if "por_estado" in datos:
        assert [e["cantidad"] for e in datos["por_estado"]] == [0] * 6
    if "serie_diaria" in datos:
        assert len(datos["serie_diaria"]) == 31   # sin huecos, todos en cero


def test_resumen_y_ventas_reflejan_un_pedido_nuevo(cliente_http, conn, admin, sesion, producto_prueba):
    antes = cliente_http.get(f"/api/reportes/resumen-pedidos?{_hoy()}", headers=admin[0]).get_json()
    pedido = _pedido(cliente_http, sesion[0], producto_prueba)
    despues = cliente_http.get(f"/api/reportes/resumen-pedidos?{_hoy()}", headers=admin[0]).get_json()

    assert despues["totales"]["total_pedidos"] == antes["totales"]["total_pedidos"] + 1
    diferencia = Decimal(despues["totales"]["ventas_total"]) - Decimal(antes["totales"]["ventas_total"])
    assert diferencia == Decimal(pedido["total"]) == Decimal("66666.66")
    pendientes = {e["estado"]: e["cantidad"] for e in despues["por_estado"]}
    assert pendientes["pendiente"] == {e["estado"]: e["cantidad"] for e in antes["por_estado"]}["pendiente"] + 1
    assert len(despues["serie_diaria"]) == 1

    top = cliente_http.get(f"/api/reportes/productos-mas-vendidos?{_hoy()}&limite=50", headers=admin[0]).get_json()
    unidades = [p["unidades"] for p in top["productos"]]
    assert unidades == sorted(unidades, reverse=True) and len(unidades) <= 50
    # La base de pruebas acumula ventas del día: se consulta el DAO sin el límite de la API.
    hoy = hoy_en_colombia()
    todos = ReporteDAO.productos_mas_vendidos(conn, hoy, hoy, limite=100_000)
    fila = next(p for p in todos if p["id_producto"] == producto_prueba["id_producto"])
    assert fila["unidades"] == 2 and fila["ingresos"] == "66666.66"
    categorias = cliente_http.get(f"/api/reportes/ventas-por-categoria?{_hoy()}", headers=admin[0]).get_json()
    assert any(c["id_categoria"] == producto_prueba["id_categoria"] for c in categorias["categorias"])


def test_pedido_cancelado_no_cuenta_como_venta(cliente_http, admin, sesion, producto_prueba):
    antes = cliente_http.get(f"/api/reportes/ventas?{_hoy()}", headers=admin[0]).get_json()
    pedido = _pedido(cliente_http, sesion[0], producto_prueba)
    cancelado = cliente_http.patch(f"/api/gestion/pedidos/{pedido['id_pedido']}/estado", headers=admin[0],
                                   json={"estado": "cancelado"})
    assert cancelado.status_code == 200
    despues = cliente_http.get(f"/api/reportes/ventas?{_hoy()}", headers=admin[0]).get_json()
    assert despues["ventas_total"] == antes["ventas_total"]
    assert despues["pedidos_validos"] == antes["pedidos_validos"]


def test_ventas_agrupadas_por_mes(cliente_http, admin):
    respuesta = cliente_http.get("/api/reportes/ventas?desde=2000-01-15&hasta=2000-03-10&agrupacion=mes",
                                 headers=admin[0]).get_json()
    assert [p["periodo"] for p in respuesta["serie"]] == ["2000-01-01", "2000-02-01", "2000-03-01"]


def test_reporte_inventario_y_movimientos(cliente_http, admin, producto_prueba):
    inventario = cliente_http.get("/api/reportes/inventario", headers=admin[0]).get_json()
    fila = next(c for c in inventario["por_categoria"] if c["id_categoria"] == producto_prueba["id_categoria"])
    assert fila["unidades"] == 8 and fila["variantes"] == 2
    assert fila["valor_inventario"] == "266666.64"   # 8 x 33333.33
    assert inventario["totales"]["unidades"] >= 8

    cliente_http.post("/api/inventario/movimientos", headers=admin[0], json={
        "id_variante": producto_prueba["A"], "tipo": "entrada", "cantidad": 4, "motivo": "Reporte"})
    movimientos = cliente_http.get(f"/api/reportes/movimientos-inventario?{_hoy()}", headers=admin[0]).get_json()
    assert [t["tipo"] for t in movimientos["por_tipo"]] == ["entrada", "salida", "ajuste"]
    assert movimientos["por_tipo"][0]["unidades"] >= 4
    assert movimientos["serie_diaria"][0]["entradas"] >= 4


@pytest.mark.parametrize("consulta, parametro", [
    ("desde=2026-13-01", "desde"), ("desde=ayer", "desde"), ("desde=2026-05-10&hasta=2026-05-01", "desde"),
    ("desde=2020-01-01&hasta=2026-01-01", "hasta"), ("agrupacion=anio", "agrupacion"),
])
def test_parametros_de_fecha_invalidos(cliente_http, admin, consulta, parametro):
    respuesta = cliente_http.get(f"/api/reportes/ventas?{consulta}", headers=admin[0])
    assert respuesta.status_code == 400
    assert respuesta.get_json()["error"]["detalles"]["parametro"] == parametro


@pytest.mark.parametrize("tipo", ["pedidos", "ventas", "inventario"])
def test_pdf_con_datos_reales(cliente_http, admin, sesion, producto_prueba, tipo):
    _pedido(cliente_http, sesion[0], producto_prueba, 1)
    respuesta = cliente_http.get(f"/api/reportes/{tipo}/pdf?{_hoy()}", headers=admin[0])
    assert respuesta.status_code == 200
    assert respuesta.mimetype == "application/pdf"
    assert respuesta.data.startswith(b"%PDF-")
    assert f"fullbikers-{tipo}-" in respuesta.headers["Content-Disposition"]


def test_pdf_sin_resultados_y_tipo_desconocido(cliente_http, admin):
    vacio = cliente_http.get(f"/api/reportes/pedidos/pdf?{RANGO_VACIO}", headers=admin[0])
    assert vacio.status_code == 200 and vacio.data.startswith(b"%PDF-")
    assert cliente_http.get("/api/reportes/clientes/pdf", headers=admin[0]).status_code == 400


def test_envio_de_informe_por_correo(monkeypatch, app_bd, cliente_http, admin):
    """Flujo completo con PDF real; la llamada HTTP a Resend se sustituye (no se envía nada).

    El destinatario es siempre MAIL_TO: el que envíe el cliente se ignora.
    """
    monkeypatch.setitem(app_bd.config, "RESEND_API_KEY", "re_prueba")
    monkeypatch.setitem(app_bd.config, "MAIL_FROM", "FullBikers <informes@fullbikers.test>")
    monkeypatch.setitem(app_bd.config, "MAIL_TO", "destino@fullbikers.test")
    enviados = []
    monkeypatch.setattr(correo_service, "_enviar_solicitud",
                        lambda datos, *args: (enviados.append(datos), (200, {"id": "email-1"}))[1])
    respuesta = cliente_http.post("/api/reportes/enviar", headers=admin[0], json={
        "tipo": "inventario", "destinatario": "Gerencia@FullBikers.test", **dict(
            p.split("=") for p in RANGO_VACIO.split("&"))})
    assert respuesta.status_code == 200, respuesta.get_json()
    assert respuesta.get_json()["destinatario"] == "destino@fullbikers.test"
    datos = enviados[0]
    assert datos["to"] == ["destino@fullbikers.test"]
    adjunto = datos["attachments"][0]
    assert adjunto["filename"].endswith(".pdf")
    assert base64.b64decode(adjunto["content"]).startswith(b"%PDF-")


def test_destinatario_del_cliente_se_ignora(monkeypatch, app_bd, cliente_http, admin):
    monkeypatch.setitem(app_bd.config, "RESEND_API_KEY", "re_prueba")
    monkeypatch.setitem(app_bd.config, "MAIL_FROM", "informes@fullbikers.test")
    monkeypatch.setitem(app_bd.config, "MAIL_TO", "destino@fullbikers.test")
    destinos = []
    monkeypatch.setattr(correo_service, "_enviar_solicitud",
                        lambda datos, *a: (destinos.append(datos["to"]), (200, {"id": "e"}))[1])
    for destinatario in ("no-es-correo", "a@b", 123, "x" * 300 + "@x.test", "otro@x.test"):
        respuesta = cliente_http.post("/api/reportes/enviar", headers=admin[0],
                                      json={"tipo": "ventas", "destinatario": destinatario})
        assert respuesta.status_code == 200, destinatario
    assert destinos == [["destino@fullbikers.test"]] * 5


def test_envio_rechazado_por_resend_responde_502(monkeypatch, app_bd, cliente_http, admin):
    monkeypatch.setitem(app_bd.config, "RESEND_API_KEY", "re_prueba")
    monkeypatch.setitem(app_bd.config, "MAIL_FROM", "informes@fullbikers.test")
    monkeypatch.setitem(app_bd.config, "MAIL_TO", "destino@fullbikers.test")
    monkeypatch.setattr(correo_service, "_enviar_solicitud",
                        lambda *a: (403, {"name": "validation_error", "message": "dominio no verificado"}))
    respuesta = cliente_http.post("/api/reportes/enviar", headers=admin[0], json={"tipo": "ventas"})
    assert respuesta.status_code == 502
    assert respuesta.get_json()["error"]["codigo"] == "correo_no_enviado"
    assert respuesta.get_json()["error"]["detalles"] == {"motivo": "configuracion_remitente"}


def test_envio_sin_configuracion_de_correo(cliente_http, admin):
    respuesta = cliente_http.post("/api/reportes/enviar", headers=admin[0], json={"tipo": "ventas"})
    assert respuesta.status_code == 503 and respuesta.get_json()["error"]["codigo"] == "correo_no_configurado"


def test_reportes_solo_administrador(cliente_http, sesion_con_rol):
    for rol in ("cliente", "empleado"):
        cabeceras, _ = sesion_con_rol(rol)
        assert cliente_http.get("/api/reportes/resumen-pedidos", headers=cabeceras).status_code == 403
        assert cliente_http.get("/api/reportes/ventas/pdf", headers=cabeceras).status_code == 403
    assert cliente_http.get("/api/reportes/resumen-pedidos").status_code == 401


# ---------------------------------------------------------------------------
# Administración de usuarios
# ---------------------------------------------------------------------------

def test_admin_crea_empleado_que_puede_iniciar_sesion(cliente_http, conn, admin, correo_unico):
    correo = correo_unico("empleado-nuevo")
    respuesta = cliente_http.post("/api/admin/usuarios", headers=admin[0], json={
        "nombre": "Eva", "apellido": "Bodega", "correo": correo, "contrasena": "Empleado2026", "rol": "empleado"})
    assert respuesta.status_code == 201, respuesta.get_json()
    assert respuesta.get_json()["usuario"]["rol"] == "empleado"
    assert "contrasena_hash" not in respuesta.get_json()["usuario"]
    login = cliente_http.post("/api/auth/login", json={"correo": correo, "contrasena": "Empleado2026"})
    cabeceras = {"Authorization": f"Bearer {login.get_json()['access_token']}"}
    assert cliente_http.get("/api/gestion/pedidos", headers=cabeceras).status_code == 200
    assert cliente_http.get("/api/carrito", headers=cabeceras).status_code == 403


def test_desactivar_usuario_corta_su_sesion_y_abandona_carrito(cliente_http, conn, admin, sesion, producto_prueba):
    cabeceras, id_usuario, _ = sesion
    cliente_http.post("/api/carrito/items", headers=cabeceras, json={
        "id_producto": producto_prueba["id_producto"], "id_variante": producto_prueba["A"], "cantidad": 1})
    respuesta = cliente_http.patch(f"/api/admin/usuarios/{id_usuario}", headers=admin[0], json={"activo": False})
    assert respuesta.status_code == 200 and respuesta.get_json()["usuario"]["activo"] is False
    assert cliente_http.get("/api/auth/me", headers=cabeceras).status_code == 401
    assert conn.execute("SELECT count(*) AS n FROM carrito WHERE id_usuario = %s AND estado = 'abierto'",
                        (id_usuario,)).fetchone()["n"] == 0


def test_admin_no_se_degrada_a_si_mismo_y_filtra_por_rol(cliente_http, admin):
    cabeceras, id_admin = admin
    propio = cliente_http.patch(f"/api/admin/usuarios/{id_admin}", headers=cabeceras, json={"rol": "cliente"})
    assert propio.status_code == 409
    listado = cliente_http.get("/api/admin/usuarios?rol=administrador&activo=true", headers=cabeceras).get_json()
    assert all(u["rol"] == "administrador" for u in listado["usuarios"])
    assert cliente_http.get("/api/admin/usuarios?rol=jefe", headers=cabeceras).status_code == 400
