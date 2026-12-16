"""Integración (PostgreSQL real): movimientos de inventario (RF-29 a RF-31),
stock bajo (RF-34), kárdex, transacciones y concurrencia."""
import threading

import pytest

from dao.inventario_dao import InventarioDAO
from tests.integracion.test_bd_direcciones_carrito import producto_prueba  # noqa: F401


def _codigo(respuesta):
    return respuesta.get_json()["error"]["codigo"]


def _mover(cliente_http, cabeceras, id_variante, tipo, cantidad, motivo="Prueba"):
    return cliente_http.post("/api/inventario/movimientos", headers=cabeceras,
                             json={"id_variante": id_variante, "tipo": tipo, "cantidad": cantidad, "motivo": motivo})


def _stock(conn, id_variante):
    return conn.execute("SELECT stock FROM variante_producto WHERE id_variante = %s", (id_variante,)).fetchone()["stock"]


def _movimientos(conn, id_variante):
    return conn.execute("SELECT count(*) AS n FROM movimiento_inventario WHERE id_variante = %s",
                        (id_variante,)).fetchone()["n"]


def test_entrada_y_salida_actualizan_stock_y_registran_movimiento(cliente_http, conn, empleado, producto_prueba):
    cabeceras, id_empleado = empleado
    variante = producto_prueba["A"]  # stock 5
    entrada = _mover(cliente_http, cabeceras, variante, "entrada", 10, "Compra a proveedor")
    assert entrada.status_code == 201, entrada.get_json()
    movimiento = entrada.get_json()["movimiento"]
    assert (movimiento["stock_anterior"], movimiento["cantidad"], movimiento["stock_nuevo"]) == (5, 10, 15)
    assert movimiento["motivo"] == "Compra a proveedor"
    assert movimiento["usuario"]["id_usuario"] == id_empleado and movimiento["id_pedido"] is None
    assert entrada.get_json()["existencia"]["stock"] == 15

    salida = _mover(cliente_http, cabeceras, variante, "salida", 4, "Producto averiado")
    assert salida.get_json()["movimiento"]["stock_nuevo"] == 11
    assert _stock(conn, variante) == 11
    fila = conn.execute("SELECT tipo, cantidad, stock_anterior, stock_nuevo, id_usuario FROM movimiento_inventario "
                        "WHERE id_variante = %s ORDER BY id_movimiento DESC LIMIT 1", (variante,)).fetchone()
    assert fila == {"tipo": "salida", "cantidad": 4, "stock_anterior": 15, "stock_nuevo": 11, "id_usuario": id_empleado}


def test_salida_que_dejaria_stock_negativo_no_modifica_nada(cliente_http, conn, empleado, producto_prueba):
    cabeceras, _ = empleado
    variante = producto_prueba["B"]  # stock 3
    respuesta = _mover(cliente_http, cabeceras, variante, "salida", 4)
    assert respuesta.status_code == 409 and _codigo(respuesta) == "stock_insuficiente"
    assert respuesta.get_json()["error"]["detalles"]["stock_disponible"] == 3
    assert _stock(conn, variante) == 3 and _movimientos(conn, variante) == 0


def test_ajuste_con_signo_de_empleado_y_administrador(cliente_http, conn, empleado, admin, sesion_con_rol,
                                                      producto_prueba):
    """HU-19 / RF-30: el empleado también ajusta, con responsable, motivo y sin stock negativo."""
    variante = producto_prueba["A"]  # stock 5
    denegado = _mover(cliente_http, sesion_con_rol("cliente")[0], variante, "ajuste", -2, "Conteo físico")
    assert denegado.status_code == 403
    assert _stock(conn, variante) == 5

    negativo = _mover(cliente_http, empleado[0], variante, "ajuste", -2, "Conteo físico")
    assert negativo.status_code == 201, negativo.get_json()
    movimiento = negativo.get_json()["movimiento"]
    assert (movimiento["cantidad"], movimiento["stock_anterior"], movimiento["stock_nuevo"]) == (-2, 5, 3)
    assert movimiento["usuario"]["id_usuario"] == empleado[1] and movimiento["motivo"] == "Conteo físico"
    excesivo = _mover(cliente_http, empleado[0], variante, "ajuste", -4, "Conteo físico")
    assert excesivo.status_code == 409 and _codigo(excesivo) == "stock_insuficiente"
    assert _mover(cliente_http, empleado[0], variante, "ajuste", 0).status_code == 400
    assert _stock(conn, variante) == 3 and _movimientos(conn, variante) == 1
    positivo = _mover(cliente_http, admin[0], variante, "ajuste", 7, "Conteo físico")
    assert positivo.get_json()["movimiento"]["stock_nuevo"] == 10
    demasiado = _mover(cliente_http, admin[0], variante, "ajuste", -11, "Conteo físico")
    assert demasiado.status_code == 409
    assert _stock(conn, variante) == 10


