"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let OFERTAS = [], ESTADOS = [], SEL = null, PREFS = null, PERFIL = null;

async function api(metodo, ruta, cuerpo) {
  const r = await fetch(ruta, { method: metodo, headers: { "Content-Type": "application/json" },
    body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });
  const d = await r.json();
  if (!r.ok || d.error) throw new Error(d.error || r.statusText);
  return d;
}

function aviso(t, error) { $("#aviso").textContent = t || ""; $("#aviso").classList.toggle("baja", !!error); }

async function tarea(boton, texto, fn) {
  boton && (boton.disabled = true);
  aviso(texto + "…");
  try { aviso(await fn()); }
  catch (e) { aviso("Error: " + e.message, true); console.error(e); }
  finally { boton && (boton.disabled = false); }
}

// ---------------------------------------------------------------- Pestañas
document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button").forEach(x => x.classList.toggle("activa", x === b));
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("oculto", t.id !== "tab-" + b.dataset.tab));
});

// ---------------------------------------------------------------- Ofertas
const ACTIVAS = ["nueva", "analizada", "propuesta", "enviada", "entrevista"];
const clase = p => p == null ? "" : p >= 70 ? "alta" : p >= 50 ? "media" : "baja";
const MODOS = { remoto: "Remoto", hibrido: "Híbrido", presencial: "Presencial", desconocida: "¿Modalidad?" };
const TIPOS = { directa: "Empresa directa", intermediaria: "Intermediaria", desconocido: "¿Empresa?" };
const CONTRATOS = { indefinido: "Indefinido", temporal: "Temporal", freelance: "Autónomo", practicas: "Prácticas", desconocido: "¿Contrato?" };
const JORNADAS = { completa: "Jornada completa", parcial: "Jornada parcial" };

async function cargarOfertas() {
  const d = await api("GET", "/api/ofertas");
  OFERTAS = d.ofertas; ESTADOS = d.estados;
  pintarLista();
  pintarCVs();
  if (SEL) pintarDetalle(OFERTAS.find(o => o.id === SEL));
}

// ---------------------------------------------------------------- CVs generados
let SEL_CV = null;
const carpeta = o => `/propuesta/${encodeURIComponent(o.id.replace(":", "_"))}`;
const fechaCV = o => (o.cv.generado || o.actualizada || "").replace("T", " ").slice(0, 16);

function bloqueATS(cv) {
  const r = cv && cv.ats;
  if (!r) return `<p class="s">Sin control ATS: vuelve a generar el CV.</p>`;
  const lista = (t, xs, c = "") => xs?.length ? `<p class="s"><b>${t}:</b> ${xs.map(x => `<span class="chip ${c}">${esc(x)}</span>`).join("")}</p>` : "";
  return `<h3>ATS: ${r.ok ? "pasa" : "revisar"} · ${r.cobertura}% de palabras clave${r.paginas ? ` · ${r.paginas} pág.` : ""}</h3>
    ${lista("En el CV", r.cubiertas)}
    ${lista("Las tienes y faltan", r.faltan, "baja")}
    ${lista("No están en tu perfil (mira abajo cómo cubrirlas)", r.carencias)}
    ${r.avisos?.length ? `<ul>${r.avisos.map(x => `<li class="baja">${esc(x)}</li>`).join("")}</ul>` : ""}`;
}

const RELACION = { equivalente: "Tienes algo equivalente", parecida: "Tienes algo parecido", ninguna: "Nueva para ti" };
function bloquePlan(cv) {
  const xs = cv && cv.carencias_plan;
  if (!xs?.length) return "";
  return `<h3>Lo que piden y no tienes: cómo cubrirlo</h3>` + xs.map(c => `
    <details class="plan"><summary><b>${esc(c.herramienta)}</b> · <span class="${c.relacion === "ninguna" ? "baja" : c.relacion === "parecida" ? "media" : "alta"}">${RELACION[c.relacion] || esc(c.relacion)}</span>${c.equivalentes?.length ? ` · ${c.equivalentes.map(esc).join(", ")}` : ""}${c.tiempo ? ` · ${esc(c.tiempo)}` : ""}</summary>
      ${c.para_que ? `<p class="s">${esc(c.para_que)}</p>` : ""}
      ${c.en_entrevista ? `<p><b>En la entrevista:</b> ${esc(c.en_entrevista)}</p>` : ""}
      ${c.practica?.length ? `<p><b>Cómo prepararlo:</b></p><ol>${c.practica.map(x => `<li>${esc(x)}</li>`).join("")}</ol>` : ""}
    </details>`).join("");
}

