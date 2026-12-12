"""Diagnóstico de conexión contra el PostgreSQL LOCAL de pruebas (nunca Neon)."""
import psycopg

from config import diagnostico_db as diag


def test_conexion_directa_real_en_solo_lectura(url_bd):
    resultado = diag.probar_con_limite(url_bd, 5)
    assert resultado["resultado"] == "OK", resultado
    assert resultado["select_1"] == 1
    assert resultado["current_user"] == "fullbikers_app"
    assert resultado["current_database"] == "fullbikers"
    assert resultado["version_servidor"].startswith("18")


def test_contrasena_incorrecta_se_clasifica_como_autenticacion(url_bd):
    datos = psycopg.conninfo.conninfo_to_dict(url_bd)
    datos["password"] = "clave-incorrecta-de-prueba"
    mala = psycopg.conninfo.make_conninfo(**datos)
    resultado = diag.probar_con_limite(mala, 5)
    assert resultado["resultado"] == "FALLO"
    assert resultado["categoria"] == "autenticacion", resultado
    # psycopg no expone el SQLSTATE de los fallos al conectar (sqlstate y
    # diag.sqlstate son None): la categoría se deduce del mensaje FATAL.
    assert resultado["sqlstate"] == "-"
    assert "password authentication failed" in resultado["mensaje"]
    assert "clave-incorrecta-de-prueba" not in resultado["mensaje"]


def test_puerto_cerrado_se_clasifica_como_red():
    resultado = diag.probar_con_limite("postgresql://fullbikers_app:x@127.0.0.1:1/fullbikers?connect_timeout=2", 2)
    assert resultado["resultado"] == "FALLO" and resultado["categoria"] == "red", resultado


def test_diagnostico_completo_contra_bd_local(url_bd, app_bd):
    datos = diag.diagnosticar(url_bd, 5, app_bd.extensions.get("fullbikers_db_pool"), "prueba")
    assert datos["conexion_directa"]["resultado"] == "OK"
    assert datos["database_url"]["contrasena_presente"] is True
    assert datos["pool"]["hilos_vivos"] >= 1  # en el proceso que abrió el pool, sus hilos están vivos
