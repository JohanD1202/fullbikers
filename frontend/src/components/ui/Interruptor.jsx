import s from "./Interruptor.module.css";

/** Interruptor accesible (checkbox nativo con apariencia de interruptor). */
export default function Interruptor({ etiqueta, marcado, alCambiar, deshabilitado = false, ayuda }) {
  return (
    <label className={s.interruptor}>
      <input type="checkbox" checked={marcado} onChange={(e) => alCambiar(e.target.checked)} disabled={deshabilitado} />
      <span className={s.pista} aria-hidden />
      <span>
        {etiqueta}
        {ayuda && <small className={s.ayuda}>{ayuda}</small>}
      </span>
    </label>
  );
}
