"""Conexión a PostgreSQL (Neon) mediante Psycopg 3 y un pool de conexiones.

Uso desde la capa de servicios:

    from config import database

    # Lecturas (o una sola sentencia):
    with database.obtener_conexion() as conn:
        productos = ProductoDAO.listar_catalogo(conn, ...)

    # Operación de negocio con varias escrituras: una sola transacción
    # compartida por todos los DAO que reciben la misma conexión.
    with database.transaccion() as conn:
        PedidoDAO.crear(conn, ...)
        InventarioDAO.registrar_salida(conn, ...)

Reglas:
  * Los DAO reciben la conexión como primer argumento y NUNCA llaman a
    commit() ni rollback(): la transacción la controla el servicio.
  * Al salir del bloque se confirma la transacción si no hubo excepción y se
    revierte si la hubo; la conexión vuelve al pool.

Ciclo de vida del pool (un pool POR PROCESO):
  * init_app() solo registra la configuración; no abre conexiones ni hilos.
  * El pool se crea en la primera petición que lo necesita, dentro del
    proceso que la atiende. Con Gunicorn, el proceso maestro (incluso con
    --preload) nunca abre conexiones: cada worker crea el suyo después del fork.
  * Si un proceso hijo hereda un pool ya abierto (fork posterior a su
    creación), no lo usa ni lo cierra: los hilos del pool no sobreviven al fork
    y cerrar sus conexiones enviaría la desconexión por sockets que siguen
    siendo del proceso padre. El hijo crea un pool nuevo.
  * La creación está protegida con un cerrojo: peticiones concurrentes del
    mismo proceso comparten un único pool.
"""
import atexit
import logging
import os
import threading
from contextlib import contextmanager

import psycopg
from flask import current_app
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from exceptions import BaseDeDatosNoDisponibleError

logger = logging.getLogger(__name__)

# Pool inyectado explícitamente (solo pruebas): app.extensions[_EXTENSION].
_EXTENSION = "fullbikers_db_pool"
# Gestor del pool por proceso (uso normal).
_GESTOR = "fullbikers_db_gestor"
# Una conexión inactiva por encima del mínimo se cierra tras este tiempo (s).
_MAX_IDLE_SEGUNDOS = 300


class GestorPool:
    """Crea y entrega el pool del proceso actual (seguro ante fork y concurrencia)."""

    def __init__(self, url, min_size, max_size, timeout, fabrica=ConnectionPool):
        self._url = url
        self._min_size = min_size
        self._max_size = max_size
        self._timeout = timeout
        self._fabrica = fabrica
        self._cerrojo = threading.Lock()
        self._pool = None
        self._pid = None
        # Pools heredados de otro proceso: se conservan sin usar ni cerrar.
        self._heredados = []
        if hasattr(os, "register_at_fork"):
            os.register_at_fork(after_in_child=self._despues_del_fork)

    @property
    def pid(self):
        return self._pid

    def _despues_del_fork(self):
        # En el hijo, el cerrojo podría haber quedado tomado por un hilo del padre.
        self._cerrojo = threading.Lock()
        if self._pool is not None:
            self._heredados.append(self._pool)
        self._pool = None
        self._pid = None

    def obtener(self):
        pid = os.getpid()
        pool = self._pool
        if pool is not None and self._pid == pid:
            return pool
        with self._cerrojo:
            if self._pool is not None and self._pid != pid:
                # Respaldo si register_at_fork no está disponible.
                self._heredados.append(self._pool)
                self._pool = None
            if self._pool is None:
                self._pool = self._crear()
                self._pid = pid
                logger.info("Pool de PostgreSQL creado en el proceso %s (min=%s, max=%s).",
                            pid, self._min_size, self._max_size)
            return self._pool

    def _crear(self):
        pool = self._fabrica(
            conninfo=self._url,
            min_size=self._min_size,
            max_size=self._max_size,
            timeout=self._timeout,
            max_idle=_MAX_IDLE_SEGUNDOS,
            kwargs={
                "row_factory": dict_row,
                "connect_timeout": self._timeout,
                "application_name": "fullbikers-api",
            },
            # Descarta conexiones cerradas por el servidor (p. ej., Neon suspendido).
            check=ConnectionPool.check_connection,
            name="fullbikers",
            open=False,
        )
        # wait=False: no bloquea si PostgreSQL no responde; las peticiones
        # esperan como máximo `timeout` y luego responden 503.
        pool.open(wait=False)
        return pool

    def cerrar(self):
        """Cierra el pool solo si pertenece a este proceso."""
        with self._cerrojo:
            pool, pid = self._pool, self._pid
            self._pool = None
            self._pid = None
        if pool is not None and pid == os.getpid():
            pool.close()


def init_app(app):
    """Registra la configuración del pool. No abre conexiones.

    Si DATABASE_URL no está definida, la aplicación arranca igualmente y los
    endpoints que usan la base responden 503.
    """
    url = app.config.get("DATABASE_URL")
    app.extensions[_EXTENSION] = None
    if not url:
        app.extensions[_GESTOR] = None
        if not app.testing:
            logger.warning("DATABASE_URL no está configurada: los endpoints que usan la base responderán 503.")
        return
    gestor = GestorPool(url, app.config["DB_POOL_MIN_SIZE"], app.config["DB_POOL_MAX_SIZE"],
                        app.config["DB_CONNECT_TIMEOUT"])
    app.extensions[_GESTOR] = gestor
    atexit.register(gestor.cerrar)


def cerrar_pool(app):
    pool = app.extensions.get(_EXTENSION)
    if pool is not None:
        pool.close()
    gestor = app.extensions.get(_GESTOR)
    if gestor is not None:
        gestor.cerrar()


def _obtener_pool():
    pool = current_app.extensions.get(_EXTENSION)
    if pool is not None:
        return pool
    gestor = current_app.extensions.get(_GESTOR)
    if gestor is None:
        raise BaseDeDatosNoDisponibleError("DATABASE_URL no está configurada.")
    return gestor.obtener()


@contextmanager
def obtener_conexion(timeout=None):
    """Presta una conexión del pool durante el bloque `with`.

    timeout: espera máxima por una conexión (s); None = DB_CONNECT_TIMEOUT.
    """
    pool = _obtener_pool()
    try:
        # pool.connection() confirma al salir sin error, revierte si hubo
        # excepción y devuelve la conexión al pool en ambos casos.
        with pool.connection(timeout=timeout) as conexion:
            yield conexion
    except PoolTimeout as exc:
        raise BaseDeDatosNoDisponibleError("No se obtuvo una conexión del pool a tiempo.") from exc


@contextmanager
def transaccion():
    """Conexión con una transacción explícita para operaciones de negocio."""
    with obtener_conexion() as conexion:
        with conexion.transaction():
            yield conexion


def verificar_conexion(timeout=None):
    """Ejecuta SELECT 1. Lanza BaseDeDatosNoDisponibleError si falla.

    timeout: espera máxima por una conexión del pool. /api/health/db usa
    DB_HEALTH_TIMEOUT (corto) para no bloquear al worker más que el health
    check de la plataforma; el resto de la API conserva DB_CONNECT_TIMEOUT.
    """
    try:
        with obtener_conexion(timeout=timeout) as conexion:
            conexion.execute("SELECT 1").fetchone()
    except psycopg.Error as exc:
        raise BaseDeDatosNoDisponibleError("PostgreSQL no respondió a SELECT 1.") from exc
