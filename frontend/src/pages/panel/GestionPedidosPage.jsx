// RF-32: bandeja de pedidos recibidos (empleado y administrador), API.md §13.
// Filtros: estado, rango de fechas y búsqueda (número exacto, nombre o correo).
import { Link } from "react-router";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ClipboardList, ServerCrash } from "lucide-react";

import { gestionPedidosApi } from "../../api/endpoints";
import { useAuth } from "../../auth/AuthContext";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Insignia from "../../components/ui/Insignia";
import Seleccion from "../../components/ui/Seleccion";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Paginacion from "../../features/catalogo/Paginacion";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import RangoFechas from "../../features/panel/RangoFechas";
import useFiltrosUrl, { useBusquedaDiferida } from "../../features/panel/useFiltrosUrl";
import InsigniaEstado from "../../features/pedidos/InsigniaEstado";
import { ESTADOS_PEDIDO, nombreEstado } from "../../utils/estados";
import { formatoCOP, formatoFechaHora, plural } from "../../utils/format";
import { esAdministrador } from "../../utils/roles";
import s from "../../features/panel/Panel.module.css";

const POR_PAGINA = 15;
const ARCHIVO = { archivados: "Archivados", todos: "Vigentes y archivados" };

export default function GestionPedidosPage() {
  const { usuario } = useAuth();
  const admin = esAdministrador(usuario);
  const { leer, actualizar, pagina, limpiar, hayFiltros } = useFiltrosUrl();
  const estado = ESTADOS_PEDIDO.includes(leer("estado")) ? leer("estado") : "";
  const archivo = admin && ARCHIVO[leer("archivo")] ? leer("archivo") : "";
  const desde = leer("desde");
  const hasta = leer("hasta");
  const busqueda = leer("busqueda").slice(0, 100);
  const [texto, setTexto] = useBusquedaDiferida(busqueda, (v) => actualizar({ busqueda: v }));
  const rangoInvalido = desde && hasta && desde > hasta;

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["gestion-pedidos", { estado, desde, hasta, busqueda, archivo, pagina }],
    queryFn: ({ signal }) => gestionPedidosApi.listar({ estado, desde, hasta, busqueda, archivo, pagina, por_pagina: POR_PAGINA }, signal),
    placeholderData: keepPreviousData,
    enabled: !rangoInvalido,
  });

  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo="Pedidos recibidos">
        Verifica, confirma y actualiza el estado de los pedidos. Los más recientes aparecen primero.
      </EncabezadoPanel>

      <div className={s.filtros} role="search" aria-label="Filtrar pedidos">
        <Campo
          className={s.filtroAncho}
          etiqueta="Buscar por número, cliente o correo"
          type="search"
          maxLength={100}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
        />
        <Seleccion
          etiqueta="Estado"
          value={estado}
          onChange={(e) => actualizar({ estado: e.target.value })}
          opciones={[{ valor: "", texto: "Todos" }, ...ESTADOS_PEDIDO.map((e) => ({ valor: e, texto: nombreEstado(e) }))]}
        />
        {admin && (
          <Seleccion
            etiqueta="Archivo"
            value={archivo}
            onChange={(e) => actualizar({ archivo: e.target.value })}
            opciones={[{ valor: "", texto: "Vigentes" }, ...Object.entries(ARCHIVO).map(([valor, t]) => ({ valor, texto: t }))]}
          />
        )}
        <RangoFechas desde={desde} hasta={hasta} alCambiar={(r) => actualizar(r)} error={error?.detalles?.parametro === "desde" ? error.message : null} />
        {hayFiltros && (
          <Boton className={s.filtroBoton} variante="fantasma" tamano="sm" onClick={limpiar}>
            Quitar filtros
          </Boton>
        )}
      </div>

      {isError ? (
        <EstadoVacio
          icono={ServerCrash}
          tono="error"
          titulo={error.codigo === "parametro_invalido" ? "Revisa los filtros" : "No pudimos cargar los pedidos"}
          accion={error.codigo === "parametro_invalido" ? <Boton onClick={limpiar}>Quitar filtros</Boton> : <Boton onClick={() => refetch()}>Reintentar</Boton>}
        >
          {error.message}
        </EstadoVacio>
      ) : rangoInvalido ? null : isPending ? (
        <PantallaCarga mensaje="Cargando pedidos…" />
      ) : data.pedidos.length === 0 ? (
        <EstadoVacio icono={ClipboardList} titulo={hayFiltros ? "Ningún pedido coincide con los filtros" : "Aún no hay pedidos"} />
      ) : (
        <>
          <p className={s.resumen} aria-live="polite">
            {plural(data.total_resultados, "pedido")}
          </p>
          <div className={s.tablaMarco} style={{ opacity: isPlaceholderData ? 0.6 : 1 }}>
            <table className={`${s.tabla} ${s.tablaResponsiva}`}>
              <caption className="visually-hidden">Pedidos recibidos</caption>
              <thead>
                <tr>
                  <th scope="col">Pedido</th>
                  <th scope="col">Fecha</th>
                  <th scope="col">Cliente</th>
                  <th scope="col">Entrega</th>
                  <th scope="col" className={s.num}>Unidades</th>
                  <th scope="col" className={s.num}>Total</th>
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="visually-hidden">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {data.pedidos.map((p) => (
                  <tr key={p.id_pedido} className={p.activo === false ? s.filaInactiva : ""}>
                    <td data-etiqueta="Pedido"><strong>#{p.id_pedido}</strong></td>
                    <td data-etiqueta="Fecha">{formatoFechaHora(p.fecha)}</td>
                    <td data-etiqueta="Cliente">
                      <span className={s.celdaPrincipal}>
                        <strong>{p.cliente.nombre} {p.cliente.apellido}</strong>
                        <span>{p.cliente.correo}</span>
                      </span>
                    </td>
                    <td data-etiqueta="Entrega">{p.municipio_entrega}</td>
                    <td data-etiqueta="Unidades" className={s.num}>{p.cantidad_unidades}</td>
                    <td data-etiqueta="Total" className={s.num}>{formatoCOP(p.total)}</td>
                    <td data-etiqueta="Estado">
                      <InsigniaEstado estado={p.estado} /> {p.activo === false && <Insignia>Archivado</Insignia>}
                    </td>
                    <td data-etiqueta="">
                      <div className={s.accionesFila}>
                        <Link className={s.enlace} to={`/panel/pedidos/${p.id_pedido}`} aria-label={`Ver detalle del pedido ${p.id_pedido}`}>
                          Ver detalle
                        </Link>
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
    </div>
  );
}
