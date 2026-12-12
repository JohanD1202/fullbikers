import s from "./Insignia.module.css";

/**
 * Etiqueta breve de estado. El tono acompaña al texto, nunca lo sustituye
 * (el significado no depende solo del color).
 * tono: neutro | info | aviso | exito | peligro
 */
export default function Insignia({ tono = "neutro", icono: Icono, children, className = "" }) {
  return (
    <span className={`${s.insignia} ${s[tono] ?? ""} ${className}`}>
      {Icono && <Icono size={13} aria-hidden />}
      {children}
    </span>
  );
}
