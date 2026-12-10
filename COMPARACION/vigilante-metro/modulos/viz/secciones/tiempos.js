import { seccion, numero, texto, token, duracion } from "./comun.js";

const PRIORIDADES = [
  { id: "TOTAL", nombre: "Todas las prioridades", corto: "Todas", token: "--serie-total" },
  { id: "ALTA", nombre: "Alta", token: "--serie-alta" },
  { id: "MEDIA", nombre: "Media", token: "--serie-media" },
  { id: "BAJA", nombre: "Baja", token: "--serie-baja" },
  { id: "REQ_MANTENIMIENTO", nombre: "Requerimiento de mantenimiento", corto: "Req. de mantenimiento", token: "--serie-req" },
];
const MEDIDAS = [
  { id: "respuesta", titulo: "Respuesta", nota: "Del aviso al inicio del trabajo." },
  { id: "ejecucion", titulo: "Ejecución", nota: "Del inicio al fin del trabajo." },
  { id: "total", titulo: "Atención total", nota: "Del aviso al fin del trabajo." },
];
// marcas del eje en minutos: los tiempos van de segundos a días, por eso la escala es logarítmica
const MARCAS = [1, 5, 15, 60, 240, 1440, 10080, 43200];
// en el eje se rotulan pocas marcas, para que la cuadrícula no compita con la línea
const ROTULOS = [1, 15, 60, 1440, 10080, 43200];
const MINIMO = 0.5;

let graficos = [];
// qué se dibuja: la mediana (caso típico) o el promedio, que es lo que usa el reporte del Metro
const ESTADISTICOS = [
  { id: "mediana_min", nombre: "Mediana", largo: "el tiempo típico (mediana)" },
  { id: "prom_min", nombre: "Promedio", largo: "el promedio" },
];
let estadistico = ESTADISTICOS[0];
// la prioridad fijada se conserva al cambiar entre mediana y promedio
let fijadaAntes = null;

const destruir = () => {
  for (const g of graficos) g.destroy();
  graficos = [];
};

const marca = (min) => (min < 60 ? `${min} min` : min < 1440 ? `${min / 60} h` : min === 1440 ? "1 día" : `${min / 1440} días`);
// en reposo solo se ve el total; las prioridades quedan como rastro gris hasta que se señalan
const RASTRO = "#17295f14";
// con una prioridad fijada (clic en la leyenda) solo se dibuja esa
const estilo = (d, id, fijada = null) => {
  const total = d.prioridad === "TOTAL";
  const activa = fijada ? d.prioridad === fijada : id ? d.prioridad === id : total;
  d.hidden = Boolean(fijada) && !activa;
  d.borderColor = d.backgroundColor = activa ? d.base : RASTRO;
  d.borderWidth = activa ? 3 : 1.5;
  d.activa = activa;
  d.order = activa ? -1 : 1;
  return d;
};

const semanaCorta = (s) => `Sem. ${Number(s.split("_")[1])}`;

function porPrioridad(series, incompletas = []) {
  const semanas = [...new Set(series.map((s) => s.semana))].sort();
  const indice = new Map(series.map((s) => [`${s.semana}|${s.prioridad}`, s]));
  const presentes = PRIORIDADES.filter((p) => series.some((s) => s.prioridad === p.id));
  // semanas del Metro, de miércoles a martes: si los datos cortan a mitad de semana, ese borde trae menos días
  const aMedias = new Set(incompletas.filter((s) => semanas.includes(s)));
  return { semanas, presentes, aMedias, fila: (semana, prioridad) => indice.get(`${semana}|${prioridad}`) };
}

function leyenda(presentes, colores) {
  return `<ul class="leyenda" aria-label="Prioridades: toque una para ver solo esa">${presentes.map((p) =>
    `<li><button type="button" aria-pressed="false" data-prioridad="${p.id}"><span class="leyenda__muestra${p.id === "TOTAL" ? " leyenda__muestra--total" : ""}" style="background:${colores[p.id]}"></span>${p.nombre}</button></li>`).join("")}</ul>`;
}

function selectorEstadistico() {
  return `<div class="estadistico" role="group" aria-label="Medir con">${ESTADISTICOS.map((e) =>
    `<button type="button" aria-pressed="${e === estadistico}" data-estadistico="${e.id}">${e.nombre}</button>`).join("")}</div>`;
}

