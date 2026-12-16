// Regresiones de la auditoría funcional final: una prueba (o más) por cada
// problema corregido. Usa MSW (servidor.js): nunca contacta un backend real.
import { describe, expect, it, vi } from "vitest";
import { focusManager } from "@tanstack/react-query";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { CATALOGO_FRESCO, refrescarNegocio } from "../api/refresco";
import { ENTIDADES } from "../pages/panel/RegistrosPage";
import { renderApp, ubicacionActual } from "./renderApp";
import { API, administrador, cliente, detalleCasco, direcciones, empleado, error, manejadoresBase, resumenCasco, servidor } from "./servidor";

const FECHA = "2026-12-12T12:55:58-05:00";
const pagina = (clave, items) => ({ [clave]: items, total_resultados: items.length, pagina: 1, por_pagina: 15, total_paginas: 1 });

const pedido = (extra = {}) => ({
  id_pedido: 15, fecha: FECHA, estado: "confirmado", fecha_actualizacion: "2026-12-13T09:00:00-05:00", municipio_entrega: "Tuluá",
  departamento_entrega: "Valle del Cauca", cantidad_items: 1, cantidad_unidades: 2, subtotal: "130000.00", total: "130000.00", activo: true,
  entrega: { ...direcciones[0] }, observaciones: "Llamar antes",
  detalles: [{
    id_detalle: 1, id_producto: 13, id_variante: 27, nombre: "Soporte de celular", referencia: "ACC-SOP-001", imagen: null, sku: "ACC-SOP-001",
    talla: null, color: null, compatibilidad: null, cantidad: 2, precio_unitario: "65000.00", subtotal: "130000.00", stock_actual: 18, variante_activa: true, activo: true,
  }],
  cliente: { id_usuario: 7, nombre: "Ana", apellido: "Pérez", correo: "ana@ejemplo.com", telefono: null },
  id_usuario_actualizacion: 8, actualizado_por: { id_usuario: 8, nombre: "Eva Pérez", rol: "empleado" },
  transiciones_permitidas: ["en_preparacion", "cancelado"], editable: true, archivable: false, direcciones_cliente: direcciones, ...extra,
});

const movimiento = (extra = {}) => ({
  id_movimiento: 90, fecha: FECHA, tipo: "ajuste", cantidad: -1, stock_anterior: 3, stock_nuevo: 2, motivo: "Conteo físico", activo: true, id_pedido: null,
  id_variante: 4, sku: "CAS-ABA-002-M-BLA", talla: "M", color: "Blanco", compatibilidad: null, id_producto: 2, producto: "Casco abatible Urbano Pro",
  referencia: "CAS-ABA-002", usuario: { id_usuario: 8, nombre: "Eva Pérez", rol: "empleado" }, ...extra,
});

const existencia = {
  id_variante: 4, id_producto: 2, nombre: "Casco abatible Urbano Pro", referencia: "CAS-ABA-002", categoria: "Cascos", id_categoria: 1, sku: "CAS-ABA-002-M-BLA",
  talla: "M", color: "Blanco", compatibilidad: null, stock: 3, stock_minimo: 5, bajo_stock: true, faltante: 2, variante_activa: true, producto_activo: true, categoria_activa: true,
};

const volverALaPestana = () =>
  act(async () => {
    focusManager.setFocused(false);
    focusManager.setFocused(true);
    focusManager.setFocused(undefined);
  });

