import { seccion, numero, texto, token, duracion } from "./comun.js";

const INTERVALO = { aviso_inicio: "de respuesta", inicio_fin: "de ejecución", aviso_fin: "de atención total" };
// la conclusión dicha en una frase, sin términos técnicos
const RESULTADO = {
  confirmada: "Sí pasa. Al menos un mantenedor anota más de la mitad de sus respuestas en 2 minutos o menos, en cada prioridad con suficientes avisos.",
  refutada: "No pasa. Ningún mantenedor anota más de la mitad de sus respuestas en 2 minutos o menos en todas sus prioridades.",
  no_evaluable: "No se puede decir. Hacen falta al menos 15 avisos por prioridad para sacar una conclusión.",
};
// en el gráfico solo se separa lo que importa: hasta 2 min frente al resto
const PARTES = [
  { nombre: "2 min o menos", token: "--rojo", valor: (f) => f["0-2"] ?? 0 },
  { nombre: "Más de 2 min", token: "--regla-fuerte", valor: (f) => f.total - (f["0-2"] ?? 0) },
];
// los cinco tramos completos van en la tabla de datos
const TRAMOS = [
  { id: "0-2", nombre: "Hasta 2 min" },
  { id: "2-30", nombre: "2 a 30 min" },
  { id: "30-240", nombre: "30 min a 4 h" },
  { id: "240-1440", nombre: "4 a 24 h" },
  { id: ">1440", nombre: "Más de 24 h" },
];

let grafico = null;

// los tokens de color son hexadecimales de 6 dígitos; se agrega el canal alfa
const translucido = (color, a) => color + Math.round(a * 255).toString(16).padStart(2, "0");

function porMantenedor(histograma) {
  const filas = {};
  for (const { mantenedor, tramo, n } of histograma) {
    filas[mantenedor] ??= { mantenedor, total: 0 };
    filas[mantenedor][tramo] = n;
    filas[mantenedor].total += n;
  }
  return Object.values(filas)
    .filter((f) => f.total > 0)
    .map((f) => ({ ...f, rapido: (f["0-2"] ?? 0) / f.total }))
    .sort((a, b) => b.rapido - a.rapido);
}

function tabla(filas) {
  const cab = TRAMOS.map((t) => `<th scope="col">${t.nombre}</th>`).join("");
  const cuerpo = filas.map((f) =>
    `<tr><th scope="row">${texto(f.mantenedor)}</th>${TRAMOS.map((t) => `<td>${numero(f[t.id] ?? 0)}</td>`).join("")}<td>${numero(f.total)}</td></tr>`).join("");
  return `<details class="tabla-datos"><summary>Ver los datos en tabla</summary>
    <div class="tabla-contenedor"><table><caption class="saltar">Avisos por tramo de tiempo de respuesta</caption>
    <thead><tr><th scope="col">Mantenedor</th>${cab}<th scope="col">Total</th></tr></thead><tbody>${cuerpo}</tbody></table></div></details>`;
}

function dibujar(canvas, filas, elegido) {
  grafico?.destroy();
  if (!window.Chart) return;
  const tinta = token("--tinta"), suave = token("--tinta-suave"), regla = token("--regla"), papel = token("--blanco");
  const colores = PARTES.map((t) => token(t.token));
  Chart.defaults.font.family = token("--fuente");
  Chart.defaults.color = suave;
  const color = (f, i) => (elegido === "TODOS" || f.mantenedor === elegido ? colores[i] : translucido(colores[i], 0.22));
  grafico = new Chart(canvas, {
    type: "bar",
    data: {
      labels: filas.map((f) => `${f.mantenedor}  ${numero(f.rapido * 100)} %`),
      datasets: PARTES.map((t, i) => ({
        label: t.nombre,
        data: filas.map((f) => (t.valor(f) / f.total) * 100),
        backgroundColor: filas.map((f) => color(f, i)),
        borderColor: papel,
        borderWidth: { left: 2, right: 0, top: 0, bottom: 0 },
        borderSkipped: false,
        // esquinas de 4px solo en los extremos de cada barra
        borderRadius: i === 0 ? { topLeft: 4, bottomLeft: 4 } : i === PARTES.length - 1 ? { topRight: 4, bottomRight: 4 } : 0,
        barThickness: 18,
      })),
    },
    options: {
      indexAxis: "y",
      maintainAspectRatio: false,
      animation: false,
      scales: {
        x: { stacked: true, max: 100, ticks: { stepSize: 50, callback: (v) => `${v} %` }, grid: { color: regla }, border: { display: false } },
        y: { stacked: true, grid: { display: false }, border: { display: false }, ticks: { color: tinta, autoSkip: false, font: { size: 13, weight: "600" } } },
      },
      plugins: {
        legend: {
          position: "top", align: "start",
          labels: {
            boxWidth: 12, boxHeight: 12, useBorderRadius: true, borderRadius: 2, color: suave,
            // la leyenda usa el color pleno aunque la primera barra esté atenuada
            generateLabels: (c) => PARTES.map((t, i) => ({
              text: t.nombre, fillStyle: colores[i], strokeStyle: colores[i], lineWidth: 0,
              datasetIndex: i, hidden: !c.isDatasetVisible(i), borderRadius: 2, fontColor: suave,
            })),
          },
        },
        tooltip: {
          backgroundColor: tinta,
          callbacks: {
            title: (it) => filas[it[0].dataIndex].mantenedor,
            label: (it) => {
              const f = filas[it.dataIndex], t = PARTES[it.datasetIndex];
              return ` ${t.nombre}: ${numero(it.raw)} % (${numero(t.valor(f))} de ${numero(f.total)} avisos)`;
            },
          },
        },
      },
    },
  });
}

