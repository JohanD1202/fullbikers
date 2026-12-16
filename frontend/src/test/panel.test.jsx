// Pruebas del historial del cliente y del panel de gestión/administración.
// Todas usan MSW (servidor.js): ninguna contacta un backend real ni envía correos.
import { describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { renderApp, ubicacionActual } from "./renderApp";
import { token } from "../api/client";
import { API, administrador, cliente, empleado, error, manejadoresBase, servidor } from "./servidor";

// ---------------------------------------------------------------------------
// Datos con la forma real de la API (capturados del backend local de pruebas)

const pagina = (clave, items, extra = {}) => ({ [clave]: items, total_resultados: items.length, pagina: 1, por_pagina: 15, total_paginas: 1, ...extra });

const resumenPedido = (id, estado, extra = {}) => ({
  id_pedido: id, fecha: "2026-12-12T12:55:58-05:00", estado, fecha_actualizacion: "2026-12-12T12:55:58-05:00",
  municipio_entrega: "Tuluá", departamento_entrega: "Valle del Cauca", cantidad_items: 1, cantidad_unidades: 2,
  subtotal: "130000.00", total: "130000.00", ...extra,
});

const clientePedido = { id_usuario: 7, nombre: "Ana", apellido: "Pérez", correo: "ana@ejemplo.com", telefono: "3001234567" };

const pedidoGestion = (estado, transiciones) => ({
  ...resumenPedido(15, estado),
  entrega: { id_direccion: 12, departamento: "Valle del Cauca", municipio: "Tuluá", direccion: "Calle 26 # 30-15", complemento: "Apto 301", codigo_postal: "763021" },
  observaciones: "Llamar antes",
  detalles: [{
    id_detalle: 1, id_producto: 13, id_variante: 27, nombre: "Soporte de celular para manubrio", referencia: "ACC-SOP-001", imagen: null,
    sku: "ACC-SOP-001", talla: null, color: null, compatibilidad: null, cantidad: 2, precio_unitario: "65000.00", subtotal: "130000.00",
    stock_actual: 18, variante_activa: true,
  }],
  cliente: clientePedido, id_usuario_actualizacion: null, transiciones_permitidas: transiciones,
});

const existencia = (extra = {}) => ({
  id_variante: 4, id_producto: 2, nombre: "Casco abatible Urbano Pro", referencia: "CAS-ABA-002", categoria: "Cascos", id_categoria: 1,
  sku: "CAS-ABA-002-M-BLA", talla: "M", color: "Blanco", compatibilidad: null, stock: 3, stock_minimo: 5, bajo_stock: true, faltante: 2,
  variante_activa: true, producto_activo: true, categoria_activa: true, ...extra,
});

const movimientoCreado = (tipo, cantidad, anterior, nuevo) => ({
  movimiento: {
    id_movimiento: 90, fecha: "2026-12-12T13:00:00-05:00", tipo, cantidad, stock_anterior: anterior, stock_nuevo: nuevo, motivo: "Compra a proveedor",
    id_pedido: null, id_variante: 4, sku: "CAS-ABA-002-M-BLA", talla: "M", color: "Blanco", compatibilidad: null, id_producto: 2,
    producto: "Casco abatible Urbano Pro", referencia: "CAS-ABA-002", usuario: { id_usuario: 8, nombre: "Eva Pérez", rol: "empleado" },
  },
  existencia: existencia({ stock: nuevo }),
});

const categoriasAdmin = [
  { id_categoria: 1, nombre: "Cascos", descripcion: "Cascos integrales", activo: true, fecha_creacion: "2026-11-01T10:00:00-05:00", cantidad_productos: 3, cantidad_productos_activos: 3 },
  { id_categoria: 9, nombre: "Ropa", descripcion: null, activo: false, fecha_creacion: "2026-11-01T10:00:00-05:00", cantidad_productos: 0, cantidad_productos_activos: 0 },
];

const productoAdmin = {
  id_producto: 2, id_categoria: 1, categoria: "Cascos", categoria_activa: true, nombre: "Casco abatible Urbano Pro", referencia: "CAS-ABA-002",
  descripcion: "Casco abatible.", marca: "RutaSegura", precio: "380000.00", imagen: null, activo: true, stock_total: 5, cantidad_variantes: 1,
  cantidad_variantes_activas: 1, variantes_bajo_stock: 1, visible_en_catalogo: true,
  variantes: [{ id_variante: 4, id_producto: 2, talla: "M", color: "Blanco", compatibilidad: null, sku: "CAS-ABA-002-M-BLA", stock: 5, stock_minimo: 5, bajo_stock: false, activo: true }],
};

const usuarioAdmin = (extra) => ({ telefono: null, activo: true, fecha_registro: "2026-11-01T10:00:00-05:00", ...extra });

const rango = { desde: "2026-11-13", hasta: "2026-12-12" };
const ceroPorEstado = ["pendiente", "confirmado", "en_preparacion", "enviado", "entregado", "cancelado"].map((estado) => ({ estado, cantidad: 0, total: "0.00" }));

/** Las 8 estadísticas sin registros (la API devuelve ceros y listas vacías). */
const DESTINO_INFORMES = "informes@ejemplo.com";

function reportesVacios() {
  return [
    http.get(`${API}/reportes/resumen-pedidos`, () =>
      HttpResponse.json({
        rango,
        totales: { total_pedidos: 0, pedidos_validos: 0, pedidos_cancelados: 0, pedidos_entregados: 0, ventas_total: "0.00", ticket_promedio: "0.00", unidades_vendidas: 0, clientes_distintos: 0 },
        por_estado: ceroPorEstado,
        serie_diaria: [{ periodo: "2026-12-12", pedidos: 0, ingresos: "0.00" }],
      })
    ),
    http.get(`${API}/reportes/pedidos-por-estado`, () => HttpResponse.json({ rango, por_estado: ceroPorEstado })),
    http.get(`${API}/reportes/ventas`, () => HttpResponse.json({ rango, agrupacion: "dia", ventas_total: "0.00", pedidos_validos: 0, ticket_promedio: "0.00", serie: [] })),
    http.get(`${API}/reportes/productos-mas-vendidos`, () => HttpResponse.json({ rango, productos: [] })),
    http.get(`${API}/reportes/ventas-por-categoria`, () => HttpResponse.json({ rango, categorias: [] })),
    http.get(`${API}/reportes/clientes-frecuentes`, () => HttpResponse.json({ rango, clientes: [] })),
    http.get(`${API}/reportes/inventario`, () =>
      HttpResponse.json({ totales: { unidades: 0, variantes: 0, variantes_bajo_stock: 0, variantes_agotadas: 0, valor_inventario: "0.00" }, por_categoria: [] })
    ),
    http.get(`${API}/reportes/correo-destino`, () => HttpResponse.json({ destinatario: DESTINO_INFORMES, configurado: true })),
    http.get(`${API}/reportes/movimientos-inventario`, () =>
      HttpResponse.json({ rango, por_tipo: [{ tipo: "entrada", movimientos: 0, unidades: 0 }, { tipo: "salida", movimientos: 0, unidades: 0 }, { tipo: "ajuste", movimientos: 0, unidades: 0, ajuste_neto: 0 }], serie_diaria: [] })
    ),
  ];
}

const dialogo = () => screen.findByRole("dialog");

// ---------------------------------------------------------------------------

describe("navegación y permisos por rol", () => {
  it("el cliente ve «Mis pedidos», no ve el panel y /panel le niega el acceso", async () => {
    servidor.use(...manejadoresBase(cliente));
    renderApp("/panel/pedidos");
    expect(await screen.findByRole("heading", { name: "Esta sección no está disponible para tu rol" })).toBeInTheDocument();
    const nav = screen.getAllByRole("navigation", { name: "Principal" })[0];
    expect(within(nav).getByRole("link", { name: /Mis pedidos/ })).toBeInTheDocument();
    expect(within(nav).queryByRole("link", { name: /Gestión|Administración/ })).toBeNull();
  });

  it("el empleado entra a su bandeja, sin las secciones del administrador", async () => {
    servidor.use(...manejadoresBase(empleado), http.get(`${API}/gestion/pedidos`, () => HttpResponse.json(pagina("pedidos", []))));
    renderApp("/panel");
    expect(await screen.findByRole("heading", { name: "Pedidos recibidos" })).toBeInTheDocument();
    expect(ubicacionActual.pathname).toBe("/panel/pedidos");
    const panel = screen.getByRole("navigation", { name: "Panel" });
    expect(within(panel).getByRole("link", { name: "Existencias" })).toBeInTheDocument();
    for (const nombre of ["Productos", "Categorías", "Usuarios", "Reportes", "Resumen"]) {
      expect(within(panel).queryByRole("link", { name: nombre })).toBeNull();
    }
  });

  it("el empleado no puede abrir rutas del administrador aunque escriba la URL", async () => {
    servidor.use(...manejadoresBase(empleado));
    renderApp("/panel/usuarios");
    expect(await screen.findByRole("heading", { name: "Esta sección no está disponible para tu rol" })).toBeInTheDocument();
  });

  it("un 403 de la API muestra el error sin cerrar la sesión", async () => {
    servidor.use(...manejadoresBase(empleado), http.get(`${API}/gestion/pedidos`, () => error(403, "acceso_denegado", "No tiene permiso para esta operación.")));
    renderApp("/panel/pedidos");
    expect(await screen.findByText("No tiene permiso para esta operación.")).toBeInTheDocument();
    expect(token.obtener()).not.toBeNull();
    expect(ubicacionActual.pathname).toBe("/panel/pedidos");
  });

  it("si la sesión vence en el panel, vuelve al login", async () => {
    servidor.use(...manejadoresBase(administrador), http.get(`${API}/admin/usuarios`, () => error(401, "token_expirado", "La sesión expiró. Inicie sesión de nuevo.")));
    renderApp("/panel/usuarios");
    expect(await screen.findByRole("heading", { name: "Inicia sesión" })).toBeInTheDocument();
    expect(token.obtener()).toBeNull();
  });
});

describe("historial de pedidos del cliente (RF-20, RF-21)", () => {
  it("lista los pedidos con su estado, filtra por estado y no ofrece cancelar", async () => {
    const estadosPedidos = [];
    servidor.use(
      ...manejadoresBase(cliente),
      http.get(`${API}/pedidos`, ({ request }) => {
        const estado = new URL(request.url).searchParams.get("estado");
        estadosPedidos.push(estado);
        const todos = [resumenPedido(15, "pendiente"), resumenPedido(11, "entregado", { total: "380000.00" })];
        return HttpResponse.json(pagina("pedidos", estado ? todos.filter((p) => p.estado === estado) : todos, { por_pagina: 10 }));
      })
    );
    const u = userEvent.setup();
    renderApp("/pedidos");
    expect(await screen.findByRole("link", { name: /Pedido #15, Pendiente/ })).toHaveAttribute("href", "/pedidos/15");
    expect(screen.getByRole("link", { name: /Pedido #11, Entregado, total \$\s?380\.000/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Cancelar/ })).toBeNull();

    await u.click(screen.getByRole("radio", { name: "Entregado" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: /Pedido #15/ })).toBeNull());
    expect(estadosPedidos).toContain("entregado");
    expect(ubicacionActual.search).toBe("?estado=entregado");
  });

  it("sin pedidos invita a explorar el catálogo", async () => {
    servidor.use(...manejadoresBase(cliente), http.get(`${API}/pedidos`, () => HttpResponse.json(pagina("pedidos", [], { total_paginas: 0 }))));
    renderApp("/pedidos");
    expect(await screen.findByRole("heading", { name: "Aún no tienes pedidos" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Explorar el catálogo" })).toBeInTheDocument();
  });
});

describe("gestión de pedidos (RF-32, RF-33)", () => {
  it("la bandeja envía los filtros documentados y enlaza al detalle", async () => {
    const consultas = [];
    servidor.use(
      ...manejadoresBase(empleado),
      http.get(`${API}/gestion/pedidos`, ({ request }) => {
        consultas.push(Object.fromEntries(new URL(request.url).searchParams));
        return HttpResponse.json(pagina("pedidos", [{ ...resumenPedido(15, "pendiente"), cliente: clientePedido }]));
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/pedidos");
    expect(await screen.findByText("ana@ejemplo.com")).toBeInTheDocument();
    await u.selectOptions(screen.getByLabelText("Estado"), "pendiente");
    await waitFor(() => expect(consultas.at(-1)).toMatchObject({ estado: "pendiente", pagina: "1", por_pagina: "15" }));
    expect(screen.getByRole("link", { name: "Ver detalle del pedido 15" })).toHaveAttribute("href", "/panel/pedidos/15");
  });

  it("muestra solo las transiciones permitidas y confirma el cambio una sola vez", async () => {
    let actual = pedidoGestion("pendiente", ["confirmado", "cancelado"]);
    const cambios = [];
    servidor.use(
      ...manejadoresBase(empleado),
      http.get(`${API}/gestion/pedidos/15`, () => HttpResponse.json({ pedido: actual })),
      http.patch(`${API}/gestion/pedidos/15/estado`, async ({ request }) => {
        const cuerpo = await request.json();
        cambios.push(cuerpo);
        await new Promise((r) => setTimeout(r, 50));
        actual = pedidoGestion("confirmado", ["en_preparacion", "cancelado"]);
        return HttpResponse.json({ pedido: actual });
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/pedidos/15");
    expect(await screen.findByRole("heading", { name: "Pedido #15" })).toBeInTheDocument();
    expect(screen.getByText(/Calle 26 # 30-15, Apto 301/)).toBeInTheDocument();
    expect(screen.getByText("Llamar antes")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirmar pedido" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Marcar como enviado" })).toBeNull();

    await u.click(screen.getByRole("button", { name: "Confirmar pedido" }));
    const ventana = await dialogo();
    const boton = within(ventana).getByRole("button", { name: "Confirmar pedido" });
    await u.dblClick(boton);
    expect(await screen.findByText("Pedido #15: Confirmado.")).toBeInTheDocument();
    expect(cambios).toEqual([{ estado: "confirmado" }]);
    expect(await screen.findByRole("button", { name: "Pasar a preparación" })).toBeInTheDocument();
  });

  it("al cancelar advierte que el stock se devuelve", async () => {
    servidor.use(
      ...manejadoresBase(empleado),
      http.get(`${API}/gestion/pedidos/15`, () => HttpResponse.json({ pedido: pedidoGestion("confirmado", ["en_preparacion", "cancelado"]) })),
      http.patch(`${API}/gestion/pedidos/15/estado`, () => HttpResponse.json({ pedido: pedidoGestion("cancelado", []) }))
    );
    const u = userEvent.setup();
    renderApp("/panel/pedidos/15");
    await u.click(await screen.findByRole("button", { name: "Cancelar pedido" }));
    const ventana = await dialogo();
    expect(within(ventana).getByText(/Se devolverán al inventario las 2 unidades/)).toBeInTheDocument();
    await u.click(within(ventana).getByRole("button", { name: "Sí, cancelar pedido" }));
    expect(await screen.findByText(/Las unidades se devolvieron al inventario/)).toBeInTheDocument();
    expect(await screen.findByText(/estado final \(Cancelado\)/)).toBeInTheDocument();
  });

  it("ante un 409 muestra el motivo y recarga el estado real", async () => {
    let lecturas = 0;
    servidor.use(
      ...manejadoresBase(empleado),
      http.get(`${API}/gestion/pedidos/15`, () => {
        lecturas += 1;
        return HttpResponse.json({ pedido: lecturas === 1 ? pedidoGestion("pendiente", ["confirmado", "cancelado"]) : pedidoGestion("cancelado", []) });
      }),
      http.patch(`${API}/gestion/pedidos/15/estado`, () =>
        error(409, "transicion_no_permitida", "No se puede pasar el pedido de 'cancelado' a 'confirmado'.", { estado_actual: "cancelado", estado_solicitado: "confirmado", transiciones_permitidas: [] })
      )
    );
    const u = userEvent.setup();
    renderApp("/panel/pedidos/15");
    await u.click(await screen.findByRole("button", { name: "Confirmar pedido" }));
    await u.click(within(await dialogo()).getByRole("button", { name: "Confirmar pedido" }));
    expect(await screen.findByText(/No se puede pasar el pedido de 'cancelado' a 'confirmado'/)).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("button", { name: "Confirmar pedido" })).toBeNull());
    expect(lecturas).toBe(2);
  });
});

describe("inventario (RF-29 a RF-31, RF-34)", () => {
  it("el empleado registra una entrada y ve el stock que devuelve la API", async () => {
    const cuerpos = [];
    servidor.use(
      ...manejadoresBase(empleado),
      http.get(`${API}/inventario`, () => HttpResponse.json(pagina("variantes", [existencia()]))),
      http.post(`${API}/inventario/movimientos`, async ({ request }) => {
        cuerpos.push(await request.json());
        return HttpResponse.json(movimientoCreado("entrada", 5, 3, 8), { status: 201 });
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/inventario");
    expect(await screen.findByText("Bajo (faltan 2)")).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Registrar movimiento de CAS-ABA-002-M-BLA" }));
    const ventana = await dialogo();
    const tipos = within(ventana).getAllByRole("option").map((o) => o.textContent);
    expect(tipos).toEqual(["Entrada", "Salida", "Ajuste"]); // HU-19: el empleado también ajusta
    await u.type(within(ventana).getByLabelText(/^Cantidad/), "5");
    await u.type(within(ventana).getByLabelText(/^Motivo/), "Compra a proveedor");
    await u.click(within(ventana).getByRole("button", { name: "Registrar entrada" }));
    expect(await screen.findByText(/Entrada registrada en CAS-ABA-002-M-BLA: stock 3 → 8/)).toBeInTheDocument();
    expect(cuerpos).toEqual([{ id_variante: 4, tipo: "entrada", cantidad: 5, motivo: "Compra a proveedor" }]);
  });

  it("una salida mayor al stock muestra el stock disponible del servidor", async () => {
    servidor.use(
      ...manejadoresBase(empleado),
      http.get(`${API}/inventario`, () => HttpResponse.json(pagina("variantes", [existencia()]))),
      http.post(`${API}/inventario/movimientos`, () => error(409, "stock_insuficiente", "No hay stock suficiente para esta salida.", { stock_disponible: 3 }))
    );
    const u = userEvent.setup();
    renderApp("/panel/inventario");
    await u.click(await screen.findByRole("button", { name: "Registrar movimiento de CAS-ABA-002-M-BLA" }));
    const ventana = await dialogo();
    await u.selectOptions(within(ventana).getByLabelText(/Tipo de movimiento/), "salida");
    await u.type(within(ventana).getByLabelText(/^Cantidad/), "9");
    await u.type(within(ventana).getByLabelText(/^Motivo/), "Daño");
    await u.click(within(ventana).getByRole("button", { name: "Registrar salida" }));
    expect(await within(ventana).findByText("No hay stock suficiente para esta salida. Stock disponible según el servidor: 3.")).toBeInTheDocument();
  });

  it("el administrador puede registrar ajustes con signo", async () => {
    const cuerpos = [];
    servidor.use(
      ...manejadoresBase(administrador),
      http.get(`${API}/carrito`, () => HttpResponse.json({ carrito: { id_carrito: null, estado: "abierto", items: [], cantidad_items: 0, cantidad_unidades: 0, total: "0.00", vacio: true, todos_disponibles: true } })),
      http.get(`${API}/inventario`, () => HttpResponse.json(pagina("variantes", [existencia()]))),
      http.post(`${API}/inventario/movimientos`, async ({ request }) => {
        cuerpos.push(await request.json());
        return HttpResponse.json(movimientoCreado("ajuste", -1, 3, 2), { status: 201 });
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/inventario");
    await u.click(await screen.findByRole("button", { name: "Registrar movimiento de CAS-ABA-002-M-BLA" }));
    const ventana = await dialogo();
    await u.selectOptions(within(ventana).getByLabelText(/Tipo de movimiento/), "ajuste");
    await u.type(within(ventana).getByLabelText(/^Diferencia/), "0");
    await u.type(within(ventana).getByLabelText(/^Motivo/), "Conteo físico");
    await u.click(within(ventana).getByRole("button", { name: "Registrar ajuste" }));
    expect(await within(ventana).findByText(/no puede ser 0/)).toBeInTheDocument();
    expect(cuerpos).toEqual([]);
    await u.clear(within(ventana).getByLabelText(/^Diferencia/));
    await u.type(within(ventana).getByLabelText(/^Diferencia/), "-1");
    await u.click(within(ventana).getByRole("button", { name: "Registrar ajuste" }));
    expect(await screen.findByText(/Ajuste registrado en CAS-ABA-002-M-BLA: stock 3 → 2/)).toBeInTheDocument();
    expect(cuerpos).toEqual([{ id_variante: 4, tipo: "ajuste", cantidad: -1, motivo: "Conteo físico" }]);
  });

  it("stock bajo identifica las variantes agotadas", async () => {
    servidor.use(
      ...manejadoresBase(empleado),
      http.get(`${API}/inventario/stock-bajo`, () => HttpResponse.json(pagina("variantes", [existencia({ stock: 0, faltante: 5, sku: "CAS-ABA-002-XL-BLA", id_variante: 6 }), existencia()])))
    );
    renderApp("/panel/stock-bajo");
    expect(await screen.findByText("Agotado")).toBeInTheDocument();
    expect(screen.getByText("Bajo (faltan 2)")).toBeInTheDocument();
  });

  it("el kárdex muestra stock anterior, cantidad, resultante, motivo y responsable", async () => {
    let filtro = null;
    servidor.use(
      ...manejadoresBase(empleado),
      http.get(`${API}/inventario/variantes/4`, () => HttpResponse.json({ variante: existencia() })),
      http.get(`${API}/inventario/movimientos`, ({ request }) => {
        filtro = new URL(request.url).searchParams.get("id_variante");
        return HttpResponse.json(pagina("movimientos", [{ ...movimientoCreado("salida", 2, 20, 18).movimiento, motivo: "Venta del pedido #1", id_pedido: 1 }]));
      })
    );
    renderApp("/panel/movimientos?id_variante=4");
    const fila = (await screen.findByText("Venta del pedido #1")).closest("tr");
    expect(within(fila).getByText("20")).toBeInTheDocument();
    expect(within(fila).getByText("−2")).toBeInTheDocument();
    expect(within(fila).getByText("18")).toBeInTheDocument();
    expect(within(fila).getByText("Eva Pérez")).toBeInTheDocument();
    expect(within(fila).getByRole("link", { name: "Pedido #1" })).toHaveAttribute("href", "/panel/pedidos/1");
    expect(filtro).toBe("4");
  });
});

describe("catálogo del administrador (RF-22 a RF-28)", () => {
  it("crea un producto con variantes y lleva cada error a su campo", async () => {
    const cuerpos = [];
    servidor.use(
      ...manejadoresBase(administrador),
      http.get(`${API}/admin/categorias`, () => HttpResponse.json({ categorias: categoriasAdmin })),
      http.post(`${API}/admin/productos`, async ({ request }) => {
        const cuerpo = await request.json();
        cuerpos.push(cuerpo);
        if (cuerpos.length === 1) return error(409, "referencia_duplicada", "Ya existe un producto con esa referencia.", { referencia: "CAS-NUE-001" });
        if (cuerpos.length === 2) return error(400, "validacion", "Revise los datos ingresados.", { campos: { "variantes[0].sku": "El SKU solo admite letras." } });
        return HttpResponse.json({ producto: { ...productoAdmin, id_producto: 30, nombre: cuerpo.nombre } }, { status: 201 });
      }),
      http.get(`${API}/admin/productos/30`, () => HttpResponse.json({ producto: { ...productoAdmin, id_producto: 30, nombre: "Casco nuevo" } }))
    );
    const u = userEvent.setup();
    renderApp("/panel/productos/nuevo");
    await u.click(await screen.findByRole("button", { name: "Crear producto" }));
    expect(await screen.findByText("El nombre es obligatorio.")).toBeInTheDocument();
    expect(cuerpos).toEqual([]);

    await u.type(screen.getByLabelText(/^Nombre/), "Casco nuevo");
    await u.type(screen.getByLabelText(/^Referencia/), "cas-nue-001");
    await waitFor(() => expect(screen.getByRole("option", { name: "Cascos" })).toBeInTheDocument());
    await u.selectOptions(screen.getByLabelText(/^Categoría/), "1");
    expect(screen.getByRole("option", { name: "Ropa (inactiva)" })).toBeDisabled();
    await u.type(screen.getByLabelText(/^Precio/), "129900");
    await u.type(screen.getByLabelText(/^URL de la imagen/), "https://cdn.ejemplo.com/casco.webp");
    expect(screen.getByRole("img", { name: "Casco nuevo" })).toHaveAttribute("src", "https://cdn.ejemplo.com/casco.webp");
    await u.type(screen.getByLabelText(/^Talla/), "M");
    await u.type(screen.getByLabelText(/^SKU/), "cas-nue-001-m");
    await u.clear(screen.getByLabelText(/^Stock inicial/));
    await u.type(screen.getByLabelText(/^Stock inicial/), "4");
    await u.click(screen.getByRole("button", { name: "Crear producto" }));

    expect(await screen.findByText("Ya existe un producto con esa referencia.")).toBeInTheDocument();
    expect(cuerpos[0]).toEqual({
      id_categoria: 1, nombre: "Casco nuevo", referencia: "CAS-NUE-001", descripcion: null, marca: null, precio: "129900",
      imagen: "https://cdn.ejemplo.com/casco.webp",
      variantes: [{ talla: "M", color: null, compatibilidad: null, sku: "CAS-NUE-001-M", stock_minimo: 5, stock_inicial: 4 }],
    });

    await u.click(screen.getByRole("button", { name: "Crear producto" }));
    expect(await screen.findByText("El SKU solo admite letras.")).toBeInTheDocument();

    await u.click(screen.getByRole("button", { name: "Crear producto" }));
    expect(await screen.findByText("Producto «Casco nuevo» creado.")).toBeInTheDocument();
    await waitFor(() => expect(ubicacionActual.pathname).toBe("/panel/productos/30"));
  });

  it("al editar envía solo los campos que cambiaron y no permite editar el stock", async () => {
    const cuerpos = [];
    servidor.use(
      ...manejadoresBase(administrador),
      http.get(`${API}/admin/categorias`, () => HttpResponse.json({ categorias: categoriasAdmin })),
      http.get(`${API}/admin/productos/2`, () => HttpResponse.json({ producto: productoAdmin })),
      http.patch(`${API}/admin/productos/2`, async ({ request }) => {
        const cuerpo = await request.json();
        cuerpos.push(cuerpo);
        return HttpResponse.json({ producto: { ...productoAdmin, ...cuerpo } });
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/productos/2");
    const precio = await screen.findByLabelText(/^Precio/);
    expect(precio).toHaveValue("380000");
    expect(screen.getByRole("button", { name: "Guardar cambios" })).toBeDisabled();
    expect(screen.queryByLabelText(/^Stock$/)).toBeNull();
    await u.clear(precio);
    await u.type(precio, "399900");
    await u.click(screen.getByRole("button", { name: "Guardar cambios" }));
    expect(await screen.findByText("Cambios guardados.")).toBeInTheDocument();
    expect(cuerpos).toEqual([{ precio: "399900" }]);
  });

  it("desactivar un producto pide confirmación", async () => {
    const cuerpos = [];
    servidor.use(
      ...manejadoresBase(administrador),
      http.get(`${API}/admin/categorias`, () => HttpResponse.json({ categorias: categoriasAdmin })),
      http.get(`${API}/admin/productos`, () => HttpResponse.json(pagina("productos", [productoAdmin]))),
      http.patch(`${API}/admin/productos/2`, async ({ request }) => {
        cuerpos.push(await request.json());
        return HttpResponse.json({ producto: { ...productoAdmin, activo: false } });
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/productos");
    await u.click(await screen.findByRole("button", { name: "Desactivar Casco abatible Urbano Pro" }));
    const ventana = await dialogo();
    expect(within(ventana).getByText(/Dejará de aparecer en el catálogo/)).toBeInTheDocument();
    await u.click(within(ventana).getByRole("button", { name: "Volver" }));
    expect(cuerpos).toEqual([]);
    await u.click(screen.getByRole("button", { name: "Desactivar Casco abatible Urbano Pro" }));
    await u.click(within(await dialogo()).getByRole("button", { name: "Desactivar" }));
    expect(await screen.findByText("«Casco abatible Urbano Pro» desactivado.")).toBeInTheDocument();
    expect(cuerpos).toEqual([{ activo: false }]);
  });

  it("categorías: crea, informa duplicados y confirma la desactivación con sus productos", async () => {
    const creadas = [];
    const cambios = [];
    servidor.use(
      ...manejadoresBase(administrador),
      http.get(`${API}/admin/categorias`, () => HttpResponse.json({ categorias: categoriasAdmin })),
      http.post(`${API}/admin/categorias`, async ({ request }) => {
        creadas.push(await request.json());
        return creadas.length === 1
          ? error(409, "categoria_duplicada", "Ya existe una categoría con ese nombre.")
          : HttpResponse.json({ categoria: { ...categoriasAdmin[0], id_categoria: 10, nombre: "Botas" } }, { status: 201 });
      }),
      http.patch(`${API}/admin/categorias/1`, async ({ request }) => {
        cambios.push(await request.json());
        return HttpResponse.json({ categoria: { ...categoriasAdmin[0], activo: false } });
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/categorias");
    expect(await screen.findByText("3 activos de 3")).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Nueva categoría" }));
    let ventana = await dialogo();
    // El campo con autoFocus conserva el foco aunque la ventana termine de abrirse.
    await new Promise((r) => setTimeout(r, 60));
    expect(within(ventana).getByLabelText(/^Nombre/)).toHaveFocus();
    await u.type(within(ventana).getByLabelText(/^Nombre/), "Cascos");
    await u.click(within(ventana).getByRole("button", { name: "Crear categoría" }));
    expect(await within(ventana).findByText("Ya existe una categoría con ese nombre.")).toBeInTheDocument();
    await u.clear(within(ventana).getByLabelText(/^Nombre/));
    await u.type(within(ventana).getByLabelText(/^Nombre/), "Botas");
    await u.click(within(ventana).getByRole("button", { name: "Crear categoría" }));
    expect(await screen.findByText("Categoría «Botas» creada.")).toBeInTheDocument();
    expect(creadas.at(-1)).toEqual({ nombre: "Botas", descripcion: null });

    await u.click(screen.getByRole("button", { name: "Desactivar Cascos" }));
    ventana = await dialogo();
    expect(within(ventana).getByText(/Sus 3 productos activos dejarán de verse en el catálogo/)).toBeInTheDocument();
    await u.click(within(ventana).getByRole("button", { name: "Desactivar" }));
    expect(await screen.findByText("Categoría «Cascos» desactivada.")).toBeInTheDocument();
    expect(cambios).toEqual([{ activo: false }]);
  });
});

describe("usuarios (administrador)", () => {
  it("crea un empleado, cambia roles con confirmación y no actúa sobre la propia cuenta", async () => {
    const creados = [];
    const cambios = [];
    const lista = [
      usuarioAdmin({ ...administrador }),
      usuarioAdmin({ id_usuario: 7, nombre: "Ana", apellido: "Pérez", correo: "ana@ejemplo.com", rol: "cliente" }),
    ];
    servidor.use(
      ...manejadoresBase(administrador),
      http.get(`${API}/admin/usuarios`, () => HttpResponse.json(pagina("usuarios", lista))),
      http.post(`${API}/admin/usuarios`, async ({ request }) => {
        const cuerpo = await request.json();
        creados.push(cuerpo);
        return HttpResponse.json({ usuario: usuarioAdmin({ id_usuario: 20, nombre: cuerpo.nombre, apellido: cuerpo.apellido, correo: cuerpo.correo, rol: cuerpo.rol }) }, { status: 201 });
      }),
      http.patch(`${API}/admin/usuarios/7`, async ({ request }) => {
        const cuerpo = await request.json();
        cambios.push(cuerpo);
        return HttpResponse.json({ usuario: { ...lista[1], ...cuerpo } });
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/usuarios");
    const propia = (await screen.findByText("Tu cuenta")).closest("tr");
    expect(within(propia).queryByRole("button")).toBeNull();
    expect(within(propia).queryByRole("combobox")).toBeNull();
    expect(document.body.textContent).not.toMatch(/hash|contrasena_hash/i);

    await u.click(screen.getByRole("button", { name: "Crear usuario" }));
    const ventana = await dialogo();
    expect(within(ventana).getByLabelText(/^Rol/)).toHaveValue("empleado");
    await u.type(within(ventana).getByLabelText(/^Nombre/), "Eva");
    await u.type(within(ventana).getByLabelText(/^Apellido/), "Gómez");
    await u.type(within(ventana).getByLabelText(/^Correo electrónico/), "Eva@Fullbikers.co");
    await u.type(within(ventana).getByLabelText(/^Contraseña inicial/), "Segura2026");
    await u.click(within(ventana).getByRole("button", { name: "Crear usuario" }));
    expect(await screen.findByText("Cuenta de Eva Gómez creada como empleado.")).toBeInTheDocument();
    expect(creados).toEqual([{ nombre: "Eva", apellido: "Gómez", correo: "eva@fullbikers.co", telefono: null, contrasena: "Segura2026", rol: "empleado" }]);

    await u.selectOptions(screen.getByLabelText("Rol de Ana Pérez"), "empleado");
    const confirmar = await dialogo();
    expect(within(confirmar).getByText(/Podrá gestionar pedidos e inventario/)).toBeInTheDocument();
    await u.click(within(confirmar).getByRole("button", { name: "Cambiar rol" }));
    expect(await screen.findByText("Ana Pérez ahora es empleado.")).toBeInTheDocument();

    await u.click(screen.getByRole("button", { name: "Desactivar a Ana Pérez" }));
    await u.click(within(await dialogo()).getByRole("button", { name: "Desactivar" }));
    expect(await screen.findByText("Cuenta de Ana Pérez desactivada.")).toBeInTheDocument();
    expect(cambios).toEqual([{ rol: "empleado" }, { activo: false }]);
  });
});

describe("estadísticas y reportes (RF-35)", () => {
  it("el resumen sin datos muestra ceros y estados vacíos, nunca datos ficticios", async () => {
    servidor.use(...manejadoresBase(administrador), ...reportesVacios());
    renderApp("/panel");
    expect(await screen.findByRole("heading", { name: "Resumen del negocio" })).toBeInTheDocument();
    expect(await screen.findByText("No hubo ventas en este periodo.")).toBeInTheDocument();
    expect(await screen.findByText("No hay pedidos en este periodo.")).toBeInTheDocument();
    expect(screen.getByText("Ningún producto vendido en este periodo.")).toBeInTheDocument();
    expect(screen.getByText("Sin compras de clientes en este periodo.")).toBeInTheDocument();
    expect(screen.getByText(/Periodo: 13 de nov de 2026 a 12 de dic de 2026/)).toBeInTheDocument();
    const ventas = screen.getByText("Ventas", { selector: "dt" }).closest("div");
    expect(within(ventas).getByText(/\$\s?0/)).toBeInTheDocument();
  });

  it("dibuja barras con los datos reales y ofrece la vista de tabla", async () => {
    servidor.use(...manejadoresBase(administrador), ...reportesVacios());
    // MSW: dentro de una misma llamada a use() gana el primer manejador; el reemplazo va en otra llamada.
    servidor.use(
      http.get(`${API}/reportes/productos-mas-vendidos`, () =>
        HttpResponse.json({ rango, productos: [{ id_producto: 13, nombre: "Soporte de celular", referencia: "ACC-SOP-001", categoria: "Accesorios", unidades: 2, ingresos: "130000.00", pedidos: 1 }] })
      )
    );
    const u = userEvent.setup();
    renderApp("/panel");
    expect(await screen.findByRole("listitem", { name: /Soporte de celular: 2\. 2 unidades en 1 pedido/ })).toBeInTheDocument();
    const tarjeta = screen.getByRole("heading", { name: "Productos más vendidos" }).closest("section");
    await u.click(within(tarjeta).getByRole("button", { name: "Ver tabla" }));
    const tabla = within(tarjeta).getByRole("table");
    expect(within(tabla).getByText(/\$\s?130\.000/)).toBeInTheDocument();
  });

  it("un periodo inválido muestra el error del backend", async () => {
    servidor.use(...manejadoresBase(administrador), ...reportesVacios());
    servidor.use(
      http.get(`${API}/reportes/resumen-pedidos`, () => error(400, "parametro_invalido", "El rango de fechas no puede superar 731 días.", { parametro: "desde" }))
    );
    renderApp("/panel?desde=2020-01-01&hasta=2026-12-12");
    expect(await screen.findByRole("heading", { name: "Revisa el periodo" })).toBeInTheDocument();
    expect(screen.getByText("El rango de fechas no puede superar 731 días.")).toBeInTheDocument();
  });

  it("descarga el PDF con el nombre del servidor y revoca la URL temporal", async () => {
    const crear = vi.fn(() => "blob:fullbikers/pdf");
    const revocar = vi.fn();
    const original = { crear: URL.createObjectURL, revocar: URL.revokeObjectURL };
    URL.createObjectURL = crear;
    URL.revokeObjectURL = revocar;
    const descargados = [];
    const clic = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
      descargados.push(this.download);
    });
    let solicitudes = 0;
    servidor.use(
      ...manejadoresBase(administrador),
      ...reportesVacios(),
      http.get(`${API}/reportes/ventas/pdf`, async ({ request }) => {
        solicitudes += 1;
        expect(new URL(request.url).searchParams.get("desde")).toBe("2026-12-01");
        await new Promise((r) => setTimeout(r, 30));
        return new HttpResponse("%PDF-1.3", {
          headers: { "Content-Type": "application/pdf", "Content-Disposition": 'attachment; filename="fullbikers-ventas-2026-12-01-a-2026-12-12.pdf"' },
        });
      })
    );
    try {
      const u = userEvent.setup();
      renderApp("/panel/reportes?tipo=ventas&desde=2026-12-01&hasta=2026-12-12");
      await u.dblClick(await screen.findByRole("button", { name: "Descargar PDF" }));
      expect(await screen.findByText("Descargado: fullbikers-ventas-2026-12-01-a-2026-12-12.pdf")).toBeInTheDocument();
      expect(descargados).toEqual(["fullbikers-ventas-2026-12-01-a-2026-12-12.pdf"]);
      expect(solicitudes).toBe(1);
      await waitFor(() => expect(revocar).toHaveBeenCalledWith("blob:fullbikers/pdf"), { timeout: 2000 });
    } finally {
      clic.mockRestore();
      URL.createObjectURL = original.crear;
      URL.revokeObjectURL = original.revocar;
    }
  });

  it("si el PDF falla, avisa el error sin descargar nada", async () => {
    const clic = vi.spyOn(HTMLAnchorElement.prototype, "click");
    servidor.use(
      ...manejadoresBase(administrador),
      ...reportesVacios(),
      http.get(`${API}/reportes/pedidos/pdf`, () => error(500, "error_interno", "Ocurrió un error inesperado. Intente de nuevo más tarde."))
    );
    try {
      const u = userEvent.setup();
      renderApp("/panel/reportes");
      await u.click(await screen.findByRole("button", { name: "Descargar PDF" }));
      expect(await screen.findByText("Ocurrió un error inesperado. Intente de nuevo más tarde.")).toBeInTheDocument();
      expect(clic).not.toHaveBeenCalled();
    } finally {
      clic.mockRestore();
    }
  });

  it("envía el informe al destinatario fijo del servidor, en solo lectura y sin duplicar el envío", async () => {
    const envios = [];
    servidor.use(
      ...manejadoresBase(administrador),
      ...reportesVacios(),
      http.post(`${API}/reportes/enviar`, async ({ request }) => {
        envios.push(await request.json());
        await new Promise((r) => setTimeout(r, 50));
        return HttpResponse.json({ enviado: true, destinatario: DESTINO_INFORMES, tipo: "inventario", archivo: "fullbikers-inventario-2026-11-13-a-2026-12-12.pdf", rango });
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/reportes?tipo=inventario");
    await u.click(await screen.findByRole("button", { name: "Enviar por correo" }));
    const ventana = await dialogo();
    // El destino se muestra como texto: no hay campos para editarlo, añadirlo ni elegirlo.
    expect(await within(ventana).findByText(DESTINO_INFORMES)).toBeInTheDocument();
    expect(within(ventana).queryByRole("textbox")).toBeNull();
    expect(within(ventana).queryByRole("combobox")).toBeNull();
    expect(within(ventana).queryByLabelText(/Destinatario/)).toBeNull();
    expect(within(ventana).getByText(/no se puede cambiar desde aquí/)).toBeInTheDocument();

    await u.dblClick(within(ventana).getByRole("button", { name: "Enviar informe" }));
    expect(await screen.findByText(new RegExp(`enviado a ${DESTINO_INFORMES}`))).toBeInTheDocument();
    expect(envios).toEqual([{ tipo: "inventario" }]);
  });

  it("no permite enviar si el servidor no tiene destinatario configurado", async () => {
    const envios = [];
    servidor.use(...manejadoresBase(administrador), ...reportesVacios());
    servidor.use(
      http.get(`${API}/reportes/correo-destino`, () => HttpResponse.json({ destinatario: null, configurado: false })),
      http.post(`${API}/reportes/enviar`, () => {
        envios.push(1);
        return HttpResponse.json({});
      })
    );
    const u = userEvent.setup();
    renderApp("/panel/reportes");
    await u.click(await screen.findByRole("button", { name: "Enviar por correo" }));
    const ventana = await dialogo();
    expect(await within(ventana).findByText("No configurado")).toBeInTheDocument();
    expect(within(ventana).getByText(/no está configurado en el servidor/)).toBeInTheDocument();
    expect(within(ventana).getByRole("button", { name: "Enviar informe" })).toBeDisabled();
    expect(envios).toEqual([]);
  });

  it("explica correo_no_configurado (503) y correo_no_enviado (502) con su motivo", async () => {
    let respuesta = () => error(503, "correo_no_configurado", "El envío de correo no está configurado en el servidor.");
    servidor.use(...manejadoresBase(administrador), ...reportesVacios(), http.post(`${API}/reportes/enviar`, () => respuesta()));
    const u = userEvent.setup();
    renderApp("/panel/reportes");
    await u.click(await screen.findByRole("button", { name: "Enviar por correo" }));
    const ventana = await dialogo();
    await within(ventana).findByText(DESTINO_INFORMES);
    await u.click(within(ventana).getByRole("button", { name: "Enviar informe" }));
    expect(await within(ventana).findByText(/no está configurado en el servidor. Descarga el PDF/)).toBeInTheDocument();
    expect(token.obtener()).not.toBeNull();

    respuesta = () => error(502, "correo_no_enviado", "No fue posible enviar el correo.", { motivo: "configuracion_remitente" });
    await u.click(within(ventana).getByRole("button", { name: "Enviar informe" }));
    expect(await within(ventana).findByText(/dominio sin verificar/)).toBeInTheDocument();

    respuesta = () => error(502, "correo_no_enviado", "No fue posible enviar el correo.", { motivo: "limite_de_envios" });
    await u.click(within(ventana).getByRole("button", { name: "Enviar informe" }));
    expect(await within(ventana).findByText(/límite de envíos/)).toBeInTheDocument();
  });
});

describe("consultas adicionales", () => {
  it("lista las 14 consultas con su pantalla", async () => {
    servidor.use(...manejadoresBase(administrador));
    renderApp("/panel/consultas");
    expect(await screen.findByRole("heading", { name: "Consultas adicionales" })).toBeInTheDocument();
    const filas = within(screen.getByRole("table")).getAllByRole("row");
    expect(filas).toHaveLength(15);
    expect(screen.getByRole("link", { name: "Ver stock bajo" })).toHaveAttribute("href", "/panel/stock-bajo");
  });
});
