// Línea de una sola serie en SVG (sin dependencias). Línea de 2 px en --dato
// con área tenue, rejilla recesiva, eje Y en COP abreviado, cruz + globo al
// pasar el cursor o con las flechas del teclado.
import { useEffect, useRef, useState } from "react";

import s from "./Graficos.module.css";

const MARGEN = { arriba: 14, derecha: 14, abajo: 28, izquierda: 62 };

/** Paso "bonito" (1, 2, 2.5, 5 × 10^n) para la escala del eje Y. */
export function pasoBonito(valor) {
  if (!(valor > 0)) return 1;
  const exp = Math.floor(Math.log10(valor));
  const f = valor / 10 ** exp;
  const nf = f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10;
  return nf * 10 ** exp;
}

function useAncho(ref, inicial = 640) {
  const [ancho, setAncho] = useState(inicial);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(([e]) => setAncho(Math.max(260, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return ancho;
}

/**
 * puntos: [{clave, etiqueta (eje X), valor: number, texto, detalle?}]
 * formatoEje: (n) => texto del eje Y.
 */
export default function GraficoLinea({ puntos, formatoEje, etiqueta, alto = 240 }) {
  const ref = useRef(null);
  const ancho = useAncho(ref);
  const [activo, setActivo] = useState(null);

  const n = puntos.length;
  const anchoUtil = ancho - MARGEN.izquierda - MARGEN.derecha;
  const altoUtil = alto - MARGEN.arriba - MARGEN.abajo;
  const paso = pasoBonito(Math.max(...puntos.map((p) => p.valor), 0) / 4);
  const yMax = paso * 4;
  const x = (i) => MARGEN.izquierda + (n === 1 ? anchoUtil / 2 : (i / (n - 1)) * anchoUtil);
  const y = (v) => MARGEN.arriba + altoUtil - (v / yMax) * altoUtil;

  const linea = puntos.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.valor).toFixed(1)}`).join(" ");
  const area = n > 1 ? `${linea} L${x(n - 1).toFixed(1)},${y(0)} L${x(0).toFixed(1)},${y(0)} Z` : "";

  // Hasta 6 etiquetas en X, repartidas; siempre la primera y la última.
  const cada = Math.max(1, Math.ceil(n / 6));
  const indicesX = puntos.map((_, i) => i).filter((i) => i % cada === 0 || i === n - 1).filter((i, k, arr) => i === n - 1 || arr[k + 1] - i >= cada * 0.6);

  const alMover = (e) => {
    const caja = e.currentTarget.getBoundingClientRect();
    const mx = ((e.clientX - caja.left) / caja.width) * ancho;
    const i = n === 1 ? 0 : Math.round(((mx - MARGEN.izquierda) / anchoUtil) * (n - 1));
    setActivo(Math.min(n - 1, Math.max(0, i)));
  };
  const alTeclear = (e) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      const delta = e.key === "ArrowRight" ? 1 : -1;
      setActivo((a) => Math.min(n - 1, Math.max(0, (a ?? (delta > 0 ? -1 : n)) + delta)));
    } else if (e.key === "Home") setActivo(0);
    else if (e.key === "End") setActivo(n - 1);
    else if (e.key === "Escape") setActivo(null);
  };

  const p = activo !== null ? puntos[activo] : null;
  const izquierdaGlobo = p ? Math.min(Math.max(x(activo) - 80, 0), ancho - 170) : 0;

  return (
    <div
      ref={ref}
      className={s.lienzo}
      tabIndex={0}
      role="group"
      aria-label={`${etiqueta}. Use las flechas izquierda y derecha para recorrer los ${n} periodos.`}
      onKeyDown={alTeclear}
      onBlur={() => setActivo(null)}
    >
      <svg width={ancho} height={alto} viewBox={`0 0 ${ancho} ${alto}`} aria-hidden onPointerMove={alMover} onPointerLeave={() => setActivo(null)}>
        {[0, 1, 2, 3, 4].map((k) => (
          <g key={k}>
            <line x1={MARGEN.izquierda} x2={ancho - MARGEN.derecha} y1={y(paso * k)} y2={y(paso * k)} stroke="var(--neblina-2)" strokeWidth="1" />
            <text className={s.textoEje} x={MARGEN.izquierda - 8} y={y(paso * k)} dy="0.32em" textAnchor="end">
              {formatoEje(paso * k)}
            </text>
          </g>
        ))}
        {indicesX.map((i) => (
          <text key={i} className={s.textoEje} x={x(i)} y={alto - 8} textAnchor={n === 1 ? "middle" : i === 0 ? "start" : i === n - 1 ? "end" : "middle"}>
            {puntos[i].etiqueta}
          </text>
        ))}
        {area && <path d={area} fill="var(--dato-suave)" opacity="0.7" />}
        <path d={linea} fill="none" stroke="var(--dato)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        {n === 1 && <circle cx={x(0)} cy={y(puntos[0].valor)} r="4" fill="var(--dato)" stroke="var(--papel)" strokeWidth="2" />}
        {p && (
          <g>
            <line x1={x(activo)} x2={x(activo)} y1={MARGEN.arriba} y2={y(0)} stroke="var(--musgo)" strokeWidth="1" strokeDasharray="3 3" />
            <circle cx={x(activo)} cy={y(p.valor)} r="5" fill="var(--dato)" stroke="var(--papel)" strokeWidth="2" />
          </g>
        )}
        <rect x={MARGEN.izquierda - 10} y={0} width={anchoUtil + 20} height={alto} fill="transparent" />
      </svg>
      {p && (
        <div className={s.globoLinea} style={{ left: izquierdaGlobo }} role="status">
          <strong>{p.texto}</strong>
          {p.etiquetaLarga ?? p.etiqueta}
          {p.detalle && (
            <>
              <br />
              {p.detalle}
            </>
          )}
        </div>
      )}
    </div>
  );
}
