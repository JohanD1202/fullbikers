// Datos compartidos de la administración del catálogo.
import { useQuery } from "@tanstack/react-query";

import { adminCatalogoApi } from "../../api/endpoints";
import { refrescarNegocio } from "../../api/refresco";

/** Todas las categorías (activas e inactivas) para selectores del administrador. */
export function useCategoriasAdmin() {
  return useQuery({
    queryKey: ["admin-categorias", true],
    queryFn: async () => (await adminCatalogoApi.categorias({ incluir_inactivas: true })).categorias,
  });
}

/** Tras cambiar el catálogo: listas administrativas, catálogo del cliente, inventario e informes. */
export const refrescarCatalogo = refrescarNegocio;
