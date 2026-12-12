"""Integración (PostgreSQL real): historial del cliente (RF-20, RF-21) y
gestión de estados por empleado/administrador (RF-32, RF-33), incluida la
cancelación operativa con devolución de stock."""
import threading

import pytest

from dao.inventario_dao import InventarioDAO
from tests.integracion.test_bd_direcciones_carrito import (  # noqa: F401
    DIRECCION, nueva_sesion, producto_prueba, sesion,
)


def _codigo(respuesta):
    return respuesta.get_json()["error"]["codigo"]


def _stock(conn, producto):
    filas = conn.execute("SELECT id_variante, stock FROM variante_producto WHERE id_variante = ANY(%s)",
                         ([producto["A"], producto["B"]],)).fetchall()
    return {f["id_variante"]: f["stock"] for f in filas}


@pytest.fixture
def comprar(cliente_http, producto_prueba):
    """Registra un pedido del cliente: A x2 y B x1. Devuelve el pedido (JSON)."""
    def hacer(cabeceras, cantidad_a=2, cantidad_b=1):
        for variante, cantidad in (("A", cantidad_a), ("B", cantidad_b)):
            if cantidad:
                r = cliente_http.post("/api/carrito/items", headers=cabeceras, json={
                    "id_producto": producto_prueba["id_producto"], "id_variante": producto_prueba[variante],
                    "cantidad": cantidad})
                assert r.status_code == 200, r.get_json()
        id_direccion = cliente_http.post("/api/direcciones", headers=cabeceras,
                                         json=DIRECCION).get_json()["direccion"]["id_direccion"]
        respuesta = cliente_http.post("/api/pedidos", headers=cabeceras, json={"id_direccion": id_direccion})
        assert respuesta.status_code == 201, respuesta.get_json()
        return respuesta.get_json()["pedido"]
    return hacer


# ---------------------------------------------------------------------------
# RF-20 / RF-21 Historial del cliente
# ---------------------------------------------------------------------------

def test_historial_solo_con_pedidos_propios(cliente_http, nueva_sesion, comprar):
    cabeceras, _, _ = nueva_sesion()
    otro, _, _ = nueva_sesion()
    vacio = cliente_http.get("/api/pedidos", headers=cabeceras).get_json()
    assert vacio["pedidos"] == [] and vacio["total_resultados"] == 0

    primero = comprar(cabeceras, 1, 0)
    segundo = comprar(cabeceras, 0, 1)
    comprar(otro, 1, 0)
    historial = cliente_http.get("/api/pedidos", headers=cabeceras).get_json()
    assert [p["id_pedido"] for p in historial["pedidos"]] == [segundo["id_pedido"], primero["id_pedido"]]
    assert historial["pedidos"][0]["estado"] == "pendiente"
    assert historial["pedidos"][0]["cantidad_unidades"] == 1
    assert historial["pedidos"][0]["total"] == "33333.33"
    filtrado = cliente_http.get("/api/pedidos?estado=cancelado", headers=cabeceras).get_json()
    assert filtrado["total_resultados"] == 0


def test_cliente_no_consulta_pedidos_ajenos(cliente_http, nueva_sesion, comprar):
    cabeceras, _, _ = nueva_sesion()
    intruso, _, _ = nueva_sesion()
    pedido = comprar(cabeceras)
    ruta = f"/api/pedidos/{pedido['id_pedido']}"
    assert cliente_http.get(ruta, headers=intruso).status_code == 404
    assert cliente_http.get(f"/api/gestion/pedidos/{pedido['id_pedido']}", headers=intruso).status_code == 403


# ---------------------------------------------------------------------------
# El cliente no cancela pedidos (fuera del alcance de las HU y RF)
# ---------------------------------------------------------------------------

