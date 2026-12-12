// RF-29/RF-30: registrar entrada, salida o ajuste (API.md §12).
// - Entrada y salida: cantidad positiva. Ajuste (solo administrador): diferencia
//   con signo, distinta de 0.
// - El frontend NO calcula el stock: muestra el resultado que devuelve la API
//   (stock_anterior -> stock_nuevo) y vuelve a cargar las existencias.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";

import { inventarioApi } from "../../api/endpoints";
import { useAuth } from "../../auth/AuthContext";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Modal from "../../components/ui/Modal";
import Seleccion from "../../components/ui/Seleccion";
import { useAvisos } from "../../components/ui/Avisos";
import useFormulario from "../../hooks/useFormulario";
import { TIPOS_MOVIMIENTO } from "../../utils/estados";
import { describirVariante } from "../../utils/format";
import { esAdministrador } from "../../utils/roles";
import { cantidadMovimiento, soloErrores, textoObligatorio } from "../../utils/validacion";
import s from "../panel/Panel.module.css";

function validar(v) {
  return {
    cantidad: cantidadMovimiento(v.cantidad, v.tipo),
    motivo: textoObligatorio(v.motivo, "El motivo", 255),
  };
}

export default function MovimientoModal({ variante, tipoInicial = "entrada", alCerrar }) {
  const { usuario } = useAuth();
  const admin = esAdministrador(usuario);
  const { avisar } = useAvisos();
  const clienteQuery = useQueryClient();
  const form = useFormulario({ tipo: admin || tipoInicial !== "ajuste" ? tipoInicial : "entrada", cantidad: "", motivo: "" }, validar);

  const tipos = Object.entries(TIPOS_MOVIMIENTO)
    .filter(([tipo]) => admin || tipo !== "ajuste")
    .map(([valor, texto]) => ({ valor, texto }));

  const registro = useMutation({
    mutationFn: () =>
      inventarioApi.registrarMovimiento({
        id_variante: variante.id_variante,
        tipo: form.valores.tipo,
        cantidad: Number(form.valores.cantidad),
        motivo: form.valores.motivo.trim(),
      }),
    onSuccess: ({ movimiento }) => {
      clienteQuery.invalidateQueries({ queryKey: ["inventario"] });
      clienteQuery.invalidateQueries({ queryKey: ["admin-producto"] });
      avisar(
        `${TIPOS_MOVIMIENTO[movimiento.tipo]} registrada en ${movimiento.sku}: stock ${movimiento.stock_anterior} → ${movimiento.stock_nuevo}.`
      );
      alCerrar();
    },
    onError: (error) => {
      if (error.codigo === "stock_insuficiente") {
        // El stock disponible va en el mensaje de error: <Campo> muestra error o ayuda, no ambos.
        const disponible = error.detalles?.stock_disponible;
        form.setErrores({ cantidad: disponible !== undefined ? `${error.message} Stock disponible según el servidor: ${disponible}.` : error.message });
        return;
      }
      form.aplicarErrorApi(error);
    },
  });

  const enviar = (e) => {
    e.preventDefault();
    form.setErrorGeneral(null);
    if (registro.isPending || !form.validarTodo()) return;
    registro.mutate();
  };

  const tipo = form.valores.tipo;
  const cerrar = () => !registro.isPending && alCerrar();

  return (
    <Modal abierto alCerrar={cerrar} titulo="Registrar movimiento de inventario">
      <form id="form-movimiento" className={s.formulario} onSubmit={enviar} noValidate>
        <dl className={s.datos} style={{ marginBottom: "var(--e-4)" }}>
          <div>
            <dt>Producto</dt>
            <dd>{variante.nombre}</dd>
          </div>
          <div>
            <dt>Variante</dt>
            <dd>
              {describirVariante(variante)} · {variante.sku}
            </dd>
          </div>
          <div>
            <dt>Stock actual</dt>
            <dd className="numero">
              {variante.stock} (mínimo {variante.stock_minimo})
            </dd>
          </div>
        </dl>
        {form.errorGeneral && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {form.errorGeneral}
          </div>
        )}
        <Seleccion
          etiqueta="Tipo de movimiento"
          required
          value={tipo}
          onChange={(e) => form.cambiar("tipo", e.target.value)}
          opciones={tipos}
          ayuda={
            tipo === "entrada"
              ? "Suma unidades (compra a proveedor, devolución…)."
              : tipo === "salida"
                ? "Resta unidades (daño, uso interno…). No puede dejar el stock en negativo."
                : "Corrección por conteo físico: positivo suma, negativo resta."
          }
        />
        <Campo
          etiqueta={tipo === "ajuste" ? "Diferencia (+ suma / − resta)" : "Cantidad"}
          type="number"
          inputMode="numeric"
          step={1}
          min={tipo === "ajuste" ? -1000000 : 1}
          max={1000000}
          required
          {...form.campo("cantidad")}
        />
        <Campo etiqueta="Motivo" required maxLength={255} contador={255} {...form.campo("motivo")} />
        {Object.keys(soloErrores(form.errores)).length === 0 && !admin && (
          <p className={s.tenue}>Los ajustes por conteo los registra el administrador.</p>
        )}
      </form>
      <div className={s.botones}>
        <Boton variante="fantasma" onClick={cerrar} disabled={registro.isPending}>
          Cancelar
        </Boton>
        <Boton type="submit" form="form-movimiento" cargando={registro.isPending}>
          Registrar {TIPOS_MOVIMIENTO[tipo]?.toLowerCase()}
        </Boton>
      </div>
    </Modal>
  );
}
