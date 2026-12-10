// Sección 2: las 10 fallas que más se repiten, dónde y cuándo ocurren,
// la probabilidad de que vuelvan la próxima semana y la validación del modelo.
import { seccion, numero, texto } from "../../viz/secciones/comun.js";

const ESTILOS = new URL(`./fallas.css${new URL(import.meta.url).search}`, import.meta.url).href;
// flechas dibujadas, del mismo trazo, en lugar de caracteres de texto
const flecha = (d) => `<svg class="fallas__flecha" viewBox="0 0 16 16" aria-hidden="true"><path d="${d}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const TENDENCIA = {
  creciente: { flecha: flecha("M8 13V3M3.5 7.5 8 3l4.5 4.5"), texto: "Sube" },
  decreciente: { flecha: flecha("M8 3v10M3.5 8.5 8 13l4.5-4.5"), texto: "Baja" },
  estable: { flecha: flecha("M3 8h10M8.5 3.5 13 8l-4.5 4.5"), texto: "Estable" },
};

function cargarEstilos() {
  if (document.querySelector(`link[href="${ESTILOS}"]`)) return;
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = ESTILOS;
  document.head.append(link);
}

const semanaCorta = (s) => `semana ${Number(String(s).split("_")[1])}`;
// «PUERTAS, CERRADURAS Y ACCESOS» → «Puertas, cerraduras y accesos»; las siglas (SIR, MIN) quedan igual
function clase(valor) {
  const c = String(valor ?? "").trim();
  if (!c || c === "SIN_CLASE") return "Sin clase";
  if (/^[A-ZÑ]{2,4}$/.test(c)) return c;
  return c.charAt(0) + c.slice(1).toLowerCase();
}
// las fallas genéricas ya llevan su clase en el nombre («Infraestructura: fisuras»)
function subtitulo(f) {
  const c = clase(f.clase_elemento);
  if (String(f.falla).toLowerCase().endsWith(c.toLowerCase())) return "";
  return `<span class="fallas__clase">${texto(c)}</span>`;
}
// «06-09» → «6:00 a 9:00», hora de Quito; sin «h» suelta que se confunda con horas de duración
function horario(franja) {
  const [desde, hasta] = String(franja).split("-").map(Number);
  return Number.isFinite(desde) && Number.isFinite(hasta) ? `${desde}:00 a ${hasta}:00` : String(franja);
}
const porcentaje = (p) => (p == null ? "—" : `${numero(p * 100)} %`);

function miniSerie(serie) {
  const max = Math.max(1, ...serie.map((s) => s.n));
  // cada barra muestra su cantidad al pasar el cursor o al tocarla
  const barras = serie.map((s) => {
    const semana = Number(String(s.semana).split("_")[1]);
    return `<span class="mini-serie__col${s.n && s.n === max ? " mini-serie__col--pico" : ""}" tabindex="0" role="img" aria-label="${semanaCorta(s.semana)}: ${numero(s.n)} avisos">
      <span class="mini-serie__dato" aria-hidden="true">Sem. ${semana}: ${numero(s.n)} avisos</span>
      <span class="mini-serie__barra" style="height:${Math.max(6, (s.n / max) * 100)}%"></span>
      <span class="mini-serie__sem" aria-hidden="true">${semana}</span>
    </span>`;
  }).join("");
  return `<span class="mini-serie">${barras}</span>`;
}

// la probabilidad dicha en palabras, para quien no lee porcentajes
function chance(p) {
  if (p == null) return "";
  return p >= 0.85 ? "Casi seguro" : p >= 0.6 ? "Probable" : p >= 0.4 ? "Puede que sí" : "Poco probable";
}

// «ESTACIÓN EL LABRADOR» → «Estación El Labrador», como en el resto de la página
const MENORES = new Set(["y", "de", "del", "la", "las", "los", "el"]);
const nombrePropio = (t) => String(t ?? "").toLowerCase().replace(/\p{L}+/gu, (w, i) => (i > 0 && MENORES.has(w) ? w : w[0].toUpperCase() + w.slice(1)));

// Qué cuentan las descripciones: los tipos de problema más repetidos y los últimos avisos tal como se escribieron
function detalle(f) {
  const tipos = f.detalles ?? [];
  const ejemplos = f.ejemplos ?? [];
  if (!tipos.length && !ejemplos.length) return "";
  const lista = tipos.length ? `<ul class="fallas__tipos">${tipos.map((d) =>
    `<li><span>${texto(d.detalle)}</span><strong>${numero(d.n)}</strong></li>`).join("")}</ul>` : "";
  const citas = ejemplos.length ? `<p class="fallas__ejemplos-titulo">Últimos avisos</p><ul class="fallas__ejemplos">${ejemplos.map((e) =>
    `<li>${texto(e)}</li>`).join("")}</ul>` : "";
  return `<details class="fallas__detalle"><summary>${tipos.length ? `${numero(tipos.length)} ${tipos.length === 1 ? "tipo" : "tipos"} de problema` : "Ver la descripción"}</summary>${lista}${citas}</details>`;
}

function fila(f, i) {
  const lugar = f.por_ubicacion?.[0];
  const pico = [...(f.por_franja_horaria ?? [])].sort((a, b) => b.n - a.n)[0];
  const t = TENDENCIA[f.tendencia] ?? TENDENCIA.estable;
  const donde = [lugar && `Más en ${texto(nombrePropio(lugar.ubicacion))}`, pico && `sobre todo de ${texto(horario(pico.franja))}`].filter(Boolean).join(", ");
  return `<tr>
    <td class="fallas__rango">${i + 1}</td>
    <th scope="row"><span class="fallas__nombre">${texto(f.falla)}</span>${subtitulo(f)}${donde ? `<span class="fallas__donde">${donde}</span>` : ""}${detalle(f)}</th>
    <td data-etiqueta="Avisos"><div class="fallas__avisos"><span class="fallas__n">${numero(f.n)}</span>${miniSerie(f.serie ?? [])}</div></td>
    <td data-etiqueta="Tendencia" class="fallas__tendencia fallas__tendencia--${texto(f.tendencia)}"><div>${t.flecha} ${t.texto}</div></td>
    ${[0, 1].map((i) => {
      const p = f.prediccion?.[i]?.p_ocurrencia;
      return `<td data-etiqueta="Semana ${i + 1}" class="fallas__p"><div><strong>${porcentaje(p)}</strong><span>${chance(p)}</span></div></td>`;
    }).join("")}
  </tr>`;
}

function validacion(b) {
  if (b?.brier == null || b?.brier_base == null) {
    return `<div class="estado"><strong>Sin validación</strong><span>Hacen falta al menos tres semanas de datos para poner a prueba la predicción.</span></div>`;
  }
  const horizontes = [b, b.segunda_semana];
  const resumen = horizontes.map((m, i) => `<tr><th scope="row">Semana ${i + 1}</th>${
    m?.brier == null ? '<td colspan="3">Historial insuficiente</td>' :
    `<td>${numero(m.pronosticos)}</td><td>${numero(m.brier, 4)}</td><td>${numero(m.brier_base, 4)}</td>`
  }</tr>`).join("");
  const filas = horizontes.flatMap((m, i) => (m?.cortes ?? []).map((c) =>
    `<tr><th scope="row">${texto(c.fecha)}</th><td>${i + 1}</td><td>${numero(c.pronosticos)}</td><td>${numero(c.brier, 4)}</td><td>${numero(c.brier_base, 4)}</td><td>${porcentaje(c.aciertos)}</td><td>${porcentaje(c.aciertos_base)}</td></tr>`));
  return `
    <div class="fallas__validacion">
      <h3 class="fallas__subtitulo">¿Qué tan confiable es el pronóstico?</h3>
      <p class="fallas__explica">En cada fecha de corte se ocultan las dos semanas siguientes y se usan solo datos anteriores. La referencia repite en ambas semanas lo que ocurrió en los siete días anteriores al corte. Un Brier menor indica mejores probabilidades.</p>
      <div class="fallas__metricas"><table><thead><tr><th scope="col">Horizonte</th><th scope="col">Pronósticos</th><th scope="col">Brier del modelo</th><th scope="col">Brier de la referencia</th></tr></thead><tbody>${resumen}</tbody></table></div>
      <p class="fallas__tecnico">Los cortes diarios comparten fechas entre sí. Cada resultado describe el historial y los filtros seleccionados.</p>
      ${filas.length ? `<details class="fallas__detalle"><summary>Ver resultados por fecha de corte</summary><div class="fallas__metricas"><table><thead><tr><th scope="col">Fecha de corte</th><th scope="col">Semana</th><th scope="col">Pronósticos</th><th scope="col">Brier del modelo</th><th scope="col">Brier de la referencia</th><th scope="col">Acierto del modelo</th><th scope="col">Acierto de la referencia</th></tr></thead><tbody>${filas.join("")}</tbody></table></div><p class="fallas__tecnico">El acierto usa un umbral del 50 %.</p></details>` : ""}
    </div>`;
}

// Promedio semanal de la primera y la segunda mitad del periodo, la misma comparación que da la tendencia
function mitades(serie) {
  const n = serie.map((s) => s.n);
  const m = Math.floor(n.length / 2);
  const prom = (xs) => xs.reduce((a, b) => a + b, 0) / Math.max(1, xs.length);
  return [prom(n.slice(0, m)), prom(n.slice(m))];
}

// Frase que resume la tabla, por ejemplo: «Van en aumento 3 de las 10 fallas. La que más sube…»
function resumen(top) {
  const suben = top.filter((f) => f.tendencia === "creciente");
  const bajan = top.filter((f) => f.tendencia === "decreciente").length;
  const total = top.length === 1 ? "la única falla de la lista" : `las ${numero(top.length)} fallas`;
  let frase = "";
  if (suben.length) {
    const [mayor] = suben
      .map((f) => ({ f, d: mitades(f.serie ?? []) }))
      .sort((a, b) => (b.d[1] - b.d[0]) - (a.d[1] - a.d[0]));
    const [antes, despues] = mayor.d;
    const quien = suben.length === 1 ? "Va en aumento" : "Van en aumento";
    frase = `${quien} ${numero(suben.length)} de ${total}. ${suben.length === 1 ? "Es" : "La que más sube es"} «${texto(mayor.f.falla)}»: de ${numero(antes, 1)} a ${numero(despues, 1)} avisos por semana en promedio, de la primera a la segunda mitad del periodo.`;
  } else {
    frase = `Ninguna de ${total} va en aumento.`;
  }
  if (bajan) frase += bajan === 1 ? " Una va a la baja." : ` ${numero(bajan)} van a la baja.`;
  return frase;
}

const base = seccion({
  id: "fallas",
  titulo: "Fallas que se repiten",
  ruta: "/api/fallas",
  pintar(el, datos) {
    cargarEstilos();
    const top = datos.top ?? [];
    if (!top.length) {
      el.innerHTML = `<div class="estado"><strong>Sin fallas en el periodo</strong><span>No hay avisos para este mantenedor con los filtros elegidos.</span></div>`;
      return;
    }
    const semanas = top[0].prediccion ?? [];
    const incompletas = datos.semanas_incompletas ?? [];
    el.innerHTML = `
      <p class="fallas__resumen">${resumen(top)}</p>
      <p class="fallas__intro">Estas son las ${numero(top.length)} fallas con más avisos. La probabilidad indica si habrá al menos un aviso en cada semana. El modelo supone que el ritmo diario se mantiene durante las dos semanas.</p>
      <div class="tabla-contenedor">
        <table class="fallas">
          <caption class="saltar">Fallas recurrentes y probabilidad de volver a ocurrir durante cada una de las próximas dos semanas</caption>
          <thead><tr>
            <th scope="col"><span class="saltar">Puesto</span></th>
            <th scope="col">Falla</th>
            <th scope="col">Avisos por semana</th>
            <th scope="col">Tendencia</th>
            <th scope="col">${semanas[0] ? semanaCorta(semanas[0].semana) : "Semana 1"}</th>
            <th scope="col">${semanas[1] ? semanaCorta(semanas[1].semana) : "Semana 2"}</th>
          </tr></thead>
          <tbody>${top.map((f, i) => fila(f, i)).join("")}</tbody>
        </table>
      </div>
      ${incompletas.length ? `<p class="fallas__pie">Las semanas van de miércoles a martes, como las del Metro, y los datos empiezan o terminan a mitad de semana, así que ${incompletas.map((x) => `la ${semanaCorta(x)}`).join(" y ")} ${incompletas.length > 1 ? "quedan" : "queda"} a medias. Sus avisos cuentan en el total y en la predicción, pero no en las barras ni en la tendencia.</p>` : ""}
    `;
  },
});

export default base;

export const modelo = seccion({
  id: "modelo",
  titulo: "Validación del pronóstico",
  ruta: "/api/fallas",
  pintar(el, datos) {
    cargarEstilos();
    el.innerHTML = validacion(datos.backtest);
  },
});
