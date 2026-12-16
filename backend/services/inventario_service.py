"""Inventario: movimientos manuales y consultas (RF-29, RF-30, RF-31, RF-34).

Reglas (database/README.md §8):
  * Una sola vía: el stock cambia únicamente en InventarioDAO y SIEMPRE en la
    misma sentencia/transacción que inserta su movimiento_inventario.
  * entrada y salida: cantidad entera positiva. ajuste: diferencia con signo
    distinta de cero (+3 suma, -2 resta). Nunca stock negativo.
  * motivo obligatorio; el responsable es el usuario autenticado.
  * Permisos: empleado y administrador registran entradas, salidas y ajustes
    (HU-18, HU-19, RF-29 y RF-30). El cliente no accede al módulo.
  * La bitácora es inmutable: los errores se corrigen con un nuevo ajuste.
    Archivar un movimiento (activo = false, solo administrador) es una marca
    administrativa: no cambia el stock ni lo saca del kárdex.
"""
import logging

from config import database
from dao.inventario_dao import TIPOS_MOVIMIENTO, InventarioDAO
from exceptions import ConflictoError, RecursoNoEncontradoError
from services import paginacion, validacion

logger = logging.getLogger(__name__)

CAMPOS_MOVIMIENTO = frozenset({"id_variante", "tipo", "cantidad", "motivo"})
CAMPOS_ACTIVO = frozenset({"activo"})
CANTIDAD_MAXIMA = 1_000_000


def _validar_movimiento(datos):
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_MOVIMIENTO)
    errores = {}
    id_variante = validacion.entero_positivo(datos, "id_variante", "La variante", errores)
    tipo = validacion.opcion(datos, "tipo", "El tipo", errores, TIPOS_MOVIMIENTO)
    motivo = validacion.texto(datos, "motivo", "El motivo", errores, 255)
    cantidad = None
    if tipo == "ajuste":
        cantidad = validacion.entero(datos, "cantidad", "La cantidad del ajuste", errores,
                                     -CANTIDAD_MAXIMA, CANTIDAD_MAXIMA)
        if cantidad == 0:
            errores["cantidad"] = "El ajuste debe ser distinto de cero (positivo suma, negativo resta)."
            cantidad = None
    else:
        cantidad = validacion.entero(datos, "cantidad", "La cantidad", errores, 1, CANTIDAD_MAXIMA)
    validacion.lanzar_si_hay_errores(errores)
    return id_variante, tipo, cantidad, motivo


def registrar_movimiento(usuario, datos):
    """RF-29/RF-30/RF-31: aplica el movimiento y devuelve el movimiento y la existencia resultante."""
    id_variante, tipo, cantidad, motivo = _validar_movimiento(datos)

    with database.transaccion() as conn:
        # Bloquea la variante: el stock leído aquí ya no puede cambiar hasta el COMMIT.
        existencia = InventarioDAO.obtener_existencia(conn, id_variante, bloquear=True)
        if existencia is None:
            raise RecursoNoEncontradoError("La variante solicitada no existe.", codigo="variante_no_encontrada")
        movimiento = InventarioDAO.registrar_movimiento_manual(conn, id_variante, tipo, cantidad,
                                                               usuario.id_usuario, motivo)
        if movimiento is None:
            # El stock resultante sería negativo: no se modifica nada.
            raise ConflictoError("La operación dejaría el stock en negativo.", codigo="stock_insuficiente",
                                 detalles={"stock_disponible": existencia["stock"]})
        existencia = InventarioDAO.obtener_existencia(conn, id_variante)

    logger.info("Movimiento de inventario %s (id_movimiento=%s, id_variante=%s, cantidad=%s, id_usuario=%s).",
                tipo, movimiento["id_movimiento"], id_variante, cantidad, usuario.id_usuario)
    return {"movimiento": movimiento, "existencia": existencia}


def listar_existencias(busqueda, id_categoria, solo_bajo_stock, incluir_inactivas, pagina, por_pagina):
    """Existencias actuales por variante; con solo_bajo_stock = RF-34."""
    with database.obtener_conexion() as conn:
        total = InventarioDAO.contar_existencias(conn, busqueda, id_categoria, solo_bajo_stock, incluir_inactivas)
        variantes = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            variantes = InventarioDAO.listar_existencias(
                conn, busqueda, id_categoria, solo_bajo_stock, incluir_inactivas,
                por_pagina, paginacion.desplazamiento(pagina, por_pagina))
    return {"variantes": variantes, "total_resultados": total, **paginacion.metadatos(total, pagina, por_pagina)}


def obtener_existencia(id_variante):
    with database.obtener_conexion() as conn:
        existencia = InventarioDAO.obtener_existencia(conn, id_variante)
    if existencia is None:
        raise RecursoNoEncontradoError("La variante solicitada no existe.", codigo="variante_no_encontrada")
    return existencia


def obtener_movimiento(id_movimiento):
    with database.obtener_conexion() as conn:
        movimiento = InventarioDAO.obtener_movimiento(conn, id_movimiento)
    if movimiento is None:
        raise _movimiento_no_encontrado()
    return movimiento


def _movimiento_no_encontrado():
    return RecursoNoEncontradoError("El movimiento solicitado no existe.", codigo="movimiento_no_encontrado")


def cambiar_activo_movimiento(id_movimiento, datos, id_responsable):
    """Borrado lógico de un movimiento (solo administrador): nunca toca el stock."""
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_ACTIVO)
    errores = {}
    activo = validacion.booleano(datos, "activo", "El campo activo", errores)
    validacion.lanzar_si_hay_errores(errores)
    with database.transaccion() as conn:
        if not InventarioDAO.cambiar_activo_movimiento(conn, id_movimiento, activo):
            raise _movimiento_no_encontrado()
        movimiento = InventarioDAO.obtener_movimiento(conn, id_movimiento)
    logger.info("Movimiento de inventario %s %s (id_usuario=%s).", id_movimiento,
                "restaurado" if activo else "archivado", id_responsable)
    return movimiento


def listar_movimientos(id_variante, tipo, desde, hasta, id_pedido, pagina, por_pagina, busqueda=None):
    """Kárdex filtrable por variante (id o texto: producto, referencia o SKU), tipo, pedido y fechas."""
    with database.obtener_conexion() as conn:
        total = InventarioDAO.contar_movimientos(conn, id_variante, tipo, desde, hasta, id_pedido, busqueda)
        movimientos = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            movimientos = InventarioDAO.listar_movimientos(
                conn, id_variante, tipo, desde, hasta, id_pedido, por_pagina,
                paginacion.desplazamiento(pagina, por_pagina), busqueda=busqueda)
    return {"movimientos": movimientos, "total_resultados": total,
            **paginacion.metadatos(total, pagina, por_pagina)}
