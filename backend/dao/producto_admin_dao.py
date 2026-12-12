# Consultas SQL de administración de productos y variantes (RF-22 a RF-28).
#
# Reglas DAO: conexión como primer argumento, SQL parametrizado, sin commit ni
# rollback. A diferencia del catálogo (dao/producto_dao.py), estas consultas
# incluyen productos, categorías y variantes INACTIVOS.
#
# El stock NO se escribe aquí: una variante se crea con stock 0 y las
# existencias solo cambian mediante InventarioDAO (con su movimiento).
from dao.producto_dao import escapar_patron_like
from models.dinero import serializar_dinero

COLUMNAS_PRODUCTO_EDITABLES = ("id_categoria", "nombre", "referencia", "descripcion", "marca", "precio",
                               "imagen", "activo")
COLUMNAS_VARIANTE_EDITABLES = ("talla", "color", "compatibilidad", "sku", "stock_minimo", "activo")

_SELECT_PRODUCTO = """
    SELECT p.id_producto, p.id_categoria, c.nombre AS categoria, c.activo AS categoria_activa,
           p.nombre, p.referencia, p.descripcion, p.marca, p.precio, p.imagen, p.activo,
           coalesce(sum(v.stock) FILTER (WHERE v.activo), 0) AS stock_total,
           count(v.id_variante) AS cantidad_variantes,
           count(v.id_variante) FILTER (WHERE v.activo) AS cantidad_variantes_activas,
           count(v.id_variante) FILTER (WHERE v.activo AND v.stock < v.stock_minimo) AS variantes_bajo_stock
    FROM producto p
    JOIN categoria c ON c.id_categoria = p.id_categoria
    LEFT JOIN variante_producto v ON v.id_producto = p.id_producto
"""
_GROUP_BY = " GROUP BY p.id_producto, c.nombre, c.activo"

_COLUMNAS_VARIANTE = "id_variante, id_producto, talla, color, compatibilidad, sku, stock, stock_minimo, activo"


def _producto(fila):
    return {
        "id_producto": fila["id_producto"],
        "id_categoria": fila["id_categoria"],
        "categoria": fila["categoria"],
        "categoria_activa": fila["categoria_activa"],
        "nombre": fila["nombre"],
        "referencia": fila["referencia"],
        "descripcion": fila["descripcion"],
        "marca": fila["marca"],
        "precio": serializar_dinero(fila["precio"]),
        "imagen": fila["imagen"],
        "activo": fila["activo"],
        "stock_total": int(fila["stock_total"]),
        "cantidad_variantes": fila["cantidad_variantes"],
        "cantidad_variantes_activas": fila["cantidad_variantes_activas"],
        "variantes_bajo_stock": fila["variantes_bajo_stock"],
        # Visible en el catálogo: producto y categoría activos con alguna variante activa.
        "visible_en_catalogo": bool(fila["activo"] and fila["categoria_activa"]
                                    and fila["cantidad_variantes_activas"] > 0),
    }


def _variante(fila):
    return {
        "id_variante": fila["id_variante"],
        "id_producto": fila["id_producto"],
        "talla": fila["talla"],
        "color": fila["color"],
        "compatibilidad": fila["compatibilidad"],
        "sku": fila["sku"],
        "stock": fila["stock"],
        "stock_minimo": fila["stock_minimo"],
        "bajo_stock": fila["stock"] < fila["stock_minimo"],
        "activo": fila["activo"],
    }


def _filtros(busqueda, id_categoria, activo):
    condiciones = ["TRUE"]
    params = []
    if busqueda:
        termino = f"%{escapar_patron_like(busqueda)}%"
        condiciones.append("(p.nombre ILIKE %s ESCAPE '\\' OR p.referencia ILIKE %s ESCAPE '\\')")
        params.extend([termino, termino])
    if id_categoria is not None:
        condiciones.append("p.id_categoria = %s")
        params.append(id_categoria)
    if activo is not None:
        condiciones.append("p.activo = %s")
        params.append(activo)
    return " AND ".join(condiciones), params


