"""Diagnóstico temporal de PostgreSQL (config/diagnostico_db.py).

Unitarias: nunca se conectan a Neon. psycopg.connect se sustituye por dobles;
la única conexión real es a 127.0.0.1:1 (puerto cerrado) para el pool.
"""
import logging
import threading
import time

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from app import create_app
from config import diagnostico_db as diag

PASS = "S3cr3t0-Muy-Largo-Para-Neon-9xQ"
URL = f"postgresql://fullbikers_app:{PASS}@ep-cool-darkness-123456.us-east-2.aws.neon.tech/fullbikers?sslmode=require&channel_binding=require"
FILA_OK = (1, "fullbikers_app", "fullbikers", "18.7", True, "TLSv1.3")


@pytest.fixture(autouse=True)
def procesos_limpios():
    diag._reiniciar_para_pruebas()
    yield
    diag._reiniciar_para_pruebas()


class ConexionFalsa:
    def __init__(self, fila=FILA_OK, error_consulta=None):
        self.fila = fila
        self.error_consulta = error_consulta
        self.cerrada = False
        self.read_only = None
        self.revertida = False
        self.consultas = []
        self.pgconn = type("PG", (), {"ssl_in_use": True})()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cerrada = True
        return False

    def execute(self, sql):
        self.consultas.append(sql)
        if self.error_consulta:
            raise self.error_consulta
        return self

    def fetchone(self):
        return self.fila

    def rollback(self):
        self.revertida = True


def conectar_que_devuelve(conexion, registro=None):
    def _conectar(url, **kwargs):
        if registro is not None:
            registro.append(kwargs)
        return conexion
    return _conectar


def conectar_que_falla(error):
    def _conectar(url, **kwargs):
        raise error
    return _conectar


def esperar_registros(caplog, texto, cantidad=1, limite=5.0):
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        if sum(texto in r.getMessage() for r in caplog.records) >= cantidad:
            return
        time.sleep(0.02)
    raise AssertionError(f"No apareció {texto!r} en los registros")


def todo_el_log(caplog):
    return "\n".join(r.getMessage() for r in caplog.records)


# --- Activación -------------------------------------------------------------

def test_desactivado_por_defecto(caplog):
    caplog.set_level(logging.INFO)
    app = create_app("testing")
    assert app.config["DB_DIAGNOSTICS_ENABLED"] is False
    assert diag.init_app(app) is False
    app.test_client().get("/api/health")
    time.sleep(0.1)
    assert diag.PREFIJO not in todo_el_log(caplog)


@pytest.mark.parametrize("valor,esperado", [("true", True), ("1", True), ("sí", True), ("false", False), ("0", False)])
def test_variable_de_entorno(monkeypatch, valor, esperado):
    monkeypatch.setenv("DB_DIAGNOSTICS_ENABLED", valor)
    assert create_app("testing").config["DB_DIAGNOSTICS_ENABLED"] is esperado


def test_valor_invalido_es_rechazado(monkeypatch):
    from config.settings import ConfiguracionInvalidaError

    monkeypatch.setenv("DB_DIAGNOSTICS_ENABLED", "quizas")
    with pytest.raises(ConfiguracionInvalidaError, match="DB_DIAGNOSTICS_ENABLED"):
        create_app("testing")


# --- Conexión directa ---------------------------------------------------------

def test_conexion_exitosa_en_solo_lectura_y_cerrada():
    conexion = ConexionFalsa()
    registro = []
    resultado = diag.probar_conexion_directa(URL, 7, conectar_que_devuelve(conexion, registro))
    assert resultado["resultado"] == "OK"
    assert resultado["select_1"] == 1
    assert resultado["current_user"] == "fullbikers_app"
    assert resultado["current_database"] == "fullbikers"
    assert resultado["version_servidor"] == "18.7"
    assert resultado["ssl_servidor"] is True and resultado["ssl_cliente"] is True
    assert resultado["segundos"] >= 0
    assert conexion.read_only is True and conexion.revertida and conexion.cerrada
    assert registro[0]["connect_timeout"] == 7
    consulta = conexion.consultas[0].upper()
    assert consulta.startswith("SELECT") and not any(p in consulta for p in ("INSERT", "UPDATE", "DELETE", "ALTER", "GRANT"))


def test_la_conexion_se_cierra_aunque_falle_la_consulta():
    conexion = ConexionFalsa(error_consulta=psycopg.errors.InsufficientPrivilege("permission denied for table x"))
    resultado = diag.probar_conexion_directa(URL, 5, conectar_que_devuelve(conexion))
    assert resultado["resultado"] == "FALLO"
    assert resultado["categoria"] == "permisos"
    assert resultado["sqlstate"] == "42501"
    assert conexion.cerrada


