# Consultas SQL de pedido y detalle_pedido (RF-16 a RF-21, RF-32, RF-33).
#
# Reglas DAO: conexión como primer argumento, SQL parametrizado, sin commit ni
# rollback. El servicio de pedidos abre UNA transacción y pasa la misma
# conexión a este DAO, a CarritoDAO, DireccionDAO e InventarioDAO.
# id_pedido e id_detalle los genera PostgreSQL (GENERATED ALWAYS AS IDENTITY).
from dao.producto_dao import escapar_patron_like
from models.dinero import serializar_dinero
from models.pedido import DetallePedido, Pedido

_COLUMNAS_PEDIDO = """
    id_pedido, id_usuario, id_direccion, fecha, estado, subtotal, total, observaciones,
    departamento_entrega, municipio_entrega, direccion_entrega, complemento_entrega,
    codigo_postal_entrega, fecha_actualizacion, id_usuario_actualizacion
"""

# Resumen de un pedido para listados: importes guardados y conteo de líneas.
_SELECT_RESUMEN = """
    SELECT p.id_pedido, p.fecha, p.estado, p.fecha_actualizacion, p.subtotal, p.total,
           p.municipio_entrega, p.departamento_entrega,
           (SELECT count(*) FROM detalle_pedido d WHERE d.id_pedido = p.id_pedido AND d.activo) AS cantidad_items,
           (SELECT coalesce(sum(d.cantidad), 0) FROM detalle_pedido d
             WHERE d.id_pedido = p.id_pedido AND d.activo) AS cantidad_unidades
"""

# Rango de fechas inclusive, interpretado en la hora de Colombia.
FILTRO_RANGO_FECHA = (
    "p.fecha >= (%s::date)::timestamp AT TIME ZONE 'America/Bogota' "
    "AND p.fecha < ((%s::date) + 1)::timestamp AT TIME ZONE 'America/Bogota'"
)


def _filtros_gestion(estado, desde, hasta, busqueda):
    condiciones = ["p.activo"]
    params = []
    if estado:
        condiciones.append("p.estado = %s")
        params.append(estado)
    if desde and hasta:
        condiciones.append(FILTRO_RANGO_FECHA)
        params.extend([desde, hasta])
    if busqueda:
        termino = f"%{escapar_patron_like(busqueda)}%"
        filtro = ("(u.correo ILIKE %s ESCAPE '\\' OR (u.nombre || ' ' || u.apellido) ILIKE %s ESCAPE '\\'")
        params.extend([termino, termino])
        if busqueda.isdigit() and int(busqueda) <= 2_147_483_647:
            filtro += " OR p.id_pedido = %s"
            params.append(int(busqueda))
        condiciones.append(filtro + ")")
    return " AND ".join(condiciones), params


def _cliente(fila):
    return {
        "id_usuario": fila["id_usuario"],
        "nombre": fila["cliente_nombre"],
        "apellido": fila["cliente_apellido"],
        "correo": fila["cliente_correo"],
        "telefono": fila.get("cliente_telefono"),
    }


def _resumen(fila, con_cliente=False):
    datos = {
        "id_pedido": fila["id_pedido"],
        "fecha": fila["fecha"].isoformat(),
        "estado": fila["estado"],
        "fecha_actualizacion": fila["fecha_actualizacion"].isoformat(),
        "municipio_entrega": fila["municipio_entrega"],
        "departamento_entrega": fila["departamento_entrega"],
        "cantidad_items": fila["cantidad_items"],
        "cantidad_unidades": int(fila["cantidad_unidades"]),
        "subtotal": serializar_dinero(fila["subtotal"]),
        "total": serializar_dinero(fila["total"]),
    }
    if con_cliente:
        datos["cliente"] = _cliente(fila)
    return datos


