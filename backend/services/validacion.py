"""Validación común de cuerpos JSON para los servicios.

Todas las funciones acumulan errores por campo en el diccionario `errores`;
el servicio lanza ValidacionError (400 "validacion") si queda alguno, de modo
que el frontend recibe todos los problemas en una sola respuesta.
"""
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from exceptions import ApiError, ValidacionError

ENTERO_MAXIMO_POSTGRES = 2_147_483_647


def exigir_objeto(datos):
    if not isinstance(datos, dict):
        raise ApiError("El cuerpo de la solicitud debe ser un objeto JSON.", codigo="solicitud_invalida")


def rechazar_campos_no_permitidos(datos, permitidos):
    """400 campo_no_permitido si el cuerpo trae campos fuera de la lista blanca."""
    no_permitidos = sorted(set(datos) - set(permitidos))
    if no_permitidos:
        raise ApiError(
            "La solicitud incluye campos no permitidos.",
            codigo="campo_no_permitido",
            detalles={"campos": no_permitidos},
        )


def exigir_algun_campo(datos, permitidos):
    if not set(datos) & set(permitidos):
        raise ValidacionError(
            "Debe enviar al menos un campo para actualizar.",
            detalles={"campos": {"_": f"Campos admitidos: {', '.join(sorted(permitidos))}."}},
        )


def lanzar_si_hay_errores(errores):
    if errores:
        raise ValidacionError("Revise los datos ingresados.", detalles={"campos": errores})


def entero_positivo(datos, campo, etiqueta, errores, maximo=ENTERO_MAXIMO_POSTGRES):
    """Entero JSON >= 1 (no se aceptan cadenas, decimales ni booleanos)."""
    valor = datos.get(campo)
    if isinstance(valor, bool) or not isinstance(valor, int) or not 1 <= valor <= maximo:
        errores[campo] = f"{etiqueta} debe ser un número entero entre 1 y {maximo}."
        return None
    return valor


def texto(datos, campo, etiqueta, errores, longitud_maxima, obligatorio=True):
    """Texto sin espacios extremos. Opcional: None, ausente o vacío -> None."""
    valor = datos.get(campo)
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        if obligatorio:
            errores[campo] = f"{etiqueta} es obligatorio."
        return None
    if not isinstance(valor, str):
        errores[campo] = f"{etiqueta} debe ser un texto."
        return None
    valor = valor.strip()
    if len(valor) > longitud_maxima:
        errores[campo] = f"{etiqueta} admite como máximo {longitud_maxima} caracteres."
        return None
    return valor


def booleano(datos, campo, etiqueta, errores):
    valor = datos.get(campo)
    if not isinstance(valor, bool):
        errores[campo] = f"{etiqueta} debe ser true o false."
        return None
    return valor


def entero(datos, campo, etiqueta, errores, minimo, maximo, obligatorio=True):
    """Entero JSON dentro de [minimo, maximo]. Opcional: ausente o null -> None."""
    valor = datos.get(campo)
    if valor is None and not obligatorio:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int) or not minimo <= valor <= maximo:
        errores[campo] = f"{etiqueta} debe ser un número entero entre {minimo} y {maximo}."
        return None
    return valor


def opcion(datos, campo, etiqueta, errores, opciones, obligatorio=True):
    """Texto dentro de una lista cerrada (sin distinguir mayúsculas)."""
    valor = datos.get(campo)
    if valor is None and not obligatorio:
        return None
    if not isinstance(valor, str) or valor.strip().lower() not in opciones:
        errores[campo] = f"{etiqueta} debe ser uno de: {', '.join(opciones)}."
        return None
    return valor.strip().lower()


# NUMERIC(14,2): como máximo 12 dígitos enteros.
_DINERO_MAXIMO = Decimal("999999999999.99")


def dinero(datos, campo, etiqueta, errores, obligatorio=True):
    """Importe >= 0 con máximo dos decimales.

    Se acepta como cadena ("450000.00", recomendado) o como número JSON.
    Devuelve Decimal; nunca float.
    """
    valor = datos.get(campo)
    if valor is None:
        if obligatorio:
            errores[campo] = f"{etiqueta} es obligatorio."
        return None
    if isinstance(valor, bool) or not isinstance(valor, (str, int, float)):
        errores[campo] = f"{etiqueta} debe ser un número o una cadena decimal."
        return None
    try:
        numero = Decimal(str(valor).strip())
    except InvalidOperation:
        errores[campo] = f"{etiqueta} debe ser un número decimal válido."
        return None
    if not numero.is_finite() or numero < 0 or numero > _DINERO_MAXIMO:
        errores[campo] = f"{etiqueta} debe estar entre 0 y {_DINERO_MAXIMO}."
        return None
    if numero != numero.quantize(Decimal("0.01")):
        errores[campo] = f"{etiqueta} admite como máximo dos decimales."
        return None
    return numero.quantize(Decimal("0.01"))


def url_http(datos, campo, etiqueta, errores, longitud_maxima=500, obligatorio=False):
    """URL absoluta http(s) sin espacios. Opcional: null o "" -> None."""
    valor = texto(datos, campo, etiqueta, errores, longitud_maxima, obligatorio)
    if valor is None:
        return None
    partes = urlsplit(valor)
    if partes.scheme not in ("http", "https") or not partes.netloc or any(c.isspace() for c in valor):
        errores[campo] = f"{etiqueta} debe ser una URL que empiece por http:// o https://."
        return None
    return valor
