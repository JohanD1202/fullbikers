"""Consulta administrativa de carritos y sus líneas (solo administrador).

Completa la consulta por id y el listado general de carrito y detalle_carrito.

Reglas:
  * El administrador NO agrega, cambia ni retira artículos de carritos ajenos:
    eso lo hace cada cliente sobre el suyo (services/carrito_service.py).
  * Archivar = activo = false, solo en carritos convertidos o abandonados. Un
    carrito abierto está en uso por su cliente y no se puede archivar.
  * Nunca DELETE. Archivar no cambia las líneas, los pedidos ni el stock.
"""
import logging

from config import database
from dao.carrito_admin_dao import CarritoAdminDAO
from exceptions import ConflictoError, RecursoNoEncontradoError
from models.carrito import ABIERTO
from services import paginacion, validacion

logger = logging.getLogger(__name__)

CAMPOS_ACTIVO = frozenset({"activo"})


def _no_encontrado():
    return RecursoNoEncontradoError("El carrito solicitado no existe.", codigo="carrito_no_encontrado")


def _vista(conn, id_carrito):
    carrito = CarritoAdminDAO.obtener(conn, id_carrito)
    if carrito is None:
        raise _no_encontrado()
    carrito["detalles"] = CarritoAdminDAO.listar_detalles(conn, id_carrito=id_carrito, limite=None)
    return carrito


def listar(estado, activo, busqueda, pagina, por_pagina):
    with database.obtener_conexion() as conn:
        total = CarritoAdminDAO.contar(conn, estado, activo, busqueda)
        carritos = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            carritos = CarritoAdminDAO.listar(conn, estado, activo, busqueda, por_pagina,
                                              paginacion.desplazamiento(pagina, por_pagina))
    return {"carritos": carritos, "total_resultados": total, **paginacion.metadatos(total, pagina, por_pagina)}


def obtener(id_carrito):
    with database.obtener_conexion() as conn:
        return _vista(conn, id_carrito)


def cambiar_activo(id_carrito, datos):
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_ACTIVO)
    errores = {}
    activo = validacion.booleano(datos, "activo", "El campo activo", errores)
    validacion.lanzar_si_hay_errores(errores)
    with database.transaccion() as conn:
        # El cambio es condicional en SQL (estado <> 'abierto'); solo si no se
        # aplicó se averigua el motivo.
        if not CarritoAdminDAO.cambiar_activo(conn, id_carrito, activo):
            carrito = CarritoAdminDAO.obtener(conn, id_carrito)
            if carrito is None:
                raise _no_encontrado()
            if carrito["estado"] == ABIERTO:
                raise ConflictoError("No se puede archivar un carrito abierto: su cliente lo está usando.",
                                     codigo="carrito_abierto", detalles={"id_carrito": id_carrito})
        carrito = _vista(conn, id_carrito)
    logger.info("Carrito %s %s por el administrador.", id_carrito, "restaurado" if activo else "archivado")
    return carrito


def listar_detalles(id_carrito, activo, pagina, por_pagina):
    with database.obtener_conexion() as conn:
        total = CarritoAdminDAO.contar_detalles(conn, id_carrito, activo)
        detalles = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            detalles = CarritoAdminDAO.listar_detalles(conn, id_carrito, activo, por_pagina,
                                                       paginacion.desplazamiento(pagina, por_pagina))
    return {"detalles": detalles, "total_resultados": total, **paginacion.metadatos(total, pagina, por_pagina)}


def obtener_detalle(id_detalle_carrito):
    with database.obtener_conexion() as conn:
        detalle = CarritoAdminDAO.obtener_detalle(conn, id_detalle_carrito)
    if detalle is None:
        raise RecursoNoEncontradoError("La línea de carrito solicitada no existe.", codigo="detalle_no_encontrado")
    return detalle
