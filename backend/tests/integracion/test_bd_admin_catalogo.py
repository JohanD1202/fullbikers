"""Integración (PostgreSQL real): administración de categorías, productos,
variantes, imágenes y precios (RF-22 a RF-28)."""
import uuid
from decimal import Decimal

import pytest

from tests.integracion.test_bd_direcciones_carrito import DIRECCION, nueva_sesion, sesion  # noqa: F401


def _codigo(respuesta):
    return respuesta.get_json()["error"]["codigo"]


@pytest.fixture
def sufijo():
    return uuid.uuid4().hex[:8].upper()


@pytest.fixture
def categoria(cliente_http, conn, admin, sufijo):
    """Categoría propia. Al terminar se desactivan ella y sus productos para no
    alterar el catálogo que verifican otras pruebas (test_bd_catalogo.py)."""
    cabeceras, _ = admin
    respuesta = cliente_http.post("/api/admin/categorias", headers=cabeceras,
                                  json={"nombre": f"Admin cat {sufijo}", "descripcion": "Pruebas"})
    assert respuesta.status_code == 201, respuesta.get_json()
    creada = respuesta.get_json()["categoria"]
    yield creada
    conn.execute("UPDATE producto SET activo = false WHERE id_categoria = %s", (creada["id_categoria"],))
    conn.execute("UPDATE categoria SET activo = false WHERE id_categoria = %s", (creada["id_categoria"],))


def _crear_producto(cliente_http, cabeceras, id_categoria, sufijo, **extra):
    cuerpo = {"id_categoria": id_categoria, "nombre": "Guantes Pista", "referencia": f"gua-{sufijo}",
              "precio": "120000.50", "marca": "MotoAndes", **extra}
    return cliente_http.post("/api/admin/productos", headers=cabeceras, json=cuerpo)


# ---------------------------------------------------------------------------
# RF-25 Categorías
# ---------------------------------------------------------------------------

def test_categoria_crud_y_borrado_logico(cliente_http, conn, admin, categoria, sufijo):
    cabeceras, _ = admin
    id_categoria = categoria["id_categoria"]
    assert categoria["activo"] is True and categoria["cantidad_productos"] == 0

    editada = cliente_http.patch(f"/api/admin/categorias/{id_categoria}", headers=cabeceras,
                                 json={"nombre": f"Editada {sufijo}", "descripcion": None})
    assert editada.status_code == 200
    assert editada.get_json()["categoria"]["descripcion"] is None

    desactivada = cliente_http.patch(f"/api/admin/categorias/{id_categoria}", headers=cabeceras,
                                     json={"activo": False})
    assert desactivada.get_json()["categoria"]["activo"] is False
    # Borrado lógico: la fila sigue existiendo.
    assert conn.execute("SELECT activo FROM categoria WHERE id_categoria = %s",
                        (id_categoria,)).fetchone()["activo"] is False
    listado = cliente_http.get("/api/admin/categorias", headers=cabeceras).get_json()["categorias"]
    assert id_categoria in [c["id_categoria"] for c in listado]
    activas = cliente_http.get("/api/admin/categorias?incluir_inactivas=false", headers=cabeceras).get_json()
    assert id_categoria not in [c["id_categoria"] for c in activas["categorias"]]


def test_categoria_nombre_duplicado_sin_distinguir_mayusculas(cliente_http, admin, categoria):
    cabeceras, _ = admin
    respuesta = cliente_http.post("/api/admin/categorias", headers=cabeceras,
                                  json={"nombre": categoria["nombre"].upper()})
    assert respuesta.status_code == 409 and _codigo(respuesta) == "categoria_duplicada"


def test_categoria_inexistente_404(cliente_http, admin):
    cabeceras, _ = admin
    assert cliente_http.patch("/api/admin/categorias/999999999", headers=cabeceras,
                              json={"activo": False}).status_code == 404


# ---------------------------------------------------------------------------
# RF-22, RF-23, RF-24, RF-26, RF-27, RF-28 Productos y variantes
# ---------------------------------------------------------------------------

