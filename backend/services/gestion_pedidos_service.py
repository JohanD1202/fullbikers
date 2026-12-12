"""Gestión operativa de pedidos por empleados y administradores (RF-32, RF-33).

Transiciones válidas (models/pedido.py, database/README.md §7):

    pendiente -> confirmado -> en_preparacion -> enviado -> entregado
        |             |               |
        +-------------+---------------+--> cancelado

Reglas:
  * Cada cambio es una transición CONDICIONAL en SQL (UPDATE ... WHERE estado
    = ANY(origenes)): dos cambios simultáneos no pueden aplicarse ambos.
  * Confirmar (pendiente -> confirmado) NO vuelve a descontar stock: se
    descontó al registrar el pedido. La verificación de disponibilidad que ve
    el empleado es informativa (stock actual por línea).
  * Cancelar devuelve el stock de cada línea (en orden de id_variante) con un
    movimiento 'entrada' asociado al pedido, en la MISMA transacción que el
    cambio de estado. La restricción UNIQUE (id_pedido, id_variante, tipo)
    impide devolver dos veces.
  * Se registran fecha_actualizacion e id_usuario_actualizacion (responsable).
"""
import logging

from config import database
from dao.inventario_dao import InventarioDAO
from dao.pedido_dao import PedidoDAO
from exceptions import ConflictoError, RecursoNoEncontradoError
from models.pedido import CANCELADO, ESTADOS, transicion_valida
from services import paginacion, validacion

logger = logging.getLogger(__name__)

CAMPOS_CAMBIO_ESTADO = frozenset({"estado"})


def _no_encontrado():
    return RecursoNoEncontradoError("El pedido solicitado no existe.", codigo="pedido_no_encontrado")


def _transicion_no_permitida(actual, nuevo, permitidas):
    return ConflictoError(
        f"No se puede pasar el pedido de '{actual}' a '{nuevo}'.",
        codigo="transicion_no_permitida",
        detalles={"estado_actual": actual, "estado_solicitado": nuevo, "transiciones_permitidas": permitidas},
    )


def _aplicar_cancelacion(conn, pedido, id_responsable):
    """Cambia el estado a 'cancelado' y devuelve el stock, dentro de la transacción de `conn`.

    `pedido` debe estar bloqueado (FOR NO KEY UPDATE). La transición es condicional
    sobre el estado leído bajo el bloqueo: si otra transacción la aplicó antes, no
    cambia nada y no se devuelve stock (además lo impide UNIQUE (id_pedido, id_variante, tipo)).
    """
    if not PedidoDAO.cambiar_estado(conn, pedido.id_pedido, (pedido.estado,), CANCELADO, id_responsable):
        raise _transicion_no_permitida(pedido.estado, CANCELADO, pedido.transiciones_permitidas)
    detalles = sorted(pedido.detalles, key=lambda d: d.id_variante)
    InventarioDAO.bloquear_variantes(conn, [d.id_variante for d in detalles])
    for detalle in detalles:
        movimiento = InventarioDAO.registrar_entrada_por_cancelacion(
            conn, detalle.id_variante, detalle.cantidad, pedido.id_pedido, id_responsable,
            motivo=f"Cancelación: pedido {pedido.id_pedido}",
        )
        if movimiento is None:
            # No debería ocurrir (la variante existe por FK); se revierte todo.
            raise ConflictoError("No fue posible devolver el inventario del pedido.", codigo="conflicto")


def listar_pedidos(estado, desde, hasta, busqueda, pagina, por_pagina):
    """RF-32: bandeja de pedidos recibidos con filtros y paginación."""
    with database.obtener_conexion() as conn:
        total = PedidoDAO.contar_gestion(conn, estado, desde, hasta, busqueda)
        pedidos = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            pedidos = PedidoDAO.listar_gestion(conn, estado, desde, hasta, busqueda, por_pagina,
                                               paginacion.desplazamiento(pagina, por_pagina))
    return {"pedidos": pedidos, "total_resultados": total, **paginacion.metadatos(total, pagina, por_pagina)}


def obtener_pedido(id_pedido):
    """RF-32/RF-33: detalle con cliente, transiciones permitidas y verificación de stock."""
    with database.obtener_conexion() as conn:
        pedido = PedidoDAO.obtener(conn, id_pedido)
        if pedido is None:
            raise _no_encontrado()
        stock = InventarioDAO.stock_de_variantes(conn, [d.id_variante for d in pedido.detalles])
    return pedido.to_dict_gestion(stock_actual=stock)


def cambiar_estado(id_pedido, datos, id_responsable):
    """RF-33: aplica una transición válida. Devuelve el pedido actualizado (vista de gestión)."""
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_CAMBIO_ESTADO)
    errores = {}
    nuevo = validacion.opcion(datos, "estado", "El estado", errores, ESTADOS)
    validacion.lanzar_si_hay_errores(errores)

    with database.transaccion() as conn:
        # Bloqueo del pedido: un segundo cambio simultáneo espera y reevalúa.
        pedido = PedidoDAO.obtener(conn, id_pedido, bloquear=True)
        if pedido is None:
            raise _no_encontrado()
        if not transicion_valida(pedido.estado, nuevo):
            raise _transicion_no_permitida(pedido.estado, nuevo, pedido.transiciones_permitidas)
        anterior = pedido.estado
        if nuevo == CANCELADO:
            _aplicar_cancelacion(conn, pedido, id_responsable)
        elif not PedidoDAO.cambiar_estado(conn, id_pedido, (anterior,), nuevo, id_responsable):
            raise _transicion_no_permitida(anterior, nuevo, pedido.transiciones_permitidas)
        pedido = PedidoDAO.obtener(conn, id_pedido)
        stock = InventarioDAO.stock_de_variantes(conn, [d.id_variante for d in pedido.detalles])

    logger.info("Pedido %s: %s -> %s (id_usuario_actualizacion=%s).", id_pedido, anterior, nuevo, id_responsable)
    return pedido.to_dict_gestion(stock_actual=stock)
