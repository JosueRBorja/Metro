const MANTENEDORES = [
  { id: "TODOS", sistemas: "Los cinco mantenedores juntos." },
  { id: "ALSTOM", sistemas: "ALSTOM mantiene la señalización ferroviaria." },
  { id: "CAF", sistemas: "CAF mantiene el material rodante." },
  { id: "SIEMENS", sistemas: "SIEMENS mantiene la energía." },
  { id: "EOMMT", sistemas: "EOMMT mantiene el recaudo (SIR) y MIN." },
  { id: "CFMQ", sistemas: "CFMQ mantiene el resto: infraestructura, escaleras, ascensores, ventilación y otros." },
];

const RUTAS = new Set(["/api/linea", "/api/salud", "/api/filtros", "/api/tiempos", "/api/fallas", "/api/incidentes", "/api/incidentes/preguntar", "/api/chat"]);
const BASE = new URLSearchParams(location.search).get("api") ?? "";
// el nombre del archivo y los números de OT vienen del libro subido: se escapan antes de ponerlos en la página
const escapar = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

// Enlaces de descarga: el Excel de tiempos sigue al mantenedor elegido
function pintarDescargas(api) {
  const enlace = (archivo, params = {}) => {
    const url = new URL(`${BASE}/api/descargas/${archivo}`, location.href);
    for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);
    return url.href;
  };
  const nombre = document.getElementById("nombre-mantenedor");
  const actualizar = (m) => {
    for (const a of document.querySelectorAll("[data-archivo]")) {
      a.href = a.dataset.archivo === "mantenedores" ? enlace("mantenedores", { mantenedor: m }) : enlace(a.dataset.archivo);
    }
    nombre.textContent = m === "TODOS" ? "todos los mantenedores" : m;
  };
  actualizar(api.estado.mantenedor);
  api.alCambiar(actualizar);
}

function crearApi() {
  const oyentes = new Set();
  // filtros: falla, estacion, semana, desde, hasta; se suman a todos los pedidos
  const estado = { mantenedor: "TODOS", filtros: {} };
  const avisar = () => {
    for (const fn of oyentes) {
      try { fn(estado.mantenedor); } catch (e) { console.error(e); }
    }
  };

  return {
    estado,
    async get(ruta, params = {}) {
      if (!RUTAS.has(ruta)) throw new Error(`Ruta no permitida: ${ruta}`);
      const url = new URL(BASE + ruta, location.href);
      for (const [k, v] of Object.entries({ ...estado.filtros, ...params })) if (v) url.searchParams.set(k, v);
      const r = await fetch(url, { headers: { Accept: "application/json" } });
      if (!r.ok) throw new Error(`${ruta} respondió ${r.status}`);
      return r.json();
    },
    // vuelve a pedir todo con el mismo mantenedor, cuando cambian los datos de origen
    refrescar: avisar,
    alCambiar(fn) {
      oyentes.add(fn);
      return () => oyentes.delete(fn);
    },
    _fijar(mantenedor) {
      if (estado.mantenedor === mantenedor) return;
      estado.mantenedor = mantenedor;
      avisar();
    },
    _filtrar(filtros) {
      estado.filtros = Object.fromEntries(Object.entries(filtros).filter(([, v]) => v));
      avisar();
    },
  };
}

function pintarSelector(api) {
  const caja = document.querySelector(".selector__opciones");
  const sistemas = document.getElementById("sistemas");
  const mostrarSistemas = (id) => {
    const m = MANTENEDORES.find((x) => x.id === id);
    sistemas.textContent = m.sistemas;
  };

  for (const m of MANTENEDORES) {
    const label = document.createElement("label");
    label.className = "selector__opcion";
    label.innerHTML = `<input type="radio" name="mantenedor" value="${m.id}"><span>${m.id === "TODOS" ? "Todos" : m.id}</span>`;
    const input = label.querySelector("input");
    input.checked = m.id === api.estado.mantenedor;
    input.addEventListener("change", () => {
      api._fijar(m.id);
      mostrarSistemas(m.id);
    });
    caja.append(label);
  }
  mostrarSistemas(api.estado.mantenedor);
}

