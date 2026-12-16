// Registros: consulta por código (PK) y listado general de las 10 entidades del
// sistema (requisito 11 del enunciado), activas e inactivas. Solo consulta: cada
// entidad se edita en su propia sección. Desde aquí se archivan los carritos
// cerrados, que no tienen otra pantalla administrativa (API.md §15.3).
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SearchX, ServerCrash, TableProperties } from "lucide-react";

import {
  adminCatalogoApi, adminDireccionesApi, adminRegistrosApi, adminUsuariosApi, gestionPedidosApi, inventarioApi,
} from "../../api/endpoints";
import { refrescarNegocio } from "../../api/refresco";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Insignia from "../../components/ui/Insignia";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Seleccion from "../../components/ui/Seleccion";
import { useAvisos } from "../../components/ui/Avisos";
import Paginacion from "../../features/catalogo/Paginacion";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import useFiltrosUrl, { enteroPositivo } from "../../features/panel/useFiltrosUrl";
import { nombreEstado, TIPOS_MOVIMIENTO } from "../../utils/estados";
import { describirVariante, formatoCOP, formatoFechaHora, plural } from "../../utils/format";
import { NOMBRE_ROL } from "../../utils/roles";
import s from "../../features/panel/Panel.module.css";

const POR_PAGINA = 15;
const persona = (u) => (u ? `${u.nombre} ${u.apellido ?? ""}`.trim() : "—");
const ESTADO_CARRITO = { abierto: "Abierto", convertido: "Convertido en pedido", abandonado: "Abandonado" };

/**
 * clave: nombre de la lista en la respuesta; pk: columna identificadora;
 * campos: [etiqueta, valor(registro)] para la tabla y la ficha;
 * extra: campos que solo aparecen en la ficha; gestion: dónde se edita.
 */
export const ENTIDADES = {
  usuario: {
    texto: "Usuarios", clave: "usuarios", pk: "id_usuario", listar: adminUsuariosApi.listar, obtener: adminUsuariosApi.obtener,
    campos: [["Nombre", persona], ["Correo", (r) => r.correo], ["Rol", (r) => NOMBRE_ROL[r.rol]]],
    extra: [["Teléfono", (r) => r.telefono], ["Registro", (r) => formatoFechaHora(r.fecha_registro)]],
    gestion: (r) => `/panel/usuarios?busqueda=${encodeURIComponent(r.correo)}`,
  },
  direccion: {
    texto: "Direcciones", clave: "direcciones", pk: "id_direccion", listar: adminDireccionesApi.listar, obtener: adminDireccionesApi.obtener,
    campos: [["Dirección", (r) => r.direccion], ["Municipio", (r) => `${r.municipio}, ${r.departamento}`], ["Usuario", (r) => persona(r.usuario)]],
    extra: [["Complemento", (r) => r.complemento], ["Código postal", (r) => r.codigo_postal], ["Principal", (r) => (r.principal ? "Sí" : "No")]],
    gestion: (r) => `/panel/direcciones?id_usuario=${r.id_usuario}`,
  },
  categoria: {
    // Esta lista no está paginada en la API.
    texto: "Categorías", clave: "categorias", pk: "id_categoria", listar: () => adminCatalogoApi.categorias({ incluir_inactivas: true }), obtener: adminCatalogoApi.categoria,
    campos: [["Nombre", (r) => r.nombre], ["Productos", (r) => r.cantidad_productos]],
    extra: [["Descripción", (r) => r.descripcion], ["Creación", (r) => formatoFechaHora(r.fecha_creacion)]],
    gestion: () => "/panel/categorias",
  },
  producto: {
    texto: "Productos", clave: "productos", pk: "id_producto", listar: adminCatalogoApi.productos, obtener: adminCatalogoApi.producto,
    campos: [["Nombre", (r) => r.nombre], ["Referencia", (r) => r.referencia], ["Categoría", (r) => r.categoria], ["Precio", (r) => formatoCOP(r.precio)]],
    extra: [["Marca", (r) => r.marca], ["Descripción", (r) => r.descripcion], ["Stock total", (r) => r.stock_total]],
    gestion: (r) => `/panel/productos/${r.id_producto}`,
  },
  variante_producto: {
    texto: "Variantes de producto", clave: "variantes", pk: "id_variante", activo: (r) => r.variante_activa,
    listar: (p, senal) => inventarioApi.existencias({ ...p, incluir_inactivas: true }, senal), obtener: inventarioApi.variante,
    campos: [["Producto", (r) => r.nombre], ["Variante", describirVariante], ["SKU", (r) => r.sku], ["Stock", (r) => r.stock]],
    extra: [["Stock mínimo", (r) => r.stock_minimo], ["Referencia", (r) => r.referencia], ["Categoría", (r) => r.categoria]],
    gestion: (r) => `/panel/productos/${r.id_producto}`,
  },
  carrito: {
    texto: "Carritos", clave: "carritos", pk: "id_carrito", listar: adminRegistrosApi.carritos, obtener: adminRegistrosApi.carrito,
    campos: [["Usuario", (r) => persona(r.usuario)], ["Situación", (r) => ESTADO_CARRITO[r.estado]], ["Unidades", (r) => r.cantidad_unidades]],
    extra: [["Correo", (r) => r.usuario.correo], ["Creación", (r) => formatoFechaHora(r.fecha_creacion)], ["Artículos", (r) => (r.detalles ?? []).map((d) => `#${d.id_detalle_carrito} ${d.sku} × ${d.cantidad}${d.activo ? "" : " (retirado)"}`).join(" · ")]],
  },
  detalle_carrito: {
    texto: "Detalles de carrito", clave: "detalles", pk: "id_detalle_carrito", listar: adminRegistrosApi.detallesCarrito, obtener: adminRegistrosApi.detalleCarrito,
    campos: [["Carrito", (r) => `#${r.id_carrito}`], ["Producto", (r) => r.nombre], ["SKU", (r) => r.sku], ["Cantidad", (r) => r.cantidad]],
    extra: [["Variante", describirVariante], ["Situación del carrito", (r) => ESTADO_CARRITO[r.estado_carrito]]],
  },
  pedido: {
    texto: "Pedidos", clave: "pedidos", pk: "id_pedido",
    listar: (p, senal) => gestionPedidosApi.listar({ ...p, archivo: "todos" }, senal), obtener: gestionPedidosApi.obtener,
    campos: [["Cliente", (r) => persona(r.cliente)], ["Fecha", (r) => formatoFechaHora(r.fecha)], ["Situación", (r) => nombreEstado(r.estado)], ["Total", (r) => formatoCOP(r.total)]],
    extra: [["Última actualización", (r) => formatoFechaHora(r.fecha_actualizacion)], ["Responsable", (r) => r.actualizado_por?.nombre], ["Observaciones", (r) => r.observaciones]],
    gestion: (r) => `/panel/pedidos/${r.id_pedido}`,
  },
  detalle_pedido: {
    texto: "Detalles de pedido", clave: "detalles", pk: "id_detalle", listar: adminRegistrosApi.detallesPedido, obtener: adminRegistrosApi.detallePedido,
    campos: [["Pedido", (r) => `#${r.id_pedido}`], ["Producto", (r) => r.nombre], ["Cantidad", (r) => r.cantidad], ["Subtotal", (r) => formatoCOP(r.subtotal)]],
    extra: [["SKU", (r) => r.sku], ["Precio unitario", (r) => formatoCOP(r.precio_unitario)]],
    gestion: (r) => `/panel/pedidos/${r.id_pedido}`,
  },
  movimiento_inventario: {
    texto: "Movimientos de inventario", clave: "movimientos", pk: "id_movimiento", listar: inventarioApi.movimientos, obtener: inventarioApi.movimiento,
    campos: [["Fecha", (r) => formatoFechaHora(r.fecha)], ["SKU", (r) => r.sku], ["Tipo", (r) => TIPOS_MOVIMIENTO[r.tipo]], ["Cantidad", (r) => r.cantidad]],
    extra: [["Producto", (r) => r.producto], ["Stock", (r) => `${r.stock_anterior} → ${r.stock_nuevo}`], ["Motivo", (r) => r.motivo], ["Responsable", (r) => r.usuario?.nombre]],
    gestion: (r) => `/panel/movimientos?id_variante=${r.id_variante}`,
  },
};

