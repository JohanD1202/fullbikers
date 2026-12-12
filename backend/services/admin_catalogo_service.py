"""Administración del catálogo: categorías, productos, variantes, imágenes y
precios (RF-22 a RF-28). Solo el administrador.

Reglas:
  * Nunca DELETE: desactivar = activo = false (producto, categoría, variante).
  * El stock no se edita aquí. Una variante nueva nace con stock 0; si se
    indica `stock_inicial`, se registra una ENTRADA de inventario en la misma
    transacción (motivo "Inventario inicial"), con el administrador como
    responsable. Los cambios posteriores van por /api/inventario/movimientos.
  * Todo producto tiene al menos una variante: si al crearlo no se envían
    variantes, se crea la variante base (talla, color y compatibilidad NULL)
    con SKU = referencia.
  * Cambiar el precio (RF-28) no altera pedidos anteriores: detalle_pedido
    guarda su propio precio_unitario.
  * Imagen (RF-26): el esquema guarda una URL por producto (producto.imagen);
    el binario se aloja fuera de la API (CDN, almacenamiento de objetos).
"""
import logging
import re

from psycopg import errors

from config import database
from dao.categoria_dao import CategoriaDAO
from dao.inventario_dao import InventarioDAO
from dao.producto_admin_dao import ProductoAdminDAO
from exceptions import ConflictoError, RecursoNoEncontradoError, ValidacionError
from services import paginacion, validacion

logger = logging.getLogger(__name__)

CAMPOS_CATEGORIA = frozenset({"nombre", "descripcion", "activo"})
CAMPOS_PRODUCTO = frozenset({"id_categoria", "nombre", "referencia", "descripcion", "marca", "precio",
                             "imagen", "activo"})
CAMPOS_PRODUCTO_CREAR = CAMPOS_PRODUCTO | {"variantes"}
CAMPOS_VARIANTE = frozenset({"talla", "color", "compatibilidad", "sku", "stock_minimo", "activo"})
CAMPOS_VARIANTE_CREAR = CAMPOS_VARIANTE | {"stock_inicial"}

# Mismo patrón que ck_variante_producto_sku_normalizado; también se exige a la referencia.
_PATRON_CODIGO = re.compile(r"^[A-Z0-9][A-Z0-9._/-]*$")
STOCK_MAXIMO = 1_000_000
MAX_VARIANTES_POR_SOLICITUD = 50
MOTIVO_INVENTARIO_INICIAL = "Inventario inicial"


def _categoria_no_encontrada():
    return RecursoNoEncontradoError("La categoría solicitada no existe.", codigo="categoria_no_encontrada")


def _producto_no_encontrado():
    return RecursoNoEncontradoError("El producto solicitado no existe.", codigo="producto_no_encontrado")


def _variante_no_encontrada():
    return RecursoNoEncontradoError("La variante solicitada no existe.", codigo="variante_no_encontrada")


def _traducir_unicidad(exc):
    """UniqueViolation de PostgreSQL -> 409 con un código estable para el frontend."""
    restriccion = getattr(getattr(exc, "diag", None), "constraint_name", None) or ""
    if "categoria_nombre" in restriccion:
        return ConflictoError("Ya existe una categoría con ese nombre.", codigo="categoria_duplicada")
    if "referencia" in restriccion:
        return ConflictoError("Ya existe un producto con esa referencia.", codigo="referencia_duplicada")
    if "sku" in restriccion:
        return ConflictoError("Ya existe una variante con ese SKU.", codigo="sku_duplicado")
    if "combinacion" in restriccion:
        return ConflictoError("El producto ya tiene una variante con esa talla, color y compatibilidad.",
                              codigo="variante_duplicada")
    return ConflictoError("El registro ya existe.", codigo="conflicto")


def _codigo(datos, campo, etiqueta, errores, longitud, obligatorio=True):
    """Referencia o SKU: se recorta y se pasa a MAYÚSCULAS; A-Z, 0-9 y . _ / -."""
    valor = validacion.texto(datos, campo, etiqueta, errores, longitud, obligatorio)
    if valor is None:
        return None
    valor = valor.upper()
    if not _PATRON_CODIGO.match(valor):
        errores[campo] = f"{etiqueta} solo admite letras, números y . _ / - (sin espacios)."
        return None
    return valor


# ---------------------------------------------------------------------------
# Categorías (RF-25)
# ---------------------------------------------------------------------------

