// RF-31: kárdex de inventario (API.md §12). Filtros: producto/referencia/SKU,
// tipo, pedido y fechas; ?id_variante= llega desde «Kárdex» en Existencias.
// Stock anterior, cantidad y stock resultante los registra el backend.
import { useState } from "react";
import { Link } from "react-router";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History, ServerCrash } from "lucide-react";

import { inventarioApi } from "../../api/endpoints";
import { refrescarNegocio } from "../../api/refresco";
import { useAuth } from "../../auth/AuthContext";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Confirmacion from "../../components/ui/Confirmacion";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Insignia from "../../components/ui/Insignia";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Seleccion from "../../components/ui/Seleccion";
import { useAvisos } from "../../components/ui/Avisos";
import Paginacion from "../../features/catalogo/Paginacion";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import RangoFechas from "../../features/panel/RangoFechas";
import useFiltrosUrl, { enteroPositivo, useBusquedaDiferida } from "../../features/panel/useFiltrosUrl";
import { TIPOS_MOVIMIENTO } from "../../utils/estados";
import { describirVariante, formatoFechaHora, plural } from "../../utils/format";
import { esAdministrador } from "../../utils/roles";
import s from "../../features/panel/Panel.module.css";

const POR_PAGINA = 20;
const TONO = { entrada: "exito", salida: "peligro", ajuste: "info" };

export default function MovimientosPage() {
  const { usuario } = useAuth();
  const admin = esAdministrador(usuario);
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();
  const [porArchivar, setPorArchivar] = useState(null);
  const { leer, actualizar, pagina, limpiar, hayFiltros } = useFiltrosUrl();
  const busqueda = leer("busqueda").slice(0, 100);
  const [texto, setTexto] = useBusquedaDiferida(busqueda, (v) => actualizar({ busqueda: v }));
  const id_variante = enteroPositivo(leer("id_variante"));
  const id_pedido = enteroPositivo(leer("id_pedido"));
  const tipo = TIPOS_MOVIMIENTO[leer("tipo")] ? leer("tipo") : "";
  const desde = leer("desde");
  const hasta = leer("hasta");
  const rangoInvalido = desde && hasta && desde > hasta;

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["inventario", "movimientos", { busqueda, id_variante, id_pedido, tipo, desde, hasta, pagina }],
    queryFn: ({ signal }) => inventarioApi.movimientos({ busqueda, id_variante, id_pedido, tipo, desde, hasta, pagina, por_pagina: POR_PAGINA }, signal),
    placeholderData: keepPreviousData,
    enabled: !rangoInvalido,
  });

  // Variante elegida desde Existencias: se identifica por nombre y SKU, no por su id.
  const { data: elegida } = useQuery({
    queryKey: ["inventario", "variante", id_variante],
    queryFn: async () => (await inventarioApi.variante(id_variante)).variante,
    enabled: id_variante !== null,
  });

  const archivo = useMutation({
    mutationFn: (m) => inventarioApi.cambiarArchivoMovimiento(m.id_movimiento, !m.activo),
    onSuccess: ({ movimiento }) => {
      refrescarNegocio(clienteQuery);
      setPorArchivar(null);
      avisar(`Movimiento #${movimiento.id_movimiento} ${movimiento.activo ? "restaurado" : "archivado"}. El stock no cambió.`);
    },
    onError: (e) => {
      setPorArchivar(null);
      avisar(e.message, { tipo: "error" });
    },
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
        <Campo
          className={s.filtroAncho}
          etiqueta="Producto, referencia o SKU"
          type="search"
          maxLength={100}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
        />
        <Seleccion
          etiqueta="Tipo"
          value={tipo}
          onChange={(e) => actualizar({ tipo: e.target.value })}
          opciones={[{ valor: "", texto: "Todos" }, ...Object.entries(TIPOS_MOVIMIENTO).map(([valor, texto]) => ({ valor, texto }))]}
        />
        <Campo etiqueta="N.º de pedido" inputMode="numeric" value={id_pedido ?? ""} onChange={numero("id_pedido")} />
        <RangoFechas desde={desde} hasta={hasta} alCambiar={(r) => actualizar(r)} />
        {hayFiltros && (
          <Boton className={s.filtroBoton} variante="fantasma" tamano="sm" onClick={limpiar}>
            Quitar filtros
          </Boton>
        )}
      </div>

      {id_variante !== null && (
        <div className={`${s.alerta} ${s.alertaInfo}`} style={{ alignItems: "center" }} role="status">
          <span>
            Kárdex de <strong>{elegida ? `${elegida.nombre} · ${describirVariante(elegida)} · ${elegida.sku}` : `la variante #${id_variante}`}</strong>
          </span>
          <Boton variante="fantasma" tamano="sm" onClick={() => actualizar({ id_variante: null })}>
            Ver todas las variantes
          </Boton>
        </div>
      )}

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
                  {admin && <th scope="col"><span className="visually-hidden">Acciones</span></th>}
                </tr>
              </thead>
              <tbody>
                {data.movimientos.map((m) => (
                  <tr key={m.id_movimiento} className={m.activo === false ? s.filaInactiva : ""}>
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
                      {m.activo === false && <Insignia>Archivado</Insignia>}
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
                    {admin && (
                      <td data-etiqueta="">
                        <div className={s.accionesFila}>
                          <Boton tamano="sm" variante="fantasma" onClick={() => setPorArchivar(m)} aria-label={`${m.activo === false ? "Restaurar" : "Archivar"} el movimiento ${m.id_movimiento}`}>
                            {m.activo === false ? "Restaurar" : "Archivar"}
                          </Boton>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Paginacion pagina={pagina} totalPaginas={data.total_paginas} alCambiar={(n) => actualizar({ pagina: n > 1 ? n : null })} />
        </>
      )}

      <Confirmacion
        abierto={porArchivar !== null}
        titulo={porArchivar ? `¿${porArchivar.activo === false ? "Restaurar" : "Archivar"} el movimiento #${porArchivar.id_movimiento}?` : ""}
        textoConfirmar={porArchivar?.activo === false ? "Restaurar" : "Archivar"}
        cargando={archivo.isPending}
        alConfirmar={() => archivo.mutate(porArchivar)}
        alCerrar={() => setPorArchivar(null)}
      >
        <p>
          Es una marca administrativa: <strong>no cambia el stock</strong> y el movimiento sigue visible en el kárdex. Para corregir una cantidad,
          registra un ajuste.
        </p>
      </Confirmacion>
    </div>
  );
}
