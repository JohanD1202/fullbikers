# Consultas de reportes y estadísticas (RF-34, RF-35 y consultas adicionales).
#
# Reglas DAO: conexión como primer argumento, SQL parametrizado, solo lectura.
# Convenciones:
#   * Rango de fechas [desde, hasta] inclusive, en la hora de Colombia
#     (America/Bogota); las fechas se agrupan también en esa zona.
#   * "Ventas" = pedidos NO cancelados (pendiente a entregado). Los importes
#     salen de pedido.total y detalle_pedido.subtotal (históricos).
#   * Los pedidos ARCHIVADOS (activo = false, junto con sus detalles) siguen
#     contando: archivar solo los oculta de las vistas operativas y no cambia
#     la historia comercial (ventas, unidades, clientes).
#   * Las series temporales incluyen los periodos sin datos con valor 0
#     (generate_series), listas para graficar sin huecos.
#   * Nunca se inventan datos: sin registros, los totales son 0 y las listas vacías.
from models.dinero import serializar_dinero
from models.pedido import ESTADOS

ZONA = "America/Bogota"
_RANGO = (f"p.fecha >= (%(desde)s::date)::timestamp AT TIME ZONE '{ZONA}' "
          f"AND p.fecha < ((%(hasta)s::date) + 1)::timestamp AT TIME ZONE '{ZONA}'")
_RANGO_MOV = _RANGO.replace("p.fecha", "m.fecha")
_VENTA = "p.estado <> 'cancelado'"
AGRUPACIONES = {"dia": "day", "semana": "week", "mes": "month"}


def _dinero(valor):
    return serializar_dinero(valor if valor is not None else 0)


