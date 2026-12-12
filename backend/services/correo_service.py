"""Envío de correo electrónico mediante la API HTTP de Resend.

Se usa HTTPS (puerto 443) en lugar de SMTP: el plan gratuito de Render bloquea
el tráfico SMTP saliente (puertos 25, 465 y 587), pero no HTTPS.

    POST https://api.resend.com/emails
    Authorization: Bearer <RESEND_API_KEY>
    {"from", "to": [...], "subject", "text", "attachments": [{"filename", "content": <Base64>}]}

Configuración por variables de entorno (backend/.env.example):
    RESEND_API_KEY  Clave de API de Resend (re_...). Nunca en el código ni en Git.
    MAIL_FROM       Remitente en un dominio verificado en Resend, p. ej.
                    "FullBikers <informes@notificaciones.midominio.com>".
    MAIL_TIMEOUT    Segundos máximos de espera de la API (predeterminado 15).

Errores:
    Sin RESEND_API_KEY o MAIL_FROM       -> 503 correo_no_configurado.
    Resend rechaza o no responde a tiempo -> 502 correo_no_enviado.
Al log solo van el código HTTP y el nombre del error de Resend; nunca la clave,
el cuerpo del correo ni los adjuntos.

Se usa urllib (biblioteca estándar) para no añadir dependencias. En las
pruebas se sustituye `_enviar_solicitud` y nunca se contacta a Resend.
"""
import base64
import json
import logging
import socket
import urllib.error
import urllib.request
import uuid

from flask import current_app

from exceptions import ApiError

logger = logging.getLogger(__name__)

URL_RESEND = "https://api.resend.com/emails"
# Resend rechaza las solicitudes sin User-Agent.
USER_AGENT = "fullbikers-api/1.0"
MAX_DESTINATARIOS = 50                      # límite de Resend por correo
MAX_BYTES_ADJUNTOS = 40 * 1024 * 1024       # 40 MB tras codificar en Base64

_MENSAJE_NO_ENVIADO = "No fue posible enviar el correo. Intente más tarde."


class CorreoNoConfiguradoError(ApiError):
    status_code = 503
    codigo = "correo_no_configurado"


class CorreoNoEnviadoError(ApiError):
    status_code = 502
    codigo = "correo_no_enviado"


def esta_configurado():
    config = current_app.config
    return bool(config.get("RESEND_API_KEY") and config.get("MAIL_FROM") and config.get("MAIL_TO"))


def destinatario_informes():
    """Destinatario fijo de los informes (MAIL_TO), o None si no está configurado."""
    return current_app.config.get("MAIL_TO") or None


def _carga_util(remitente, destinatarios, asunto, cuerpo, adjuntos):
    datos = {"from": remitente, "to": destinatarios, "subject": asunto, "text": cuerpo}
    if adjuntos:
        # Resend deduce el tipo MIME de la extensión del nombre (".pdf").
        datos["attachments"] = [
            {"filename": nombre, "content": base64.b64encode(contenido).decode("ascii")}
            for nombre, contenido, _tipo in adjuntos
        ]
        tamano = sum(len(a["content"]) for a in datos["attachments"])
        if tamano > MAX_BYTES_ADJUNTOS:
            raise CorreoNoEnviadoError("El informe supera el tamaño máximo permitido para enviarlo por correo.")
    return datos


def _enviar_solicitud(datos, clave, espera, clave_idempotencia):
    """Hace el POST a Resend. Devuelve (status, cuerpo_json). Punto de sustitución en pruebas."""
    solicitud = urllib.request.Request(
        URL_RESEND,
        data=json.dumps(datos).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {clave}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            # Evita correos duplicados si la misma solicitud se reintenta.
            "Idempotency-Key": clave_idempotencia,
        },
    )
    try:
        with urllib.request.urlopen(solicitud, timeout=espera) as respuesta:
            return respuesta.status, json.loads(respuesta.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            cuerpo = json.loads(exc.read() or b"{}")
        except ValueError:
            cuerpo = {}
        return exc.code, cuerpo


def enviar(destinatarios, asunto, cuerpo, adjuntos=()):
    """Envía un correo de texto plano con adjuntos [(nombre, bytes, tipo_mime)].

    destinatarios: correo o lista de correos YA validados y normalizados
    (ver usuario_service.validar_correo). Devuelve el id asignado por Resend.
    """
    config = current_app.config
    if not esta_configurado():
        raise CorreoNoConfiguradoError("El envío de correo no está configurado en el servidor.")
    if isinstance(destinatarios, str):
        destinatarios = [destinatarios]
    if not destinatarios or len(destinatarios) > MAX_DESTINATARIOS:
        raise ValueError(f"Se requieren entre 1 y {MAX_DESTINATARIOS} destinatarios.")

    datos = _carga_util(config["MAIL_FROM"], list(destinatarios), asunto, cuerpo, adjuntos)
    try:
        status, respuesta = _enviar_solicitud(datos, config["RESEND_API_KEY"], config["MAIL_TIMEOUT"],
                                              str(uuid.uuid4()))
    except (socket.timeout, TimeoutError) as exc:
        logger.warning("Resend no respondió en %s s.", config["MAIL_TIMEOUT"])
        raise CorreoNoEnviadoError(_MENSAJE_NO_ENVIADO) from exc
    except (urllib.error.URLError, OSError) as exc:
        logger.warning("No se pudo contactar a Resend: %s", type(exc).__name__)
        raise CorreoNoEnviadoError(_MENSAJE_NO_ENVIADO) from exc

    if status != 200 or not isinstance(respuesta, dict) or not respuesta.get("id"):
        nombre = respuesta.get("name") if isinstance(respuesta, dict) else None
        # 401/403: clave inválida o remitente no verificado; 422: datos; 429: límite; 5xx: Resend.
        logger.warning("Resend rechazó el correo (HTTP %s, %s).", status, nombre or "sin detalle")
        raise CorreoNoEnviadoError(_MENSAJE_NO_ENVIADO, detalles={"motivo": _motivo(status)})

    logger.info("Correo enviado por Resend (id=%s, adjuntos=%s).", respuesta["id"], len(adjuntos))
    return respuesta["id"]


def _motivo(status):
    """Motivo genérico y seguro para el frontend (sin datos de la cuenta)."""
    if status in (401, 403):
        return "configuracion_remitente"
    if status == 429:
        return "limite_de_envios"
    if status in (400, 422):
        return "solicitud_rechazada"
    return "servicio_no_disponible"
