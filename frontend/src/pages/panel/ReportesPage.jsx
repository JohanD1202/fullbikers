// RF-35: informes PDF (pedidos, ventas, inventario), descarga y envío por
// correo (API.md §14).
// - Descarga: fetch autenticado -> Blob -> <a download> con el nombre que
//   envía el servidor (Content-Disposition); la URL temporal se revoca.
// - Correo: lo envía el backend con Resend (POST /reportes/enviar) siempre al
//   destinatario configurado en el servidor (MAIL_TO), que aquí solo se
//   muestra. React nunca llama a Resend ni conoce sus claves.
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ClipboardList, Download, Mail, Package, TrendingUp } from "lucide-react";

import { guardarArchivo } from "../../api/client";
import { reportesApi } from "../../api/endpoints";
import { SIEMPRE_FRESCO } from "../../api/refresco";
import Boton from "../../components/ui/Boton";
import Esqueleto from "../../components/ui/Esqueleto";
import Modal from "../../components/ui/Modal";
import { useAvisos } from "../../components/ui/Avisos";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import FiltroPeriodo, { useRangoUrl } from "../../features/panel/FiltroPeriodo";
import useFiltrosUrl from "../../features/panel/useFiltrosUrl";
import { NOMBRE_ESTADO } from "../../utils/estados";
import { formatoCOP, formatoDia, formatoEntero } from "../../utils/format";
import { textoRango } from "./DashboardPage";
import s from "../../features/panel/Panel.module.css";
import r from "./ReportesPage.module.css";

export const TIPOS_REPORTE = {
  pedidos: { titulo: "Pedidos", icono: ClipboardList, descripcion: "Resumen del periodo, pedidos por estado y detalle de hasta 500 pedidos." },
  ventas: { titulo: "Ventas", icono: TrendingUp, descripcion: "Ventas totales, ticket promedio, productos más vendidos, ventas por categoría y por día." },
  inventario: { titulo: "Inventario", icono: Package, descripcion: "Existencias por categoría, variantes con stock bajo y movimientos del periodo." },
};

/** Mensajes para correo_no_enviado según detalles.motivo (API.md §1). */
export const MOTIVOS_CORREO = {
  configuracion_remitente:
    "El remitente del servidor no está autorizado en el servicio de correo (dominio sin verificar). Mientras tanto solo puede enviarse al correo del dueño de la cuenta de Resend.",
  limite_de_envios: "Se alcanzó el límite de envíos del servicio de correo. Intenta más tarde.",
  solicitud_rechazada: "El servicio de correo rechazó el envío. Revisa la configuración del correo en el servidor o descarga el PDF.",
  servicio_no_disponible: "El servicio de correo no respondió a tiempo. Intenta de nuevo en unos minutos.",
};

export function mensajeErrorCorreo(error) {
  if (error.codigo === "correo_no_configurado") {
    return "El envío de correo no está configurado en el servidor. Descarga el PDF y compártelo manualmente.";
  }
  if (error.codigo === "correo_no_enviado") {
    return `No se pudo enviar el correo. ${MOTIVOS_CORREO[error.detalles?.motivo] ?? "Intenta de nuevo más tarde o descarga el PDF."}`;
  }
  return error.message;
}

export default function ReportesPage() {
  const { leer, actualizar } = useFiltrosUrl();
  const tipo = TIPOS_REPORTE[leer("tipo")] ? leer("tipo") : "pedidos";
  const { desde, hasta, rango, invertido, actualizar: actualizarRango } = useRangoUrl();
  const [enviando, setEnviando] = useState(false);
  const [ultimoEnvio, setUltimoEnvio] = useState(null);
  const { avisar } = useAvisos();

  const descarga = useMutation({
    mutationFn: () => reportesApi.descargarPdf(tipo, rango),
    onSuccess: ({ blob, nombre }) => {
      guardarArchivo(blob, nombre);
      avisar(`Descargado: ${nombre}`);
    },
    onError: (e) => avisar(e.message, { tipo: "error" }),
  });

  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo="Reportes">Genera informes en PDF con datos reales, descárgalos o envíalos por correo.</EncabezadoPanel>

      <fieldset className={r.tipos}>
        <legend className="visually-hidden">Tipo de informe</legend>
        {Object.entries(TIPOS_REPORTE).map(([clave, t]) => {
          const Icono = t.icono;
          return (
            <label key={clave} className={`${r.tipo} ${tipo === clave ? r.elegido : ""}`}>
              <input type="radio" name="tipo-reporte" value={clave} checked={tipo === clave} onChange={() => actualizar({ tipo: clave })} className="visually-hidden" />
              <Icono size={22} aria-hidden />
              <strong>{t.titulo}</strong>
              <span>{t.descripcion}</span>
            </label>
          );
        })}
      </fieldset>

      <FiltroPeriodo desde={desde} hasta={hasta} actualizar={actualizarRango} />

      <section className={s.superficie} aria-labelledby="vista-previa">
        <div className={s.cabecera} style={{ marginBottom: "var(--e-4)" }}>
          <h2 id="vista-previa" className={s.subtitulo} style={{ margin: 0 }}>
            Vista previa: informe de {TIPOS_REPORTE[tipo].titulo.toLowerCase()}
          </h2>
          <div className={s.acciones}>
            <Boton icono={Download} onClick={() => descarga.mutate()} cargando={descarga.isPending} disabled={invertido}>
              Descargar PDF
            </Boton>
            <Boton variante="secundario" icono={Mail} onClick={() => setEnviando(true)} disabled={invertido}>
              Enviar por correo
            </Boton>
          </div>
        </div>
        {ultimoEnvio && (
          <div className={`${s.alerta} ${s.alertaInfo}`} role="status" style={{ marginBottom: "var(--e-4)" }}>
            <CheckCircle2 size={18} aria-hidden />
            <span>
              Informe «{ultimoEnvio.archivo}» enviado a {ultimoEnvio.destinatario}.
            </span>
          </div>
        )}
        {invertido ? (
          <p className={s.tenue}>Corrige el periodo para ver la vista previa.</p>
        ) : (
          <VistaPrevia tipo={tipo} rango={rango} />
        )}
      </section>

      {enviando && (
        <EnviarCorreoModal
          tipo={tipo}
          rango={rango}
          alCerrar={() => setEnviando(false)}
          alEnviar={(resultado) => {
            setEnviando(false);
            setUltimoEnvio(resultado);
          }}
        />
      )}
    </div>
  );
}