async function pintarModo(api) {
  try {
    const salud = await api.get("/api/salud");
    // con datos de prueba se avisa en el pie, para que nadie los lea como del Metro
    document.getElementById("aviso-datos").hidden = salud.modo === "real";
    const modo = document.getElementById("modo");
    // con los datos reales no se marca nada; la fuente va al pie
    modo.textContent = "Datos de prueba";
    modo.hidden = salud.modo === "real";
    const s = salud.semanas ?? [];
    if (s.length) {
      const [anio, desde] = s[0].split("_");
      const hasta = s[s.length - 1].split("_")[1];
      document.getElementById("bajada").textContent =
        `Consulta qué fallas podrían repetirse en la Primera Línea. Historial disponible: semanas ${Number(desde)} a ${Number(hasta)} de ${anio}.`;
    }
  } catch (e) {
    console.warn(e.message);
  }
}

function estadoNoDisponible(el, motivo) {
  el.innerHTML = `<div class="estado estado--error"><strong>Sección no disponible</strong><span>${motivo}</span></div>`;
}

// la versión de la página viaja a cada sección, para que el navegador no use una copia vieja
const VERSION = new URL(import.meta.url).searchParams.get("v");

async function montarModulos(api) {
  const montados = [];
  for (const el of document.querySelectorAll("[data-modulo]")) {
    try {
      const modulos = await import(VERSION ? `${el.dataset.modulo}?v=${VERSION}` : el.dataset.modulo);
      const modulo = modulos[el.dataset.exportacion ?? "default"];
      await modulo.mount(el, api);
      montados.push(modulo);
    } catch (e) {
      console.warn(`No se pudo montar ${el.dataset.modulo}: ${e.message}`);
      estadoNoDisponible(el, "Este módulo todavía no está listo.");
    }
  }
  addEventListener("pagehide", () => {
    for (const m of montados) {
      try { m.unmount(); } catch (e) { console.error(e); }
    }
  });
}

