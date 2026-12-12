import Campo from "../../components/ui/Campo";

/**
 * Filtro "desde / hasta" (AAAA-MM-DD, ambos inclusive, hora de Colombia).
 * Las reglas finales (rango máximo, desde <= hasta) las valida el backend.
 */
export default function RangoFechas({ desde, hasta, alCambiar, error }) {
  const invertido = desde && hasta && desde > hasta;
  return (
    <>
      <Campo
        etiqueta="Desde"
        type="date"
        value={desde}
        max={hasta || undefined}
        onChange={(e) => alCambiar({ desde: e.target.value, hasta })}
        error={invertido ? "Debe ser anterior o igual a «Hasta»." : error}
      />
      <Campo etiqueta="Hasta" type="date" value={hasta} min={desde || undefined} onChange={(e) => alCambiar({ desde, hasta: e.target.value })} />
    </>
  );
}
