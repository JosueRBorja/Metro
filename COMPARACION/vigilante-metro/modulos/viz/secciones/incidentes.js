import { seccion, numero, texto, duracion } from "./comun.js";

const BASE = new URLSearchParams(location.search).get("api") ?? "";
const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
const mes = (m) => (m ? `${MESES[Number(m.slice(5, 7)) - 1]} de ${m.slice(0, 4)}` : "");
const fecha = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "—");
const url = (ruta, params = {}) => {
  const u = new URL(BASE + ruta, location.href);
  for (const [k, v] of Object.entries(params)) u.searchParams.set(k, v);
  return u.href;
};


function cifras(d) {
  const t = d.totales_dia;
  const datos = [
    ["Atraso que registró el operador", `${numero(t.minutos_atraso, 1)} min`],
    ["Vueltas canceladas", numero(t.vueltas_canceladas, 2)],
    ["Trenes o equipos con 3 o más fallas en un mismo mes", numero(d.n_recurrentes)],
    ["Registros incompletos o que no cuadran", numero(d.revisar.n)],
  ];
  return `<dl class="cifras incidentes__cifras">${datos.map(([r, v]) => `<div class="cifra"><dt>${r}</dt><dd>${v}</dd></div>`).join("")}</dl>`;
}

const queTexto = (f) => `<span class="incidentes__que">${texto(f.tipo)}</span>${f.detalle ? `<span class="incidentes__detalle">${texto(f.detalle)}</span>` : ""}`;

function tabla(cabeza, filas, leyenda) {
  return `<div class="tabla-contenedor"><table class="incidentes__tabla">
    <caption class="saltar">${leyenda}</caption>
    <thead><tr>${cabeza.map((c) => `<th scope="col">${c}</th>`).join("")}</tr></thead>
    <tbody>${filas.join("")}</tbody></table></div>`;
}

function impacto(d) {
  const ev = d.impacto.eventos;
  if (!ev.length) return `<p class="incidentes__vacio">Ningún evento de los informes diarios registra minutos de atraso ni vueltas canceladas para este mantenedor.</p>`;
  return tabla(["Fecha", "Qué pasó", "Tren o equipo", "Dónde", "Empresa", "Atraso", "Vueltas canceladas"], ev.map((f) => `<tr>
    <td>${fecha(f.fecha)}<span class="incidentes__detalle">${texto(f.id)}</span></td>
    <th scope="row">${queTexto(f)}</th>
    <td class="incidentes__corto">${texto(f.tren_equipo ?? "—")}</td><td>${texto(f.ubicacion)}</td><td>${texto(f.empresa ?? "—")}</td>
    <td class="incidentes__num">${numero(f.minutos_atraso, 1)} min</td><td class="incidentes__num">${numero(f.vueltas_canceladas, 2)}</td></tr>`),
  "Eventos con más minutos de atraso y vueltas canceladas");
}

function recurrentes(d) {
  if (!d.recurrentes.length) return `<p class="incidentes__vacio">Ningún tren o equipo llega a 3 fallas en un mismo mes.</p>`;
  return tabla(["Tren o equipo", "Mes", "Fallas", "Qué falla más", "Empresa"], d.recurrentes.map((g) => `<tr>
    <th scope="row"><span class="incidentes__que incidentes__corto">${texto(g.tren_equipo)}</span></th><td class="incidentes__corto">${mes(g.mes)}</td>
    <td class="incidentes__num"><strong>${numero(g.n)}</strong></td><td>${texto(g.tipos.join(", "))}</td><td>${texto(g.empresa ?? "—")}</td></tr>`),
  "Trenes o equipos con 3 o más fallas en un mismo mes");
}

function clasificados(filas, leyenda) {
  return tabla(["Fecha", "Fuente", "Tipo de falla", "Sistema", "Tren o equipo", "Ubicación", "Empresa"], filas.map((f) => `<tr>
    <td>${fecha(f.fecha)}<span class="incidentes__detalle">${texto(f.id)}</span></td><td>${texto(f.fuente)}</td>
    <th scope="row">${queTexto(f)}</th><td>${texto((f.sistema ?? "—").toLowerCase())}</td>
    <td class="incidentes__corto">${texto(f.tren_equipo ?? "—")}</td><td>${texto(f.ubicacion || "—")}</td><td>${texto(f.empresa ?? "—")}</td></tr>`), leyenda);
}

