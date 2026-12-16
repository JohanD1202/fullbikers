"""Integración (PostgreSQL real): requisitos 10 y 11 del enunciado.

  * Toda entidad se consulta por su PK y tiene un listado general (10 tablas).
  * CRUD con borrado lógico: "borrar" solo cambia `activo`; ninguna fila se elimina.

Incluye la corrección y el archivado de pedidos con responsable y fecha, la
administración de direcciones y la consulta administrativa de carritos.
"""
import pytest

from tests.integracion.test_bd_direcciones_carrito import (  # noqa: F401
    DIRECCION, nueva_sesion, producto_prueba, sesion,
)
from tests.integracion.test_bd_gestion_pedidos import comprar  # noqa: F401


def _codigo(respuesta):
    return respuesta.get_json()["error"]["codigo"]


# entidad: (listado general, consulta por PK, clave de la lista, columna PK)
ENTIDADES = {
    "usuario": ("/api/admin/usuarios", "/api/admin/usuarios/{}", "usuarios", "id_usuario"),
    "direccion": ("/api/admin/direcciones", "/api/admin/direcciones/{}", "direcciones", "id_direccion"),
    "categoria": ("/api/admin/categorias", "/api/admin/categorias/{}", "categorias", "id_categoria"),
    "producto": ("/api/admin/productos", "/api/admin/productos/{}", "productos", "id_producto"),
    "variante_producto": ("/api/inventario?incluir_inactivas=true", "/api/inventario/variantes/{}", "variantes",
                          "id_variante"),
    "carrito": ("/api/admin/carritos", "/api/admin/carritos/{}", "carritos", "id_carrito"),
    "detalle_carrito": ("/api/admin/detalles-carrito", "/api/admin/detalles-carrito/{}", "detalles",
                        "id_detalle_carrito"),
    "pedido": ("/api/gestion/pedidos?archivo=todos", "/api/gestion/pedidos/{}", "pedidos", "id_pedido"),
    "detalle_pedido": ("/api/admin/detalles-pedido", "/api/admin/detalles-pedido/{}", "detalles", "id_detalle"),
    "movimiento_inventario": ("/api/inventario/movimientos", "/api/inventario/movimientos/{}", "movimientos",
                              "id_movimiento"),
}


@pytest.mark.parametrize("entidad", ENTIDADES)
def test_toda_entidad_tiene_listado_general_y_consulta_por_pk(cliente_http, conn, sesion, admin, comprar, entidad):
    comprar(sesion[0])  # garantiza al menos una fila en cada tabla
    listado, detalle, clave, pk = ENTIDADES[entidad]
    respuesta = cliente_http.get(listado, headers=admin[0])
    assert respuesta.status_code == 200, respuesta.get_json()
    datos = respuesta.get_json()
    total = conn.execute(f"SELECT count(*) AS n FROM {entidad}").fetchone()["n"]
    assert datos.get("total_resultados", len(datos[clave])) == total  # activos e inactivos
    identificador = datos[clave][0][pk]
    consulta = cliente_http.get(detalle.format(identificador), headers=admin[0])
    assert consulta.status_code == 200, consulta.get_json()
    (registro,) = consulta.get_json().values()
    assert registro[pk] == identificador
    assert "activo" in registro or "variante_activa" in registro
    assert cliente_http.get(detalle.format(999999999), headers=admin[0]).status_code == 404


# ---------------------------------------------------------------------------
# direccion: CRUD del administrador
# ---------------------------------------------------------------------------

def test_crud_de_direcciones_por_el_administrador(cliente_http, conn, nueva_sesion, admin):
    cabeceras, id_cliente, _ = nueva_sesion()
    creada = cliente_http.post(f"/api/admin/usuarios/{id_cliente}/direcciones", headers=admin[0], json=DIRECCION)
    assert creada.status_code == 201, creada.get_json()
    direccion = creada.get_json()["direccion"]
    assert direccion["usuario"]["id_usuario"] == id_cliente and direccion["principal"] is True
    ruta = f"/api/admin/direcciones/{direccion['id_direccion']}"

    editada = cliente_http.patch(ruta, headers=admin[0], json={"municipio": "Buga"})
    assert editada.status_code == 200 and editada.get_json()["direccion"]["municipio"] == "Buga"
    propias = cliente_http.get("/api/direcciones", headers=cabeceras).get_json()["direcciones"]
    assert [d["municipio"] for d in propias] == ["Buga"]

    baja = cliente_http.patch(ruta, headers=admin[0], json={"activo": False}).get_json()["direccion"]
    assert baja["activo"] is False and baja["principal"] is False
    assert cliente_http.get("/api/direcciones", headers=cabeceras).get_json()["direcciones"] == []
    inactiva = cliente_http.patch(ruta, headers=admin[0], json={"municipio": "Cali"})
    assert inactiva.status_code == 409 and _codigo(inactiva) == "direccion_inactiva"
    assert conn.execute("SELECT count(*) AS n FROM direccion WHERE id_direccion = %s",
                        (direccion["id_direccion"],)).fetchone()["n"] == 1

    inactivas = cliente_http.get(f"/api/admin/direcciones?id_usuario={id_cliente}&activo=false", headers=admin[0])
    assert inactivas.get_json()["total_resultados"] == 1
    assert cliente_http.patch(ruta, headers=admin[0], json={"activo": True}).get_json()["direccion"]["activo"] is True


