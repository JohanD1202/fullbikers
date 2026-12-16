// Roles funcionales (backend/models/usuario.py). El menú por rol es solo una
// ayuda visual: la API vuelve a verificar el permiso en cada llamada.
export const CLIENTE = "cliente";
export const EMPLEADO = "empleado";
export const ADMINISTRADOR = "administrador";

/** Igual que middleware/auth.py: el administrador supera cualquier comprobación. */
export function tieneRol(usuario, ...roles) {
  if (!usuario) return false;
  return usuario.rol === ADMINISTRADOR || roles.includes(usuario.rol);
}

/** Direcciones propias, carrito y pedidos: cliente y administrador. El perfil lo edita cualquier rol. */
export const puedeComprar = (usuario) => tieneRol(usuario, CLIENTE);

/** Bandeja de pedidos e inventario (entradas, salidas y ajustes): empleado y administrador. */
export const puedeGestionar = (usuario) => tieneRol(usuario, EMPLEADO);

/** Catálogo, categorías, usuarios, direcciones, estadísticas y reportes. */
export const esAdministrador = (usuario) => usuario?.rol === ADMINISTRADOR;

export const ROLES = [CLIENTE, EMPLEADO, ADMINISTRADOR];

export const NOMBRE_ROL = {
  [CLIENTE]: "Cliente",
  [EMPLEADO]: "Empleado",
  [ADMINISTRADOR]: "Administrador",
};
