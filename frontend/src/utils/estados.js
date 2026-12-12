// Estados del pedido (backend/models/pedido.py). Los textos son de la interfaz;
// las transiciones permitidas las decide SIEMPRE el backend
// (`transiciones_permitidas` en la vista de gestión).
export const ESTADOS_PEDIDO = ["pendiente", "confirmado", "en_preparacion", "enviado", "entregado", "cancelado"];

export const NOMBRE_ESTADO = {
  pendiente: "Pendiente",
  confirmado: "Confirmado",
  en_preparacion: "En preparación",
  enviado: "Enviado",
  entregado: "Entregado",
  cancelado: "Cancelado",
};

/** Tono visual de la insignia de cada estado. */
export const TONO_ESTADO = {
  pendiente: "aviso",
  confirmado: "info",
  en_preparacion: "info",
  enviado: "info",
  entregado: "exito",
  cancelado: "peligro",
};

/** Texto del botón para pasar AL estado indicado (vista de gestión). */
export const ACCION_ESTADO = {
  confirmado: "Confirmar pedido",
  en_preparacion: "Pasar a preparación",
  enviado: "Marcar como enviado",
  entregado: "Marcar como entregado",
  cancelado: "Cancelar pedido",
};

export const TIPOS_MOVIMIENTO = {
  entrada: "Entrada",
  salida: "Salida",
  ajuste: "Ajuste",
};

export const nombreEstado = (estado) => NOMBRE_ESTADO[estado] ?? estado;
