import { seccion, texto } from "./comun.js";
// con la misma versión que la página, para compartir la sección ya cargada y no una copia vieja
const { general, respuesta } = await import(`./incidentes.js${new URL(import.meta.url).search}`);

let pregunta = "";

function pintar(el, d, api) {
  el.innerHTML = `
    <form class="incidentes__pregunta" role="search" aria-label="Pregunta">
      <label class="saltar" for="preguntas-q">Su pregunta</label>
      <input id="preguntas-q" name="q" type="search" maxlength="300" autocomplete="off" placeholder="¿Qué mantenedor responde más rápido?" value="${texto(pregunta)}">
      <button type="submit" class="boton boton--principal">Preguntar</button>
    </form>
    <div class="incidentes__sugerencias" aria-label="Preguntas de ejemplo">${(d.sugerencias ?? []).map((p) => `<button type="button" class="incidentes__sugerencia">${texto(p)}</button>`).join("")}</div>
    <div class="incidentes__resultado" aria-live="polite"></div>`;

  const resultado = el.querySelector(".incidentes__resultado");
  const caja = el.querySelector("#preguntas-q");
  const preguntar = async (q) => {
    pregunta = q;
    caja.value = q;
    resultado.innerHTML = `<div class="estado estado--cargando"><span>Buscando…</span></div>`;
    try {
      const m = api.estado.mantenedor;
      const r = await api.get("/api/chat", { q, mantenedor: m });
      // las de incidentes traen la tabla completa clasificada y el Excel
      resultado.innerHTML = r.excel ? respuesta(await api.get("/api/incidentes/preguntar", { q, mantenedor: m }), m) : general(r);
    } catch (e) {
      resultado.innerHTML = `<div class="estado estado--error"><strong>No se pudo responder</strong><span>${texto(e.message)}</span></div>`;
    }
  };
  el.querySelector("form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (caja.value.trim()) preguntar(caja.value.trim());
  });
  for (const b of el.querySelectorAll(".incidentes__sugerencia")) b.addEventListener("click", () => preguntar(b.textContent));
  if (pregunta) preguntar(pregunta);
}

export default seccion({ id: "preguntas", titulo: "Pregunte lo que quiera", ruta: "/api/chat", pintar });
