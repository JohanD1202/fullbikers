import { describe, expect, it, vi } from "vitest";
import { http, HttpResponse } from "msw";

import { ApiError, descargar, guardarArchivo, nombreDeArchivo, registrarManejadorSesion, solicitar, token } from "../api/client";
import { pasoBonito } from "../features/panel/graficos/GraficoLinea";
import { nombreEstado } from "../utils/estados";
import { describirVariante, formatoCOP, formatoCOPCorto, formatoDia, formatoDiaCorto, formatoFecha, restarDias } from "../utils/format";
import { cantidadMovimiento, codigo, dinero, urlImagen } from "../utils/validacion";
import * as v from "../utils/validacion";
import { tieneRol, puedeComprar } from "../utils/roles";
import { API, error, servidor } from "./servidor";

describe("formatos", () => {
  it("muestra pesos colombianos sin decimales", () => {
    expect(formatoCOP("450000.00").replace(/\s/g, " ")).toBe("$ 450.000");
  });
  it("muestra las fechas en hora de Colombia", () => {
    expect(formatoFecha("2026-11-26T15:30:00+00:00")).toMatch(/26 de noviembre de 2026.*10:30/);
  });
  it("describe variantes y la variante base", () => {
    expect(describirVariante({ talla: "M", color: "Negro mate", compatibilidad: null })).toBe("M / Negro mate");
    expect(describirVariante({ talla: null, color: null, compatibilidad: null })).toBe("Única");
  });
});

describe("validación igual a la del backend", () => {
  it("contraseña: 8-128, letra y número", () => {
    expect(v.contrasena("corta1")).toMatch(/entre 8 y 128/);
    expect(v.contrasena("soloLetras")).toMatch(/letra y un número/);
    expect(v.contrasena("Segura2026")).toBeNull();
  });
  it("correo y teléfono", () => {
    expect(v.correo("ana@ejemplo")).toMatch(/formato/);
    expect(v.correo(" Ana@Ejemplo.com ")).toBeNull();
    expect(v.telefono("+57 300 123 4567")).toBeNull();
    expect(v.telefono("abc")).toMatch(/solo admite/);
    expect(v.telefono("")).toBeNull();
  });
  it("código postal de 4 a 10 dígitos", () => {
    expect(v.codigoPostal("763021")).toBeNull();
    expect(v.codigoPostal("76A")).toMatch(/4 y 10/);
  });
});

describe("roles", () => {
  it("el administrador supera cualquier rol; el empleado no compra", () => {
    expect(tieneRol({ rol: "administrador" }, "cliente")).toBe(true);
    expect(puedeComprar({ rol: "empleado" })).toBe(false);
    expect(puedeComprar({ rol: "cliente" })).toBe(true);
  });
});

