"""Reportes y estadísticas para el administrador (RF-34, RF-35 y consultas
adicionales). Todos los datos salen de PostgreSQL: sin registros, los totales
son 0 y las listas están vacías (nunca se generan datos ficticios).

Las respuestas están pensadas para graficar en React: series con "periodo"
o "fecha" (ISO) sin huecos, y listas de {etiqueta, valor}.
"""
from config import database
from dao.inventario_dao import InventarioDAO
from dao.pedido_dao import PedidoDAO
from dao.reporte_dao import ReporteDAO
from models.dinero import a_decimal, serializar_dinero

TIPOS_REPORTE = ("pedidos", "ventas", "inventario")
# Límite de filas de detalle en los PDF (los totales siempre son completos).
FILAS_MAXIMAS_PDF = 500


def _rango(desde, hasta):
    return {"desde": desde.isoformat(), "hasta": hasta.isoformat()}


def resumen_pedidos(desde, hasta):
    """RF-35: resumen de pedidos por rango de fechas (totales, por estado y serie diaria)."""
    with database.obtener_conexion() as conn:
        return {
            "rango": _rango(desde, hasta),
            "totales": ReporteDAO.totales_pedidos(conn, desde, hasta),
            "por_estado": ReporteDAO.pedidos_por_estado(conn, desde, hasta),
            "serie_diaria": ReporteDAO.serie_ventas(conn, desde, hasta, "dia"),
        }


def pedidos_por_estado(desde, hasta):
    with database.obtener_conexion() as conn:
        return {"rango": _rango(desde, hasta), "por_estado": ReporteDAO.pedidos_por_estado(conn, desde, hasta)}


def ventas(desde, hasta, agrupacion):
    with database.obtener_conexion() as conn:
        totales = ReporteDAO.totales_pedidos(conn, desde, hasta)
        return {
            "rango": _rango(desde, hasta),
            "agrupacion": agrupacion,
            "ventas_total": totales["ventas_total"],
            "pedidos_validos": totales["pedidos_validos"],
            "ticket_promedio": totales["ticket_promedio"],
            "serie": ReporteDAO.serie_ventas(conn, desde, hasta, agrupacion),
        }


def productos_mas_vendidos(desde, hasta, limite):
    with database.obtener_conexion() as conn:
        return {"rango": _rango(desde, hasta),
                "productos": ReporteDAO.productos_mas_vendidos(conn, desde, hasta, limite)}


def ventas_por_categoria(desde, hasta):
    with database.obtener_conexion() as conn:
        return {"rango": _rango(desde, hasta), "categorias": ReporteDAO.ventas_por_categoria(conn, desde, hasta)}


def clientes_frecuentes(desde, hasta, limite):
    with database.obtener_conexion() as conn:
        return {"rango": _rango(desde, hasta), "clientes": ReporteDAO.clientes_frecuentes(conn, desde, hasta, limite)}


def inventario():
    """Existencias actuales por categoría y resumen global (no depende de fechas)."""
    with database.obtener_conexion() as conn:
        categorias = ReporteDAO.inventario_por_categoria(conn)
        bajo_stock = InventarioDAO.contar_existencias(conn, solo_bajo_stock=True)
    return {
        "totales": {
            "unidades": sum(c["unidades"] for c in categorias),
            "variantes": sum(c["variantes"] for c in categorias),
            "variantes_bajo_stock": bajo_stock,
            "variantes_agotadas": sum(c["variantes_agotadas"] for c in categorias),
            "valor_inventario": serializar_dinero(sum((a_decimal(c["valor_inventario"]) for c in categorias),
                                                      a_decimal(0))),
        },
        "por_categoria": categorias,
    }


def movimientos_inventario(desde, hasta):
    with database.obtener_conexion() as conn:
        return {
            "rango": _rango(desde, hasta),
            "por_tipo": ReporteDAO.movimientos_por_tipo(conn, desde, hasta),
            "serie_diaria": ReporteDAO.serie_movimientos(conn, desde, hasta),
        }


# ---------------------------------------------------------------------------
# Datos completos de cada informe PDF (una sola conexión por informe)
# ---------------------------------------------------------------------------

def datos_informe(tipo, desde, hasta):
    """Reúne los datos reales del informe `tipo` (pedidos, ventas o inventario)."""
    if tipo not in TIPOS_REPORTE:
        raise ValueError(f"Tipo de informe desconocido: {tipo!r}")
    with database.obtener_conexion() as conn:
        if tipo == "pedidos":
            return {
                "rango": _rango(desde, hasta),
                "totales": ReporteDAO.totales_pedidos(conn, desde, hasta),
                "por_estado": ReporteDAO.pedidos_por_estado(conn, desde, hasta),
                "total_listado": PedidoDAO.contar_gestion(conn, desde=desde, hasta=hasta, activo=None),
                "pedidos": PedidoDAO.listar_gestion(conn, desde=desde, hasta=hasta, activo=None, limite=FILAS_MAXIMAS_PDF,
                                                    orden_ascendente=True),
            }
        if tipo == "ventas":
            return {
                "rango": _rango(desde, hasta),
                "totales": ReporteDAO.totales_pedidos(conn, desde, hasta),
                "serie": ReporteDAO.serie_ventas(conn, desde, hasta, "dia"),
                "productos": ReporteDAO.productos_mas_vendidos(conn, desde, hasta, 15),
                "categorias": ReporteDAO.ventas_por_categoria(conn, desde, hasta),
            }
        return {
            "rango": _rango(desde, hasta),
            "por_categoria": ReporteDAO.inventario_por_categoria(conn),
            "total_bajo_stock": InventarioDAO.contar_existencias(conn, solo_bajo_stock=True),
            "bajo_stock": InventarioDAO.listar_existencias(conn, solo_bajo_stock=True, limite=FILAS_MAXIMAS_PDF),
            "movimientos_por_tipo": ReporteDAO.movimientos_por_tipo(conn, desde, hasta),
        }
