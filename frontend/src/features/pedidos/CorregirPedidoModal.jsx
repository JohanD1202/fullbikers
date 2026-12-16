// Corrección de la entrega de un pedido pendiente o confirmado (API.md §13):
// solo la dirección (una activa del cliente) y las observaciones. Estado,
// importes y artículos no se tocan. La API registra responsable y fecha.
import { useMutation } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";

import { gestionPedidosApi } from "../../api/endpoints";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Modal from "../../components/ui/Modal";
import Seleccion from "../../components/ui/Seleccion";
import useFormulario from "../../hooks/useFormulario";
import { textoOpcional } from "../../utils/validacion";
import s from "../panel/Panel.module.css";

const CONSERVAR = "";
const textoEntrega = (d) => [d.direccion, d.complemento, d.municipio, d.departamento].filter(Boolean).join(", ");

const validar = (v) => ({ observaciones: textoOpcional(v.observaciones, "Las observaciones", 1000) });

export default function CorregirPedidoModal({ pedido, alCerrar, alGuardar, alConflicto }) {
  const form = useFormulario({ id_direccion: CONSERVAR, observaciones: pedido.observaciones ?? "" }, validar);
  const direcciones = pedido.direcciones_cliente ?? [];

  const guardar = useMutation({
    mutationFn: (cambios) => gestionPedidosApi.corregir(pedido.id_pedido, cambios),
    onSuccess: ({ pedido: actualizado }) => alGuardar(actualizado),
    onError: (e) => (e.status === 409 ? alConflicto(e.message) : form.aplicarErrorApi(e)),
  });

  const enviar = (e) => {
    e.preventDefault();
    form.setErrorGeneral(null);
    if (guardar.isPending || !form.validarTodo()) return;
    const cambios = {};
    if (form.valores.id_direccion !== CONSERVAR) cambios.id_direccion = Number(form.valores.id_direccion);
    const observaciones = form.valores.observaciones.trim() || null;
    if (observaciones !== (pedido.observaciones ?? null)) cambios.observaciones = observaciones;
    if (Object.keys(cambios).length) guardar.mutate(cambios);
    else alCerrar();
  };
  const cerrar = () => !guardar.isPending && alCerrar();

  return (
    <Modal abierto alCerrar={cerrar} titulo={`Corregir la entrega del pedido #${pedido.id_pedido}`} ancho="600px">
      <form className={s.formulario} onSubmit={enviar} noValidate>
        {form.errorGeneral && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {form.errorGeneral}
          </div>
        )}
        <Seleccion
          etiqueta="Dirección de entrega"
          value={form.valores.id_direccion}
          onChange={(e) => form.cambiar("id_direccion", e.target.value)}
          error={form.errores.id_direccion}
          ayuda="Solo direcciones activas del cliente."
          opciones={[
            { valor: CONSERVAR, texto: `Conservar: ${textoEntrega(pedido.entrega)}` },
            ...direcciones.map((d) => ({ valor: String(d.id_direccion), texto: textoEntrega(d) })),
          ]}
        />
        <Campo etiqueta="Observaciones" multilinea rows={4} maxLength={1000} contador={1000} {...form.campo("observaciones")} />
        <p className={s.tenue}>El estado, los artículos y los importes no cambian. Quedarás registrado como responsable del cambio.</p>
        <div className={s.botones}>
          <Boton variante="fantasma" type="button" onClick={cerrar} disabled={guardar.isPending}>
            Cancelar
          </Boton>
          <Boton type="submit" cargando={guardar.isPending}>
            Guardar corrección
          </Boton>
        </div>
      </form>
    </Modal>
  );
}
