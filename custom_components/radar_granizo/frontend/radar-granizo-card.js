// Tarjeta de mapa de Radar Granizo Mendoza.
import * as L from "./leaflet.js";

const CSS_URL = new URL("./leaflet.css", import.meta.url).href;
const LAYERS = { dbz: "Reflectividad", granizo: "Granizo" };
const LAYER_ICONS = { dbz: "mdi:radar", granizo: "mdi:weather-hail" };
const CARDINALS = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"];
const cardinal = (deg) => CARDINALS[Math.round(deg / 45) % 8];

const DBZ_SCALE = [
  ["#483d8b", "5"], ["#005a00", "10"], ["#007000", "20"], ["#087fdb", "30"],
  ["#1c47e8", "35"], ["#6e0dc6", "36"], ["#c80f86", "39"], ["#c06487", "42"],
  ["#d2883b", "45"], ["#fac431", "48"], ["#fefa03", "51"], ["#fe9a58", "54"],
  ["#fe5f05", "57"], ["#fd341c", "60"], ["#808080", "65"], ["#d3d3d3", "70"],
];
// Tramos de DBZ_SCALE (desde, hasta) con el nombre de la leyenda oficial.
const DBZ_GROUPS = [
  [0, 3, "Llovizna"], [3, 7, "Lluvia moderada"], [7, 10, "Lluvia fuerte"],
  [10, 12, "Prob. granizo"], [12, 16, "Granizo"],
];
const HAIL_SCALE = [
  ["#006400", "50"], ["#9acd32", "60"], ["#ff7f50", "70"], ["#ff4500", "80"], ["#ff0000", "90"],
];

const STYLE = `
  :host { display: block; height: 100%; }
  ha-card { display: flex; flex-direction: column; height: 100%; overflow: hidden; }
  .status { display: flex; align-items: center; gap: 12px; padding: 12px 16px; }
  .status ha-icon { --mdc-icon-size: 26px; color: var(--tone); flex: none; }
  .title { font-size: 16px; font-weight: 500; line-height: 1.3; }
  .detail { font-size: 14px; line-height: 1.35; color: var(--secondary-text-color); }
  .map { flex: 1; min-height: 260px; isolation: isolate; background: var(--secondary-background-color); }
  .map .leaflet-tile-pane { filter: saturate(0.6); }
  .map.dark .leaflet-tile-pane { filter: invert(1) hue-rotate(180deg) saturate(0.5) contrast(0.8) brightness(1.25); }
  .radar { image-rendering: pixelated; }
  .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; padding: 8px 12px 0; }
  button { font: inherit; font-size: 14px; min-height: 40px; min-width: 40px; border: 0; cursor: pointer;
    border-radius: 20px; padding: 0 14px; color: var(--primary-text-color);
    background: var(--secondary-background-color); }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  button[aria-pressed="true"] { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .play { padding: 0; display: grid; place-items: center; }
  .time { font-variant-numeric: tabular-nums; font-size: 14px; min-width: 42px; text-align: right; }
  input[type="range"] { flex: 4 1 160px; min-width: 120px; height: 40px; accent-color: var(--primary-color); }
  .layers { display: flex; flex: 1 0 auto; gap: 8px; }
  .layers button { flex: 1 0 auto; white-space: nowrap; }
  .scale { display: flex; padding: 8px 16px 12px; }
  .scale span { flex: 1 1 0; min-width: 0; font-size: 10px; white-space: nowrap; color: var(--secondary-text-color); }
  .scale .unit { flex: none; align-self: flex-end; padding-left: 6px; }
  .scale i { display: block; height: 8px; }
  .leaflet-container { font: inherit; }
  ha-card.compacta .status { padding: 8px 8px 8px 14px; }
  .status .text { flex: 1; min-width: 0; }
  .mini { display: flex; flex: none; gap: 2px; padding: 2px; border-radius: 22px;
    background: var(--secondary-background-color); }
  .mini button { padding: 0; width: 40px; min-height: 36px; display: grid; place-items: center; background: none; }
  .mini button[aria-pressed="true"] { background: var(--primary-color); }
  .mini ha-icon { --mdc-icon-size: 20px; color: inherit; }
  /* Se ajusta al alto de la tarjeta, pero nunca queda en cero (tableros sin alto fijo). */
  ha-card.compacta .map { min-height: 140px; }
  ha-card.compacta .controls { display: none; }
  ha-card.compacta .scale { padding: 6px 14px 8px; }
  .scale.grupos { gap: 2px; }
  .scale.grupos span { white-space: normal; line-height: 1.2; }
  .scale.grupos b { display: flex; height: 8px; margin-bottom: 2px; }
  .scale.grupos b i { flex: 1; height: auto; }
  .leaflet-control-attribution { font-size: 10px; }
`;