function pintarCVs() {
  const txt = $("#cvs-texto").value.toLowerCase();
  const lista = OFERTAS.filter(o => o.cv && (!txt || `${o.titulo} ${o.empresa}`.toLowerCase().includes(txt)))
    .sort((a, b) => fechaCV(b).localeCompare(fechaCV(a)));
  $("#cvs-lista").innerHTML = lista.map(o => `<li data-id="${esc(o.id)}" class="${o.id === SEL_CV ? "sel" : ""}">
      <div class="nota ${clase(o.puntuacion)}">${o.puntuacion == null ? "–" : Math.round(o.puntuacion)}</div>
      <div><div class="t">${esc(o.titulo)}</div>
        <div class="s">${esc(o.empresa)} · ${esc(fechaCV(o))}</div>
        <div><span class="chip">${esc(o.cv.idioma)}</span><span class="chip">${esc(o.estado)}</span>${o.cv.ats ? `<span class="chip ${o.cv.ats.ok ? "" : "baja"}">ATS ${o.cv.ats.cobertura}%</span>` : ""}</div></div></li>`).join("")
    || `<p class="vacio">Aún no hay CVs. Genera uno desde una oferta con "Proponer CV".</p>`;
  document.querySelectorAll("#cvs-lista li").forEach(li => li.onclick = () => { SEL_CV = li.dataset.id; pintarCVs(); });
  const o = OFERTAS.find(x => x.id === SEL_CV && x.cv);
  if (!o) { $("#cvs-detalle").innerHTML = `<p class="vacio">Elige un CV.</p>`; return; }
  $("#cvs-detalle").innerHTML = `
    <h2>${esc(o.titulo)}</h2>
    <div class="s">${esc(o.empresa)} · ${esc(o.ubicacion || "")} · generado ${esc(fechaCV(o))} · estado ${esc(o.estado)}</div>
    <p><b>${esc(o.cv.titular)}</b></p>
    <div class="acciones">
      <a href="${carpeta(o)}/cv.pdf" target="_blank"><button>Abrir PDF</button></a>
      <button class="sec" id="cvs-copiar">Copiar carta</button>
      <button class="sec" id="cvs-ir">Ver la oferta</button>
      ${o.url ? `<a href="${esc(o.url)}" target="_blank" rel="noopener"><button class="sec">Abrir oferta original</button></a>` : ""}
    </div>
    ${bloqueATS(o.cv)}
    ${bloquePlan(o.cv)}
    <h3>Carta</h3><p class="desc">${esc(o.cv.carta)}</p>
    <iframe class="cv" src="${carpeta(o)}/cv.html?t=${encodeURIComponent(fechaCV(o))}"></iframe>`;
  $("#cvs-copiar").onclick = async () => { await navigator.clipboard.writeText(o.cv.carta || ""); aviso("Carta copiada"); };
  $("#cvs-ir").onclick = () => { SEL = o.id; $("#filtro-estado").value = "todas"; document.querySelector('nav [data-tab="ofertas"]').click(); pintarLista(); pintarDetalle(o); };
}
$("#cvs-texto").oninput = pintarCVs;

