/*
 * Tarjeta de Ha-Naturgy.
 *
 * Encuentra sola las entidades de la integración. Todo el texto se inserta como
 * texto, nunca como HTML.
 */
const DOMAIN = "naturgy_energia";
const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const FAMILY = { luz: ["Luz", "mdi:lightning-bolt"], gas: ["Gas", "mdi:fire"] };

const STYLE = `
:host {
  --n-1: #257de0; --n-2: #f47230; --n-3: #00b894; --n-track: #cce3fd;
  --n-good: #0aac23;
  --n-bg: var(--ha-card-background, var(--card-background-color, #fff));
  --n-ink: var(--primary-text-color, #191919);
  --n-ink2: var(--secondary-text-color, #666);
  --n-line: var(--divider-color, #e0e0e0);
  --n-soft: color-mix(in srgb, var(--n-ink) 5%, transparent);
  display: block;
}
:host([dark]) { --n-1: #338ced; --n-2: #e76624; --n-3: #00a888; --n-track: #0f4a96; }
* { box-sizing: border-box; }
ha-card { overflow: hidden; color: var(--n-ink); container-type: inline-size; position: relative; }
button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; }
button:focus-visible, .col:focus-visible { outline: 2px solid var(--n-1); outline-offset: 2px; }

.head { display: flex; align-items: center; gap: 12px; padding: 16px; color: #fff;
  background: linear-gradient(120deg, #003a78, #0061b8 60%, #0a78d6); }
.head .logo { width: 44px; height: 44px; padding: 5px; border-radius: 12px; background: #fff; flex: none; }
.head .t { flex: 1; min-width: 0; }
.head h2 { margin: 0; font-size: 1.15rem; font-weight: 600; line-height: 1.3; }
.head small { opacity: .85; font-size: .78rem; }
.head button { width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center; }
.head button:hover { background: #ffffff26; }
.head button[disabled] { opacity: .5; cursor: default; }

.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 12px 16px 0; }
.tabs { display: flex; gap: 4px; overflow-x: auto; flex: 1 1 auto; scrollbar-width: none; }
.tabs button { padding: 8px 14px; border-radius: 999px; white-space: nowrap; font-size: .88rem; color: var(--n-ink2); }
.tabs button:hover { background: var(--n-soft); }
.tabs button[aria-selected="true"] { background: color-mix(in srgb, var(--n-1) 16%, transparent); color: var(--n-ink); font-weight: 600; }
select { font: inherit; font-size: .88rem; color: var(--n-ink); background: var(--n-bg);
  border: 1px solid var(--n-line); border-radius: 8px; padding: 7px 8px; }

.body { padding: 16px; display: grid; gap: 20px; }
.body > * { min-width: 0; }
h3 { margin: 0 0 10px; font-size: .95rem; font-weight: 600; }
.note { color: var(--n-ink2); font-size: .82rem; line-height: 1.45; margin: 8px 0 0; }
.tiles { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
.tile { padding: 12px 14px; border-radius: 14px; background: var(--n-soft); }
.tile .l { display: flex; align-items: center; gap: 6px; color: var(--n-ink2); font-size: .8rem; line-height: 1.3; }
.tile ha-icon { --mdc-icon-size: 18px; flex: none; }
.tile .v { font-size: 1.4rem; font-weight: 600; margin-top: 4px; }
.tile .s::first-letter { text-transform: uppercase; }
.tile .s { color: var(--n-ink2); font-size: .78rem; margin-top: 2px; }
.hero .v { font-size: 2.5rem; font-weight: 600; line-height: 1.1; }
.hero .l { color: var(--n-ink2); font-size: .88rem; }

.homes { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
.home { text-align: left; border: 1px solid var(--n-line); border-radius: 14px; padding: 14px; width: 100%;
  display: flex; flex-direction: column; justify-content: flex-start; align-items: stretch; }
.home:hover { border-color: var(--n-1); }
.home b { font-size: 1rem; font-weight: 600; }
.home .r { display: flex; justify-content: space-between; gap: 8px; margin-top: 8px; font-size: .88rem; }
.home .r span:first-child { color: var(--n-ink2); display: flex; gap: 6px; align-items: center; }
.home ha-icon { --mdc-icon-size: 16px; }

.home .c { color: var(--n-ink2); font-size: .76rem; margin: 2px 0 0 22px; line-height: 1.45; overflow-wrap: anywhere; }
.contracts { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
.contract { border: 1px solid var(--n-line); border-radius: 14px; padding: 14px; }
.contract b { display: flex; align-items: center; gap: 6px; font-weight: 600; }
.contract ha-icon { --mdc-icon-size: 18px; color: var(--n-ink2); }
.contract dl { display: grid; grid-template-columns: auto 1fr; gap: 6px 12px; margin: 10px 0 0; font-size: .86rem; align-items: center; }
.contract dt { color: var(--n-ink2); }
.contract dd { margin: 0; text-align: right; overflow-wrap: anywhere; }
.contract .copy { padding: 2px; margin-left: 4px; border-radius: 6px; vertical-align: middle; }
.contract .copy:hover { background: var(--n-soft); }
.contract .warn { margin-top: 10px; }

.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-bottom: 8px; font-size: .8rem; color: var(--n-ink2); }
.legend span { display: flex; align-items: center; gap: 6px; }
.legend i { width: 10px; height: 10px; border-radius: 3px; }
.plot { display: grid; grid-template-columns: auto 1fr; gap: 0 8px; }
.axis { position: relative; height: 170px; min-width: 50px; font-size: .72rem; color: var(--n-ink2); font-variant-numeric: tabular-nums; }
.axis span { position: absolute; right: 0; transform: translateY(50%); white-space: nowrap; }
.cols { position: relative; height: 170px; display: flex; min-width: 0; }
.grid { position: absolute; left: 0; right: 0; height: 1px; background: var(--n-line); }
.col { position: relative; flex: 1 1 0; min-width: 0; display: flex; flex-direction: column-reverse; align-items: center; border-radius: 4px; }
.col:hover .seg, .col:focus .seg { filter: brightness(1.12); }
.seg { width: 62%; max-width: 24px; flex: none; }
/* La separación va dentro de la altura, para que la barra no pase de su valor. */
.seg + .seg { border-bottom: 2px solid transparent; background-clip: padding-box; }
.seg.end { border-radius: 4px 4px 0 0; }
.names { grid-column: 2; display: flex; font-size: .72rem; color: var(--n-ink2); margin-top: 6px; }
.names span { flex: 1 1 0; min-width: 0; text-align: center; white-space: nowrap; overflow: visible; }
.tip { position: absolute; z-index: 5; pointer-events: none; padding: 8px 10px; border-radius: 10px; font-size: .8rem;
  background: var(--n-bg); border: 1px solid var(--n-line); box-shadow: 0 4px 16px #0003; min-width: 130px; }
.tip[hidden] { display: none; }
.tip .h { color: var(--n-ink2); margin-bottom: 4px; }
.tip .r { display: flex; align-items: center; gap: 6px; }
.tip i { width: 12px; height: 3px; border-radius: 2px; }
.tip b { font-weight: 600; }
.tip span { color: var(--n-ink2); }

.scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: .84rem; }
th { font-weight: 500; color: var(--n-ink2); font-size: .76rem; }
th, td { padding: 8px 10px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--n-line); font-variant-numeric: tabular-nums; }
th:first-child, td:first-child { padding-left: 0; text-align: left; }
th.x, td.x { text-align: left; }
tfoot td { font-weight: 600; border-bottom: 0; }
.pdf { color: var(--n-1); padding: 4px; border-radius: 8px; display: inline-grid; }
.pdf:hover { background: var(--n-soft); }
.pdf ha-icon { --mdc-icon-size: 20px; }

.meter { height: 12px; border-radius: 6px; background: var(--n-track); overflow: hidden; margin: 14px 0 6px; }
.meter i { display: block; height: 100%; border-radius: 6px; background: var(--n-1); }
.ends { display: flex; justify-content: space-between; font-size: .8rem; color: var(--n-ink2); }
.warn { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: 12px; background: var(--n-soft); font-size: .84rem; line-height: 1.4; }
.warn ha-icon { color: var(--warning-color, #d28e05); flex: none; --mdc-icon-size: 20px; }
.empty { text-align: center; padding: 36px 16px; color: var(--n-ink2); }
@container (max-width: 420px) {
  .tiles { grid-template-columns: 1fr 1fr; }
  .tile .v { font-size: 1.2rem; }
  .hero .v { font-size: 2.1rem; }
}
`;