@pytest.mark.parametrize("tipo, cantidad", [
    ("entrada", 0), ("entrada", -3), ("salida", 0), ("entrada", "5"), ("entrada", 2.5), ("ajuste", 0),
    ("entrada", True), ("traslado", 1),
])
def test_cantidades_o_tipos_invalidos(cliente_http, conn, admin, producto_prueba, tipo, cantidad):
    variante = producto_prueba["A"]
    respuesta = _mover(cliente_http, admin[0], variante, tipo, cantidad)
    assert respuesta.status_code == 400 and _codigo(respuesta) == "validacion"
    assert _stock(conn, variante) == 5 and _movimientos(conn, variante) == 0


def test_motivo_obligatorio_y_variante_inexistente(cliente_http, admin, producto_prueba):
    sin_motivo = _mover(cliente_http, admin[0], producto_prueba["A"], "entrada", 1, motivo="  ")
    assert sin_motivo.status_code == 400 and "motivo" in sin_motivo.get_json()["error"]["detalles"]["campos"]
    inexistente = _mover(cliente_http, admin[0], 999999999, "entrada", 1)
    assert inexistente.status_code == 404 and _codigo(inexistente) == "variante_no_encontrada"


def test_fallo_al_registrar_el_movimiento_revierte_el_stock(monkeypatch, cliente_http, conn, admin, producto_prueba):
    """El stock y su movimiento van en la misma transacción: si algo falla después, nada queda."""
    variante = producto_prueba["A"]
    original = InventarioDAO.obtener_existencia

    def fallar_en_relectura(conn_, id_variante, bloquear=False):
        if not bloquear:
            raise RuntimeError("fallo simulado")
        return original(conn_, id_variante, bloquear)

    monkeypatch.setattr(InventarioDAO, "obtener_existencia", staticmethod(fallar_en_relectura))
    respuesta = _mover(cliente_http, admin[0], variante, "entrada", 3)
    assert respuesta.status_code == 500
    assert _stock(conn, variante) == 5 and _movimientos(conn, variante) == 0


def test_movimientos_concurrentes_sobre_la_misma_variante(app_bd, conn, empleado, producto_prueba):
    """Dos salidas simultáneas de 3 con stock 5: solo una se aplica y el stock nunca es negativo."""
    cabeceras, _ = empleado
    variante = producto_prueba["A"]
    barrera = threading.Barrier(2)
    resultados = [None, None]

    def ejecutar(i):
        cliente = app_bd.test_client()
        barrera.wait()
        resultados[i] = _mover(cliente, cabeceras, variante, "salida", 3)

    hilos = [threading.Thread(target=ejecutar, args=(i,)) for i in range(2)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=30)
    assert sorted(r.status_code for r in resultados) == [201, 409]
    assert _stock(conn, variante) == 2
    filas = conn.execute("SELECT stock_anterior, stock_nuevo FROM movimiento_inventario WHERE id_variante = %s",
                         (variante,)).fetchall()
    assert [(f["stock_anterior"], f["stock_nuevo"]) for f in filas] == [(5, 2)]


def test_stock_bajo_y_existencias(cliente_http, conn, admin, empleado, producto_prueba):
    cabeceras, _ = empleado
    conn.execute("UPDATE variante_producto SET stock_minimo = 4 WHERE id_variante = %s", (producto_prueba["B"],))
    respuesta = cliente_http.get(f"/api/inventario/stock-bajo?categoria={producto_prueba['id_categoria']}",
                                 headers=cabeceras)
    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    assert [v["id_variante"] for v in datos["variantes"]] == [producto_prueba["B"]]  # 3 < 4; A: 5 >= 5
    assert datos["variantes"][0]["faltante"] == 1 and datos["variantes"][0]["bajo_stock"] is True

    todas = cliente_http.get(f"/api/inventario?categoria={producto_prueba['id_categoria']}", headers=cabeceras)
    assert {v["id_variante"]: v["stock"] for v in todas.get_json()["variantes"]} == {
        producto_prueba["A"]: 5, producto_prueba["B"]: 3}
    una = cliente_http.get(f"/api/inventario/variantes/{producto_prueba['A']}", headers=cabeceras)
    assert una.get_json()["variante"]["stock_minimo"] == 5


