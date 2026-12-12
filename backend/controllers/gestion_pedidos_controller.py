# Gestión operativa de pedidos (RF-32, RF-33). Roles: empleado y administrador.
# Contratos: backend/API.md §13.
from flask import Blueprint, current_app, jsonify, request

from controllers.parametros import fecha_opcional, opcion, paginacion, rango_fechas, texto_opcional
from middleware.auth import requiere_rol, usuario_actual
from models.pedido import ESTADOS
from models.usuario import EMPLEADO
from services import gestion_pedidos_service as servicio

gestion_pedidos_bp = Blueprint("gestion_pedidos", __name__, url_prefix="/api/gestion/pedidos")


@gestion_pedidos_bp.route("", methods=["GET"])
@requiere_rol(EMPLEADO)
def listar_pedidos():
    """RF-32: listado de pedidos recibidos (filtros: estado, desde, hasta, busqueda)."""
    estado = opcion("estado", ESTADOS)
    if fecha_opcional("desde") or fecha_opcional("hasta"):
        desde, hasta = rango_fechas()
    else:
        desde = hasta = None
    busqueda = texto_opcional("busqueda", current_app.config["BUSQUEDA_LONGITUD_MAXIMA"])
    pagina, por_pagina = paginacion()
    return jsonify(servicio.listar_pedidos(estado, desde, hasta, busqueda, pagina, por_pagina)), 200


@gestion_pedidos_bp.route("/<int:id_pedido>", methods=["GET"])
@requiere_rol(EMPLEADO)
def obtener_pedido(id_pedido):
    """RF-32/RF-33: detalle, cliente, transiciones permitidas y verificación de stock."""
    return jsonify({"pedido": servicio.obtener_pedido(id_pedido)}), 200


@gestion_pedidos_bp.route("/<int:id_pedido>/estado", methods=["PATCH"])
@requiere_rol(EMPLEADO)
def cambiar_estado(id_pedido):
    """RF-33: confirma o actualiza el estado operativo según las transiciones válidas."""
    pedido = servicio.cambiar_estado(id_pedido, request.get_json(silent=True), usuario_actual().id_usuario)
    return jsonify({"pedido": pedido}), 200
