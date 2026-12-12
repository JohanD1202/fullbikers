"""Pruebas unitarias de generación de PDF y envío de correo (sin base de
datos y sin contactar a Resend: la solicitud HTTP se sustituye)."""
import base64
import json
import socket
import urllib.error
import urllib.request

import pytest

from services import correo_service, pdf_service

RANGO = {"desde": "2026-12-01", "hasta": "2026-12-12"}
DESTINO = "destino-informes@x.test"
TOTALES_VACIOS = {"total_pedidos": 0, "pedidos_validos": 0, "pedidos_cancelados": 0, "pedidos_entregados": 0,
                  "ventas_total": "0.00", "ticket_promedio": "0.00", "unidades_vendidas": 0, "clientes_distintos": 0}

DATOS = {
    "pedidos": {
        "rango": RANGO, "totales": {**TOTALES_VACIOS, "total_pedidos": 1, "pedidos_validos": 1,
                                    "ventas_total": "450000.00", "ticket_promedio": "450000.00"},
        "por_estado": [{"estado": "pendiente", "cantidad": 1, "total": "450000.00"}],
        "total_listado": 1,
        "pedidos": [{"id_pedido": 7, "fecha": "2026-12-05T15:00:00+00:00", "estado": "pendiente",
                     "municipio_entrega": "Tuluá", "cantidad_unidades": 1, "total": "450000.00",
                     "cliente": {"nombre": "Ana María", "apellido": "Peña"}}],
    },
    "ventas": {
        "rango": RANGO, "totales": TOTALES_VACIOS,
        "serie": [{"periodo": "2026-12-01", "pedidos": 0, "ingresos": "0.00"}],
        "productos": [{"nombre": "Casco “Pro” — edición ✓", "referencia": "CAS-1", "categoria": "Cascos",
                       "unidades": 2, "ingresos": "900000.00"}],
        "categorias": [],
    },
    "inventario": {
        "rango": RANGO, "por_categoria": [], "total_bajo_stock": 0, "bajo_stock": [],
        "movimientos_por_tipo": [{"tipo": "entrada", "movimientos": 0, "unidades": 0}],
    },
}


@pytest.mark.parametrize("tipo", ["pedidos", "ventas", "inventario"])
def test_genera_pdf_valido(tipo):
    contenido = pdf_service.generar_pdf(tipo, DATOS[tipo])
    assert contenido.startswith(b"%PDF-") and contenido.rstrip().endswith(b"%%EOF")


def test_caracteres_fuera_de_latin1_no_rompen_el_pdf():
    # Comillas tipográficas, raya y ✓ no existen en Helvetica: se reemplazan.
    assert pdf_service.generar_pdf("ventas", DATOS["ventas"]).startswith(b"%PDF-")


@pytest.mark.parametrize("valor, esperado", [
    ("0.00", "$ 0"), ("450000.00", "$ 450.000"), ("1234567.50", "$ 1.234.568"), ("999.49", "$ 999"),
])
def test_formato_pesos(valor, esperado):
    assert pdf_service.pesos(valor) == esperado


def test_nombre_de_archivo():
    from datetime import date
    assert pdf_service.nombre_archivo("ventas", date(2026, 1, 1), date(2026, 1, 31)) == \
        "fullbikers-ventas-2026-01-01-a-2026-01-31.pdf"


# ---------------------------------------------------------------------------
# Correo
# ---------------------------------------------------------------------------

CLAVE = "re_clave_de_prueba_123"


class _Resend:
    """Sustituye a correo_service._enviar_solicitud y registra cada llamada."""

    def __init__(self, status=200, cuerpo=None, error=None):
        self.status, self.cuerpo, self.error = status, cuerpo or {"id": "email-123"}, error
        self.llamadas = []

    def __call__(self, datos, clave, espera, clave_idempotencia):
        self.llamadas.append({"datos": datos, "clave": clave, "espera": espera, "idempotencia": clave_idempotencia})
        if self.error:
            raise self.error
        return self.status, self.cuerpo