def test_direcciones_admin_validaciones(cliente_http, nueva_sesion, admin):
    _, id_cliente, _ = nueva_sesion()
    ruta = f"/api/admin/usuarios/{id_cliente}/direcciones"
    vacia = cliente_http.post(ruta, headers=admin[0], json={})
    assert vacia.status_code == 400 and "municipio" in vacia.get_json()["error"]["detalles"]["campos"]
    assert cliente_http.post("/api/admin/usuarios/999999999/direcciones", headers=admin[0],
                             json=DIRECCION).status_code == 404
    id_direccion = cliente_http.post(ruta, headers=admin[0], json=DIRECCION).get_json()["direccion"]["id_direccion"]
    cambio_dueno = cliente_http.patch(f"/api/admin/direcciones/{id_direccion}", headers=admin[0],
                                      json={"id_usuario": 1})
    assert cambio_dueno.status_code == 400 and _codigo(cambio_dueno) == "campo_no_permitido"


# ---------------------------------------------------------------------------
# carrito / detalle_carrito
# ---------------------------------------------------------------------------

def test_carrito_abierto_no_se_archiva_y_convertido_si(cliente_http, conn, nueva_sesion, admin, comprar,
                                                       producto_prueba):
    cabeceras, id_cliente, _ = nueva_sesion()
    comprar(cabeceras, 1, 1)
    convertido = conn.execute("SELECT id_carrito FROM carrito WHERE id_usuario = %s AND estado = 'convertido'",
                              (id_cliente,)).fetchone()["id_carrito"]
    ruta = f"/api/admin/carritos/{convertido}"
    carrito = cliente_http.get(ruta, headers=admin[0]).get_json()["carrito"]
    assert carrito["usuario"]["id_usuario"] == id_cliente and len(carrito["detalles"]) == 2
    archivado = cliente_http.patch(ruta, headers=admin[0], json={"activo": False})
    assert archivado.status_code == 200 and archivado.get_json()["carrito"]["activo"] is False
    assert all(d["activo"] for d in archivado.get_json()["carrito"]["detalles"])
    assert cliente_http.patch(ruta, headers=admin[0], json={"activo": True}).get_json()["carrito"]["activo"] is True

    cliente_http.post("/api/carrito/items", headers=cabeceras, json={
        "id_producto": producto_prueba["id_producto"], "id_variante": producto_prueba["A"], "cantidad": 1})
    abierto = conn.execute("SELECT id_carrito FROM carrito WHERE id_usuario = %s AND estado = 'abierto'",
                           (id_cliente,)).fetchone()["id_carrito"]
    rechazo = cliente_http.patch(f"/api/admin/carritos/{abierto}", headers=admin[0], json={"activo": False})
    assert rechazo.status_code == 409 and _codigo(rechazo) == "carrito_abierto"
    assert cliente_http.get("/api/carrito", headers=cabeceras).get_json()["carrito"]["cantidad_unidades"] == 1


# ---------------------------------------------------------------------------
# pedido: corrección, archivado y responsable
# ---------------------------------------------------------------------------

def test_responsable_del_ultimo_cambio(cliente_http, sesion, empleado, admin, comprar):
    pedido = comprar(sesion[0])
    ruta = f"/api/gestion/pedidos/{pedido['id_pedido']}"
    assert cliente_http.get(ruta, headers=empleado[0]).get_json()["pedido"]["actualizado_por"] is None
    confirmado = cliente_http.patch(ruta + "/estado", headers=empleado[0], json={"estado": "confirmado"})
    assert confirmado.get_json()["pedido"]["actualizado_por"] == {
        "id_usuario": empleado[1], "nombre": "Empleado Prueba", "rol": "empleado"}
    preparado = cliente_http.patch(ruta + "/estado", headers=admin[0], json={"estado": "en_preparacion"})
    assert preparado.get_json()["pedido"]["actualizado_por"]["id_usuario"] == admin[1]
    # El cliente ve la fecha, pero no los datos del personal.
    propio = cliente_http.get(f"/api/pedidos/{pedido['id_pedido']}", headers=sesion[0]).get_json()["pedido"]
    assert "actualizado_por" not in propio and "id_usuario_actualizacion" not in propio
    assert propio["fecha_actualizacion"] > propio["fecha"]