def test_cliente_no_puede_cancelar_su_pedido(cliente_http, conn, sesion, comprar, producto_prueba):
    cabeceras, _, _ = sesion
    pedido = comprar(cabeceras)
    ruta = f"/api/pedidos/{pedido['id_pedido']}"
    # La ruta de cancelación directa no existe y la de gestión exige empleado o administrador.
    assert cliente_http.post(ruta + "/cancelar", headers=cabeceras).status_code in (404, 405)
    assert cliente_http.patch(f"/api/gestion/pedidos/{pedido['id_pedido']}/estado", headers=cabeceras,
                              json={"estado": "cancelado"}).status_code == 403
    assert cliente_http.get(ruta, headers=cabeceras).get_json()["pedido"]["estado"] == "pendiente"
    assert _stock(conn, producto_prueba) == {producto_prueba["A"]: 3, producto_prueba["B"]: 2}


# ---------------------------------------------------------------------------
# RF-32 / RF-33 Gestión por empleado y administrador
# ---------------------------------------------------------------------------

def test_flujo_completo_de_estados(cliente_http, conn, sesion, empleado, comprar, producto_prueba):
    cabeceras, _, _ = sesion
    cabeceras_emp, id_empleado = empleado
    pedido = comprar(cabeceras)
    ruta = f"/api/gestion/pedidos/{pedido['id_pedido']}"

    detalle = cliente_http.get(ruta, headers=cabeceras_emp).get_json()["pedido"]
    assert detalle["cliente"]["correo"] and detalle["transiciones_permitidas"] == ["confirmado", "cancelado"]
    assert {d["id_variante"]: d["stock_actual"] for d in detalle["detalles"]} == {
        producto_prueba["A"]: 3, producto_prueba["B"]: 2}

    for estado in ("confirmado", "en_preparacion", "enviado", "entregado"):
        respuesta = cliente_http.patch(ruta + "/estado", headers=cabeceras_emp, json={"estado": estado})
        assert respuesta.status_code == 200, respuesta.get_json()
        assert respuesta.get_json()["pedido"]["estado"] == estado
        assert respuesta.get_json()["pedido"]["id_usuario_actualizacion"] == id_empleado
    # Confirmar y avanzar NO vuelve a descontar inventario.
    assert _stock(conn, producto_prueba) == {producto_prueba["A"]: 3, producto_prueba["B"]: 2}
    final = cliente_http.get(f"/api/pedidos/{pedido['id_pedido']}", headers=cabeceras).get_json()["pedido"]
    assert final["estado"] == "entregado"   # RF-21: el cliente ve el estado actualizado
    cancelar = cliente_http.patch(ruta + "/estado", headers=cabeceras_emp, json={"estado": "cancelado"})
    assert cancelar.status_code == 409 and cancelar.get_json()["error"]["detalles"]["transiciones_permitidas"] == []


@pytest.mark.parametrize("estado", ["enviado", "entregado", "pendiente", "en_preparacion"])
def test_transiciones_invalidas_desde_pendiente(cliente_http, sesion, admin, comprar, estado):
    cabeceras, _, _ = sesion
    pedido = comprar(cabeceras)
    respuesta = cliente_http.patch(f"/api/gestion/pedidos/{pedido['id_pedido']}/estado", headers=admin[0],
                                   json={"estado": estado})
    assert respuesta.status_code == 409 and _codigo(respuesta) == "transicion_no_permitida"


def test_estado_desconocido_400(cliente_http, sesion, admin, comprar):
    cabeceras, _, _ = sesion
    pedido = comprar(cabeceras)
    respuesta = cliente_http.patch(f"/api/gestion/pedidos/{pedido['id_pedido']}/estado", headers=admin[0],
                                   json={"estado": "perdido"})
    assert respuesta.status_code == 400


def test_empleado_cancela_pedido_en_preparacion_devuelve_stock(cliente_http, conn, sesion, empleado, comprar,
                                                               producto_prueba):
    cabeceras, _, _ = sesion
    pedido = comprar(cabeceras)
    ruta = f"/api/gestion/pedidos/{pedido['id_pedido']}/estado"
    for estado in ("confirmado", "en_preparacion"):
        cliente_http.patch(ruta, headers=empleado[0], json={"estado": estado})
    respuesta = cliente_http.patch(ruta, headers=empleado[0], json={"estado": "cancelado"})
    assert respuesta.status_code == 200
    assert _stock(conn, producto_prueba) == {producto_prueba["A"]: 5, producto_prueba["B"]: 3}