def test_crear_producto_con_variante_base(cliente_http, conn, admin, categoria, sufijo):
    cabeceras, id_admin = admin
    respuesta = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo)
    assert respuesta.status_code == 201, respuesta.get_json()
    producto = respuesta.get_json()["producto"]
    assert producto["referencia"] == f"GUA-{sufijo}"           # normalizada a MAYÚSCULAS
    assert producto["precio"] == "120000.50"
    assert len(producto["variantes"]) == 1
    base = producto["variantes"][0]
    assert (base["talla"], base["color"], base["compatibilidad"]) == (None, None, None)
    assert base["sku"] == f"GUA-{sufijo}" and base["stock"] == 0 and base["stock_minimo"] == 5
    # Sin stock no es vendible, pero existe: el catálogo lo muestra como no disponible.
    detalle = cliente_http.get(f"/api/productos/{producto['id_producto']}", headers=cabeceras).get_json()
    assert detalle["disponible"] is False


def test_crear_producto_con_variantes_y_stock_inicial_registra_movimiento(cliente_http, conn, admin, categoria, sufijo):
    cabeceras, id_admin = admin
    respuesta = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo, variantes=[
        {"talla": "M", "color": "Negro", "sku": f"gua-{sufijo}-m", "stock_inicial": 7, "stock_minimo": 2},
        {"talla": "L", "color": "Negro", "sku": f"GUA-{sufijo}-L"},
    ])
    assert respuesta.status_code == 201, respuesta.get_json()
    variantes = {v["talla"]: v for v in respuesta.get_json()["producto"]["variantes"]}
    assert variantes["M"]["stock"] == 7 and variantes["L"]["stock"] == 0
    movimientos = conn.execute(
        "SELECT tipo, cantidad, stock_anterior, stock_nuevo, id_usuario, motivo, id_pedido "
        "FROM movimiento_inventario WHERE id_variante = %s", (variantes["M"]["id_variante"],)).fetchall()
    assert movimientos == [{"tipo": "entrada", "cantidad": 7, "stock_anterior": 0, "stock_nuevo": 7,
                            "id_usuario": id_admin, "motivo": "Inventario inicial", "id_pedido": None}]
    assert conn.execute("SELECT count(*) AS n FROM movimiento_inventario WHERE id_variante = %s",
                        (variantes["L"]["id_variante"],)).fetchone()["n"] == 0


def test_crear_producto_es_atomico_si_falla_una_variante(cliente_http, conn, admin, categoria, sufijo):
    cabeceras, _ = admin
    respuesta = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo, variantes=[
        {"talla": "M", "sku": f"X-{sufijo}-1"}, {"talla": "M", "sku": f"X-{sufijo}-2"},  # combinación repetida
    ])
    assert respuesta.status_code == 409 and _codigo(respuesta) == "variante_duplicada"
    assert conn.execute("SELECT count(*) AS n FROM producto WHERE referencia = %s",
                        (f"GUA-{sufijo}",)).fetchone()["n"] == 0
    assert conn.execute("SELECT count(*) AS n FROM variante_producto WHERE sku LIKE %s",
                        (f"X-{sufijo}-%",)).fetchone()["n"] == 0


def test_referencia_y_sku_duplicados(cliente_http, admin, categoria, sufijo):
    cabeceras, _ = admin
    assert _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo).status_code == 201
    repetido = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo)
    assert repetido.status_code == 409 and _codigo(repetido) == "referencia_duplicada"
    otro = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo + "B",
                           variantes=[{"sku": f"GUA-{sufijo}"}])  # SKU de la variante base anterior
    assert otro.status_code == 409 and _codigo(otro) == "sku_duplicado"


def test_categoria_inexistente_al_crear_producto(cliente_http, admin, sufijo):
    cabeceras, _ = admin
    respuesta = _crear_producto(cliente_http, cabeceras, 999999999, sufijo)
    assert respuesta.status_code == 400 and "id_categoria" in respuesta.get_json()["error"]["detalles"]["campos"]