function tabla({ semanas, presentes, fila, aMedias }) {
  const cuerpo = semanas.flatMap((s) => presentes.map((p) => {
    const f = fila(s, p.id);
    const celdas = MEDIDAS.flatMap((m) => ["prom_min", "mediana_min"].map(
      (estadistico) => `<td>${duracion(f?.[m.id]?.[estadistico])}</td>`,
    )).join("");
    return `<tr><th scope="row">${semanaCorta(s)}${aMedias.has(s) ? " (a medias)" : ""}</th><td>${p.nombre}</td><td>${numero(f?.n ?? 0)}</td>${celdas}</tr>`;
  })).join("");
  return `<details class="tabla-datos"><summary>Ver los datos en tabla</summary>
    <div class="tabla-contenedor"><table><caption class="saltar">Promedio y mediana por semana y prioridad</caption>
    <thead><tr><th scope="col">Semana</th><th scope="col">Prioridad</th><th scope="col">Órdenes</th>${MEDIDAS.flatMap((m) => ["promedio", "mediana"].map((e) => `<th scope="col">${m.titulo} (${e})</th>`)).join("")}</tr></thead>
    <tbody>${cuerpo}</tbody></table></div></details>`;
}

// el cuadro se abre arriba o abajo del punto, nunca encima: así se ve a qué punto pertenece
if (window.Chart && !Chart.Tooltip.positioners.junto) {
  Chart.Tooltip.positioners.junto = function (items) {
    if (!items.length) return false;
    const { x, y } = items[0].element;
    const area = this.chart.chartArea;
    return { x, y, yAlign: y > (area.top + area.bottom) / 2 ? "bottom" : "top" };
  };
}

// línea guía vertical del punto señalado hasta el eje de las semanas
const guia = {
  id: "guia",
  afterDatasetsDraw(g) {
    const activo = g.tooltip?.getActiveElements?.()[0];
    if (!activo) return;
    const { x, y } = activo.element;
    const { ctx, chartArea } = g;
    ctx.save();
    ctx.strokeStyle = token("--tinta-suave");
    ctx.globalAlpha = 0.5;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(x, y + 8);
    ctx.lineTo(x, chartArea.bottom);
    ctx.stroke();
    ctx.restore();
  },
};

