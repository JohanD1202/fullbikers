# Actualización de existencias (variante_producto.stock) y bitácora
# movimiento_inventario. Ver database/README.md §8.
#
# Reglas:
#   * El stock SOLO cambia aquí y SIEMPRE junto con su movimiento, en la
#     transacción del servicio que llama (sin commit ni rollback).
#   * stock_anterior/stock_nuevo salen del propio UPDATE ... RETURNING, nunca de
#     un SELECT previo.
#   * Varias variantes en una transacción: procesarlas en orden ascendente de
#     id_variante para evitar interbloqueos.
#
# Métodos: salida por pedido (RF-16 a RF-19), movimientos manuales (RF-29 a
# RF-31), entrada por cancelación de pedido (RF-33), existencias, stock bajo
# (RF-34) y kárdex de movimientos.
from dao.producto_dao import escapar_patron_like

TIPOS_MOVIMIENTO = ("entrada", "salida", "ajuste")

_SELECT_EXISTENCIAS = """
    SELECT v.id_variante, v.id_producto, v.sku, v.talla, v.color, v.compatibilidad,
           v.stock, v.stock_minimo, v.activo AS variante_activa,
           p.nombre, p.referencia, p.activo AS producto_activo, p.precio,
           c.id_categoria, c.nombre AS categoria, c.activo AS categoria_activa,
           (v.stock < v.stock_minimo) AS bajo_stock
    FROM variante_producto v
    JOIN producto p  ON p.id_producto = v.id_producto
    JOIN categoria c ON c.id_categoria = p.id_categoria
"""

_SELECT_MOVIMIENTOS = """
    SELECT m.id_movimiento, m.id_variante, m.id_usuario, m.id_pedido, m.tipo, m.cantidad,
           m.stock_anterior, m.stock_nuevo, m.fecha, m.motivo, m.activo,
           v.sku, v.talla, v.color, v.compatibilidad, p.id_producto, p.nombre AS producto, p.referencia,
           u.nombre || ' ' || u.apellido AS usuario, u.rol AS rol_usuario
    FROM movimiento_inventario m
    JOIN variante_producto v ON v.id_variante = m.id_variante
    JOIN producto p          ON p.id_producto = v.id_producto
    JOIN usuario u           ON u.id_usuario = m.id_usuario
"""


def _filtros_existencias(busqueda, id_categoria, solo_bajo_stock, incluir_inactivas):
    condiciones = ["TRUE"]
    params = []
    if not incluir_inactivas or solo_bajo_stock:
        # Stock bajo (RF-34): variantes vendibles por debajo de su umbral.
        condiciones.append("v.activo AND p.activo")
    if solo_bajo_stock:
        condiciones.append("v.stock < v.stock_minimo")
    if id_categoria is not None:
        condiciones.append("p.id_categoria = %s")
        params.append(id_categoria)
    if busqueda:
        termino = f"%{escapar_patron_like(busqueda)}%"
        condiciones.append("(p.nombre ILIKE %s ESCAPE '\\' OR p.referencia ILIKE %s ESCAPE '\\' "
                           "OR v.sku ILIKE %s ESCAPE '\\')")
        params.extend([termino, termino, termino])
    return " AND ".join(condiciones), params


def _filtros_movimientos(id_variante, tipo, desde, hasta, id_pedido, busqueda=None):
    condiciones = ["TRUE"]
    params = []
    if id_variante is not None:
        condiciones.append("m.id_variante = %s")
        params.append(id_variante)
    if tipo:
        condiciones.append("m.tipo = %s")
        params.append(tipo)
    if id_pedido is not None:
        condiciones.append("m.id_pedido = %s")
        params.append(id_pedido)
    if desde and hasta:
        condiciones.append("m.fecha >= (%s::date)::timestamp AT TIME ZONE 'America/Bogota' "
                           "AND m.fecha < ((%s::date) + 1)::timestamp AT TIME ZONE 'America/Bogota'")
        params.extend([desde, hasta])
    if busqueda:
        termino = f"%{escapar_patron_like(busqueda)}%"
        condiciones.append("(p.nombre ILIKE %s ESCAPE '\\' OR p.referencia ILIKE %s ESCAPE '\\' "
                           "OR v.sku ILIKE %s ESCAPE '\\')")
        params.extend([termino, termino, termino])
    return " AND ".join(condiciones), params