def test_editar_precio_imagen_y_desactivar(cliente_http, conn, admin, categoria, sufijo):
    cabeceras, _ = admin
    variantes = [{"talla": "U", "sku": f"GUA-{sufijo}-U", "stock_inicial": 3}]
    producto = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo,
                               variantes=variantes).get_json()["producto"]
    ruta = f"/api/admin/productos/{producto['id_producto']}"

    precio = cliente_http.patch(ruta, headers=cabeceras, json={"precio": "99999.99"})  # RF-28
    assert precio.get_json()["producto"]["precio"] == "99999.99"
    imagen = cliente_http.patch(ruta, headers=cabeceras, json={"imagen": "https://cdn.ejemplo.test/g.jpg"})  # RF-26
    assert imagen.get_json()["producto"]["imagen"] == "https://cdn.ejemplo.test/g.jpg"
    sin_imagen = cliente_http.patch(ruta, headers=cabeceras, json={"imagen": None})
    assert sin_imagen.get_json()["producto"]["imagen"] is None
    invalida = cliente_http.patch(ruta, headers=cabeceras, json={"imagen": "javascript:alert(1)"})
    assert invalida.status_code == 400

    assert cliente_http.get(f"/api/productos/{producto['id_producto']}", headers=cabeceras).status_code == 200
    desactivado = cliente_http.patch(ruta, headers=cabeceras, json={"activo": False})  # RF-24
    assert desactivado.get_json()["producto"]["visible_en_catalogo"] is False
    assert cliente_http.get(f"/api/productos/{producto['id_producto']}", headers=cabeceras).status_code == 404
    reactivado = cliente_http.patch(ruta, headers=cabeceras, json={"activo": True})
    assert reactivado.get_json()["producto"]["visible_en_catalogo"] is True


def test_cambio_de_precio_no_altera_pedidos_anteriores(cliente_http, conn, admin, categoria, sufijo, sesion):
    cabeceras_admin, _ = admin
    producto = _crear_producto(cliente_http, cabeceras_admin, categoria["id_categoria"], sufijo,
                               variantes=[{"sku": f"GUA-{sufijo}-1", "stock_inicial": 5}]).get_json()["producto"]
    cabeceras, _, _ = sesion
    cliente_http.post("/api/carrito/items", headers=cabeceras, json={
        "id_producto": producto["id_producto"], "id_variante": producto["variantes"][0]["id_variante"], "cantidad": 1})
    id_direccion = cliente_http.post("/api/direcciones", headers=cabeceras, json=DIRECCION).get_json()["direccion"]["id_direccion"]
    pedido = cliente_http.post("/api/pedidos", headers=cabeceras, json={"id_direccion": id_direccion}).get_json()["pedido"]

    cliente_http.patch(f"/api/admin/productos/{producto['id_producto']}", headers=cabeceras_admin,
                       json={"precio": "1.00"})
    despues = cliente_http.get(f"/api/pedidos/{pedido['id_pedido']}", headers=cabeceras).get_json()["pedido"]
    assert despues["detalles"][0]["precio_unitario"] == "120000.50"
    assert despues["total"] == "120000.50"


