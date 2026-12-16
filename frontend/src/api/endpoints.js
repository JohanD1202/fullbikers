// Un módulo por recurso de la API. Solo endpoints que existen en el backend
// (backend/API.md §3 a §15). Las rutas se escriben relativas a VITE_API_URL.
// Los parámetros vacíos (undefined, null, "") no se envían.
import { descargar, solicitar } from "./client";

export const authApi = {
  registrar: (datos) => solicitar("/auth/register", { metodo: "POST", cuerpo: datos }),
  iniciarSesion: (datos) => solicitar("/auth/login", { metodo: "POST", cuerpo: datos }),
  cerrarSesion: () => solicitar("/auth/logout", { metodo: "POST" }),
  yo: () => solicitar("/auth/me"),
};

export const catalogoApi = {
  principal: ({ por_pagina } = {}) => solicitar("/principal", { parametros: { por_pagina } }),
  productos: ({ categoria, busqueda, pagina, por_pagina }, senal) =>
    solicitar("/productos", { parametros: { categoria, busqueda, pagina, por_pagina }, senal }),
  producto: (id) => solicitar(`/productos/${id}`),
};

export const perfilApi = {
  actualizar: (cambios) => solicitar("/perfil", { metodo: "PATCH", cuerpo: cambios }),
};

export const direccionesApi = {
  listar: () => solicitar("/direcciones"),
  crear: (datos) => solicitar("/direcciones", { metodo: "POST", cuerpo: datos }),
  actualizar: (id, cambios) => solicitar(`/direcciones/${id}`, { metodo: "PATCH", cuerpo: cambios }),
  eliminar: (id) => solicitar(`/direcciones/${id}`, { metodo: "DELETE" }),
};

export const carritoApi = {
  obtener: () => solicitar("/carrito"),
  agregar: ({ id_producto, id_variante, cantidad }) =>
    solicitar("/carrito/items", { metodo: "POST", cuerpo: { id_producto, id_variante, cantidad } }),
  actualizar: (idDetalle, cantidad) =>
    solicitar(`/carrito/items/${idDetalle}`, { metodo: "PATCH", cuerpo: { cantidad } }),
  retirar: (idDetalle) => solicitar(`/carrito/items/${idDetalle}`, { metodo: "DELETE" }),
};

export const pedidosApi = {
  registrar: ({ id_direccion, observaciones }) =>
    solicitar("/pedidos", { metodo: "POST", cuerpo: { id_direccion, observaciones: observaciones || null } }),
  obtener: (id) => solicitar(`/pedidos/${id}`),
  /** RF-20/RF-21: historial propio. */
  listar: ({ estado, pagina, por_pagina } = {}, senal) =>
    solicitar("/pedidos", { parametros: { estado, pagina, por_pagina }, senal }),
};

/** RF-32/RF-33 (empleado y administrador), API.md §13. */
export const gestionPedidosApi = {
  /** archivo: vigentes (por defecto) | archivados | todos; la API solo lo atiende para el administrador. */
  listar: ({ estado, desde, hasta, busqueda, archivo, pagina, por_pagina } = {}, senal) =>
    solicitar("/gestion/pedidos", { parametros: { estado, desde, hasta, busqueda, archivo, pagina, por_pagina }, senal }),
  obtener: (id) => solicitar(`/gestion/pedidos/${id}`),
  cambiarEstado: (id, estado) => solicitar(`/gestion/pedidos/${id}/estado`, { metodo: "PATCH", cuerpo: { estado } }),
  /** Corrige observaciones o dirección de entrega (pendiente o confirmado). */
  corregir: (id, cambios) => solicitar(`/gestion/pedidos/${id}`, { metodo: "PATCH", cuerpo: cambios }),
  /** Archiva o restaura (administrador; entregado o cancelado). */
  cambiarArchivo: (id, activo) => solicitar(`/gestion/pedidos/${id}/archivo`, { metodo: "PATCH", cuerpo: { activo } }),
};

/** RF-29 a RF-31 y RF-34 (empleado y administrador), API.md §12. */
export const inventarioApi = {
  existencias: ({ busqueda, categoria, incluir_inactivas, pagina, por_pagina } = {}, senal) =>
    solicitar("/inventario", { parametros: { busqueda, categoria, incluir_inactivas, pagina, por_pagina }, senal }),
  stockBajo: ({ busqueda, categoria, pagina, por_pagina } = {}, senal) =>
    solicitar("/inventario/stock-bajo", { parametros: { busqueda, categoria, pagina, por_pagina }, senal }),
  variante: (id) => solicitar(`/inventario/variantes/${id}`),
  movimientos: ({ busqueda, id_variante, tipo, id_pedido, desde, hasta, pagina, por_pagina } = {}, senal) =>
    solicitar("/inventario/movimientos", { parametros: { busqueda, id_variante, tipo, id_pedido, desde, hasta, pagina, por_pagina }, senal }),
  movimiento: (id) => solicitar(`/inventario/movimientos/${id}`),
  /** Archiva o restaura un movimiento (administrador). No cambia el stock. */
  cambiarArchivoMovimiento: (id, activo) => solicitar(`/inventario/movimientos/${id}`, { metodo: "PATCH", cuerpo: { activo } }),
  registrarMovimiento: ({ id_variante, tipo, cantidad, motivo }) =>
    solicitar("/inventario/movimientos", { metodo: "POST", cuerpo: { id_variante, tipo, cantidad, motivo } }),
};

