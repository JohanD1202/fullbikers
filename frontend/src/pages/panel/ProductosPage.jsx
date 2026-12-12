// RF-22 a RF-24 y RF-28: listado administrativo de productos (activos e
// inactivos) con búsqueda, filtros, activación/desactivación (API.md §11.2).
import { useState } from "react";
import { Link } from "react-router";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Package, Plus, ServerCrash } from "lucide-react";

import { adminCatalogoApi } from "../../api/endpoints";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Confirmacion from "../../components/ui/Confirmacion";
import EstadoVacio from "../../components/ui/EstadoVacio";
import ImagenProducto from "../../components/ui/ImagenProducto";
import Insignia from "../../components/ui/Insignia";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Seleccion from "../../components/ui/Seleccion";
import { useAvisos } from "../../components/ui/Avisos";
import Paginacion from "../../features/catalogo/Paginacion";
import { refrescarCatalogo, useCategoriasAdmin } from "../../features/admin/catalogo";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import useFiltrosUrl, { enteroPositivo, useBusquedaDiferida } from "../../features/panel/useFiltrosUrl";
import { formatoCOP, plural } from "../../utils/format";
import s from "../../features/panel/Panel.module.css";

const POR_PAGINA = 15;

export default function ProductosPage() {
  const { leer, actualizar, pagina, limpiar, hayFiltros } = useFiltrosUrl();
  const busqueda = leer("busqueda").slice(0, 100);
  const categoria = enteroPositivo(leer("categoria"));
  const activo = ["true", "false"].includes(leer("activo")) ? leer("activo") : "";
  const [texto, setTexto] = useBusquedaDiferida(busqueda, (v) => actualizar({ busqueda: v }));
  const [cambiando, setCambiando] = useState(null);
  const { data: categorias } = useCategoriasAdmin();
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["admin-productos", { busqueda, categoria, activo, pagina }],
    queryFn: ({ signal }) => adminCatalogoApi.productos({ busqueda, categoria, activo, pagina, por_pagina: POR_PAGINA }, signal),
    placeholderData: keepPreviousData,
  });

  const estado = useMutation({
    mutationFn: ({ id_producto, activo: nuevo }) => adminCatalogoApi.actualizarProducto(id_producto, { activo: nuevo }),
    onSuccess: ({ producto }) => {
      refrescarCatalogo(clienteQuery, producto.id_producto);
      setCambiando(null);
      avisar(`«${producto.nombre}» ${producto.activo ? "activado" : "desactivado"}.`);
    },
    onError: (e) => {
      setCambiando(null);
      avisar(e.message, { tipo: "error" });
    },
  });

  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo="Productos" acciones={<Boton icono={Plus} to="/panel/productos/nuevo">Nuevo producto</Boton>}>
        Crea, edita, cambia precios e imagen, y activa o desactiva productos. Desactivar los oculta del catálogo sin borrar su historial.
      </EncabezadoPanel>

      <div className={s.filtros} role="search" aria-label="Filtrar productos">
        <Campo
          className={s.filtroAncho}
          etiqueta="Buscar por nombre o referencia"
          type="search"
          maxLength={100}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
        />
        <Seleccion
          etiqueta="Categoría"
          value={categoria ?? ""}
          onChange={(e) => actualizar({ categoria: e.target.value })}
          opciones={[
            { valor: "", texto: "Todas" },
            ...(categorias ?? []).map((c) => ({ valor: c.id_categoria, texto: c.activo ? c.nombre : `${c.nombre} (inactiva)` })),
          ]}
        />
        <Seleccion
          etiqueta="Estado"
          value={activo}
          onChange={(e) => actualizar({ activo: e.target.value })}
          opciones={[
            { valor: "", texto: "Todos" },
            { valor: "true", texto: "Activos" },
            { valor: "false", texto: "Inactivos" },
          ]}
        />
        {hayFiltros && (
          <Boton className={s.filtroBoton} variante="fantasma" tamano="sm" onClick={limpiar}>
            Quitar filtros
          </Boton>
        )}
      </div>

      {isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar los productos" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
          {error.message}
        </EstadoVacio>
      ) : isPending ? (
        <PantallaCarga mensaje="Cargando productos…" />
      ) : data.productos.length === 0 ? (
        <EstadoVacio
          icono={Package}
          titulo={hayFiltros ? "Ningún producto coincide con los filtros" : "Aún no hay productos"}
          accion={hayFiltros ? <Boton variante="secundario" onClick={limpiar}>Quitar filtros</Boton> : <Boton to="/panel/productos/nuevo">Crear el primero</Boton>}
        />
      ) : (
        <>
          <p className={s.resumen} aria-live="polite">
            {plural(data.total_resultados, "producto")}
          </p>
          <div className={s.tablaMarco} style={{ opacity: isPlaceholderData ? 0.6 : 1 }}>
            <table className={`${s.tabla} ${s.tablaResponsiva}`}>
              <caption className="visually-hidden">Productos</caption>
              <thead>
                <tr>
                  <th scope="col"><span className="visually-hidden">Imagen</span></th>
                  <th scope="col">Producto</th>
                  <th scope="col">Categoría</th>
                  <th scope="col" className={s.num}>Precio</th>
                  <th scope="col" className={s.num}>Stock</th>
                  <th scope="col">Variantes</th>
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="visually-hidden">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {data.productos.map((p) => (
                  <tr key={p.id_producto} className={p.activo ? "" : s.filaInactiva}>
                    <td data-etiqueta="">
                      <span style={{ display: "block", width: 48, height: 48, borderRadius: 12, overflow: "hidden" }}>
                        <ImagenProducto src={p.imagen} nombre={p.nombre} referencia={p.referencia} categoria={p.categoria} tamano="sm" />
                      </span>
                    </td>
                    <td data-etiqueta="Producto">
                      <span className={s.celdaPrincipal}>
                        <Link className={s.enlace} to={`/panel/productos/${p.id_producto}`}>{p.nombre}</Link>
                        <span>{p.referencia}{p.marca ? ` · ${p.marca}` : ""}</span>
                      </span>
                    </td>
                    <td data-etiqueta="Categoría">
                      {p.categoria} {!p.categoria_activa && <Insignia>Inactiva</Insignia>}
                    </td>
                    <td data-etiqueta="Precio" className={s.num}>{formatoCOP(p.precio)}</td>
                    <td data-etiqueta="Stock" className={s.num}>{p.stock_total}</td>
                    <td data-etiqueta="Variantes">
                      <span className={s.celdaPrincipal}>
                        <span style={{ color: "inherit", fontSize: "inherit" }}>
                          {p.cantidad_variantes_activas} de {p.cantidad_variantes} activas
                        </span>
                        {p.variantes_bajo_stock > 0 && <span>{plural(p.variantes_bajo_stock, "con stock bajo", "con stock bajo")}</span>}
                      </span>
                    </td>
                    <td data-etiqueta="Estado">
                      <span style={{ display: "inline-flex", flexWrap: "wrap", gap: 4 }}>
                        {p.activo ? <Insignia tono="exito">Activo</Insignia> : <Insignia>Inactivo</Insignia>}
                        {p.activo && !p.visible_en_catalogo && <Insignia tono="aviso">No visible</Insignia>}
                      </span>
                    </td>
                    <td data-etiqueta="">
                      <div className={s.accionesFila}>
                        <Boton tamano="sm" variante="fantasma" to={`/panel/productos/${p.id_producto}`} aria-label={`Editar ${p.nombre}`}>
                          Editar
                        </Boton>
                        <Boton tamano="sm" variante="secundario" onClick={() => setCambiando(p)} aria-label={`${p.activo ? "Desactivar" : "Activar"} ${p.nombre}`}>
                          {p.activo ? "Desactivar" : "Activar"}
                        </Boton>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Paginacion pagina={pagina} totalPaginas={data.total_paginas} alCambiar={(n) => actualizar({ pagina: n > 1 ? n : null })} />
        </>
      )}

      <ConfirmarEstadoProducto producto={cambiando} cargando={estado.isPending} alCerrar={() => setCambiando(null)} alConfirmar={() => estado.mutate({ id_producto: cambiando.id_producto, activo: !cambiando.activo })} />
    </div>
  );
}

export function ConfirmarEstadoProducto({ producto, cargando, alCerrar, alConfirmar }) {
  return (
    <Confirmacion
      abierto={producto !== null}
      titulo={producto?.activo ? `¿Desactivar «${producto?.nombre}»?` : `¿Activar «${producto?.nombre}»?`}
      textoConfirmar={producto?.activo ? "Desactivar" : "Activar"}
      variante={producto?.activo ? "peligro" : "primario"}
      cargando={cargando}
      alCerrar={alCerrar}
      alConfirmar={alConfirmar}
    >
      {producto?.activo ? (
        <p>
          Dejará de aparecer en el catálogo y no se podrá agregar al carrito. En los carritos abiertos aparecerá como no disponible. Sus pedidos y
          movimientos se conservan.
        </p>
      ) : (
        <p>Volverá a mostrarse en el catálogo si su categoría está activa.</p>
      )}
    </Confirmacion>
  );
}
