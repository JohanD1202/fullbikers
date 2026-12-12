// Filtros y paginación en la URL (?estado=&pagina=...), igual que el catálogo:
// se pueden compartir, recargar y usar los botones atrás/adelante.
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";

export function enteroPositivo(valor) {
  const n = Number(valor);
  return Number.isInteger(n) && n >= 1 ? n : null;
}

export default function useFiltrosUrl() {
  const [params, setParams] = useSearchParams();

  const leer = (clave) => params.get(clave) ?? "";

  /** Cambia filtros; cualquier filtro distinto de la página vuelve a la página 1. */
  const actualizar = (cambios) => {
    const siguiente = new URLSearchParams(params);
    for (const [clave, valor] of Object.entries(cambios)) {
      if (valor === null || valor === undefined || valor === "") siguiente.delete(clave);
      else siguiente.set(clave, String(valor));
    }
    if (!("pagina" in cambios)) siguiente.delete("pagina");
    setParams(siguiente, { replace: !("pagina" in cambios) });
  };

  const pagina = enteroPositivo(params.get("pagina")) ?? 1;
  const limpiar = () => setParams({}, { replace: true });
  const hayFiltros = [...params.keys()].some((k) => k !== "pagina");

  return { params, leer, actualizar, pagina, limpiar, hayFiltros };
}

/** Texto con espera: actualiza la URL 350 ms después de dejar de escribir. */
export function useBusquedaDiferida(valorUrl, alConfirmar, espera = 350) {
  const [texto, setTexto] = useState(valorUrl);
  useEffect(() => setTexto(valorUrl), [valorUrl]);
  useEffect(() => {
    const limpio = texto.trim();
    if (limpio === valorUrl.trim()) return undefined;
    const t = window.setTimeout(() => alConfirmar(limpio), espera);
    return () => window.clearTimeout(t);
    // alConfirmar cambia en cada render; solo importa el texto.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [texto]);
  return [texto, setTexto];
}