function pintarLista() {
  const filtro = $("#filtro-estado").value, txt = $("#filtro-texto").value.toLowerCase();
  const lista = OFERTAS.filter(o => (filtro === "todas" || ACTIVAS.includes(o.estado)) &&
    (!txt || `${o.titulo} ${o.empresa} ${o.ubicacion}`.toLowerCase().includes(txt)));
  const pend = OFERTAS.filter(o => !o.analisis && o.estado === "nueva").length;
  $("#btn-analizar").textContent = `2. Analizar pendientes (${pend})`;
  $("#lista").innerHTML = lista.map(o => {
    const a = o.analisis || {};
    return `<li data-id="${esc(o.id)}" class="${o.id === SEL ? "sel" : ""} ${o.veto ? "veto" : ""}">
      <div class="nota ${clase(o.puntuacion)}">${o.puntuacion == null ? "–" : Math.round(o.puntuacion)}</div>
      <div><div class="t">${esc(o.titulo)}</div>
        <div class="s">${esc(o.empresa)} · ${esc(a.ciudad || o.ubicacion || "")}</div>
        <div>${a.modalidad ? `<span class="chip">${MODOS[a.modalidad]}</span>` : ""}${a.tipo_empresa ? `<span class="chip">${TIPOS[a.tipo_empresa]}</span>` : ""}${a.tipo_contrato ? `<span class="chip">${CONTRATOS[a.tipo_contrato]}</span>` : ""}<span class="chip">${esc(o.estado)}</span><span class="chip">${esc(o.fuente)}</span></div>
        ${o.veto ? `<div class="s baja">${esc(o.veto)}</div>` : ""}</div></li>`;
  }).join("") || `<p class="vacio">Sin ofertas. Pulsa "Buscar ofertas".</p>`;
  document.querySelectorAll("#lista li").forEach(li => li.onclick = () => {
    SEL = li.dataset.id; pintarLista(); pintarDetalle(OFERTAS.find(o => o.id === SEL));
  });
}

const moneda = () => PREFS.criterios.find(c => c.id === "salario")?.moneda || "EUR";