// Mapa de calles servido por el propio Home Assistant (2026.10 o posterior).
const HaTiles = L.GridLayer.extend({
  initialize(getHass, options) {
    this._getHass = getHass;
    L.setOptions(this, options);
  },
  createTile({ z, x, y }, done) {
    const img = document.createElement("img");
    img.alt = "";
    this._getHass()
      .fetchWithAuth(`/api/map_tiles/raster/${z}/${x}/${y}.png`)
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const url = URL.createObjectURL(await r.blob());
        img.onload = () => {
          URL.revokeObjectURL(url);
          done(null, img);
        };
        img.src = url;
      })
      .catch((err) => done(err, img));
    return img;
  },
});

class RadarGranizoCard extends HTMLElement {
  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    if (config.capa && !LAYERS[config.capa]) {
      throw new Error('"capa" debe ser "dbz" o "granizo"');
    }
    if (config.compacta !== undefined && typeof config.compacta !== "boolean") {
      throw new Error('"compacta" debe ser true o false');
    }
    this._config = { capa: "dbz", zoom: 8, compacta: false, ...config };
    this._kind = this._config.capa;
  }

  getCardSize() {
    return this._config?.compacta ? 4 : 8;
  }

  getGridOptions() {
    return this._config?.compacta
      ? { columns: 12, rows: 5, min_columns: 6, min_rows: 4 }
      : { columns: 12, rows: 8, min_columns: 6, min_rows: 6 };
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first && this.isConnected) this._start();
    const dark = !!hass.themes?.darkMode;
    if (this._map && dark !== this._dark) this._setTiles(dark);
  }

  connectedCallback() {
    if (this._hass) this._start();
  }

  disconnectedCallback() {
    this._alive = false;
    this._stop();
    clearTimeout(this._retry);
    this._unsub?.then((fn) => fn?.()).catch(() => {});
    this._unsub = undefined;
    this._resize?.disconnect();
    this._map?.remove();
    this._map = undefined;
    this._tiles = undefined;
    this._overlay = undefined;
    for (const url of Object.values(this._urls || {})) {
      Promise.resolve(url).then((u) => u && URL.revokeObjectURL(u));
    }
    this._urls = {};
  }

  _start() {
    if (this._alive) return;
    this._alive = true;
    this._urls = {};
    this._index = undefined;
    this._fitted = false;
    this._render();
    this._subscribe();
  }

  _render() {
    const root = this.shadowRoot || this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <link rel="stylesheet" href="${CSS_URL}">
      <style>${STYLE}</style>
      <ha-card class="${this._config.compacta ? "compacta" : ""}">
        <div class="status" role="status">
          <ha-icon icon="mdi:radar"></ha-icon>
          <div class="text"><div class="title">Cargando el radar…</div><div class="detail"></div></div>
          ${this._config.compacta
            ? `<div class="mini" role="group" aria-label="Capa del radar">${Object.entries(LAYERS)
                .map(([k, name]) =>
                  `<button class="layer" data-kind="${k}" aria-label="${name}" title="${name}"><ha-icon icon="${LAYER_ICONS[k]}"></ha-icon></button>`)
                .join("")}</div>`
            : ""}
        </div>
        <div class="map"></div>
        <div class="controls">
          <button class="play" aria-label="Reproducir"><ha-icon icon="mdi:play"></ha-icon></button>
          <input type="range" min="0" max="0" value="0" step="1" aria-label="Hora de la imagen">
          <span class="time"></span>
          <div class="layers">
            ${Object.entries(LAYERS)
              .map(([k, name]) => `<button class="layer" data-kind="${k}">${name}</button>`)
              .join("")}
          </div>
        </div>
        <div class="scale"></div>
      </ha-card>`;
    this._$ = (sel) => root.querySelector(sel);
    this._$(".play").onclick = () => (this._timer ? this._stop() : this._play());
    this._$("input").oninput = (ev) => {
      this._stop();
      this._show(Number(ev.target.value));
    };
    root.querySelectorAll(".layer").forEach((b) => {
      b.onclick = () => {
        this._kind = b.dataset.kind;
        this._drawLayerButtons();
        this._setFrames(true);
      };
    });
    this._drawLayerButtons();

    this._map = L.map(this._$(".map"), { zoomControl: true });
    this._map.attributionControl.setPrefix(false);
    this._map.setView([-34.6, -68.3], this._config.zoom);
    this._marks = L.layerGroup().addTo(this._map);
    this._setTiles(!!this._hass.themes?.darkMode);
    this._resize = new ResizeObserver(() => this._map?.invalidateSize());
    this._resize.observe(this._$(".map"));
  }

  _drawLayerButtons() {
    this.shadowRoot.querySelectorAll(".layer").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.kind === this._kind));
    });
    const hail = this._kind === "granizo";
    const scale = this._$(".scale");
    scale.classList.toggle("grupos", !!this._config.compacta && !hail);
    if (this._config.compacta && !hail) {
      // En compacto, la reflectividad se agrupa con palabras, como la leyenda oficial.
      scale.innerHTML = DBZ_GROUPS.map(
        ([from, to, name]) =>
          `<span style="flex:${to - from} 1 0"><b>${DBZ_SCALE.slice(from, to)
            .map(([c]) => `<i style="background:${c}"></i>`)
            .join("")}</b>${name}</span>`
      ).join("");
      return;
    }
    scale.innerHTML = (hail ? HAIL_SCALE : DBZ_SCALE)
      .map(([c, v]) => `<span><i style="background:${c}"></i>${v}</span>`)
      .join("") + `<span class="unit">${hail ? "%" : "dBZ"}</span>`;
  }

  _setTiles(dark) {
    this._dark = dark;
    this._$(".map").classList.toggle("dark", dark);
    if (!this._tiles) {
      this._tiles = new HaTiles(() => this._hass, {
        maxZoom: 18,
        attribution: "© Colaboradores de OpenStreetMap · Radar: Contingencias Climáticas, Mendoza",
      }).addTo(this._map);
    }
    if (this._data) this._drawMarks();
  }

  _subscribe() {
    this._unsub = this._hass.connection.subscribeMessage((data) => this._update(data), {
      type: "radar_granizo/subscribe",
    });
    this._unsub.catch(() => {
      if (!this._alive) return;
      this._setStatus("mdi:radar", "var(--disabled-text-color)", "Radar no disponible",
        "La integración Radar Granizo no está lista. Reintentando…");
      this._retry = setTimeout(() => this._alive && this._subscribe(), 15000);
    });
  }

  _setStatus(icon, tone, title, detail) {
    this._$(".status ha-icon").setAttribute("icon", icon);
    this._$(".status").style.setProperty("--tone", tone);
    this._$(".title").textContent = title;
    this._$(".detail").textContent = detail;
  }

  _update(data) {
    if (!this._alive || !this._map) return;
    this._data = data;
    this._drawStatus();
    this._drawMarks();
    if (!this._fitted) {
      this._fitted = true;
      this._map.setView(data.home, this._config.zoom);
    }
    this._setFrames(false);
  }

  _hour(date) {
    return date.toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit", hour12: false });
  }

  _drawStatus() {
    const { status, cells, eta, radius, time } = this._data;
    // La principal: la que viene hacia la ubicación, o la más cercana.
    const near = cells[this._data.main ?? 0];
    const where = near
      ? `A ${Math.round(near.distance)} km al ${cardinal(near.bearing)}, ${near.probability} % o más de probabilidad` +
        (near.heading != null ? `. Va hacia el ${cardinal(near.heading)} a ${near.speed} km/h` : "")
      : "";
    const red = "var(--error-color)";
    const orange = "var(--warning-color)";
    const views = {
      sin_datos: ["mdi:radar", "var(--disabled-text-color)", "Sin datos del radar",
        time ? `Última imagen: ${new Date(time).toLocaleDateString("es-AR")} ${this._hour(new Date(time))}. No se puede saber si hay granizo.`
          : "Todavía no hay imágenes."],
      sin_granizo: ["mdi:shield-check-outline", "var(--success-color)", "Sin granizo probable", "En toda la zona que cubre el radar"],
      lejos: ["mdi:weather-hail", "var(--info-color)", `Granizo probable, fuera de tu radio de ${radius} km`, where],
      en_radio: ["mdi:weather-hail", orange, "Granizo probable dentro de tu radio", where],
      viene: ["mdi:home-alert", red,
        eta != null ? `Viene hacia tu casa: unos ${Math.max(1, Math.round(eta))} min` : "Viene hacia tu casa", where],
      encima: ["mdi:alert", red, "Granizo probable encima tuyo", where],
    };
    this._setStatus(...(views[status] || views.sin_datos));
  }

  _drawMarks() {
    const { home, radius, cells } = this._data;
    this._marks.clearLayers();
    const line = this._dark ? "#ffffff" : "#1b2733";
    const add = (layer) => layer.addTo(this._marks);
    add(L.circle(home, { radius: radius * 1000, color: line, weight: 2, dashArray: "6 6", fill: false, interactive: false }));
    add(L.circleMarker(home, { radius: 6, color: "#fff", weight: 2, fillColor: "#1565c0", fillOpacity: 1 }))
      .bindTooltip("Tu ubicación");
    for (const cell of cells) {
      const color = cell.hits ? "#d50000" : line;
      const size = Math.max(4000, Math.sqrt(cell.area / Math.PI) * 1500);
      const text = document.createElement("span");
      text.textContent = `${cell.probability} % o más, a ${Math.round(cell.distance)} km` +
        (cell.speed != null ? `, ${cell.speed} km/h` : "");
      add(L.circle([cell.lat, cell.lon], { radius: size, color, weight: 2, fill: true, fillOpacity: 0 })).bindTooltip(text);
      if (cell.track.length) {
        add(L.polyline(cell.track, { color, weight: 2, interactive: false }));
        cell.track.slice(1).forEach((p, i) =>
          add(L.circleMarker(p, { radius: 3, color, fillColor: color, fillOpacity: 1 })).bindTooltip(`en ${(i + 1) * 10} min`)
        );
      }
    }
  }

  // --- Imágenes y animación ---

  _stamps() {
    return this._data?.frames[this._kind] || [];
  }

  _date(stamp) {
    const p = stamp.match(/^(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)(\d\d)$/);
    return new Date(Date.UTC(p[1], p[2] - 1, p[3], p[4], p[5], p[6]));
  }

  _setFrames(reset) {
    const stamps = this._stamps();
    const keep = new Set(Object.entries(this._data?.frames || {}).flatMap(([k, s]) => s.map((x) => `${k}/${x}`)));
    for (const key of Object.keys(this._urls)) {
      if (keep.has(key)) continue;
      const old = this._urls[key];
      delete this._urls[key];
      Promise.resolve(old).then((u) => u && URL.revokeObjectURL(u));
    }
    const wasLast = reset || this._index === undefined || this._index >= this._count - 1;
    const index = wasLast ? stamps.length - 1 : Math.max(0, stamps.indexOf(this._stamp));
    this._count = stamps.length;
    this._$("input").max = Math.max(0, stamps.length - 1);
    if (!this._timer || reset) this._show(index);
  }

  _url(stamp) {
    const key = `${this._kind}/${stamp}`;
    this._urls[key] ??= this._hass
      .fetchWithAuth(`/api/radar_granizo/${key}.png`)
      .then(async (r) => (r.ok ? URL.createObjectURL(await r.blob()) : null))
      .catch(() => null)
      .then((url) => {
        if (!url) delete this._urls[key];
        return url;
      });
    return this._urls[key];
  }

  async _show(index) {
    const stamp = this._stamps()[index];
    if (!stamp) {
      this._overlay?.remove();
      this._overlay = undefined;
      this._$(".time").textContent = "";
      return;
    }
    this._index = index;
    this._stamp = stamp;
    this._$("input").value = index;
    this._$(".time").textContent = this._hour(this._date(stamp));
    const token = (this._token = {});
    const url = await this._url(stamp);
    if (!url || token !== this._token || !this._map) return;
    if (this._overlay && this._map.hasLayer(this._overlay)) this._overlay.setUrl(url);
    else {
      this._overlay = L.imageOverlay(url, this._data.bounds, { opacity: 0.75, className: "radar", interactive: false }).addTo(this._map);
    }
  }

  async _play() {
    const stamps = this._stamps();
    if (stamps.length < 2) return;
    const button = this._$(".play");
    button.innerHTML = '<ha-icon icon="mdi:pause"></ha-icon>';
    button.setAttribute("aria-label", "Pausar");
    this._timer = -1;
    for (let i = 0; i < stamps.length && this._timer && this._alive; i += 4) {
      await Promise.all(stamps.slice(i, i + 4).map((s) => this._url(s)));
    }
    if (!this._timer || !this._alive) return;
    let index = this._index >= this._stamps().length - 1 ? -1 : this._index;
    const tick = () => {
      const last = this._stamps().length - 1;
      index = index >= last ? 0 : index + 1;
      this._show(index);
      this._timer = setTimeout(tick, index >= last ? 1500 : 250);
    };
    tick();
  }

  _stop() {
    if (this._timer > 0) clearTimeout(this._timer);
    this._timer = undefined;
    const button = this.shadowRoot?.querySelector(".play");
    if (button) {
      button.innerHTML = '<ha-icon icon="mdi:play"></ha-icon>';
      button.setAttribute("aria-label", "Reproducir");
    }
  }
}

if (!customElements.get("radar-granizo-card")) {
  customElements.define("radar-granizo-card", RadarGranizoCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "radar-granizo-card",
    name: "Radar Granizo Mendoza",
    description: "Radar animado sobre el mapa, con tu radio de aviso y la trayectoria estimada.",
  });
}