def _validar_categoria(datos, parcial):
    errores, limpios = {}, {}
    if not parcial or "nombre" in datos:
        limpios["nombre"] = validacion.texto(datos, "nombre", "El nombre", errores, 60)
    if not parcial or "descripcion" in datos:
        limpios["descripcion"] = validacion.texto(datos, "descripcion", "La descripción", errores, 1000,
                                                  obligatorio=False)
    if "activo" in datos:
        limpios["activo"] = validacion.booleano(datos, "activo", "El campo activo", errores)
    validacion.lanzar_si_hay_errores(errores)
    return limpios


def listar_categorias(incluir_inactivas=True):
    with database.obtener_conexion() as conn:
        return CategoriaDAO.listar(conn, incluir_inactivas)


def obtener_categoria(id_categoria):
    with database.obtener_conexion() as conn:
        categoria = CategoriaDAO.obtener(conn, id_categoria)
    if categoria is None:
        raise _categoria_no_encontrada()
    return categoria


def crear_categoria(datos):
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_CATEGORIA)
    limpios = _validar_categoria(datos, parcial=False)
    try:
        with database.transaccion() as conn:
            if CategoriaDAO.existe_nombre(conn, limpios["nombre"]):
                raise ConflictoError("Ya existe una categoría con ese nombre.", codigo="categoria_duplicada")
            id_categoria = CategoriaDAO.crear(conn, limpios["nombre"], limpios["descripcion"],
                                              limpios.get("activo", True))
            categoria = CategoriaDAO.obtener(conn, id_categoria)
    except errors.UniqueViolation as exc:
        raise _traducir_unicidad(exc) from exc
    logger.info("Categoría creada (id_categoria=%s).", id_categoria)
    return categoria


def actualizar_categoria(id_categoria, datos):
    """Edita nombre/descripción o activa/desactiva (borrado lógico) la categoría."""
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_CATEGORIA)
    validacion.exigir_algun_campo(datos, CAMPOS_CATEGORIA)
    cambios = _validar_categoria(datos, parcial=True)
    try:
        with database.transaccion() as conn:
            if CategoriaDAO.obtener(conn, id_categoria) is None:
                raise _categoria_no_encontrada()
            if "nombre" in cambios and CategoriaDAO.existe_nombre(conn, cambios["nombre"], id_categoria):
                raise ConflictoError("Ya existe una categoría con ese nombre.", codigo="categoria_duplicada")
            CategoriaDAO.actualizar(conn, id_categoria, cambios)
            categoria = CategoriaDAO.obtener(conn, id_categoria)
    except errors.UniqueViolation as exc:
        raise _traducir_unicidad(exc) from exc
    logger.info("Categoría actualizada (id_categoria=%s, campos=%s).", id_categoria, sorted(cambios))
    return categoria


# ---------------------------------------------------------------------------
# Productos (RF-22, RF-23, RF-24, RF-26, RF-28)
# ---------------------------------------------------------------------------

def _validar_producto(datos, parcial):
    errores, limpios = {}, {}
    if not parcial or "id_categoria" in datos:
        limpios["id_categoria"] = validacion.entero_positivo(datos, "id_categoria", "La categoría", errores)
    if not parcial or "nombre" in datos:
        limpios["nombre"] = validacion.texto(datos, "nombre", "El nombre", errores, 150)
    if not parcial or "referencia" in datos:
        limpios["referencia"] = _codigo(datos, "referencia", "La referencia", errores, 50)
    if not parcial or "descripcion" in datos:
        limpios["descripcion"] = validacion.texto(datos, "descripcion", "La descripción", errores, 5000,
                                                  obligatorio=False)
    if not parcial or "marca" in datos:
        limpios["marca"] = validacion.texto(datos, "marca", "La marca", errores, 80, obligatorio=False)
    if not parcial or "precio" in datos:
        limpios["precio"] = validacion.dinero(datos, "precio", "El precio", errores)
    if not parcial or "imagen" in datos:
        limpios["imagen"] = validacion.url_http(datos, "imagen", "La imagen", errores)
    if "activo" in datos:
        limpios["activo"] = validacion.booleano(datos, "activo", "El campo activo", errores)
    validacion.lanzar_si_hay_errores(errores)
    return limpios


