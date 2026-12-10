import { seccion, texto, numero } from "./comun.js";

let medida = "registrados";
let seleccion = "";
let ultimoFiltro;

export default seccion({
  id: "recorrido",
  ruta: "/api/linea",
  pintar(el, datos, api) {
    const filas = datos.estaciones;
    const filtro = api.estado.filtros.estacion ?? "";
    if (filtro !== ultimoFiltro) seleccion = filtro;
    ultimoFiltro = filtro;
    const dibujar = () => {
      const actual = filas.find(e => e.nombre === seleccion) ?? filas.find(e => e.registrados) ?? filas[0];
      const boton = e => `<button type="button" class="parada" data-lugar="${texto(e.nombre)}" aria-pressed="${e === actual}"><b>${numero(e[medida], medida === "esperados" ? 1 : 0)}</b><i aria-hidden="true"></i><span>${texto(e.nombre.replace(/^Estación /, ""))}</span></button>`;
      const otras = filas.filter(e => !e.parada);
      el.innerHTML = `<div class="mapa-cab"><p>${datos.desde ? `Historial del ${texto(datos.desde)} al ${texto(datos.hasta)}` : "Sin historial en este periodo"}</p>
        <div class="mapa-modos">${[["registrados","Fallas registradas"],["esperados","Esperadas en 7 días"]].map(([k,v])=>`<button type="button" data-medida="${k}" aria-pressed="${medida === k}">${v}</button>`).join("")}</div></div>
        <div class="mapa-scroll"><div class="mapa-riel">${filas.filter(e=>e.parada).map(boton).join("")}</div></div>
        ${otras.length ? `<h3>Otras ubicaciones del libro</h3><div class="mapa-otras">${otras.map(boton).join("")}</div>` : ""}
        <div class="mapa-detalle"><div><h3>${texto(actual.nombre)}</h3><p>${numero(actual.registrados)} avisos registrados · ${numero(actual.alta)} de prioridad alta</p><p>${numero(actual.esperados,1)} avisos esperados en los siete días posteriores al historial.</p></div>
        <div><h3>Equipos con más avisos</h3>${actual.equipos.length ? `<ol>${actual.equipos.map(([nombre,n])=>`<li>${texto(nombre)} · ${numero(n)}</li>`).join("")}</ol>` : "<p>Sin equipos registrados en esta ubicación.</p>"}</div></div>`;
    };
    el.onclick = ev => {
      const b = ev.target.closest("button");
      if (!b) return;
      if (b.dataset.medida) medida = b.dataset.medida;
      else if (b.dataset.lugar) seleccion = b.dataset.lugar;
      else return;
      dibujar();
      Array.from(el.querySelectorAll("button")).find(n => n.dataset.medida === b.dataset.medida && n.dataset.lugar === b.dataset.lugar)?.focus({preventScroll:true});
    };
    dibujar();
  }
});