def _existencia(fila):
    return {
        "id_variante": fila["id_variante"],
        "id_producto": fila["id_producto"],
        "nombre": fila["nombre"],
        "referencia": fila["referencia"],
        "categoria": fila["categoria"],
        "id_categoria": fila["id_categoria"],
        "sku": fila["sku"],
        "talla": fila["talla"],
        "color": fila["color"],
        "compatibilidad": fila["compatibilidad"],
        "stock": fila["stock"],
        "stock_minimo": fila["stock_minimo"],
        "bajo_stock": fila["bajo_stock"],
        "faltante": max(fila["stock_minimo"] - fila["stock"], 0),
        "variante_activa": fila["variante_activa"],
        "producto_activo": fila["producto_activo"],
        "categoria_activa": fila["categoria_activa"],
    }


def _movimiento(fila):
    return {
        "id_movimiento": fila["id_movimiento"],
        "fecha": fila["fecha"].isoformat(),
        "tipo": fila["tipo"],
        "cantidad": fila["cantidad"],
        "stock_anterior": fila["stock_anterior"],
        "stock_nuevo": fila["stock_nuevo"],
        "motivo": fila["motivo"],
        "activo": fila["activo"],
        "id_pedido": fila["id_pedido"],
        "id_variante": fila["id_variante"],
        "sku": fila["sku"],
        "talla": fila["talla"],
        "color": fila["color"],
        "compatibilidad": fila["compatibilidad"],
        "id_producto": fila["id_producto"],
        "producto": fila["producto"],
        "referencia": fila["referencia"],
        "usuario": {"id_usuario": fila["id_usuario"], "nombre": fila["usuario"], "rol": fila["rol_usuario"]},
    }


