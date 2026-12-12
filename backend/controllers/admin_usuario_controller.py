# Administración de usuarios: alta de empleados, cambio de rol y
# activación/desactivación (borrado lógico). Rol: administrador.
# Contratos: backend/API.md §15.
from flask import Blueprint, current_app, jsonify, request

from controllers.parametros import booleano_opcional, opcion, paginacion, texto_opcional
from middleware.auth import requiere_rol, usuario_actual
from models.usuario import ADMINISTRADOR, ROLES
from services import admin_usuario_service as servicio

admin_usuario_bp = Blueprint("admin_usuarios", __name__, url_prefix="/api/admin/usuarios")


@admin_usuario_bp.route("", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def listar_usuarios():
    rol = opcion("rol", ROLES)
    activo = booleano_opcional("activo")
    busqueda = texto_opcional("busqueda", current_app.config["BUSQUEDA_LONGITUD_MAXIMA"])
    pagina, por_pagina = paginacion()
    return jsonify(servicio.listar(rol, activo, busqueda, pagina, por_pagina)), 200


@admin_usuario_bp.route("", methods=["POST"])
@requiere_rol(ADMINISTRADOR)
def crear_usuario():
    usuario = servicio.crear(request.get_json(silent=True))
    return jsonify({"usuario": usuario.to_dict_admin()}), 201


@admin_usuario_bp.route("/<int:id_usuario>", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def obtener_usuario(id_usuario):
    return jsonify({"usuario": servicio.obtener(id_usuario).to_dict_admin()}), 200


@admin_usuario_bp.route("/<int:id_usuario>", methods=["PATCH"])
@requiere_rol(ADMINISTRADOR)
def actualizar_usuario(id_usuario):
    usuario = servicio.actualizar(usuario_actual().id_usuario, id_usuario, request.get_json(silent=True))
    return jsonify({"usuario": usuario.to_dict_admin()}), 200