function dibujar(canvas, medida, datos, colores, alPasar) {
  const { semanas, presentes, fila, aMedias } = datos;
  const medias = (i) => aMedias.has(semanas[i]);
  const suave = token("--tinta-suave"), regla = token("--regla"), tinta = token("--tinta"), blanco = token("--blanco");
  Chart.defaults.font.family = token("--fuente");
  Chart.defaults.color = suave;
  const valores = semanas.flatMap((s) => presentes.map((p) => fila(s, p.id)?.[medida.id]?.[estadistico.id])).filter((v) => v != null);
  const max = Math.max(MINIMO * 2, ...valores);
  const min = [...MARCAS].reverse().find((m) => m <= Math.min(...valores)) ?? MINIMO;
  return new Chart(canvas, {
    type: "line",
    plugins: [guia],
    data: {
      labels: semanas.map((s) => `${semanaCorta(s)}${aMedias.has(s) ? "*" : ""}`),
      datasets: presentes.map((p) => {
        return estilo({
          label: p.corto ?? p.nombre,
          prioridad: p.id,
          data: semanas.map((s) => {
            const v = fila(s, p.id)?.[medida.id]?.[estadistico.id];
            return v == null ? null : Math.max(v, MINIMO);
          }),
          base: colores[p.id],
          // funciones: Chart.js recalcula los puntos en cada actualización
          pointRadius: (c) => (c.dataset.activa ? 4 : 0),
          pointHoverRadius: (c) => (c.dataset.activa ? 7 : 0),
          pointHoverBorderWidth: 3,
          // semana a medias: punto hueco y tramo punteado
          pointBackgroundColor: (c) => (medias(c.dataIndex) ? blanco : c.dataset.base),
          pointBorderColor: (c) => (medias(c.dataIndex) ? c.dataset.base : blanco),
          segment: { borderDash: (c) => (medias(c.p0DataIndex) || medias(c.p1DataIndex) ? [5, 4] : undefined) },
          clip: 10,
          pointBorderWidth: 2,
          spanGaps: false,
        }, null);
      }),
    },
    options: {
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { top: 10, right: 6 } },
      // el cuadro muestra solo el punto más cercano al cursor y resalta esa línea en los tres gráficos
      interaction: { mode: "nearest", intersect: false, axis: "xy" },
      onHover: (e, activos, g) => alPasar(e.type !== "mouseout" && activos.length ? g.data.datasets[activos[0].datasetIndex].prioridad : null),
      scales: {
        x: { grid: { display: false }, border: { color: regla }, ticks: { font: { size: 11 }, maxRotation: 0, autoSkipPadding: 8 } },
        y: {
          type: "logarithmic",
          min,
          max: MARCAS.find((m) => m >= max) ?? max,
          grid: { color: regla },
          border: { display: false },
          afterBuildTicks: (eje) => { eje.ticks = ROTULOS.filter((m) => m >= eje.min && m <= eje.max).map((value) => ({ value })); },
          ticks: { callback: (v) => marca(v), font: { size: 11 } },
        },
      },
      plugins: {
        legend: { display: false },
        // cuadro chico de un solo punto, arriba o abajo de él, con la muestra de color de su prioridad
        tooltip: {
          backgroundColor: tinta,
          padding: 8,
          position: "junto",
          caretSize: 7,
          caretPadding: 12,
          // la muestra de color dice de qué prioridad es el punto
          displayColors: true,
          boxWidth: 10,
          boxHeight: 10,
          boxPadding: 4,
          titleFont: { size: 12 },
          bodyFont: { size: 12 },
          callbacks: {
            labelColor: (it) => ({ borderColor: blanco, backgroundColor: it.dataset.base, borderWidth: 1, borderRadius: 2 }),
            title: (its) => `${its[0].dataset.label} · ${semanaCorta(semanas[its[0].dataIndex])}${medias(its[0].dataIndex) ? " (semana a medias)" : ""}`,
            label: (it) => {
              const f = fila(semanas[it.dataIndex], it.dataset.prioridad);
              const v = f?.[medida.id];
              const lineas = [`Mediana: ${duracion(v?.mediana_min)}`, `Promedio: ${duracion(v?.prom_min)}`];
              return [...(estadistico.id === "prom_min" ? lineas.reverse() : lineas), `${numero(f?.n ?? 0)} órdenes`];
            },
          },
        },
      },
    },
  });
}

function resumen(medida, { semanas, fila, aMedias }, id = "TOTAL") {
  // la cifra grande sale de semanas completas; si no hay ninguna, se usan todas
  const todos = semanas.map((s) => [s, fila(s, id)?.[medida.id]?.[estadistico.id]]).filter(([, v]) => v != null);
  const completos = todos.filter(([s]) => !aMedias.has(s));
  const puntos = completos.length ? completos : todos;
  if (!puntos.length) return `<p class="tendencia__dato"><strong>Sin datos</strong> <span>Esta prioridad no tiene órdenes en el periodo.</span></p>`;
  const [semana, ultimo] = puntos.at(-1);
  const primero = puntos[0][1];
  const cambio = puntos.length < 2 || Math.abs(ultimo - primero) < 1 ? "igual que al inicio"
    : ultimo > primero ? `sube desde ${duracion(primero)}` : `baja desde ${duracion(primero)}`;
  const quien = PRIORIDADES.find((p) => p.id === id);
  return `<p class="tendencia__dato"><strong>${duracion(ultimo)}</strong> <span>${estadistico.nombre} · ${id === "TOTAL" ? "" : `${quien.corto ?? quien.nombre} · `}${semanaCorta(semana)} · ${cambio}</span></p>`;
}

const base = seccion({
  id: "tiempos",
  titulo: "Tiempos de atención",
  ruta: "/api/tiempos",
  pintar(el, datos) {
    pintarTiempos(el, datos);
  },
});