function revisar(d) {
  const r = d.revisar;
  if (!r.n && !r.dias.length) return `<p class="incidentes__vacio">Todos los registros están completos y los totales del día cuadran.</p>`;
  const problemas = `<ul class="incidentes__problemas">${r.por_problema.map((p) => `<li><strong>${numero(p.n)}</strong> ${texto(p.problema.toLowerCase())}</li>`).join("")}</ul>`;
  const dias = r.dias.length ? `<p class="incidentes__nota">Días cuyo total no coincide con la suma de sus eventos: ${r.dias.map((x) =>
    `${fecha(x.fecha)}, ${texto(x.campo)}: el día dice ${numero(x.total_del_dia, 2)} y los eventos suman ${numero(x.suma_de_eventos, 2)}`).join("; ")}.</p>` : "";
  const filas = r.registros.map((f) => `<tr><td>${fecha(f.fecha)}<span class="incidentes__detalle">${texto(f.id || "sin código")}</span></td>
    <td>${texto(f.fuente)}</td><th scope="row">${queTexto(f)}</th><td>${texto(f.problemas.join("; "))}</td></tr>`);
  return `${problemas}${dias}${filas.length ? tabla(["Fecha", "Fuente", "Registro", "Qué le falta o no cuadra"], filas, "Registros incompletos o inconsistentes") : ""}`;
}

// La línea de norte a sur: cada estación con su barra y, entre estaciones, el túnel si tuvo registros.
// Al pasar el puntero (o con el teclado) queda solo esa fila y su detalle.
function linea(l) {
  if (!l) return "";
  const tope = Math.max(1, ...l.estaciones.map((e) => e.n), ...l.tramos.map((t) => t.n));
  const total = l.estaciones.reduce((a, e) => a + e.n, 0) + l.tramos.reduce((a, t) => a + t.n, 0);
  const fila = (clase, nombre, extra, x) => {
    const parte = total ? Math.round((x.n / total) * 100) : 0;
    const dato = [`${numero(x.n)} ${x.n === 1 ? "registro" : "registros"}`, `${parte} % del total`,
      x.minutos_atraso ? `${duracion(x.minutos_atraso)} de atraso` : ""].filter(Boolean).join(" · ");
    return `<li class="${clase}" tabindex="0" aria-label="${nombre}: ${dato}">
      <span class="linea__punto" aria-hidden="true"></span>
      <span class="linea__nombre">${nombre}${extra}</span>
      <span class="linea__barra" aria-hidden="true"><span style="--ancho:${Math.max(x.n ? 1.5 : 0, (x.n / tope) * 100).toFixed(1)}%"></span></span>
      <span class="linea__n" aria-hidden="true">${numero(x.n)}</span>
      <span class="linea__dato" aria-hidden="true">${dato}</span></li>`;
  };
  const filas = [];
  l.estaciones.forEach((e, k) => {
    filas.push(fila(`linea__estacion${k === 0 ? " linea__estacion--taller" : ""}`, texto(e.nombre), "", e));
    const t = l.tramos[k];
    if (t?.n) {
      const donde = t.hasta ? `Túnel entre ${texto(t.desde)} y ${texto(t.hasta)}` : `Túnel al norte de ${texto(t.desde)}`;
      filas.push(fila("linea__tramo", donde, `<span class="incidentes__detalle">${t.equipos.map((q) => `${texto(q.nombre)}: ${numero(q.n)}`).join(" · ")}</span>`, t));
    }
  });
  const fuera = l.fuera.length ? `<p class="incidentes__nota">Sin ubicar en el plano: ${l.fuera.slice(0, 6).map((x) => `${texto(x.lugar)} (${numero(x.n)})`).join(", ")}${l.fuera.length > 6 ? "…" : ""}.</p>` : "";
  return `<ol class="linea" aria-label="Registros por estación, de norte a sur">${filas.reverse().join("")}</ol>${fuera}`;
}

