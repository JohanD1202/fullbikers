import { useId } from "react";
import { ChevronDown } from "lucide-react";

import s from "./Seleccion.module.css";

/**
 * Lista desplegable con la etiqueta flotante de <Campo> (siempre arriba,
 * porque un <select> siempre muestra una opción).
 * opciones: [{valor, texto}]
 */
export default function Seleccion({ etiqueta, opciones, error, ayuda, className = "", ...props }) {
  const id = useId();
  const descripcion = [error ? `${id}-error` : null, ayuda ? `${id}-ayuda` : null].filter(Boolean).join(" ") || undefined;
  return (
    <div className={`${s.campo} ${error ? s.conError : ""} ${className}`}>
      <div className={s.marco}>
        <select id={id} className={s.control} aria-invalid={error ? true : undefined} aria-describedby={descripcion} {...props}>
          {opciones.map((o) => (
            <option key={String(o.valor)} value={o.valor} disabled={o.deshabilitada}>
              {o.texto}
            </option>
          ))}
        </select>
        <label htmlFor={id} className={s.etiqueta}>
          {etiqueta}
          {props.required && <span aria-hidden> *</span>}
        </label>
        <ChevronDown size={18} className={s.flecha} aria-hidden />
      </div>
      <div className={s.pie}>
        {error ? (
          <p id={`${id}-error`} className={s.error}>
            {error}
          </p>
        ) : ayuda ? (
          <p id={`${id}-ayuda`} className={s.ayuda}>
            {ayuda}
          </p>
        ) : null}
      </div>
    </div>
  );
}