function VistaPrevia({ tipo, rango }) {
  const principal = useQuery({
    queryKey: ["reportes", tipo === "pedidos" ? "resumen" : tipo === "ventas" ? "ventas-preview" : "inventario", tipo === "inventario" ? {} : rango],
    queryFn: () =>
      tipo === "pedidos" ? reportesApi.resumenPedidos(rango) : tipo === "ventas" ? reportesApi.ventas({ ...rango, agrupacion: "dia" }) : reportesApi.inventario(),
    ...SIEMPRE_FRESCO,
  });
  const secundaria = useQuery({
    queryKey: ["reportes", tipo === "ventas" ? "productos-preview" : "movimientos", rango],
    queryFn: () => (tipo === "ventas" ? reportesApi.productosMasVendidos({ ...rango, limite: 5 }) : reportesApi.movimientosInventario(rango)),
    enabled: tipo !== "pedidos",
    ...SIEMPRE_FRESCO,
  });

  if (principal.isPending) return <Esqueleto alto="160px" />;
  if (principal.isError) {
    return (
      <div className={s.alerta} role="alert">
        <AlertTriangle size={18} aria-hidden /> {principal.error.message}
      </div>
    );
  }
  const d = principal.data;

  if (tipo === "pedidos") {
    const t = d.totales;
    return (
      <div className={s.rejilla2}>
        <dl className={s.datos}>
          <Fila titulo="Periodo" valor={textoRango(d.rango)} />
          <Fila titulo="Pedidos registrados" valor={formatoEntero(t.total_pedidos)} />
          <Fila titulo="Pedidos válidos" valor={formatoEntero(t.pedidos_validos)} />
          <Fila titulo="Ventas" valor={formatoCOP(t.ventas_total)} />
          <Fila titulo="Ticket promedio" valor={formatoCOP(t.ticket_promedio)} />
        </dl>
        <Tabla
          titulo="Pedidos por estado"
          columnas={["Estado", "Pedidos", "Total"]}
          filas={d.por_estado.map((e) => [NOMBRE_ESTADO[e.estado], formatoEntero(e.cantidad), formatoCOP(e.total)])}
        />
      </div>
    );
  }
  if (tipo === "ventas") {
    return (
      <div className={s.rejilla2}>
        <dl className={s.datos}>
          <Fila titulo="Periodo" valor={textoRango(d.rango)} />
          <Fila titulo="Ventas" valor={formatoCOP(d.ventas_total)} />
          <Fila titulo="Pedidos válidos" valor={formatoEntero(d.pedidos_validos)} />
          <Fila titulo="Ticket promedio" valor={formatoCOP(d.ticket_promedio)} />
        </dl>
        {secundaria.isPending ? (
          <Esqueleto alto="120px" />
        ) : secundaria.isError ? (
          <p className={s.tenue}>{secundaria.error.message}</p>
        ) : (
          <Tabla
            titulo="Productos más vendidos (top 5)"
            columnas={["Producto", "Unidades", "Ingresos"]}
            filas={secundaria.data.productos.map((p) => [p.nombre, formatoEntero(p.unidades), formatoCOP(p.ingresos)])}
            vacio="Ningún producto vendido en el periodo."
          />
        )}
      </div>
    );
  }
  const t = d.totales;
  const tipos = Object.fromEntries((secundaria.data?.por_tipo ?? []).map((m) => [m.tipo, m]));
  return (
    <div className={s.rejilla2}>
      <dl className={s.datos}>
        <Fila titulo="Existencias" valor="Al momento de generar el informe" />
        <Fila titulo="Unidades en stock" valor={formatoEntero(t.unidades)} />
        <Fila titulo="Valor del inventario" valor={formatoCOP(t.valor_inventario)} />
        <Fila titulo="Variantes con stock bajo" valor={formatoEntero(t.variantes_bajo_stock)} />
        <Fila titulo="Variantes agotadas" valor={formatoEntero(t.variantes_agotadas)} />
      </dl>
      {secundaria.isPending ? (
        <Esqueleto alto="120px" />
      ) : secundaria.isError ? (
        <p className={s.tenue}>{secundaria.error.message}</p>
      ) : (
        <Tabla
          titulo={`Movimientos del ${textoRango(secundaria.data.rango)}`}
          columnas={["Tipo", "Movimientos", "Unidades"]}
          filas={["entrada", "salida", "ajuste"].map((k) => [
            k === "entrada" ? "Entradas" : k === "salida" ? "Salidas" : "Ajustes (neto)",
            formatoEntero(tipos[k]?.movimientos ?? 0),
            formatoEntero(k === "ajuste" ? tipos[k]?.ajuste_neto ?? 0 : tipos[k]?.unidades ?? 0),
          ])}
        />
      )}
    </div>
  );
}