const valor = (v) => (v === null || v === undefined || v === "" ? "—" : v);
const estaActivo = (entidad, r) => (entidad.activo ? entidad.activo(r) : r.activo);
const Estado = ({ activo }) => (activo ? <Insignia tono="exito">Activo</Insignia> : <Insignia>Inactivo</Insignia>);

export default function RegistrosPage() {
  const { leer, actualizar, pagina } = useFiltrosUrl();
  const nombre = Object.hasOwn(ENTIDADES, leer("entidad")) ? leer("entidad") : "usuario";
  const entidad = ENTIDADES[nombre];
  const id = enteroPositivo(leer("id"));
  const [codigo, setCodigo] = useState(id ? String(id) : "");
  useEffect(() => setCodigo(id ? String(id) : ""), [id, nombre]);

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["registros", nombre, "lista", pagina],
    queryFn: ({ signal }) => entidad.listar({ pagina, por_pagina: POR_PAGINA }, signal),
    // Se conserva la página anterior solo dentro de la misma entidad.
    placeholderData: (previo, consulta) => (consulta?.queryKey[1] === nombre ? keepPreviousData(previo) : undefined),
  });

  const buscar = (e) => {
    e.preventDefault();
    actualizar({ id: enteroPositivo(codigo), pagina: pagina > 1 ? pagina : null });
  };
  const lista = data?.[entidad.clave] ?? [];

  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo="Registros">
        Consulta cualquier registro por su código o recorre el listado completo, incluidos los inactivos y archivados.
      </EncabezadoPanel>

      <form className={s.filtros} role="search" aria-label="Consultar registros" onSubmit={buscar}>
        <Seleccion
          etiqueta="Entidad"
          value={nombre}
          onChange={(e) => actualizar({ entidad: e.target.value, id: null })}
          opciones={Object.entries(ENTIDADES).map(([v, { texto }]) => ({ valor: v, texto }))}
        />
        <Campo etiqueta="Código" inputMode="numeric" maxLength={9} value={codigo} onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ""))} />
        <Boton className={s.filtroBoton} type="submit" disabled={!enteroPositivo(codigo)}>
          Consultar
        </Boton>
      </form>

      {id !== null && <Ficha key={`${nombre}-${id}`} nombre={nombre} entidad={entidad} id={id} alCerrar={() => actualizar({ id: null, pagina: pagina > 1 ? pagina : null })} />}

      {isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar el listado" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
          {error.message}
        </EstadoVacio>
      ) : isPending ? (
        <PantallaCarga mensaje="Cargando registros…" />
      ) : lista.length === 0 ? (
        <EstadoVacio icono={TableProperties} titulo="No hay registros" />
      ) : (
        <>
          <p className={s.resumen} aria-live="polite">
            {entidad.texto}: {plural(data.total_resultados ?? lista.length, "registro")}
          </p>
          <div className={s.tablaMarco} style={{ opacity: isPlaceholderData ? 0.6 : 1 }}>
            <table className={`${s.tabla} ${s.tablaResponsiva}`}>
              <caption className="visually-hidden">{entidad.texto}</caption>
              <thead>
                <tr>
                  <th scope="col">Código</th>
                  {entidad.campos.map(([etiqueta]) => (
                    <th key={etiqueta} scope="col">{etiqueta}</th>
                  ))}
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="visually-hidden">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {lista.map((r) => (
                  <tr key={r[entidad.pk]} className={estaActivo(entidad, r) ? "" : s.filaInactiva}>
                    <td data-etiqueta="Código"><strong>#{r[entidad.pk]}</strong></td>
                    {entidad.campos.map(([etiqueta, leerCampo]) => (
                      <td key={etiqueta} data-etiqueta={etiqueta}>{valor(leerCampo(r))}</td>
                    ))}
                    <td data-etiqueta="Estado"><Estado activo={estaActivo(entidad, r)} /></td>
                    <td data-etiqueta="">
                      <div className={s.accionesFila}>
                        <Boton
                          tamano="sm"
                          variante="secundario"
                          onClick={() => actualizar({ id: r[entidad.pk], pagina: pagina > 1 ? pagina : null })}
                          aria-label={`Ver el registro ${r[entidad.pk]}`}
                        >
                          Ver
                        </Boton>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Paginacion pagina={pagina} totalPaginas={data.total_paginas ?? 1} alCambiar={(n) => actualizar({ pagina: n > 1 ? n : null })} />
        </>
      )}
    </div>
  );
}

