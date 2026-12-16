// Panel de estadísticas del administrador (API.md §14). Usa los 8 endpoints
// de estadísticas con datos reales; sin registros muestra ceros y estados
// vacíos (nunca datos ficticios). Importes en COP con Intl.
import { useState } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ServerCrash } from "lucide-react";

import { reportesApi } from "../../api/endpoints";
import { SIEMPRE_FRESCO } from "../../api/refresco";
import Boton from "../../components/ui/Boton";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Esqueleto from "../../components/ui/Esqueleto";
import Seleccion from "../../components/ui/Seleccion";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import FiltroPeriodo, { useRangoUrl } from "../../features/panel/FiltroPeriodo";
import BarrasHorizontales from "../../features/panel/graficos/BarrasHorizontales";
import GraficoLinea from "../../features/panel/graficos/GraficoLinea";
import TarjetaGrafico from "../../features/panel/graficos/TarjetaGrafico";
import { NOMBRE_ESTADO, TIPOS_MOVIMIENTO } from "../../utils/estados";
import { formatoCOP, formatoCOPCorto, formatoDia, formatoDiaCorto, formatoEntero, plural } from "../../utils/format";
import s from "../../features/panel/Panel.module.css";

const AGRUPACIONES = [
  { valor: "dia", texto: "Por día" },
  { valor: "semana", texto: "Por semana" },
  { valor: "mes", texto: "Por mes" },
];

/** Una consulta de reportes con el rango en la clave de caché. */
function useReporte(nombre, rango, consulta, habilitada = true) {
  return useQuery({
    queryKey: ["reportes", nombre, rango],
    queryFn: consulta,
    enabled: habilitada,
    ...SIEMPRE_FRESCO,
  });
}

export function textoRango(r) {
  return r ? `${formatoDia(r.desde)} a ${formatoDia(r.hasta)}` : null;
}