def _validar_variante(datos, parcial, campo_padre=None):
    """Valida una variante. campo_padre: prefijo para los errores dentro de una lista."""
    errores, limpios = {}, {}
    for campo, etiqueta, longitud in (("talla", "La talla", 20), ("color", "El color", 40),
                                      ("compatibilidad", "La compatibilidad", 150)):
        if not parcial or campo in datos:
            limpios[campo] = validacion.texto(datos, campo, etiqueta, errores, longitud, obligatorio=False)
    if not parcial or "sku" in datos:
        limpios["sku"] = _codigo(datos, "sku", "El SKU", errores, 60, obligatorio=not parcial)
    if not parcial or "stock_minimo" in datos:
        valor = validacion.entero(datos, "stock_minimo", "El stock mínimo", errores, 0, STOCK_MAXIMO,
                                  obligatorio=False)
        if valor is not None or not parcial:
            limpios["stock_minimo"] = 5 if valor is None else valor
    if "activo" in datos:
        limpios["activo"] = validacion.booleano(datos, "activo", "El campo activo", errores)
    if "stock_inicial" in datos:
        limpios["stock_inicial"] = validacion.entero(datos, "stock_inicial", "El stock inicial", errores,
                                                     0, STOCK_MAXIMO, obligatorio=False) or 0
    if errores and campo_padre:
        errores = {f"{campo_padre}.{campo}": texto for campo, texto in errores.items()}
    validacion.lanzar_si_hay_errores(errores)
    return limpios


def _validar_lista_variantes(variantes, referencia):
    if variantes is None:
        # Variante base: sin talla, color ni compatibilidad; SKU = referencia.
        return [{"talla": None, "color": None, "compatibilidad": None, "sku": referencia, "stock_minimo": 5}]
    if not isinstance(variantes, list) or not 1 <= len(variantes) <= MAX_VARIANTES_POR_SOLICITUD:
        raise ValidacionError("Revise los datos ingresados.", detalles={"campos": {
            "variantes": f"Debe ser una lista con entre 1 y {MAX_VARIANTES_POR_SOLICITUD} variantes."}})
    limpias = []
    for i, variante in enumerate(variantes):
        prefijo = f"variantes[{i}]"
        validacion.exigir_objeto(variante)
        validacion.rechazar_campos_no_permitidos(variante, CAMPOS_VARIANTE_CREAR)
        limpias.append(_validar_variante(variante, parcial=False, campo_padre=prefijo))
    skus = [v["sku"] for v in limpias]
    if len(set(skus)) != len(skus):
        raise ValidacionError("Revise los datos ingresados.",
                              detalles={"campos": {"variantes": "Los SKU de las variantes deben ser distintos."}})
    return limpias


def _insertar_variante(conn, id_producto, variante, id_responsable):
    if ProductoAdminDAO.existe_sku(conn, variante["sku"]):
        raise ConflictoError("Ya existe una variante con ese SKU.", codigo="sku_duplicado",
                             detalles={"sku": variante["sku"]})
    id_variante = ProductoAdminDAO.crear_variante(conn, id_producto, variante)
    stock_inicial = variante.get("stock_inicial") or 0
    if stock_inicial > 0:
        # El stock inicial también queda en la bitácora (misma transacción).
        InventarioDAO.registrar_movimiento_manual(conn, id_variante, "entrada", stock_inicial,
                                                  id_responsable, MOTIVO_INVENTARIO_INICIAL)
    return id_variante


def listar_productos(busqueda, id_categoria, activo, pagina, por_pagina):
    with database.obtener_conexion() as conn:
        total = ProductoAdminDAO.contar(conn, busqueda, id_categoria, activo)
        productos = []
        if total > paginacion.desplazamiento(pagina, por_pagina):
            productos = ProductoAdminDAO.listar(conn, busqueda, id_categoria, activo, por_pagina,
                                                paginacion.desplazamiento(pagina, por_pagina))
    return {"productos": productos, "total_resultados": total, **paginacion.metadatos(total, pagina, por_pagina)}


def obtener_producto(id_producto):
    with database.obtener_conexion() as conn:
        producto = ProductoAdminDAO.obtener(conn, id_producto)
    if producto is None:
        raise _producto_no_encontrado()
    return producto