describe("cliente HTTP", () => {
  it("envía el token como Bearer", async () => {
    token.guardar("abc.def");
    let cabecera;
    servidor.use(
      http.get(`${API}/auth/me`, ({ request }) => {
        cabecera = request.headers.get("Authorization");
        return HttpResponse.json({ usuario: {} });
      })
    );
    await solicitar("/auth/me");
    expect(cabecera).toBe("Bearer abc.def");
  });

  it("convierte el formato de error de la API en ApiError con campos", async () => {
    servidor.use(
      http.post(`${API}/auth/register`, () =>
        error(400, "validacion", "Revise los datos ingresados.", { campos: { correo: "El correo electrónico no tiene un formato válido." } })
      )
    );
    const e = await solicitar("/auth/register", { metodo: "POST", cuerpo: {} }).catch((x) => x);
    expect(e).toBeInstanceOf(ApiError);
    expect(e.codigo).toBe("validacion");
    expect(e.campos.correo).toMatch(/formato/);
  });

  it("ante 401 en ruta protegida borra el token y avisa la pérdida de sesión", async () => {
    token.guardar("vencido");
    const manejador = vi.fn();
    registrarManejadorSesion(manejador);
    servidor.use(http.get(`${API}/carrito`, () => error(401, "token_expirado", "Su sesión expiró.")));
    await expect(solicitar("/carrito")).rejects.toMatchObject({ codigo: "token_expirado" });
    expect(token.obtener()).toBeNull();
    expect(manejador).toHaveBeenCalledOnce();
  });

  it("un 401 tardío de una sesión anterior no cierra la sesión vigente", async () => {
    token.guardar("sesion-anterior");
    const manejador = vi.fn();
    registrarManejadorSesion(manejador);
    let responder;
    const pendiente = new Promise((r) => (responder = r));
    servidor.use(
      http.get(`${API}/carrito`, async () => {
        await pendiente;
        return error(401, "token_expirado", "Su sesión expiró.");
      })
    );
    const solicitud = solicitar("/carrito").catch((x) => x);
    // Mientras la solicitud viaja, el usuario cierra sesión e inicia otra.
    token.guardar("sesion-nueva");
    responder();
    expect(await solicitud).toMatchObject({ status: 401 });
    expect(token.obtener()).toBe("sesion-nueva");
    expect(manejador).not.toHaveBeenCalled();
  });

  it("un 401 del login no cierra la sesión ni redirige", async () => {
    const manejador = vi.fn();
    registrarManejadorSesion(manejador);
    servidor.use(http.post(`${API}/auth/login`, () => error(401, "credenciales_invalidas", "Correo electrónico o contraseña incorrectos.")));
    await expect(solicitar("/auth/login", { metodo: "POST", cuerpo: {} })).rejects.toMatchObject({ status: 401 });
    expect(manejador).not.toHaveBeenCalled();
  });

  it("un 403 no borra el token", async () => {
    token.guardar("valido");
    servidor.use(http.get(`${API}/carrito`, () => error(403, "acceso_denegado", "No tiene permisos para realizar esta acción.")));
    await expect(solicitar("/carrito")).rejects.toMatchObject({ status: 403 });
    expect(token.obtener()).toBe("valido");
  });

  it("informa la falta de conexión", async () => {
    servidor.use(http.get(`${API}/health`, () => HttpResponse.error()));
    await expect(solicitar("/health")).rejects.toMatchObject({ codigo: "sin_conexion" });
  });

  it("lee Retry-After del 429", async () => {
    servidor.use(
      http.post(`${API}/auth/login`, () =>
        HttpResponse.json({ error: { codigo: "demasiadas_solicitudes", mensaje: "Demasiados intentos." } }, { status: 429, headers: { "Retry-After": "120" } })
      )
    );
    const e = await solicitar("/auth/login", { metodo: "POST", cuerpo: {} }).catch((x) => x);
    expect(e.retryAfter).toBe(120);
  });
});

describe("descargas protegidas (PDF)", () => {
  it("lee el nombre del archivo de Content-Disposition sin rutas", () => {
    expect(nombreDeArchivo('attachment; filename="fullbikers-ventas-2026-11-13-a-2026-12-12.pdf"', "x.pdf")).toBe(
      "fullbikers-ventas-2026-11-13-a-2026-12-12.pdf"
    );
    expect(nombreDeArchivo("attachment; filename*=UTF-8''informe%20%C3%BAnico.pdf", "x.pdf")).toBe("informe único.pdf");
    expect(nombreDeArchivo('attachment; filename="../../etc/passwd"', "x.pdf")).toBe("passwd");
    expect(nombreDeArchivo(null, "fullbikers-ventas.pdf")).toBe("fullbikers-ventas.pdf");
  });

  it("descarga el PDF con el token y el nombre del servidor", async () => {
    token.guardar("jwt-pdf");
    servidor.use(
      http.get(`${API}/reportes/ventas/pdf`, ({ request }) => {
        expect(request.headers.get("Authorization")).toBe("Bearer jwt-pdf");
        expect(new URL(request.url).searchParams.get("desde")).toBe("2026-12-01");
        return new HttpResponse("%PDF-1.3 contenido", {
          headers: { "Content-Type": "application/pdf", "Content-Disposition": 'attachment; filename="fullbikers-ventas-2026-12-01-a-2026-12-12.pdf"' },
        });
      })
    );
    const { blob, nombre } = await descargar("/reportes/ventas/pdf", { parametros: { desde: "2026-12-01" }, nombre: "fullbikers-ventas.pdf" });
    expect(nombre).toBe("fullbikers-ventas-2026-12-01-a-2026-12-12.pdf");
    expect(await blob.text()).toContain("%PDF");
  });

  it("un error JSON de la API llega como ApiError, no como archivo", async () => {
    token.guardar("jwt-pdf");
    servidor.use(http.get(`${API}/reportes/xx/pdf`, () => error(400, "parametro_invalido", "El tipo de informe debe ser uno de: pedidos, ventas, inventario.")));
    await expect(descargar("/reportes/xx/pdf")).rejects.toMatchObject({ status: 400, codigo: "parametro_invalido" });
  });

  it("rechaza una respuesta 200 que no es PDF", async () => {
    servidor.use(http.get(`${API}/reportes/ventas/pdf`, () => HttpResponse.text("<html>proxy</html>", { headers: { "Content-Type": "text/html" } })));
    await expect(descargar("/reportes/ventas/pdf")).rejects.toMatchObject({ codigo: "respuesta_inesperada" });
  });

  it("guardarArchivo crea el enlace de descarga y revoca la URL temporal", () => {
    vi.useFakeTimers();
    const crear = vi.fn(() => "blob:fullbikers/1");
    const revocar = vi.fn();
    const original = { crear: URL.createObjectURL, revocar: URL.revokeObjectURL };
    URL.createObjectURL = crear;
    URL.revokeObjectURL = revocar;
    const clic = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
      expect(this.download).toBe("informe.pdf");
      expect(this.href).toBe("blob:fullbikers/1");
    });
    try {
      guardarArchivo(new Blob(["%PDF"]), "informe.pdf");
      expect(clic).toHaveBeenCalledTimes(1);
      expect(revocar).not.toHaveBeenCalled();
      vi.advanceTimersByTime(1000);
      expect(revocar).toHaveBeenCalledWith("blob:fullbikers/1");
      expect(document.querySelector("a[download]")).toBeNull();
    } finally {
      clic.mockRestore();
      URL.createObjectURL = original.crear;
      URL.revokeObjectURL = original.revocar;
      vi.useRealTimers();
    }
  });

  it("los mensajes de respaldo cubren los códigos HTTP sin cuerpo JSON", async () => {
    for (const status of [400, 403, 404, 409, 422, 429, 500, 502, 503]) {
      servidor.use(http.get(`${API}/algo`, () => new HttpResponse("", { status })));
      const e = await solicitar("/algo").catch((err) => err);
      expect(e).toBeInstanceOf(ApiError);
      expect(e.status).toBe(status);
      expect(e.message.length).toBeGreaterThan(10);
    }
  });
});

