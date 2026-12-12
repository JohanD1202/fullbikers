import { useState } from "react";

import s from "./Graficos.module.css";

/**
 * Contenedor de un gráfico: título, subtítulo, botón "Ver tabla" (alternativa
 * accesible con los mismos datos) y estado vacío.
 * columnas: [{titulo, valor: (fila) => texto, num?: true}]
 */
export default function TarjetaGrafico({ titulo, subtitulo, filas = [], columnas, vacio, textoVacio = "Sin datos en el periodo.", children, className = "" }) {
  const [tabla, setTabla] = useState(false);
  const idTitulo = `g-${titulo.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <section className={`${s.tarjeta} ${className}`} aria-labelledby={idTitulo}>
      <div className={s.cabecera}>
        <div>
          <h2 id={idTitulo} className={s.titulo}>
            {titulo}
          </h2>
          {subtitulo && <p className={s.subtitulo}>{subtitulo}</p>}
        </div>
        {!vacio && columnas && (
          <button type="button" className={s.alternar} aria-pressed={tabla} onClick={() => setTabla((t) => !t)}>
            {tabla ? "Ver gráfico" : "Ver tabla"}
          </button>
        )}
      </div>
      {vacio ? (
        <p className={s.vacio}>{textoVacio}</p>
      ) : tabla ? (
        <div className={s.marcoTabla}>
          <table className={s.tabla}>
            <caption className="visually-hidden">{titulo}</caption>
            <thead>
              <tr>
                {columnas.map((c) => (
                  <th key={c.titulo} scope="col" className={c.num ? s.num : undefined}>
                    {c.titulo}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filas.map((f, i) => (
                <tr key={i}>
                  {columnas.map((c) => (
                    <td key={c.titulo} className={c.num ? s.num : undefined}>
                      {c.valor(f)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        children
      )}
    </section>
  );
}