// Trama de puntos de imprenta: el radio de cada punto sigue ondas amplias
function trama(lienzo, { color, paso, rMin, rMax, borde = false }) {
  const dibujar = () => {
    const { width: w, height: h } = lienzo.getBoundingClientRect();
    if (!w || !h) return;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    lienzo.width = Math.round(w * dpr);
    lienzo.height = Math.round(h * dpr);
    const ctx = lienzo.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.fillStyle = color;
    for (let y = paso / 2; y < h; y += paso) {
      for (let x = paso / 2; x < w; x += paso) {
        const u = x / w, v = y / h;
        let k = 0.5 + 0.28 * Math.sin(u * 7.1 + v * 3.3) + 0.22 * Math.sin(u * 2.3 - v * 6.4 + 1.7);
        if (borde) k *= Math.sin(Math.PI * u) * Math.sin(Math.PI * v); // se desvanece hacia los bordes
        const r = rMin + (rMax - rMin) * Math.max(0, Math.min(1, k)) ** 1.6;
        if (r < 0.4) continue;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  };
  dibujar();
  new ResizeObserver(() => requestAnimationFrame(dibujar)).observe(lienzo);
}

function pintarTramas() {
  const rojo = getComputedStyle(document.documentElement).getPropertyValue("--rojo").trim();
  const portada = document.querySelector(".portada__puntos");
  if (portada) trama(portada, { color: rojo, paso: 12, rMin: 0, rMax: 6 });
  const cierre = document.querySelector(".cierre");
  if (cierre) {
    const atmosfera = document.createElement("canvas");
    atmosfera.className = "cierre__atmosfera";
    atmosfera.setAttribute("aria-hidden", "true");
    cierre.prepend(atmosfera);
    trama(atmosfera, { color: "rgb(23 41 95 / 0.07)", paso: 24, rMin: 3, rMax: 11, borde: true });
  }
}

pintarTramas();
// el tren avanza a medida que se baja por la portada (0 arriba, 1 cuando la portada salió)
{
  const portada = document.querySelector(".portada");
  const tren = document.querySelector(".tren");
  let pendiente = false;
  const mover = () => {
    pendiente = false;
    const avance = Math.min(1, Math.max(0, scrollY / Math.max(1, portada.offsetTop + portada.offsetHeight)));
    tren.style.setProperty("--avance", avance.toFixed(4));
  };
  addEventListener("scroll", () => { if (!pendiente) { pendiente = true; requestAnimationFrame(mover); } }, { passive: true });
  mover();
}
function navegarVistas() {
  const vistas = [...document.querySelectorAll("[data-vista]")];
  const enlaces = document.querySelectorAll(".barra__vistas a");
  const portada = document.querySelector("[data-portada]");
  const filtros = document.querySelector(".filtros-compartidos");
  let activa = vistas[0];

  const mostrar = () => {
    const destino = document.getElementById(location.hash.slice(1));
    const siguiente = destino?.closest("[data-vista]") ?? (destino?.id === "contenido" ? activa : vistas[0]);
    const moverFoco = siguiente !== activa && activa.contains(document.activeElement);
    activa = siguiente;
    for (const vista of vistas) vista.hidden = vista !== activa;
    for (const enlace of enlaces) {
      if (enlace.hash === `#${activa.id}`) enlace.setAttribute("aria-current", "page");
      else enlace.removeAttribute("aria-current");
    }
    portada.hidden = activa.id !== "pronostico";
    filtros.hidden = activa.id === "ingresar";

    if (moverFoco) {
      const encabezado = activa.querySelector("h1, h2");
      encabezado.tabIndex = -1;
      encabezado.focus({ preventScroll: true });
    }
    if (destino?.closest("[data-vista]") && destino !== activa) destino.scrollIntoView();
    else if (destino?.id !== "contenido") window.scrollTo(0, 0);
  };

  addEventListener("hashchange", mostrar);
  mostrar();
}

// Filtros por falla, estación, semana y fechas: cambian lo que muestran todas las secciones
function pintarFiltros(api) {
  const form = document.getElementById("filtros");
  const campo = (n) => form.elements.namedItem(n);
  const activos = document.getElementById("filtros-activos");
  const sistemas = document.getElementById("sistemas");
  const n = (v) => v.toLocaleString("es-EC");
  const opcion = (valor, texto) => `<option value="${escapar(valor)}">${escapar(texto)}</option>`;
  const llenar = (nombre, primera, filas) => {
    const sel = campo(nombre);
    const antes = sel.value;
    sel.innerHTML = opcion("", primera) + filas.join("");
    // si lo elegido ya no está en los datos, se suelta
    sel.value = [...sel.options].some((o) => o.value === antes) ? antes : "";
  };
  const resumir = () => {
    const f = api.estado.filtros;
    const partes = [f.falla, f.estacion, f.semana && `semana ${Number(f.semana.split("_")[1])}`,
      (f.desde || f.hasta) && `${f.desde ?? "…"} a ${f.hasta ?? "…"}`].filter(Boolean);
    // con filtros, el aviso ocupa el lugar de la descripción del mantenedor: el selector no crece
    activos.hidden = !partes.length;
    sistemas.hidden = partes.length > 0;
    activos.querySelector("span").textContent = partes.join(" · ");
    activos.querySelector("span").title = partes.join(" · ");
  };
  const cargar = async () => {
    try {
      const o = await api.get("/api/filtros", {});
      llenar("falla", "Todas las fallas", o.fallas.map((x) => opcion(x.falla, `${x.falla} (${n(x.n)})`)));
      llenar("estacion", "Todas", o.estaciones.map((x) => opcion(x.estacion, `${x.estacion.replace(/^Estación /, "")} (${n(x.n)})`)));
      llenar("semana", "Todas", o.semanas.map((s) => opcion(s, `Semana ${Number(s.split("_")[1])}`)));
      for (const c of ["desde", "hasta"]) {
        campo(c).min = o.desde ?? "";
        campo(c).max = o.hasta ?? "";
      }
    } catch (e) {
      console.warn(e.message);
    }
  };
  const aplicar = () => {
    api._filtrar(Object.fromEntries(["falla", "estacion", "semana", "desde", "hasta"].map((k) => [k, campo(k).value])));
    resumir();
  };
  form.addEventListener("change", aplicar);
  form.addEventListener("submit", (e) => e.preventDefault());
  // el reset deja los campos vacíos después del evento: se aplica en la vuelta siguiente
  form.addEventListener("reset", () => setTimeout(aplicar));
  activos.querySelector("button").addEventListener("click", () => form.reset());
  cargar();
  return cargar;
}

// Datos vivos: si la API recalculó (libro nuevo, editado o quitado), la página se vuelve a pintar
function vigilarDatos(api, alCambiar) {
  let version = null;
  const revisar = async () => {
    try {
      const r = await fetch(new URL(`${BASE}/api/salud`, location.href), { cache: "no-store" });
      const { generado_en } = await r.json();
      if (version && generado_en !== version) {
        api.refrescar();
        pintarModo(api);
        alCambiar();
      }
      version = generado_en;
    } catch (e) {
      console.warn(e.message);
    }
  };
  revisar();
  setInterval(() => { if (!document.hidden) revisar(); }, 4000);
  return revisar;
}

function pintarDatos(api, recargarFiltros) {
  const url = (ruta) => new URL(`${BASE}${ruta}`, location.href);
  const estado = document.getElementById("datos-estado");
  const caja = document.getElementById("datos-agregados");
  const lista = document.getElementById("datos-lista");
  const archivo = document.getElementById("datos-archivo");
  const escenarios = document.getElementById("escenarios");
  if (new URLSearchParams(location.search).has("demo")) {
    escenarios.closest(".datos__bloque").hidden = false;
  }
  const revision = document.getElementById("datos-revision");
  let ordenesAntes = null;
  const n = (v) => v.toLocaleString("es-EC");
  // qué trajo el libro subido y qué registros vienen incompletos
  const revisarLibro = (r) => {
    revision.hidden = !r;
    if (!r) return;
    const semanas = r.semanas.map((s) => Number(s.split("_")[1]));
    const cabeza = `<p><strong>${escapar(r.archivo)}</strong>: ${n(r.ordenes)} órdenes de la${semanas.length > 1 ? "s semanas" : " semana"} ${semanas.join(", ")}.</p>`;
    if (!r.incompletos) {
      revision.className = "datos__revision";
      revision.innerHTML = `${cabeza}<p>Todos los registros vienen completos.</p>`;
      return;
    }
    revision.className = "datos__revision datos__revision--aviso";
    revision.innerHTML = `${cabeza}
      <p><strong>${n(r.incompletos)} ${r.incompletos === 1 ? "registro incompleto" : "registros incompletos"}:</strong>
      ${[...(r.sin_fecha_falla ? [`${n(r.sin_fecha_falla)} sin fecha de falla (no se usaron)`] : []), ...r.faltas.map((f) => `${n(f.n)} ${f.texto}`)].join("; ")}.
      Se cuentan en las fallas y en la predicción, pero no en los tiempos de atención.</p>
      <p class="datos__ayuda">Por ejemplo: ${r.ejemplos.map((e) => `${/^fila/.test(e.id_ot) ? "" : "OT "}${escapar(e.id_ot)} (${e.faltas.join(", ")})`).join("; ")}.</p>`;
  };
  const avisar = (texto, error = false) => {
    estado.textContent = texto;
    estado.classList.toggle("datos__estado--error", error);
  };
  const mostrar = (datos) => {
    ordenesAntes = datos.n_eventos ?? ordenesAntes;
    caja.hidden = !datos.agregados.length;
    lista.textContent = datos.agregados.join(", ");
    for (const b of escenarios.querySelectorAll("[data-activo]")) {
      b.dataset.activo = datos.agregados.includes(`escenario-${b.dataset.escenario}.xlsx`);
      b.textContent = b.dataset.activo === "true" ? "Escenario aplicado" : "Probar escenario";
    }
  };
  const enviar = async (metodo, ruta, cuerpo) => {
    const r = await fetch(url(ruta), { method: metodo, body: cuerpo, headers: cuerpo ? { "Content-Type": "application/octet-stream" } : {} });
    const datos = await r.json();
    if (!r.ok) throw new Error(datos.detail ?? `La API respondió ${r.status}`);
    return datos;
  };
  // pasos: [{ metodo, ruta, cuerpo, mensaje }]; se envían uno tras otro y la página se recalcula al final
  const pedir = async (pasos) => {
    const botones = document.querySelectorAll(".datos button, .datos input");
    botones.forEach((b) => { b.disabled = true; });
    const antes = ordenesAntes;
    const fallidos = [];
    let datos = null;
    try {
      for (const p of pasos) {
        avisar(p.mensaje);
        try {
          datos = await enviar(p.metodo, p.ruta, p.cuerpo);
          if (pasos.length === 1) revisarLibro(datos.revision);
        } catch (e) {
          fallidos.push(`${p.nombre ?? "el pedido"}: ${e.message}`);
        }
      }
      if (!datos) throw new Error(fallidos.join("; "));
      mostrar(datos);
      if (pasos.length > 1) revisarLibro(null);
      const cambio = antes != null && antes !== datos.n_eventos ? ` (antes ${n(antes)})` : "";
      const subidos = pasos.length > 1 ? `Se agregaron ${n(pasos.length - fallidos.length)} de ${n(pasos.length)} archivos. ` : "";
      avisar(`${subidos}Listo: la página ya usa ${n(datos.n_eventos)} órdenes${cambio}. Tiempos, fallas, filtros y predicción se recalcularon.${fallidos.length ? ` No se pudo: ${fallidos.join("; ")}.` : ""}`, fallidos.length > 0);
      await revisar();
    } catch (e) {
      avisar(`No se pudo: ${e.message}`, true);
    } finally {
      botones.forEach((b) => { b.disabled = false; });
    }
  };
  const revisar = vigilarDatos(api, () => {
    recargarFiltros();
    fetch(url("/api/datos")).then((r) => r.json()).then(mostrar).catch(() => {});
  });
  archivo.addEventListener("change", () => {
    const lista = [...archivo.files];
    if (!lista.length) return;
    pedir(lista.map((f, i) => ({ metodo: "POST", ruta: `/api/datos?nombre=${encodeURIComponent(f.name)}`, cuerpo: f, nombre: f.name,
      mensaje: `Subiendo ${f.name}${lista.length > 1 ? ` (${i + 1} de ${lista.length})` : ""}…` })));
    archivo.value = "";
  });
  document.getElementById("datos-quitar").addEventListener("click", () =>
    pedir([{ metodo: "DELETE", ruta: "/api/datos", mensaje: "Quitando los datos agregados…" }]));
  fetch(url("/api/datos")).then((r) => r.json()).then((datos) => {
    escenarios.innerHTML = datos.escenarios.map((e, i) => `
      <li class="escenario">
        <span class="escenario__etiqueta">Escenario ${i + 1}</span>
        <div>
          <h4 class="escenario__titulo">${e.titulo}</h4>
          <p class="escenario__detalle">${e.detalle} Empieza el día después del último aviso cargado.</p>
        </div>
        <div class="escenario__acciones">
          <button type="button" class="boton boton--punteado" data-escenario="${e.id}" data-activo="false">Probar escenario</button>
          <a class="escenario__libro" href="${url(`/api/escenarios/${e.id}`).href}" download>Ver el libro</a>
        </div>
      </li>`).join("");
    for (const b of escenarios.querySelectorAll("[data-escenario]")) {
      b.addEventListener("click", () => pedir([{ metodo: "POST", ruta: `/api/escenarios/${b.dataset.escenario}`, mensaje: "Aplicando el escenario…" }]));
    }
    mostrar(datos);
  }).catch(() => avisar("No se pudo consultar el estado de los archivos. Vuelve a cargar la página.", true));
}

navegarVistas();
const api = crearApi();
pintarSelector(api);
pintarDescargas(api);
pintarModo(api);
montarModulos(api);
pintarDatos(api, pintarFiltros(api));
