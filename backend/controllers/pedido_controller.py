# Pedidos del usuario autenticado (RF-16 a RF-21).
#
# Rol: cliente (el administrador pasa la comprobación de rol, pero solo
# registra y consulta SUS pedidos; la gestión de pedidos de otros usuarios
# pertenece a RF-32/RF-33). Contratos: backend/API.md §9 y §10.
from flask import Blueprint, jsonify, request

from controllers.parametros import opcion, paginacion
from middleware.auth import requiere_rol, usuario_actual
from models.pedido import ESTADOS
from models.usuario import CLIENTE
from services import pedido_service

pedido_bp = Blueprint("pedidos", __name__, url_prefix="/api/pedidos")


@pedido_bp.route("", methods=["POST"])
@requiere_rol(CLIENTE)
def registrar_pedido():
    pedido = pedido_service.registrar_pedido(usuario_actual().id_usuario, request.get_json(silent=True))
    return jsonify({"pedido": pedido.to_dict()}), 201


@pedido_bp.route("/<int:id_pedido>", methods=["GET"])
@requiere_rol(CLIENTE)
def obtener_pedido(id_pedido):
    pedido = pedido_service.obtener_pedido(usuario_actual().id_usuario, id_pedido)
    return jsonify({"pedido": pedido.to_dict()}), 200


@pedido_bp.route("", methods=["GET"])
@requiere_rol(CLIENTE)
def listar_pedidos():
    """RF-20 / RF-21: historial de pedidos propios con su estado (filtro opcional por estado)."""
    estado = opcion("estado", ESTADOS)
    pagina, por_pagina = paginacion()
    return jsonify(pedido_service.listar_pedidos(usuario_actual().id_usuario, estado, pagina, por_pagina)), 200

