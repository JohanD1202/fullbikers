// Datos compartidos de la administración del catálogo.
import { useQuery } from "@tanstack/react-query";

import { adminCatalogoApi } from "../../api/endpoints";

/** Todas las categorías (activas e inactivas) para selectores del administrador. */
export function useCategoriasAdmin() {
  return useQuery({
    queryKey: ["admin-categorias", true],
    queryFn: async () => (await adminCatalogoApi.categorias({ incluir_inactivas: true })).categorias,
    staleTime: 60_000,
  });
}

/** Tras cambiar el catálogo: listas administrativas, catálogo del cliente e inventario. */
export function refrescarCatalogo(clienteQuery, idProducto) {
  clienteQuery.invalidateQueries({ queryKey: ["admin-productos"] });
  clienteQuery.invalidateQueries({ queryKey: ["admin-categorias"] });
  if (idProducto) clienteQuery.invalidateQueries({ queryKey: ["admin-producto", String(idProducto)] });
  clienteQuery.invalidateQueries({ queryKey: ["principal"] });
  clienteQuery.invalidateQueries({ queryKey: ["productos"] });
  clienteQuery.invalidateQueries({ queryKey: ["producto"] });
  clienteQuery.invalidateQueries({ queryKey: ["inventario"] });
}
