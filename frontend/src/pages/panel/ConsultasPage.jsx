// Las 14 consultas adicionales de utilidad para el negocio (API.md §16), con
// la pantalla del frontend donde se usa cada una. Los enlaces llevan los
// filtros ya aplicados en la URL.
import { Link } from "react-router";

import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import s from "../../features/panel/Panel.module.css";

export const CONSULTAS = [
  {
    n: 1,
    titulo: "Historial de pedidos del cliente por estado",
    endpoint: "GET /api/pedidos?estado=",
    pantalla: "Mis pedidos (rol cliente)",
    enlace: "/pedidos?estado=entregado",
    textoEnlace: "Mis pedidos entregados",
  },
  {
    n: 2,
    titulo: "Bandeja de pedidos por estado, fecha y cliente",
    endpoint: "GET /api/gestion/pedidos?estado=&desde=&hasta=&busqueda=",
    pantalla: "Panel › Pedidos",
    enlace: "/panel/pedidos?estado=pendiente",
    textoEnlace: "Pedidos pendientes",
  },
  { n: 3, titulo: "Pedidos por estado", endpoint: "GET /api/reportes/pedidos-por-estado", pantalla: "Panel › Resumen (gráfico)", enlace: "/panel", textoEnlace: "Ver gráfico" },
  {
    n: 4,
    titulo: "Ventas por día, semana o mes",
    endpoint: "GET /api/reportes/ventas?agrupacion=",
    pantalla: "Panel › Resumen (línea de ventas) y Reportes › Ventas",
    enlace: "/panel",
    textoEnlace: "Ver ventas",
  },
  {
    n: 5,
    titulo: "Ticket promedio y totales del periodo",
    endpoint: "GET /api/reportes/resumen-pedidos",
    pantalla: "Panel › Resumen (indicadores) y Reportes › Pedidos",
    enlace: "/panel/reportes?tipo=pedidos",
    textoEnlace: "Informe de pedidos",
  },
  {
    n: 6,
    titulo: "Productos más vendidos",
    endpoint: "GET /api/reportes/productos-mas-vendidos?limite=",
    pantalla: "Panel › Resumen y Reportes › Ventas",
    enlace: "/panel/reportes?tipo=ventas",
    textoEnlace: "Informe de ventas",
  },
  { n: 7, titulo: "Ventas por categoría", endpoint: "GET /api/reportes/ventas-por-categoria", pantalla: "Panel › Resumen (gráfico)", enlace: "/panel", textoEnlace: "Ver gráfico" },
  { n: 8, titulo: "Clientes frecuentes", endpoint: "GET /api/reportes/clientes-frecuentes?limite=", pantalla: "Panel › Resumen (gráfico)", enlace: "/panel", textoEnlace: "Ver gráfico" },
  {
    n: 9,
    titulo: "Existencias por categoría y valor del inventario",
    endpoint: "GET /api/reportes/inventario",
    pantalla: "Panel › Resumen (inventario) y Reportes › Inventario",
    enlace: "/panel/reportes?tipo=inventario",
    textoEnlace: "Informe de inventario",
  },
  {
    n: 10,
    titulo: "Variantes con stock bajo, ordenadas por faltante",
    endpoint: "GET /api/inventario/stock-bajo",
    pantalla: "Panel › Stock bajo",
    enlace: "/panel/stock-bajo",
    textoEnlace: "Ver stock bajo",
  },
  {
    n: 11,
    titulo: "Kárdex por variante, tipo, pedido y fechas",
    endpoint: "GET /api/inventario/movimientos?busqueda=&id_variante=&tipo=&id_pedido=&desde=&hasta=",
    pantalla: "Panel › Movimientos",
    enlace: "/panel/movimientos?tipo=salida",
    textoEnlace: "Salidas de inventario",
  },
  {
    n: 12,
    titulo: "Movimientos por tipo y serie diaria de entradas y salidas",
    endpoint: "GET /api/reportes/movimientos-inventario",
    pantalla: "Panel › Resumen (inventario) y Reportes › Inventario",
    enlace: "/panel/reportes?tipo=inventario",
    textoEnlace: "Informe de inventario",
  },
  {
    n: 13,
    titulo: "Búsqueda administrativa de productos activos e inactivos",
    endpoint: "GET /api/admin/productos?busqueda=&categoria=&activo=",
    pantalla: "Panel › Productos",
    enlace: "/panel/productos?activo=false",
    textoEnlace: "Productos inactivos",
  },
  {
    n: 14,
    titulo: "Búsqueda de usuarios por rol y estado",
    endpoint: "GET /api/admin/usuarios?rol=&activo=&busqueda=",
    pantalla: "Panel › Usuarios",
    enlace: "/panel/usuarios?rol=empleado",
    textoEnlace: "Empleados",
  },
];

export default function ConsultasPage() {
  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo="Consultas adicionales">
        Consultas de negocio, además del CRUD y de las consultas por clave primaria. Cada una se usa en una pantalla del panel; el enlace la abre con un
        filtro de ejemplo.
      </EncabezadoPanel>
      <div className={s.tablaMarco}>
        <table className={`${s.tabla} ${s.tablaResponsiva}`}>
          <caption className="visually-hidden">Consultas adicionales</caption>
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col">Consulta</th>
              <th scope="col">Dónde se usa</th>
              <th scope="col"><span className="visually-hidden">Abrir</span></th>
            </tr>
          </thead>
          <tbody>
            {CONSULTAS.map((c) => (
              <tr key={c.n}>
                <td data-etiqueta="#">{c.n}</td>
                <td data-etiqueta="Consulta">
                  <span className={s.celdaPrincipal}>
                    <strong>{c.titulo}</strong>
                    <span>
                      <code>{c.endpoint}</code>
                    </span>
                  </span>
                </td>
                <td data-etiqueta="Dónde se usa">{c.pantalla}</td>
                <td data-etiqueta="">
                  <div className={s.accionesFila}>
                    <Link className={s.enlace} to={c.enlace}>
                      {c.textoEnlace}
                    </Link>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