class PedidoDAO:
    @staticmethod
    def crear(conn, id_usuario, direccion, subtotal, total, observaciones):
        """Inserta el pedido en estado 'pendiente' con la COPIA de la dirección.

        `direccion` es un models.direccion.Direccion activa del mismo usuario
        (la FK compuesta fk_pedido_direccion_usuario también lo exige).
        Devuelve el id_pedido generado.
        """
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pedido (id_usuario, id_direccion, subtotal, total, observaciones,
                                    departamento_entrega, municipio_entrega, direccion_entrega,
                                    complemento_entrega, codigo_postal_entrega)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id_pedido;
                """,
                (id_usuario, direccion.id_direccion, subtotal, total, observaciones,
                 direccion.departamento, direccion.municipio, direccion.direccion,
                 direccion.complemento, direccion.codigo_postal),
            )
            return cur.fetchone()["id_pedido"]

    @staticmethod
    def insertar_detalle(conn, id_pedido, id_producto, id_variante, cantidad, precio_unitario):
        """Inserta una línea con el precio vigente copiado. subtotal lo calcula
        PostgreSQL (columna generada cantidad * precio_unitario) y se devuelve."""
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO detalle_pedido (id_pedido, id_producto, id_variante, cantidad, precio_unitario)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id_detalle, subtotal;
                """,
                (id_pedido, id_producto, id_variante, cantidad, precio_unitario),
            )
            return cur.fetchone()

    @staticmethod
    def obtener_de_usuario(conn, id_pedido, id_usuario):
        """Pedido activo del usuario con sus líneas, o None si no existe o es ajeno."""
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT {_COLUMNAS_PEDIDO} FROM pedido WHERE id_pedido = %s AND id_usuario = %s AND activo;",
                (id_pedido, id_usuario),
            )
            fila = cur.fetchone()
        if fila is None:
            return None
        return Pedido.desde_fila(fila, detalles=PedidoDAO.listar_detalles(conn, id_pedido))

    @staticmethod
    def listar_detalles(conn, id_pedido):
        """Líneas del pedido con importes históricos y la descripción ACTUAL del
        producto/variante (aunque estén inactivos)."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT d.id_detalle, d.id_producto, d.id_variante, d.cantidad, d.precio_unitario, d.subtotal,
                       p.nombre, p.referencia, p.imagen, v.sku, v.talla, v.color, v.compatibilidad
                FROM detalle_pedido d
                JOIN producto p          ON p.id_producto = d.id_producto
                JOIN variante_producto v ON v.id_variante = d.id_variante
                WHERE d.id_pedido = %s AND d.activo
                ORDER BY d.id_detalle;
                """,
                (id_pedido,),
            )
            return [DetallePedido.desde_fila(f) for f in cur.fetchall()]

    # ------------------------------------------------------------------
    # RF-20 / RF-21: historial y estado de los pedidos propios
    # ------------------------------------------------------------------
    @staticmethod
    def contar_de_usuario(conn, id_usuario, estado=None):
        sql = "SELECT count(*) AS total FROM pedido p WHERE p.id_usuario = %s AND p.activo"
        params = [id_usuario]
        if estado:
            sql += " AND p.estado = %s"
            params.append(estado)
        with conn.cursor() as cur:
            cur.execute(sql + ";", params)
            return cur.fetchone()["total"]

    @staticmethod
    def listar_de_usuario(conn, id_usuario, estado, limite, desplazamiento):
        """Pedidos propios, más recientes primero (índice ix_pedido_id_usuario_fecha)."""
        sql = _SELECT_RESUMEN + " FROM pedido p WHERE p.id_usuario = %s AND p.activo"
        params = [id_usuario]
        if estado:
            sql += " AND p.estado = %s"
            params.append(estado)
        sql += " ORDER BY p.fecha DESC, p.id_pedido DESC LIMIT %s OFFSET %s;"
        params.extend([limite, desplazamiento])
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return [_resumen(f) for f in cur.fetchall()]

    # ------------------------------------------------------------------
    # RF-32 / RF-33: gestión de pedidos (empleado y administrador)
    # ------------------------------------------------------------------
    @staticmethod
    def contar_gestion(conn, estado=None, desde=None, hasta=None, busqueda=None):
        condiciones, params = _filtros_gestion(estado, desde, hasta, busqueda)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS total FROM pedido p JOIN usuario u ON u.id_usuario = p.id_usuario "
                        f"WHERE {condiciones};", params)
            return cur.fetchone()["total"]

    @staticmethod
    def listar_gestion(conn, estado=None, desde=None, hasta=None, busqueda=None,
                       limite=50, desplazamiento=0, orden_ascendente=False):
        condiciones, params = _filtros_gestion(estado, desde, hasta, busqueda)
        orden = "ASC" if orden_ascendente else "DESC"
        sql = (_SELECT_RESUMEN + """, p.id_usuario, u.nombre AS cliente_nombre, u.apellido AS cliente_apellido,
                   u.correo AS cliente_correo, u.telefono AS cliente_telefono
            FROM pedido p JOIN usuario u ON u.id_usuario = p.id_usuario
            WHERE """ + condiciones + f" ORDER BY p.fecha {orden}, p.id_pedido {orden} LIMIT %s OFFSET %s;")
        with conn.cursor() as cur:
            cur.execute(sql, [*params, limite, desplazamiento])
            return [_resumen(f, con_cliente=True) for f in cur.fetchall()]

    @staticmethod
    def obtener(conn, id_pedido, bloquear=False):
        """Pedido activo (de cualquier cliente) con líneas y datos del cliente, o None.

        bloquear=True: FOR NO KEY UPDATE sobre la fila del pedido, para que dos
        cambios de estado simultáneos se serialicen.
        """
        sql = f"""
            SELECT {', '.join('p.' + c.strip() for c in _COLUMNAS_PEDIDO.split(','))},
                   u.nombre AS cliente_nombre, u.apellido AS cliente_apellido,
                   u.correo AS cliente_correo, u.telefono AS cliente_telefono
            FROM pedido p JOIN usuario u ON u.id_usuario = p.id_usuario
            WHERE p.id_pedido = %s AND p.activo
        """
        if bloquear:
            sql += " FOR NO KEY UPDATE OF p"
        with conn.cursor() as cur:
            cur.execute(sql + ";", (id_pedido,))
            fila = cur.fetchone()
        if fila is None:
            return None
        cliente = _cliente(fila)
        datos = {k: v for k, v in fila.items() if not k.startswith("cliente_")}
        return Pedido.desde_fila(datos, detalles=PedidoDAO.listar_detalles(conn, id_pedido), cliente=cliente)

    @staticmethod
    def cambiar_estado(conn, id_pedido, estados_esperados, nuevo_estado, id_usuario_responsable):
        """Transición condicional: solo cambia si el estado actual está en
        `estados_esperados`.

        Devuelve True si se aplicó. Registra el responsable y la fecha
        (ck_pedido_responsable_cambio exige el responsable fuera de 'pendiente').
        """
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE pedido
                   SET estado = %s, fecha_actualizacion = CURRENT_TIMESTAMP, id_usuario_actualizacion = %s
                 WHERE id_pedido = %s AND activo AND estado = ANY(%s)
                RETURNING id_pedido;
                """,
                (nuevo_estado, id_usuario_responsable, id_pedido, list(estados_esperados)),
            )
            return cur.fetchone() is not None
