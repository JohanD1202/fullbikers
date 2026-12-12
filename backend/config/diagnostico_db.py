"""Diagnóstico TEMPORAL de la conexión a PostgreSQL (DB_DIAGNOSTICS_ENABLED).

Objetivo: averiguar desde Render (sin Shell) por qué el pool responde
PoolTimeout. Desactivado por defecto; con DB_DIAGNOSTICS_ENABLED=true, cada
proceso de la API registra UNA vez, con el prefijo [DB_DIAGNOSTICS]:

  1. El proceso: pid, ppid, si Gunicorn recibe --preload (Render lo añade por
     defecto en GUNICORN_CMD_ARGS) y los niveles efectivos de logging.
  2. Un resumen SEGURO de DATABASE_URL: host abreviado y su huella, base,
     usuario, sslmode, si hay contraseña y si parece un marcador. Nunca la
     contraseña ni la cadena completa.
  3. Una conexión DIRECTA con psycopg.connect() (sin el pool), en solo
     lectura: SELECT 1, current_user, current_database(), versión y SSL.
  4. El estado del pool de ESTE proceso: estadísticas y si sus hilos
     internos siguen vivos (tras un fork no lo están).

No bloquea el arranque ni las peticiones: todo corre en un hilo daemon con
tiempo límite. En el proceso que crea la aplicación se lanza al crearla; en
un worker creado por fork (Gunicorn --preload) se lanza en su primera
petición. No expone ningún endpoint.
"""
import hashlib
import logging
import os
import re
import sys
import threading
import time
from urllib.parse import unquote

import psycopg
from psycopg.conninfo import conninfo_to_dict

from config.logs import ocultar_datos_sensibles

PREFIJO = "[DB_DIAGNOSTICS]"
logger = logging.getLogger("fullbikers.db_diagnostics")

# Margen sobre connect_timeout antes de declarar la conexión "bloqueada"
# (p. ej., una resolución DNS que no termina: no la acota connect_timeout).
_MARGEN_BLOQUEO_SEGUNDOS = 5

_procesos_diagnosticados = set()
_cerrojo = threading.Lock()

# Contraseñas que delatan una cadena copiada sin la contraseña real.
_MARCADORES_CONTRASENA = ("password", "contraseña", "contrasena", "your_password", "<", ">", "[", "]", "{", "}")


# ---------------------------------------------------------------------------
# Resumen seguro de la cadena de conexión
# ---------------------------------------------------------------------------