def test_fallo_de_autenticacion():
    error = psycopg.OperationalError(
        'connection to server at "ep-cool-darkness-123456.us-east-2.aws.neon.tech" (3.18.1.2), port 5432 failed: '
        'FATAL:  password authentication failed for user "fullbikers_app"'
    )
    resultado = diag.probar_conexion_directa(URL, 5, conectar_que_falla(error))
    assert resultado["categoria"] == "autenticacion"
    assert resultado["excepcion"] == "OperationalError"
    assert "password authentication failed" in resultado["mensaje"]
    assert "neon.tech" not in resultado["mensaje"] and PASS not in resultado["mensaje"]


def test_autenticacion_por_sqlstate():
    resultado = diag.probar_conexion_directa(URL, 5, conectar_que_falla(psycopg.errors.InvalidPassword("bad")))
    assert (resultado["sqlstate"], resultado["categoria"]) == ("28P01", "autenticacion")


def test_timeout_de_conexion():
    resultado = diag.probar_conexion_directa(URL, 5, conectar_que_falla(psycopg.OperationalError("connection timeout expired")))
    assert resultado["categoria"] == "red"


def test_conexion_bloqueada_no_espera_indefinidamente(monkeypatch):
    monkeypatch.setattr(diag, "_MARGEN_BLOQUEO_SEGUNDOS", 0)
    liberar = threading.Event()

    def _conectar(url, **kwargs):
        liberar.wait(5)
        raise psycopg.OperationalError("tarde")

    inicio = time.monotonic()
    resultado = diag.probar_con_limite(URL, 1, _conectar)
    liberar.set()
    assert time.monotonic() - inicio < 2.5
    assert resultado["excepcion"] == "SinRespuesta" and resultado["categoria"] == "red"


@pytest.mark.parametrize(
    "mensaje,categoria",
    [
        ('could not translate host name "ep-cool-darkness-123456.us-east-2.aws.neon.tech" to address: Name or service not known', "dns"),
        ("Temporary failure in name resolution", "dns"),
        ("connection refused", "red"),
        ("Network is unreachable", "red"),
        ("SSL connection has been closed unexpectedly", "ssl"),
        ("FATAL: too many connections for role \"fullbikers_app\"", "limite_conexiones"),
        ("FATAL: permission denied for database \"fullbikers\"", "permisos"),
        ('FATAL: role "fullbikers_app" does not exist', "autenticacion"),
        ("algo completamente distinto", "otro"),
    ],
)
def test_clasificacion_de_errores(mensaje, categoria):
    resultado = diag.probar_conexion_directa(URL, 5, conectar_que_falla(psycopg.OperationalError(mensaje)))
    assert resultado["categoria"] == categoria
    assert "neon.tech" not in resultado["mensaje"]


# --- Sanitización -------------------------------------------------------------

def test_resumen_no_expone_la_contrasena():
    resumen = diag.resumen_conninfo(URL)
    texto = repr(resumen)
    assert PASS not in texto and URL not in texto
    assert resumen["contrasena_presente"] is True
    assert resumen["contrasena_parece_marcador"] is False
    assert resumen["contrasena_longitud"] == len(PASS)
    assert resumen["usuario"] == "fullbikers_app" and resumen["base"] == "fullbikers"
    assert resumen["sslmode"] == "require" and resumen["pooler"] is False
    assert resumen["host"] == "ep-c...456.us-east-2.aws.neon.tech"
    assert resumen["huella_host"] == diag.huella("ep-cool-darkness-123456.us-east-2.aws.neon.tech")


@pytest.mark.parametrize("marcador", ["********", "<password>", "[YOUR_PASSWORD]", "password"])
def test_detecta_contrasena_de_marcador(marcador):
    url = URL.replace(PASS, marcador.replace("<", "%3C").replace(">", "%3E").replace("[", "%5B").replace("]", "%5D"))
    assert diag.resumen_conninfo(url)["contrasena_parece_marcador"] is True


def test_detecta_url_sin_contrasena_comillas_y_espacios():
    sin_clave = diag.resumen_conninfo(URL.replace(f":{PASS}", ""))
    assert sin_clave["contrasena_presente"] is False
    con_comillas = diag.resumen_conninfo(f'"{URL}"\n')
    assert con_comillas["comillas_en_bordes"] is True
    assert con_comillas["espacios_o_saltos_en_bordes"] is True
    assert diag.resumen_conninfo(None)["definida"] is False


def test_sanitizar_quita_url_contrasena_host_y_tokens():
    texto = f"fallo con {URL} clave {PASS} password={PASS} Authorization: Bearer abc.def.ghi en ep-cool-darkness-123456.us-east-2.aws.neon.tech"
    limpio = diag.sanitizar(texto, URL)
    for secreto in (PASS, "abc.def.ghi", "neon.tech", "postgresql://fullbikers_app"):
        assert secreto not in limpio


# --- Estado del pool ---------------------------------------------------------