def crear_producto(datos, id_responsable):
    """RF-22 (y RF-27): crea el producto con sus variantes en una transacción."""
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_PRODUCTO_CREAR)
    limpios = _validar_producto(datos, parcial=False)
    variantes = _validar_lista_variantes(datos.get("variantes"), limpios["referencia"])

    try:
        with database.transaccion() as conn:
            if not ProductoAdminDAO.categoria_existe(conn, limpios["id_categoria"]):
                validacion.lanzar_si_hay_errores({"id_categoria": "La categoría indicada no existe."})
            if ProductoAdminDAO.existe_referencia(conn, limpios["referencia"]):
                raise ConflictoError("Ya existe un producto con esa referencia.", codigo="referencia_duplicada")
            id_producto = ProductoAdminDAO.crear(conn, limpios)
            for variante in variantes:
                _insertar_variante(conn, id_producto, variante, id_responsable)
            producto = ProductoAdminDAO.obtener(conn, id_producto)
    except errors.UniqueViolation as exc:
        raise _traducir_unicidad(exc) from exc
    logger.info("Producto creado (id_producto=%s, variantes=%s).", id_producto, len(variantes))
    return producto


def actualizar_producto(id_producto, datos):
    """RF-23 (editar), RF-24 (activo), RF-26 (imagen) y RF-28 (precio)."""
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_PRODUCTO)
    validacion.exigir_algun_campo(datos, CAMPOS_PRODUCTO)
    cambios = _validar_producto(datos, parcial=True)

    try:
        with database.transaccion() as conn:
            if not ProductoAdminDAO.bloquear(conn, id_producto):
                raise _producto_no_encontrado()
            if "id_categoria" in cambios and not ProductoAdminDAO.categoria_existe(conn, cambios["id_categoria"]):
                validacion.lanzar_si_hay_errores({"id_categoria": "La categoría indicada no existe."})
            if "referencia" in cambios and ProductoAdminDAO.existe_referencia(conn, cambios["referencia"], id_producto):
                raise ConflictoError("Ya existe un producto con esa referencia.", codigo="referencia_duplicada")
            ProductoAdminDAO.actualizar(conn, id_producto, cambios)
            producto = ProductoAdminDAO.obtener(conn, id_producto)
    except errors.UniqueViolation as exc:
        raise _traducir_unicidad(exc) from exc
    logger.info("Producto actualizado (id_producto=%s, campos=%s).", id_producto, sorted(cambios))
    return producto


# ---------------------------------------------------------------------------
# Variantes (RF-27)
# ---------------------------------------------------------------------------

def crear_variante(id_producto, datos, id_responsable):
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_VARIANTE_CREAR)
    limpia = _validar_variante(datos, parcial=False)
    try:
        with database.transaccion() as conn:
            if not ProductoAdminDAO.bloquear(conn, id_producto):
                raise _producto_no_encontrado()
            id_variante = _insertar_variante(conn, id_producto, limpia, id_responsable)
            variante = ProductoAdminDAO.obtener_variante(conn, id_variante)
    except errors.UniqueViolation as exc:
        raise _traducir_unicidad(exc) from exc
    logger.info("Variante creada (id_variante=%s, id_producto=%s).", id_variante, id_producto)
    return variante


def actualizar_variante(id_variante, datos):
    """Edita características, SKU, umbral de stock bajo (RF-34) o activo.

    El stock NO se modifica aquí (ver /api/inventario/movimientos).
    """
    validacion.exigir_objeto(datos)
    validacion.rechazar_campos_no_permitidos(datos, CAMPOS_VARIANTE)
    validacion.exigir_algun_campo(datos, CAMPOS_VARIANTE)
    cambios = _validar_variante(datos, parcial=True)
    if "sku" in cambios and cambios["sku"] is None:
        validacion.lanzar_si_hay_errores({"sku": "El SKU es obligatorio."})
    try:
        with database.transaccion() as conn:
            if ProductoAdminDAO.obtener_variante(conn, id_variante, bloquear=True) is None:
                raise _variante_no_encontrada()
            if "sku" in cambios and ProductoAdminDAO.existe_sku(conn, cambios["sku"], id_variante):
                raise ConflictoError("Ya existe una variante con ese SKU.", codigo="sku_duplicado")
            ProductoAdminDAO.actualizar_variante(conn, id_variante, cambios)
            variante = ProductoAdminDAO.obtener_variante(conn, id_variante)
    except errors.UniqueViolation as exc:
        raise _traducir_unicidad(exc) from exc
    logger.info("Variante actualizada (id_variante=%s, campos=%s).", id_variante, sorted(cambios))
    return variante
