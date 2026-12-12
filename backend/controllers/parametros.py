"""Validación de parámetros de consulta (query string) para los controladores."""
import re
from datetime import date, datetime, timedelta, timezone

from flask import current_app, request

from exceptions import ParametroInvalidoError

# Límite defensivo para identificadores INTEGER de PostgreSQL.
_ENTERO_MAXIMO_POSTGRES = 2_147_483_647
# Rango máximo de los reportes (evita consultas desproporcionadas).
DIAS_MAXIMOS_RANGO = 731
DIAS_RANGO_PREDETERMINADO = 30
_PATRON_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Colombia: UTC-5 todo el año. "Hoy" se calcula en esa zona (Render usa UTC).
_ZONA_COLOMBIA = timezone(timedelta(hours=-5))


def hoy_en_colombia():
    return datetime.now(_ZONA_COLOMBIA).date()


def _invalido(nombre, mensaje):
    return ParametroInvalidoError(mensaje, detalles={"parametro": nombre})


def entero_positivo(nombre, predeterminado=None, maximo=_ENTERO_MAXIMO_POSTGRES):
    """Lee un entero >= 1 del query string. Ausente o vacío -> predeterminado."""
    valor = request.args.get(nombre, "").strip()
    if not valor:
        return predeterminado
    if not valor.isdigit() or not 1 <= int(valor) <= maximo:
        raise _invalido(nombre, f"El parámetro '{nombre}' debe ser un número entero entre 1 y {maximo}.")
    return int(valor)


def texto_opcional(nombre, longitud_maxima):
    """Lee un texto del query string sin espacios extremos. Vacío -> None."""
    valor = request.args.get(nombre, "").strip()
    if not valor:
        return None
    if len(valor) > longitud_maxima:
        raise _invalido(nombre, f"El parámetro '{nombre}' admite como máximo {longitud_maxima} caracteres.")
    return valor


def booleano_opcional(nombre, predeterminado=None):
    """'true'/'false' (también 1/0). Ausente o vacío -> predeterminado."""
    valor = request.args.get(nombre, "").strip().lower()
    if not valor:
        return predeterminado
    if valor in ("true", "1"):
        return True
    if valor in ("false", "0"):
        return False
    raise _invalido(nombre, f"El parámetro '{nombre}' debe ser true o false.")


def opcion(nombre, opciones, predeterminado=None):
    """Valor dentro de una lista cerrada. Ausente o vacío -> predeterminado."""
    valor = request.args.get(nombre, "").strip().lower()
    if not valor:
        return predeterminado
    if valor not in opciones:
        raise _invalido(nombre, f"El parámetro '{nombre}' debe ser uno de: {', '.join(opciones)}.")
    return valor


def fecha_opcional(nombre, fuente=None):
    """Fecha ISO AAAA-MM-DD. Ausente, null o vacía -> None.

    fuente: diccionario del que leer (p. ej. un cuerpo JSON); por defecto, el query string.
    """
    valor = (request.args if fuente is None else fuente).get(nombre)
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    valor = valor.strip() if isinstance(valor, str) else valor
    if not isinstance(valor, str) or not _PATRON_FECHA.match(valor):
        raise _invalido(nombre, f"El parámetro '{nombre}' debe ser una fecha con formato AAAA-MM-DD.")
    try:
        return date.fromisoformat(valor)
    except ValueError:
        raise _invalido(nombre, f"El parámetro '{nombre}' debe ser una fecha con formato AAAA-MM-DD.") from None


def rango_fechas(fuente=None, hoy=None):
    """Lee `desde` y `hasta` (ambas inclusive). Sin valores: últimos 30 días.

    Solo `desde`: hasta hoy (o el mismo día si `desde` es futura).
    Solo `hasta`: los 30 días que terminan en `hasta`.
    Valida que desde <= hasta y que el rango no supere DIAS_MAXIMOS_RANGO.
    """
    desde = fecha_opcional("desde", fuente)
    hasta = fecha_opcional("hasta", fuente)
    hoy = hoy or hoy_en_colombia()
    if hasta is None:
        hasta = max(desde, hoy) if desde else hoy
    if desde is None:
        desde = hasta - timedelta(days=DIAS_RANGO_PREDETERMINADO - 1)
    if desde > hasta:
        raise _invalido("desde", "La fecha 'desde' no puede ser posterior a 'hasta'.")
    if (hasta - desde).days + 1 > DIAS_MAXIMOS_RANGO:
        raise _invalido("hasta", f"El rango de fechas no puede superar {DIAS_MAXIMOS_RANGO} días.")
    return desde, hasta


def paginacion():
    """(pagina, por_pagina) con los límites de la configuración."""
    pagina = entero_positivo("pagina", predeterminado=1, maximo=10_000)
    por_pagina = entero_positivo(
        "por_pagina",
        predeterminado=current_app.config["PAGINA_TAMANO_PREDETERMINADO"],
        maximo=current_app.config["PAGINA_TAMANO_MAXIMO"],
    )
    return pagina, por_pagina