function Fila({ titulo, valor }) {
  return (
    <div>
      <dt>{titulo}</dt>
      <dd>{valor}</dd>
    </div>
  );
}

function Tabla({ titulo, columnas, filas, vacio }) {
  return (
    <div>
      <h3 className={s.tenue} style={{ fontSize: "var(--t-sm)", fontWeight: 650, marginBottom: "var(--e-2)" }}>
        {titulo}
      </h3>
      {filas.length === 0 ? (
        <p className={s.tenue}>{vacio}</p>
      ) : (
        <table className={s.tabla}>
          <thead>
            <tr>
              {columnas.map((c, i) => (
                <th key={c} scope="col" className={i ? s.num : undefined}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {filas.map((f, i) => (
              <tr key={i}>
                {f.map((celda, j) => (
                  <td key={j} className={j ? s.num : undefined}>
                    {celda}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function EnviarCorreoModal({ tipo, rango, alCerrar, alEnviar }) {
  const [errorGeneral, setErrorGeneral] = useState(null);
  const destino = useQuery({ queryKey: ["reportes", "correo-destino"], queryFn: reportesApi.correoDestino, staleTime: 5 * 60_000 });

  const envio = useMutation({
    mutationFn: () => reportesApi.enviar({ tipo, ...rango }),
    onSuccess: (resultado) => alEnviar(resultado),
    onError: (e) => setErrorGeneral(mensajeErrorCorreo(e)),
  });

  const configurado = destino.data?.configurado === true && Boolean(destino.data?.destinatario);
  const enviar = (e) => {
    e.preventDefault();
    setErrorGeneral(null);
    if (envio.isPending || !configurado) return;
    envio.mutate();
  };
  const cerrar = () => !envio.isPending && alCerrar();

  let para;
  if (destino.isPending) para = <Esqueleto ancho="14rem" />;
  else if (destino.isError) para = "No se pudo consultar el destinatario.";
  else para = destino.data?.destinatario ?? "No configurado";

  return (
    <Modal abierto alCerrar={cerrar} titulo="Enviar informe por correo">
      <form className={s.formulario} onSubmit={enviar} noValidate>
        {errorGeneral && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {errorGeneral}
          </div>
        )}
        {destino.isSuccess && !configurado && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {mensajeErrorCorreo({ codigo: "correo_no_configurado" })}
          </div>
        )}
        {destino.isError && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {destino.error.message}
          </div>
        )}
        <dl className={s.datos} style={{ margin: "var(--e-2) 0" }}>
          <Fila titulo="Informe" valor={TIPOS_REPORTE[tipo].titulo} />
          <Fila
            titulo="Periodo"
            valor={rango.desde || rango.hasta ? `${rango.desde ? formatoDia(rango.desde) : "…"} a ${rango.hasta ? formatoDia(rango.hasta) : "hoy"}` : "Últimos 30 días"}
          />
          <Fila titulo="Se enviará a" valor={para} />
        </dl>
        <p className={s.tenue}>
          El destinatario lo define el servidor y no se puede cambiar desde aquí. El servidor genera el PDF y lo envía como adjunto; puede tardar unos segundos.
        </p>
        <div className={s.botones}>
          <Boton variante="fantasma" type="button" onClick={cerrar} disabled={envio.isPending}>
            Cancelar
          </Boton>
          <Boton type="submit" icono={Mail} cargando={envio.isPending} disabled={!configurado}>
            Enviar informe
          </Boton>
        </div>
      </form>
    </Modal>
  );
}
