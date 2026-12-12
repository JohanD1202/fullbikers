// Cliente HTTP de la API FullBikers (contratos: backend/API.md).
//
// - Añade Authorization: Bearer <token> en cada petición protegida.
// - Convierte toda respuesta de error en ApiError con el formato de la API:
//   {"error": {"codigo", "mensaje", "detalles"?}}. Si la respuesta no trae ese
//   formato (p. ej. un 502 del proxy de Render en HTML), usa un mensaje en
//   español según el código HTTP.
// - Ante CUALQUIER 401 en una ruta protegida (todas salvo /auth/login y
//   /auth/register) borra el token y avisa al AuthContext, que lleva a /login,
//   salvo que la solicitud se hubiera enviado con un token que ya no es el vigente.
//   Un 403 no cierra la sesión (API.md §1).
// - `descargar` obtiene archivos (PDF) con el mismo token y el mismo manejo de
//   errores: nunca se usan enlaces directos que omitan la cabecera.

const CLAVE_TOKEN = "fullbikers_token";

export const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:5000/api").replace(/\/$/, "");

const RUTAS_PUBLICAS = new Set(["/auth/login", "/auth/register"]);

const MENSAJE_SIN_CONEXION = "No fue posible conectar con el servidor. Revise su conexión e intente de nuevo.";
const MENSAJE_GENERICO = "Ocurrió un error inesperado. Intente más tarde.";

/** Mensajes de respaldo cuando la respuesta no trae el formato de error de la API. */
const MENSAJES_HTTP = {
  400: "La solicitud no es válida. Revise los datos e intente de nuevo.",
  401: "Debe iniciar sesión para continuar.",
  403: "No tiene permisos para realizar esta acción.",
  404: "El recurso solicitado no existe.",
  409: "La operación no se pudo completar porque los datos cambiaron. Actualice e intente de nuevo.",
  422: "Los datos enviados no se pudieron procesar.",
  429: "Demasiados intentos. Espere un momento e intente de nuevo.",
  500: "Ocurrió un error en el servidor. Intente más tarde.",
  502: "El servidor no respondió correctamente. Intente de nuevo en unos minutos.",
  503: "El servicio no está disponible en este momento. Intente más tarde.",
  504: "El servidor tardó demasiado en responder. Intente de nuevo.",
};

export class ApiError extends Error {
  constructor({ status, codigo, mensaje, detalles = null, retryAfter = null }) {
    super(mensaje);
    this.name = "ApiError";
    this.status = status;
    this.codigo = codigo;
    this.detalles = detalles;
    this.retryAfter = retryAfter;
  }

  /** Errores por campo de un 400 "validacion": {campo: mensaje}. */
  get campos() {
    const campos = this.detalles?.campos;
    return campos && !Array.isArray(campos) ? campos : {};
  }
}

export const token = {
  obtener: () => sessionStorage.getItem(CLAVE_TOKEN),
  guardar: (valor) => sessionStorage.setItem(CLAVE_TOKEN, valor),
  borrar: () => sessionStorage.removeItem(CLAVE_TOKEN),
};

let alPerderSesion = () => {};

/** El AuthContext registra aquí qué hacer cuando la API responde 401. */
export function registrarManejadorSesion(fn) {
  alPerderSesion = fn;
}

function construirUrl(ruta, parametros) {
  const url = new URL(API_URL + ruta);
  if (parametros) {
    for (const [clave, valor] of Object.entries(parametros)) {
      if (valor !== undefined && valor !== null && valor !== "") url.searchParams.set(clave, String(valor));
    }
  }
  return url.toString();
}