def test_cancelacion_fallida_revierte_estado_y_stock(monkeypatch, cliente_http, conn, sesion, admin, comprar,
                                                     producto_prueba):
    cabeceras, _, _ = sesion
    pedido = comprar(cabeceras)
    original = InventarioDAO.registrar_entrada_por_cancelacion
    llamadas = {"n": 0}

    def fallar_en_segunda(*args, **kwargs):
        llamadas["n"] += 1
        if llamadas["n"] == 2:
            raise RuntimeError("fallo simulado")
        return original(*args, **kwargs)

    monkeypatch.setattr(InventarioDAO, "registrar_entrada_por_cancelacion", staticmethod(fallar_en_segunda))
    respuesta = cliente_http.patch(f"/api/gestion/pedidos/{pedido['id_pedido']}/estado", headers=admin[0],
                                   json={"estado": "cancelado"})
    assert respuesta.status_code == 500
    assert conn.execute("SELECT estado FROM pedido WHERE id_pedido = %s",
                        (pedido["id_pedido"],)).fetchone()["estado"] == "pendiente"
    assert _stock(conn, producto_prueba) == {producto_prueba["A"]: 3, producto_prueba["B"]: 2}
    assert conn.execute("SELECT count(*) AS n FROM movimiento_inventario WHERE id_pedido = %s AND tipo = 'entrada'",
                        (pedido["id_pedido"],)).fetchone()["n"] == 0


def test_cancelaciones_simultaneas_devuelven_stock_una_sola_vez(app_bd, conn, sesion, empleado, admin, comprar,
                                                                producto_prueba):
    cabeceras, _, _ = sesion
    pedido = comprar(cabeceras)
    barrera = threading.Barrier(2)
    resultados = [None, None]

    def ejecutar(i, cabeceras_gestion):
        cliente = app_bd.test_client()
        barrera.wait()
        resultados[i] = cliente.patch(f"/api/gestion/pedidos/{pedido['id_pedido']}/estado",
                                      headers=cabeceras_gestion, json={"estado": "cancelado"})

    hilos = [threading.Thread(target=ejecutar, args=(i, c)) for i, c in enumerate((empleado[0], admin[0]))]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=30)
    assert sorted(r.status_code for r in resultados) == [200, 409]
    assert _stock(conn, producto_prueba) == {producto_prueba["A"]: 5, producto_prueba["B"]: 3}
    assert conn.execute("SELECT count(*) AS n FROM movimiento_inventario WHERE id_pedido = %s AND tipo = 'entrada'",
                        (pedido["id_pedido"],)).fetchone()["n"] == 2


def test_cancelar_pendiente_devuelve_stock_y_registra_responsable(cliente_http, conn, sesion, empleado, comprar,
                                                                  producto_prueba):
    cabeceras, _, _ = sesion
    cabeceras_emp, id_empleado = empleado
    pedido = comprar(cabeceras)
    ruta = f"/api/gestion/pedidos/{pedido['id_pedido']}/estado"
    respuesta = cliente_http.patch(ruta, headers=cabeceras_emp, json={"estado": "cancelado"})
    assert respuesta.status_code == 200 and respuesta.get_json()["pedido"]["estado"] == "cancelado"
    assert _stock(conn, producto_prueba) == {producto_prueba["A"]: 5, producto_prueba["B"]: 3}
    entradas = conn.execute("SELECT cantidad, id_usuario, stock_anterior, stock_nuevo FROM movimiento_inventario "
                            "WHERE id_pedido = %s AND tipo = 'entrada' ORDER BY id_variante",
                            (pedido["id_pedido"],)).fetchall()
    assert [(e["cantidad"], e["id_usuario"]) for e in entradas] == [(2, id_empleado), (1, id_empleado)]
    assert all(e["stock_nuevo"] == e["stock_anterior"] + e["cantidad"] for e in entradas)
    # Una segunda cancelación es una transición no permitida y no devuelve stock otra vez.
    repetida = cliente_http.patch(ruta, headers=cabeceras_emp, json={"estado": "cancelado"})
    assert repetida.status_code == 409 and _codigo(repetida) == "transicion_no_permitida"
    assert _stock(conn, producto_prueba) == {producto_prueba["A"]: 5, producto_prueba["B"]: 3}
    # El cliente ve el estado actualizado (RF-21).
    propio = cliente_http.get(f"/api/pedidos/{pedido['id_pedido']}", headers=cabeceras).get_json()["pedido"]
    assert propio["estado"] == "cancelado"


