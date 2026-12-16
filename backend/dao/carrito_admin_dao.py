# Consultas SQL administrativas de carrito y detalle_carrito: listado general,
# consulta por PK y archivado lógico. Solo para el administrador.
#
# Reglas DAO: conexión como primer argumento, SQL parametrizado, sin commit ni
# rollback. Las operaciones del cliente sobre su carrito están en carrito_dao.py.
from dao.producto_dao import escapar_patron_like

_SELECT_CARRITOS = """
    SELECT c.id_carrito, c.id_usuario, c.estado, c.fecha_creacion, c.activo,
           u.nombre, u.apellido, u.correo,
           (SELECT count(*) FROM detalle_carrito d WHERE d.id_carrito = c.id_carrito AND d.activo) AS cantidad_items,
           (SELECT coalesce(sum(d.cantidad), 0) FROM detalle_carrito d
             WHERE d.id_carrito = c.id_carrito AND d.activo) AS cantidad_unidades
    FROM carrito c JOIN usuario u ON u.id_usuario = c.id_usuario
"""

_SELECT_DETALLES = """
    SELECT d.id_detalle_carrito, d.id_carrito, d.id_producto, d.id_variante, d.cantidad, d.activo,
           c.estado AS estado_carrito, p.nombre, p.referencia, v.sku, v.talla, v.color, v.compatibilidad
    FROM detalle_carrito d
    JOIN carrito c           ON c.id_carrito = d.id_carrito
    JOIN producto p          ON p.id_producto = d.id_producto
    JOIN variante_producto v ON v.id_variante = d.id_variante
"""


def _filtros(estado, activo, busqueda):
    condiciones, params = ["TRUE"], []
    if estado:
        condiciones.append("c.estado = %s")
        params.append(estado)
    if activo is not None:
        condiciones.append("c.activo = %s")
        params.append(activo)
    if busqueda:
        termino = f"%{escapar_patron_like(busqueda)}%"
        condiciones.append("(u.correo ILIKE %s ESCAPE '\\' OR (u.nombre || ' ' || u.apellido) ILIKE %s ESCAPE '\\')")
        params.extend([termino, termino])
    return " AND ".join(condiciones), params


def _filtros_detalles(id_carrito, activo):
    condiciones, params = ["TRUE"], []
    if id_carrito is not None:
        condiciones.append("d.id_carrito = %s")
        params.append(id_carrito)
    if activo is not None:
        condiciones.append("d.activo = %s")
        params.append(activo)
    return " AND ".join(condiciones), params


def _carrito(fila):
    return {
        "id_carrito": fila["id_carrito"],
        "estado": fila["estado"],
        "fecha_creacion": fila["fecha_creacion"].isoformat(),
        "activo": fila["activo"],
        "cantidad_items": fila["cantidad_items"],
        "cantidad_unidades": int(fila["cantidad_unidades"]),
        "usuario": {"id_usuario": fila["id_usuario"], "nombre": fila["nombre"], "apellido": fila["apellido"],
                    "correo": fila["correo"]},
    }


class CarritoAdminDAO:
    @staticmethod
    def contar(conn, estado=None, activo=None, busqueda=None):
        condiciones, params = _filtros(estado, activo, busqueda)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS total FROM carrito c JOIN usuario u ON u.id_usuario = c.id_usuario "
                        f"WHERE {condiciones};", params)
            return cur.fetchone()["total"]

    @staticmethod
    def listar(conn, estado=None, activo=None, busqueda=None, limite=50, desplazamiento=0):
        condiciones, params = _filtros(estado, activo, busqueda)
        with conn.cursor() as cur:
            cur.execute(_SELECT_CARRITOS + f" WHERE {condiciones} ORDER BY c.id_carrito DESC LIMIT %s OFFSET %s;",
                        [*params, limite, desplazamiento])
            return [_carrito(f) for f in cur.fetchall()]

    @staticmethod
    def obtener(conn, id_carrito):
        with conn.cursor() as cur:
            cur.execute(_SELECT_CARRITOS + " WHERE c.id_carrito = %s;", (id_carrito,))
            fila = cur.fetchone()
        return _carrito(fila) if fila else None

    @staticmethod
    def cambiar_activo(conn, id_carrito, activo):
        """Archiva o restaura un carrito que NO esté abierto. True si se aplicó."""
        with conn.cursor() as cur:
            cur.execute("UPDATE carrito SET activo = %s WHERE id_carrito = %s AND estado <> 'abierto' "
                        "RETURNING id_carrito;", (activo, id_carrito))
            return cur.fetchone() is not None

    @staticmethod
    def contar_detalles(conn, id_carrito=None, activo=None):
        condiciones, params = _filtros_detalles(id_carrito, activo)
        with conn.cursor() as cur:
            cur.execute(f"SELECT count(*) AS total FROM detalle_carrito d WHERE {condiciones};", params)
            return cur.fetchone()["total"]

    @staticmethod
    def listar_detalles(conn, id_carrito=None, activo=None, limite=50, desplazamiento=0):
        """Líneas activas y retiradas. limite=None: todas (las de un solo carrito)."""
        condiciones, params = _filtros_detalles(id_carrito, activo)
        with conn.cursor() as cur:
            cur.execute(_SELECT_DETALLES + f" WHERE {condiciones} ORDER BY d.id_detalle_carrito DESC "
                        "LIMIT %s OFFSET %s;", [*params, limite, desplazamiento])
            return [dict(f) for f in cur.fetchall()]

    @staticmethod
    def obtener_detalle(conn, id_detalle_carrito):
        with conn.cursor() as cur:
            cur.execute(_SELECT_DETALLES + " WHERE d.id_detalle_carrito = %s;", (id_detalle_carrito,))
            fila = cur.fetchone()
        return dict(fila) if fila else None
