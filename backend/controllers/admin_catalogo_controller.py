# Administración del catálogo (RF-22 a RF-28). Rol: administrador.
#
# Categorías (RF-25), productos (RF-22, RF-23, RF-24 activo, RF-26 imagen,
# RF-28 precio) y variantes (RF-27). "Eliminar" = PATCH {"activo": false}.
# Contratos: backend/API.md §11.
from flask import Blueprint, current_app, jsonify, request

from controllers.parametros import booleano_opcional, entero_positivo, paginacion, texto_opcional
from middleware.auth import requiere_rol, usuario_actual
from models.usuario import ADMINISTRADOR
from services import admin_catalogo_service as servicio

admin_catalogo_bp = Blueprint("admin_catalogo", __name__, url_prefix="/api/admin")


def _cuerpo():
    return request.get_json(silent=True)


# ---------------------------------------------------------------- categorías
@admin_catalogo_bp.route("/categorias", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def listar_categorias():
    incluir_inactivas = booleano_opcional("incluir_inactivas", predeterminado=True)
    return jsonify({"categorias": servicio.listar_categorias(incluir_inactivas)}), 200


@admin_catalogo_bp.route("/categorias", methods=["POST"])
@requiere_rol(ADMINISTRADOR)
def crear_categoria():
    return jsonify({"categoria": servicio.crear_categoria(_cuerpo())}), 201


@admin_catalogo_bp.route("/categorias/<int:id_categoria>", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def obtener_categoria(id_categoria):
    return jsonify({"categoria": servicio.obtener_categoria(id_categoria)}), 200


@admin_catalogo_bp.route("/categorias/<int:id_categoria>", methods=["PATCH"])
@requiere_rol(ADMINISTRADOR)
def actualizar_categoria(id_categoria):
    return jsonify({"categoria": servicio.actualizar_categoria(id_categoria, _cuerpo())}), 200


# ----------------------------------------------------------------- productos
@admin_catalogo_bp.route("/productos", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def listar_productos():
    busqueda = texto_opcional("busqueda", current_app.config["BUSQUEDA_LONGITUD_MAXIMA"])
    id_categoria = entero_positivo("categoria")
    activo = booleano_opcional("activo")
    pagina, por_pagina = paginacion()
    return jsonify(servicio.listar_productos(busqueda, id_categoria, activo, pagina, por_pagina)), 200


@admin_catalogo_bp.route("/productos", methods=["POST"])
@requiere_rol(ADMINISTRADOR)
def crear_producto():
    return jsonify({"producto": servicio.crear_producto(_cuerpo(), usuario_actual().id_usuario)}), 201


@admin_catalogo_bp.route("/productos/<int:id_producto>", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def obtener_producto(id_producto):
    return jsonify({"producto": servicio.obtener_producto(id_producto)}), 200


@admin_catalogo_bp.route("/productos/<int:id_producto>", methods=["PATCH"])
@requiere_rol(ADMINISTRADOR)
def actualizar_producto(id_producto):
    return jsonify({"producto": servicio.actualizar_producto(id_producto, _cuerpo())}), 200


# ----------------------------------------------------------------- variantes
@admin_catalogo_bp.route("/productos/<int:id_producto>/variantes", methods=["POST"])
@requiere_rol(ADMINISTRADOR)
def crear_variante(id_producto):
    variante = servicio.crear_variante(id_producto, _cuerpo(), usuario_actual().id_usuario)
    return jsonify({"variante": variante}), 201


@admin_catalogo_bp.route("/variantes/<int:id_variante>", methods=["PATCH"])
@requiere_rol(ADMINISTRADOR)
def actualizar_variante(id_variante):
    return jsonify({"variante": servicio.actualizar_variante(id_variante, _cuerpo())}), 200