@pytest.fixture
def resend_configurado(app):
    app.config.update(RESEND_API_KEY=CLAVE, MAIL_FROM="FullBikers <informes@x.test>", MAIL_TO=DESTINO, MAIL_TIMEOUT=15)
    return app


def _instalar(monkeypatch, **kwargs):
    falso = _Resend(**kwargs)
    monkeypatch.setattr(correo_service, "_enviar_solicitud", falso)
    return falso


def test_envia_por_resend_con_adjunto_base64(resend_configurado, monkeypatch):
    falso = _instalar(monkeypatch)
    with resend_configurado.app_context():
        identificador = correo_service.enviar("a@x.test", "Asunto", "Cuerpo",
                                              [("i.pdf", b"%PDF-1.4 datos", "application/pdf")])
    assert identificador == "email-123"
    llamada = falso.llamadas[0]
    assert llamada["clave"] == CLAVE and llamada["espera"] == 15 and len(llamada["idempotencia"]) == 36
    datos = llamada["datos"]
    assert datos["from"] == "FullBikers <informes@x.test>" and datos["to"] == ["a@x.test"]
    assert datos["subject"] == "Asunto" and datos["text"] == "Cuerpo"
    adjunto = datos["attachments"][0]
    assert adjunto["filename"] == "i.pdf" and base64.b64decode(adjunto["content"]) == b"%PDF-1.4 datos"


def test_sin_adjuntos_no_envia_la_clave_attachments(resend_configurado, monkeypatch):
    falso = _instalar(monkeypatch)
    with resend_configurado.app_context():
        correo_service.enviar(["a@x.test", "b@x.test"], "A", "B")
    assert "attachments" not in falso.llamadas[0]["datos"] and falso.llamadas[0]["datos"]["to"] == ["a@x.test", "b@x.test"]


@pytest.mark.parametrize("config", [{"RESEND_API_KEY": None}, {"MAIL_FROM": None}, {"RESEND_API_KEY": ""}, {"MAIL_TO": None}])
def test_sin_configuracion_responde_503_sin_llamar_a_resend(resend_configurado, monkeypatch, config):
    falso = _instalar(monkeypatch)
    resend_configurado.config.update(config)
    with resend_configurado.app_context():
        with pytest.raises(correo_service.CorreoNoConfiguradoError) as exc:
            correo_service.enviar("a@x.test", "A", "B")
    assert exc.value.status_code == 503 and falso.llamadas == []


@pytest.mark.parametrize("destinatarios", [[], ["a@x.test"] * 51])
def test_cantidad_de_destinatarios_invalida(resend_configurado, monkeypatch, destinatarios):
    falso = _instalar(monkeypatch)
    with resend_configurado.app_context():
        with pytest.raises(ValueError):
            correo_service.enviar(destinatarios, "A", "B")
    assert falso.llamadas == []


@pytest.mark.parametrize("status, nombre, motivo", [
    (401, "missing_api_key", "configuracion_remitente"),
    (403, "validation_error", "configuracion_remitente"),
    (422, "invalid_parameter", "solicitud_rechazada"),
    (429, "rate_limit_exceeded", "limite_de_envios"),
    (500, "application_error", "servicio_no_disponible"),
    (503, "service_unavailable", "servicio_no_disponible"),
])
def test_rechazo_de_resend_responde_502_sin_filtrar_detalles(resend_configurado, monkeypatch, caplog,
                                                             status, nombre, motivo):
    _instalar(monkeypatch, status=status, cuerpo={"statusCode": status, "name": nombre,
                                                  "message": f"cuenta propietario@x.test {CLAVE}"})
    with resend_configurado.app_context():
        with pytest.raises(correo_service.CorreoNoEnviadoError) as exc:
            correo_service.enviar("a@x.test", "A", "B")
    assert exc.value.status_code == 502 and exc.value.detalles == {"motivo": motivo}
    assert CLAVE not in caplog.text and "propietario" not in caplog.text
    assert CLAVE not in exc.value.mensaje and "propietario" not in exc.value.mensaje


