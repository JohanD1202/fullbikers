import { useQuery } from "@tanstack/react-query";

import { catalogoApi } from "../../api/endpoints";
import { CATALOGO_FRESCO } from "../../api/refresco";

/** GET /principal: categorías activas + primera página de productos. */
export function usePrincipal() {
  return useQuery({
    queryKey: ["principal"],
    queryFn: () => catalogoApi.principal({ por_pagina: 8 }),
    ...CATALOGO_FRESCO,
  });
}
