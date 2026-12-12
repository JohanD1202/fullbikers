// RF-31: kárdex de inventario (API.md §12). Filtros: variante, tipo, pedido y
// fechas. Stock anterior, cantidad y stock resultante los registra el backend.
import { Link } from "react-router";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { History, ServerCrash } from "lucide-react";

import { inventarioApi } from "../../api/endpoints";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Insignia from "../../components/ui/Insignia";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Seleccion from "../../components/ui/Seleccion";
import Paginacion from "../../features/catalogo/Paginacion";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import RangoFechas from "../../features/panel/RangoFechas";
import useFiltrosUrl, { enteroPositivo } from "../../features/panel/useFiltrosUrl";
import { TIPOS_MOVIMIENTO } from "../../utils/estados";
import { describirVariante, formatoFechaHora, plural } from "../../utils/format";
import s from "../../features/panel/Panel.module.css";

const POR_PAGINA = 20;
const TONO = { entrada: "exito", salida: "peligro", ajuste: "info" };

export default function MovimientosPage() {
  const { leer, actualizar, pagina, limpiar, hayFiltros } = useFiltrosUrl();
  const id_variante = enteroPositivo(leer("id_variante"));
  const id_pedido = enteroPositivo(leer("id_pedido"));
  const tipo = TIPOS_MOVIMIENTO[leer("tipo")] ? leer("tipo") : "";
  const desde = leer("desde");
  const hasta = leer("hasta");
  const rangoInvalido = desde && hasta && desde > hasta;

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["inventario", "movimientos", { id_variante, id_pedido, tipo, desde, hasta, pagina }],
    queryFn: ({ signal }) => inventarioApi.movimientos({ id_variante, id_pedido, tipo, desde, hasta, pagina, por_pagina: POR_PAGINA }, signal),
    placeholderData: keepPreviousData,
    enabled: !rangoInvalido,
  });

  const numero = (clave) => (e) => {
    const v = e.target.value.replace(/\D/g, "");
    actualizar({ [clave]: v && Number(v) > 0 ? v : null });
  };

  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo="Movimientos de inventario" acciones={<Boton variante="secundario" to="/panel/inventario">Registrar un movimiento</Boton>}>
        Kárdex: cada entrada, salida y ajuste con el stock anterior y el resultante, el motivo, el responsable y la fecha. Es inmutable.
      </EncabezadoPanel>

      <div className={s.filtros} role="search" aria-label="Filtrar movimientos">
        <Seleccion
          etiqueta="Tipo"
          value={tipo}
          onChange={(e) => actualizar({ tipo: e.target.value })}
          opciones={[{ valor: "", texto: "Todos" }, ...Object.entries(TIPOS_MOVIMIENTO).map(([valor, texto]) => ({ valor, texto }))]}
        />
        <Campo etiqueta="Id de variante" inputMode="numeric" value={id_variante ?? ""} onChange={numero("id_variante")} />
        <Campo etiqueta="N.º de pedido" inputMode="numeric" value={id_pedido ?? ""} onChange={numero("id_pedido")} />
        <RangoFechas desde={desde} hasta={hasta} alCambiar={(r) => actualizar(r)} />
        {hayFiltros && (
          <Boton className={s.filtroBoton} variante="fantasma" tamano="sm" onClick={limpiar}>
            Quitar filtros
          </Boton>
        )}
      </div>

      {isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar los movimientos" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
          {error.message}
        </EstadoVacio>
      ) : rangoInvalido ? null : isPending ? (
        <PantallaCarga mensaje="Cargando movimientos…" />
      ) : data.movimientos.length === 0 ? (
        <EstadoVacio icono={History} titulo={hayFiltros ? "Ningún movimiento coincide con los filtros" : "Aún no hay movimientos"} />
      ) : (
        <>
          <p className={s.resumen} aria-live="polite">
            {plural(data.total_resultados, "movimiento")}
          </p>
          <div className={s.tablaMarco} style={{ opacity: isPlaceholderData ? 0.6 : 1 }}>
            <table className={`${s.tabla} ${s.tablaResponsiva}`}>
              <caption className="visually-hidden">Movimientos de inventario</caption>
              <thead>
                <tr>
                  <th scope="col">Fecha</th>
                  <th scope="col">Producto / variante</th>
                  <th scope="col">Tipo</th>
                  <th scope="col" className={s.num}>Stock anterior</th>
                  <th scope="col" className={s.num}>Cantidad</th>
                  <th scope="col" className={s.num}>Stock resultante</th>
                  <th scope="col">Motivo</th>
                  <th scope="col">Responsable</th>
                </tr>
              </thead>
              <tbody>
                {data.movimientos.map((m) => (
                  <tr key={m.id_movimiento}>
                    <td data-etiqueta="Fecha">{formatoFechaHora(m.fecha)}</td>
                    <td data-etiqueta="Producto">
                      <span className={s.celdaPrincipal}>
                        <strong>{m.producto}</strong>
                        <span>
                          {describirVariante(m)} · {m.sku}
                        </span>
                      </span>
                    </td>
                    <td data-etiqueta="Tipo">
                      <Insignia tono={TONO[m.tipo]}>{TIPOS_MOVIMIENTO[m.tipo] ?? m.tipo}</Insignia>
                    </td>
                    <td data-etiqueta="Stock anterior" className={s.num}>{m.stock_anterior}</td>
                    <td data-etiqueta="Cantidad" className={s.num}>
                      {m.tipo === "salida" ? `−${m.cantidad}` : m.tipo === "ajuste" && m.cantidad > 0 ? `+${m.cantidad}` : m.tipo === "entrada" ? `+${m.cantidad}` : m.cantidad}
                    </td>
                    <td data-etiqueta="Stock resultante" className={s.num}><strong>{m.stock_nuevo}</strong></td>
                    <td data-etiqueta="Motivo">
                      <span className={s.celdaPrincipal}>
                        <span style={{ color: "inherit", fontSize: "inherit" }}>{m.motivo}</span>
                        {m.id_pedido && (
                          <Link className={s.enlace} to={`/panel/pedidos/${m.id_pedido}`}>
                            Pedido #{m.id_pedido}
                          </Link>
                        )}
                      </span>
                    </td>
                    <td data-etiqueta="Responsable">
                      <span className={s.celdaPrincipal}>
                        <span style={{ color: "inherit", fontSize: "inherit" }}>{m.usuario?.nombre}</span>
                        <span>{m.usuario?.rol}</span>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Paginacion pagina={pagina} totalPaginas={data.total_paginas} alCambiar={(n) => actualizar({ pagina: n > 1 ? n : null })} />
        </>
      )}
    </div>
  );
}
