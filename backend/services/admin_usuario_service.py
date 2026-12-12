"""Administración de usuarios (solo administrador).

Permite crear empleados (o administradores/clientes), listar usuarios y
cambiar su rol o activarlos/desactivarlos. Nunca se eliminan filas.

Reglas:
  * El rol lo decide el administrador, validado contra la lista cerrada.
  * Un administrador no puede cambiar su propio rol ni desactivarse (evita
    quedarse sin administradores por error).
  * Desactivar un usuario tiene efecto inmediato (el middleware lee el estado
    en cada petición) y su carrito abierto pasa a 'abandonado'.
"""
import logging

from config import database
from dao.carrito_dao import CarritoDAO
from dao.usuario_dao import UsuarioDAO
from exceptions import ConflictoError, RecursoNoEncontradoError
from models.usuario import ROLES
from services import paginacion, usuario_service, validacion

logger = logging.getLogger(__name__)

CAMPOS_CREAR = frozenset({"nombre", "apellido", "correo", "contrasena", "telefono", "rol"})
CAMPOS_ACTUALIZAR = frozenset({"rol", "activo"})


def _no_encontrado():
    return RecursoNoEncontradoError("El usuario solicitado no existe.", codigo="usuario_no_encontrado")


def listar(rol, activo, busqueda, pagina, por_pagina):
    with database.obtener_conexion() as conn:
        total = UsuarioDAO.contar(conn, rol, activo, busqueda)
        usuarios = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            usuarios = UsuarioDAO.listar(conn, rol, activo, busqueda, por_pagina,
                                         paginacion.desplazamiento(pagina, por_pagina))
    return {"usuarios": [u.to_dict_admin() for u in usuarios], "total_resultados": total,
            **paginacion.metadatos(total, pagina, por_pagina)}


def obtener(id_usuario):
    with database.obtener_conexion() as conn:
        usuario = UsuarioDAO.obtener_por_id(conn, id_usuario)
    if usuario is None:
        raise _no_encontrado()
    return usuario


def crear(datos):
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_CREAR)
    errores = {}
    rol = validacion.opcion(datos, "rol", "El rol", errores, ROLES)
    validacion.lanzar_si_hay_errores(errores)
    usuario = usuario_service.crear_usuario({k: v for k, v in datos.items() if k != "rol"}, rol=rol)
    logger.info("Usuario creado por el administrador (id_usuario=%s, rol=%s).", usuario.id_usuario, rol)
    return usuario


def actualizar(id_administrador, id_usuario, datos):
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_ACTUALIZAR)
    validacion.exigir_algun_campo(datos, CAMPOS_ACTUALIZAR)
    errores, cambios = {}, {}
    if "rol" in datos:
        cambios["rol"] = validacion.opcion(datos, "rol", "El rol", errores, ROLES)
    if "activo" in datos:
        cambios["activo"] = validacion.booleano(datos, "activo", "El campo activo", errores)
    validacion.lanzar_si_hay_errores(errores)
    if id_usuario == id_administrador:
        raise ConflictoError("No puede cambiar su propio rol ni desactivar su propia cuenta.",
                             codigo="operacion_sobre_si_mismo")

    with database.transaccion() as conn:
        usuario = UsuarioDAO.actualizar_rol_y_estado(conn, id_usuario, cambios)
        if usuario is None:
            raise _no_encontrado()
        if cambios.get("activo") is False:
            CarritoDAO.abandonar_abiertos(conn, id_usuario)
    logger.info("Usuario actualizado por el administrador (id_usuario=%s, campos=%s).", id_usuario, sorted(cambios))
    return usuario