export default function DashboardPage() {
  const { desde, hasta, rango, invertido, actualizar } = useRangoUrl();
  const [agrupacion, setAgrupacion] = useState("dia");
  const ok = !invertido;

  const resumen = useReporte("resumen", rango, () => reportesApi.resumenPedidos(rango), ok);
  const porEstado = useReporte("por-estado", rango, () => reportesApi.pedidosPorEstado(rango), ok);
  const ventas = useReporte("ventas", { ...rango, agrupacion }, () => reportesApi.ventas({ ...rango, agrupacion }), ok);
  const productos = useReporte("productos", rango, () => reportesApi.productosMasVendidos({ ...rango, limite: 8 }), ok);
  const categorias = useReporte("categorias", rango, () => reportesApi.ventasPorCategoria(rango), ok);
  const clientes = useReporte("clientes", rango, () => reportesApi.clientesFrecuentes({ ...rango, limite: 6 }), ok);
  const inventario = useReporte("inventario", {}, () => reportesApi.inventario());
  const movimientos = useReporte("movimientos", rango, () => reportesApi.movimientosInventario(rango), ok);

  const errorFechas = [resumen, ventas].map((q) => q.error).find((e) => e?.codigo === "parametro_invalido");
  const t = resumen.data?.totales;

  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo="Resumen del negocio" acciones={<Boton variante="secundario" to="/panel/reportes">Informes PDF</Boton>}>
        Ventas, pedidos, clientes e inventario del periodo. «Ventas» cuenta solo pedidos no cancelados.
      </EncabezadoPanel>

      <FiltroPeriodo desde={desde} hasta={hasta} actualizar={actualizar} rangoAplicado={textoRango(resumen.data?.rango)} />

      {errorFechas ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="Revisa el periodo" accion={<Boton onClick={() => actualizar({ desde: null, hasta: null })}>Últimos 30 días</Boton>}>
          {errorFechas.message}
        </EstadoVacio>
      ) : resumen.isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar las estadísticas" accion={<Boton onClick={() => resumen.refetch()}>Reintentar</Boton>}>
          {resumen.error.message}
        </EstadoVacio>
      ) : invertido ? null : (
        <>
          <dl className={s.indicadores} aria-busy={resumen.isPending}>
            <Indicador titulo="Ventas" valor={t && formatoCOP(t.ventas_total)} nota={t && plural(t.pedidos_validos, "pedido válido", "pedidos válidos")} />
            <Indicador titulo="Ticket promedio" valor={t && formatoCOP(t.ticket_promedio)} nota="Por pedido válido" />
            <Indicador titulo="Pedidos" valor={t && formatoEntero(t.total_pedidos)} nota={t && `${formatoEntero(t.pedidos_entregados)} entregados · ${formatoEntero(t.pedidos_cancelados)} cancelados`} />
            <Indicador titulo="Unidades vendidas" valor={t && formatoEntero(t.unidades_vendidas)} nota={t && plural(t.clientes_distintos, "cliente distinto", "clientes distintos")} />
          </dl>

          <TarjetaGrafico
            titulo="Ventas en el periodo"
            subtitulo="Ingresos de pedidos no cancelados (COP)"
            vacio={ventas.isSuccess && Number(ventas.data.ventas_total) === 0}
            textoVacio="No hubo ventas en este periodo."
            filas={ventas.data?.serie ?? []}
            columnas={[
              { titulo: "Periodo", valor: (f) => formatoDia(f.periodo) },
              { titulo: "Pedidos", valor: (f) => formatoEntero(f.pedidos), num: true },
              { titulo: "Ingresos", valor: (f) => formatoCOP(f.ingresos), num: true },
            ]}
          >
            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <div style={{ minWidth: 170 }}>
                <Seleccion etiqueta="Agrupar" value={agrupacion} onChange={(e) => setAgrupacion(e.target.value)} opciones={AGRUPACIONES} />
              </div>
            </div>
            {ventas.isPending ? (
              <Esqueleto alto="240px" />
            ) : ventas.isError ? (
              <p className={s.tenue}>{ventas.error.message}</p>
            ) : (
              <GraficoLinea
                etiqueta={`Ventas ${AGRUPACIONES.find((a) => a.valor === agrupacion).texto.toLowerCase()}`}
                formatoEje={formatoCOPCorto}
                puntos={ventas.data.serie.map((p) => ({
                  clave: p.periodo,
                  etiqueta: formatoDiaCorto(p.periodo, { mes: agrupacion === "mes" }),
                  etiquetaLarga: agrupacion === "semana" ? `Semana del ${formatoDia(p.periodo)}` : agrupacion === "mes" ? formatoDiaCorto(p.periodo, { mes: true }) : formatoDia(p.periodo),
                  valor: Number(p.ingresos),
                  texto: formatoCOP(p.ingresos),
                  detalle: plural(p.pedidos, "pedido"),
                }))}
              />
            )}
          </TarjetaGrafico>

          <div className={s.rejilla2}>
            <SeccionBarras
              titulo="Pedidos por estado"
              subtitulo="Cantidad de pedidos registrados en el periodo"
              consulta={porEstado}
              filas={(d) => d.por_estado}
              vacio={(d) => d.por_estado.every((e) => e.cantidad === 0)}
              textoVacio="No hay pedidos en este periodo."
              datos={(d) =>
                d.por_estado.map((e) => ({
                  clave: e.estado,
                  etiqueta: NOMBRE_ESTADO[e.estado],
                  valor: e.cantidad,
                  texto: formatoEntero(e.cantidad),
                  detalle: `${plural(e.cantidad, "pedido")} · ${formatoCOP(e.total)}`,
                }))
              }
              columnas={[
                { titulo: "Estado", valor: (f) => NOMBRE_ESTADO[f.estado] },
                { titulo: "Pedidos", valor: (f) => formatoEntero(f.cantidad), num: true },
                { titulo: "Total", valor: (f) => formatoCOP(f.total), num: true },
              ]}
            />
            <SeccionBarras
              titulo="Ventas por categoría"
              subtitulo="Ingresos (COP)"
              consulta={categorias}
              filas={(d) => d.categorias}
              vacio={(d) => d.categorias.length === 0}
              textoVacio="Sin ventas por categoría en este periodo."
              datos={(d) =>
                d.categorias.map((c) => ({
                  clave: c.id_categoria,
                  etiqueta: c.categoria,
                  valor: Number(c.ingresos),
                  texto: formatoCOPCorto(c.ingresos),
                  detalle: `${formatoCOP(c.ingresos)} · ${plural(c.unidades, "unidad", "unidades")}`,
                }))
              }
              columnas={[
                { titulo: "Categoría", valor: (f) => f.categoria },
                { titulo: "Unidades", valor: (f) => formatoEntero(f.unidades), num: true },
                { titulo: "Ingresos", valor: (f) => formatoCOP(f.ingresos), num: true },
              ]}
            />
            <SeccionBarras
              titulo="Productos más vendidos"
              subtitulo="Unidades vendidas (top 8)"
              consulta={productos}
              filas={(d) => d.productos}
              vacio={(d) => d.productos.length === 0}
              textoVacio="Ningún producto vendido en este periodo."
              datos={(d) =>
                d.productos.map((p) => ({
                  clave: p.id_producto,
                  etiqueta: p.nombre,
                  sub: p.referencia,
                  valor: p.unidades,
                  texto: formatoEntero(p.unidades),
                  detalle: `${plural(p.unidades, "unidad", "unidades")} en ${plural(p.pedidos, "pedido")} · ${formatoCOP(p.ingresos)}`,
                }))
              }
              columnas={[
                { titulo: "Producto", valor: (f) => f.nombre },
                { titulo: "Unidades", valor: (f) => formatoEntero(f.unidades), num: true },
                { titulo: "Pedidos", valor: (f) => formatoEntero(f.pedidos), num: true },
                { titulo: "Ingresos", valor: (f) => formatoCOP(f.ingresos), num: true },
              ]}
            />
            <SeccionBarras
              titulo="Clientes frecuentes"
              subtitulo="Total comprado (COP, top 6)"
              consulta={clientes}
              filas={(d) => d.clientes}
              vacio={(d) => d.clientes.length === 0}
              textoVacio="Sin compras de clientes en este periodo."
              datos={(d) =>
                d.clientes.map((c) => ({
                  clave: c.id_usuario,
                  etiqueta: c.nombre,
                  valor: Number(c.total_comprado),
                  texto: formatoCOPCorto(c.total_comprado),
                  detalle: `${c.correo} · ${plural(c.pedidos, "pedido")} · ${formatoCOP(c.total_comprado)}`,
                }))
              }
              columnas={[
                { titulo: "Cliente", valor: (f) => f.nombre },
                { titulo: "Correo", valor: (f) => f.correo },
                { titulo: "Pedidos", valor: (f) => formatoEntero(f.pedidos), num: true },
                { titulo: "Total", valor: (f) => formatoCOP(f.total_comprado), num: true },
              ]}
            />
          </div>
        </>
      )}

      <h2 className={s.subtitulo} style={{ marginTop: "var(--e-3)" }}>
        Inventario
      </h2>
      <InventarioResumen inventario={inventario} movimientos={movimientos} />
    </div>
  );
}