class InventarioDAO:
    @staticmethod
    def bloquear_variantes(conn, ids_variante):
        """Bloquea las variantes (FOR NO KEY UPDATE) en orden ascendente de id.

        Tras este bloqueo, ninguna otra transacción puede cambiar su stock ni su
        estado hasta el COMMIT/ROLLBACK, de modo que las lecturas posteriores en
        la misma transacción son definitivas.
        """
        if not ids_variante:
            return
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id_variante FROM variante_producto WHERE id_variante = ANY(%s) "
                "ORDER BY id_variante FOR NO KEY UPDATE;",
                (sorted(ids_variante),),
            )
            cur.fetchall()

    @staticmethod
    def registrar_salida_por_pedido(conn, id_variante, cantidad, id_pedido, id_usuario, motivo):
        """Descuenta `cantidad` y registra el movimiento 'salida' del pedido.

        El UPDATE solo se aplica si la variante está activa y hay stock
        suficiente; devuelve {"stock_anterior", "stock_nuevo", "id_movimiento"}
        o None si no se pudo descontar (el servicio debe abortar la transacción).
        uq_movimiento_inventario_pedido_variante_tipo impide una segunda salida
        para el mismo pedido y variante.
        """
        with conn.cursor() as cur:
            cur.execute(
                """
                WITH upd AS (
                    UPDATE variante_producto
                       SET stock = stock - %(cantidad)s
                     WHERE id_variante = %(id_variante)s
                       AND activo
                       AND stock >= %(cantidad)s
                    RETURNING id_variante, stock + %(cantidad)s AS stock_anterior, stock AS stock_nuevo
                )
                INSERT INTO movimiento_inventario
                       (id_variante, id_usuario, id_pedido, tipo, cantidad, stock_anterior, stock_nuevo, motivo)
                SELECT id_variante, %(id_usuario)s, %(id_pedido)s, 'salida', %(cantidad)s,
                       stock_anterior, stock_nuevo, %(motivo)s
                FROM upd
                RETURNING id_movimiento, stock_anterior, stock_nuevo;
                """,
                {"cantidad": cantidad, "id_variante": id_variante, "id_usuario": id_usuario,
                 "id_pedido": id_pedido, "motivo": motivo},
            )
            return cur.fetchone()

    @staticmethod
    def registrar_entrada_por_cancelacion(conn, id_variante, cantidad, id_pedido, id_usuario, motivo):
        """Devuelve `cantidad` al stock y registra la 'entrada' del pedido cancelado.

        No exige variante activa: las unidades vuelven aunque la variante se
        haya desactivado después de la venta. uq_movimiento_inventario_pedido_variante_tipo
        impide devolver dos veces el mismo pedido y variante.
        """
        with conn.cursor() as cur:
            cur.execute(
                """
                WITH upd AS (
                    UPDATE variante_producto
                       SET stock = stock + %(cantidad)s
                     WHERE id_variante = %(id_variante)s
                    RETURNING id_variante, stock - %(cantidad)s AS stock_anterior, stock AS stock_nuevo
                )
                INSERT INTO movimiento_inventario
                       (id_variante, id_usuario, id_pedido, tipo, cantidad, stock_anterior, stock_nuevo, motivo)
                SELECT id_variante, %(id_usuario)s, %(id_pedido)s, 'entrada', %(cantidad)s,
                       stock_anterior, stock_nuevo, %(motivo)s
                FROM upd
                RETURNING id_movimiento, stock_anterior, stock_nuevo;
                """,
                {"cantidad": cantidad, "id_variante": id_variante, "id_usuario": id_usuario,
                 "id_pedido": id_pedido, "motivo": motivo},
            )
            return cur.fetchone()

    @staticmethod
    def registrar_movimiento_manual(conn, id_variante, tipo, cantidad, id_usuario, motivo):
        """Entrada, salida o ajuste manual (RF-29 a RF-31), database/README.md §8.2.

        cantidad: positiva para entrada/salida; diferencia con signo (≠ 0) para
        ajuste. El UPDATE y el INSERT van en una sola sentencia: el stock nunca
        cambia sin su movimiento. stock_anterior/stock_nuevo salen del propio
        UPDATE ... RETURNING. Devuelve el movimiento o None si el stock
        resultante sería negativo (o la variante no existe).
        """
        if tipo not in TIPOS_MOVIMIENTO:
            raise ValueError(f"Tipo de movimiento desconocido: {tipo!r}")
        delta = -cantidad if tipo == "salida" else cantidad
        with conn.cursor() as cur:
            cur.execute(
                """
                WITH upd AS (
                    UPDATE variante_producto
                       SET stock = stock + %(delta)s
                     WHERE id_variante = %(id_variante)s
                       AND stock + %(delta)s >= 0
                    RETURNING id_variante, stock - %(delta)s AS stock_anterior, stock AS stock_nuevo
                )
                INSERT INTO movimiento_inventario
                       (id_variante, id_usuario, id_pedido, tipo, cantidad, stock_anterior, stock_nuevo, motivo)
                SELECT id_variante, %(id_usuario)s, NULL, %(tipo)s, %(cantidad)s, stock_anterior, stock_nuevo, %(motivo)s
                FROM upd
                RETURNING id_movimiento;
                """,
                {"delta": delta, "id_variante": id_variante, "id_usuario": id_usuario,
                 "tipo": tipo, "cantidad": cantidad, "motivo": motivo},
            )
            fila = cur.fetchone()
        return InventarioDAO.obtener_movimiento(conn, fila["id_movimiento"]) if fila else None

    @staticmethod
    def obtener_movimiento(conn, id_movimiento):
        with conn.cursor() as cur:
            cur.execute(_SELECT_MOVIMIENTOS + " WHERE m.id_movimiento = %s;", (id_movimiento,))
            fila = cur.fetchone()
        return _movimiento(fila) if fila else None

    @staticmethod
    def cambiar_activo_movimiento(conn, id_movimiento, activo):
        """Marca administrativa (borrado lógico). No modifica el stock ni ningún
        otro dato: el rol de la API solo puede actualizar la columna activo."""
        with conn.cursor() as cur:
            cur.execute("UPDATE movimiento_inventario SET activo = %s WHERE id_movimiento = %s RETURNING id_movimiento;",
                        (activo, id_movimiento))
            return cur.fetchone() is not None

    @staticmethod
    def obtener_existencia(conn, id_variante, bloquear=False):
        """Variante con producto y categoría (activos o no), o None si no existe."""
        sql = _SELECT_EXISTENCIAS + " WHERE v.id_variante = %s"
        if bloquear:
            sql += " FOR NO KEY UPDATE OF v"
        with conn.cursor() as cur:
            cur.execute(sql + ";", (id_variante,))
            fila = cur.fetchone()
        return _existencia(fila) if fila else None

    @staticmethod
    def stock_de_variantes(conn, ids_variante):
        """{id_variante: (stock, activa)} para la verificación informativa de pedidos."""
        if not ids_variante:
            return {}
        with conn.cursor() as cur:
            cur.execute("SELECT id_variante, stock, activo FROM variante_producto WHERE id_variante = ANY(%s);",
                        (list(ids_variante),))
            return {f["id_variante"]: (f["stock"], f["activo"]) for f in cur.fetchall()}

    @staticmethod
    def contar_existencias(conn, busqueda=None, id_categoria=None, solo_bajo_stock=False, incluir_inactivas=False):
        condiciones, params = _filtros_existencias(busqueda, id_categoria, solo_bajo_stock, incluir_inactivas)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS total FROM variante_producto v "
                        "JOIN producto p ON p.id_producto = v.id_producto "
                        f"WHERE {condiciones};", params)
            return cur.fetchone()["total"]

    @staticmethod
    def listar_existencias(conn, busqueda=None, id_categoria=None, solo_bajo_stock=False,
                           incluir_inactivas=False, limite=50, desplazamiento=0):
        """Existencias actuales por variante. Con solo_bajo_stock, las más
        urgentes primero (mayor faltante respecto al umbral)."""
        condiciones, params = _filtros_existencias(busqueda, id_categoria, solo_bajo_stock, incluir_inactivas)
        orden = ("(v.stock_minimo - v.stock) DESC, v.stock ASC, v.id_variante" if solo_bajo_stock
                 else "p.nombre, v.id_variante")
        with conn.cursor() as cur:
            cur.execute(_SELECT_EXISTENCIAS + f" WHERE {condiciones} ORDER BY {orden} LIMIT %s OFFSET %s;",
                        [*params, limite, desplazamiento])
            return [_existencia(f) for f in cur.fetchall()]

    @staticmethod
    def contar_movimientos(conn, id_variante=None, tipo=None, desde=None, hasta=None, id_pedido=None,
                           busqueda=None):
        condiciones, params = _filtros_movimientos(id_variante, tipo, desde, hasta, id_pedido, busqueda)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS total FROM movimiento_inventario m "
                        "JOIN variante_producto v ON v.id_variante = m.id_variante "
                        f"JOIN producto p ON p.id_producto = v.id_producto WHERE {condiciones};", params)
            return cur.fetchone()["total"]

    @staticmethod
    def listar_movimientos(conn, id_variante=None, tipo=None, desde=None, hasta=None, id_pedido=None,
                           limite=50, desplazamiento=0, busqueda=None):
        """Kárdex: todos los movimientos (activos o no, database/README.md §9), recientes primero."""
        condiciones, params = _filtros_movimientos(id_variante, tipo, desde, hasta, id_pedido, busqueda)
        with conn.cursor() as cur:
            cur.execute(_SELECT_MOVIMIENTOS + f" WHERE {condiciones} "
                        "ORDER BY m.fecha DESC, m.id_movimiento DESC LIMIT %s OFFSET %s;",
                        [*params, limite, desplazamiento])
            return [_movimiento(f) for f in cur.fetchall()]