def test_respuesta_200_sin_id_se_considera_fallida(resend_configurado, monkeypatch):
    _instalar(monkeypatch, cuerpo={"inesperado": True})
    with resend_configurado.app_context():
        with pytest.raises(correo_service.CorreoNoEnviadoError):
            correo_service.enviar("a@x.test", "A", "B")


@pytest.mark.parametrize("error", [socket.timeout("timed out"), TimeoutError(),
                                   urllib.error.URLError("sin red"), ConnectionResetError()])
def test_tiempo_de_espera_o_red_responde_502(resend_configurado, monkeypatch, error):
    _instalar(monkeypatch, error=error)
    with resend_configurado.app_context():
        with pytest.raises(correo_service.CorreoNoEnviadoError) as exc:
            correo_service.enviar("a@x.test", "A", "B")
    assert exc.value.status_code == 502


def test_adjunto_demasiado_grande_no_se_envia(resend_configurado, monkeypatch):
    falso = _instalar(monkeypatch)
    monkeypatch.setattr(correo_service, "MAX_BYTES_ADJUNTOS", 10)
    with resend_configurado.app_context():
        with pytest.raises(correo_service.CorreoNoEnviadoError):
            correo_service.enviar("a@x.test", "A", "B", [("i.pdf", b"x" * 100, "application/pdf")])
    assert falso.llamadas == []


class _RespuestaHTTP:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return b'{"id": "email-456"}'


def test_solicitud_http_a_resend(resend_configurado, monkeypatch):
    """Verifica la solicitud real que se construiría (URL, cabeceras, JSON, tiempo de espera) sin red."""
    capturada = {}

    def _urlopen(solicitud, timeout):
        capturada.update(solicitud=solicitud, timeout=timeout)
        return _RespuestaHTTP()

    monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
    with resend_configurado.app_context():
        assert correo_service.enviar("a@x.test", "A", "B", [("i.pdf", b"%PDF", "application/pdf")]) == "email-456"
    solicitud = capturada["solicitud"]
    assert solicitud.full_url == "https://api.resend.com/emails" and solicitud.get_method() == "POST"
    assert solicitud.get_header("Authorization") == f"Bearer {CLAVE}"
    assert solicitud.get_header("Content-type") == "application/json"
    assert solicitud.get_header("User-agent") == correo_service.USER_AGENT
    assert solicitud.get_header("Idempotency-key")
    assert json.loads(solicitud.data)["attachments"][0]["filename"] == "i.pdf"
    assert capturada["timeout"] == 15


def test_error_http_de_resend_se_lee_sin_excepcion(resend_configurado, monkeypatch):
    import io

    def _urlopen(solicitud, timeout):
        raise urllib.error.HTTPError(solicitud.full_url, 403, "Forbidden", {},
                                     io.BytesIO(b'{"statusCode":403,"name":"validation_error","message":"x"}'))

    monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
    with resend_configurado.app_context():
        with pytest.raises(correo_service.CorreoNoEnviadoError) as exc:
            correo_service.enviar("a@x.test", "A", "B")
    assert exc.value.detalles == {"motivo": "configuracion_remitente"}


def test_configuracion_de_correo_desde_variables(monkeypatch):
    from config.settings import obtener_configuracion
    monkeypatch.setenv("RESEND_API_KEY", CLAVE)
    monkeypatch.setenv("MAIL_FROM", "FullBikers <informes@x.test>")
    monkeypatch.setenv("MAIL_TO", "  Destino-Informes@X.test ")
    monkeypatch.setenv("MAIL_TIMEOUT", "30")
    config = obtener_configuracion("development")
    assert config.RESEND_API_KEY == CLAVE and config.MAIL_FROM == "FullBikers <informes@x.test>"
    assert config.MAIL_TO == DESTINO
    assert config.MAIL_TIMEOUT == 30