// La línea se dibuja de norte a sur cuando entra en pantalla
function animarLinea(el) {
  const lista = el.querySelector(".linea");
  if (!lista) return;
  [...lista.children].forEach((li, i) => li.style.setProperty("--i", i));
  if (!("IntersectionObserver" in window)) return lista.classList.add("linea--vista");
  const ver = new IntersectionObserver(([e]) => {
    if (e.isIntersecting) {
      lista.classList.add("linea--vista");
      ver.disconnect();
    }
  }, { threshold: 0.15 });
  ver.observe(lista);
}

// Misma regla que la sección de fallas: compara la primera mitad de las semanas completas con la segunda
function tendencia(conteos) {
  if (conteos.length < 2) return "estable";
  const mitad = Math.floor(conteos.length / 2);
  const prom = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
  const antes = prom(conteos.slice(0, mitad)), despues = prom(conteos.slice(mitad));
  if (despues > antes * 1.25 && despues - antes >= 0.5) return "sube";
  if (despues < antes * 0.8 && antes - despues >= 0.5) return "baja";
  return "estable";
}
const TENDENCIA = { sube: "↑ Sube", baja: "↓ Baja", estable: "→ Estable" };

// Una fila por falla: total, tendencia y una barra por semana. Cada fila tiene su propia escala,
// para que se vea cómo va cada falla; el número de cada barra dice cuántas fueron.
function histograma(h) {
  if (!h?.fallas?.length) return `<p class="incidentes__vacio">No hay fallas para este mantenedor.</p>`;
  const corta = (d) => `${d.getDate()}/${d.getMonth() + 1}`;
  const rango = h.semanas.map((s) => {
    const d = new Date(`${s}T00:00:00`), fin = new Date(d);
    fin.setDate(fin.getDate() + 6);
    return { corto: corta(d), largo: `del ${corta(d)} al ${corta(fin)}`, fin: fin.toISOString().slice(0, 10) };
  });
  // semanas del Metro, de miércoles a martes: si los datos empiezan o terminan a mitad de semana, ese borde viene a medias
  const ultima = rango.length - 1;
  const medias = new Set([...(h.desde > h.semanas[0] ? [0] : []), ...(h.hasta < rango[ultima].fin ? [ultima] : [])]);
  const filas = h.fallas.map((f) => {
    const tope = Math.max(1, ...f.por_semana);
    const pico = f.por_semana.indexOf(Math.max(...f.por_semana));
    const t = tendencia(f.por_semana.filter((_, i) => !medias.has(i)));
    return `<li class="histo__fila">
      <span class="histo__nombre">${texto(f.tipo)}</span>
      <span class="histo__n">${numero(f.n)}</span>
      <span class="histo__tendencia histo__tendencia--${t}">${TENDENCIA[t]}</span>
      <span class="histo__barras">${f.por_semana.map((n, i) => {
        const dato = `${numero(n)} ${n === 1 ? "falla" : "fallas"} la semana ${rango[i].largo}${medias.has(i) ? " (a medias)" : ""}`;
        const clases = ["histo__col", medias.has(i) && "histo__col--medias", n && i === pico && "histo__col--pico"].filter(Boolean).join(" ");
        return `<span class="${clases}" data-i="${i}" tabindex="0" role="img" aria-label="${texto(f.tipo)}: ${dato}" data-dato="${dato}">
          <span class="histo__valor" aria-hidden="true">${n ? numero(n) : ""}</span><span class="histo__barra" style="--alto:${n ? Math.max(6, (n / tope) * 100) : 0}%"></span></span>`;
      }).join("")}</span>
    </li>`;
  }).join("");
  const ejes = `<li class="histo__fila histo__eje" aria-hidden="true"><span>Falla</span><span>Total</span><span>Tendencia</span><span class="histo__barras">${rango.map((r, i) => `<span class="histo__col" data-i="${i}">${r.corto}${medias.has(i) ? "*" : ""}</span>`).join("")}</span></li>`;
  return `<ol class="histo" aria-label="Fallas por semana">${filas}${ejes}</ol>
    <p class="incidentes__nota">Cada barra es una semana del Metro, de miércoles a martes (SEMANA EOMMT), rotulada con la fecha del miércoles, y cada fila tiene su propia escala: la barra más alta (en rojo oscuro) es la semana con más fallas de esa falla. La tendencia compara la primera y la segunda mitad de las semanas completas.${medias.size ? ` Los datos empiezan o terminan a mitad de semana, así que ${medias.size === 2 ? "la primera y la última semana vienen" : medias.has(0) ? "la primera semana viene" : "la última semana viene"} a medias (rayadas y con *): no cuentan en la tendencia.` : ""}</p>`;
}

