// Historial de pedidos propios (RF-20) con su estado actual (RF-21).
// API.md §10: GET /api/pedidos?estado=&pagina=&por_pagina=. El cliente no
// cancela pedidos (alcance aprobado): no hay acciones aquí, solo consulta.
import { Link } from "react-router";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronRight, Receipt, ServerCrash } from "lucide-react";

import { pedidosApi } from "../api/endpoints";
import Boton from "../components/ui/Boton";
import EstadoVacio from "../components/ui/EstadoVacio";
import Esqueleto from "../components/ui/Esqueleto";
import Paginacion from "../features/catalogo/Paginacion";
import PildorasCategoria from "../features/catalogo/PildorasCategoria";
import InsigniaEstado from "../features/pedidos/InsigniaEstado";
import useFiltrosUrl from "../features/panel/useFiltrosUrl";
import { ESTADOS_PEDIDO, nombreEstado } from "../utils/estados";
import { formatoCOP, formatoFecha, plural } from "../utils/format";
import s from "./PedidosPage.module.css";

const POR_PAGINA = 10;
const OPCIONES_ESTADO = ESTADOS_PEDIDO.map((e) => ({ id_categoria: e, nombre: nombreEstado(e) }));

export default function PedidosPage() {
  const { leer, actualizar, pagina, limpiar } = useFiltrosUrl();
  const estado = ESTADOS_PEDIDO.includes(leer("estado")) ? leer("estado") : "";

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["mis-pedidos", { estado, pagina }],
    queryFn: ({ signal }) => pedidosApi.listar({ estado, pagina, por_pagina: POR_PAGINA }, signal),
    placeholderData: keepPreviousData,
  });

  return (
    <div className={`contenedor ${s.pagina}`}>
      <header className={s.cabecera}>
        <h1 className={s.titulo}>Mis pedidos</h1>
        <p className={s.resumen} aria-live="polite">
          {data ? plural(data.total_resultados, estado ? `pedido ${nombreEstado(estado).toLowerCase()}` : "pedido", estado ? `pedidos con estado «${nombreEstado(estado)}»` : "pedidos") : " "}
        </p>
      </header>

      <PildorasCategoria
        idGrupo="estado-pedido"
        etiqueta="Filtrar por estado"
        textoTodo="Todos"
        categorias={OPCIONES_ESTADO}
        activa={estado || null}
        alElegir={(valor) => actualizar({ estado: valor })}
      />

      {isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar tus pedidos" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
          {error.message}
        </EstadoVacio>
      ) : isPending ? (
        <ul className={s.lista} aria-busy="true" aria-label="Cargando pedidos">
          {[0, 1, 2].map((i) => (
            <li key={i} className={s.tarjeta}>
              <Esqueleto alto="1.2rem" ancho="40%" />
              <Esqueleto alto="0.9rem" ancho="70%" />
            </li>
          ))}
        </ul>
      ) : data.pedidos.length === 0 ? (
        <EstadoVacio
          icono={Receipt}
          titulo={estado ? "No tienes pedidos con este estado" : "Aún no tienes pedidos"}
          accion={estado ? <Boton variante="secundario" onClick={limpiar}>Ver todos</Boton> : <Boton to="/productos">Explorar el catálogo</Boton>}
        >
          {estado ? "Prueba con otro estado." : "Cuando confirmes tu primer pedido aparecerá aquí con su estado."}
        </EstadoVacio>
      ) : (
        <ul className={`${s.lista} ${isPlaceholderData ? s.atenuada : ""}`}>
          {data.pedidos.map((p) => (
            <li key={p.id_pedido}>
              <Link to={`/pedidos/${p.id_pedido}`} className={s.tarjeta} aria-label={`Pedido #${p.id_pedido}, ${nombreEstado(p.estado)}, total ${formatoCOP(p.total)}`}>
                <span className={s.numero}>
                  <strong>Pedido #{p.id_pedido}</strong>
                  <span>{formatoFecha(p.fecha)}</span>
                </span>
                <InsigniaEstado estado={p.estado} />
                <span className={s.detalle}>
                  {plural(p.cantidad_unidades, "unidad", "unidades")} · {p.municipio_entrega}, {p.departamento_entrega}
                </span>
                <strong className={`numero ${s.total}`}>{formatoCOP(p.total)}</strong>
                <ChevronRight size={18} aria-hidden className={s.flecha} />
              </Link>
            </li>
          ))}
        </ul>
      )}

      {data && <Paginacion pagina={pagina} totalPaginas={data.total_paginas} alCambiar={(n) => actualizar({ pagina: n > 1 ? n : null })} />}
    </div>
  );
}
