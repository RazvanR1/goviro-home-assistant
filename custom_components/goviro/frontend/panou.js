// Pagina Goviro din bara laterală: săptămâna, seria, graficul pe 12 săptămâni și activitățile.
const T = {
  ro: { sapt: "Săptămâna asta", luna: "Luna asta", an: "Anul acesta", act: ["activitate", "activități"], serie: ["săptămână la rând", "săptămâni la rând"], graf: "Ultimele 12 săptămâni", lista: "Activități", gol: "Încă nu e nicio activitate.", nimeni: "Leagă un telefon sau un cont Goviro din Setări, Dispozitive și servicii.", acum: "Acum", mai: "Arată mai multe", meniu: "Meniu", toate: "Toate", puls: "puls", urc: "urcare", greu: "Nu pot citi datele Goviro.", sp: { 0: "Bicicletă", 1: "Alergare", 2: "Mers pe jos", 3: "Drumeție", c: "Acasă" } },
  en: { sapt: "This week", luna: "This month", an: "This year", act: ["activity", "activities"], serie: ["week in a row", "weeks in a row"], graf: "Last 12 weeks", lista: "Activities", gol: "No activities yet.", nimeni: "Link a phone or a Goviro account in Settings, Devices & services.", acum: "Now", mai: "Show more", meniu: "Menu", toate: "All", puls: "heart rate", urc: "ascent", greu: "Cannot read the Goviro data.", sp: { 0: "Cycling", 1: "Running", 2: "Walking", 3: "Hiking", c: "Indoor" } },
};
const IC = { 0: "mdi:bike", 1: "mdi:run", 2: "mdi:walk", 3: "mdi:hiking", c: "mdi:home-heart" };
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const luni = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate() - ((d.getDay() + 6) % 7));
const start = (a) => new Date((a.z - a.s) * 1000);

const CSS = `
:host{display:block;min-height:100vh;background:var(--primary-background-color);color:var(--primary-text-color);font-family:var(--ha-font-family-body,Roboto,sans-serif)}
.bar{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:8px;height:56px;padding:0 12px;background:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,#fff);font-size:20px}
.bar button{all:unset;box-sizing:border-box;width:44px;height:44px;padding:10px;cursor:pointer;border-radius:50%}
button:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}.bar button:focus-visible{outline-color:currentColor}
main{max-width:960px;margin:0 auto;padding:16px;display:grid;gap:16px}
.taburi{display:flex;flex-wrap:wrap;gap:8px}
.taburi button{font:inherit;min-height:44px;padding:0 16px;border-radius:22px;border:1px solid var(--divider-color);background:var(--card-background-color);color:inherit;cursor:pointer}
.taburi button[aria-pressed=true]{background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff)}
.card{background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:var(--ha-card-border-radius,12px);padding:16px}
h2{margin:0 0 12px;font-size:16px;font-weight:500}
.mare{font-size:44px;line-height:1.1;font-weight:500;font-variant-numeric:tabular-nums}
.mare small{font-size:18px;font-weight:400}
.sub{color:var(--secondary-text-color);margin-top:4px}
.doi{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:16px}
.doi b{display:block;font-size:24px;font-weight:500;font-variant-numeric:tabular-nums}
.acum{display:flex;align-items:center;gap:12px;border-color:var(--primary-color)}
.acum ha-icon{color:var(--primary-color)}
svg.g{display:block;width:100%;max-height:190px;overflow:visible}
svg.g text{fill:var(--secondary-text-color);font-size:13px}
@media(max-width:600px){svg.g text{font-size:23px}}
.b{fill:var(--primary-color);opacity:.55}.b.a{opacity:1}
ul{list-style:none;margin:0;padding:0}
li{display:flex;align-items:center;gap:12px;padding:10px 0;border-top:1px solid var(--divider-color)}li:first-child{border-top:0}
li ha-icon{color:var(--primary-color);flex:none}li div{flex:1;min-width:0}li strong{font-weight:500;overflow-wrap:anywhere}
li .sub{font-size:14px;margin-top:2px}li em{font-style:normal;font-weight:500;white-space:nowrap;font-variant-numeric:tabular-nums}
.mai{font:inherit;width:100%;min-height:44px;margin-top:8px;border:0;background:none;color:var(--primary-color);cursor:pointer}`;