/** fetch con token; devuelve la respuesta y el token con el que se envió. */
async function enviar(ruta, { metodo = "GET", cuerpo, parametros, senal, aceptar = "application/json" }) {
  const cabeceras = { Accept: aceptar };
  const actual = token.obtener();
  if (actual) cabeceras.Authorization = `Bearer ${actual}`;
  if (cuerpo !== undefined) cabeceras["Content-Type"] = "application/json";
  try {
    const respuesta = await fetch(construirUrl(ruta, parametros), {
      method: metodo,
      headers: cabeceras,
      body: cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined,
      signal: senal,
    });
    return { respuesta, actual };
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiError({ status: 0, codigo: "sin_conexion", mensaje: MENSAJE_SIN_CONEXION });
  }
}

function leerJson(texto) {
  if (!texto) return null;
  try {
    return JSON.parse(texto);
  } catch {
    return null;
  }
}

/** Convierte una respuesta no exitosa en ApiError y gestiona la pérdida de sesión. */
function errorDeRespuesta(ruta, respuesta, datos, actual) {
  const error = new ApiError({
    status: respuesta.status,
    codigo: datos?.error?.codigo ?? "error_http",
    mensaje: datos?.error?.mensaje ?? MENSAJES_HTTP[respuesta.status] ?? MENSAJE_GENERICO,
    detalles: datos?.error?.detalles ?? null,
    retryAfter: Number(respuesta.headers.get("Retry-After")) || null,
  });
  // Solo se pierde la sesión si el 401 corresponde al token con el que se
  // envió la solicitud y ese token sigue vigente: un 401 tardío de una sesión
  // anterior (cerrada, o reemplazada por otro inicio de sesión) se ignora.
  if (respuesta.status === 401 && !RUTAS_PUBLICAS.has(ruta) && actual && token.obtener() === actual) {
    token.borrar();
    alPerderSesion(error);
  }
  return error;
}

export async function solicitar(ruta, opciones = {}) {
  const { respuesta, actual } = await enviar(ruta, opciones);
  if (respuesta.status === 204) return null;
  const datos = leerJson(await respuesta.text());
  if (respuesta.ok) return datos;
  throw errorDeRespuesta(ruta, respuesta, datos, actual);
}

/** Nombre del archivo de Content-Disposition (filename="..." o filename*=UTF-8''...). */
export function nombreDeArchivo(cabecera, predeterminado) {
  if (!cabecera) return predeterminado;
  const extendido = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(cabecera);
  if (extendido) {
    try {
      return decodeURIComponent(extendido[1].trim());
    } catch {
      // Valor mal codificado: se intenta el nombre simple.
    }
  }
  const simple = /filename\s*=\s*"?([^";]+)"?/i.exec(cabecera);
  const nombre = simple?.[1]?.trim();
  // Solo el nombre, sin rutas.
  return nombre ? nombre.split(/[\\/]/).pop() : predeterminado;
}

/**
 * Descarga un archivo protegido. Devuelve {blob, nombre}. Si la API responde
 * con un error (JSON) o con algo que no es del tipo esperado, lanza ApiError.
 */
export async function descargar(ruta, { parametros, senal, tipo = "application/pdf", nombre = "archivo.pdf" } = {}) {
  const { respuesta, actual } = await enviar(ruta, { parametros, senal, aceptar: `${tipo}, application/json` });
  if (!respuesta.ok) {
    throw errorDeRespuesta(ruta, respuesta, leerJson(await respuesta.text()), actual);
  }
  const contenido = respuesta.headers.get("Content-Type") ?? "";
  if (!contenido.toLowerCase().startsWith(tipo)) {
    throw new ApiError({ status: respuesta.status, codigo: "respuesta_inesperada", mensaje: "El servidor no devolvió el archivo esperado. Intente de nuevo." });
  }
  const blob = await respuesta.blob();
  return { blob, nombre: nombreDeArchivo(respuesta.headers.get("Content-Disposition"), nombre) };
}

/** Ofrece al navegador un Blob como descarga y libera la URL temporal. */
export function guardarArchivo(blob, nombre) {
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  enlace.rel = "noopener";
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  // Se libera después de que el navegador haya iniciado la descarga.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