class ReporteDAO:
    @staticmethod
    def totales_pedidos(conn, desde, hasta):
        """RF-35: totales del periodo."""
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT count(*) AS total_pedidos,
                       count(*) FILTER (WHERE p.estado <> 'cancelado') AS pedidos_validos,
                       count(*) FILTER (WHERE p.estado = 'cancelado') AS pedidos_cancelados,
                       count(*) FILTER (WHERE p.estado = 'entregado') AS pedidos_entregados,
                       coalesce(sum(p.total) FILTER (WHERE p.estado <> 'cancelado'), 0) AS ventas_total,
                       coalesce(avg(p.total) FILTER (WHERE p.estado <> 'cancelado'), 0) AS ticket_promedio,
                       count(DISTINCT p.id_usuario) AS clientes_distintos
                FROM pedido p
                WHERE {_RANGO};
                """,
                {"desde": desde, "hasta": hasta},
            )
            fila = cur.fetchone()
            cur.execute(
                f"""
                SELECT coalesce(sum(d.cantidad), 0) AS unidades
                FROM detalle_pedido d JOIN pedido p ON p.id_pedido = d.id_pedido
                WHERE {_VENTA} AND {_RANGO};
                """,
                {"desde": desde, "hasta": hasta},
            )
            unidades = cur.fetchone()["unidades"]
        return {
            "total_pedidos": fila["total_pedidos"],
            "pedidos_validos": fila["pedidos_validos"],
            "pedidos_cancelados": fila["pedidos_cancelados"],
            "pedidos_entregados": fila["pedidos_entregados"],
            "ventas_total": _dinero(fila["ventas_total"]),
            "ticket_promedio": _dinero(fila["ticket_promedio"]),
            "unidades_vendidas": int(unidades),
            "clientes_distintos": fila["clientes_distintos"],
        }

    @staticmethod
    def pedidos_por_estado(conn, desde, hasta):
        """Cantidad e importe por estado; incluye los seis estados (0 si no hay)."""
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT e.estado, count(p.id_pedido) AS cantidad, coalesce(sum(p.total), 0) AS total
                FROM unnest(%(estados)s::text[]) WITH ORDINALITY AS e(estado, orden)
                LEFT JOIN pedido p ON p.estado = e.estado AND {_RANGO}
                GROUP BY e.estado, e.orden
                ORDER BY e.orden;
                """,
                {"estados": list(ESTADOS), "desde": desde, "hasta": hasta},
            )
            return [{"estado": f["estado"], "cantidad": f["cantidad"], "total": _dinero(f["total"])}
                    for f in cur.fetchall()]

    @staticmethod
    def serie_ventas(conn, desde, hasta, agrupacion="dia"):
        """Pedidos válidos e ingresos por día, semana o mes (sin huecos)."""
        unidad = AGRUPACIONES[agrupacion]
        with conn.cursor() as cur:
            cur.execute(
                f"""
                WITH periodos AS (
                    SELECT generate_series(date_trunc('{unidad}', %(desde)s::date::timestamp),
                                           date_trunc('{unidad}', %(hasta)s::date::timestamp),
                                           interval '1 {unidad}') AS periodo
                ),
                ventas AS (
                    SELECT date_trunc('{unidad}', p.fecha AT TIME ZONE '{ZONA}') AS periodo,
                           count(*) AS pedidos, sum(p.total) AS ingresos
                    FROM pedido p
                    WHERE {_VENTA} AND {_RANGO}
                    GROUP BY 1
                )
                SELECT pe.periodo::date AS periodo, coalesce(v.pedidos, 0) AS pedidos,
                       coalesce(v.ingresos, 0) AS ingresos
                FROM periodos pe LEFT JOIN ventas v ON v.periodo = pe.periodo
                ORDER BY pe.periodo;
                """,
                {"desde": desde, "hasta": hasta},
            )
            return [{"periodo": f["periodo"].isoformat(), "pedidos": f["pedidos"], "ingresos": _dinero(f["ingresos"])}
                    for f in cur.fetchall()]

    @staticmethod
    def productos_mas_vendidos(conn, desde, hasta, limite=10):
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT pr.id_producto, pr.nombre, pr.referencia, c.nombre AS categoria,
                       sum(d.cantidad) AS unidades, sum(d.subtotal) AS ingresos,
                       count(DISTINCT d.id_pedido) AS pedidos
                FROM detalle_pedido d
                JOIN pedido p     ON p.id_pedido = d.id_pedido
                JOIN producto pr  ON pr.id_producto = d.id_producto
                JOIN categoria c  ON c.id_categoria = pr.id_categoria
                WHERE {_VENTA} AND {_RANGO}
                GROUP BY pr.id_producto, c.nombre
                ORDER BY unidades DESC, ingresos DESC, pr.id_producto
                LIMIT %(limite)s;
                """,
                {"desde": desde, "hasta": hasta, "limite": limite},
            )
            return [{"id_producto": f["id_producto"], "nombre": f["nombre"], "referencia": f["referencia"],
                     "categoria": f["categoria"], "unidades": int(f["unidades"]),
                     "ingresos": _dinero(f["ingresos"]), "pedidos": f["pedidos"]} for f in cur.fetchall()]

    @staticmethod
    def ventas_por_categoria(conn, desde, hasta):
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT c.id_categoria, c.nombre AS categoria,
                       sum(d.cantidad) AS unidades, sum(d.subtotal) AS ingresos
                FROM detalle_pedido d
                JOIN pedido p     ON p.id_pedido = d.id_pedido
                JOIN producto pr  ON pr.id_producto = d.id_producto
                JOIN categoria c  ON c.id_categoria = pr.id_categoria
                WHERE {_VENTA} AND {_RANGO}
                GROUP BY c.id_categoria
                ORDER BY ingresos DESC, c.nombre;
                """,
                {"desde": desde, "hasta": hasta},
            )
            return [{"id_categoria": f["id_categoria"], "categoria": f["categoria"],
                     "unidades": int(f["unidades"]), "ingresos": _dinero(f["ingresos"])} for f in cur.fetchall()]

    @staticmethod
    def clientes_frecuentes(conn, desde, hasta, limite=10):
        """Clientes con más compras válidas en el periodo (sin datos sensibles adicionales)."""
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT u.id_usuario, u.nombre, u.apellido, u.correo,
                       count(*) AS pedidos, sum(p.total) AS total_comprado
                FROM pedido p JOIN usuario u ON u.id_usuario = p.id_usuario
                WHERE {_VENTA} AND {_RANGO}
                GROUP BY u.id_usuario
                ORDER BY total_comprado DESC, pedidos DESC, u.id_usuario
                LIMIT %(limite)s;
                """,
                {"desde": desde, "hasta": hasta, "limite": limite},
            )
            return [{"id_usuario": f["id_usuario"], "nombre": f"{f['nombre']} {f['apellido']}", "correo": f["correo"],
                     "pedidos": f["pedidos"], "total_comprado": _dinero(f["total_comprado"])} for f in cur.fetchall()]

    @staticmethod
    def inventario_por_categoria(conn):
        """Existencias actuales por categoría activa (variantes activas de productos activos)."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.id_categoria, c.nombre AS categoria, c.activo AS categoria_activa,
                       count(DISTINCT p.id_producto) AS productos,
                       count(v.id_variante) AS variantes,
                       coalesce(sum(v.stock), 0) AS unidades,
                       coalesce(sum(v.stock * p.precio), 0) AS valor_inventario,
                       count(v.id_variante) FILTER (WHERE v.stock < v.stock_minimo) AS variantes_bajo_stock,
                       count(v.id_variante) FILTER (WHERE v.stock = 0) AS variantes_agotadas
                FROM categoria c
                LEFT JOIN producto p ON p.id_categoria = c.id_categoria AND p.activo
                LEFT JOIN variante_producto v ON v.id_producto = p.id_producto AND v.activo
                WHERE c.activo
                GROUP BY c.id_categoria
                ORDER BY c.nombre;
                """
            )
            return [{"id_categoria": f["id_categoria"], "categoria": f["categoria"],
                     "categoria_activa": f["categoria_activa"], "productos": f["productos"],
                     "variantes": f["variantes"], "unidades": int(f["unidades"]),
                     "valor_inventario": _dinero(f["valor_inventario"]),
                     "variantes_bajo_stock": f["variantes_bajo_stock"],
                     "variantes_agotadas": f["variantes_agotadas"]} for f in cur.fetchall()]

    @staticmethod
    def movimientos_por_tipo(conn, desde, hasta):
        """Movimientos y unidades por tipo; incluye los tres tipos (0 si no hay)."""
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT t.tipo, count(m.id_movimiento) AS movimientos,
                       coalesce(sum(abs(m.cantidad)), 0) AS unidades,
                       coalesce(sum(m.cantidad) FILTER (WHERE m.tipo = 'ajuste'), 0) AS ajuste_neto
                FROM unnest(ARRAY['entrada', 'salida', 'ajuste']) WITH ORDINALITY AS t(tipo, orden)
                LEFT JOIN movimiento_inventario m ON m.tipo = t.tipo AND {_RANGO_MOV}
                GROUP BY t.tipo, t.orden
                ORDER BY t.orden;
                """,
                {"desde": desde, "hasta": hasta},
            )
            return [{"tipo": f["tipo"], "movimientos": f["movimientos"], "unidades": int(f["unidades"]),
                     **({"ajuste_neto": int(f["ajuste_neto"])} if f["tipo"] == "ajuste" else {})}
                    for f in cur.fetchall()]

    @staticmethod
    def serie_movimientos(conn, desde, hasta):
        """Unidades que entran y salen por día (ajustes positivos/negativos incluidos)."""
        with conn.cursor() as cur:
            cur.execute(
                f"""
                WITH dias AS (
                    SELECT generate_series(%(desde)s::date, %(hasta)s::date, interval '1 day')::date AS dia
                ),
                mov AS (
                    SELECT (m.fecha AT TIME ZONE '{ZONA}')::date AS dia,
                           sum(CASE WHEN m.tipo = 'entrada' OR (m.tipo = 'ajuste' AND m.cantidad > 0)
                                    THEN abs(m.cantidad) ELSE 0 END) AS unidades_entrada,
                           sum(CASE WHEN m.tipo = 'salida' OR (m.tipo = 'ajuste' AND m.cantidad < 0)
                                    THEN abs(m.cantidad) ELSE 0 END) AS unidades_salida
                    FROM movimiento_inventario m
                    WHERE {_RANGO_MOV}
                    GROUP BY 1
                )
                SELECT d.dia, coalesce(mov.unidades_entrada, 0) AS entradas, coalesce(mov.unidades_salida, 0) AS salidas
                FROM dias d LEFT JOIN mov ON mov.dia = d.dia
                ORDER BY d.dia;
                """,
                {"desde": desde, "hasta": hasta},
            )
            return [{"fecha": f["dia"].isoformat(), "entradas": int(f["entradas"]), "salidas": int(f["salidas"])}
                    for f in cur.fetchall()]