function Indicador({ titulo, valor, nota }) {
  return (
    <div className={s.indicador}>
      <dt>{titulo}</dt>
      <dd>{valor ?? <Esqueleto alto="1.6rem" ancho="70%" />}</dd>
      {nota && <small>{nota}</small>}
    </div>
  );
}

function SeccionBarras({ titulo, subtitulo, consulta, datos, filas, columnas, vacio, textoVacio }) {
  const d = consulta.data;
  return (
    <TarjetaGrafico titulo={titulo} subtitulo={subtitulo} vacio={d ? vacio(d) : false} textoVacio={textoVacio} filas={d ? filas(d) : []} columnas={d ? columnas : null}>
      {consulta.isPending ? (
        <Esqueleto alto="180px" />
      ) : consulta.isError ? (
        <p className={s.tenue}>
          {consulta.error.message}{" "}
          <button type="button" className={s.enlace} style={{ background: "none", border: 0, cursor: "pointer" }} onClick={() => consulta.refetch()}>
            Reintentar
          </button>
        </p>
      ) : (
        <BarrasHorizontales etiqueta={titulo} datos={datos(d)} />
      )}
    </TarjetaGrafico>
  );
}

function InventarioResumen({ inventario, movimientos }) {
  const t = inventario.data?.totales;
  const tipos = Object.fromEntries((movimientos.data?.por_tipo ?? []).map((m) => [m.tipo, m]));
  if (inventario.isError) {
    return (
      <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar el inventario" accion={<Boton onClick={() => inventario.refetch()}>Reintentar</Boton>}>
        {inventario.error.message}
      </EstadoVacio>
    );
  }
  return (
    <>
      <dl className={s.indicadores}>
        <Indicador titulo="Valor del inventario" valor={t && formatoCOP(t.valor_inventario)} nota="Stock × precio vigente" />
        <Indicador titulo="Unidades en stock" valor={t && formatoEntero(t.unidades)} nota={t && plural(t.variantes, "variante")} />
        <div className={s.indicador}>
          <dt>Stock bajo</dt>
          <dd>{t ? formatoEntero(t.variantes_bajo_stock) : <Esqueleto alto="1.6rem" ancho="50%" />}</dd>
          <small>
            {t && `${formatoEntero(t.variantes_agotadas)} agotadas · `}
            <Link className={s.enlace} to="/panel/stock-bajo">
              Ver variantes
            </Link>
          </small>
        </div>
        <Indicador
          titulo="Movimientos del periodo"
          valor={movimientos.data && `+${formatoEntero(tipos.entrada?.unidades ?? 0)} / −${formatoEntero(tipos.salida?.unidades ?? 0)}`}
          nota={
            movimientos.data &&
            `${TIPOS_MOVIMIENTO.entrada}s / ${TIPOS_MOVIMIENTO.salida.toLowerCase()}s en unidades · ajuste neto ${formatoEntero(tipos.ajuste?.ajuste_neto ?? 0)}`
          }
        />
      </dl>
      <TarjetaGrafico
        titulo="Valor del inventario por categoría"
        subtitulo="Categorías activas (COP)"
        vacio={inventario.isSuccess && inventario.data.por_categoria.length === 0}
        textoVacio="No hay categorías activas con productos."
        filas={inventario.data?.por_categoria ?? []}
        columnas={[
          { titulo: "Categoría", valor: (f) => f.categoria },
          { titulo: "Productos", valor: (f) => formatoEntero(f.productos), num: true },
          { titulo: "Unidades", valor: (f) => formatoEntero(f.unidades), num: true },
          { titulo: "Bajo stock", valor: (f) => formatoEntero(f.variantes_bajo_stock), num: true },
          { titulo: "Agotadas", valor: (f) => formatoEntero(f.variantes_agotadas), num: true },
          { titulo: "Valor", valor: (f) => formatoCOP(f.valor_inventario), num: true },
        ]}
      >
        {inventario.isPending ? (
          <Esqueleto alto="180px" />
        ) : (
          <BarrasHorizontales
            etiqueta="Valor del inventario por categoría"
            datos={inventario.data.por_categoria.map((c) => ({
              clave: c.id_categoria,
              etiqueta: c.categoria,
              valor: Number(c.valor_inventario),
              texto: formatoCOPCorto(c.valor_inventario),
              detalle: `${formatoCOP(c.valor_inventario)} · ${plural(c.unidades, "unidad", "unidades")} · ${formatoEntero(c.variantes_bajo_stock)} con stock bajo`,
            }))}
          />
        )}
      </TarjetaGrafico>
    </>
  );
}