class GoviroPanel extends HTMLElement {
  constructor() { super(); this.attachShadow({ mode: "open" }); this._n = 20; this._sp = null; this._om = null; this._id = null; }
  set hass(h) { const nou = !this._hass || this._hass.connection !== h.connection, l = this._hass?.language; this._hass = h; if (this.isConnected && nou) this._asculta(); else if (l !== h.language) this._draw(); }
  set narrow(n) { if (this._narrow !== n) { this._narrow = n; this._draw(); } }
  connectedCallback() { if (this._hass) this._asculta(); this._draw(); }
  disconnectedCallback() { this._tura = null; this._stop?.then((f) => f?.()).catch(() => {}); this._stop = null; }
  _asculta() {
    this._stop?.then((f) => f?.()).catch(() => {}); const t = (this._tura = {});
    this._stop = this._hass.connection.subscribeMessage((m) => { if (this._tura !== t) return; this._om = m.oameni; this._err = false; this._draw(); }, { type: "goviro/subscribe" });
    this._stop.catch(() => { this._stop = null; this._err = true; this._draw(); });
  }
  _draw() {
    if (!this._hass) return;
    const L = this._hass.language === "ro" ? "ro" : "en", t = T[L], nf = (v, d = 0) => v.toLocaleString(L, { maximumFractionDigits: d }), km = (m) => nf(m / 1000, m < 1e5 ? 1 : 0),
      dur = (s) => { const m = Math.round(s / 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`; }, sum = (l, k) => l.reduce((a, x) => a + x[k], 0);
    const cap = `<style>${CSS}</style><div class="bar">${this._narrow || this._hass.dockedSidebar === "always_hidden" ? `<button id="men" aria-label="${t.meniu}"><ha-icon icon="mdi:menu"></ha-icon></button>` : ""}<span>Goviro</span></div>`;
    const gata = (h) => { this.shadowRoot.innerHTML = `${cap}<main>${h}</main>`; const m = this.shadowRoot.getElementById("men"); if (m) m.onclick = () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })); };
    if (this._err) return gata(`<div class="card">${t.greu}</div>`);
    if (!this._om) return gata("");
    if (!this._om.length) return gata(`<div class="card">${t.nimeni}</div>`);
    const om = this._om.find((o) => o.id === this._id) || this._om[0], are = [0, 1, 2, 3, "c"].filter((s) => om.act.some((a) => a.sp === s)), sp = are.includes(this._sp) ? this._sp : null,
      A = sp === null ? om.act : om.act.filter((a) => a.sp === sp), azi = new Date(), w0 = luni(azi), de = (d, e) => A.filter((a) => start(a) >= d && (!e || start(a) < e)),
      S = de(w0), l0 = de(new Date(azi.getFullYear(), azi.getMonth(), 1)), a0 = de(new Date(azi.getFullYear(), 0, 1));
    const W = [...Array(12)].map((_, i) => { const d = new Date(w0.getFullYear(), w0.getMonth(), w0.getDate() - 7 * (11 - i)), e = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 7); return { d, q: de(d, e) }; }),
      peTimp = !A.some((a) => a.m > 0), val = (q) => (peTimp ? sum(q, "s") : sum(q, "m")), top = Math.max(1, ...W.map((w) => val(w.q))), zi = (d) => d.toLocaleDateString(L, { day: "numeric", month: "short" }),
      bare = W.map((w, i) => { const v = val(w.q), h = v ? Math.max(3, (118 * v) / top) : 1, x = i * 50 + 5, et = `${zi(w.d)}: ${peTimp ? dur(v) : `${km(v)} km`}`; return `<rect class="b${i === 11 ? " a" : ""}" x="${x}" y="${128 - h}" width="40" height="${h}" rx="4"><title>${et}</title></rect>${i % 4 === 3 ? `<text x="${x + 20}" y="150" text-anchor="middle">${zi(w.d)}</text>` : ""}`; }).join("");
    const rand = (a) => { const v = a.m && a.s ? (a.sp === 0 || a.sp === "c" ? `${nf((a.m / a.s) * 3.6, 1)} km/h` : ((r) => `${Math.floor(r / 60)}:${String(r % 60).padStart(2, "0")} /km`)(Math.round((a.s / a.m) * 1000))) : "";
      return `<li><ha-icon icon="${IC[a.sp]}"></ha-icon><div><strong>${esc(a.t || t.sp[a.sp])}</strong><div class="sub">${[start(a).toLocaleDateString(L, { weekday: "short", day: "numeric", month: "short", ...(start(a).getFullYear() === azi.getFullYear() ? {} : { year: "numeric" }) }), dur(a.s), v, a.hr && `${t.puls} ${nf(a.hr)}`, a.up && `${t.urc} ${nf(a.up)} m`].filter(Boolean).join(", ")}</div></div>${a.m ? `<em>${km(a.m)} km</em>` : ""}</li>`; };
    const N = [...A].reverse(), tab = (g, l) => (l.length > 1 ? `<div class="taburi">${l.map(([k, n, on]) => `<button data-${g}="${esc(k)}" aria-pressed="${on}">${esc(n)}</button>`).join("")}</div>` : "");
    gata(`${tab("om", this._om.map((o) => [o.id, o.nume, o === om]))}${are.length > 1 ? tab("sp", [["", t.toate, sp === null], ...are.map((s) => [s, t.sp[s], sp === s])]) : ""}
      ${om.pornit ? `<div class="card acum"><ha-icon icon="${IC[om.pornit.sp]}"></ha-icon><div>${t.acum}: ${t.sp[om.pornit.sp]}, ${new Date(om.pornit.t * 1000).toLocaleTimeString(L, { hour: "2-digit", minute: "2-digit" })}</div></div>` : ""}
      <div class="card"><h2>${t.sapt}</h2><div class="mare">${km(sum(S, "m"))} <small>km</small></div><div class="sub">${dur(sum(S, "s"))}, ${S.length} ${t.act[S.length === 1 ? 0 : 1]}</div></div>
      <div class="card doi"><div><b>${km(sum(l0, "m"))} km</b><span class="sub">${t.luna}</span></div><div><b>${km(sum(a0, "m"))} km</b><span class="sub">${t.an}</span></div><div><b>${om.serie}</b><span class="sub">${t.serie[om.serie === 1 ? 0 : 1]}</span></div></div>
      <div class="card"><h2>${t.graf}</h2><svg class="g" viewBox="0 0 600 156" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${t.graf}">${bare}</svg></div>
      <div class="card"><h2>${t.lista}</h2>${N.length ? `<ul>${N.slice(0, this._n).map(rand).join("")}</ul>${N.length > this._n ? `<button class="mai">${t.mai}</button>` : ""}` : t.gol}</div>`);
    const q = (s, f) => this.shadowRoot.querySelectorAll(s).forEach((e) => (e.onclick = () => { f(e); this._draw(); }));
    q("[data-om]", (e) => { this._id = e.dataset.om; this._n = 20; }); q("[data-sp]", (e) => { this._sp = e.dataset.sp === "" ? null : e.dataset.sp === "c" ? "c" : +e.dataset.sp; this._n = 20; }); q(".mai", () => { this._n += 50; });
  }
}
if (!customElements.get("goviro-panel")) customElements.define("goviro-panel", GoviroPanel);
