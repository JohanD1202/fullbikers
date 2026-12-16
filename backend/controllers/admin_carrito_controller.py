# Consulta de carritos y sus líneas, y archivado lógico de carritos cerrados.
# Rol: administrador. El alta y la edición las hace cada cliente sobre su propio
# carrito (carrito_controller.py). Contratos: backend/API.md §15.3.
from flask import Blueprint, current_app, jsonify, request

from controllers.parametros import booleano_opcional, entero_positivo, opcion, paginacion, texto_opcional
from middleware.auth import requiere_rol
from models.carrito import ESTADOS_CARRITO
from models.usuario import ADMINISTRADOR
from services import admin_carrito_service as servicio

admin_carrito_bp = Blueprint("admin_carritos", __name__, url_prefix="/api/admin/carritos")
detalles_carrito_bp = Blueprint("detalles_carrito", __name__, url_prefix="/api/admin/detalles-carrito")


@admin_carrito_bp.route("", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def listar_carritos():
    busqueda = texto_opcional("busqueda", current_app.config["BUSQUEDA_LONGITUD_MAXIMA"])
    pagina, por_pagina = paginacion()
    return jsonify(servicio.listar(opcion("estado", ESTADOS_CARRITO), booleano_opcional("activo"), busqueda,
                                   pagina, por_pagina)), 200


@admin_carrito_bp.route("/<int:id_carrito>", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def obtener_carrito(id_carrito):
    return jsonify({"carrito": servicio.obtener(id_carrito)}), 200


@admin_carrito_bp.route("/<int:id_carrito>", methods=["PATCH"])
@requiere_rol(ADMINISTRADOR)
def cambiar_activo(id_carrito):
    """Archiva o restaura un carrito convertido o abandonado ({"activo": bool})."""
    return jsonify({"carrito": servicio.cambiar_activo(id_carrito, request.get_json(silent=True))}), 200


@detalles_carrito_bp.route("", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def listar_detalles():
    pagina, por_pagina = paginacion()
    return jsonify(servicio.listar_detalles(entero_positivo("id_carrito"), booleano_opcional("activo"),
                                            pagina, por_pagina)), 200


@detalles_carrito_bp.route("/<int:id_detalle_carrito>", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def obtener_detalle(id_detalle_carrito):
    return jsonify({"detalle": servicio.obtener_detalle(id_detalle_carrito)}), 200
