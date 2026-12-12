// RF-32/RF-33: detalle de un pedido, verificación de existencias y cambio de
// estado (API.md §13). Los botones salen SOLO de `transiciones_permitidas`
// del backend; un 409 recarga el pedido con su estado real.
import { useState } from "react";
import { Link, useParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, CheckCircle2, Info, PackageSearch, ServerCrash } from "lucide-react";

import { gestionPedidosApi } from "../../api/endpoints";
import Boton from "../../components/ui/Boton";
import Confirmacion from "../../components/ui/Confirmacion";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Insignia from "../../components/ui/Insignia";
import PantallaCarga from "../../components/ui/PantallaCarga";
import { useAvisos } from "../../components/ui/Avisos";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import InsigniaEstado from "../../features/pedidos/InsigniaEstado";
import { ACCION_ESTADO, nombreEstado } from "../../utils/estados";
import { describirVariante, formatoCOP, formatoFecha, plural } from "../../utils/format";
import s from "../../features/panel/Panel.module.css";

export default function GestionPedidoPage() {
  const { id } = useParams();
  const idValido = /^\d+$/.test(id ?? "");
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();
  const [solicitado, setSolicitado] = useState(null);
  const [conflicto, setConflicto] = useState(null);

  const consulta = useQuery({
    queryKey: ["gestion-pedido", id],
    queryFn: async () => (await gestionPedidosApi.obtener(id)).pedido,
    enabled: idValido,
    retry: (n, e) => e?.status !== 404 && n < 2,
  });
  const { data: pedido, isPending, isError, error, refetch } = consulta;

  const cambio = useMutation({
    mutationFn: (estado) => gestionPedidosApi.cambiarEstado(id, estado),
    onSuccess: ({ pedido: actualizado }) => {
      clienteQuery.setQueryData(["gestion-pedido", id], actualizado);
      clienteQuery.invalidateQueries({ queryKey: ["gestion-pedidos"] });
      clienteQuery.invalidateQueries({ queryKey: ["inventario"] });
      setSolicitado(null);
      setConflicto(null);
      avisar(
        actualizado.estado === "cancelado"
          ? `Pedido #${actualizado.id_pedido} cancelado. Las unidades se devolvieron al inventario.`
          : `Pedido #${actualizado.id_pedido}: ${nombreEstado(actualizado.estado)}.`
      );
    },
    onError: (e) => {
      setSolicitado(null);
      if (e.status === 409) {
        // El estado cambió (otro empleado) o la transición no es válida: se muestra el real.
        setConflicto(e.message);
        refetch();
      } else {
        avisar(e.message, { tipo: "error" });
      }
    },
  });

  if (!idValido || error?.status === 404) {
    return (
      <EstadoVacio icono={PackageSearch} titulo="No encontramos este pedido" accion={<Boton to="/panel/pedidos">Volver a pedidos</Boton>}>
        Revisa el número del pedido.
      </EstadoVacio>
    );
  }
  if (isError) {
    return (
      <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar el pedido" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
        {error.message}
      </EstadoVacio>
    );
  }
  if (isPending) return <PantallaCarga mensaje="Cargando el pedido…" />;

  const e = pedido.entrega;
  const c = pedido.cliente;
  const lineasConProblema = pedido.detalles.filter((d) => !d.variante_activa);
  const transiciones = pedido.transiciones_permitidas ?? [];
  const avances = transiciones.filter((t) => t !== "cancelado");
  const puedeCancelar = transiciones.includes("cancelado");

  return (
    <div className={s.pagina}>
      <Link to="/panel/pedidos" className={s.enlace} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
        <ArrowLeft size={16} aria-hidden /> Pedidos recibidos
      </Link>
      <EncabezadoPanel
        titulo={`Pedido #${pedido.id_pedido}`}
        acciones={
          <>
            {avances.map((t) => (
              <Boton key={t} onClick={() => setSolicitado(t)} disabled={cambio.isPending}>
                {ACCION_ESTADO[t] ?? nombreEstado(t)}
              </Boton>
            ))}
            {puedeCancelar && (
              <Boton variante="secundario" onClick={() => setSolicitado("cancelado")} disabled={cambio.isPending}>
                Cancelar pedido
              </Boton>
            )}
          </>
        }
      >
        Registrado el {formatoFecha(pedido.fecha)}.
      </EncabezadoPanel>

      {conflicto && (
        <div className={`${s.alerta} ${s.alertaAviso}`} role="alert">
          <AlertTriangle size={18} aria-hidden />
          <span>{conflicto} Se muestra el estado actual del pedido.</span>
        </div>
      )}
      {transiciones.length === 0 && (
        <div className={`${s.alerta} ${s.alertaInfo}`} role="status">
          <Info size={18} aria-hidden />
          <span>Este pedido está en un estado final ({nombreEstado(pedido.estado)}): no admite más cambios.</span>
        </div>
      )}

      <div className={s.rejilla2}>
        <section className={s.superficie} aria-labelledby="estado-pedido">
          <h2 id="estado-pedido">Estado</h2>
          <dl className={s.datos}>
            <div>
              <dt>Estado actual</dt>
              <dd><InsigniaEstado estado={pedido.estado} /></dd>
            </div>
            <div>
              <dt>Última actualización</dt>
              <dd>{formatoFecha(pedido.fecha_actualizacion)}</dd>
            </div>
            <div>
              <dt>Puede pasar a</dt>
              <dd>{transiciones.length ? transiciones.map(nombreEstado).join(", ") : "Ningún estado"}</dd>
            </div>
          </dl>
        </section>

        <section className={s.superficie} aria-labelledby="cliente-pedido">
          <h2 id="cliente-pedido">Cliente y entrega</h2>
          <dl className={s.datos}>
            <div>
              <dt>Cliente</dt>
              <dd>{c.nombre} {c.apellido}</dd>
            </div>
            <div>
              <dt>Correo</dt>
              <dd>{c.correo}</dd>
            </div>
            <div>
              <dt>Teléfono</dt>
              <dd>{c.telefono || "Sin teléfono"}</dd>
            </div>
            <div>
              <dt>Dirección</dt>
              <dd>
                {e.direccion}
                {e.complemento ? `, ${e.complemento}` : ""}
                <br />
                {[e.municipio, e.departamento, e.codigo_postal].filter(Boolean).join(", ")}
              </dd>
            </div>
            <div>
              <dt>Observaciones</dt>
              <dd>{pedido.observaciones || "Sin observaciones"}</dd>
            </div>
          </dl>
        </section>
      </div>

      <section className={s.superficie} aria-labelledby="articulos-pedido">
        <h2 id="articulos-pedido">Artículos ({plural(pedido.cantidad_unidades, "unidad", "unidades")})</h2>
        <p className={s.tenue} style={{ marginBottom: "var(--e-3)" }}>
          Las unidades ya se descontaron del inventario al registrar el pedido. «Stock actual» es informativo para la verificación.
        </p>
        {lineasConProblema.length > 0 && (
          <div className={`${s.alerta} ${s.alertaAviso}`} role="status" style={{ marginBottom: "var(--e-3)" }}>
            <AlertTriangle size={18} aria-hidden />
            <span>{plural(lineasConProblema.length, "variante está inactiva", "variantes están inactivas")} hoy en el catálogo.</span>
          </div>
        )}
        <div className={s.tablaMarco}>
          <table className={`${s.tabla} ${s.tablaResponsiva}`}>
            <caption className="visually-hidden">Artículos del pedido</caption>
            <thead>
              <tr>
                <th scope="col">Producto</th>
                <th scope="col">Variante</th>
                <th scope="col" className={s.num}>Cantidad</th>
                <th scope="col" className={s.num}>Precio unitario</th>
                <th scope="col" className={s.num}>Subtotal</th>
                <th scope="col" className={s.num}>Stock actual</th>
              </tr>
            </thead>
            <tbody>
              {pedido.detalles.map((d) => (
                <tr key={d.id_detalle}>
                  <td data-etiqueta="Producto">
                    <span className={s.celdaPrincipal}>
                      <strong>{d.nombre}</strong>
                      <span>{d.referencia}</span>
                    </span>
                  </td>
                  <td data-etiqueta="Variante">
                    <span className={s.celdaPrincipal}>
                      <span style={{ color: "inherit", fontSize: "inherit" }}>{describirVariante(d)}</span>
                      <span>{d.sku}</span>
                    </span>
                  </td>
                  <td data-etiqueta="Cantidad" className={s.num}>{d.cantidad}</td>
                  <td data-etiqueta="Precio unitario" className={s.num}>{formatoCOP(d.precio_unitario)}</td>
                  <td data-etiqueta="Subtotal" className={s.num}>{formatoCOP(d.subtotal)}</td>
                  <td data-etiqueta="Stock actual" className={s.num}>
                    {d.variante_activa ? d.stock_actual : <Insignia tono="aviso">Inactiva</Insignia>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <dl className={s.datos} style={{ marginTop: "var(--e-4)", maxWidth: 360, marginLeft: "auto" }}>
          <div>
            <dt>Subtotal</dt>
            <dd className={s.num}>{formatoCOP(pedido.subtotal)}</dd>
          </div>
          <div>
            <dt><strong>Total</strong></dt>
            <dd className={s.num}><strong>{formatoCOP(pedido.total)}</strong></dd>
          </div>
        </dl>
        <p className={s.tenue}>Precios históricos: los del momento de la compra.</p>
      </section>

      <Confirmacion
        abierto={solicitado !== null}
        titulo={solicitado === "cancelado" ? `¿Cancelar el pedido #${pedido.id_pedido}?` : `${ACCION_ESTADO[solicitado] ?? ""}`}
        textoConfirmar={solicitado === "cancelado" ? "Sí, cancelar pedido" : ACCION_ESTADO[solicitado]}
        variante={solicitado === "cancelado" ? "peligro" : "primario"}
        cargando={cambio.isPending}
        alConfirmar={() => cambio.mutate(solicitado)}
        alCerrar={() => setSolicitado(null)}
      >
        {solicitado === "cancelado" ? (
          <>
            <p>El pedido pasará a <strong>Cancelado</strong>. Es un estado final: no se podrá reactivar.</p>
            <p>
              Se devolverán al inventario las {plural(pedido.cantidad_unidades, "unidad", "unidades")} del pedido, con un movimiento de entrada por cada
              variante.
            </p>
          </>
        ) : (
          <p>
            El pedido pasará de <strong>{nombreEstado(pedido.estado)}</strong> a <strong>{nombreEstado(solicitado)}</strong>. Quedarás registrado como
            responsable del cambio.
            {solicitado === "confirmado" && " Confirmar no vuelve a descontar inventario."}
          </p>
        )}
        {cambio.isPending && (
          <p className={s.tenue}>
            <CheckCircle2 size={14} aria-hidden /> Aplicando el cambio…
          </p>
        )}
      </Confirmacion>
    </div>
  );
}
