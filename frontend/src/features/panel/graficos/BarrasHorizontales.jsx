import s from "./Graficos.module.css";

/**
 * Barras horizontales de una sola serie (magnitud). Cada barra lleva su valor
 * escrito al final; el globo (hover o foco) amplía el detalle.
 * datos: [{clave, etiqueta, sub?, valor: number, texto: string, detalle?: string}]
 */
export default function BarrasHorizontales({ datos, etiqueta }) {
  const maximo = Math.max(...datos.map((d) => d.valor), 0);
  return (
    <ul className={s.barras} aria-label={etiqueta}>
      {datos.map((d) => {
        const ancho = maximo > 0 ? (d.valor / maximo) * 100 : 0;
        return (
          <li key={d.clave} className={s.fila} tabIndex={0} aria-label={`${d.etiqueta}: ${d.texto}${d.detalle ? `. ${d.detalle}` : ""}`}>
            <span className={s.etiqueta} aria-hidden>
              {d.etiqueta}
              {d.sub && <small>{d.sub}</small>}
            </span>
            <span className={s.valor} aria-hidden>
              {d.texto}
            </span>
            <span className={s.pista} aria-hidden>
              <span className={s.barra} style={{ width: `${ancho}%`, display: "block", minWidth: d.valor > 0 ? 3 : 0 }} />
            </span>
            {d.detalle && (
              <span className={s.globo} aria-hidden>
                <strong>{d.etiqueta}</strong>
                {d.detalle}
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
