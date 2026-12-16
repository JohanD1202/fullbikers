// Existencias por variante (RF-31), stock bajo (RF-34) y listado de variantes
// del administrador (RF-27). Mismo objeto "Existencia" de API.md §12:
//   modo "existencias" -> GET /inventario
//   modo "stock-bajo"  -> GET /inventario/stock-bajo (criterio del backend:
//                         variante y producto activos y stock < stock_minimo)
//   modo "variantes"   -> GET /inventario?incluir_inactivas=true (administrador)
import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Boxes, PackageCheck, ServerCrash } from "lucide-react";

import { inventarioApi } from "../../api/endpoints";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Interruptor from "../../components/ui/Interruptor";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Seleccion from "../../components/ui/Seleccion";
import Paginacion from "../../features/catalogo/Paginacion";
import { usePrincipal } from "../../features/catalogo/usePrincipal";
import MovimientoModal from "../../features/inventario/MovimientoModal";
import TablaExistencias from "../../features/inventario/TablaExistencias";
import TablaVariantes from "../../features/inventario/TablaVariantes";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import useFiltrosUrl, { enteroPositivo, useBusquedaDiferida } from "../../features/panel/useFiltrosUrl";
import { plural } from "../../utils/format";
import s from "../../features/panel/Panel.module.css";

const POR_PAGINA = 20;

const TEXTOS = {
  existencias: {
    titulo: "Existencias",
    descripcion: "Stock actual de cada variante. Registra entradas, salidas y ajustes; cada movimiento queda en el kárdex.",
    vacio: "No hay variantes que coincidan",
  },
  "stock-bajo": {
    titulo: "Stock bajo",
    descripcion: "Variantes activas con existencias por debajo de su stock mínimo, las de mayor faltante primero.",
    vacio: "No hay variantes con stock bajo",
  },
  variantes: {
    titulo: "Variantes",
    descripcion: "Todas las variantes del catálogo, activas e inactivas. Para editarlas o crear nuevas, abre su producto.",
    vacio: "No hay variantes que coincidan",
  },
};

export default function ExistenciasPage({ modo = "existencias" }) {
  const textos = TEXTOS[modo];
  const { leer, actualizar, pagina, limpiar, hayFiltros } = useFiltrosUrl();
  const busqueda = leer("busqueda").slice(0, 100);
  const categoria = enteroPositivo(leer("categoria"));
  const incluirInactivas = modo === "variantes" || leer("incluir_inactivas") === "true";
  const [texto, setTexto] = useBusquedaDiferida(busqueda, (v) => actualizar({ busqueda: v }));
  const [variante, setVariante] = useState(null);
  const { data: principal } = usePrincipal();

  const filtros = { busqueda, categoria, pagina, por_pagina: POR_PAGINA };
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["inventario", modo, { ...filtros, incluirInactivas }],
    queryFn: ({ signal }) =>
      modo === "stock-bajo"
        ? inventarioApi.stockBajo(filtros, signal)
        : inventarioApi.existencias({ ...filtros, incluir_inactivas: incluirInactivas ? "true" : undefined }, signal),
    placeholderData: keepPreviousData,
  });

  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo={textos.titulo}>{textos.descripcion}</EncabezadoPanel>

      <div className={s.filtros} role="search" aria-label={`Filtrar ${textos.titulo.toLowerCase()}`}>
        <Campo
          className={s.filtroAncho}
          etiqueta="Buscar por nombre, referencia o SKU"
          type="search"
          maxLength={100}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
        />
        <Seleccion
          etiqueta="Categoría"
          value={categoria ?? ""}
          onChange={(e) => actualizar({ categoria: e.target.value })}
          opciones={[{ valor: "", texto: "Todas" }, ...(principal?.categorias ?? []).map((c) => ({ valor: c.id_categoria, texto: c.nombre }))]}
        />
        {modo === "existencias" && (
          <div className={s.filtroBoton}>
            <Interruptor
              etiqueta="Incluir inactivas"
              marcado={incluirInactivas}
              alCambiar={(v) => actualizar({ incluir_inactivas: v ? "true" : null })}
            />
          </div>
        )}
        {hayFiltros && (
          <Boton className={s.filtroBoton} variante="fantasma" tamano="sm" onClick={limpiar}>
            Quitar filtros
          </Boton>
        )}
      </div>

      {isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar el inventario" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
          {error.message}
        </EstadoVacio>
      ) : isPending ? (
        <PantallaCarga mensaje="Cargando inventario…" />
      ) : data.variantes.length === 0 ? (
        <EstadoVacio icono={modo === "stock-bajo" ? PackageCheck : Boxes} titulo={textos.vacio}>
          {modo === "stock-bajo" && !hayFiltros ? "Todas las variantes activas están en o por encima de su stock mínimo." : null}
        </EstadoVacio>
      ) : (
        <>
          <p className={s.resumen} aria-live="polite">
            {plural(data.total_resultados, "variante")}
          </p>
          {modo === "variantes" ? (
            <TablaVariantes variantes={data.variantes} atenuada={isPlaceholderData} />
          ) : (
            <TablaExistencias variantes={data.variantes} alMover={setVariante} atenuada={isPlaceholderData} titulo={textos.titulo} />
          )}
          <Paginacion pagina={pagina} totalPaginas={data.total_paginas} alCambiar={(n) => actualizar({ pagina: n > 1 ? n : null })} />
        </>
      )}

      {variante && <MovimientoModal variante={variante} alCerrar={() => setVariante(null)} />}
    </div>
  );
}
