"""Pruebas unitarias: autenticación y autorización por rol de los módulos de
administración, inventario, gestión de pedidos y reportes (sin base de datos).

Sin token -> 401; rol insuficiente -> 403. Con el rol correcto la petición
supera la autorización y llega a la validación (400) o a la base de datos,
que en "testing" no está configurada (503): ninguno de los dos es 401/403.
"""
import pytest

# (método, ruta, cuerpo, roles permitidos)
ADMIN = ("administrador",)
GESTION = ("empleado", "administrador")
CLIENTE = ("cliente", "administrador")

ENDPOINTS = [
    ("get", "/api/admin/categorias", None, ADMIN),
    ("post", "/api/admin/categorias", {"nombre": "X"}, ADMIN),
    ("get", "/api/admin/categorias/1", None, ADMIN),
    ("patch", "/api/admin/categorias/1", {"activo": False}, ADMIN),
    ("get", "/api/admin/productos", None, ADMIN),
    ("post", "/api/admin/productos", {}, ADMIN),
    ("get", "/api/admin/productos/1", None, ADMIN),
    ("patch", "/api/admin/productos/1", {"precio": "1"}, ADMIN),
    ("post", "/api/admin/productos/1/variantes", {"sku": "A"}, ADMIN),
    ("patch", "/api/admin/variantes/1", {"activo": False}, ADMIN),
    ("get", "/api/admin/usuarios", None, ADMIN),
    ("post", "/api/admin/usuarios", {}, ADMIN),
    ("get", "/api/admin/usuarios/1", None, ADMIN),
    ("patch", "/api/admin/usuarios/9", {"activo": False}, ADMIN),
    ("get", "/api/admin/direcciones", None, ADMIN),
    ("get", "/api/admin/direcciones/1", None, ADMIN),
    ("patch", "/api/admin/direcciones/1", {"activo": False}, ADMIN),
    ("post", "/api/admin/usuarios/1/direcciones", {}, ADMIN),
    ("get", "/api/admin/carritos", None, ADMIN),
    ("get", "/api/admin/carritos/1", None, ADMIN),
    ("patch", "/api/admin/carritos/1", {"activo": False}, ADMIN),
    ("get", "/api/admin/detalles-carrito", None, ADMIN),
    ("get", "/api/admin/detalles-carrito/1", None, ADMIN),
    ("get", "/api/admin/detalles-pedido", None, ADMIN),
    ("get", "/api/admin/detalles-pedido/1", None, ADMIN),
    ("patch", "/api/gestion/pedidos/1/archivo", {"activo": False}, ADMIN),
    ("patch", "/api/inventario/movimientos/1", {"activo": False}, ADMIN),
    ("get", "/api/reportes/resumen-pedidos", None, ADMIN),
    ("get", "/api/reportes/pedidos-por-estado", None, ADMIN),
    ("get", "/api/reportes/ventas", None, ADMIN),
    ("get", "/api/reportes/productos-mas-vendidos", None, ADMIN),
    ("get", "/api/reportes/ventas-por-categoria", None, ADMIN),
    ("get", "/api/reportes/clientes-frecuentes", None, ADMIN),
    ("get", "/api/reportes/inventario", None, ADMIN),
    ("get", "/api/reportes/movimientos-inventario", None, ADMIN),
    ("get", "/api/reportes/ventas/pdf", None, ADMIN),
    ("post", "/api/reportes/enviar", {"tipo": "ventas"}, ADMIN),
    ("get", "/api/inventario", None, GESTION),
    ("get", "/api/inventario/stock-bajo", None, GESTION),
    ("get", "/api/inventario/variantes/1", None, GESTION),
    ("get", "/api/inventario/movimientos", None, GESTION),
    ("post", "/api/inventario/movimientos", {}, GESTION),
    ("get", "/api/inventario/movimientos/1", None, GESTION),
    ("patch", "/api/gestion/pedidos/1", {"observaciones": "x"}, GESTION),
    ("get", "/api/gestion/pedidos", None, GESTION),
    ("get", "/api/gestion/pedidos/1", None, GESTION),
    ("patch", "/api/gestion/pedidos/1/estado", {"estado": "confirmado"}, GESTION),
    ("get", "/api/pedidos", None, CLIENTE),
]


def _llamar(client, metodo, ruta, cuerpo, cabeceras=None):
    kwargs = {"headers": cabeceras or {}}
    if cuerpo is not None:
        kwargs["json"] = cuerpo
    return getattr(client, metodo)(ruta, **kwargs)


@pytest.mark.parametrize("metodo, ruta, cuerpo, _roles", ENDPOINTS)
def test_sin_autenticacion_401(client, metodo, ruta, cuerpo, _roles):
    respuesta = _llamar(client, metodo, ruta, cuerpo)
    assert respuesta.status_code == 401
    assert respuesta.get_json()["error"]["codigo"] == "no_autenticado"


@pytest.mark.parametrize("metodo, ruta, cuerpo, roles", ENDPOINTS)
@pytest.mark.parametrize("rol", ["cliente", "empleado", "administrador"])
def test_autorizacion_por_rol(client, cabeceras, metodo, ruta, cuerpo, roles, rol):
    respuesta = _llamar(client, metodo, ruta, cuerpo, cabeceras[rol])
    if rol in roles:
        assert respuesta.status_code not in (401, 403), respuesta.get_json()
    else:
        assert respuesta.status_code == 403
        assert respuesta.get_json()["error"]["codigo"] == "acceso_denegado"


def test_token_alterado_401(client, cabeceras):
    token = cabeceras["administrador"]["Authorization"] + "x"
    assert client.get("/api/reportes/inventario", headers={"Authorization": token}).status_code == 401


def test_el_rol_del_token_no_se_usa_para_autorizar(app, client, usuarios_autenticables):
    """Un token que dice 'administrador' para un usuario que en la BD es cliente -> 403."""
    from tests.conftest import cabecera_bearer, crear_token
    falso = cabecera_bearer(crear_token(app, 1, rol="administrador"))
    assert client.get("/api/reportes/inventario", headers=falso).status_code == 403