@pytest.mark.parametrize("valor", ["no-es-correo", "a@b", "a@x.test,b@x.test", "x" * 300 + "@x.test"])
def test_mail_to_invalido_impide_arrancar(monkeypatch, valor):
    from config.settings import ConfiguracionInvalidaError, obtener_configuracion
    monkeypatch.setenv("MAIL_TO", valor)
    with pytest.raises(ConfiguracionInvalidaError, match="MAIL_TO") as exc:
        obtener_configuracion("development")
    assert valor not in str(exc.value)


def test_mail_to_ausente_es_none(monkeypatch):
    from config.settings import obtener_configuracion
    assert obtener_configuracion("development").MAIL_TO is None


# --- Endpoints: destinatario fijo (MAIL_TO) ---------------------------------

@pytest.fixture
def pdf_falso(monkeypatch):
    from controllers import reporte_controller
    monkeypatch.setattr(reporte_controller, "_generar_pdf", lambda tipo, desde, hasta: (b"%PDF-1.4 x", f"fullbikers-{tipo}.pdf"))


@pytest.mark.parametrize("cuerpo", [
    {"tipo": "ventas"},
    {"tipo": "ventas", "destinatario": "otro@x.test"},
    {"tipo": "ventas", "destinatario": "no-es-correo"},
    {"tipo": "ventas", "destinatario": ["a@x.test", "b@x.test"]},
])
def test_envio_usa_siempre_mail_to(resend_configurado, monkeypatch, pdf_falso, cabeceras, cuerpo):
    falso = _instalar(monkeypatch)
    respuesta = resend_configurado.test_client().post("/api/reportes/enviar", json=cuerpo, headers=cabeceras["administrador"])
    assert respuesta.status_code == 200, respuesta.get_json()
    assert respuesta.get_json()["destinatario"] == DESTINO
    assert falso.llamadas[0]["datos"]["to"] == [DESTINO]
    adjunto = falso.llamadas[0]["datos"]["attachments"][0]
    assert base64.b64decode(adjunto["content"]).startswith(b"%PDF-")


def test_envio_sin_mail_to_responde_503_sin_generar_pdf(resend_configurado, monkeypatch, cabeceras):
    from controllers import reporte_controller
    falso = _instalar(monkeypatch)
    monkeypatch.setattr(reporte_controller, "_generar_pdf", lambda *a: pytest.fail("no debe generar el PDF"))
    resend_configurado.config["MAIL_TO"] = None
    respuesta = resend_configurado.test_client().post(
        "/api/reportes/enviar", json={"tipo": "ventas", "destinatario": "otro@x.test"}, headers=cabeceras["administrador"])
    assert respuesta.status_code == 503 and respuesta.get_json()["error"]["codigo"] == "correo_no_configurado"
    assert falso.llamadas == []


def test_correo_destino_en_solo_lectura(resend_configurado, cabeceras):
    cliente = resend_configurado.test_client()
    respuesta = cliente.get("/api/reportes/correo-destino", headers=cabeceras["administrador"])
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"destinatario": DESTINO, "configurado": True}
    resend_configurado.config["RESEND_API_KEY"] = None
    assert cliente.get("/api/reportes/correo-destino", headers=cabeceras["administrador"]).get_json() == {
        "destinatario": DESTINO, "configurado": False}


def test_correo_destino_sin_configuracion(client, cabeceras):
    respuesta = client.get("/api/reportes/correo-destino", headers=cabeceras["administrador"])
    assert respuesta.get_json() == {"destinatario": None, "configurado": False}


def test_correo_destino_solo_administrador(client, cabeceras):
    assert client.get("/api/reportes/correo-destino").status_code == 401
    for rol in ("cliente", "empleado"):
        assert client.get("/api/reportes/correo-destino", headers=cabeceras[rol]).status_code == 403