def test_corregir_entrega_registra_responsable_y_fecha(cliente_http, conn, sesion, empleado, comprar,
                                                       producto_prueba):
    pedido = comprar(sesion[0])
    ruta = f"/api/gestion/pedidos/{pedido['id_pedido']}"
    otra = cliente_http.post("/api/direcciones", headers=sesion[0],
                             json={**DIRECCION, "municipio": "Buga"}).get_json()["direccion"]
    corregido = cliente_http.patch(ruta, headers=empleado[0],
                                   json={"observaciones": "Portería", "id_direccion": otra["id_direccion"]})
    assert corregido.status_code == 200, corregido.get_json()
    datos = corregido.get_json()["pedido"]
    assert datos["observaciones"] == "Portería" and datos["entrega"]["municipio"] == "Buga"
    assert datos["actualizado_por"]["id_usuario"] == empleado[1]
    assert datos["fecha_actualizacion"] > pedido["fecha_actualizacion"]
    assert (datos["estado"], datos["total"]) == (pedido["estado"], pedido["total"])

    for estado in ("confirmado", "en_preparacion"):
        cliente_http.patch(ruta + "/estado", headers=empleado[0], json={"estado": estado})
    tarde = cliente_http.patch(ruta, headers=empleado[0], json={"observaciones": "x"})
    assert tarde.status_code == 409 and _codigo(tarde) == "pedido_no_editable"


def test_corregir_con_direccion_ajena_400(cliente_http, sesion, nueva_sesion, empleado, comprar):
    pedido = comprar(sesion[0])
    otro, _, _ = nueva_sesion()
    ajena = cliente_http.post("/api/direcciones", headers=otro, json=DIRECCION).get_json()["direccion"]
    respuesta = cliente_http.patch(f"/api/gestion/pedidos/{pedido['id_pedido']}", headers=empleado[0],
                                   json={"id_direccion": ajena["id_direccion"]})
    assert respuesta.status_code == 400 and "id_direccion" in respuesta.get_json()["error"]["detalles"]["campos"]


def test_archivar_y_restaurar_pedido(cliente_http, conn, sesion, empleado, admin, comprar, producto_prueba):
    pedido = comprar(sesion[0])
    ruta = f"/api/gestion/pedidos/{pedido['id_pedido']}"
    pendiente = cliente_http.patch(ruta + "/archivo", headers=admin[0], json={"activo": False})
    assert pendiente.status_code == 409 and _codigo(pendiente) == "pedido_no_archivable"
    cliente_http.patch(ruta + "/estado", headers=empleado[0], json={"estado": "cancelado"})
    stock = conn.execute("SELECT stock FROM variante_producto WHERE id_variante = %s",
                         (producto_prueba["A"],)).fetchone()["stock"]
    archivado = cliente_http.patch(ruta + "/archivo", headers=admin[0], json={"activo": False}).get_json()["pedido"]
    assert archivado["activo"] is False and archivado["actualizado_por"]["id_usuario"] == admin[1]
    assert all(d["activo"] is False for d in archivado["detalles"])
    assert cliente_http.get(ruta, headers=empleado[0]).status_code == 404
    assert cliente_http.get(f"/api/pedidos/{pedido['id_pedido']}", headers=sesion[0]).status_code == 404
    archivados = cliente_http.get("/api/gestion/pedidos?archivo=archivados", headers=admin[0]).get_json()
    assert pedido["id_pedido"] in [p["id_pedido"] for p in archivados["pedidos"]]

    restaurado = cliente_http.patch(ruta + "/archivo", headers=admin[0], json={"activo": True}).get_json()["pedido"]
    assert restaurado["activo"] is True
    assert cliente_http.get(f"/api/pedidos/{pedido['id_pedido']}", headers=sesion[0]).status_code == 200
    assert conn.execute("SELECT stock FROM variante_producto WHERE id_variante = %s",
                        (producto_prueba["A"],)).fetchone()["stock"] == stock


# ---------------------------------------------------------------------------
# usuario: datos personales por el administrador y perfil propio del empleado
# ---------------------------------------------------------------------------

def test_administrador_edita_datos_personales(cliente_http, nueva_sesion, admin, correo_unico):
    _, id_cliente, _ = nueva_sesion()
    correo = correo_unico("editado")
    respuesta = cliente_http.patch(f"/api/admin/usuarios/{id_cliente}", headers=admin[0],
                                   json={"nombre": "Nuevo", "correo": correo})
    assert respuesta.status_code == 200, respuesta.get_json()
    assert (respuesta.get_json()["usuario"]["nombre"], respuesta.get_json()["usuario"]["correo"]) == ("Nuevo", correo)
    propio = cliente_http.get("/api/auth/me", headers=admin[0]).get_json()["usuario"]["correo"]
    duplicado = cliente_http.patch(f"/api/admin/usuarios/{id_cliente}", headers=admin[0], json={"correo": propio})
    assert duplicado.status_code == 409 and _codigo(duplicado) == "correo_ya_registrado"


def test_empleado_edita_su_perfil_sin_ganar_permisos(cliente_http, empleado):
    ok = cliente_http.patch("/api/perfil", headers=empleado[0], json={"telefono": "300 111 2233"})
    assert ok.status_code == 200 and ok.get_json()["usuario"]["telefono"] == "300 111 2233"
    assert cliente_http.patch("/api/perfil", headers=empleado[0], json={"rol": "administrador"}).status_code == 400
    assert cliente_http.get("/api/direcciones", headers=empleado[0]).status_code == 403
