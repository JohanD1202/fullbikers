# Administración de direcciones de cualquier usuario (CRUD con borrado lógico).
# Rol: administrador. El cliente gestiona las suyas en direccion_controller.py.
# Contratos: backend/API.md §15.2.
from flask import Blueprint, current_app, jsonify, request

from controllers.parametros import booleano_opcional, entero_positivo, paginacion, texto_opcional
from middleware.auth import requiere_rol
from models.usuario import ADMINISTRADOR
from services import admin_direccion_service as servicio

admin_direccion_bp = Blueprint("admin_direcciones", __name__, url_prefix="/api/admin")


@admin_direccion_bp.route("/direcciones", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def listar_direcciones():
    busqueda = texto_opcional("busqueda", current_app.config["BUSQUEDA_LONGITUD_MAXIMA"])
    pagina, por_pagina = paginacion()
    return jsonify(servicio.listar(entero_positivo("id_usuario"), booleano_opcional("activo"), busqueda,
                                   pagina, por_pagina)), 200


@admin_direccion_bp.route("/usuarios/<int:id_usuario>/direcciones", methods=["POST"])
@requiere_rol(ADMINISTRADOR)
def crear_direccion(id_usuario):
    return jsonify({"direccion": servicio.crear(id_usuario, request.get_json(silent=True))}), 201


@admin_direccion_bp.route("/direcciones/<int:id_direccion>", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def obtener_direccion(id_direccion):
    return jsonify({"direccion": servicio.obtener(id_direccion)}), 200


@admin_direccion_bp.route("/direcciones/<int:id_direccion>", methods=["PATCH"])
@requiere_rol(ADMINISTRADOR)
def actualizar_direccion(id_direccion):
    """Edita la dirección o la desactiva/reactiva ({"activo": bool}). Nunca DELETE."""
    return jsonify({"direccion": servicio.actualizar(id_direccion, request.get_json(silent=True))}), 200
