// Periodo de estadísticas y reportes (API.md §14): desde/hasta AAAA-MM-DD,
// inclusive, hora de Colombia. Sin fechas, el backend usa los últimos 30 días.
// Rango máximo 731 días: lo valida el backend (400 parametro_invalido).
import Campo from "../../components/ui/Campo";
import { hoyEnColombia, restarDias } from "../../utils/format";
import useFiltrosUrl from "./useFiltrosUrl";
import s from "./FiltroPeriodo.module.css";

const ATAJOS = [
  { dias: 7, texto: "7 días" },
  { dias: 30, texto: "30 días" },
  { dias: 90, texto: "90 días" },
  { dias: 365, texto: "12 meses" },
];

export function useRangoUrl() {
  const { leer, actualizar } = useFiltrosUrl();
  const valido = (v) => (/^\d{4}-\d{2}-\d{2}$/.test(v) ? v : "");
  const desde = valido(leer("desde"));
  const hasta = valido(leer("hasta"));
  const rango = { desde: desde || undefined, hasta: hasta || undefined };
  return { desde, hasta, rango, invertido: Boolean(desde && hasta && desde > hasta), actualizar };
}

export default function FiltroPeriodo({ desde, hasta, actualizar, rangoAplicado }) {
  const hoy = hoyEnColombia();
  const atajoActivo = ATAJOS.find((a) =>
    !desde && !hasta ? a.dias === 30 : hasta === hoy && desde === restarDias(hoy, a.dias - 1)
  );
  const invertido = desde && hasta && desde > hasta;
  return (
    <div className={s.periodo}>
      <div className={s.atajos} role="group" aria-label="Periodo rápido">
        {ATAJOS.map((a) => (
          <button
            key={a.dias}
            type="button"
            className={`${s.atajo} ${atajoActivo === a ? s.activo : ""}`}
            aria-pressed={atajoActivo === a}
            onClick={() => actualizar(a.dias === 30 ? { desde: null, hasta: null } : { desde: restarDias(hoy, a.dias - 1), hasta: hoy })}
          >
            Últimos {a.texto}
          </button>
        ))}
      </div>
      <div className={s.fechas}>
        <Campo
          etiqueta="Desde"
          type="date"
          value={desde}
          max={hasta || hoy}
          onChange={(e) => actualizar({ desde: e.target.value })}
          error={invertido ? "Debe ser anterior o igual a «Hasta»." : null}
        />
        <Campo etiqueta="Hasta" type="date" value={hasta} min={desde || undefined} max={hoy} onChange={(e) => actualizar({ hasta: e.target.value })} />
      </div>
      {rangoAplicado && (
        <p className={s.aplicado} aria-live="polite">
          Periodo: {rangoAplicado}
        </p>
      )}
    </div>
  );
}
