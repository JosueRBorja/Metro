export const cargando = (el, texto = "Cargando datos…") => {
  el.innerHTML = `<div class="estado estado--cargando"><span>${texto}</span></div>`;
};

export const error = (el, e) => {
  el.innerHTML = `<div class="estado estado--error"><strong>No se pudieron cargar los datos</strong><span>${texto(e.message)}</span></div>`;
};

// los textos de la API salen de celdas del libro: se escapan antes de ir a innerHTML
const ENTIDADES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const texto = (v) => String(v ?? "").replace(/[&<>"']/g, (ch) => ENTIDADES[ch]);

export const token = (nombre) => getComputedStyle(document.documentElement).getPropertyValue(nombre).trim();

export const numero = (n, dec = 0) =>
  n == null ? "—" : n.toLocaleString("es-EC", { maximumFractionDigits: dec });

// Duración en unidades enteras: «1 h 12 min» y no «1,2 h», que se lee como 1 h 20 min
export const duracion = (min) => {
  if (min == null) return "sin datos";
  const seg = Math.round(min * 60);
  if (seg < 60) return `${seg} s`;
  const m = Math.round(min);
  if (m < 60) return `${m} min`;
  const [unidad, resto, grande, chica, base] = m < 1440 ? [60, m % 60, "h", "min", 60] : [1440, Math.round((m % 1440) / 60), "d", "h", 1440];
  const entero = Math.floor(m / base);
  if (resto === 0) return `${entero} ${grande}`;
  if (unidad === 1440 && resto === 24) return `${entero + 1} d`;
  return `${entero} ${grande} ${resto} ${chica}`;
};

export function seccion({ id, titulo, ruta, pintar }) {
  let el = null;
  let quitar = null;
  let pedido = 0;

  async function cargar(api) {
    const mio = ++pedido;
    cargando(el);
    try {
      const datos = await api.get(ruta, { mantenedor: api.estado.mantenedor });
      if (mio === pedido && el) pintar(el, datos, api);
    } catch (e) {
      if (mio === pedido && el) error(el, e);
    }
  }

  return {
    id,
    titulo,
    async mount(destino, api) {
      el = destino;
      quitar = api.alCambiar(() => cargar(api));
      await cargar(api);
    },
    unmount() {
      quitar?.();
      quitar = null;
      if (el) el.innerHTML = "";
      el = null;
    },
  };
}
