"""Administración de usuarios (solo administrador).

Permite crear empleados (o administradores/clientes), consultar por id,
listar usuarios, corregir sus datos personales (nombre, apellido, correo y
teléfono), cambiar su rol y activarlos/desactivarlos. Nunca se eliminan filas.

Reglas:
  * El rol lo decide el administrador, validado contra la lista cerrada.
  * Un administrador no puede cambiar su propio rol ni desactivarse (evita
    quedarse sin administradores por error); sí puede corregir sus datos.
  * Nunca puede quedar el sistema sin un administrador activo: se bloquean
    las filas de los administradores activos antes de comprobarlo.
  * El correo debe seguir siendo único (409 correo_ya_registrado).
  * Desactivar un usuario tiene efecto inmediato (el middleware lee el estado
    en cada petición) y su carrito abierto pasa a 'abandonado'.
"""
import logging

from psycopg import errors

from config import database
from dao.carrito_dao import CarritoDAO
from dao.usuario_dao import UsuarioDAO
from exceptions import ConflictoError, RecursoNoEncontradoError, ValidacionError
from models.usuario import ADMINISTRADOR, ROLES
from services import paginacion, usuario_service, validacion

logger = logging.getLogger(__name__)

CAMPOS_CREAR = frozenset({"nombre", "apellido", "correo", "contrasena", "telefono", "rol"})
CAMPOS_PERSONALES = ("nombre", "apellido", "correo", "telefono")
CAMPOS_ACTUALIZAR = frozenset({"rol", "activo", *CAMPOS_PERSONALES})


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
    personales = {c: datos[c] for c in CAMPOS_PERSONALES if c in datos}
    datos_personales = usuario_service.validar_datos_perfil(personales) if personales else {}
    errores, cambios = {}, {}
    if "rol" in datos:
        cambios["rol"] = validacion.opcion(datos, "rol", "El rol", errores, ROLES)
    if "activo" in datos:
        cambios["activo"] = validacion.booleano(datos, "activo", "El campo activo", errores)
    validacion.lanzar_si_hay_errores(errores)
    if id_usuario == id_administrador and cambios:
        raise ConflictoError("No puede cambiar su propio rol ni desactivar su propia cuenta.",
                             codigo="operacion_sobre_si_mismo")

    try:
        with database.transaccion() as conn:
            administradores = []
            if cambios:
                # Antes de leer al usuario: serializa con otros cambios de administradores.
                administradores = UsuarioDAO.bloquear_administradores_activos(conn)
            actual = UsuarioDAO.obtener_por_id(conn, id_usuario)
            if actual is None:
                raise _no_encontrado()
            deja_de_ser_admin = actual.rol == ADMINISTRADOR and actual.activo and (
                cambios.get("rol", ADMINISTRADOR) != ADMINISTRADOR or cambios.get("activo") is False)
            if deja_de_ser_admin and not [i for i in administradores if i != id_usuario]:
                raise ConflictoError("Debe quedar al menos un administrador activo.", codigo="ultimo_administrador")
            if "correo" in datos_personales and UsuarioDAO.existe_correo_de_otro(
                    conn, datos_personales["correo"], id_usuario):
                raise ConflictoError(usuario_service.MENSAJE_CORREO_DUPLICADO, codigo="correo_ya_registrado")
            usuario = actual
            if datos_personales:
                usuario = UsuarioDAO.actualizar_datos_personales(conn, id_usuario, datos_personales,
                                                                 solo_activo=False)
            if cambios:
                usuario = UsuarioDAO.actualizar_rol_y_estado(conn, id_usuario, cambios)
            if cambios.get("activo") is False:
                CarritoDAO.abandonar_abiertos(conn, id_usuario)
    except errors.UniqueViolation as exc:
        raise ConflictoError(usuario_service.MENSAJE_CORREO_DUPLICADO, codigo="correo_ya_registrado") from exc
    except errors.CheckViolation as exc:
        raise ValidacionError("Revise los datos ingresados.") from exc
    logger.info("Usuario actualizado por el administrador (id_usuario=%s, campos=%s).",
                id_usuario, sorted([*cambios, *datos_personales]))
    return usuario