function pintarDetalle(o) {
  const d = $("#detalle");
  if (!o) { d.innerHTML = `<p class="vacio">Elige una oferta.</p>`; return; }
  const a = o.analisis || {}, cv = o.cv;
  const base = carpeta(o);
  const sal = a.salario_min || a.salario_max ? `${a.salario_min || "?"}–${a.salario_max || "?"} ${moneda()}` : "";
  d.innerHTML = `
    <h2>${esc(o.titulo)}</h2>
    <div class="s">${esc(o.empresa)}${a.intermediaria && a.intermediaria !== o.empresa ? " · a través de " + esc(a.intermediaria) : ""}${a.cliente ? " · cliente " + esc(a.cliente) : ""}
      · ${esc(a.ciudad || o.ubicacion || "")} · publicada ${esc(o.publicada || "?")}
      ${o.abierta === 0 ? ' · <b class="baja">retirada</b>' : o.abierta === 1 ? ' · <span class="alta">sigue abierta</span>' : ""}</div>
    <p>${esc(a.resumen || "")}</p>
    <div>${a.modalidad ? `<span class="chip">${MODOS[a.modalidad]}${a.dias_oficina ? " " + a.dias_oficina + " d/sem" : ""}</span>` : ""}
      ${a.tipo_empresa ? `<span class="chip">${TIPOS[a.tipo_empresa]}</span>` : ""}
      ${a.tipo_contrato ? `<span class="chip">${CONTRATOS[a.tipo_contrato]}</span>` : ""}
      ${JORNADAS[a.jornada] ? `<span class="chip">${JORNADAS[a.jornada]}</span>` : ""}
      ${a.idioma_trabajo ? `<span class="chip">${esc(a.idioma_trabajo)}</span>` : ""}
      ${a.seniority ? `<span class="chip">${esc(a.seniority)}</span>` : ""}${sal ? `<span class="chip">${esc(sal)}</span>` : ""}
      ${(a.idiomas_requeridos || []).map(x => `<span class="chip">${esc(x)}</span>`).join("")}</div>

    <div class="acciones">
      <select id="d-estado">${ESTADOS.map(e => `<option ${e === o.estado ? "selected" : ""}>${e}</option>`).join("")}</select>
      <button class="sec" id="d-comprobar">¿Sigue abierta?</button>
      <button id="d-cv">${cv ? "Regenerar CV" : "Proponer CV"}</button>
      ${o.url ? `<a href="${esc(o.url)}" target="_blank" rel="noopener"><button class="sec">Abrir oferta</button></a>` : ""}
    </div>

    ${o.puntuacion != null ? `<h3>Puntuación ${Math.round(o.puntuacion)} / 100</h3>
      <table class="desglose">${(o.desglose || []).map(x => `<tr><td>${esc(x.criterio)}</td><td>peso ${x.peso}</td>
        <td class="${clase(x.valor * 100)}">${Math.round(x.valor * 100)}%</td><td class="s">${esc(x.nota)}</td></tr>`).join("")}</table>` : ""}
    ${o.veto ? `<p class="baja">Descartada: ${esc(o.veto)}</p>` : ""}
    ${a.a_favor ? `<h3>A favor</h3><ul>${a.a_favor.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${a.carencias?.length ? `<h3>Carencias</h3><ul>${a.carencias.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}

    ${cv ? `<h3>CV propuesto (${esc(cv.idioma)})</h3>
      ${bloqueATS(cv)}
      ${bloquePlan(cv)}
      ${cv.notas_revision?.length ? `<p><b>Revisa antes de enviar:</b></p><ul>${cv.notas_revision.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <div class="acciones">
        <a href="${base}/cv.pdf" target="_blank"><button>Abrir PDF</button></a>
        <button class="sec" id="d-copiar">Copiar carta</button>
        <button class="sec" id="d-editar">Editar CV</button>
        <button class="sec" id="d-enviada">Ya la he enviado</button>
      </div>
      <h3>Carta</h3><p class="desc">${esc(cv.carta)}</p>
      <div id="d-editor" class="cv-editor oculto"><textarea id="d-cvjson" spellcheck="false"></textarea>
        <button id="d-guardar-cv">Guardar y volver a generar el PDF</button></div>
      <iframe class="cv" src="${base}/cv.html?t=${Date.now()}"></iframe>` : ""}

    <h3>Texto de la oferta</h3><div class="desc">${esc(o.descripcion)}</div>`;

  $("#d-estado").onchange = e => tarea(null, "Guardando", async () => {
    await api("POST", `/api/ofertas/${encodeURIComponent(o.id)}/estado`, { estado: e.target.value }); await cargarOfertas(); });
  $("#d-comprobar").onclick = e => tarea(e.target, "Comprobando", async () => {
    const r = await api("POST", `/api/ofertas/${encodeURIComponent(o.id)}/comprobar`);
    await cargarOfertas(); return r.abierta === false ? "Oferta retirada" : r.abierta ? "Sigue abierta" : "No se puede saber"; });
  $("#d-cv").onclick = e => tarea(e.target, "Escribiendo el CV con la IA (unos minutos)", async () => {
    const r = await api("POST", `/api/ofertas/${encodeURIComponent(o.id)}/cv`);
    await cargarOfertas(); return r.pdf_error ? "CV listo, sin PDF: " + r.pdf_error : "CV listo: revísalo antes de enviarlo"; });
  if (cv) {
    $("#d-copiar").onclick = async () => { await navigator.clipboard.writeText(cv.carta || ""); aviso("Carta copiada"); };
    $("#d-enviada").onclick = () => tarea(null, "Guardando", async () => {
      await api("POST", `/api/ofertas/${encodeURIComponent(o.id)}/estado`, { estado: "enviada" }); await cargarOfertas(); });
    $("#d-editar").onclick = () => { $("#d-editor").classList.toggle("oculto");
      const { carta, ...resto } = cv; $("#d-cvjson").value = JSON.stringify({ ...resto, carta }, null, 2); };
    $("#d-guardar-cv").onclick = e => tarea(e.target, "Guardando CV", async () => {
      await api("PUT", `/api/ofertas/${encodeURIComponent(o.id)}/cv`, JSON.parse($("#d-cvjson").value)); await cargarOfertas(); });
  }
}

$("#filtro-estado").onchange = pintarLista;
$("#filtro-texto").oninput = pintarLista;
$("#btn-buscar").onclick = e => tarea(e.target, "Buscando en las fuentes", async () => {
  const r = await api("POST", "/api/buscar");
  await cargarOfertas();
  return Object.entries(r).map(([k, v]) => v.error ? `${k}: ${v.error}` : `${k}: ${v.nuevas} nuevas, ${v.descartadas} descartadas`).join(" · ");
});
$("#btn-analizar").onclick = e => tarea(e.target, "Analizando hasta 24 con la IA (tarda unos minutos)", async () => {
  const r = await api("POST", "/api/analizar", { max: 24 });
  await cargarOfertas();
  return `${r.analizadas} analizadas, quedan ${r.pendientes}` + (r.errores.length ? ` · ${r.errores[0]}` : "");
});
$("#btn-manual").onclick = () => { $("#m-url").value = ""; $("#m-texto").value = ""; $("#dlg-manual").showModal(); };
$("#m-ok").onclick = e => { e.preventDefault(); $("#dlg-manual").close();
  tarea(null, "Añadiendo y analizando", async () => {
    const r = await api("POST", "/api/manual", { url: $("#m-url").value, texto: $("#m-texto").value });
    SEL = r.id; await cargarOfertas(); });
};

// ---------------------------------------------------------------- Preferencias
const NOMBRES_FUENTES = { eures: "EURES y servicios públicos de empleo (UE, todos los oficios)",
  adzuna: "Adzuna (todos los oficios; necesita clave gratis en .env)", himalayas: "Himalayas (remoto)", jobicy: "Jobicy (remoto)",
  remotive: "Remotive (remoto, sobre todo tecnología)", arbeitnow: "Arbeitnow (Alemania)" };
const PAISES = ("ES AD AR AT AU BE BG BO BR CA CH CL CO CR CY CZ DE DK DO EC EE FI FR GB GR GT HN HR HU IE IL IN IS IT JP " +
  "LT LU LV MA MT MX NI NL NO NZ PA PE PL PT PY RO SE SG SI SK SV TR UA US UY VE ZA").split(" ");
const nombrePais = (cod, idioma) => new Intl.DisplayNames([idioma], { type: "region" }).of(cod);

const IDIOMAS = { es: "Español", en: "Inglés", de: "Alemán", fr: "Francés", it: "Italiano", pt: "Portugués",
  nl: "Neerlandés", ca: "Catalán", eu: "Euskera", gl: "Gallego", ru: "Ruso", pl: "Polaco", sv: "Sueco",
  da: "Danés", no: "Noruego", fi: "Finés", zh: "Chino", ja: "Japonés", ar: "Árabe" };
const lista = s => s.split(",").map(x => x.trim()).filter(Boolean);
function mover(arr, i, d) { const j = i + d; if (j < 0 || j >= arr.length) return; [arr[i], arr[j]] = [arr[j], arr[i]]; }

function pintarPrefs() {
  const cr = PREFS.criterios;
  $("#criterios").innerHTML = cr.map((c, i) => `<li data-i="${i}">
    <div class="cab">${esc(c.nombre)}<span class="flechas">
      <button class="mini sec" data-acc="sube">▲</button> <button class="mini sec" data-acc="baja">▼</button></span></div>
    ${c.opciones ? `<ol class="opciones">${c.opciones.map((o, k) => `<li class="${o.estado === "nunca" ? "nunca" : ""}" data-k="${k}">
        <span>${esc(o.nombre)}</span>
        <select data-acc="estado"><option value="acepto" ${o.estado !== "nunca" ? "selected" : ""}>Acepto</option>
          <option value="nunca" ${o.estado === "nunca" ? "selected" : ""}>Nunca</option></select>
        <button class="mini sec" data-acc="osube">▲</button><button class="mini sec" data-acc="obaja">▼</button>
        ${c.id === "idioma" ? `<button class="mini sec" data-acc="quitar" title="Quitar">✕</button>` : ""}</li>`).join("")}</ol>` : ""}
    <div class="extra">${extras(c)}</div></li>`).join("");

  document.querySelectorAll("#criterios > li").forEach(li => {
    const i = +li.dataset.i, c = cr[i];
    li.querySelector("[data-acc=sube]").onclick = () => { mover(cr, i, -1); pintarPrefs(); };
    li.querySelector("[data-acc=baja]").onclick = () => { mover(cr, i, 1); pintarPrefs(); };
    li.querySelectorAll(".opciones li").forEach(ol => {
      const k = +ol.dataset.k;
      ol.querySelector("[data-acc=estado]").onchange = e => { c.opciones[k].estado = e.target.value; pintarPrefs(); };
      ol.querySelector("[data-acc=osube]").onclick = () => { mover(c.opciones, k, -1); pintarPrefs(); };
      ol.querySelector("[data-acc=obaja]").onclick = () => { mover(c.opciones, k, 1); pintarPrefs(); };
      const quitar = ol.querySelector("[data-acc=quitar]");
      if (quitar) quitar.onclick = () => { c.opciones.splice(k, 1); pintarPrefs(); };
    });
    const anadir = li.querySelector("[data-acc=anadir-idioma]");
    if (anadir) anadir.onclick = () => {
      const cod = li.querySelector("#nuevo-idioma").value;
      if (cod) { c.opciones.push({ id: cod, nombre: IDIOMAS[cod], estado: "acepto" }); pintarPrefs(); }
    };
    li.querySelectorAll("[data-campo]").forEach(inp => inp.onchange = () => {
      const t = inp.dataset.tipo, v = t === "lista" ? lista(inp.value) : t === "num" ? (inp.value === "" ? null : +inp.value)
        : t === "bool" ? inp.checked : inp.value;
      c[inp.dataset.campo] = v;
    });
  });

}

function pintarBusqueda() {
  const b = PREFS.busqueda || (PREFS.busqueda = {});
  $("#b-consultas").value = (b.consultas || []).join(", ");
  $("#b-excluir").value = (b.excluir || []).join(", ");
  $("#b-pais").innerHTML = PAISES.map(k => [k, nombrePais(k, "es")]).sort((x, y) => x[1].localeCompare(y[1], "es"))
    .map(([k, n]) => `<option value="${k}" ${k === (PREFS.ubicacion?.pais || "ES") ? "selected" : ""}>${n}</option>`).join("");
  $("#b-fuentes").innerHTML = "<legend>Fuentes</legend>" + Object.entries(NOMBRES_FUENTES).map(([k, n]) =>
    `<label><input type="checkbox" value="${k}" ${(b.fuentes || []).includes(k) ? "checked" : ""}>${n}</label>`).join("");
}

function extras(c) {
  const campo = (etq, nombre, valor, tipo = "texto") => tipo === "bool"
    ? `<label style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" data-campo="${nombre}" data-tipo="bool" ${valor ? "checked" : ""}>${etq}</label>`
    : `<label>${etq}<input data-campo="${nombre}" data-tipo="${tipo}" value="${esc(Array.isArray(valor) ? valor.join(", ") : valor ?? "")}"></label>`;
  if (c.id === "modalidad") return campo("Zonas donde puedes ir a trabajar (provincias y ciudades, comas; vacío = todo el país). Pon siempre la provincia", "zonas", c.zonas, "lista")
    + campo("Híbrido: máx. días presenciales (si hay más, puntúa la mitad)", "max_dias_oficina", c.max_dias_oficina, "num");
  if (c.id === "empresa") return campo("Empresas favoritas (comas)", "favoritas", c.favoritas, "lista")
    + campo("Lista negra (comas)", "vetadas", c.vetadas, "lista");
  if (c.id === "rol") return campo("Puestos en orden de preferencia (comas; se buscan en el título)", "roles", c.roles, "lista");
  if (c.id === "salario") return campo("Mínimo bruto anual", "minimo", c.minimo, "num")
    + campo("Moneda (EUR, USD, MXN...)", "moneda", c.moneda)
    + campo("Descartar si está por debajo", "veta_por_debajo", c.veta_por_debajo, "bool");
  if (c.id === "idioma") {
    const libres = Object.entries(IDIOMAS).filter(([k]) => !c.opciones.some(o => o.id === k));
    return `<label style="flex-direction:row;align-items:center;gap:6px">Añadir idioma
      <select id="nuevo-idioma">${libres.map(([k, n]) => `<option value="${k}">${n}</option>`).join("")}</select>
      <button class="mini" data-acc="anadir-idioma">Añadir</button></label>
      <span class="s">Un idioma que no esté en la lista no descarta la oferta, pero puntúa poco. Pon "Nunca" para descartarlo.</span>`;
  }
  if (c.id === "encaje") return `<span class="s">Lo calcula la IA comparando la oferta con tu perfil.</span>`;
  return "";
}

$("#btn-guardar-prefs").onclick = e => tarea(e.target, "Guardando", async () => {
  const b = PREFS.busqueda;
  b.consultas = lista($("#b-consultas").value);
  b.excluir = lista($("#b-excluir").value);
  const pais = $("#b-pais").value;
  PREFS.ubicacion = { pais, nombre: nombrePais(pais, "es"), ingles: nombrePais(pais, "en") };
  b.fuentes = [...document.querySelectorAll("#b-fuentes input:checked")].map(x => x.value);
  await api("PUT", "/api/preferencias", PREFS);
  await cargarOfertas();
  return "Preferencias guardadas y ofertas repuntuadas";
});
$("#btn-sugerir").onclick = e => tarea(e.target, "Pensando búsquedas con la IA", async () => {
  const r = await api("POST", "/api/sugerir");
  $("#b-consultas").value = r.consultas.join(", ");
  $("#b-excluir").value = r.excluir.join(", ");
  const inp = $('#criterios [data-campo="roles"]');
  if (inp) { inp.value = r.roles.join(", "); inp.onchange(); }
  return "Revisa la propuesta y pulsa Guardar";
});

// ---------------------------------------------------------------- Perfil
const CONTACTO = [["nombre", "Nombre"], ["ubicacion", "Ubicación"], ["email", "Email"], ["telefono", "Teléfono"],
  ["linkedin", "LinkedIn"], ["web", "Web o portfolio"]];
// [clave, etiqueta, tipo]: texto | parrafo | lineas (lista, una por línea) | comas (lista separada por comas)
const SECCIONES = [
  ["experiencia", "Experiencia", "puesto", [["puesto", "Puesto"], ["empresa", "Empresa"], ["fechas", "Fechas (MM/AAAA – MM/AAAA)"],
    ["lugar", "Lugar"], ["descripcion", "Qué hacías", "parrafo"], ["logros", "Logros y tareas concretas (uno por línea)", "lineas"],
    ["herramientas", "Programas, herramientas o maquinaria (comas)", "comas"]]],
  ["proyectos", "Proyectos, obras o trabajos destacados", "nombre", [["nombre", "Nombre"], ["rol", "Tu papel"], ["fechas", "Fechas"],
    ["lugar", "Lugar"], ["url", "Enlace"], ["descripcion", "Descripción", "parrafo"], ["logros", "Detalles (uno por línea)", "lineas"],
    ["herramientas", "Programas, herramientas o técnicas (comas)", "comas"],
    ["indicaciones", "Cómo quieres que se describa siempre (opcional)", "parrafo"]]],
  ["formacion", "Formación", "titulo", [["titulo", "Título"], ["centro", "Centro"], ["fechas", "Fechas"]]],
  ["idiomas", "Idiomas", "idioma", [["idioma", "Idioma"], ["nivel", "Nivel"]]],
];
const SUELTOS = [["titular", "Titular (tu profesión en una línea)", "texto"], ["resumen", "Resumen", "parrafo"],
  ["habilidades", "Habilidades (comas)", "comas"], ["certificaciones", "Certificados, licencias, colegiación y carnés (uno por línea)", "lineas"]];

function control(ruta, etiqueta, tipo, valor) {
  const xs = Array.isArray(valor) ? valor : valor ? [valor] : [];
  const v = tipo === "lineas" ? xs.join("\n") : tipo === "comas" ? xs.join(", ") : valor ?? "";
  return `<label>${etiqueta}${tipo === "texto" || tipo === "comas" ? `<input data-ruta="${ruta}" data-tipo="${tipo}" value="${esc(v)}">`
    : `<textarea data-ruta="${ruta}" data-tipo="${tipo}" rows="${tipo === "lineas" ? 4 : 3}">${esc(v)}</textarea>`}</label>`;
}
const verJSON = () => { $("#perfil-json").value = JSON.stringify(PERFIL, null, 2); };

function pintarPerfil(abierto) {
  const c = PERFIL.contacto || (PERFIL.contacto = {});
  $("#contacto").innerHTML = CONTACTO.map(([k, n]) => control(`contacto.${k}`, n, "texto", c[k])).join("");
  $("#perfil-form").innerHTML = `<div class="campos">${SUELTOS.map(([k, n, t]) => control(k, n, t, PERFIL[k])).join("")}</div>` +
    SECCIONES.map(([sec, nombre, titulo, campos]) => `<h3>${nombre}</h3>` + (PERFIL[sec] || []).map((x, i) => `
      <details class="plan" data-item="${sec}.${i}" ${abierto === `${sec}.${i}` ? "open" : ""}>
        <summary>${esc(x[titulo] || "(sin nombre)")}${x.empresa || x.centro || x.nivel ? ` · ${esc(x.empresa || x.centro || x.nivel)}` : ""}</summary>
        <div class="campos">${campos.map(([k, n, t = "texto"]) => control(`${sec}.${i}.${k}`, n, t, x[k])).join("")}</div>
        <button class="mini sec" data-mover="-1">▲</button> <button class="mini sec" data-mover="1">▼</button>
        <button class="mini sec" data-borrar>Quitar</button></details>`).join("") +
      `<button class="mini" data-nuevo="${sec}">Añadir</button>`).join("");

  document.querySelectorAll("#tab-perfil [data-ruta]").forEach(inp => inp.onchange = () => {
    const t = inp.dataset.tipo, partes = inp.dataset.ruta.split("."), clave = partes.pop();
    partes.reduce((o, k) => o[k], PERFIL)[clave] = t === "lineas" ? inp.value.split("\n").map(x => x.trim()).filter(Boolean)
      : t === "comas" ? lista(inp.value) : inp.value.trim();
    verJSON();
  });
  document.querySelectorAll("#perfil-form [data-item]").forEach(d => {
    const [sec, i] = d.dataset.item.split(".");
    d.querySelectorAll("[data-mover]").forEach(b => b.onclick = () => { mover(PERFIL[sec], +i, +b.dataset.mover); pintarPerfil(); });
    d.querySelector("[data-borrar]").onclick = () => { PERFIL[sec].splice(+i, 1); pintarPerfil(); };
  });
  document.querySelectorAll("#perfil-form [data-nuevo]").forEach(b => b.onclick = () => {
    const sec = b.dataset.nuevo; (PERFIL[sec] || (PERFIL[sec] = [])).push({}); pintarPerfil(`${sec}.${PERFIL[sec].length - 1}`); });
  verJSON();
}
$("#perfil-json").onchange = e => {
  try { PERFIL = JSON.parse(e.target.value); pintarPerfil(); } catch (err) { aviso("El JSON no es válido: " + err.message); } };
$("#btn-guardar-perfil").onclick = e => tarea(e.target, "Guardando perfil", async () => {
  await api("PUT", "/api/perfil", PERFIL); return "Perfil guardado"; });
$("#btn-importar").onclick = e => tarea(e.target, "Leyendo tu CV con la IA (1 min)", async () => {
  PERFIL = await api("POST", "/api/perfil/importar", { texto: $("#importar-texto").value }); pintarPerfil();
  return "Importado: revísalo a la derecha"; });

// ---------------------------------------------------------------- Arranque
(async () => {
  [PREFS, PERFIL] = await Promise.all([api("GET", "/api/preferencias"), api("GET", "/api/perfil")]);
  pintarPrefs(); pintarBusqueda(); pintarPerfil(); await cargarOfertas();
  if (!PERFIL.titular && !PERFIL.experiencia?.length) {
    document.querySelector('nav [data-tab="perfil"]').click(); aviso("Empieza por aquí: importa tu CV"); }
})();