function verificacion(v) {
  if (!v?.por_columna?.length) return "";
  const c = v.por_columna.find((x) => x.columna === "aviso_fin") ?? v.por_columna[0];
  if (!c.n) return "";
  const malos = c.difieren + c.errores;
  const e = v.ejemplo;
  return `
    <div class="hallazgo__segundo">
      <h3 class="hallazgo__pregunta">¿Cuadran los tiempos del Metro con sus propias fechas?</h3>
      <p class="hallazgo__explica">Cada orden trae la hora del aviso, la de inicio y la de fin, y además unos tiempos ya calculados en el Excel. Volvimos a calcular esos tiempos a partir de las fechas para ver si coinciden.</p>
      <p class="hallazgo__cifra"><strong>${numero((malos / c.n) * 100)} %</strong> de las órdenes trae un tiempo ${INTERVALO[c.columna] ?? ""} que no cuadra con sus fechas: ${numero(malos)} de ${numero(c.n)}.</p>
      ${e ? `<p class="hallazgo__ejemplo">Ejemplo: en la orden ${texto(e.id_ot)} el Excel dice <strong>${numero(e.metro_min)} minutos</strong>, pero entre sus fechas pasaron ${numero(e.nuestro_min)} minutos, es decir ${duracion(e.nuestro_min)}.</p>` : ""}
      <p class="hallazgo__tecnico">Por eso en esta página todos los tiempos salen de las fechas, no de las columnas ya calculadas.${v.pct_coincide_fechas_texto != null ? ` Cuando la fecha viene escrita como texto, nuestra lectura coincide con la del Metro en el ${numero(v.pct_coincide_fechas_texto * 100)} % de los casos.` : ""}</p>
    </div>`;
}

const base = seccion({
  id: "hallazgo",
  titulo: "Qué tan creíbles son los tiempos",
  ruta: "/api/tiempos",
  pintar(el, datos, api) {
    grafico?.destroy();
    grafico = null;
    const h = datos.hallazgo;
    if (!h) {
      el.innerHTML = `<div class="estado"><strong>Sin hallazgo calculado</strong><span>La API todavía no entrega este bloque.</span></div>`;
      return;
    }
    const filas = porMantenedor(h.histograma ?? []);
    el.innerHTML = `
      <h3 class="hallazgo__pregunta">¿Se anotan respuestas demasiado rápidas?</h3>
      <p class="hallazgo__explica">Entre que llega un aviso de falla y que un técnico empieza a trabajar suele pasar más de 2 minutos. Si un mantenedor anota muchas respuestas de 2 minutos o menos, puede ser señal de que la hora de inicio no se registra en el momento real. Entonces sus tiempos de respuesta se ven mejores de lo que son.</p>
      <p class="hallazgo__veredicto">${RESULTADO[h.resultado] ?? texto(h.resultado)}</p>
      ${filas.length ? `
      <figure class="grafico">
        <div class="grafico__lienzo" style="height:${filas.length * 44 + 70}px"><canvas role="img" aria-label="Porcentaje de avisos con respuesta de 2 minutos o menos, por mantenedor. Los datos están en la tabla siguiente."></canvas></div>
        <figcaption class="grafico__nota">Parte roja: avisos que se empezaron a atender en 2 minutos o menos. El número junto a cada mantenedor es ese porcentaje.</figcaption>
        ${tabla(filas)}
      </figure>` : ""}
      ${verificacion(datos.verificacion)}`;
    if (filas.length) dibujar(el.querySelector("canvas"), filas, api.estado.mantenedor);
  },
});

export default {
  ...base,
  unmount() {
    grafico?.destroy();
    grafico = null;
    base.unmount();
  },
};