def huella(texto):
    """Primeros 8 hex del SHA-256: permite comparar valores sin mostrarlos."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:8] if texto else "-"


def abreviar_host(host):
    """ep-cool-darkness-123456.us-east-2.aws.neon.tech -> ep-c...456.us-east-2.aws.neon.tech"""
    if not host:
        return "-"
    primero, _, resto = host.partition(".")
    corto = primero if len(primero) <= 8 else f"{primero[:4]}...{primero[-3:]}"
    return f"{corto}.{resto}" if resto else corto


def contrasena_parece_marcador(contrasena):
    if not contrasena:
        return False
    limpia = contrasena.strip().lower()
    if set(limpia) <= {"*", "•", "x"}:
        return True
    return any(marca in limpia for marca in _MARCADORES_CONTRASENA)


def resumen_conninfo(url_cruda):
    """Datos útiles de DATABASE_URL, sin secretos. url_cruda: valor tal cual del entorno."""
    resumen = {
        "definida": bool(url_cruda and url_cruda.strip()),
        "espacios_o_saltos_en_bordes": bool(url_cruda) and url_cruda != url_cruda.strip(),
        "comillas_en_bordes": bool(url_cruda) and url_cruda.strip()[:1] in "\"'" and url_cruda.strip()[-1:] in "\"'",
    }
    if not resumen["definida"]:
        return resumen
    try:
        datos = conninfo_to_dict(url_cruda.strip())
    except psycopg.Error as exc:
        resumen["formato_valido"] = False
        resumen["error_formato"] = sanitizar(str(exc), url_cruda)
        return resumen
    contrasena = datos.get("password") or ""
    host = datos.get("host") or ""
    resumen.update({
        "formato_valido": True,
        "host": abreviar_host(host),
        "huella_host": huella(host),
        "pooler": "-pooler" in host,
        "puerto": datos.get("port") or "5432",
        "base": datos.get("dbname") or "-",
        "usuario": datos.get("user") or "-",
        "sslmode": datos.get("sslmode") or "-",
        "channel_binding": datos.get("channel_binding") or "-",
        "options": "presente" if datos.get("options") else "-",
        "contrasena_presente": bool(contrasena),
        "contrasena_longitud": len(contrasena),
        "contrasena_parece_marcador": contrasena_parece_marcador(contrasena),
        "contrasena_con_codificacion_url": "%" in contrasena,
        "huella_contrasena": huella(contrasena),
    })
    return resumen


def sanitizar(texto, url=None):
    """Quita contraseñas, cadenas completas, tokens y el host de un mensaje."""
    texto = ocultar_datos_sensibles(str(texto))
    if url:
        url = url.strip()
        texto = texto.replace(url, "<DATABASE_URL>")
        try:
            datos = conninfo_to_dict(url)
        except psycopg.Error:
            datos = {}
        contrasena = datos.get("password")
        if contrasena:
            for variante in {contrasena, unquote(contrasena)}:
                if len(variante) >= 3:
                    texto = texto.replace(variante, "***")
        host = datos.get("host")
        if host:
            texto = texto.replace(host, f"<host {huella(host)}>")
    # Cualquier otra URI postgres que haya quedado: solo el esquema.
    texto = re.sub(r"postgres(?:ql)?://\S+", "postgresql://<oculto>", texto, flags=re.IGNORECASE)
    return " ".join(texto.split())


# ---------------------------------------------------------------------------
# Clasificación de errores
# ---------------------------------------------------------------------------

_CATEGORIAS = (
    ("autenticacion", ("28P01", "28000"), (
        "password authentication failed", "no password supplied", "authentication failed",
        "scram", "channel binding", "password is required",
    )),
    ("permisos", ("42501",), ("permission denied", "must have connect", "not permitted to log in")),
    ("limite_conexiones", ("53300",), ("too many connections", "remaining connection slots", "connection limit exceeded")),
    ("dns", (), (
        "could not translate host name", "name or service not known", "temporary failure in name resolution",
        "nodename nor servname", "getaddrinfo", "no address associated", "name resolution",
    )),
    ("ssl", (), ("ssl", "certificate", "tls", "sslmode")),
    ("red", ("08001", "08006"), (
        "timeout expired", "timed out", "connection refused", "network is unreachable", "no route to host",
        "could not connect", "server closed the connection unexpectedly", "connection reset", "bloqueada",
    )),
)


def clasificar_error(exc):
    """autenticacion | permisos | limite_conexiones | dns | ssl | red | otro"""
    sqlstate = getattr(exc, "sqlstate", None)
    mensaje = str(exc).lower()
    if re.search(r'role "[^"]*" does not exist', mensaje):
        return "autenticacion"
    for categoria, estados, fragmentos in _CATEGORIAS:
        if sqlstate and sqlstate in estados:
            return categoria
    for categoria, _estados, fragmentos in _CATEGORIAS:
        if any(fragmento in mensaje for fragmento in fragmentos):
            return categoria
    return "otro"


# ---------------------------------------------------------------------------
# Pruebas
# ---------------------------------------------------------------------------

_CONSULTA = (
    "SELECT 1 AS uno, current_user AS usuario, current_database() AS base, "
    "current_setting('server_version') AS version_servidor, "
    "(SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()) AS ssl_servidor, "
    "(SELECT version FROM pg_stat_ssl WHERE pid = pg_backend_pid()) AS tls"
)


def probar_conexion_directa(url, timeout, conectar=None):
    """Conexión directa (sin pool), en solo lectura. Devuelve un dict sin secretos.

    La conexión se cierra siempre (bloque with) y la transacción se revierte.
    """
    conectar = conectar or psycopg.connect
    inicio = time.monotonic()
    try:
        with conectar(url, connect_timeout=timeout, application_name="fullbikers-diagnostico") as conexion:
            conexion.read_only = True
            fila = conexion.execute(_CONSULTA).fetchone()
            ssl_cliente = getattr(conexion.pgconn, "ssl_in_use", None)
            conexion.rollback()
        valores = fila if isinstance(fila, dict) else dict(
            zip(("uno", "usuario", "base", "version_servidor", "ssl_servidor", "tls"), fila)
        )
        return {
            "resultado": "OK",
            "segundos": round(time.monotonic() - inicio, 3),
            "select_1": valores["uno"],
            "current_user": valores["usuario"],
            "current_database": valores["base"],
            "version_servidor": valores["version_servidor"],
            "ssl_servidor": valores["ssl_servidor"],
            "tls": valores["tls"],
            "ssl_cliente": ssl_cliente,
        }
    except Exception as exc:  # noqa: BLE001 - el diagnóstico debe informar cualquier fallo
        return {
            "resultado": "FALLO",
            "segundos": round(time.monotonic() - inicio, 3),
            "excepcion": type(exc).__name__,
            "sqlstate": getattr(exc, "sqlstate", None) or "-",
            "categoria": clasificar_error(exc),
            "mensaje": sanitizar(exc, url),
        }


def probar_con_limite(url, timeout, conectar=None):
    """Ejecuta la prueba en un hilo y no espera más de timeout + margen."""
    resultado = {}

    def _trabajo():
        resultado.update(probar_conexion_directa(url, timeout, conectar))

    hilo = threading.Thread(target=_trabajo, name="db-diagnostico-conexion", daemon=True)
    inicio = time.monotonic()
    hilo.start()
    hilo.join(timeout + _MARGEN_BLOQUEO_SEGUNDOS)
    if hilo.is_alive():
        return {
            "resultado": "FALLO",
            "segundos": round(time.monotonic() - inicio, 3),
            "excepcion": "SinRespuesta",
            "sqlstate": "-",
            "categoria": "red",
            "mensaje": (
                f"La conexión directa sigue bloqueada tras {timeout + _MARGEN_BLOQUEO_SEGUNDOS} s "
                "(connect_timeout no acota la resolución DNS ni algunos bloqueos de red)."
            ),
        }
    return resultado


def estado_pool(pool):
    """Estadísticas del pool de este proceso y si sus hilos internos están vivos."""
    if pool is None:
        return {"pool": "no creado (DATABASE_URL ausente)"}
    hilos = list(getattr(pool, "_workers", None) or [])
    try:
        estadisticas = pool.get_stats()
    except Exception as exc:  # noqa: BLE001
        estadisticas = {"error": type(exc).__name__}
    claves = ("pool_min", "pool_max", "pool_size", "pool_available", "requests_waiting",
              "requests_num", "requests_errors", "connections_num", "connections_errors", "connections_lost")
    return {
        "cerrado": getattr(pool, "closed", None),
        "hilos_internos": len(hilos),
        "hilos_vivos": sum(1 for h in hilos if h.is_alive()),
        "pid_creacion_pool": _PID_CREACION_POOL.get(id(pool), "-"),
        **{clave: estadisticas.get(clave, 0) for clave in claves},
    }


# pid del proceso donde se abrió cada pool (lo registra init_app).
_PID_CREACION_POOL = {}


def contexto_proceso(origen):
    argumentos = os.getenv("GUNICORN_CMD_ARGS", "")
    raiz = logging.getLogger()
    return {
        "origen": origen,
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "ejecutable": os.path.basename(sys.argv[0]) if sys.argv else "-",
        "servidor": os.getenv("SERVER_SOFTWARE", "-"),
        "gunicorn_cmd_args": sanitizar(argumentos) if argumentos else "-",
        "preload": "--preload" in argumentos.split() or "--preload" in sys.argv,
        "python": sys.version.split()[0],
        "psycopg": psycopg.__version__,
        "libpq": psycopg.pq.version(),
        "nivel_log_raiz": logging.getLevelName(raiz.level),
        "manejadores_raiz": len(raiz.handlers),
        "nivel_efectivo_psycopg_pool": logging.getLevelName(logging.getLogger("psycopg.pool").getEffectiveLevel()),
    }


def _formatear(datos):
    return " ".join(f"{clave}={valor}" for clave, valor in datos.items())


def diagnosticar(url, timeout, pool, origen, conectar=None):
    """Ejecuta el diagnóstico completo y lo registra. Devuelve los datos (para pruebas)."""
    proceso = contexto_proceso(origen)
    logger.info("%s proceso %s", PREFIJO, _formatear(proceso))
    conninfo = resumen_conninfo(url)
    logger.info("%s database_url %s", PREFIJO, _formatear(conninfo))
    if not conninfo["definida"] or not conninfo.get("formato_valido"):
        logger.warning("%s conexion_directa omitida: DATABASE_URL ausente o con formato inválido", PREFIJO)
        return {"proceso": proceso, "database_url": conninfo, "conexion_directa": None, "pool": estado_pool(pool)}

    conexion = probar_con_limite(url.strip(), timeout, conectar)
    nivel = logging.INFO if conexion["resultado"] == "OK" else logging.WARNING
    logger.log(nivel, "%s conexion_directa %s", PREFIJO, _formatear(conexion))

    pool_estado = estado_pool(pool)
    logger.info("%s pool %s", PREFIJO, _formatear(pool_estado))
    return {"proceso": proceso, "database_url": conninfo, "conexion_directa": conexion, "pool": pool_estado}


# ---------------------------------------------------------------------------
# Integración con la aplicación
# ---------------------------------------------------------------------------

def _lanzar_una_vez(app, origen, conectar=None):
    """Lanza el diagnóstico en segundo plano si este proceso aún no lo hizo."""
    pid = os.getpid()
    with _cerrojo:
        if pid in _procesos_diagnosticados:
            return None
        _procesos_diagnosticados.add(pid)
    url = os.getenv("DATABASE_URL") or app.config.get("DATABASE_URL") or ""
    timeout = app.config["DB_CONNECT_TIMEOUT"]
    pool = app.extensions.get("fullbikers_db_pool")
    hilo = threading.Thread(
        target=_diagnosticar_seguro, args=(url, timeout, pool, origen, conectar),
        name="db-diagnostico", daemon=True,
    )
    hilo.start()
    return hilo


def _diagnosticar_seguro(*args):
    try:
        diagnosticar(*args)
    except Exception as exc:  # noqa: BLE001 - el diagnóstico nunca debe tumbar la API
        logger.warning("%s error interno del diagnóstico: %s", PREFIJO, type(exc).__name__)


def registrar_pool(pool):
    _PID_CREACION_POOL[id(pool)] = os.getpid()


def init_app(app, conectar=None):
    """Activa el diagnóstico solo si DB_DIAGNOSTICS_ENABLED es verdadero."""
    if not app.config.get("DB_DIAGNOSTICS_ENABLED"):
        return False
    # Visibles aunque LOG_LEVEL sea WARNING o ERROR mientras dure el diagnóstico.
    logger.setLevel(logging.INFO)
    logging.getLogger("psycopg.pool").setLevel(logging.INFO)
    logger.warning(
        "%s ACTIVADO (temporal). Desactivar con DB_DIAGNOSTICS_ENABLED=false al terminar.", PREFIJO
    )
    _lanzar_una_vez(app, "creacion_de_la_aplicacion", conectar)

    @app.before_request
    def _diagnosticar_proceso_nuevo():
        # Un worker creado por fork (Gunicorn --preload) no hereda el hilo del
        # proceso maestro: se diagnostica en su primera petición, sin esperarlo.
        if os.getpid() not in _procesos_diagnosticados:
            _lanzar_una_vez(app, "primera_peticion_del_proceso", conectar)

    return True


def _reiniciar_para_pruebas():
    with _cerrojo:
        _procesos_diagnosticados.clear()