def test_estado_pool_detecta_hilos_vivos_y_muertos():
    pool = ConnectionPool("postgresql://u:p@127.0.0.1:1/x?connect_timeout=1", min_size=1, max_size=2, open=False, name="prueba")
    diag.registrar_pool(pool)
    assert diag.estado_pool(pool)["hilos_vivos"] == 0  # sin abrir: como un worker tras fork
    pool.open(wait=False)
    try:
        estado = diag.estado_pool(pool)
        assert estado["hilos_vivos"] >= 1 and estado["hilos_internos"] >= 1
        assert estado["pool_max"] == 2
        assert estado["pid_creacion_pool"] != "-"
    finally:
        pool.close()

    class PoolTrasFork:
        closed = False
        _workers = [threading.Thread(target=lambda: None)]  # nunca iniciado: no está vivo

        def get_stats(self):
            return {"pool_min": 1, "pool_max": 5, "pool_size": 1, "requests_waiting": 3}

    estado = diag.estado_pool(PoolTrasFork())
    assert estado["hilos_internos"] == 1 and estado["hilos_vivos"] == 0 and estado["requests_waiting"] == 3
    assert diag.estado_pool(None)["pool"].startswith("no creado")


# --- Integración con la app, logs y arranque no bloqueante -------------------

def _app_con_diagnostico(monkeypatch):
    monkeypatch.setenv("DB_DIAGNOSTICS_ENABLED", "true")
    return create_app("testing")


def test_arranque_no_bloqueante_y_una_vez_por_proceso(monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    monkeypatch.setenv("DATABASE_URL", URL)
    liberar = threading.Event()
    llamadas = []

    def _conectar(url, **kwargs):
        llamadas.append(1)
        liberar.wait(3)
        return ConexionFalsa()

    monkeypatch.setattr(psycopg, "connect", _conectar)
    inicio = time.monotonic()
    app = _app_con_diagnostico(monkeypatch)
    cliente = app.test_client()
    for _ in range(3):
        assert cliente.get("/api/health").status_code == 200
    assert time.monotonic() - inicio < 1.5, "el diagnóstico no debe bloquear el arranque ni las peticiones"
    liberar.set()
    esperar_registros(caplog, "conexion_directa resultado=OK")
    time.sleep(0.2)
    assert len(llamadas) == 1, "una sola ejecución por proceso"


def test_worker_creado_por_fork_se_diagnostica_en_su_primera_peticion(monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(psycopg, "connect", lambda url, **kw: ConexionFalsa())
    monkeypatch.setenv("DATABASE_URL", URL)
    app = _app_con_diagnostico(monkeypatch)
    esperar_registros(caplog, "origen=creacion_de_la_aplicacion")
    # Simula el worker: otro pid (Gunicorn --preload hace fork tras crear la app).
    import os as os_real

    pid_worker = os_real.getpid() + 100000
    monkeypatch.setattr(diag.os, "getpid", lambda: pid_worker)
    app.test_client().get("/api/health")
    esperar_registros(caplog, "origen=primera_peticion_del_proceso")
    assert f"pid={pid_worker}" in todo_el_log(caplog)


def test_logs_con_prefijo_sin_secretos_y_visibles_con_log_level_error(monkeypatch, caplog):
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setenv("GUNICORN_CMD_ARGS", "--preload --access-logfile - --bind=0.0.0.0:10000")
    error = psycopg.OperationalError(
        f'connection to server at "ep-cool-darkness-123456.us-east-2.aws.neon.tech" failed: FATAL:  password authentication failed for user "fullbikers_app" {URL}'
    )
    monkeypatch.setattr(psycopg, "connect", conectar_que_falla(error))
    caplog.set_level(logging.DEBUG, logger="fullbikers.db_diagnostics")
    _app_con_diagnostico(monkeypatch)
    esperar_registros(caplog, "conexion_directa resultado=FALLO")
    esperar_registros(caplog, "pool ")
    log = todo_el_log(caplog)
    lineas = [r for r in caplog.records if r.name == "fullbikers.db_diagnostics"]
    assert all(r.getMessage().startswith(diag.PREFIJO) for r in lineas)
    assert "categoria=autenticacion" in log and "sqlstate=-" in log and "excepcion=OperationalError" in log
    assert "preload=True" in log and "contrasena_presente=True" in log
    assert PASS not in log and "postgresql://fullbikers_app" not in log and "neon.tech\"" not in log
    fallo = next(r for r in lineas if "conexion_directa" in r.getMessage())
    assert fallo.levelno == logging.WARNING


def test_sin_database_url_no_intenta_conectar(monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: pytest.fail("no debe conectar"))
    _app_con_diagnostico(monkeypatch)
    esperar_registros(caplog, "conexion_directa omitida")


def test_no_hay_endpoint_de_diagnostico(monkeypatch):
    app = _app_con_diagnostico(monkeypatch)
    rutas = {regla.rule for regla in app.url_map.iter_rules()}
    assert not any("diagn" in ruta for ruta in rutas)