def test_kardex_filtra_por_variante_y_tipo(cliente_http, admin, producto_prueba):
    cabeceras, _ = admin
    variante = producto_prueba["A"]
    _mover(cliente_http, cabeceras, variante, "entrada", 2)
    _mover(cliente_http, cabeceras, variante, "salida", 1)
    todos = cliente_http.get(f"/api/inventario/movimientos?id_variante={variante}", headers=cabeceras).get_json()
    assert [m["tipo"] for m in todos["movimientos"]] == ["salida", "entrada"]  # recientes primero
    entradas = cliente_http.get(f"/api/inventario/movimientos?id_variante={variante}&tipo=entrada",
                                headers=cabeceras).get_json()
    assert entradas["total_resultados"] == 1
    vacio = cliente_http.get(f"/api/inventario/movimientos?id_variante={variante}&desde=2000-01-01&hasta=2000-01-31",
                             headers=cabeceras).get_json()
    assert vacio["movimientos"] == [] and vacio["total_resultados"] == 0


def test_kardex_busca_por_producto_referencia_o_sku(cliente_http, conn, empleado, producto_prueba):
    cabeceras, _ = empleado
    for clave in ("A", "B"):
        assert _mover(cliente_http, cabeceras, producto_prueba[clave], "entrada", 1).status_code == 201
    datos = conn.execute("SELECT v.sku, p.referencia, p.nombre FROM variante_producto v JOIN producto p "
                         "USING (id_producto) WHERE v.id_variante = %s", (producto_prueba["A"],)).fetchone()

    def buscar(texto, **otros):
        return cliente_http.get("/api/inventario/movimientos", headers=cabeceras,
                                query_string={"busqueda": texto, **otros}).get_json()

    por_sku = buscar(datos["sku"].lower())
    assert por_sku["total_resultados"] == 1
    assert {m["id_variante"] for m in por_sku["movimientos"]} == {producto_prueba["A"]}
    por_referencia = buscar(datos["referencia"])
    assert {m["id_variante"] for m in por_referencia["movimientos"]} == {producto_prueba["A"], producto_prueba["B"]}
    assert por_referencia["total_resultados"] == 2
    assert buscar(datos["referencia"], tipo="salida")["total_resultados"] == 0
    assert buscar("%")["total_resultados"] == 0  # los comodines se buscan como texto


def test_movimiento_por_id_y_archivado_sin_tocar_stock(cliente_http, conn, empleado, admin, producto_prueba):
    variante = producto_prueba["A"]
    id_movimiento = _mover(cliente_http, empleado[0], variante, "entrada", 2).get_json()["movimiento"]["id_movimiento"]
    ruta = f"/api/inventario/movimientos/{id_movimiento}"
    consulta = cliente_http.get(ruta, headers=empleado[0])
    assert consulta.status_code == 200 and consulta.get_json()["movimiento"]["activo"] is True
    assert cliente_http.get("/api/inventario/movimientos/999999999", headers=empleado[0]).status_code == 404

    assert cliente_http.patch(ruta, headers=empleado[0], json={"activo": False}).status_code == 403
    assert cliente_http.patch(ruta, headers=admin[0], json={"cantidad": 9}).status_code == 400
    archivado = cliente_http.patch(ruta, headers=admin[0], json={"activo": False})
    assert archivado.status_code == 200 and archivado.get_json()["movimiento"]["activo"] is False
    assert _stock(conn, variante) == 7
    kardex = cliente_http.get(f"/api/inventario/movimientos?id_variante={variante}", headers=empleado[0]).get_json()
    assert [m["id_movimiento"] for m in kardex["movimientos"]] == [id_movimiento]  # sigue en el kárdex
    assert cliente_http.patch(ruta, headers=admin[0], json={"activo": True}).get_json()["movimiento"]["activo"] is True


def test_cliente_no_accede_al_inventario(cliente_http, sesion_con_rol, producto_prueba):
    cabeceras, _ = sesion_con_rol("cliente")
    assert cliente_http.get("/api/inventario", headers=cabeceras).status_code == 403
    assert _mover(cliente_http, cabeceras, producto_prueba["A"], "entrada", 1).status_code == 403
