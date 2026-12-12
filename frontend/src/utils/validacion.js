// Validación en el navegador con las MISMAS reglas del backend
// (services/usuario_service.py y services/direccion_service.py). Solo
// adelanta los mensajes: el backend vuelve a validar y su respuesta manda.

const PATRON_CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const PATRON_TELEFONO = /^\+?[0-9][0-9 ()-]{5,18}[0-9]$/;
const PATRON_CODIGO_POSTAL = /^[0-9]{4,10}$/;

const vacio = (v) => v === undefined || v === null || String(v).trim() === "";

export function textoObligatorio(valor, etiqueta, maximo) {
  if (vacio(valor)) return `${etiqueta} es obligatorio.`;
  if (String(valor).trim().length > maximo) return `${etiqueta} admite como máximo ${maximo} caracteres.`;
  return null;
}

export function textoOpcional(valor, etiqueta, maximo) {
  if (vacio(valor)) return null;
  if (String(valor).trim().length > maximo) return `${etiqueta} admite como máximo ${maximo} caracteres.`;
  return null;
}

export function correo(valor) {
  const limpio = String(valor ?? "").trim().toLowerCase();
  if (!limpio) return "El correo electrónico es obligatorio.";
  if (limpio.length > 254 || !PATRON_CORREO.test(limpio)) return "El correo electrónico no tiene un formato válido.";
  return null;
}

export function telefono(valor) {
  if (vacio(valor)) return null;
  if (!PATRON_TELEFONO.test(String(valor).trim()))
    return "El teléfono solo admite números, espacios, guiones, paréntesis y un + inicial (7 a 20 caracteres).";
  return null;
}

export function contrasena(valor) {
  if (!valor) return "La contraseña es obligatoria.";
  if (valor.length < 8 || valor.length > 128) return "La contraseña debe tener entre 8 y 128 caracteres.";
  if (!/\p{L}/u.test(valor) || !/\p{Nd}/u.test(valor)) return "La contraseña debe incluir al menos una letra y un número.";
  return null;
}

export function codigoPostal(valor) {
  if (vacio(valor)) return null;
  return PATRON_CODIGO_POSTAL.test(String(valor).trim()) ? null : "El código postal debe tener entre 4 y 10 dígitos.";
}

export function validarPersona(v) {
  return {
    nombre: textoObligatorio(v.nombre, "El nombre", 80),
    apellido: textoObligatorio(v.apellido, "El apellido", 80),
    correo: correo(v.correo),
    telefono: telefono(v.telefono),
  };
}

export function validarDireccion(v) {
  return {
    departamento: textoObligatorio(v.departamento, "El departamento", 60),
    municipio: textoObligatorio(v.municipio, "El municipio", 80),
    direccion: textoObligatorio(v.direccion, "La dirección", 150),
    complemento: textoOpcional(v.complemento, "El complemento", 100),
    codigo_postal: codigoPostal(v.codigo_postal),
  };
}

// ---------------------------------------------------------------------------
// Administración (services/admin_catalogo_service.py, services/validacion.py)
// ---------------------------------------------------------------------------

const PATRON_CODIGO = /^[A-Z0-9][A-Z0-9._/-]*$/;
const DINERO_MAXIMO = 999999999999.99;
export const STOCK_MAXIMO = 1_000_000;

/** Referencia o SKU: se guarda en MAYÚSCULAS; letras, números y . _ / - sin espacios. */
export function codigo(valor, etiqueta, maximo, obligatorio = true) {
  const limpio = String(valor ?? "").trim().toUpperCase();
  if (!limpio) return obligatorio ? `${etiqueta} es obligatoria.` : null;
  if (limpio.length > maximo) return `${etiqueta} admite como máximo ${maximo} caracteres.`;
  if (!PATRON_CODIGO.test(limpio)) return `${etiqueta} solo admite letras, números y . _ / - (sin espacios).`;
  return null;
}

/** Precio: decimal >= 0 con máximo dos decimales (se envía como cadena "120000.50"). */
export function dinero(valor, etiqueta = "El precio") {
  const limpio = String(valor ?? "").trim().replace(",", ".");
  if (!limpio) return `${etiqueta} es obligatorio.`;
  if (!/^\d+(\.\d{1,2})?$/.test(limpio)) return `${etiqueta} debe ser un número positivo con máximo dos decimales.`;
  if (Number(limpio) > DINERO_MAXIMO) return `${etiqueta} es demasiado alto.`;
  return null;
}

/** Normaliza el precio escrito por el usuario a la cadena decimal de la API. */
export function normalizarDinero(valor) {
  return String(valor ?? "").trim().replace(",", ".");
}

/** Entero dentro de un rango (los campos numéricos llegan como texto del formulario). */
export function entero(valor, etiqueta, minimo, maximo, obligatorio = false) {
  const limpio = String(valor ?? "").trim();
  if (!limpio) return obligatorio ? `${etiqueta} es obligatorio.` : null;
  if (!/^-?\d+$/.test(limpio)) return `${etiqueta} debe ser un número entero.`;
  const n = Number(limpio);
  if (n < minimo || n > maximo) return `${etiqueta} debe estar entre ${minimo} y ${maximo.toLocaleString("es-CO")}.`;
  return null;
}

/** URL de imagen: http(s), sin espacios, máximo 500 caracteres. Opcional. */
export function urlImagen(valor) {
  const limpio = String(valor ?? "").trim();
  if (!limpio) return null;
  if (limpio.length > 500) return "La URL admite como máximo 500 caracteres.";
  try {
    const url = new URL(limpio);
    if ((url.protocol === "http:" || url.protocol === "https:") && url.host && !/\s/.test(limpio)) return null;
  } catch {
    // Se informa abajo.
  }
  return "La imagen debe ser una URL que empiece por http:// o https://.";
}

/** Cantidad de un movimiento de inventario (API.md §12). */
export function cantidadMovimiento(valor, tipo) {
  const limpio = String(valor ?? "").trim();
  if (!limpio) return "La cantidad es obligatoria.";
  if (!/^-?\d+$/.test(limpio)) return "La cantidad debe ser un número entero.";
  const n = Number(limpio);
  if (tipo === "ajuste") {
    if (n === 0) return "El ajuste no puede ser 0. Use un número positivo para sumar o negativo para restar.";
    if (Math.abs(n) > STOCK_MAXIMO) return `El ajuste debe estar entre -${STOCK_MAXIMO.toLocaleString("es-CO")} y ${STOCK_MAXIMO.toLocaleString("es-CO")}.`;
    return null;
  }
  if (n < 1 || n > STOCK_MAXIMO) return `La cantidad debe estar entre 1 y ${STOCK_MAXIMO.toLocaleString("es-CO")}.`;
  return null;
}

/** Quita las entradas sin error. */
export function soloErrores(errores) {
  return Object.fromEntries(Object.entries(errores).filter(([, m]) => m));
}
