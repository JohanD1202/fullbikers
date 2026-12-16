"""Direcciones de cualquier usuario, gestionadas por el administrador.

Completa el CRUD de la entidad direccion para el rol administrador:
listado general (activas e inactivas, filtrable por usuario), consulta por id,
alta para un usuario, edición y activación/desactivación lógica.

Reglas (mismas que services/direccion_service.py, que se reutiliza):
  * Nunca DELETE: desactivar = activo = false (y principal = false).
  * Como máximo una principal activa por usuario; las operaciones bloquean la
    fila del usuario propietario para serializarse con las del propio cliente.
  * Una dirección inactiva no se edita: primero se reactiva (queda activa y no
    principal). Los pedidos conservan su copia de la dirección, así que editar
    o desactivar no altera pedidos anteriores (integridad referencial: la FK
    del pedido sigue apuntando a la fila, que nunca se borra).
  * Privacidad: solo el administrador accede a direcciones ajenas.
"""
import logging

from config import database
from dao.direccion_dao import DireccionAdminDAO, DireccionDAO
from dao.usuario_dao import UsuarioDAO
from exceptions import ConflictoError, RecursoNoEncontradoError
from services import direccion_service, paginacion, validacion

logger = logging.getLogger(__name__)

CAMPOS_ACTUALIZAR = direccion_service.CAMPOS | {"activo"}


def _no_encontrada():
    return RecursoNoEncontradoError("La dirección solicitada no existe.", codigo="direccion_no_encontrada")


def listar(id_usuario, activo, busqueda, pagina, por_pagina):
    with database.obtener_conexion() as conn:
        total = DireccionAdminDAO.contar(conn, id_usuario, activo, busqueda)
        direcciones = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            direcciones = DireccionAdminDAO.listar(conn, id_usuario, activo, busqueda, por_pagina,
                                                   paginacion.desplazamiento(pagina, por_pagina))
    return {"direcciones": direcciones, "total_resultados": total, **paginacion.metadatos(total, pagina, por_pagina)}


def obtener(id_direccion):
    with database.obtener_conexion() as conn:
        direccion = DireccionAdminDAO.obtener(conn, id_direccion)
    if direccion is None:
        raise _no_encontrada()
    return direccion


def crear(id_usuario, datos):
    with database.obtener_conexion() as conn:
        if UsuarioDAO.obtener_por_id(conn, id_usuario) is None:
            raise RecursoNoEncontradoError("El usuario solicitado no existe.", codigo="usuario_no_encontrado")
    direccion = direccion_service.crear(id_usuario, datos)
    logger.info("Dirección %s creada por el administrador para el usuario %s.", direccion.id_direccion, id_usuario)
    return obtener(direccion.id_direccion)


def actualizar(id_direccion, datos):
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_ACTUALIZAR)
    validacion.exigir_algun_campo(datos, CAMPOS_ACTUALIZAR)
    errores = {}
    activo = validacion.booleano(datos, "activo", "El campo activo", errores) if "activo" in datos else None
    validacion.lanzar_si_hay_errores(errores)
    campos = {k: v for k, v in datos.items() if k != "activo"}
    cambios = direccion_service.validar(campos, parcial=True) if campos else {}

    with database.transaccion() as conn:
        fila = DireccionAdminDAO.propietario(conn, id_direccion)
        if fila is None:
            raise _no_encontrada()
        id_usuario = fila["id_usuario"]
        DireccionDAO.bloquear_usuario(conn, id_usuario)
        estaba_activa = DireccionAdminDAO.propietario(conn, id_direccion)["activo"]
        if activo is True and not estaba_activa:
            DireccionAdminDAO.reactivar(conn, id_direccion)
            estaba_activa = True
        if cambios:
            if not estaba_activa or activo is False:
                raise ConflictoError("Reactive la dirección antes de editarla.", codigo="direccion_inactiva")
            if cambios.get("principal"):
                DireccionDAO.desmarcar_principal(conn, id_usuario)
            DireccionDAO.actualizar(conn, id_direccion, id_usuario, cambios)
        if activo is False and estaba_activa:
            DireccionDAO.desactivar(conn, id_direccion, id_usuario)
        direccion = DireccionAdminDAO.obtener(conn, id_direccion)
    logger.info("Dirección %s actualizada por el administrador (campos=%s).", id_direccion,
                sorted([*cambios, *(["activo"] if activo is not None else [])]))
    return direccion
