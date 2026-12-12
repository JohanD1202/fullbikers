# Reportes, estadísticas, informes PDF y envío por correo (RF-34, RF-35 y
# consultas adicionales). Rol: administrador. Contratos: backend/API.md §14.
#
# Fechas: desde/hasta (AAAA-MM-DD, inclusive, hora de Colombia). Sin fechas:
# últimos 30 días. Rango máximo: 731 días.
from flask import Blueprint, Response, jsonify, request

from controllers.parametros import entero_positivo, opcion, rango_fechas
from exceptions import ParametroInvalidoError
from middleware.auth import requiere_rol
from models.usuario import ADMINISTRADOR
from dao.reporte_dao import AGRUPACIONES
from services import correo_service, pdf_service, reporte_service, validacion

reporte_bp = Blueprint("reportes", __name__, url_prefix="/api/reportes")

# "destinatario" se sigue aceptando por compatibilidad, pero se IGNORA: el
# informe se envía siempre al correo configurado en MAIL_TO.
CAMPOS_ENVIO = frozenset({"tipo", "desde", "hasta", "destinatario"})


def _limite():
    return entero_positivo("limite", predeterminado=10, maximo=50)


@reporte_bp.route("/resumen-pedidos", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def resumen_pedidos():
    """RF-35: resumen de pedidos por rango de fechas."""
    return jsonify(reporte_service.resumen_pedidos(*rango_fechas())), 200


@reporte_bp.route("/pedidos-por-estado", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def pedidos_por_estado():
    return jsonify(reporte_service.pedidos_por_estado(*rango_fechas())), 200


@reporte_bp.route("/ventas", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def ventas():
    desde, hasta = rango_fechas()
    agrupacion = opcion("agrupacion", tuple(AGRUPACIONES), predeterminado="dia")
    return jsonify(reporte_service.ventas(desde, hasta, agrupacion)), 200


@reporte_bp.route("/productos-mas-vendidos", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def productos_mas_vendidos():
    return jsonify(reporte_service.productos_mas_vendidos(*rango_fechas(), _limite())), 200


@reporte_bp.route("/ventas-por-categoria", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def ventas_por_categoria():
    return jsonify(reporte_service.ventas_por_categoria(*rango_fechas())), 200


@reporte_bp.route("/clientes-frecuentes", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def clientes_frecuentes():
    return jsonify(reporte_service.clientes_frecuentes(*rango_fechas(), _limite())), 200


@reporte_bp.route("/inventario", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def inventario():
    return jsonify(reporte_service.inventario()), 200


@reporte_bp.route("/movimientos-inventario", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def movimientos_inventario():
    return jsonify(reporte_service.movimientos_inventario(*rango_fechas())), 200


# ------------------------------------------------------------------ PDF
def _generar_pdf(tipo, desde, hasta):
    datos = reporte_service.datos_informe(tipo, desde, hasta)
    return pdf_service.generar_pdf(tipo, datos), pdf_service.nombre_archivo(tipo, desde, hasta)


@reporte_bp.route("/<tipo>/pdf", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def descargar_pdf(tipo):
    """Informe PDF: tipo = pedidos | ventas | inventario."""
    if tipo not in reporte_service.TIPOS_REPORTE:
        raise ParametroInvalidoError(
            f"El tipo de informe debe ser uno de: {', '.join(reporte_service.TIPOS_REPORTE)}.",
            detalles={"parametro": "tipo"})
    contenido, nombre = _generar_pdf(tipo, *rango_fechas())
    return Response(contenido, mimetype="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"',
                             "Cache-Control": "no-store"})


@reporte_bp.route("/correo-destino", methods=["GET"])
@requiere_rol(ADMINISTRADOR)
def correo_destino():
    """Destinatario fijo de los informes (MAIL_TO), para mostrarlo en solo lectura."""
    return jsonify({"destinatario": correo_service.destinatario_informes(),
                    "configurado": correo_service.esta_configurado()}), 200


@reporte_bp.route("/enviar", methods=["POST"])
@requiere_rol(ADMINISTRADOR)
def enviar_informe():
    """Genera el informe PDF y lo envía por correo al destinatario fijo (MAIL_TO)."""
    datos = request.get_json(silent=True)
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_ENVIO)
    errores = {}
    tipo = validacion.opcion(datos, "tipo", "El tipo de informe", errores, reporte_service.TIPOS_REPORTE)
    validacion.lanzar_si_hay_errores(errores)
    if not correo_service.esta_configurado():
        raise correo_service.CorreoNoConfiguradoError("El envío de correo no está configurado en el servidor.")
    # Siempre MAIL_TO: cualquier destinatario enviado por el cliente se ignora.
    destinatario = correo_service.destinatario_informes()
    # Las fechas del cuerpo se validan con las mismas reglas que en la URL.
    desde, hasta = rango_fechas(fuente=datos)

    contenido, nombre = _generar_pdf(tipo, desde, hasta)
    titulo = pdf_service.TITULOS[tipo]
    correo_service.enviar(
        destinatario,
        f"FullBikers - {titulo} ({desde.isoformat()} a {hasta.isoformat()})",
        f"Adjuntamos el {titulo.lower()} de FullBikers para el periodo {desde.isoformat()} a {hasta.isoformat()}.\n\n"
        "Este correo fue generado automáticamente por el sistema FullBikers.",
        adjuntos=[(nombre, contenido, "application/pdf")],
    )
    return jsonify({"enviado": True, "destinatario": destinatario, "tipo": tipo, "archivo": nombre,
                    "rango": {"desde": desde.isoformat(), "hasta": hasta.isoformat()}}), 200
