# RF-10: datos personales del usuario autenticado.
#
# Consulta: GET /api/auth/me (auth_controller.py).
# Actualización: PATCH /api/perfil. Cualquier usuario autenticado (cliente,
# empleado o administrador) edita SUS datos personales: la identidad sale del
# token, nunca del cuerpo ni de la URL. Rol y estado no se modifican aquí.
from flask import Blueprint, jsonify, request

from middleware.auth import requiere_autenticacion, usuario_actual
from services import perfil_service

perfil_bp = Blueprint("perfil", __name__, url_prefix="/api/perfil")


@perfil_bp.route("", methods=["PATCH"])
@requiere_autenticacion
def actualizar_perfil():
    usuario = perfil_service.actualizar_perfil(usuario_actual().id_usuario, request.get_json(silent=True))
    return jsonify({"usuario": usuario.to_dict()}), 200