/** RF-22 a RF-28 (administrador), API.md §11. */
export const adminCatalogoApi = {
  categorias: ({ incluir_inactivas = true } = {}) =>
    solicitar("/admin/categorias", { parametros: { incluir_inactivas } }),
  categoria: (id) => solicitar(`/admin/categorias/${id}`),
  crearCategoria: (datos) => solicitar("/admin/categorias", { metodo: "POST", cuerpo: datos }),
  actualizarCategoria: (id, cambios) => solicitar(`/admin/categorias/${id}`, { metodo: "PATCH", cuerpo: cambios }),

  productos: ({ busqueda, categoria, activo, pagina, por_pagina } = {}, senal) =>
    solicitar("/admin/productos", { parametros: { busqueda, categoria, activo, pagina, por_pagina }, senal }),
  producto: (id) => solicitar(`/admin/productos/${id}`),
  crearProducto: (datos) => solicitar("/admin/productos", { metodo: "POST", cuerpo: datos }),
  actualizarProducto: (id, cambios) => solicitar(`/admin/productos/${id}`, { metodo: "PATCH", cuerpo: cambios }),

  crearVariante: (idProducto, datos) =>
    solicitar(`/admin/productos/${idProducto}/variantes`, { metodo: "POST", cuerpo: datos }),
  actualizarVariante: (id, cambios) => solicitar(`/admin/variantes/${id}`, { metodo: "PATCH", cuerpo: cambios }),
};

/** Administración de usuarios (administrador), API.md §15. */
export const adminUsuariosApi = {
  listar: ({ rol, activo, busqueda, pagina, por_pagina } = {}, senal) =>
    solicitar("/admin/usuarios", { parametros: { rol, activo, busqueda, pagina, por_pagina }, senal }),
  obtener: (id) => solicitar(`/admin/usuarios/${id}`),
  crear: (datos) => solicitar("/admin/usuarios", { metodo: "POST", cuerpo: datos }),
  actualizar: (id, cambios) => solicitar(`/admin/usuarios/${id}`, { metodo: "PATCH", cuerpo: cambios }),
};

/** Direcciones de cualquier usuario (administrador), API.md §15.2. */
export const adminDireccionesApi = {
  listar: ({ id_usuario, activo, busqueda, pagina, por_pagina } = {}, senal) =>
    solicitar("/admin/direcciones", { parametros: { id_usuario, activo, busqueda, pagina, por_pagina }, senal }),
  obtener: (id) => solicitar(`/admin/direcciones/${id}`),
  crear: (idUsuario, datos) => solicitar(`/admin/usuarios/${idUsuario}/direcciones`, { metodo: "POST", cuerpo: datos }),
  actualizar: (id, cambios) => solicitar(`/admin/direcciones/${id}`, { metodo: "PATCH", cuerpo: cambios }),
};

/** Consulta de carritos, líneas de carrito y líneas de pedido (administrador), API.md §15.3. */
export const adminRegistrosApi = {
  carritos: ({ estado, activo, busqueda, pagina, por_pagina } = {}, senal) =>
    solicitar("/admin/carritos", { parametros: { estado, activo, busqueda, pagina, por_pagina }, senal }),
  carrito: (id) => solicitar(`/admin/carritos/${id}`),
  cambiarArchivoCarrito: (id, activo) => solicitar(`/admin/carritos/${id}`, { metodo: "PATCH", cuerpo: { activo } }),
  detallesCarrito: ({ pagina, por_pagina } = {}, senal) => solicitar("/admin/detalles-carrito", { parametros: { pagina, por_pagina }, senal }),
  detalleCarrito: (id) => solicitar(`/admin/detalles-carrito/${id}`),
  detallesPedido: ({ pagina, por_pagina } = {}, senal) => solicitar("/admin/detalles-pedido", { parametros: { pagina, por_pagina }, senal }),
  detallePedido: (id) => solicitar(`/admin/detalles-pedido/${id}`),
};

/** Estadísticas, informes PDF y envío por correo (administrador), API.md §14. */
export const reportesApi = {
  resumenPedidos: (rango) => solicitar("/reportes/resumen-pedidos", { parametros: rango }),
  pedidosPorEstado: (rango) => solicitar("/reportes/pedidos-por-estado", { parametros: rango }),
  ventas: ({ agrupacion, ...rango } = {}) => solicitar("/reportes/ventas", { parametros: { ...rango, agrupacion } }),
  productosMasVendidos: ({ limite, ...rango } = {}) =>
    solicitar("/reportes/productos-mas-vendidos", { parametros: { ...rango, limite } }),
  ventasPorCategoria: (rango) => solicitar("/reportes/ventas-por-categoria", { parametros: rango }),
  clientesFrecuentes: ({ limite, ...rango } = {}) =>
    solicitar("/reportes/clientes-frecuentes", { parametros: { ...rango, limite } }),
  inventario: () => solicitar("/reportes/inventario"),
  movimientosInventario: (rango) => solicitar("/reportes/movimientos-inventario", { parametros: rango }),
  /** PDF con el token en la cabecera; devuelve {blob, nombre}. */
  descargarPdf: (tipo, rango) =>
    descargar(`/reportes/${tipo}/pdf`, { parametros: rango, nombre: `fullbikers-${tipo}.pdf` }),
  /** Destinatario fijo de los informes (MAIL_TO del backend), solo lectura. */
  correoDestino: () => solicitar("/reportes/correo-destino"),
  /** El correo lo envía el backend (Resend) siempre a MAIL_TO; React nunca llama a Resend. */
  enviar: ({ tipo, desde, hasta }) =>
    solicitar("/reportes/enviar", {
      metodo: "POST",
      cuerpo: Object.fromEntries(Object.entries({ tipo, desde, hasta }).filter(([, v]) => v)),
    }),
};
