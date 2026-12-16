# Gestión operativa de pedidos (RF-32, RF-33). Roles: empleado y administrador.
# Contratos: backend/API.md §13.
from flask import Blueprint, current_app, jsonify, request

from controllers.parametros import (booleano_opcional, entero_positivo, fecha_opcional, opcion, paginacion,
                                   rango_fechas, texto_opcional)
from middleware.auth import requiere_rol, usuario_actual
from models.pedido import ESTADOS
from models.usuario import ADMINISTRADOR, EMPLEADO
from services import gestion_pedidos_service as servicio

gestion_pedidos_bp = Blueprint("gestion_pedidos", __name__, url_prefix="/api/gestion/pedidos")
detalles_pedido_bp = Blueprint("detalles_pedido", __name__, url_prefix="/api/admin/detalles-pedido")
_ARCHIVO = {"vigentes": True, "archivados": False, "todos": None}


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
    # archivo=vigentes|archivados|todos: los archivados solo los consulta el administrador.
    archivo = opcion("archivo", tuple(_ARCHIVO), "vigentes") if usuario_actual().es_administrador else "vigentes"
    return jsonify(servicio.listar_pedidos(estado, desde, hasta, busqueda, pagina, por_pagina,
                                           activo=_ARCHIVO[archivo])), 200


@gestion_pedidos_bp.route("/<int:id_pedido>", methods=["GET"])
@requiere_rol(EMPLEADO)
def obtener_pedido(id_pedido):
    """RF-32/RF-33: detalle, cliente, transiciones permitidas y verificación de stock."""
    admin = usuario_actual().es_administrador
    return jsonify({"pedido": servicio.obtener_pedido(id_pedido, incluir_archivados=admin)}), 200


@gestion_pedidos_bp.route("/<int:id_pedido>", methods=["PATCH"])
@requiere_rol(EMPLEADO)
def actualizar_pedido(id_pedido):
    """Corrige observaciones y/o dirección de entrega (solo pendiente o confirmado)."""
    pedido = servicio.actualizar_pedido(id_pedido, request.get_json(silent=True), usuario_actual().id_usuario)
    return jsonify({"pedido": pedido}), 200


@gestion_pedidos_bp.route("/<int:id_pedido>/archivo", methods=["PATCH"])
@requiere_rol(ADMINISTRADOR)
def cambiar_archivo(id_pedido):
    """Archiva o restaura un pedido entregado/cancelado y sus líneas (sin tocar stock)."""
    pedido = servicio.cambiar_activo(id_pedido, request.get_json(silent=True), usuario_actual().id_usuario)
    return jsonify({"pedido": pedido}), 200


@gestion_pedidos_bp.route("/<int:id_pedido>/estado", methods=["PATCH"])
@requiere_rol(EMPLEADO)
def cambiar_estado(id_pedido):
    """RF-33: confirma o actualiza el estado operativo según las transiciones válidas."""
    pedido = servicio.cambiar_estado(id_pedido, request.get_json(silent=True), usuario_actual().id_usuario)
    return jsonify({"pedido": pedido}), 200


@detalles_pedido_bp.route("", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def listar_detalles():
    """Listado general de líneas de pedido (filtros: id_pedido, id_producto, activo)."""
    pagina, por_pagina = paginacion()
    return jsonify(servicio.listar_detalles(entero_positivo("id_pedido"), entero_positivo("id_producto"),
                                            booleano_opcional("activo"), pagina, por_pagina)), 200


@detalles_pedido_bp.route("/<int:id_detalle>", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def obtener_detalle(id_detalle):
    return jsonify({"detalle": servicio.obtener_detalle(id_detalle)}), 200