/** Registro consultado por su código. */
function Ficha({ nombre, entidad, id, alCerrar }) {
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();
  const { data: registro, isPending, isError, error } = useQuery({
    queryKey: ["registros", nombre, "id", id],
    // Cada endpoint devuelve el registro dentro de una única clave ({pedido: {...}}).
    queryFn: async () => Object.values(await entidad.obtener(id))[0],
    retry: (n, e) => e?.status !== 404 && n < 2,
  });
  const archivo = useMutation({
    mutationFn: (activo) => adminRegistrosApi.cambiarArchivoCarrito(id, activo),
    onSuccess: ({ carrito }) => {
      refrescarNegocio(clienteQuery);
      avisar(`Carrito #${carrito.id_carrito} ${carrito.activo ? "restaurado" : "archivado"}.`);
    },
    onError: (e) => avisar(e.message, { tipo: "error" }),
  });

  if (isPending) return <PantallaCarga mensaje="Consultando el registro…" />;
  if (isError) {
    return (
      <EstadoVacio icono={SearchX} tono="error" titulo={error.status === 404 ? `No existe el registro #${id}` : "No pudimos consultar el registro"} accion={<Boton variante="secundario" onClick={alCerrar}>Cerrar</Boton>}>
        {error.message}
      </EstadoVacio>
    );
  }

  const activo = estaActivo(entidad, registro);
  return (
    <section className={s.superficie} aria-labelledby="ficha-registro">
      <h2 id="ficha-registro">
        {entidad.texto}: registro #{id}
      </h2>
      <dl className={s.datos}>
        {[...entidad.campos, ...entidad.extra].map(([etiqueta, leerCampo]) => (
          <div key={etiqueta}>
            <dt>{etiqueta}</dt>
            <dd>{valor(leerCampo(registro))}</dd>
          </div>
        ))}
        <div>
          <dt>Estado</dt>
          <dd><Estado activo={activo} /></dd>
        </div>
      </dl>
      <div className={s.botones}>
        <Boton variante="fantasma" onClick={alCerrar}>
          Cerrar
        </Boton>
        {nombre === "carrito" && registro.estado !== "abierto" && (
          <Boton variante="secundario" cargando={archivo.isPending} onClick={() => archivo.mutate(!activo)}>
            {activo ? "Archivar carrito" : "Restaurar carrito"}
          </Boton>
        )}
        {entidad.gestion && (
          <Link className={s.enlace} to={entidad.gestion(registro)}>
            Abrir en su sección
          </Link>
        )}
      </div>
    </section>
  );
}