// ¿El arreglo aguanta? días entre el cierre de una orden y el siguiente aviso de la misma falla en el mismo equipo
const pct = (x) => `${numero(x * 100)} %`;
const dias = (d) => (d == null ? "—" : d < 1 ? `${numero(d * 24)} h` : `${numero(d, 1)} días`);

function trasArreglo(t) {
  if (!t?.cerradas) return `<p class="incidentes__vacio">No hay órdenes cerradas con el equipo identificado para este mantenedor.</p>`;
  const columnas = [...t.plazos.map((p) => ({ ...p, volvio: true })), { plazo: "No volvió", n: t.no_volvio, volvio: false }];
  const tope = Math.max(1, ...columnas.map((c) => c.n));
  const barras = columnas.map((c) => {
    const dato = `${numero(c.n)} de ${numero(t.cerradas)} órdenes cerradas (${pct(c.n / t.cerradas)}): ${c.volvio ? `la falla volvió en ${c.plazo.toLowerCase()}` : "no volvió hasta el corte de los datos"}`;
    return `<li class="arreglo__col${c.volvio ? "" : " arreglo__col--no"}" tabindex="0" aria-label="${dato}" data-dato="${dato}">
      <span class="arreglo__valor">${numero(c.n)}</span>
      <span class="arreglo__barra" style="--alto:${Math.max(c.n ? 3 : 0, (c.n / tope) * 100)}%"></span>
      <span class="arreglo__plazo">${c.plazo}</span></li>`;
  }).join("");
  const mantenedores = t.por_mantenedor.length ? `<div class="arreglo__lado">
      <h4 class="arreglo__titulo">Vuelve antes de ${t.ventana} días, por mantenedor</h4>
      <ul class="arreglo__mant">${t.por_mantenedor.map((m) => `<li tabindex="0" aria-label="${texto(m.mantenedor)}: ${numero(m.volvieron)} de ${numero(m.base)} órdenes volvieron antes de ${t.ventana} días">
        <span class="arreglo__nombre">${texto(m.mantenedor)}</span>
        <span class="arreglo__pista"><span style="--ancho:${m.tasa * 100}%"></span></span>
        <span class="arreglo__pct">${pct(m.tasa)}</span><span class="arreglo__de">${numero(m.volvieron)} de ${numero(m.base)}</span></li>`).join("")}</ul>
    </div>` : "";
  const equipos = t.equipos.length ? tabla(["Equipo", "Dónde", "Falla", "Veces que volvió", "Vuelve típicamente a los"], t.equipos.map((e) => `<tr>
      <th scope="row"><span class="incidentes__que incidentes__corto">${texto(e.equipo)}</span><span class="incidentes__detalle">${texto(e.mantenedor ?? "")}</span></th>
      <td>${texto(e.ubicacion)}</td><td>${texto(e.falla)}</td>
      <td class="incidentes__num"><strong>${numero(e.veces)}</strong></td><td class="incidentes__num">${dias(e.mediana_dias)}</td></tr>`),
    "Equipos donde la misma falla vuelve más veces después de cerrar la orden") : "";
  return `<div class="arreglo">
      <p class="arreglo__cabeza"><strong>${t.tasa == null ? "—" : pct(t.tasa)}</strong>
        <span>de las órdenes cerradas vuelve a tener la misma falla en el mismo equipo antes de ${t.ventana} días
        (${numero(t.base)} órdenes con ${t.ventana} días observados). Cuando vuelve, lo típico es a los ${dias(t.mediana_dias)}.</span></p>
      <div class="arreglo__cuerpo">
        <div class="arreglo__lado">
          <h4 class="arreglo__titulo">Tiempo hasta que la falla vuelve</h4>
          <ol class="arreglo__histo" aria-label="Órdenes cerradas según cuándo volvió la falla">${barras}</ol>
        </div>
        ${mantenedores}
      </div>
      <p class="incidentes__nota">Se cuenta desde la hora de fin de la orden hasta el siguiente aviso con la misma falla en el mismo equipo y lugar. ${numero(t.avisos_con_orden_abierta)} veces la falla se volvió a avisar mientras la orden seguía abierta: esas no cuentan como vuelta. Una falla que vuelve no siempre es un mal arreglo (las monedas trabadas dependen del uso), pero muestra dónde mirar primero.</p>
      ${equipos}
    </div>`;
}