function pintarTiempos(el, datos) {
    destruir();
    const series = datos.series ?? [];
    const total = series.filter((s) => s.prioridad === "TOTAL");
    const n = total.reduce((a, s) => a + (s.n ?? 0), 0);
    const tendencias = porPrioridad(series, datos.semanas_incompletas ?? []);
    const medias = [...tendencias.aMedias].map(semanaCorta);
    const colores = Object.fromEntries(PRIORIDADES.map((p) => [p.id, token(p.token)]));
    el.innerHTML = `
      ${tendencias.semanas.length ? `
      <div class="tiempos__controles">${leyenda(tendencias.presentes, colores)}${selectorEstadistico()}</div>
      <div class="tendencias">
        ${MEDIDAS.map((m) => `
        <figure class="tendencia">
          <h3 class="tendencia__titulo">${m.titulo}</h3>
          <figcaption class="tendencia__nota">${m.nota}</figcaption>
          ${resumen(m, tendencias)}
          <div class="tendencia__lienzo"><canvas role="img" aria-label="${texto(m.titulo)}: ${estadistico.nombre.toLowerCase()} semanal por prioridad. Los datos están en la tabla al final de la sección."></canvas></div>
        </figure>`).join("")}
      </div>
      <p class="seccion__nota">${numero(n)} órdenes. Cada punto es ${estadistico.largo} de una semana; la escala vertical crece de minutos a días. Las semanas son las del Metro, de miércoles a martes (SEMANA EOMMT).${medias.length ? ` Los datos empiezan o terminan a mitad de semana, así que ${medias.join(" y ")} ${medias.length > 1 ? "vienen" : "viene"} a medias (marcadas con *, punto hueco y línea punteada): tienen menos órdenes y su valor es menos firme. La cifra grande usa la última semana completa.` : ""} Toque una prioridad en la leyenda para ver solo esa; vuelva a tocarla para ver todas. El promedio sube mucho con unas pocas órdenes muy largas; la mediana muestra el caso típico.</p>
      ${tabla(tendencias)}` : `<div class="estado"><strong>Sin semanas con datos</strong><span>La API no trajo series para este mantenedor.</span></div>`}`;
    if (!window.Chart) return;
    let resaltada = null, fijada = null;
    for (const b of el.querySelectorAll(".estadistico button")) {
      b.addEventListener("click", () => {
        const elegido = ESTADISTICOS.find((e) => e.id === b.dataset.estadistico);
        if (elegido === estadistico) return;
        estadistico = elegido;
        fijadaAntes = fijada;
        pintarTiempos(el, datos);
        el.querySelector(`.estadistico button[data-estadistico="${elegido.id}"]`)?.focus();
      });
    }
    const pintarLineas = () => {
      for (const g of graficos) {
        g.data.datasets.forEach((d) => estilo(d, resaltada, fijada));
        g.update("none");
      }
    };
    const resaltar = (id) => {
      if (id === resaltada || fijada) return;
      resaltada = id;
      pintarLineas();
    };
    const botones = [...el.querySelectorAll(".leyenda button")];
    const fijar = (id) => {
      fijada = fijada === id ? null : id;
      resaltada = null;
      for (const b of botones) b.setAttribute("aria-pressed", String(b.dataset.prioridad === fijada));
      el.querySelector(".leyenda").classList.toggle("leyenda--fijada", Boolean(fijada));
      el.querySelectorAll(".tendencia__dato").forEach((p, i) => { p.outerHTML = resumen(MEDIDAS[i], tendencias, fijada ?? "TOTAL"); });
      pintarLineas();
    };
    el.querySelectorAll(".tendencia canvas").forEach((canvas, i) => {
      graficos.push(dibujar(canvas, MEDIDAS[i], tendencias, colores, resaltar));
      canvas.addEventListener("mouseleave", () => resaltar(null));
    });
    for (const b of botones) {
      const id = b.dataset.prioridad;
      b.addEventListener("click", () => fijar(id));
      b.addEventListener("mouseenter", () => resaltar(id));
      b.addEventListener("focus", () => resaltar(id));
      b.addEventListener("mouseleave", () => resaltar(null));
      b.addEventListener("blur", () => resaltar(null));
    }
    if (fijadaAntes && botones.some((b) => b.dataset.prioridad === fijadaAntes)) fijar(fijadaAntes);
    fijadaAntes = null;
}

export default {
  ...base,
  unmount() {
    destruir();
    base.unmount();
  },
};