describe("catálogo: referencia, descripción y datos vigentes", () => {
  it("el detalle muestra siempre la referencia, con imagen y sin imagen", async () => {
    servidor.use(http.get(`${API}/productos/2`, () => HttpResponse.json({ ...detalleCasco, imagen: "https://ejemplo.com/casco.jpg" })), ...manejadoresBase());
    const { unmount } = renderApp("/productos/2");
    expect(await screen.findByText("Referencia: CAS-ABA-002")).toBeInTheDocument();
    unmount();
    servidor.use(http.get(`${API}/productos/2`, () => HttpResponse.json({ ...detalleCasco, imagen: null })));
    renderApp("/productos/2");
    expect(await screen.findByText("Referencia: CAS-ABA-002")).toBeInTheDocument();
  });

  it("la tarjeta muestra la descripción y la omite si el producto no tiene", async () => {
    const sin = { ...resumenCasco, id_producto: 3, nombre: "Guante básico", referencia: "GUA-001", descripcion: null };
    servidor.use(
      http.get(`${API}/productos`, () => HttpResponse.json({ productos: [resumenCasco, sin], total_resultados: 2, pagina: 1, por_pagina: 12, total_paginas: 1 })),
      ...manejadoresBase()
    );
    renderApp("/productos");
    const tarjeta = await screen.findByRole("link", { name: /Casco abatible Urbano Pro/ });
    expect(within(tarjeta).getByText("Casco abatible con gafa solar interna.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Guante básico/ }).textContent).not.toMatch(/null|undefined/);
  });

  it("al volver del detalle al catálogo no reaparece el precio anterior", async () => {
    let precio = "120000.00";
    servidor.use(
      http.get(`${API}/productos`, () => HttpResponse.json({ productos: [{ ...resumenCasco, precio }], total_resultados: 1, pagina: 1, por_pagina: 12, total_paginas: 1 })),
      http.get(`${API}/productos/2`, () => HttpResponse.json({ ...detalleCasco, precio })),
      ...manejadoresBase()
    );
    const u = userEvent.setup();
    renderApp("/productos");
    expect(await screen.findByText(/120\.000/)).toBeInTheDocument();
    precio = "133000.00"; // otra persona lo cambia
    await u.click(screen.getByRole("link", { name: /Casco abatible Urbano Pro/ }));
    expect(await screen.findByText(/133\.000/)).toBeInTheDocument();
    await u.click(screen.getAllByRole("link", { name: "Catálogo" })[0]);
    expect(await screen.findByRole("link", { name: /Casco abatible Urbano Pro/ })).toHaveTextContent("133.000");
  });

  it("un producto desactivado desaparece al volver a la pestaña, sin recargar", async () => {
    let productos = [resumenCasco];
    servidor.use(
      http.get(`${API}/productos`, () => HttpResponse.json({ productos, total_resultados: productos.length, pagina: 1, por_pagina: 12, total_paginas: 1 })),
      ...manejadoresBase()
    );
    renderApp("/productos");
    await screen.findByRole("link", { name: /Casco abatible Urbano Pro/ });
    productos = [];
    await volverALaPestana();
    expect(await screen.findByText("No se encontraron productos")).toBeInTheDocument();
  });

  it("el detalle abierto conserva los datos ante un fallo temporal y avisa si el producto se retira", async () => {
    let respuesta = () => HttpResponse.json(detalleCasco);
    servidor.use(http.get(`${API}/productos/2`, () => respuesta()), ...manejadoresBase());
    renderApp("/productos/2");
    await screen.findByText("Referencia: CAS-ABA-002");
    respuesta = () => error(500, "error_interno", "Fallo temporal.");
    await volverALaPestana();
    expect(screen.getByText("Referencia: CAS-ABA-002")).toBeInTheDocument();
    respuesta = () => error(404, "producto_no_encontrado", "El producto no existe.");
    await volverALaPestana();
    expect(await screen.findByText("Este producto no está disponible")).toBeInTheDocument();
  });

  it("el catálogo se actualiza solo mientras está visible", () => {
    expect(CATALOGO_FRESCO.staleTime).toBe(0);
    expect(CATALOGO_FRESCO.refetchInterval).toBeGreaterThan(0);
    expect(CATALOGO_FRESCO.refetchInterval).toBeLessThanOrEqual(30_000);
  });

  it("toda modificación vence el catálogo, el carrito, el inventario y los reportes", () => {
    const invalidateQueries = vi.fn();
    refrescarNegocio({ invalidateQueries });
    const claves = invalidateQueries.mock.calls.map(([{ queryKey }]) => queryKey[0]);
    expect(claves).toEqual(expect.arrayContaining(["principal", "productos", "producto", "carrito", "inventario", "reportes", "gestion-pedidos"]));
  });
});

describe("inventario", () => {
  it("el empleado registra un ajuste con signo y motivo", async () => {
    const cuerpos = [];
    servidor.use(
      http.get(`${API}/inventario`, () => HttpResponse.json(pagina("variantes", [existencia]))),
      http.post(`${API}/inventario/movimientos`, async ({ request }) => {
        cuerpos.push(await request.json());
        return HttpResponse.json({ movimiento: movimiento(), existencia: { ...existencia, stock: 2 } }, { status: 201 });
      }),
      ...manejadoresBase(empleado)
    );
    const u = userEvent.setup();
    renderApp("/panel/inventario");
    await u.click(await screen.findByRole("button", { name: "Registrar movimiento de CAS-ABA-002-M-BLA" }));
    const ventana = await screen.findByRole("dialog");
    expect(within(ventana).queryByText(/los registra el administrador/)).toBeNull();
    await u.selectOptions(within(ventana).getByLabelText(/Tipo de movimiento/), "ajuste");
    await u.type(within(ventana).getByLabelText(/Diferencia/), "-1");
    await u.type(within(ventana).getByLabelText(/Motivo/), "Conteo físico");
    await u.click(within(ventana).getByRole("button", { name: "Registrar ajuste" }));
    expect(await screen.findByText("Ajuste registrado en CAS-ABA-002-M-BLA: stock 3 → 2.")).toBeInTheDocument();
    expect(cuerpos).toEqual([{ id_variante: 4, tipo: "ajuste", cantidad: -1, motivo: "Conteo físico" }]);
  });

  it("el kárdex se filtra por producto, referencia o SKU y nombra la variante elegida", async () => {
    const consultas = [];
    servidor.use(
      http.get(`${API}/inventario/movimientos`, ({ request }) => {
        consultas.push(Object.fromEntries(new URL(request.url).searchParams));
        return HttpResponse.json(pagina("movimientos", [movimiento()]));
      }),
      http.get(`${API}/inventario/variantes/4`, () => HttpResponse.json({ variante: existencia })),
      ...manejadoresBase(empleado)
    );
    const u = userEvent.setup();
    renderApp("/panel/movimientos?id_variante=4");
    expect(await screen.findByText("Casco abatible Urbano Pro · M / Blanco · CAS-ABA-002-M-BLA", { selector: "strong" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Id de variante")).toBeNull();
    expect(screen.queryByRole("button", { name: /Archivar el movimiento/ })).toBeNull(); // solo administrador
    await u.click(screen.getByRole("button", { name: "Ver todas las variantes" }));
    await u.type(screen.getByLabelText("Producto, referencia o SKU"), "cas-aba");
    await waitFor(() => expect(consultas.at(-1)).toMatchObject({ busqueda: "cas-aba" }));
    expect(consultas.at(-1)).not.toHaveProperty("id_variante");
  });

  it("el administrador archiva un movimiento sabiendo que el stock no cambia", async () => {
    let cuerpo;
    servidor.use(
      http.get(`${API}/inventario/movimientos`, () => HttpResponse.json(pagina("movimientos", [movimiento()]))),
      http.patch(`${API}/inventario/movimientos/90`, async ({ request }) => {
        cuerpo = await request.json();
        return HttpResponse.json({ movimiento: movimiento({ activo: false }) });
      }),
      ...manejadoresBase(administrador)
    );
    const u = userEvent.setup();
    renderApp("/panel/movimientos");
    await u.click(await screen.findByRole("button", { name: "Archivar el movimiento 90" }));
    const ventana = await screen.findByRole("dialog");
    expect(within(ventana).getByText("no cambia el stock")).toBeInTheDocument();
    await u.click(within(ventana).getByRole("button", { name: "Archivar" }));
    await waitFor(() => expect(cuerpo).toEqual({ activo: false }));
  });
});

describe("pedidos", () => {
  it("la gestión muestra el responsable y la fecha del último cambio", async () => {
    servidor.use(http.get(`${API}/gestion/pedidos/15`, () => HttpResponse.json({ pedido: pedido() })), ...manejadoresBase(empleado));
    renderApp("/panel/pedidos/15");
    expect(await screen.findByText("Eva Pérez (Empleado)")).toBeInTheDocument();
    expect(screen.getByText("Última actualización").nextSibling).toHaveTextContent(/13 de diciembre/);
    expect(screen.queryByRole("button", { name: "Archivar pedido" })).toBeNull();
  });

  it("sin cambios desde el registro lo dice, en vez de dejar el responsable vacío", async () => {
    servidor.use(http.get(`${API}/gestion/pedidos/15`, () => HttpResponse.json({ pedido: pedido({ actualizado_por: null, fecha_actualizacion: FECHA }) })), ...manejadoresBase(empleado));
    renderApp("/panel/pedidos/15");
    expect(await screen.findByText("Sin cambios desde el registro")).toBeInTheDocument();
  });

  it("corrige la dirección y las observaciones enviando solo lo que cambió", async () => {
    let cuerpo;
    servidor.use(
      http.get(`${API}/gestion/pedidos/15`, () => HttpResponse.json({ pedido: pedido() })),
      http.patch(`${API}/gestion/pedidos/15`, async ({ request }) => {
        cuerpo = await request.json();
        return HttpResponse.json({ pedido: pedido({ entrega: direcciones[1] }) });
      }),
      ...manejadoresBase(empleado)
    );
    const u = userEvent.setup();
    renderApp("/panel/pedidos/15");
    await u.click(await screen.findByRole("button", { name: "Corregir entrega" }));
    const ventana = await screen.findByRole("dialog");
    await u.selectOptions(within(ventana).getByLabelText(/Dirección de entrega/), "13");
    await u.click(within(ventana).getByRole("button", { name: "Guardar corrección" }));
    expect(await screen.findByText("Entrega del pedido #15 corregida.")).toBeInTheDocument();
    expect(cuerpo).toEqual({ id_direccion: 13 });
  });

  it("un pedido que ya no es editable no ofrece la corrección", async () => {
    servidor.use(
      http.get(`${API}/gestion/pedidos/15`, () => HttpResponse.json({ pedido: pedido({ estado: "enviado", editable: false, transiciones_permitidas: ["entregado"], direcciones_cliente: [] }) })),
      ...manejadoresBase(empleado)
    );
    renderApp("/panel/pedidos/15");
    await screen.findByText("Eva Pérez (Empleado)");
    expect(screen.queryByRole("button", { name: "Corregir entrega" })).toBeNull();
  });

  it("el administrador archiva y restaura; la bandeja filtra los archivados", async () => {
    const cuerpos = [];
    const base = { estado: "entregado", editable: false, transiciones_permitidas: [], direcciones_cliente: [] };
    servidor.use(
      http.get(`${API}/gestion/pedidos/15`, () => HttpResponse.json({ pedido: pedido({ ...base, archivable: true }) })),
      http.patch(`${API}/gestion/pedidos/15/archivo`, async ({ request }) => {
        const c = await request.json();
        cuerpos.push(c);
        return HttpResponse.json({ pedido: pedido({ ...base, archivable: c.activo, activo: c.activo }) });
      }),
      ...manejadoresBase(administrador)
    );
    const u = userEvent.setup();
    const { unmount } = renderApp("/panel/pedidos/15");
    await u.click(await screen.findByRole("button", { name: "Archivar pedido" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Archivar" }));
    expect(await screen.findByText(/Este pedido está archivado/)).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Restaurar pedido" }));
    await waitFor(() => expect(screen.getByRole("dialog")).toHaveTextContent("¿Restaurar el pedido #15?"));
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Restaurar" }));
    await waitFor(() => expect(cuerpos).toEqual([{ activo: false }, { activo: true }]));
    unmount();

    let archivo;
    servidor.use(
      http.get(`${API}/gestion/pedidos`, ({ request }) => {
        archivo = new URL(request.url).searchParams.get("archivo");
        return HttpResponse.json(pagina("pedidos", [pedido({ ...base, activo: false })]));
      })
    );
    renderApp("/panel/pedidos");
    await u.selectOptions(await screen.findByLabelText("Archivo"), "archivados");
    await waitFor(() => expect(archivo).toBe("archivados"));
    expect(await screen.findByText("Archivado")).toBeInTheDocument();
  });

  it("el cliente ve siempre la fecha de actualización, aunque el pedido no haya cambiado", async () => {
    servidor.use(http.get(`${API}/pedidos/15`, () => HttpResponse.json({ pedido: pedido({ estado: "pendiente", fecha_actualizacion: FECHA }) })), ...manejadoresBase(cliente));
    renderApp("/pedidos/15");
    expect(await screen.findByText(/Última actualización: 12 de diciembre/)).toBeInTheDocument();
  });

  it("tras cambiar el estado de un pedido, los reportes ya consultados se vuelven a pedir", async () => {
    let consultas = 0;
    servidor.use(
      http.get(`${API}/reportes/correo-destino`, () => HttpResponse.json({ destinatario: null, configurado: false })),
      http.get(`${API}/reportes/resumen-pedidos`, () => {
        consultas += 1;
        return error(400, "parametro_invalido", "Sin datos de prueba");
      }),
      http.get(`${API}/gestion/pedidos`, () => HttpResponse.json(pagina("pedidos", [pedido()]))),
      http.get(`${API}/gestion/pedidos/15`, () => HttpResponse.json({ pedido: pedido() })),
      http.patch(`${API}/gestion/pedidos/15/estado`, () => HttpResponse.json({ pedido: pedido({ estado: "en_preparacion", transiciones_permitidas: ["enviado"] }) })),
      ...manejadoresBase(administrador)
    );
    const u = userEvent.setup();
    renderApp("/panel/reportes?tipo=pedidos");
    // El menú se vuelve a montar al navegar: se busca en cada paso.
    const panel = () => screen.findByRole("navigation", { name: "Panel" });
    await waitFor(() => expect(consultas).toBe(1));
    await u.click(within(await panel()).getByRole("link", { name: "Pedidos" }));
    await u.click(await screen.findByRole("link", { name: "Ver detalle del pedido 15" }));
    await u.click(await screen.findByRole("button", { name: "Pasar a preparación" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Pasar a preparación" }));
    await screen.findByText("Pedido #15: En preparación.");
    await u.click(within(await panel()).getByRole("link", { name: "Reportes" }));
    await waitFor(() => expect(consultas).toBe(2));
  });
});

describe("cuentas y direcciones", () => {
  it("el empleado edita su perfil y no ve direcciones de entrega", async () => {
    let cuerpo;
    servidor.use(
      http.patch(`${API}/perfil`, async ({ request }) => {
        cuerpo = await request.json();
        return HttpResponse.json({ usuario: { ...empleado, telefono: "3001234567" } });
      }),
      ...manejadoresBase(empleado)
    );
    const u = userEvent.setup();
    renderApp("/cuenta");
    await u.type(await screen.findByLabelText(/^Teléfono/), "3001234567");
    await u.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() => expect(cuerpo).toEqual({ telefono: "3001234567" }));
    expect(screen.queryByRole("heading", { name: "Direcciones de entrega" })).toBeNull();
  });

  it("el administrador corrige los datos de otra cuenta", async () => {
    let cuerpo;
    const ana = { ...cliente, activo: true, fecha_registro: FECHA };
    servidor.use(
      http.get(`${API}/admin/usuarios`, () => HttpResponse.json(pagina("usuarios", [ana]))),
      http.patch(`${API}/admin/usuarios/7`, async ({ request }) => {
        cuerpo = await request.json();
        return HttpResponse.json({ usuario: { ...ana, ...cuerpo } });
      }),
      ...manejadoresBase(administrador)
    );
    const u = userEvent.setup();
    renderApp("/panel/usuarios");
    await u.click(await screen.findByRole("button", { name: "Editar a Ana Pérez" }));
    const ventana = await screen.findByRole("dialog");
    const nombre = within(ventana).getByLabelText(/^Nombre/);
    await u.clear(nombre);
    await u.type(nombre, "Anabel");
    await u.click(within(ventana).getByRole("button", { name: "Guardar cambios" }));
    expect(await screen.findByText("Datos de Anabel Pérez actualizados.")).toBeInTheDocument();
    expect(cuerpo).toEqual({ nombre: "Anabel" });
  });

  it("el administrador crea, edita y desactiva direcciones de un usuario", async () => {
    const enviados = [];
    const fila = { ...direcciones[1], id_usuario: 7, activo: true, usuario: { id_usuario: 7, nombre: "Ana", apellido: "Pérez", correo: "ana@ejemplo.com" } };
    servidor.use(
      http.get(`${API}/admin/direcciones`, () => HttpResponse.json(pagina("direcciones", [fila]))),
      http.get(`${API}/admin/usuarios/7`, () => HttpResponse.json({ usuario: cliente })),
      http.post(`${API}/admin/usuarios/7/direcciones`, async ({ request }) => {
        enviados.push(["crear", (await request.json()).municipio]);
        return HttpResponse.json({ direccion: fila }, { status: 201 });
      }),
      http.patch(`${API}/admin/direcciones/13`, async ({ request }) => {
        const c = await request.json();
        enviados.push(["editar", c]);
        return HttpResponse.json({ direccion: { ...fila, ...c } });
      }),
      ...manejadoresBase(administrador)
    );
    const u = userEvent.setup();
    renderApp("/panel/direcciones?id_usuario=7");
    expect(await screen.findByText(/Direcciones de entrega de Ana Pérez/)).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Nueva dirección" }));
    let ventana = await screen.findByRole("dialog");
    await u.type(within(ventana).getByLabelText(/Departamento/), "Valle del Cauca");
    await u.type(within(ventana).getByLabelText(/Municipio/), "Buga");
    await u.type(within(ventana).getByLabelText(/^Dirección/), "Calle 1 # 2-3");
    await u.click(within(ventana).getByRole("button", { name: "Agregar dirección" }));
    expect(await screen.findByText("Dirección agregada.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    await u.click(await screen.findByRole("button", { name: "Editar la dirección Carrera 5 # 10-20" }));
    ventana = await screen.findByRole("dialog");
    fireEvent.change(within(ventana).getByLabelText(/Municipio/), { target: { value: "Palmira" } });
    await u.click(within(ventana).getByRole("button", { name: "Guardar cambios" }));
    expect(await screen.findByText("Dirección actualizada.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    await u.click(screen.getByRole("button", { name: "Desactivar la dirección Carrera 5 # 10-20" }));
    await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Desactivar" }));
    expect(await screen.findByText("Dirección desactivada.")).toBeInTheDocument();
    expect(enviados).toEqual([["crear", "Buga"], ["editar", { municipio: "Palmira" }], ["editar", { activo: false }]]);
  });
});

describe("registros: consulta por código y listado de todas las entidades", () => {
  const carrito = {
    id_carrito: 31, estado: "convertido", fecha_creacion: FECHA, activo: true, cantidad_items: 1, cantidad_unidades: 2,
    usuario: { id_usuario: 7, nombre: "Ana", apellido: "Pérez", correo: "ana@ejemplo.com" },
  };

  it("cubre las 10 tablas del modelo", () => {
    expect(Object.keys(ENTIDADES).sort()).toEqual([
      "carrito", "categoria", "detalle_carrito", "detalle_pedido", "direccion", "movimiento_inventario", "pedido", "producto", "usuario", "variante_producto",
    ]);
    for (const entidad of Object.values(ENTIDADES)) {
      expect(entidad.listar).toBeTypeOf("function");
      expect(entidad.obtener).toBeTypeOf("function");
    }
  });

  it("lista carritos, consulta uno por código y lo archiva", async () => {
    let cuerpo;
    let activo = true;
    servidor.use(
      http.get(`${API}/admin/carritos`, () => HttpResponse.json(pagina("carritos", [carrito]))),
      http.get(`${API}/admin/carritos/:id`, ({ params }) =>
        params.id === "31"
          ? HttpResponse.json({ carrito: { ...carrito, activo, detalles: [{ id_detalle_carrito: 88, sku: "CAS-1", cantidad: 2, activo: true }] } })
          : error(404, "carrito_no_encontrado", "El carrito solicitado no existe.")
      ),
      http.patch(`${API}/admin/carritos/31`, async ({ request }) => {
        cuerpo = await request.json();
        activo = cuerpo.activo;
        return HttpResponse.json({ carrito: { ...carrito, activo } });
      }),
      ...manejadoresBase(administrador)
    );
    const u = userEvent.setup();
    renderApp("/panel/registros?entidad=carrito");
    expect(await screen.findByText("Carritos: 1 registro")).toBeInTheDocument();
    await u.type(screen.getByLabelText("Código"), "31");
    await u.click(screen.getByRole("button", { name: "Consultar" }));
    expect(await screen.findByText(/#88 CAS-1 × 2/)).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Archivar carrito" }));
    await waitFor(() => expect(cuerpo).toEqual({ activo: false }));
    expect(await screen.findByRole("button", { name: "Restaurar carrito" })).toBeInTheDocument();

    await u.clear(screen.getByLabelText("Código"));
    await u.type(screen.getByLabelText("Código"), "999");
    await u.click(screen.getByRole("button", { name: "Consultar" }));
    expect(await screen.findByText("No existe el registro #999")).toBeInTheDocument();
  });

  it("es exclusivo del administrador", async () => {
    servidor.use(...manejadoresBase(empleado));
    renderApp("/panel/registros");
    expect(await screen.findByRole("heading", { name: "Esta sección no está disponible para tu rol" })).toBeInTheDocument();
    expect(ubicacionActual.pathname).toBe("/panel/registros");
  });
});