// al señalar una barra se resalta la misma semana en todas las fallas
function columnas(el) {
  const lista = el.querySelector(".histo");
  if (!lista) return;
  const marcar = (i) => lista.querySelectorAll(".histo__col").forEach((c) => c.classList.toggle("histo__col--semana", i !== null && c.dataset.i === i));
  lista.addEventListener("pointerover", (e) => marcar(e.target.closest(".histo__col")?.dataset.i ?? null));
  lista.addEventListener("pointerleave", () => marcar(null));
  lista.addEventListener("focusin", (e) => marcar(e.target.closest(".histo__col")?.dataset.i ?? null));
  lista.addEventListener("focusout", () => marcar(null));
}

// Respuesta de cualquier tema: frase, lista y tabla a todo el ancho
export function general(d) {
  const celda = (v) => (typeof v === "number" ? numero(v, 2) : texto(v));
  const lista = d.lista?.length ? `<ul class="incidentes__lista">${d.lista.map((x) => `<li>${texto(x)}</li>`).join("")}</ul>` : "";
  const t = d.tabla?.filas?.length
    ? tabla(d.tabla.cabeza.map(texto), d.tabla.filas.map((f) => `<tr>${f.map((v, i) => (i === 0 ? `<th scope="row">${celda(v)}</th>` : `<td${typeof v === "number" ? ' class="incidentes__num"' : ""}>${celda(v)}</td>`)).join("")}</tr>`), "Detalle de la respuesta")
    : "";
  return `<p class="incidentes__respuesta">${texto(d.respuesta)}</p>${lista}${t}`;
}

export function respuesta(r, mantenedor) {
  const excel = url("/api/incidentes/excel", { q: r.pregunta, mantenedor });
  const grupos = r.grupos?.length && r.grupos[0].grupo !== undefined
    ? tabla(["Grupo", "Registros", "Atraso", "Vueltas canceladas"], r.grupos.map((g) => `<tr><th scope="row">${texto(g.grupo)}</th>
        <td class="incidentes__num">${numero(g.n)}</td><td class="incidentes__num">${numero(g.minutos_atraso, 1)} min</td><td class="incidentes__num">${numero(g.vueltas_canceladas, 2)}</td></tr>`), "Resultado agrupado")
    : "";
  const filas = r.filas.length ? clasificados(r.filas, "Registros que responden la pregunta") : "";
  const mas = r.total > r.filas.length ? `<p class="incidentes__nota">Se muestran ${numero(r.filas.length)} de ${numero(r.total)}; el Excel trae todos.</p>` : "";
  return `<p class="incidentes__respuesta">${texto(r.respuesta)}</p>
    <a class="boton boton--punteado" href="${excel}" download>Exportar a Excel</a>
    ${grupos}${filas}${mas}`;
}