describe("validaciones del panel (mismas reglas del backend)", () => {
  it("referencia y SKU en mayúsculas sin espacios", () => {
    expect(codigo("cas-int-001", "La referencia", 50)).toBeNull();
    expect(codigo("CAS 001", "La referencia", 50)).toMatch(/sin espacios/);
    expect(codigo("", "El SKU", 60)).toMatch(/obligatoria/);
  });
  it("precio con máximo dos decimales", () => {
    expect(dinero("129900")).toBeNull();
    expect(dinero("129900,5")).toBeNull();
    expect(dinero("12.345")).toMatch(/dos decimales/);
    expect(dinero("-1")).toMatch(/positivo/);
  });
  it("cantidad de movimiento: entrada/salida positivas; ajuste con signo y distinto de 0", () => {
    expect(cantidadMovimiento("5", "entrada")).toBeNull();
    expect(cantidadMovimiento("0", "salida")).toMatch(/entre 1/);
    expect(cantidadMovimiento("-3", "entrada")).toMatch(/entre 1/);
    expect(cantidadMovimiento("-3", "ajuste")).toBeNull();
    expect(cantidadMovimiento("0", "ajuste")).toMatch(/no puede ser 0/);
    expect(cantidadMovimiento("2.5", "entrada")).toMatch(/entero/);
  });
  it("imagen: solo URL http(s)", () => {
    expect(urlImagen("")).toBeNull();
    expect(urlImagen("https://cdn.ejemplo.com/casco.webp")).toBeNull();
    expect(urlImagen("javascript:alert(1)")).toMatch(/http/);
    expect(urlImagen("ftp://ejemplo.com/a.png")).toMatch(/http/);
  });
});

describe("formatos y escalas del panel", () => {
  it("pesos abreviados para ejes", () => {
    expect(formatoCOPCorto(1250000)).toMatch(/^\$1,3 M$/);
    expect(formatoCOPCorto(85000)).toBe("$85 mil");
    expect(formatoCOPCorto(0)).toBe("$0");
  });
  it("días del calendario sin desplazamiento por zona horaria", () => {
    expect(formatoDia("2026-12-01")).toBe("1 de dic de 2026");
    expect(formatoDiaCorto("2026-11-13")).toMatch(/13 nov/);
    expect(restarDias("2026-03-01", 1)).toBe("2026-02-28");
  });
  it("escala del eje Y con pasos legibles", () => {
    expect(pasoBonito(130000 / 4)).toBe(50000);
    expect(pasoBonito(0)).toBe(1);
    expect(pasoBonito(7)).toBe(10);
  });
  it("estados de pedido con nombre legible", () => {
    expect(nombreEstado("en_preparacion")).toBe("En preparación");
    expect(nombreEstado("otro")).toBe("otro");
  });
});
