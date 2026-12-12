// RF-27: crear o editar una variante (API.md §11.3). El stock NO se edita
// aquí: al crear se admite "stock inicial" (queda como entrada en el kárdex);
// después, solo con movimientos de inventario.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";

import { adminCatalogoApi } from "../../api/endpoints";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Modal from "../../components/ui/Modal";
import { useAvisos } from "../../components/ui/Avisos";
import useFormulario from "../../hooks/useFormulario";
import { STOCK_MAXIMO, codigo, entero, textoOpcional } from "../../utils/validacion";
import { refrescarCatalogo } from "./catalogo";
import s from "../panel/Panel.module.css";

export function validarVariante(v, conStockInicial) {
  return {
    talla: textoOpcional(v.talla, "La talla", 20),
    color: textoOpcional(v.color, "El color", 40),
    compatibilidad: textoOpcional(v.compatibilidad, "La compatibilidad", 150),
    sku: codigo(v.sku, "El SKU", 60),
    stock_minimo: entero(v.stock_minimo, "El stock mínimo", 0, STOCK_MAXIMO),
    stock_inicial: conStockInicial ? entero(v.stock_inicial, "El stock inicial", 0, STOCK_MAXIMO) : null,
  };
}

/** Convierte los valores del formulario al cuerpo que espera la API. */
export function cuerpoVariante(v, conStockInicial) {
  const cuerpo = {
    talla: v.talla.trim() || null,
    color: v.color.trim() || null,
    compatibilidad: v.compatibilidad.trim() || null,
    sku: v.sku.trim().toUpperCase(),
  };
  if (String(v.stock_minimo).trim() !== "") cuerpo.stock_minimo = Number(v.stock_minimo);
  if (conStockInicial && String(v.stock_inicial).trim() !== "") cuerpo.stock_inicial = Number(v.stock_inicial);
  return cuerpo;
}

/** Mensajes de conflicto del backend que corresponden a un campo. */
export function errorDeConflicto(error) {
  if (error.codigo === "sku_duplicado") return { sku: error.message };
  if (error.codigo === "variante_duplicada") return { talla: error.message };
  return null;
}

export default function VarianteModal({ producto, variante, alCerrar }) {
  const nueva = !variante;
  const inicial = {
    talla: variante?.talla ?? "",
    color: variante?.color ?? "",
    compatibilidad: variante?.compatibilidad ?? "",
    sku: variante?.sku ?? "",
    stock_minimo: variante ? String(variante.stock_minimo) : "5",
    stock_inicial: "0",
  };
  const form = useFormulario(inicial, (v) => validarVariante(v, nueva));
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();

  const guardar = useMutation({
    mutationFn: () => {
      const cuerpo = cuerpoVariante(form.valores, nueva);
      if (nueva) return adminCatalogoApi.crearVariante(producto.id_producto, cuerpo);
      // PATCH solo con lo que cambió.
      const cambios = Object.fromEntries(
        Object.entries(cuerpo).filter(([campo, valor]) => (valor ?? "") !== (campo === "stock_minimo" ? Number(inicial.stock_minimo) : inicial[campo] ?? ""))
      );
      return adminCatalogoApi.actualizarVariante(variante.id_variante, cambios);
    },
    onSuccess: ({ variante: guardada }) => {
      refrescarCatalogo(clienteQuery, producto.id_producto);
      avisar(nueva ? `Variante ${guardada.sku} creada.` : `Variante ${guardada.sku} actualizada.`);
      alCerrar();
    },
    onError: (e) => {
      const porCampo = errorDeConflicto(e);
      if (porCampo) form.setErrores(porCampo);
      else form.aplicarErrorApi(e);
    },
  });

  const enviar = (e) => {
    e.preventDefault();
    form.setErrorGeneral(null);
    if (guardar.isPending || !form.validarTodo()) return;
    guardar.mutate();
  };
  const cerrar = () => !guardar.isPending && alCerrar();

  return (
    <Modal abierto alCerrar={cerrar} titulo={nueva ? `Nueva variante de «${producto.nombre}»` : `Editar variante ${variante.sku}`}>
      <form className={s.formulario} onSubmit={enviar} noValidate>
        {form.errorGeneral && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {form.errorGeneral}
          </div>
        )}
        <div className={s.dos}>
          <Campo etiqueta="Talla" maxLength={20} {...form.campo("talla")} />
          <Campo etiqueta="Color" maxLength={40} {...form.campo("color")} />
        </div>
        <Campo etiqueta="Compatibilidad" maxLength={150} ayuda="Opcional. Ej.: motos de 150 a 250 cc" {...form.campo("compatibilidad")} />
        <Campo etiqueta="SKU" required maxLength={60} ayuda="Se guarda en MAYÚSCULAS: letras, números y . _ / -" {...form.campo("sku")} />
        <div className={s.dos}>
          <Campo etiqueta="Stock mínimo" type="number" inputMode="numeric" min={0} max={STOCK_MAXIMO} ayuda="Umbral de stock bajo" {...form.campo("stock_minimo")} />
          {nueva ? (
            <Campo
              etiqueta="Stock inicial"
              type="number"
              inputMode="numeric"
              min={0}
              max={STOCK_MAXIMO}
              ayuda="Se registra como entrada en el kárdex"
              {...form.campo("stock_inicial")}
            />
          ) : (
            <p className={s.tenue} style={{ alignSelf: "center" }}>
              Stock actual: <strong>{variante.stock}</strong>. Para cambiarlo, registra un movimiento de inventario.
            </p>
          )}
        </div>
        <div className={s.botones}>
          <Boton variante="fantasma" type="button" onClick={cerrar} disabled={guardar.isPending}>
            Cancelar
          </Boton>
          <Boton type="submit" cargando={guardar.isPending}>
            {nueva ? "Crear variante" : "Guardar cambios"}
          </Boton>
        </div>
      </form>
    </Modal>
  );
}
