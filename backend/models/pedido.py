# Clases de dominio Pedido y DetallePedido (tablas pedido y detalle_pedido).
#
# Los importes son HISTÓRICOS: precio_unitario y subtotal se copian al
# registrar el pedido y no cambian si después cambia el precio del producto.
# Nombre, referencia y características se leen del producto y la variante
# ACTUALES (el esquema no guarda una copia; ver backend/API.md §9).
from models.dinero import a_decimal, serializar_dinero

PENDIENTE = "pendiente"
CONFIRMADO = "confirmado"
EN_PREPARACION = "en_preparacion"
ENVIADO = "enviado"
ENTREGADO = "entregado"
CANCELADO = "cancelado"
ESTADOS = (PENDIENTE, CONFIRMADO, EN_PREPARACION, ENVIADO, ENTREGADO, CANCELADO)

# Transiciones válidas (database/README.md §7). enviado, entregado y cancelado
# no admiten cancelación; entregado y cancelado son estados finales.
TRANSICIONES = {
    PENDIENTE: (CONFIRMADO, CANCELADO),
    CONFIRMADO: (EN_PREPARACION, CANCELADO),
    EN_PREPARACION: (ENVIADO, CANCELADO),
    ENVIADO: (ENTREGADO,),
    ENTREGADO: (),
    CANCELADO: (),
}


def transicion_valida(actual, nuevo):
    return nuevo in TRANSICIONES.get(actual, ())


def _iso(fecha):
    return fecha.isoformat() if fecha is not None else None


class DetallePedido:
    def __init__(self, id_detalle, id_producto, id_variante, cantidad, precio_unitario, subtotal,
                 nombre=None, referencia=None, imagen=None, sku=None, talla=None, color=None,
                 compatibilidad=None, activo=True):
        self.id_detalle = id_detalle
        self.id_producto = id_producto
        self.id_variante = id_variante
        self.cantidad = int(cantidad)
        self.precio_unitario = a_decimal(precio_unitario)
        self.subtotal = a_decimal(subtotal)
        self.nombre = nombre
        self.referencia = referencia
        self.imagen = imagen
        self.sku = sku
        self.talla = talla
        self.color = color
        self.compatibilidad = compatibilidad
        self.activo = activo

    @classmethod
    def desde_fila(cls, fila):
        return cls(**fila)

    def to_dict(self):
        return {
            "id_detalle": self.id_detalle,
            "id_producto": self.id_producto,
            "id_variante": self.id_variante,
            "nombre": self.nombre,
            "referencia": self.referencia,
            "imagen": self.imagen,
            "sku": self.sku,
            "talla": self.talla,
            "color": self.color,
            "compatibilidad": self.compatibilidad,
            "cantidad": self.cantidad,
            "precio_unitario": serializar_dinero(self.precio_unitario),
            "subtotal": serializar_dinero(self.subtotal),
            "activo": self.activo,
        }


class Pedido:
    def __init__(self, id_pedido, id_usuario, id_direccion, fecha, estado, subtotal, total,
                 departamento_entrega, municipio_entrega, direccion_entrega,
                 complemento_entrega=None, codigo_postal_entrega=None, observaciones=None,
                 fecha_actualizacion=None, detalles=None, cliente=None, id_usuario_actualizacion=None,
                 activo=True, **_otros):
        self.id_pedido = id_pedido
        self.id_usuario = id_usuario
        self.id_direccion = id_direccion
        self.fecha = fecha
        self.estado = estado
        self.subtotal = a_decimal(subtotal)
        self.total = a_decimal(total)
        self.observaciones = observaciones
        self.departamento_entrega = departamento_entrega
        self.municipio_entrega = municipio_entrega
        self.direccion_entrega = direccion_entrega
        self.complemento_entrega = complemento_entrega
        self.codigo_postal_entrega = codigo_postal_entrega
        self.fecha_actualizacion = fecha_actualizacion
        self.detalles = detalles or []
        self.cliente = cliente  # solo en la vista de gestión (RF-32)
        self.id_usuario_actualizacion = id_usuario_actualizacion
        self.activo = activo
        self.actualizado_por = None  # {id_usuario, nombre, rol}: solo en la vista de gestión

    @classmethod
    def desde_fila(cls, fila, detalles=None, cliente=None):
        return cls(**fila, detalles=detalles, cliente=cliente)

    @property
    def transiciones_permitidas(self):
        return list(TRANSICIONES.get(self.estado, ()))

    def to_dict_gestion(self, stock_actual=None):
        """Vista del empleado/administrador: pedido + cliente + verificación.

        stock_actual: {id_variante: (stock, variante_activa)} informativo; el
        stock de las líneas ya se descontó al registrar el pedido.
        """
        datos = self.to_dict()
        datos["cliente"] = self.cliente
        datos["id_usuario_actualizacion"] = self.id_usuario_actualizacion
        datos["actualizado_por"] = self.actualizado_por
        datos["transiciones_permitidas"] = self.transiciones_permitidas if self.activo else []
        datos["activo"] = self.activo
        if stock_actual is not None:
            for detalle in datos["detalles"]:
                stock, activa = stock_actual.get(detalle["id_variante"], (0, False))
                detalle["stock_actual"] = stock
                detalle["variante_activa"] = activa
        return datos

    def to_dict(self):
        return {
            "id_pedido": self.id_pedido,
            "fecha": _iso(self.fecha),
            "estado": self.estado,
            "fecha_actualizacion": _iso(self.fecha_actualizacion),
            "entrega": {
                "id_direccion": self.id_direccion,
                "departamento": self.departamento_entrega,
                "municipio": self.municipio_entrega,
                "direccion": self.direccion_entrega,
                "complemento": self.complemento_entrega,
                "codigo_postal": self.codigo_postal_entrega,
            },
            "observaciones": self.observaciones,
            "detalles": [d.to_dict() for d in self.detalles],
            "cantidad_unidades": sum(d.cantidad for d in self.detalles),
            "subtotal": serializar_dinero(self.subtotal),
            "total": serializar_dinero(self.total),
        }