/** Crea un elemento. Los hijos de texto se insertan como texto. */
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, val] of Object.entries(props)) {
    if (val === undefined || val === null || val === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), val);
    else if (key === "style") el.style.cssText = val;
    else if (key === "class") el.className = val;
    else el.setAttribute(key, val === true ? "" : val);
  }
  el.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

const icon = (name) => h("ha-icon", { icon: name });
const sum = (rows, key) => {
  const known = rows.map((r) => r[key]).filter((v) => typeof v === "number");
  return known.length ? known.reduce((a, b) => a + b, 0) : null;
};
const monthName = (iso) => (iso ? `${MONTHS[Number(iso.slice(5, 7)) - 1]} ${iso.slice(2, 4)}` : "–");

/** Máximo redondo del eje y sus divisiones. */
function scale(max) {
  const step = [1, 2, 2.5, 5, 10]
    .map((m) => m * 10 ** Math.floor(Math.log10(max / 4)))
    .find((s) => s * 4 >= max);
  const ticks = [];
  for (let v = 0; v < max + step * 0.999; v += step) ticks.push(v);
  return ticks;
}

class HaNaturgyCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "resumen";
    this._year = null;
    this._busy = false;
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    return {
      schema: [{ name: "title", selector: { text: {} } }],
      computeLabel: () => "Título",
    };
  }

  setConfig(config) {
    this._config = config || {};
    this._seen = null;
    if (this._hass) this.hass = this._hass;
  }

  getCardSize() {
    return 12;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 6 };
  }

  set hass(hass) {
    this._hass = hass;
    const own = Object.values(hass.entities || {}).filter((e) => e.platform === DOMAIN);
    // Solo se redibuja si cambia algo de la tarjeta.
    const seen = [
      hass.themes?.darkMode,
      hass.states[this._config.autoconsumo],
      ...own
        .filter((e) => e.translation_key === "solar_net_cost")
        .map((e) => hass.states[hass.states[e.entity_id]?.attributes.autoconsumo]),
      ...own.flatMap((e) => [hass.states[e.entity_id], hass.devices?.[e.device_id]]),
    ];
    if (this._seen?.length === seen.length && seen.every((v, i) => v === this._seen[i])) return;
    this._seen = seen;
    this.toggleAttribute("dark", Boolean(hass.themes?.darkMode));
    this._data = this._collect(own);
    this._render();
  }

  // ------------------------------------------------------------------ datos

  _collect(own) {
    const devices = new Map();
    for (const entity of own) {
      const state = this._hass.states[entity.entity_id];
      if (!state) continue;
      if (!devices.has(entity.device_id)) devices.set(entity.device_id, {});
      devices.get(entity.device_id)[entity.translation_key] = { id: entity.entity_id, state };
    }
    const data = { account: null, homes: [] };
    for (const [id, s] of devices) {
      if (s.wallet_balance) {
        data.account ??= s;
        continue;
      }
      const device = this._hass.devices?.[id] || {};
      const name = device.name_by_user || (device.name || "Vivienda").replace(/^Naturgy /, "");
      const families = Object.keys(FAMILY).filter((f) => s[`last_invoice_${f}`]);
      if (!families.length) continue;
      const rows = families.flatMap((family) =>
        (s[`last_invoice_${family}`].state.attributes.facturas || []).map((r) => ({
          ...r,
          family,
          // Si la factura está leída y no trae la línea, no se usó el monedero.
          uso_bateria: r.uso_bateria ?? (typeof r.consumo_kwh === "number" ? 0 : null),
        }))
      );
      data.homes.push({ id, name, s, families, rows });
    }
    data.homes.sort((a, b) => a.name.localeCompare(b.name));
    // El color es de cada vivienda y servicio, y no cambia con los filtros.
    data.series = data.homes.flatMap((home) =>
      home.families.map((family) => ({ home, family, name: `${home.name} · ${FAMILY[family][0]}` }))
    );
    data.series.forEach((item, i) => {
      item.color = i < 3 ? `var(--n-${i + 1})` : "var(--n-ink2)";
    });
    const years = data.homes.flatMap((x) => x.rows.map((r) => r.fecha?.slice(0, 4))).filter(Boolean);
    data.years = [...new Set(years)].sort().reverse();
    return data;
  }

  _num(entry) {
    const value = Number.parseFloat(entry?.state.state);
    return Number.isFinite(value) ? value : null;
  }

  _format(value, unit, digits = unit === "€" ? 2 : 0) {
    if (value === null || value === undefined) return "–";
    const text = new Intl.NumberFormat("es-ES", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
      useGrouping: "always",
    }).format(value);
    return unit ? `${text} ${unit}` : text;
  }

  _date(iso) {
    return iso ? iso.slice(0, 10).split("-").reverse().join("/") : "–";
  }

  /** CUPS y fin de contrato de un servicio. */
  _contract(home, family) {
    const state = home.s[`contract_end_${family}`]?.state;
    const end = /^\d{4}-\d\d-\d\d$/.test(state?.state || "") ? state.state : null;
    return {
      cups: state?.attributes.cups || null,
      end,
      days: end ? Math.round((new Date(`${end}T00:00:00`) - new Date().setHours(0, 0, 0, 0)) / 864e5) : null,
    };
  }

  _inYear(iso) {
    return this._year === "todo" || Boolean(iso?.startsWith(this._year));
  }

  _rows(home) {
    return home.rows
      .filter((r) => this._inYear(r.fecha))
      .sort((a, b) => (b.fecha || "").localeCompare(a.fecha || ""));
  }

  get _period() {
    return this._year === "todo" ? "todo el histórico" : this._year;
  }

  // ------------------------------------------------------------------ dibujo

  _render() {
    const { account, homes, years } = this._data;
    if (this._year === null || (this._year !== "todo" && !years.includes(this._year))) {
      this._year = years[0] || "todo";
    }
    const tabs = [["resumen", "Resumen"], ...homes.map((x) => [x.id, x.name])];
    if (account) tabs.push(["monedero", "Monedero"]);
    if (homes.some((x) => x.s.valoracion_year) || this._plant(account).coste) tabs.push(["solar", "Amortización"]);
    if (!tabs.some(([id]) => id === this._tab)) this._tab = "resumen";

    const scroll = this.shadowRoot.querySelector(".tabs")?.scrollLeft || 0;
    this._tip = h("div", { class: "tip", hidden: true, role: "status" });
    const card = h("ha-card", {}, this._header(), this._tip);
    if (homes.length) {
      card.append(
        h("div", { class: "bar" },
          h("div", { class: "tabs", role: "tablist" },
            tabs.map(([id, name]) =>
              h("button", {
                role: "tab",
                "aria-selected": String(id === this._tab),
                onclick: () => this._go(id),
              }, name))),
          this._yearPicker(years)),
        h("div", { class: "body", role: "tabpanel" }, this._problems(), this._pending(), this._panel()));
    } else {
      card.append(h("div", { class: "empty" }, this._emptyText()));
    }
    this.shadowRoot.replaceChildren(h("style", {}, STYLE), card);
    // ha-card se dibuja un instante después: hasta entonces no hay medidas.
    requestAnimationFrame(() => this._showTab(scroll));
  }

  _showTab(scroll) {
    const bar = this.shadowRoot.querySelector(".tabs");
    if (!bar) return;
    bar.scrollLeft = scroll;
    const active = bar.querySelector('[aria-selected="true"]');
    const from = active.offsetLeft - bar.offsetLeft;
    const to = from + active.offsetWidth;
    if (from < bar.scrollLeft) bar.scrollLeft = from;
    else if (to > bar.scrollLeft + bar.clientWidth) bar.scrollLeft = to - bar.clientWidth;
  }

  _go(tab) {
    this._tab = tab;
    this._render();
  }

  _emptyText() {
    if (!this._data.account) return "Añade la integración Naturgy Energía en Dispositivos y servicios.";
    return this._data.account.wallet_balance.state.state === "unavailable"
      ? "No se han podido leer los datos. Mira el registro de Home Assistant."
      : "Leyendo tus datos de Naturgy. La primera vez tarda un par de minutos.";
  }

  _header() {
    const { account } = this._data;
    const read = account?.last_update?.state.state;
    const when = read && !Number.isNaN(Date.parse(read))
      ? `Última lectura: ${new Date(read).toLocaleString("es-ES", { dateStyle: "medium", timeStyle: "short" })}`
      : "Sin lecturas todavía";
    return h("div", { class: "head" },
      h("img", { class: "logo", src: `/${DOMAIN}/symbol.png`, alt: "" }),
      h("div", { class: "t" }, h("h2", {}, this._config.title || "Mis facturas de energía"), h("small", {}, when)),
      account?.refresh &&
        h("button", {
          title: "Actualizar ahora",
          "aria-label": "Actualizar ahora",
          disabled: this._busy,
          onclick: () => this._refresh(account.refresh.id),
        }, icon(this._busy ? "mdi:progress-clock" : "mdi:refresh")));
  }

  async _refresh(entityId) {
    this._busy = true;
    this._render();
    try {
      await this._hass.callService("button", "press", { entity_id: entityId });
    } catch (err) {
      this._toast(err.message);
    } finally {
      this._busy = false;
      this._render();
    }
  }

  _toast(message) {
    this.dispatchEvent(
      new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true })
    );
  }

  _yearPicker(years) {
    const select = h("select", {
      "aria-label": "Año de emisión de las facturas",
      onchange: (ev) => {
        this._year = ev.target.value;
        this._render();
      },
    }, [...years.map((y) => [y, y]), ["todo", "Todo"]].map(([value, name]) => h("option", { value }, name)));
    select.value = this._year;
    return select;
  }

  /** Mientras falten facturas por leer, los excedentes y la amortización se quedan cortos. */
  _pending() {
    const left = this._data.account?.last_update?.state.attributes.facturas_por_descargar;
    if (!left) return null;
    return h("div", { class: "warn" }, icon("mdi:progress-download"),
      h("span", {}, `${left === 1 ? "Queda 1 factura" : `Quedan ${left} facturas`} por descargar. Hasta entonces, los totales de excedentes, monedero por vivienda, mantenimiento y amortización están incompletos. Se descargan solas, 12 al día.`));
  }

  _problems() {
    const problems = Object.keys(this._data.account?.last_update?.state.attributes.problemas || {});
    if (!problems.length) return null;
    return h("div", { class: "warn" }, icon("mdi:alert"),
      h("span", {}, `En la última lectura falló: ${problems.join(", ").replaceAll("_", " de ")}. Esos datos pueden faltar o ser antiguos.`));
  }

  _panel() {
    if (this._tab === "monedero") return this._wallet();
    if (this._tab === "solar") return this._solar();
    const home = this._data.homes.find((x) => x.id === this._tab);
    return home ? this._home(home) : this._summary();
  }

  _tile(label, value, sub, iconName) {
    return h("div", { class: "tile" },
      h("div", { class: "l" }, iconName && icon(iconName), label),
      h("div", { class: "v" }, value),
      sub && h("div", { class: "s" }, sub));
  }

  // ---------------------------------------------------------------- pestañas

  _summary() {
    const { account, homes, series } = this._data;
    const all = homes.flatMap((x) => this._rows(x));
    const chart = series.map((item) => ({
      name: item.name,
      color: item.color,
      points: this._rows(item.home)
        .filter((r) => r.family === item.family)
        .map((r) => [r.fecha, r.importe]),
    }));
    return [
      h("div", { class: "tiles" },
        account && this._tile("Saldo del monedero", this._format(this._num(account.wallet_balance), "€"), "Disponible ahora", "mdi:piggy-bank"),
        this._tile("Total facturado", this._format(sum(all, "importe"), "€"), `${all.length} facturas, ${this._period}`, "mdi:receipt-text"),
        this._tile("Pagado con el monedero", this._format(sum(all, "uso_bateria"), "€"), this._period, "mdi:hand-coin"),
        this._tile("Aportado a la red", this._format(sum(all, "valoracion"), "€"), `${this._format(sum(all, "excedentes_kwh"), "kWh")}, ${this._period}`, "mdi:solar-power")),
      this._chart("Facturado, por {mes} de emisión", chart, "€"),
      h("div", {}, h("h3", {}, "Viviendas"),
        h("div", { class: "homes" }, homes.map((x) =>
          h("button", { class: "home", onclick: () => this._go(x.id) },
            h("b", {}, x.name),
            x.families.map((f) => {
              const last = x.s[`last_invoice_${f}`];
              const { cups, end } = this._contract(x, f);
              return [
                h("div", { class: "r" },
                  h("span", {}, icon(FAMILY[f][1]), `${FAMILY[f][0]}, ${this._date(last.state.attributes.fecha)}`),
                  h("span", {}, this._format(this._num(last), "€"))),
                h("div", { class: "c" }, `CUPS ${cups || "–"}`, h("br"), `Fin de contrato: ${this._date(end)}`),
              ];
            }),
            h("div", { class: "r" },
              h("span", {}, icon("mdi:sigma"), `Total, ${this._period}`),
              h("span", {}, this._format(sum(this._rows(x), "importe"), "€"))))))),
    ];
  }

  _home(home) {
    const rows = this._rows(home);
    const solar = rows.some((r) => r.valoracion);
    const boiler = sum(rows, "servicios_iva");
    const color = (family) => this._data.series.find((s) => s.home === home && s.family === family).color;
    const usage = (family) =>
      (home.s[`last_consumption_${family}`]?.state.attributes.meses || []).filter((m) => this._inYear(m.date));
    return [
      h("div", { class: "tiles" },
        this._tile("Total facturado", this._format(sum(rows, "importe"), "€"), this._period, "mdi:receipt-text"),
        home.families.map((f) =>
          this._tile(`Consumo de ${f}`, this._format(sum(rows.filter((r) => r.family === f), "consumo_kwh"), "kWh"), "Según las facturas", FAMILY[f][1])),
        this._tile("Pagado con el monedero", this._format(sum(rows, "uso_bateria"), "€"), this._period, "mdi:hand-coin"),
        boiler !== null && this._tile("Mantenimiento de la caldera", this._format(boiler, "€"), "IVA incluido", "mdi:wrench"),
        solar && this._tile("Aportado a la red", this._format(sum(rows, "valoracion"), "€"), this._format(sum(rows, "excedentes_kwh"), "kWh"), "mdi:solar-power")),
      this._contracts(home),
      solar && this._chart("Qué pasó con tus excedentes, por {mes} de consumo", [
        { name: "Compensado en la factura", color: "var(--n-1)", points: rows.map((r) => [r.hasta || r.fecha, r.compensacion]) },
        { name: "Cargado en el monedero", color: "var(--n-2)", points: rows.map((r) => [r.hasta || r.fecha, r.carga_bateria]) },
      ], "€"),
      home.families.map((f) =>
        this._chart(`Consumo de ${f}, por {mes}`, [{ name: FAMILY[f][0], color: color(f), points: usage(f).map((m) => [m.date, m.total]) }], "kWh")),
      this._invoices(rows),
    ];
  }

  _contracts(home) {
    return h("div", {}, h("h3", {}, home.families.length > 1 ? "Contratos" : "Contrato"),
      h("div", { class: "contracts" }, home.families.map((f) => {
        const { cups, end, days } = this._contract(home, f);
        const left = days === null ? "" : days < 0 ? " (vencido)" : days === 0 ? " (hoy)" : ` (${days === 1 ? "queda 1 día" : `quedan ${days} días`})`;
        return h("div", { class: "contract" },
          h("b", {}, icon(FAMILY[f][1]), FAMILY[f][0]),
          h("dl", {},
            h("dt", {}, "CUPS"),
            h("dd", {}, cups || "–", cups && h("button", { class: "copy", title: "Copiar el CUPS", "aria-label": `Copiar el CUPS de ${f}`, onclick: () => this._copy(cups) }, icon("mdi:content-copy"))),
            h("dt", {}, "Fin de contrato"),
            h("dd", {}, this._date(end) + left)),
          days !== null && days <= 60 &&
            h("div", { class: "warn" }, icon("mdi:calendar-alert"), h("span", {}, days < 0 ? "El contrato ha vencido. Revisa tus condiciones con Naturgy." : "El contrato termina pronto. Es buen momento para revisar el precio.")));
      })));
  }

  async _copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      this._toast("CUPS copiado");
    } catch {
      // Sin HTTPS, el navegador no permite usar el portapapeles.
      this._toast(text);
    }
  }

  _invoices(rows) {
    const has = (key) => rows.some((r) => r[key]);
    const columns = [
      ["consumo_kwh", "Consumo", "kWh"],
      ["excedentes_kwh", "Vertido", "kWh"],
      ["valoracion", "Valoración", "€"],
      ["compensacion", "Compensado", "€"],
      ["carga_bateria", "Al monedero", "€"],
      ["uso_bateria", "Del monedero", "€"],
      ["servicios_iva", "Caldera", "€"],
      ["importe", "Factura", "€"],
    ].filter(([key]) => has(key));
    return h("div", {}, h("h3", {}, `Facturas, ${this._period}`),
      rows.length
        ? h("div", { class: "scroll" }, h("table", {},
            h("thead", {}, h("tr", {}, h("th", {}, "Emitida"), h("th", { class: "x" }, "Servicio"), h("th", { class: "x" }, "Periodo"),
              columns.map(([, name]) => h("th", {}, name)), h("th", {}, "PDF"))),
            h("tbody", {}, rows.map((r) => h("tr", {},
              h("td", {}, this._date(r.fecha)),
              h("td", { class: "x" }, FAMILY[r.family][0]),
              h("td", { class: "x" }, r.desde ? `${this._date(r.desde).slice(0, 5)} – ${this._date(r.hasta).slice(0, 5)}` : "–"),
              columns.map(([key, , unit]) => h("td", {}, this._format(r[key], unit))),
              h("td", {}, r.pdf
                ? h("button", { class: "pdf", title: "Abrir la factura", "aria-label": `Abrir la factura del ${this._date(r.fecha)}`, onclick: () => this._open(r.pdf) }, icon("mdi:file-pdf-box"))
                : "–")))),
            h("tfoot", {}, h("tr", {}, h("td", { colspan: 3 }, "Total"),
              columns.map(([key, , unit]) => h("td", {}, this._format(sum(rows, key), unit))), h("td", {})))))
        : h("p", { class: "note" }, "No hay facturas en este periodo."));
  }

  async _open(path) {
    // La ventana se abre ya, porque el navegador bloquea las que llegan tarde.
    const tab = window.open("", "_blank");
    try {
      const signed = await this._hass.callWS({ type: "auth/sign_path", path, expires: 60 });
      const url = this._hass.hassUrl(signed.path);
      if (tab) tab.location = url;
      else window.location.assign(url);
    } catch (err) {
      tab?.close();
      this._toast(`No se pudo abrir la factura: ${err.message}`);
    }
  }

  _wallet() {
    const { account, homes } = this._data;
    const attributes = account.wallet_balance.state.attributes;
    const moves = (attributes.movimientos || []).filter((m) => this._inYear(m.fecha));
    const kinds = { abono: "Abono", descuento: "Descuento", caducado: "Caducado", ajuste: "Ajuste", anulacion: "Anulación" };
    return [
      h("div", { class: "hero" },
        h("div", { class: "l" }, "Te queda en el monedero"),
        h("div", { class: "v" }, this._format(this._num(account.wallet_balance), "€")),
        h("p", { class: "note" }, attributes.descuento_automatico ? "Se descuenta solo en tus próximas facturas." : "El descuento automático no consta como activado.")),
      h("div", { class: "tiles" },
        this._tile("Abonado", this._format(this._num(account.wallet_added_total), "€"), "Desde el principio", "mdi:plus-circle-outline"),
        this._tile("Descontado", this._format(this._num(account.wallet_discounted_total), "€"), "Desde el principio", "mdi:minus-circle-outline"),
        homes.map((x) => this._tile(`Descontado en ${x.name}`, this._format(this._num(x.s.wallet_used_total), "€"), `${this._format(this._num(x.s.wallet_used_year), "€")} este año`, "mdi:home-outline")),
        this._num(account.wallet_expired_total) > 0 &&
          this._tile("Caducado", this._format(this._num(account.wallet_expired_total), "€"), "Saldo perdido", "mdi:timer-sand-complete")),
      h("div", {}, h("h3", {}, `Movimientos, ${this._period}`),
        moves.length
          ? h("div", { class: "scroll" }, h("table", {},
              h("thead", {}, h("tr", {}, h("th", {}, "Fecha"), h("th", { class: "x" }, "Tipo"), h("th", { class: "x" }, "Vivienda"), h("th", {}, "Importe"))),
              h("tbody", {}, moves.map((m) => h("tr", {},
                h("td", {}, this._date(m.fecha)),
                h("td", { class: "x" }, kinds[m.tipo] || m.concepto || "Otro"),
                h("td", { class: "x" }, m.vivienda || "–"),
                h("td", {}, this._format(m.importe, "€")))))))
          : h("p", { class: "note" }, "No hay movimientos en este periodo.")),
    ];
  }

  /** Datos de las placas: los de la integración o, si no hay, los de la tarjeta. */
  _plant(account) {
    const saved = account?.solar_net_cost?.state;
    if (saved) return { ...saved.attributes, neto: Number.parseFloat(saved.state) || 0 };
    const cost = Number(this._config.coste) || 0;
    return {
      coste: cost,
      neto: cost,
      fecha_inicio: this._config.fecha_inicio,
      autoconsumo: this._config.autoconsumo,
      ayuda_cobrada: 0,
      ayuda_pendiente: 0,
      deduccion_renta: 0,
      ibi_ahorro_anual: 0,
      ibi_anios: [],
    };
  }

  /** Mes en que se termina de recuperar: ritmo mensual más el IBI de cada enero. */
  _payback(left, yearly, plant) {
    if (!left) return null;
    const when = new Date();
    when.setDate(1);
    for (let month = 0; month < 600; month += 1) {
      when.setMonth(when.getMonth() + 1);
      left -= yearly / 12;
      if (when.getMonth() === 0 && plant.ibi_anios.includes(when.getFullYear())) left -= plant.ibi_ahorro_anual;
      if (left <= 0) return when;
    }
    return null;
  }

  _solar() {
    const plant = this._plant(this._data.account);
    const cost = plant.neto;
    const start = plant.fecha_inicio ? new Date(plant.fecha_inicio) : null;
    const solar = this._data.homes.filter((x) => x.s.valoracion_year);
    const rows = solar
      .flatMap((x) => x.rows)
      .filter((r) => typeof r.ahorro_excedentes === "number")
      .sort((a, b) => (b.fecha || "").localeCompare(a.fecha || ""));
    const surplus = solar.reduce((t, x) => t + (x.s.ahorro_excedentes_year?.state.attributes.total_historico || 0), 0);

    const self = this._hass.states[plant.autoconsumo];
    const factor = { Wh: 0.001, kWh: 1, MWh: 1000 }[self?.attributes.unit_of_measurement] ?? 1;
    const kwh = self && Number.isFinite(Number.parseFloat(self.state)) ? Number.parseFloat(self.state) * factor : null;
    const priced = rows.filter((r) => r.precio_final).slice(0, 12);
    const price = priced.length ? sum(priced, "precio_final") / priced.length : null;
    const own = kwh !== null && price !== null ? kwh * price : null;
    const ibiYears = plant.ibi_anios.filter((y) => y <= new Date().getFullYear()).length;
    const ibi = ibiYears * plant.ibi_ahorro_anual;
    const total = surplus + (own || 0) + ibi;
    const aid = plant.ayuda_cobrada + plant.deduccion_renta;

    // Ritmo anual: 12 últimas facturas más la media diaria de autoconsumo.
    const days = start ? (Date.now() - start) / 864e5 : 0;
    const yearly = rows.length >= 12 && (own === null || days >= 30)
      ? sum(rows.slice(0, 12), "ahorro_excedentes") + (own === null ? 0 : (own / days) * 365)
      : null;
    const left = Math.max(cost - total, 0);
    const end = yearly ? this._payback(left, yearly, plant) : null;
    const percent = cost ? Math.min((total / cost) * 100, 100) : 0;
    const first = rows.at(-1);

    return [
      plant.coste
        ? h("div", { class: "hero" },
            h("div", { class: "l" }, "Instalación amortizada"),
            h("div", { class: "v" }, this._format(cost ? percent : 100, "%", 1)),
            h("div", { class: "meter", role: "img", "aria-label": `${this._format(cost ? percent : 100, "%", 1)} amortizado` }, h("i", { style: `width:${cost ? percent : 100}%` })),
            h("div", { class: "ends" }, h("span", {}, `${this._format(total, "€")} recuperados`), h("span", {}, `de ${this._format(cost, "€")}`)))
        : h("div", { class: "warn" }, icon("mdi:information-outline"), h("span", {}, "Para ver la amortización, indica el coste de las placas en Dispositivos y servicios → Naturgy → Configurar.")),
      h("div", { class: "tiles" },
        this._tile("Ahorro por excedentes", this._format(surplus, "€"), "Con impuestos", "mdi:transmission-tower-export"),
        this._tile("Ahorro por autoconsumo", this._format(own, "€"), own === null ? "Falta elegir el sensor" : `${this._format(kwh, "kWh")} a ${this._format(price, "€/kWh", 3)}`, "mdi:home-lightning-bolt"),
        plant.ibi_ahorro_anual > 0 && this._tile("Ahorro en el IBI", this._format(ibi, "€"), `${ibiYears} de ${plant.ibi_anios.length} años, ${this._format(plant.ibi_ahorro_anual, "€")} al año`, "mdi:city"),
        aid > 0 && this._tile("Ayudas descontadas", this._format(aid, "€"), `Coste inicial: ${this._format(plant.coste, "€")}`, "mdi:hand-coin"),
        cost > 0 && this._tile("Falta por recuperar", this._format(left, "€"), null, "mdi:flag-checkered"),
        cost > 0 && this._tile("Se amortiza hacia", !left ? "Ya está" : end ? `${MONTHS[end.getMonth()]} ${end.getFullYear()}` : "–", end || !left ? "Al ritmo actual" : yearly ? "Más de 50 años" : "Hacen falta 12 facturas leídas", "mdi:calendar-check")),
      plant.ayuda_pendiente > 0 && h("div", { class: "warn" }, icon("mdi:clock-outline"), h("span", {}, `Tienes una ayuda de ${this._format(plant.ayuda_pendiente, "€")} solicitada. Se descontará cuando la marques como cobrada.`)),
      this._chart("Ahorro por excedentes, por {mes} de consumo", [
        { name: "Ahorro", color: "var(--n-1)", points: rows.filter((r) => this._inYear(r.fecha)).map((r) => [r.hasta || r.fecha, r.ahorro_excedentes]) },
      ], "€"),
      h("p", { class: "note" },
        "Cada euro aportado se cuenta una vez: gastar después el monedero no suma de nuevo. ",
        own === null ? "Sin el sensor de autoconsumo, el ahorro real es mayor. " : "El autoconsumo se valora al precio medio de las últimas facturas. ",
        first ? `Excedentes contados desde la factura del ${this._date(first.fecha)}.` : ""),
    ];
  }

  // ---------------------------------------------------------------- gráficos

  /** Columnas apiladas por mes, o por año al ver todo el histórico. */
  _chart(title, series, unit) {
    const byYear = this._year === "todo";
    const key = (iso) => iso.slice(0, byYear ? 4 : 7);
    const groups = new Map();
    series.forEach((item, index) => {
      for (const [iso, value] of item.points) {
        if (!iso || typeof value !== "number") continue;
        if (!groups.has(key(iso))) groups.set(key(iso), series.map(() => 0));
        groups.get(key(iso))[index] += value;
      }
    });
    if (!groups.size) return null;
    const keys = [...groups.keys()].sort();
    const height = (values) => values.reduce((t, v) => t + Math.max(v, 0), 0);
    const ticks = scale(Math.max(...keys.map((k) => height(groups.get(k))), 1));
    const top = ticks.at(-1);
    const every = Math.ceil(keys.length / 12);
    const label = (k) => (byYear ? k : monthName(`${k}-01`));

    const columns = keys.map((k) => {
      const values = groups.get(k);
      const last = values.findLastIndex((v) => v > 0);
      const text = series.map((s, i) => `${s.name}: ${this._format(values[i], unit)}`).join(", ");
      const show = (ev) => this._showTip(ev.currentTarget, label(k), series, values, unit);
      return h("div", {
        class: "col", tabindex: 0, role: "img", "aria-label": `${label(k)}. ${text}`,
        onpointerenter: show, onfocus: show,
        onpointerleave: () => this._hideTip(), onblur: () => this._hideTip(),
      }, series.map((s, i) => values[i] > 0 &&
        h("div", { class: i === last ? "seg end" : "seg", style: `height:${(values[i] / top) * 100}%;background-color:${s.color}` })));
    });
    return h("div", {}, h("h3", {}, title.replace("{mes}", byYear ? "año" : "mes")),
      series.length > 1 && h("div", { class: "legend" }, series.map((s) => h("span", {}, h("i", { style: `background:${s.color}` }), s.name))),
      h("div", { class: "plot" },
        h("div", { class: "axis", "aria-hidden": "true" }, ticks.map((t) =>
          h("span", { style: `bottom:${(t / top) * 100}%` }, this._format(t, t === top ? unit : "", top < 4 ? 1 : 0)))),
        h("div", { class: "cols" }, ticks.map((t) => h("div", { class: "grid", style: `bottom:${(t / top) * 100}%` })), columns),
        h("div", { class: "names", "aria-hidden": "true" }, keys.map((k, i) => h("span", {}, i % every ? "" : byYear ? k : label(k).slice(0, 3))))));
  }

  _showTip(column, title, series, values, unit) {
    const tip = this._tip;
    tip.replaceChildren(
      h("div", { class: "h" }, title),
      ...series.map((s, i) => h("div", { class: "r" }, h("i", { style: `background:${s.color}` }), h("b", {}, this._format(values[i], unit)), h("span", {}, s.name))),
      ...(series.length > 1 ? [h("div", { class: "r" }, h("i"), h("b", {}, this._format(values.reduce((a, b) => a + b, 0), unit)), h("span", {}, "Total"))] : []));
    tip.hidden = false;
    const card = tip.parentElement.getBoundingClientRect();
    const box = column.getBoundingClientRect();
    const left = box.left - card.left + box.width / 2 - tip.offsetWidth / 2;
    tip.style.left = `${Math.max(8, Math.min(left, card.width - tip.offsetWidth - 8))}px`;
    tip.style.top = `${Math.max(8, box.top - card.top - tip.offsetHeight - 6)}px`;
  }

  _hideTip() {
    this._tip.hidden = true;
  }
}

if (!customElements.get("ha-naturgy-card")) {
  customElements.define("ha-naturgy-card", HaNaturgyCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "ha-naturgy-card",
    name: "Ha-Naturgy",
    description: "Facturas, consumo, monedero y amortización de todas tus viviendas.",
    preview: true,
    documentationURL: "https://github.com/DIAZGZA/Ha-Naturgy",
  });
}
