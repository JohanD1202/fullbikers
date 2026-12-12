// Formatos de presentación (backend/API.md §1).

const pesos = new Intl.NumberFormat("es-CO", {
  style: "currency",
  currency: "COP",
  maximumFractionDigits: 0,
});

/** "450000.00" -> "$ 450.000". La API envía el dinero como cadena decimal. */
export function formatoCOP(valor) {
  if (valor === null || valor === undefined || valor === "") return "";
  return pesos.format(Number(valor));
}

const fechaLarga = new Intl.DateTimeFormat("es-CO", {
  timeZone: "America/Bogota",
  dateStyle: "long",
  timeStyle: "short",
});

/** Fecha ISO 8601 (UTC) mostrada en hora de Colombia. */
export function formatoFecha(iso) {
  if (!iso) return "";
  const fecha = new Date(iso);
  return Number.isNaN(fecha.getTime()) ? "" : fechaLarga.format(fecha);
}

/** Descripción legible de una variante: "M / Negro mate". */
export function describirVariante(v) {
  const partes = [v.talla, v.color, v.compatibilidad].filter(Boolean);
  return partes.length ? partes.join(" / ") : "Única";
}

export function plural(n, singular, pluralTexto = `${singular}s`) {
  return `${n} ${n === 1 ? singular : pluralTexto}`;
}

const DIA_MES_ANIO = { day: "numeric", month: "short", year: "numeric" };
const fechaCorta = new Intl.DateTimeFormat("es-CO", { timeZone: "America/Bogota", ...DIA_MES_ANIO });
const diaCalendario = new Intl.DateTimeFormat("es-CO", { timeZone: "UTC", ...DIA_MES_ANIO });
const fechaHoraCorta = new Intl.DateTimeFormat("es-CO", { timeZone: "America/Bogota", dateStyle: "short", timeStyle: "short" });
const enteros = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 });

/** "2026-12-05T15:30:00+00:00" -> "5 de dic de 2026" (hora de Colombia). */
export function formatoFechaCorta(iso) {
  if (!iso) return "";
  const fecha = new Date(iso);
  return Number.isNaN(fecha.getTime()) ? "" : fechaCorta.format(fecha);
}

/** Fecha y hora compactas para tablas. */
export function formatoFechaHora(iso) {
  if (!iso) return "";
  const fecha = new Date(iso);
  return Number.isNaN(fecha.getTime()) ? "" : fechaHoraCorta.format(fecha);
}

/** Día del calendario "AAAA-MM-DD" (sin hora) -> "5 de dic de 2026", sin desplazar por zona horaria. */
export function formatoDia(dia) {
  if (!dia || !/^\d{4}-\d{2}-\d{2}$/.test(dia)) return dia ?? "";
  const [a, m, d] = dia.split("-").map(Number);
  return diaCalendario.format(new Date(Date.UTC(a, m - 1, d)));
}

/** 1234567 -> "1.234.567". */
export function formatoEntero(n) {
  return n === null || n === undefined || n === "" ? "" : enteros.format(Number(n));
}

/** Pesos abreviados para ejes: 1.250.000 -> "$1,3 M". */
export function formatoCOPCorto(valor) {
  const n = Number(valor);
  if (!Number.isFinite(n)) return "";
  if (Math.abs(n) >= 1_000_000) return `$${(n / 1_000_000).toLocaleString("es-CO", { maximumFractionDigits: 1 })} M`;
  if (Math.abs(n) >= 1_000) return `$${(n / 1_000).toLocaleString("es-CO", { maximumFractionDigits: 0 })} mil`;
  return `$${n.toLocaleString("es-CO", { maximumFractionDigits: 0 })}`;
}

/** Fecha de hoy en Colombia como "AAAA-MM-DD" (para filtros de fecha). */
export function hoyEnColombia(ahora = new Date()) {
  const partes = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Bogota", year: "numeric", month: "2-digit", day: "2-digit" }).format(ahora);
  return partes;
}

/** Resta días a "AAAA-MM-DD". */
export function restarDias(dia, n) {
  const [a, m, d] = dia.split("-").map(Number);
  const fecha = new Date(Date.UTC(a, m - 1, d - n));
  return fecha.toISOString().slice(0, 10);
}

/** "AAAA-MM-DD" -> "13 nov" (ejes); con mes=true -> "nov 2026". */
export function formatoDiaCorto(dia, { mes = false } = {}) {
  if (!dia || !/^\d{4}-\d{2}-\d{2}$/.test(dia)) return dia ?? "";
  const [a, m, d] = dia.split("-").map(Number);
  const opciones = mes ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" };
  return new Intl.DateTimeFormat("es-CO", { timeZone: "UTC", ...opciones }).format(new Date(Date.UTC(a, m - 1, d))).replace(/ de /g, " ").replace(".", "");
}