def test_variantes_agregar_editar_y_desactivar(cliente_http, conn, admin, categoria, sufijo, sesion):
    cabeceras, _ = admin
    producto = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo,
                               variantes=[{"talla": "S", "sku": f"GUA-{sufijo}-S", "stock_inicial": 2}]).get_json()["producto"]
    nueva = cliente_http.post(f"/api/admin/productos/{producto['id_producto']}/variantes", headers=cabeceras,
                              json={"talla": "XL", "color": "Rojo", "sku": f"gua-{sufijo}-xl", "stock_inicial": 4})
    assert nueva.status_code == 201, nueva.get_json()
    variante = nueva.get_json()["variante"]
    assert variante["sku"] == f"GUA-{sufijo}-XL" and variante["stock"] == 4

    editada = cliente_http.patch(f"/api/admin/variantes/{variante['id_variante']}", headers=cabeceras,
                                 json={"stock_minimo": 10, "color": "Azul"})
    assert editada.get_json()["variante"]["bajo_stock"] is True       # 4 < 10
    # El stock no se edita directamente.
    directo = cliente_http.patch(f"/api/admin/variantes/{variante['id_variante']}", headers=cabeceras,
                                 json={"stock": 100})
    assert directo.status_code == 400 and _codigo(directo) == "campo_no_permitido"

    cliente_http.patch(f"/api/admin/variantes/{variante['id_variante']}", headers=cabeceras, json={"activo": False})
    # Variante inactiva: el cliente no puede agregarla al carrito.
    cabeceras_cliente, _, _ = sesion
    respuesta = cliente_http.post("/api/carrito/items", headers=cabeceras_cliente, json={
        "id_producto": producto["id_producto"], "id_variante": variante["id_variante"], "cantidad": 1})
    assert respuesta.status_code == 409 and _codigo(respuesta) == "producto_no_disponible"
    detalle = cliente_http.get(f"/api/admin/productos/{producto['id_producto']}", headers=cabeceras).get_json()
    assert {v["sku"]: v["activo"] for v in detalle["producto"]["variantes"]} == {
        f"GUA-{sufijo}-S": True, f"GUA-{sufijo}-XL": False}


def test_producto_desactivado_no_se_agrega_al_carrito(cliente_http, admin, categoria, sufijo, sesion):
    cabeceras, _ = admin
    producto = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo,
                               variantes=[{"sku": f"GUA-{sufijo}-1", "stock_inicial": 5}]).get_json()["producto"]
    cliente_http.patch(f"/api/admin/productos/{producto['id_producto']}", headers=cabeceras, json={"activo": False})
    cabeceras_cliente, _, _ = sesion
    respuesta = cliente_http.post("/api/carrito/items", headers=cabeceras_cliente, json={
        "id_producto": producto["id_producto"], "id_variante": producto["variantes"][0]["id_variante"], "cantidad": 1})
    assert respuesta.status_code == 409 and _codigo(respuesta) == "producto_no_disponible"


def test_listado_admin_incluye_inactivos_y_filtra(cliente_http, admin, categoria, sufijo):
    cabeceras, _ = admin
    producto = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo).get_json()["producto"]
    cliente_http.patch(f"/api/admin/productos/{producto['id_producto']}", headers=cabeceras, json={"activo": False})
    inactivos = cliente_http.get(f"/api/admin/productos?activo=false&busqueda={sufijo}", headers=cabeceras).get_json()
    assert [p["id_producto"] for p in inactivos["productos"]] == [producto["id_producto"]]
    activos = cliente_http.get(f"/api/admin/productos?activo=true&busqueda={sufijo}", headers=cabeceras).get_json()
    assert activos["total_resultados"] == 0


def test_cliente_y_empleado_no_administran_catalogo(cliente_http, sesion_con_rol, categoria):
    for rol in ("cliente", "empleado"):
        cabeceras, _ = sesion_con_rol(rol)
        assert cliente_http.get("/api/admin/productos", headers=cabeceras).status_code == 403
        assert cliente_http.patch(f"/api/admin/categorias/{categoria['id_categoria']}", headers=cabeceras,
                                  json={"activo": False}).status_code == 403
        assert cliente_http.post("/api/admin/productos", headers=cabeceras, json={}).status_code == 403


def test_precio_se_guarda_sin_perder_precision(cliente_http, conn, admin, categoria, sufijo):
    cabeceras, _ = admin
    producto = _crear_producto(cliente_http, cabeceras, categoria["id_categoria"], sufijo,
                               precio="999999999999.99").get_json()["producto"]
    assert conn.execute("SELECT precio FROM producto WHERE id_producto = %s",
                        (producto["id_producto"],)).fetchone()["precio"] == Decimal("999999999999.99")