class ProductoAdminDAO:
    # ------------------------------------------------------------------
    # Productos
    # ------------------------------------------------------------------
    @staticmethod
    def contar(conn, busqueda=None, id_categoria=None, activo=None):
        condiciones, params = _filtros(busqueda, id_categoria, activo)
        with conn.cursor() as cur:
            cur.execute(f"SELECT count(*) AS total FROM producto p WHERE {condiciones};", params)
            return cur.fetchone()["total"]

    @staticmethod
    def listar(conn, busqueda=None, id_categoria=None, activo=None, limite=50, desplazamiento=0):
        condiciones, params = _filtros(busqueda, id_categoria, activo)
        with conn.cursor() as cur:
            cur.execute(_SELECT_PRODUCTO + f" WHERE {condiciones}" + _GROUP_BY +
                        " ORDER BY p.id_producto DESC LIMIT %s OFFSET %s;", [*params, limite, desplazamiento])
            return [_producto(f) for f in cur.fetchall()]

    @staticmethod
    def obtener(conn, id_producto):
        """Producto (activo o no) con TODAS sus variantes, o None."""
        with conn.cursor() as cur:
            cur.execute(_SELECT_PRODUCTO + " WHERE p.id_producto = %s" + _GROUP_BY + ";", (id_producto,))
            fila = cur.fetchone()
            if fila is None:
                return None
            cur.execute(f"SELECT {_COLUMNAS_VARIANTE} FROM variante_producto WHERE id_producto = %s "
                        "ORDER BY id_variante;", (id_producto,))
            variantes = [_variante(v) for v in cur.fetchall()]
        return {**_producto(fila), "variantes": variantes}

    @staticmethod
    def bloquear(conn, id_producto):
        """Bloquea la fila del producto; True si existe."""
        with conn.cursor() as cur:
            cur.execute("SELECT id_producto FROM producto WHERE id_producto = %s FOR NO KEY UPDATE;", (id_producto,))
            return cur.fetchone() is not None

    @staticmethod
    def crear(conn, datos):
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO producto (id_categoria, nombre, referencia, descripcion, marca, precio, imagen, activo)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id_producto;
                """,
                (datos["id_categoria"], datos["nombre"], datos["referencia"], datos.get("descripcion"),
                 datos.get("marca"), datos["precio"], datos.get("imagen"), datos.get("activo", True)),
            )
            return cur.fetchone()["id_producto"]

    @staticmethod
    def actualizar(conn, id_producto, cambios):
        columnas = [c for c in COLUMNAS_PRODUCTO_EDITABLES if c in cambios]
        if not columnas:
            return True
        asignaciones = ", ".join(f"{c} = %s" for c in columnas)
        with conn.cursor() as cur:
            cur.execute(f"UPDATE producto SET {asignaciones} WHERE id_producto = %s RETURNING id_producto;",
                        (*[cambios[c] for c in columnas], id_producto))
            return cur.fetchone() is not None

    @staticmethod
    def existe_referencia(conn, referencia, excluir_id=None):
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM producto WHERE referencia = %s AND id_producto <> %s;",
                        (referencia, excluir_id or 0))
            return cur.fetchone() is not None

    @staticmethod
    def categoria_existe(conn, id_categoria):
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM categoria WHERE id_categoria = %s;", (id_categoria,))
            return cur.fetchone() is not None

    # ------------------------------------------------------------------
    # Variantes (RF-27)
    # ------------------------------------------------------------------
    @staticmethod
    def obtener_variante(conn, id_variante, bloquear=False):
        sql = f"SELECT {_COLUMNAS_VARIANTE} FROM variante_producto WHERE id_variante = %s"
        if bloquear:
            sql += " FOR NO KEY UPDATE"
        with conn.cursor() as cur:
            cur.execute(sql + ";", (id_variante,))
            fila = cur.fetchone()
        return _variante(fila) if fila else None

    @staticmethod
    def crear_variante(conn, id_producto, datos):
        """Inserta la variante con stock 0 (el stock inicial se registra como movimiento)."""
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO variante_producto (id_producto, talla, color, compatibilidad, sku, stock, stock_minimo, activo)
                VALUES (%s, %s, %s, %s, %s, 0, %s, %s) RETURNING id_variante;
                """,
                (id_producto, datos.get("talla"), datos.get("color"), datos.get("compatibilidad"), datos["sku"],
                 datos.get("stock_minimo", 5), datos.get("activo", True)),
            )
            return cur.fetchone()["id_variante"]

    @staticmethod
    def actualizar_variante(conn, id_variante, cambios):
        columnas = [c for c in COLUMNAS_VARIANTE_EDITABLES if c in cambios]
        if not columnas:
            return True
        asignaciones = ", ".join(f"{c} = %s" for c in columnas)
        with conn.cursor() as cur:
            cur.execute(f"UPDATE variante_producto SET {asignaciones} WHERE id_variante = %s RETURNING id_variante;",
                        (*[cambios[c] for c in columnas], id_variante))
            return cur.fetchone() is not None

    @staticmethod
    def existe_sku(conn, sku, excluir_id=None):
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM variante_producto WHERE sku = %s AND id_variante <> %s;",
                        (sku, excluir_id or 0))
            return cur.fetchone() is not None
