# Inventario (RF-29, RF-30, RF-31, RF-34). Roles: empleado y administrador.
#
# Empleado y administrador consultan existencias y registran entradas, salidas
# y ajustes (HU-18, HU-19). Archivar un movimiento es exclusivo del administrador.
# Contratos: backend/API.md §12.
from flask import Blueprint, current_app, jsonify, request

from controllers.parametros import (
    booleano_opcional, entero_positivo, fecha_opcional, opcion, paginacion, rango_fechas, texto_opcional,
)
from dao.inventario_dao import TIPOS_MOVIMIENTO
from middleware.auth import requiere_rol, usuario_actual
from models.usuario import ADMINISTRADOR, EMPLEADO
from services import inventario_service as servicio

inventario_bp = Blueprint("inventario", __name__, url_prefix="/api/inventario")


def _listar_existencias(solo_bajo_stock):
    busqueda = texto_opcional("busqueda", current_app.config["BUSQUEDA_LONGITUD_MAXIMA"])
    id_categoria = entero_positivo("categoria")
    incluir_inactivas = booleano_opcional("incluir_inactivas", predeterminado=False)
    pagina, por_pagina = paginacion()
    return servicio.listar_existencias(busqueda, id_categoria, solo_bajo_stock, incluir_inactivas,
                                       pagina, por_pagina)


@inventario_bp.route("", methods=["GET"])
@requiere_rol(EMPLEADO)
def listar_existencias():
    """Existencias actuales por variante."""
    return jsonify(_listar_existencias(solo_bajo_stock=False)), 200


@inventario_bp.route("/stock-bajo", methods=["GET"])
@requiere_rol(EMPLEADO)
def listar_stock_bajo():
    """RF-34: variantes activas con stock < stock_minimo (umbral configurable por variante)."""
    return jsonify(_listar_existencias(solo_bajo_stock=True)), 200


@inventario_bp.route("/variantes/<int:id_variante>", methods=["GET"])
@requiere_rol(EMPLEADO)
def obtener_existencia(id_variante):
    return jsonify({"variante": servicio.obtener_existencia(id_variante)}), 200


@inventario_bp.route("/movimientos", methods=["GET"])
@requiere_rol(EMPLEADO)
def listar_movimientos():
    """Kárdex. Sin desde/hasta: todos los movimientos; con alguno: rango validado."""
    if fecha_opcional("desde") or fecha_opcional("hasta"):
        desde, hasta = rango_fechas()
    else:
        desde = hasta = None
    pagina, por_pagina = paginacion()
    datos = servicio.listar_movimientos(
        id_variante=entero_positivo("id_variante"),
        tipo=opcion("tipo", TIPOS_MOVIMIENTO),
        desde=desde, hasta=hasta,
        id_pedido=entero_positivo("id_pedido"),
        pagina=pagina, por_pagina=por_pagina,
        busqueda=texto_opcional("busqueda", current_app.config["BUSQUEDA_LONGITUD_MAXIMA"]),
    )
    return jsonify(datos), 200


@inventario_bp.route("/movimientos/<int:id_movimiento>", methods=["GET"])
@requiere_rol(EMPLEADO)
def obtener_movimiento(id_movimiento):
    return jsonify({"movimiento": servicio.obtener_movimiento(id_movimiento)}), 200


@inventario_bp.route("/movimientos/<int:id_movimiento>", methods=["PATCH"])
@requiere_rol(ADMINISTRADOR)
def cambiar_activo_movimiento(id_movimiento):
    """Archiva o restaura un movimiento ({"activo": bool}). No modifica el stock."""
    movimiento = servicio.cambiar_activo_movimiento(id_movimiento, request.get_json(silent=True),
                                                    usuario_actual().id_usuario)
    return jsonify({"movimiento": movimiento}), 200


@inventario_bp.route("/movimientos", methods=["POST"])
@requiere_rol(EMPLEADO)
def registrar_movimiento():
    """RF-29 (entrada), RF-30 (salida y ajuste), RF-31 (actualiza existencias)."""
    return jsonify(servicio.registrar_movimiento(usuario_actual(), request.get_json(silent=True))), 201