function pintar(el, d, api) {
  const f = d.fuentes;
  const ilegibles = f.ilegibles?.length ? ` No se pudieron leer: ${f.ilegibles.map((x) => texto(x.archivo)).join(", ")}.` : "";
  el.innerHTML = `
    <p class="incidentes__resumen">${f.informes ? `Se leyeron ${numero(f.informes)} informes diarios del ${fecha(f.desde)} al ${fecha(f.hasta)}: ${numero(f["Informe diario"])} eventos de la operación y ${numero(f["Bitácora"])} incidencias de la bitácora.` : "Todavía no hay informes diarios cargados."} Se suman ${numero(f["Aviso de falla"])} avisos de falla de las órdenes de trabajo.${ilegibles}</p>
    ${cifras(d)}
    <div class="incidentes__bloque">
      <h3 class="incidentes__subtitulo">Dónde pasan, en la línea</h3>
      <p class="incidentes__ayuda">Fallas e incidentes por estación, de norte a sur, y los del túnel ubicados entre dos estaciones por su pozo o salida de emergencia, según el plano de la Primera Línea.</p>
      ${linea(d.linea)}
    </div>
    <div class="incidentes__bloque">
      <h3 class="incidentes__subtitulo">Cuánto va fallando cada cosa</h3>
      <p class="incidentes__ayuda">Las 10 fallas que más se repiten, semana a semana, y si van en aumento. La misma falla escrita de otra forma («CT Monedas trabadas», «Monedas trabadas») cuenta como una sola.</p>
      ${histograma(d.frecuencia)}
    </div>
    <div class="incidentes__bloque">
      <h3 class="incidentes__subtitulo">¿El arreglo aguanta?</h3>
      <p class="incidentes__ayuda">Después de cerrar una orden, cuántas veces vuelve la misma falla al mismo equipo y a los cuántos días.</p>
      ${trasArreglo(d.tras_arreglo)}
    </div>
    <div class="incidentes__bloque">
      <h3 class="incidentes__subtitulo">Lo que más afectó los viajes</h3>
      <p class="incidentes__ayuda">Eventos de los informes diarios con minutos de atraso o vueltas canceladas, del mayor al menor.</p>
      ${impacto(d)}
    </div>
    <div class="incidentes__bloque">
      <h3 class="incidentes__subtitulo">Fallas recurrentes</h3>
      <p class="incidentes__ayuda">El mismo tren o equipo con 3 fallas o más en un mes, en los informes diarios y en los avisos.</p>
      ${recurrentes(d)}
    </div>
    <details class="incidentes__bloque incidentes__plegable">
      <summary><h3 class="incidentes__subtitulo">Así quedó clasificado cada incidente</h3></summary>
      <p class="incidentes__ayuda">Los últimos registros de los informes diarios y la bitácora, con su tipo de falla, sistema, tren o equipo, ubicación y empresa responsable.</p>
      ${d.recientes.length ? clasificados(d.recientes, "Últimos incidentes clasificados") : `<p class="incidentes__vacio">No hay incidentes de los informes diarios para este mantenedor.</p>`}
    </details>
    <details class="incidentes__bloque incidentes__plegable">
      <summary><h3 class="incidentes__subtitulo">Registros por revisar <span class="incidentes__cuenta">${numero(d.revisar.n)}</span></h3></summary>
      ${revisar(d)}
    </details>
    <div class="incidentes__bloque incidentes__carga">
      <h3 class="incidentes__subtitulo">Cargar un informe diario</h3>
      <p class="incidentes__ayuda">PDF del Informe Diario de Operaciones, tal como lo entrega el operador. Sus eventos se leen, se clasifican y aparecen aquí en unos segundos. También se leen solos si se copian a la carpeta de datos.</p>
      <label class="boton boton--punteado incidentes__archivo">
        <input type="file" id="incidentes-archivo" accept=".pdf,application/pdf">
        Elegir PDF
      </label>
      <p class="incidentes__estado" role="status" aria-live="polite"></p>
    </div>`;

  animarLinea(el);
  columnas(el);
  const archivo = el.querySelector("#incidentes-archivo");
  const estado = el.querySelector(".incidentes__estado");
  archivo.addEventListener("change", async () => {
    const pdf = archivo.files[0];
    if (!pdf) return;
    archivo.disabled = true;
    estado.classList.remove("incidentes__estado--error");
    estado.textContent = `Leyendo ${pdf.name}…`;
    try {
      const r = await fetch(url("/api/datos", { nombre: pdf.name }), { method: "POST", body: pdf, headers: { "Content-Type": "application/octet-stream" } });
      const datos = await r.json();
      if (!r.ok) throw new Error(datos.detail ?? `La API respondió ${r.status}`);
      estado.textContent = `Listo: ${pdf.name} ya está en el historial.`;
      api.refrescar();
    } catch (e) {
      estado.classList.add("incidentes__estado--error");
      estado.textContent = `No se pudo: ${e.message}`;
    } finally {
      archivo.disabled = false;
      archivo.value = "";
    }
  });
}

export default seccion({ id: "incidentes", titulo: "Incidentes de la operación", ruta: "/api/incidentes", pintar });