@pytest.mark.parametrize("repeticion", range(3))
def test_confirmacion_y_cancelacion_simultaneas(app_bd, conn, sesion, empleado, admin, comprar, producto_prueba,
                                                repeticion):
    """Un empleado confirma y el administrador cancela a la vez el mismo pedido.

    Ambos órdenes son válidos (pendiente->confirmado->cancelado, o
    pendiente->cancelado y la confirmación llega tarde: 409), pero en todos los
    casos el pedido termina cancelado y el stock se devuelve exactamente una vez.
    """
    cabeceras, _, _ = sesion
    pedido = comprar(cabeceras)
    barrera = threading.Barrier(2)
    resultados = {}

    def ejecutar(estado, cabeceras_gestion):
        cliente = app_bd.test_client()
        barrera.wait()
        resultados[estado] = cliente.patch(f"/api/gestion/pedidos/{pedido['id_pedido']}/estado",
                                           headers=cabeceras_gestion, json={"estado": estado})

    hilos = [threading.Thread(target=ejecutar, args=("confirmado", empleado[0])),
             threading.Thread(target=ejecutar, args=("cancelado", admin[0]))]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=30)

    assert resultados["cancelado"].status_code == 200, resultados["cancelado"].get_json()
    assert resultados["confirmado"].status_code in (200, 409)
    if resultados["confirmado"].status_code == 409:
        assert _codigo(resultados["confirmado"]) == "transicion_no_permitida"
    assert conn.execute("SELECT estado FROM pedido WHERE id_pedido = %s",
                        (pedido["id_pedido"],)).fetchone()["estado"] == "cancelado"
    assert _stock(conn, producto_prueba) == {producto_prueba["A"]: 5, producto_prueba["B"]: 3}
    assert conn.execute("SELECT count(*) AS n FROM movimiento_inventario WHERE id_pedido = %s AND tipo = 'entrada'",
                        (pedido["id_pedido"],)).fetchone()["n"] == 2


def test_bandeja_filtra_por_estado_busqueda_y_fecha(cliente_http, nueva_sesion, empleado, comprar):
    cabeceras, _, correo = nueva_sesion()
    pedido = comprar(cabeceras, 1, 0)
    por_correo = cliente_http.get(f"/api/gestion/pedidos?busqueda={correo}", headers=empleado[0]).get_json()
    assert [p["id_pedido"] for p in por_correo["pedidos"]] == [pedido["id_pedido"]]
    assert por_correo["pedidos"][0]["cliente"]["correo"] == correo
    por_id = cliente_http.get(f"/api/gestion/pedidos?busqueda={pedido['id_pedido']}&estado=pendiente",
                              headers=empleado[0]).get_json()
    assert pedido["id_pedido"] in [p["id_pedido"] for p in por_id["pedidos"]]
    antiguo = cliente_http.get(f"/api/gestion/pedidos?busqueda={correo}&desde=2000-01-01&hasta=2000-12-31",
                               headers=empleado[0]).get_json()
    assert antiguo["total_resultados"] == 0


def test_cliente_no_usa_gestion(cliente_http, sesion):
    cabeceras, _, _ = sesion
    assert cliente_http.get("/api/gestion/pedidos", headers=cabeceras).status_code == 403
    assert cliente_http.patch("/api/gestion/pedidos/1/estado", headers=cabeceras,
                              json={"estado": "confirmado"}).status_code == 403
