// Frescura de los datos: un solo lugar decide cuándo se vuelve a consultar.
// Ninguna pantalla muestra como vigente un precio, una existencia o un informe
// que ya cambió: lo cambiado en esta pestaña se invalida al guardar y lo que
// cambian otras personas se vuelve a pedir al entrar, al volver a la pestaña y
// (en el catálogo) cada pocos segundos mientras esté visible.

/** Precios, existencias e informes: nunca se dan por vigentes desde la caché. */
export const SIEMPRE_FRESCO = { staleTime: 0, refetchOnMount: "always", refetchOnWindowFocus: "always" };

/** Catálogo del cliente: además se actualiza solo mientras la pestaña está visible. */
export const CATALOGO_FRESCO = { ...SIEMPRE_FRESCO, refetchInterval: 20_000 };

/** Consultas cuyo contenido depende de productos, inventario, pedidos o usuarios. */
const CLAVES_NEGOCIO = [
  "principal", "productos", "producto", "carrito", "inventario", "reportes", "gestion-pedidos", "registros",
  "admin-categorias", "admin-productos", "admin-producto", "admin-usuarios", "admin-direcciones",
];

/**
 * Tras cualquier modificación (movimiento, pedido, producto, categoría, usuario,
 * dirección). Solo vuelve a pedir lo que está en pantalla; el resto queda
 * marcado como vencido y se consulta al abrirlo.
 */
export function refrescarNegocio(clienteQuery) {
  for (const clave of CLAVES_NEGOCIO) clienteQuery.invalidateQueries({ queryKey: [clave] });
}
