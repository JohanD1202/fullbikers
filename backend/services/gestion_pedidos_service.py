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
    También al corregir la entrega y al archivar o restaurar: ambos campos
    describen SIEMPRE la última modificación del pedido (no hay historial).

Actualización controlada (empleado y administrador):
  * Solo observaciones y dirección de entrega, y solo en estado pendiente o
    confirmado (antes de preparar el envío). La nueva dirección debe ser una
    dirección activa del mismo cliente; se copia al pedido como en el registro.
  * Nunca se modifican estado (eso es la transición), importes, líneas,
    precios históricos ni stock.

Archivado (borrado lógico, solo administrador):
  * activo = false en el pedido y TODAS sus líneas, en una sola transacción.
  * Solo pedidos en estado final (entregado o cancelado). No modifica el stock
    ni genera movimientos: la devolución por cancelación ya se hizo (y la
    restricción UNIQUE impide repetirla).
  * Los pedidos archivados no aparecen en la bandeja ni en el historial del
    cliente, no admiten cambios de estado y siguen contando en los reportes.
    Restaurar (activo = true) los devuelve a las vistas.
"""
import logging

from config import database
from dao.direccion_dao import DireccionDAO
from dao.inventario_dao import InventarioDAO
from dao.pedido_dao import ESTADOS_ARCHIVABLES, ESTADOS_EDITABLES, PedidoDAO
from exceptions import ConflictoError, RecursoNoEncontradoError, ValidacionError
from models.pedido import CANCELADO, ESTADOS, transicion_valida
from services import paginacion, validacion

logger = logging.getLogger(__name__)

CAMPOS_CAMBIO_ESTADO = frozenset({"estado"})
CAMPOS_ACTUALIZAR = frozenset({"observaciones", "id_direccion"})
CAMPOS_ACTIVO = frozenset({"activo"})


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


def listar_pedidos(estado, desde, hasta, busqueda, pagina, por_pagina, activo=True):
    """RF-32: bandeja de pedidos recibidos con filtros y paginación.

    activo: True = vigentes (bandeja), False = archivados, None = todos.
    """
    with database.obtener_conexion() as conn:
        total = PedidoDAO.contar_gestion(conn, estado, desde, hasta, busqueda, activo)
        pedidos = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            pedidos = PedidoDAO.listar_gestion(conn, estado, desde, hasta, busqueda, por_pagina,
                                               paginacion.desplazamiento(pagina, por_pagina), activo=activo)
    return {"pedidos": pedidos, "total_resultados": total, **paginacion.metadatos(total, pagina, por_pagina)}


def _vista(conn, pedido):
    stock = InventarioDAO.stock_de_variantes(conn, [d.id_variante for d in pedido.detalles])
    datos = pedido.to_dict_gestion(stock_actual=stock)
    datos["editable"] = pedido.activo and pedido.estado in ESTADOS_EDITABLES
    datos["archivable"] = pedido.activo and pedido.estado in ESTADOS_ARCHIVABLES
    # Direcciones activas del cliente, para corregir la entrega mientras sea editable.
    datos["direcciones_cliente"] = (
        [d.to_dict() for d in DireccionDAO.listar_activas(conn, pedido.id_usuario)] if datos["editable"] else [])
    return datos


def obtener_pedido(id_pedido, incluir_archivados=False):
    """RF-32/RF-33: detalle con cliente, transiciones permitidas y verificación de stock.

    incluir_archivados: solo el administrador consulta pedidos archivados.
    """
    with database.obtener_conexion() as conn:
        pedido = PedidoDAO.obtener(conn, id_pedido, incluir_archivados=incluir_archivados)
        if pedido is None:
            raise _no_encontrado()
        return _vista(conn, pedido)


def _pedido_archivado(id_pedido):
    return ConflictoError("El pedido está archivado: restáurelo antes de modificarlo.", codigo="pedido_archivado",
                          detalles={"id_pedido": id_pedido})


def actualizar_pedido(id_pedido, datos, id_responsable):
    """Corrige observaciones y/o dirección de entrega de un pedido pendiente o confirmado."""
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_ACTUALIZAR)
    validacion.exigir_algun_campo(datos, CAMPOS_ACTUALIZAR)
    errores = {}
    observaciones = ...
    if "observaciones" in datos:
        observaciones = validacion.texto(datos, "observaciones", "Las observaciones", errores, 1000, obligatorio=False)
    id_direccion = None
    if "id_direccion" in datos:
        id_direccion = validacion.entero_positivo(datos, "id_direccion", "La dirección", errores)
    validacion.lanzar_si_hay_errores(errores)

    with database.transaccion() as conn:
        pedido = PedidoDAO.obtener(conn, id_pedido, bloquear=True, incluir_archivados=True)
        if pedido is None:
            raise _no_encontrado()
        if not pedido.activo:
            raise _pedido_archivado(id_pedido)
        if pedido.estado not in ESTADOS_EDITABLES:
            raise ConflictoError(
                "Solo se pueden corregir pedidos pendientes o confirmados.", codigo="pedido_no_editable",
                detalles={"estado_actual": pedido.estado, "estados_editables": list(ESTADOS_EDITABLES)})
        direccion = None
        if id_direccion is not None:
            direccion = DireccionDAO.obtener_activa(conn, id_direccion, pedido.id_usuario)
            if direccion is None:
                raise ValidacionError("Revise los datos ingresados.", detalles={"campos": {
                    "id_direccion": "La dirección debe ser una dirección activa del cliente del pedido."}})
        PedidoDAO.actualizar_entrega(conn, id_pedido, id_responsable, observaciones, direccion)
        pedido = PedidoDAO.obtener(conn, id_pedido)
        datos_pedido = _vista(conn, pedido)
    logger.info("Pedido %s corregido (campos=%s, id_usuario_actualizacion=%s).", id_pedido, sorted(datos),
                id_responsable)
    return datos_pedido


def cambiar_activo(id_pedido, datos, id_responsable):
    """Archiva (activo=false) o restaura (activo=true) un pedido y sus líneas. Solo administrador."""
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_ACTIVO)
    errores = {}
    activo = validacion.booleano(datos, "activo", "El campo activo", errores)
    validacion.lanzar_si_hay_errores(errores)

    with database.transaccion() as conn:
        pedido = PedidoDAO.obtener(conn, id_pedido, bloquear=True, incluir_archivados=True)
        if pedido is None:
            raise _no_encontrado()
        if pedido.activo != activo:
            if not activo and pedido.estado not in ESTADOS_ARCHIVABLES:
                raise ConflictoError(
                    "Solo se pueden archivar pedidos entregados o cancelados.", codigo="pedido_no_archivable",
                    detalles={"estado_actual": pedido.estado, "estados_archivables": list(ESTADOS_ARCHIVABLES)})
            PedidoDAO.cambiar_activo(conn, id_pedido, activo, id_responsable)
        pedido = PedidoDAO.obtener(conn, id_pedido, incluir_archivados=True)
        datos_pedido = _vista(conn, pedido)
    logger.info("Pedido %s %s (id_usuario_actualizacion=%s).", id_pedido,
                "restaurado" if activo else "archivado", id_responsable)
    return datos_pedido


def cambiar_estado(id_pedido, datos, id_responsable):
    """RF-33: aplica una transición válida. Devuelve el pedido actualizado (vista de gestión)."""
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_CAMBIO_ESTADO)
    errores = {}
    nuevo = validacion.opcion(datos, "estado", "El estado", errores, ESTADOS)
    validacion.lanzar_si_hay_errores(errores)

    with database.transaccion() as conn:
        # Bloqueo del pedido: un segundo cambio simultáneo espera y reevalúa.
        pedido = PedidoDAO.obtener(conn, id_pedido, bloquear=True, incluir_archivados=True)
        if pedido is None:
            raise _no_encontrado()
        if not pedido.activo:
            raise _pedido_archivado(id_pedido)
        if not transicion_valida(pedido.estado, nuevo):
            raise _transicion_no_permitida(pedido.estado, nuevo, pedido.transiciones_permitidas)
        anterior = pedido.estado
        if nuevo == CANCELADO:
            _aplicar_cancelacion(conn, pedido, id_responsable)
        elif not PedidoDAO.cambiar_estado(conn, id_pedido, (anterior,), nuevo, id_responsable):
            raise _transicion_no_permitida(anterior, nuevo, pedido.transiciones_permitidas)
        pedido = PedidoDAO.obtener(conn, id_pedido)
        datos_pedido = _vista(conn, pedido)

    logger.info("Pedido %s: %s -> %s (id_usuario_actualizacion=%s).", id_pedido, anterior, nuevo, id_responsable)
    return datos_pedido


# ----------------------------------------------------------------------
# detalle_pedido (administrador): consulta por PK y listado general.
# Las líneas son inmutables (cantidad, precio histórico y subtotal no se
# editan); su borrado lógico solo ocurre junto con el archivado del pedido.
# ----------------------------------------------------------------------
def listar_detalles(id_pedido, id_producto, activo, pagina, por_pagina):
    with database.obtener_conexion() as conn:
        total = PedidoDAO.contar_detalles(conn, id_pedido, id_producto, activo)
        detalles = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            detalles = PedidoDAO.listar_detalles_admin(conn, id_pedido, id_producto, activo, por_pagina,
                                                       paginacion.desplazamiento(pagina, por_pagina))
    return {"detalles": detalles, "total_resultados": total, **paginacion.metadatos(total, pagina, por_pagina)}


def obtener_detalle(id_detalle):
    with database.obtener_conexion() as conn:
        detalle = PedidoDAO.obtener_detalle(conn, id_detalle)
    if detalle is None:
        raise RecursoNoEncontradoError("La línea de pedido solicitada no existe.", codigo="detalle_no_encontrado")
    return detalle
