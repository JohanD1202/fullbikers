import s from "./Panel.module.css";

/** Título de una página del panel, descripción breve y acciones principales. */
export default function EncabezadoPanel({ titulo, children, acciones }) {
  return (
    <header className={s.cabecera}>
      <div className={s.cabeceraTexto}>
        <h1 className={s.titulo}>{titulo}</h1>
        {children && <p className={s.descripcion}>{children}</p>}
      </div>
      {acciones && <div className={s.acciones}>{acciones}</div>}
    </header>
  );
}
