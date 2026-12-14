"use strict";
/* EcoHogar: interfaz web adaptable. Cada vista indica la historia de usuario (HU) que atiende. */
const $ = (s, r = document) => r.querySelector(s);
const main = $("#contenido"), menu = $("#menu");
const NOMBRE = { agua: "Agua", electricidad: "Electricidad" };
const UNIDAD = { agua: "m³", electricidad: "kWh" };
const COLOR = { agua: "#1565c0", electricidad: "#a85b00" };
let yo = null, pendientes = 0, graficos = [];

const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = v => v == null ? "—" : Number(v).toLocaleString("es-PE", { maximumFractionDigits: 3 });
const soles = v => v == null ? "—" : "S/ " + Number(v).toLocaleString("es-PE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dia = f => f.split("-").reverse().join("/");
const hoy = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

function aviso(texto, mal = false) {
  const d = document.createElement("div");
  d.textContent = texto; if (mal) d.className = "mal";
  $("#aviso").replaceChildren(d);
  setTimeout(() => d.remove(), 6000);
}

/* HU14: indicador de carga y error recuperable */
async function api(ruta, { metodo = "GET", cuerpo, archivo } = {}) {
  const op = { method: metodo, headers: { "X-Requested-With": "app" }, signal: AbortSignal.timeout(15000) };
  if (cuerpo) { op.headers["Content-Type"] = "application/json"; op.body = JSON.stringify(cuerpo); }
  if (archivo) op.body = archivo;
  pendientes++; $("#cargando").hidden = false;
  try {
    let r;
    try { r = await fetch("/api/" + ruta, op); }
    catch { throw { mensaje: "No hay respuesta del servidor. Revisa tu conexión y vuelve a intentar; tus datos siguen en pantalla." }; }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) {
      if (r.status === 401 && yo) { yo = null; location.hash = "#/ingreso"; }
      throw { estado: r.status, campo: j.campo, mensaje: typeof j.detail === "string" ? j.detail : "No se pudo completar la operación. Vuelve a intentar." };
    }
    if (metodo !== "GET" && yo?.rol === "usuario") actualizarCampana();
    return j;
  } finally { if (--pendientes === 0) $("#cargando").hidden = true; }
}

/* HU07: icono de mensajes con el número de alertas sin revisar (sin indicador de carga) */
async function actualizarCampana() {
  const icono = $("#campana");
  if (yo?.rol !== "usuario") { icono.hidden = true; return; }
  icono.hidden = false;
  try {
    const r = await fetch("/api/alertas");
    if (!r.ok) return;
    const n = (await r.json()).alertas.filter(a => a.estado === "nueva").length;
    const globo = $(".globo", icono), texto = n ? `Alertas: ${n} sin revisar` : "Alertas: ninguna sin revisar";
    globo.hidden = !n; globo.textContent = n > 99 ? "99+" : n;
    icono.setAttribute("aria-label", texto); icono.title = texto;
  } catch { /* se reintenta en la siguiente navegación */ }
}

/* Envío de formularios: conserva lo escrito y señala el campo con error */
function alEnviar(form, accion) {
  form.noValidate = true;
  const caja = document.createElement("p");
  caja.className = "error"; caja.setAttribute("role", "alert"); form.append(caja);
  form.addEventListener("submit", async e => {
    e.preventDefault();
    caja.textContent = "";
    form.querySelectorAll("[aria-invalid]").forEach(x => x.removeAttribute("aria-invalid"));
    const boton = $("[type=submit]", form); boton.disabled = true;
    try { await accion(Object.fromEntries(new FormData(form)), form); }
    catch (err) {
      caja.textContent = err.mensaje || "Ocurrió un error inesperado.";
      const campo = err.campo && form.elements[err.campo];
      if (campo) { campo.setAttribute("aria-invalid", "true"); campo.focus(); }
    } finally { boton.disabled = false; }
  });
}

/* Información adicional plegada (divulgación progresiva); la etiqueta de advertencia queda visible */
const detalles = (titulo, contenido, etiqueta = "") =>
  `<details class="info"><summary><span class="icono" aria-hidden="true">i</span><span>${titulo}</span>${etiqueta ? `<span class="etiqueta">${etiqueta}</span>` : ""}</summary><div>${contenido}</div></details>`;
const campo = (nombre, etiqueta, tipo = "text", extra = "") =>
  `<label>${etiqueta}<input name="${nombre}" type="${tipo}" ${extra}></label>`;
const selServicio = (sel = "electricidad", nombre = "servicio") =>
  `<label>Servicio<select name="${nombre}">${Object.keys(NOMBRE).map(s => `<option value="${s}" ${s === sel ? "selected" : ""}>${NOMBRE[s]} (${UNIDAD[s]})</option>`).join("")}</select></label>`;
function tabla(cabeceras, filas, vacio = "Aún no hay registros.") {
  if (!filas.length) return `<p class="sub">${vacio}</p>`;
  return `<table class="pila"><thead><tr>${cabeceras.map(c => `<th scope="col">${c}</th>`).join("")}</tr></thead><tbody>${
    filas.map(f => `<tr>${f.map((v, i) => `<td data-t="${cabeceras[i]}">${v}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function grafico(lienzo, etiquetas, datos, color, titulo) {
  graficos.push(new Chart(lienzo, {
    type: "bar",
    data: { labels: etiquetas, datasets: [{ label: titulo, data: datos, backgroundColor: color }] },
    options: { maintainAspectRatio: false, animation: false, scales: { y: { beginAtZero: true } } }
  }));
}

/* ---------- HU01: cuenta e inicio de sesión ---------- */
const SEGUNDOS_VISIBLE = 5;
const trazo = d => `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const OJO = trazo('<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>');
const OJO_TACHADO = trazo('<path d="M9.9 5.2A10.6 10.6 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-2.4 3.3M6.6 6.6A17 17 0 0 0 2 12s3.5 7 10 7a10.5 10.5 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2M3 3l18 18"/>');
const campoClave = autocompletar => `<div class="clave"><label for="clave">Contraseña</label><div class="caja">
  <input id="clave" name="clave" type="password" autocomplete="${autocompletar}" autocapitalize="off" spellcheck="false" required>
  <button type="button" class="ojo" aria-label="Mostrar contraseña" title="Mostrar contraseña" aria-controls="clave">${OJO}</button></div></div>`;

/* El ojo muestra la contraseña unos segundos; se oculta sola, al volver a pulsarlo o al enviar */
function activarOjo(form) {
  const entrada = form.elements.clave, boton = $(".ojo", form);
  let reloj;
  const mostrar = ver => {
    clearTimeout(reloj);
    entrada.type = ver ? "text" : "password";
    const texto = ver ? "Ocultar contraseña" : "Mostrar contraseña";
    boton.setAttribute("aria-label", texto); boton.title = texto;
    boton.innerHTML = ver ? OJO_TACHADO : OJO;
    if (ver) reloj = setTimeout(() => mostrar(false), SEGUNDOS_VISIBLE * 1000);
  };
  boton.onclick = () => mostrar(entrada.type === "password");
  form.addEventListener("submit", () => mostrar(false));
}

function vistaAcceso(registro) {
  main.innerHTML = `<section class="tarjeta angosta"><h1>${registro ? "Crear cuenta" : "Iniciar sesión"}</h1>
  <p class="sub">Controla tu consumo de agua y electricidad antes de que llegue el recibo.</p>
  <form id="f">${registro ? campo("nombre", "Nombre", "text", 'autocomplete="name" required') : ""}
  ${campo("correo", "Correo electrónico", "email", 'autocomplete="email" required')}
  ${campoClave(registro ? "new-password" : "current-password")}
  ${registro ? '<p class="sub">Mínimo 8 caracteres, con letras y números.</p>' : ""}
  <button class="btn" type="submit">${registro ? "Registrarme" : "Ingresar"}</button></form>
  <p>${registro ? '¿Ya tienes cuenta? <a href="#/ingreso">Inicia sesión</a>' : '¿No tienes cuenta? <a href="#/registro">Regístrate</a>'}</p></section>`;
  alEnviar($("#f"), async d => {
    yo = await api(registro ? "registro" : "ingreso", { metodo: "POST", cuerpo: d });
    location.hash = yo.rol === "admin" ? "#/admin" : "#/panel";
  });
  activarOjo($("#f"));
}

/* ---------- HU04 y HU16: panel, tendencia, proyección y tarifas ---------- */
const NOMBRE_MODELO = { lineal: "regresión lineal", movil: "medias móviles de 4 periodos" };
const dec = (v, n = 2) => num(Number(v).toFixed(n));
const valorProyectado = (r, u) => `<strong class="grande">${num(r.consumo)} ${u}</strong>${r.importe == null ? " · configura una tarifa para estimar el costo" : ` · ${soles(r.importe)} con la última tarifa`}`;

/* Explicación plegada del modelo histórico */
function bloqueModelo(pr, u, titulo = "Detalles de la estimación") {
  const rango = pr.minimo == null ? "" : `Rango orientativo: ${num(pr.minimo)} a ${num(pr.maximo)} ${u}. `;
  const error = pr.mae == null ? "" : ` Error medio en ${pr.pruebas} pruebas: ${num(pr.mae)} ${u}.`;
  const metodo = pr.modelo === "movil"
    ? `<p>Promedio de los últimos ${pr.ultimos.length} periodos: (${pr.ultimos.map(num).join(" + ")}) ÷ ${pr.ultimos.length} = ${num(pr.consumo)} ${u}.</p><p>${rango}${error}</p>`
    : `<p>${rango}Basado en ${pr.n} periodos; R² = ${pr.r2 == null ? "—" : num(pr.r2)}.${error}</p><p>R² indica qué parte de la variación de tu consumo explica la recta (de 0 a 1).</p>`;
  return detalles(titulo, `${metodo}
    ${pr.baja ? "<p>Tu consumo varía mucho o faltan datos para comprobar el modelo. Tómalo solo como referencia.</p>" : ""}
    ${pr.mae != null && pr.mae > pr.mae_referencia ? `<p>En las pruebas con tus datos, repetir el último mes se habría equivocado menos (${num(pr.mae_referencia)} ${u}).</p>` : ""}`,
    pr.baja ? "Confiabilidad baja" : "");
}

/* Proyección con lectura de avance */
function bloqueAvance(a, u, pr) {
  const pasado = a.dias >= a.ciclo;
  return `<div class="proyeccion"><h3>Proyección para el próximo recibo${pasado ? "" : ` (hacia el ${dia(a.fecha_recibo)})`}</h3>
    <p>${valorProyectado(a, u)}</p>
    <p class="sub">Con tu avance del ${dia(a.fecha)}: ${num(a.consumido)} ${u} en ${a.dias} día(s).${pasado ? " Ya se cumplió el ciclo habitual: registra la lectura del recibo." : ""}</p>
    ${detalles("Cálculo con el avance", `
      <p>Último recibo: ${num(a.valor_ultimo_recibo)} ${u} el ${dia(a.fecha_ultimo_recibo)}. Avance: ${num(a.valor)} ${u}. Ciclo promedio: ${a.ciclo} días.</p>
      <p>Ritmo actual: ${num(a.consumido)} ÷ ${a.dias} = ${dec(a.ritmo_actual)} ${u} por día.</p>
      ${a.ritmo_historico == null ? "<p>Aún no hay historial suficiente: se usa solo el ritmo actual.</p>" : `
      <p>Ritmo de los últimos ${a.periodos_historicos} periodo(s) con recibo: ${dec(a.ritmo_historico)} ${u} por día.</p>
      <p>Ritmo mixto: ${dec(a.peso * 100, 0)} % del actual y ${dec((1 - a.peso) * 100, 0)} % del histórico = ${dec(a.ritmo)} ${u} por día. Mientras más días pasan, más pesa el actual.</p>`}
      <p>Proyección: ${num(a.consumido)} + ${a.restantes} días × ${dec(a.ritmo)} = ${num(a.consumo)} ${u}.</p>
      <p>Solo con regla de tres serían ${num(a.regla_tres)} ${u}.</p>`)}
    ${pr ? `<p>Según el historial (${NOMBRE_MODELO[pr.modelo]}): ${num(pr.consumo)} ${u}.</p>${bloqueModelo(pr, u, "Detalles del modelo histórico")}` : ""}</div>`;
}

let modeloPanel = "lineal";
const mesSiguiente = p => { const [a, m] = p.split("-").map(Number); return m === 12 ? `${a + 1}-01` : `${a}-${String(m + 1).padStart(2, "0")}`; };
async function vistaPanel() {
  const [p, q] = await Promise.all([api("panel"), api("proyeccion?modelo=" + modeloPanel)]);
  graficos.forEach(g => g.destroy()); graficos = [];
  main.innerHTML = `<h1>Panel de consumo</h1>
  <label class="modelo">Modelo de estimación<select id="modelo"><option value="lineal">Regresión lineal (recta de tendencia)</option><option value="movil">Medias móviles (4 periodos)</option></select></label>
  <div class="rejilla">${["electricidad", "agua"].map(s => {
    const m = Object.keys(p[s].meses).sort(), ult = m.at(-1), ant = m.at(-2);
    const v = ant && p[s].meses[ant] ? (p[s].meses[ult] - p[s].meses[ant]) / p[s].meses[ant] * 100 : null;
    const x = q[s], pr = x.proyeccion;
    return `<section class="tarjeta ${s}" id="sec-${s}"><h2>${NOMBRE[s]} (${p[s].unidad})</h2>${m.length ? `
      <p class="cifra">${num(p[s].meses[ult])} ${p[s].unidad}</p>
      <p class="sub">Periodo ${ult}${v == null ? "" : ` · ${v >= 0 ? "▲ subió" : "▼ bajó"} ${num(Math.abs(v).toFixed(1))} % frente a ${ant}`}</p>
      <div class="lienzo"><canvas id="g-${s}" role="img" aria-label="Consumo mensual de ${s}${pr ? " con línea de estimación y proyección" : ""}: ${m.slice(-12).map(k => k + " " + p[s].meses[k]).join(", ")}${x.avance ? `, proyectado con avance ${x.avance.consumo}` : pr ? `, proyectado ${pr.siguiente} ${pr.consumo}` : ""}"></canvas></div>
      ${x.avance ? bloqueAvance(x.avance, p[s].unidad, pr) : pr ? `<div class="proyeccion"><h3>Proyección para ${pr.siguiente}</h3>
        <p>${valorProyectado(pr, p[s].unidad)}</p>${bloqueModelo(pr, p[s].unidad)}</div>
        <p class="sub">¿Ya avanzó el mes? <a href="#/historial/${s}">Anota un avance de tu medidor</a> para afinar la proyección.</p>`
      : `<p class="nota">Se necesitan al menos ${x.minimo_periodos} periodos con consumo para proyectar con este modelo.</p>`}
      <h3>Cambio de la tarifa (S/ por ${p[s].unidad}, sin IGV)</h3>
      ${x.precios.some(t => t.precio != null) ? `<div class="lienzo bajo"><canvas id="t-${s}" role="img" aria-label="Tarifa de ${s}: ${x.precios.slice(-12).map(t => t.periodo + " " + (t.precio ?? "sin dato")).join(", ")}"></canvas></div>`
        : '<p class="sub">Aún no hay tarifas configuradas para estos periodos. <a href="#/costo">Configurar tarifa</a></p>'}`
      : `<p>Aún no existen ${p[s].lecturas ? "consumos calculables (se necesitan dos lecturas)" : "lecturas registradas"} de ${s}.</p>`}
      <p><a class="btn" href="#/lecturas/${s}">Registrar lectura</a></p></section>`;
  }).join("")}</div>`;
  $("#modelo").value = modeloPanel;
  $("#modelo").onchange = e => { modeloPanel = e.target.value; vistaPanel().catch(fallo); };
  for (const s of ["electricidad", "agua"]) {
    const todos = Object.keys(p[s].meses).sort();
    if (!todos.length) continue;
    const m = todos.slice(-12), pr = q[s].proyeccion, av = q[s].avance;
    const futuro = pr ? pr.siguiente : av ? mesSiguiente(m.at(-1)) : null, etiquetas = futuro ? [...m, futuro] : m;
    const series = [{ type: "bar", label: "Consumo", data: m.map(k => p[s].meses[k]), backgroundColor: COLOR[s], order: 3, grouped: false }];
    if (pr) {
      const curva = Object.fromEntries(pr.periodos.map((k, i) => [k, pr.ajuste[i]]));
      curva[pr.siguiente] = pr.consumo;
      series.push({ type: "line", label: "Estimación", data: etiquetas.map(k => curva[k] ?? null), borderColor: "#111", backgroundColor: "#111",
        borderWidth: 2, pointRadius: 2, tension: 0.35, order: 1 });
    }
    if (futuro) series.push({ type: "bar", label: av ? "Proyección con avance" : "Proyección",
      data: etiquetas.map(k => k === futuro ? (av || pr).consumo : null),
      backgroundColor: COLOR[s] + "40", borderColor: COLOR[s], borderWidth: 2, order: 2, grouped: false });
    graficos.push(new Chart($("#g-" + s), { data: { labels: etiquetas, datasets: series },
      options: { maintainAspectRatio: false, animation: false, scales: { y: { beginAtZero: true } } } }));
    if ($("#t-" + s)) {
      const t = q[s].precios.slice(-12);
      graficos.push(new Chart($("#t-" + s), { type: "line", data: { labels: t.map(x => x.periodo),
        datasets: [{ label: `S/ por ${UNIDAD[s]}`, data: t.map(x => x.precio), borderColor: COLOR[s], backgroundColor: COLOR[s], stepped: true, pointRadius: 3 }] },
        options: { maintainAspectRatio: false, animation: false, scales: { y: { grace: "10%", ticks: { callback: v => Number(v).toFixed(3) } } },
          plugins: { tooltip: { callbacks: { label: c => "S/ " + Number(c.raw).toFixed(4) + " por " + UNIDAD[s] } } } } }));
    }
  }
}

/* ---------- Editar una lectura y eliminar un avance (Registrar e Historial) ---------- */
const botonesLectura = l => `<span class="acciones"><button class="btn sec" type="button" data-id="${l.id_lectura}">Editar<span class="saltar"> lectura del ${dia(l.fecha)}</span></button>${
  l.clase === "avance" ? `<button class="btn peligro" type="button" data-quitar="${l.id_lectura}">Eliminar<span class="saltar"> avance del ${dia(l.fecha)}</span></button>` : ""}</span>`;
function activarAcciones(zona, lecturas, u, alCambiar) {
  const buscar = id => lecturas.find(l => l.id_lectura == id);
  zona.querySelectorAll("button[data-id]").forEach(b => b.onclick = () => editarLectura(buscar(b.dataset.id), u, alCambiar));
  zona.querySelectorAll("button[data-quitar]").forEach(b => b.onclick = async () => {
    const l = buscar(b.dataset.quitar);
    if (!confirm(`¿Eliminar el avance del ${dia(l.fecha)} (${num(l.valor)} ${u})? No se puede deshacer.`)) return;
    b.disabled = true;
    try { await api("lecturas/" + l.id_lectura, { metodo: "DELETE" }); aviso(`Avance del ${dia(l.fecha)} eliminado.`); await alCambiar(); }
    catch (e) { b.disabled = false; aviso(e.mensaje, true); }
  });
}
function editarLectura(l, u, alCambiar) {
  $("#editor").innerHTML = `<section class="tarjeta"><h2>Editar lectura del ${dia(l.fecha)}</h2><form id="fe"><div class="fila">
  <label>Tipo de lectura<select name="clase"><option value="recibo">Lectura del recibo</option><option value="avance" ${l.clase === "avance" ? "selected" : ""}>Avance de mi medidor</option></select></label>
  ${campo("fecha", "Fecha", "date", `value="${l.fecha}" max="${hoy()}"`)}${campo("valor", `Lectura (${u})`, "text", `inputmode="decimal" value="${l.valor}"`)}
  ${campo("observacion", "Observación", "text", `value="${esc(l.observacion || "")}"`)}</div>
  <div><button class="btn" type="submit">Guardar cambios</button> <button class="btn sec" type="button" id="cancelar">Cancelar</button></div></form></section>`;
  $("#cancelar").onclick = () => $("#editor").innerHTML = "";
  alEnviar($("#fe"), async d => {
    await api("lecturas/" + l.id_lectura, { metodo: "PUT", cuerpo: { ...d, valor: d.valor.replace(",", ".") } });
    aviso("Lectura actualizada; consumo y costo recalculados."); await alCambiar();
  });
  $("#fe").elements.valor.focus();
}

/* ---------- HU02 y HU03: registro de lecturas ---------- */
async function vistaLecturas(s = "electricidad") {
  if (!NOMBRE[s]) s = "electricidad";
  const h = await api("lecturas?servicio=" + s);
  const ult = h.ultimo_recibo;
  main.innerHTML = `<h1>Registrar lectura de ${s === "agua" ? "agua" : "electricidad"}</h1>
  <p><a class="btn ${s === "electricidad" ? "" : "sec"}" href="#/lecturas/electricidad">Electricidad (kWh)</a>
     <a class="btn ${s === "agua" ? "" : "sec"}" href="#/lecturas/agua">Agua (m³)</a></p>
  <section class="tarjeta ${s}"><p class="sub">Anota el número que marca tu medidor. ${ult ? `Último recibo: <strong>${num(ult.valor)} ${h.unidad}</strong> el ${dia(ult.fecha)}.` : "Esta será tu lectura inicial."}</p>
  <form id="f"><div class="fila"><label>Tipo de lectura<select name="clase"><option value="">Selecciona…</option><option value="recibo">Lectura del recibo</option><option value="avance">Avance de mi medidor</option></select></label>
  ${campo("fecha", "Fecha de lectura", "date", `max="${hoy()}" value="${hoy()}" required`)}
  ${campo("valor", `Lectura del medidor (${h.unidad})`, "text", 'inputmode="decimal" autocomplete="off" required')}
  ${campo("observacion", "Observación (opcional)", "text", 'maxlength="200"')}</div>
  <button class="btn" type="submit">Guardar</button></form><div id="res" aria-live="polite"></div></section>
  <div id="editor"></div><section class="tarjeta"><h2>Últimas lecturas</h2><div id="ult"></div></section>`;
  const pinta = ls => {
    $("#ult").innerHTML = tabla(["Fecha", "Tipo", `Lectura (${h.unidad})`, "Consumo", "Acción"],
      ls.slice(-5).reverse().map(l => [dia(l.fecha), tipoLectura(l), num(l.valor), consumoLectura(l), botonesLectura(l)]));
    activarAcciones($("#ult"), ls, h.unidad, () => vistaLecturas(s));
  };
  pinta(h.lecturas);
  alEnviar($("#f"), async (d, f) => {
    if (!d.clase) throw { campo: "clase", mensaje: "Indica si es una lectura del recibo o un avance de tu medidor." };
    const r = await api("lecturas", { metodo: "POST", cuerpo: { ...d, valor: d.valor.replace(",", "."), servicio: s } });
    aviso(r.clase === "avance" ? `Avance guardado en ${r.unidad}.` : `Lectura guardada en ${r.unidad}.`);
    $("#res").innerHTML = r.alerta ? `<div class="alerta"><span>⚠ ${esc(r.alerta)}</span><a href="#/recomendaciones">Ver recomendaciones</a></div>`
      : r.avance ? `<p class="nota">Proyección para el próximo recibo: <strong>${num(r.avance.consumo)} ${r.unidad}</strong>. <a href="#/panel">Ver en el panel</a></p>` : "";
    f.elements.valor.value = ""; f.elements.observacion.value = ""; f.elements.clase.value = ""; $("#editor").innerHTML = "";
    pinta((await api("lecturas?servicio=" + s)).lecturas);
  });
}

/* ---------- HU05 y HU09: historial y edición (HU16: avance en la última fila) ---------- */
const tipoLectura = l => l.clase === "avance" ? '<span class="etiqueta">Avance</span>' : "Recibo";
const consumoLectura = l => l.clase === "avance" && l.consumo != null ? `<span>${num(l.consumo)} <small>(avance)</small></span>` : num(l.consumo);

async function vistaHistorial(servicio) {
  main.innerHTML = `<h1>Historial de consumo</h1><section class="tarjeta"><form id="f"><div class="fila">${selServicio(NOMBRE[servicio] ? servicio : "electricidad")}
  ${campo("desde", "Desde", "date")}${campo("hasta", "Hasta", "date")}</div><button class="btn" type="submit">Aplicar filtro</button></form></section>
  <div id="editor"></div><section class="tarjeta" id="res" aria-live="polite"></section>`;
  const f = $("#f");
  async function cargar() {
    const d = Object.fromEntries(new FormData(f));
    $("#res").innerHTML = ""; $("#editor").innerHTML = "";
    const h = await api("lecturas?" + new URLSearchParams(d));
    const u = h.unidad;
    $("#res").innerHTML = `<h2>${NOMBRE[d.servicio]}: ${h.lecturas.length} lectura(s)</h2>` + tabla(
      ["Fecha", "Tipo", `Lectura (${u})`, `Consumo (${u})`, "Observación", "Acción"],
      h.lecturas.filter(l => l.id_lectura !== h.avance?.id_lectura).map(l => [dia(l.fecha), tipoLectura(l), num(l.valor), consumoLectura(l), esc(l.observacion || "—"), botonesLectura(l)]),
      "No existen registros para el periodo seleccionado.") + (h.ultimo_recibo ? filaAvance(h) : '<p class="sub">Registra primero una lectura del recibo para poder anotar avances.</p>');
    activarAcciones($("#res"), h.avance ? [...h.lecturas, h.avance] : h.lecturas, u, cargar);
    if (h.ultimo_recibo) alEnviar($("#fa"), async x => {
      const a = h.avance;
      const r = await api(a ? "lecturas/" + a.id_lectura : "lecturas", { metodo: a ? "PUT" : "POST",
        cuerpo: { ...x, valor: x.valor.replace(",", "."), servicio: d.servicio, clase: "avance" } });
      aviso(`Avance guardado. Proyección para el próximo recibo: ${num(r.avance.consumo)} ${r.unidad}.`);
      await cargar();
    });
  }
  /* Última fila: el avance vigente (editable) o una fila vacía para anotarlo */
  function filaAvance(h) {
    const a = h.avance, desde = new Date(h.ultimo_recibo.fecha + "T00:00:00Z");
    desde.setUTCDate(desde.getUTCDate() + 1);
    return `<form id="fa" class="avance"><h3>${a ? "Avance actual de tu medidor" : "Anotar avance de tu medidor"}</h3><div class="fila">
      ${campo("fecha", "Fecha del avance", "date", `value="${a ? a.fecha : hoy()}" min="${desde.toISOString().slice(0, 10)}" max="${hoy()}"`)}
      ${campo("valor", `Marca del medidor (${h.unidad})`, "text", `inputmode="decimal" autocomplete="off" value="${a ? a.valor : ""}"`)}
      ${campo("observacion", "Observación (opcional)", "text", `maxlength="200" value="${esc(a?.observacion || "")}"`)}</div>
      <p class="sub">Último recibo: ${num(h.ultimo_recibo.valor)} ${h.unidad} el ${dia(h.ultimo_recibo.fecha)}.${a ? ` Consumido desde entonces: <strong>${num(a.consumo)} ${h.unidad}</strong>.` : ""} El avance no cuenta como consumo facturado.</p>
      <div><button class="btn" type="submit">${a ? "Actualizar avance" : "Guardar avance"}</button> <a class="btn sec" href="#/panel">Ver proyección</a>${
        a ? ` <button class="btn peligro" type="button" data-quitar="${a.id_lectura}">Eliminar avance</button>` : ""}</div></form>`;
  }
  alEnviar(f, cargar);
  await cargar();
}

/* ---------- HU06: costo estimado ---------- */
async function vistaCosto(periodo = "") {
  const [c, t] = await Promise.all([api("costo?periodo=" + periodo), api("tarifas")]);
  main.innerHTML = `<h1>Costo estimado</h1>
  ${c.periodos.length ? `<label style="max-width:240px">Periodo<select id="per">${c.periodos.map(p => `<option ${p === c.periodo ? "selected" : ""}>${p}</option>`).join("")}</select></label><br>` : ""}
  <div class="rejilla">${c.servicios.map(s => `<section class="tarjeta ${s.servicio}"><h2>${NOMBRE[s.servicio]}</h2>
    ${s.importe == null ? `<p class="nota">${esc(s.mensaje)}</p>` : `<p class="cifra">${soles(s.importe)}</p><p class="sub">${num(s.consumo)} ${s.unidad} en ${c.periodo}</p>`}
    ${s.recibo != null && s.importe != null ? `<p>Cargo del mes según recibo: <strong>${soles(s.recibo)}</strong><br>Diferencia: ${num((Math.abs(s.importe - s.recibo) / s.recibo * 100).toFixed(2))} %</p>` : ""}</section>`).join("")}</div>
  <section class="tarjeta"><h2>Total estimado: <span id="total">${soles(c.total)}</span></h2>${detalles("¿Qué incluye este total?", "<p>Estimación referencial: no incluye deudas, moras, intereses ni redondeos del recibo.</p>")}</section>
  <section class="tarjeta"><h2>Configurar tarifa</h2><form id="f"><div class="fila">${selServicio()}
  ${campo("vigencia_desde", "Vigente desde", "date", `value="${hoy()}"`)}${campo("valor_unitario", "Precio por unidad (S/)", "text", 'inputmode="decimal"')}
  ${campo("cargo_fijo", "Cargos fijos del mes (S/)", "text", 'inputmode="decimal" value="0"')}${campo("igv", "IGV (%)", "text", 'inputmode="decimal" value="18"')}
  ${campo("cargo_unitario_sin_igv", "Otros cargos sin IGV por unidad (S/, normalmente 0)", "text", 'inputmode="decimal" value="0"')}</div>
  <button class="btn" type="submit">Guardar tarifa</button></form></section>
  <section class="tarjeta"><h2>Tarifas registradas</h2>${tabla(["Servicio", "Vigente desde", "Precio", "Cargos fijos", "IGV", "Otros sin IGV por unidad"],
    t.map(x => [NOMBRE[x.servicio], dia(x.vigencia_desde), "S/ " + x.valor_unitario.toFixed(4), soles(x.cargo_fijo), x.igv + " %", "S/ " + x.cargo_unitario_sin_igv.toFixed(4)]), "No hay tarifas configuradas.")}</section>`;
  if ($("#per")) $("#per").onchange = e => location.hash = "#/costo/" + e.target.value;
  alEnviar($("#f"), async d => {
    for (const k in d) d[k] = d[k].replace(",", ".");
    await api("tarifas", { metodo: "POST", cuerpo: d }); aviso("Tarifa guardada."); await vistaCosto(periodo);
  });
}

/* ---------- HU07: umbrales y alertas ---------- */
async function vistaAlertas() {
  const a = await api("alertas");
  main.innerHTML = `<h1>Alertas de consumo</h1><div class="rejilla">${["electricidad", "agua"].map(s => `
  <section class="tarjeta ${s}"><h2>Umbral mensual de ${s}</h2><form data-s="${s}">${campo("limite", `Límite (${UNIDAD[s]} por mes)`, "text", `inputmode="decimal" value="${a.umbrales[s] ?? ""}"`)}
  <button class="btn" type="submit">Guardar umbral</button></form></section>`).join("")}</div>
  <section class="tarjeta"><h2>Alertas generadas</h2>${a.alertas.length ? a.alertas.map(x => `<div class="alerta ${x.estado === "leida" ? "leida" : ""}"><span>⚠ ${esc(x.mensaje)}</span>
  ${x.estado === "nueva" ? `<button class="btn sec" type="button" data-id="${x.id_alerta}">Marcar como revisada</button>` : "<span>Revisada</span>"}</div>`).join("") : '<p class="sub">No hay alertas: tu consumo está dentro de los límites definidos.</p>'}</section>`;
  main.querySelectorAll("form[data-s]").forEach(f => alEnviar(f, async d => {
    await api("umbrales/" + f.dataset.s, { metodo: "PUT", cuerpo: { limite: d.limite.replace(",", ".") } });
    aviso("Umbral guardado."); await vistaAlertas();
  }));
  main.querySelectorAll("button[data-id]").forEach(b => b.onclick = async () => {
    try { await api(`alertas/${b.dataset.id}/leida`, { metodo: "POST" }); await vistaAlertas(); } catch (e) { aviso(e.mensaje, true); }
  });
}

/* ---------- HU08: recomendaciones ---------- */
async function vistaRecomendaciones() {
  const r = await api("recomendaciones");
  main.innerHTML = `<h1>Recomendaciones de ahorro</h1><div class="rejilla">${r.map(x => `<section class="tarjeta ${x.servicio}"><h2>${NOMBRE[x.servicio]}</h2>
  <p class="${x.condicion === "incremento" ? "nota" : "sub"}">${x.condicion === "incremento"
    ? `Se detectó un consumo elevado en ${x.periodo}${x.variacion > 0 ? ` (+${num(x.variacion)} % frente al periodo anterior)` : ""}${x.supera_umbral ? " y supera tu umbral" : ""}.`
    : "No se detectaron incrementos. Consejos generales:"}</p><ul>${x.recomendaciones.map(t => `<li>${esc(t)}</li>`).join("")}</ul></section>`).join("")}</div>`;
}

/* ---------- Recibos en PDF: doce meses por año y servicio ---------- */
const MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Setiembre", "Octubre", "Noviembre", "Diciembre"];
let filtroRecibos = { servicio: "electricidad", anio: null };
async function vistaRecibos() {
  const r = await api("recibos");
  const actual = new Date().getFullYear();
  const anios = [...new Set([actual, actual - 1, ...r.map(x => +x.periodo.slice(0, 4))])].sort((a, b) => b - a);
  if (!anios.includes(filtroRecibos.anio)) filtroRecibos.anio = actual;
  const opMes = sel => MESES.map((m, i) => `<option value="${String(i + 1).padStart(2, "0")}" ${i + 1 === sel ? "selected" : ""}>${m}</option>`).join("");
  const opAnio = sel => anios.map(a => `<option ${a === sel ? "selected" : ""}>${a}</option>`).join("");
  const { servicio, anio } = filtroRecibos;
  const delAnio = r.filter(x => x.servicio === servicio && x.periodo.startsWith(anio + "-"));
  const filas = MESES.map((nombre, i) => {
    const periodo = `${anio}-${String(i + 1).padStart(2, "0")}`, x = delAnio.find(y => y.periodo === periodo);
    const oculto = `<span class="saltar"> ${nombre} ${anio}</span>`;
    return [nombre, x ? soles(x.importe) : "—", x ? "Cargado" : "Sin recibo", x
      ? `<span class="acciones"><a class="btn sec" href="/api/recibos/${x.id_recibo}/pdf" target="_blank" rel="noopener">Ver PDF${oculto}</a>
         <button class="btn sec" type="button" data-editar="${x.id_recibo}">Editar${oculto}</button>
         <button class="btn peligro" type="button" data-borrar="${x.id_recibo}">Eliminar${oculto}</button></span>`
      : `<button class="btn sec" type="button" data-subir="${i + 1}">Subir${oculto}</button>`];
  });
  main.innerHTML = `<h1>Mis recibos</h1><div id="editor"></div>
  <section class="tarjeta"><div class="fila"><label>Ver servicio<select id="v-servicio">${Object.keys(NOMBRE).map(s => `<option value="${s}" ${s === servicio ? "selected" : ""}>${NOMBRE[s]}</option>`).join("")}</select></label>
  <label>Ver año<select id="v-anio">${opAnio(anio)}</select></label></div>
  <h2>${NOMBRE[servicio]} ${anio}: ${delAnio.length} de 12 recibos</h2>${tabla(["Mes", "Cargo del mes", "Estado", "Acciones"], filas)}</section>
  <section class="tarjeta"><h2>Subir recibo en PDF</h2><p class="sub">Un recibo por mes. Solo se conserva la primera hoja. Máximo 5 MB.</p>
  <form id="f"><div class="fila">${selServicio(servicio)}<label>Mes<select name="periodo"><option value="">Selecciona…</option>${opMes(0)}</select></label>
  <label>Año<select name="anio">${opAnio(anio)}</select></label>${campo("importe", "Cargo del mes, sin deudas (S/, opcional)", "text", 'inputmode="decimal"')}
  ${campo("archivo", "Archivo PDF", "file", 'accept="application/pdf"')}</div><button class="btn" type="submit">Subir recibo</button></form></section>`;
  $("#v-servicio").onchange = e => { filtroRecibos.servicio = e.target.value; vistaRecibos().catch(fallo); };
  $("#v-anio").onchange = e => { filtroRecibos.anio = +e.target.value; vistaRecibos().catch(fallo); };
  alEnviar($("#f"), async (d, f) => {
    if (!d.periodo) throw { campo: "periodo", mensaje: "Selecciona el mes del recibo." };
    if (!f.elements.archivo.files.length) throw { campo: "archivo", mensaje: "Selecciona un archivo PDF." };
    const fd = new FormData(f);
    fd.set("periodo", `${d.anio}-${d.periodo}`); fd.delete("anio"); fd.set("importe", d.importe.replace(",", "."));
    await api("recibos", { metodo: "POST", archivo: fd });
    filtroRecibos = { servicio: d.servicio, anio: +d.anio };
    aviso(`Recibo de ${MESES[d.periodo - 1]} ${d.anio} guardado.`); await vistaRecibos();
  });
  main.querySelectorAll("[data-subir]").forEach(b => b.onclick = () => {
    const f = $("#f"); f.elements.periodo.value = b.dataset.subir.padStart(2, "0");
    f.scrollIntoView(); f.elements.archivo.focus();
  });
  main.querySelectorAll("[data-borrar]").forEach(b => b.onclick = async () => {
    const x = r.find(y => y.id_recibo == b.dataset.borrar), cual = `${MESES[x.periodo.slice(5) - 1]} ${x.periodo.slice(0, 4)}`;
    if (!confirm(`¿Eliminar el recibo de ${x.servicio} de ${cual}? No se puede deshacer.`)) return;
    b.disabled = true;
    try { await api("recibos/" + x.id_recibo, { metodo: "DELETE" }); aviso(`Recibo de ${cual} eliminado.`); await vistaRecibos(); }
    catch (e) { b.disabled = false; aviso(e.mensaje, true); }
  });
  main.querySelectorAll("[data-editar]").forEach(b => b.onclick = () => {
    const x = r.find(y => y.id_recibo == b.dataset.editar), mes = +x.periodo.slice(5), a = +x.periodo.slice(0, 4);
    $("#editor").innerHTML = `<section class="tarjeta ${x.servicio}"><h2>Editar recibo de ${NOMBRE[x.servicio].toLowerCase()}: ${MESES[mes - 1]} ${a}</h2><form id="fe"><div class="fila">
    <label>Nuevo mes<select name="periodo">${opMes(mes)}</select></label><label>Nuevo año<select name="anio">${opAnio(a)}</select></label>
    ${campo("importe", "Cargo del mes (S/, opcional)", "text", `inputmode="decimal" value="${x.importe ?? ""}"`)}</div>
    <div><button class="btn" type="submit">Guardar cambios</button> <button class="btn sec" type="button" id="cancelar">Cancelar</button></div></form></section>`;
    $("#cancelar").onclick = () => $("#editor").innerHTML = "";
    alEnviar($("#fe"), async d => {
      await api("recibos/" + x.id_recibo, { metodo: "PUT", cuerpo: { periodo: `${d.anio}-${d.periodo}`, importe: d.importe.replace(",", ".") } });
      filtroRecibos = { servicio: x.servicio, anio: +d.anio };
      aviso(`Recibo guardado en ${MESES[d.periodo - 1]} ${d.anio}.`); await vistaRecibos();
    });
    $("#editor").scrollIntoView(); $("#fe").elements.periodo.focus();
  });
}

/* ---------- HU12: encuesta ---------- */
const PREGUNTAS = ["La plataforma es fácil de usar.", "Entiendo la información de mi consumo.", "El costo estimado me resulta útil.",
  "Las alertas y recomendaciones me ayudan a ahorrar.", "Recomendaría la plataforma a otras personas."];
async function vistaEncuesta() {
  const e = await api("encuesta");
  main.innerHTML = `<h1>Encuesta de satisfacción</h1><section class="tarjeta">${e.respondida
    ? "<p>Ya registramos tu respuesta. ¡Gracias por participar!</p>"
    : `<p class="sub">1 = muy en desacuerdo · 5 = muy de acuerdo. Todas las preguntas son obligatorias.</p><form id="f">${PREGUNTAS.map((p, i) =>
      `<label>${i + 1}. ${p}<select name="p${i}"><option value="">Selecciona…</option>${[1, 2, 3, 4, 5].map(n => `<option>${n}</option>`).join("")}</select></label>`).join("")}
      <label>Comentario (opcional)<textarea name="comentario" maxlength="500" rows="3"></textarea></label><button class="btn" type="submit">Enviar encuesta</button></form>`}</section>`;
  if (!e.respondida) alEnviar($("#f"), async d => {
    const falta = PREGUNTAS.findIndex((_, i) => !d["p" + i]);
    if (falta >= 0) throw { campo: "p" + falta, mensaje: `Falta responder la pregunta ${falta + 1}; la encuesta no se contabilizó.` };
    await api("encuesta", { metodo: "POST", cuerpo: { respuestas: PREGUNTAS.map((_, i) => +d["p" + i]), comentario: d.comentario } });
    await vistaEncuesta();
  });
}

/* ---------- HU10, HU11, HU12: administración ---------- */
async function vistaAdmin() {
  const a = new Date().getFullYear();
  main.innerHTML = `<h1>Actividad de los participantes</h1><section class="tarjeta"><form id="f"><div class="fila">
  ${campo("desde", "Desde", "date", `value="${a}-01-01"`)}${campo("hasta", "Hasta", "date", `value="${hoy()}"`)}</div><button class="btn" type="submit">Consultar</button></form></section><div id="res"></div>`;
  async function cargar() {
    $("#res").innerHTML = "";
    const r = await api("admin/resumen?" + new URLSearchParams(new FormData($("#f"))));
    $("#res").innerHTML = `<div class="rejilla">${[["Hogares inscritos", r.inscritos], ["Participantes activos", r.activos], ["Registros del periodo", r.registros]]
      .map(([t, v]) => `<section class="tarjeta"><h2>${t}</h2><p class="cifra">${v}</p></section>`).join("")}</div>
      <section class="tarjeta"><h2>Registros por mes</h2>${tabla(["Periodo", "Servicio", "Registros"], r.detalle.map(x => [x.periodo, NOMBRE[x.servicio], x.registros]), "Sin registros en el periodo.")}</section>`;
  }
  alEnviar($("#f"), cargar); await cargar();
}
async function vistaComparacion() {
  const a = new Date().getFullYear();
  main.innerHTML = `<h1>Comparación del consumo inicial y final</h1><section class="tarjeta"><form id="f"><div class="fila">
  ${campo("inicio_desde", "Periodo inicial: desde", "date", `value="${a}-03-01"`)}${campo("inicio_hasta", "Periodo inicial: hasta", "date", `value="${a}-05-31"`)}
  ${campo("fin_desde", "Periodo final: desde", "date", `value="${a}-09-01"`)}${campo("fin_hasta", "Periodo final: hasta", "date", `value="${a}-11-30"`)}</div>
  <button class="btn" type="submit">Comparar</button></form></section><section class="tarjeta" id="res"></section>`;
  async function cargar() {
    $("#res").innerHTML = "";
    const r = await api("admin/comparacion?" + new URLSearchParams(new FormData($("#f"))));
    $("#res").innerHTML = tabla(["Participante", "Servicio", "Inicial", "Final", "Variación"], r.map(x => [x.participante, NOMBRE[x.servicio],
      x.inicial == null ? "—" : `${num(x.inicial)} ${x.unidad}`, x.final == null ? "—" : `${num(x.final)} ${x.unidad}`,
      !x.suficiente ? "Datos insuficientes" : x.variacion == null ? "No calculable" : `${x.variacion > 0 ? "▲ +" : "▼ "}${num(x.variacion)} %`]), "No hay participantes.");
  }
  alEnviar($("#f"), cargar); await cargar();
}
async function vistaSatisfaccion() {
  const r = await api("admin/satisfaccion");
  main.innerHTML = `<h1>Satisfacción de los usuarios</h1><section class="tarjeta"><p class="cifra">${r.satisfaccion == null ? "Sin respuestas" : num(r.satisfaccion) + " %"}</p>
  <p class="sub">Encuestas válidas: ${r.respuestas}. Se considera satisfecha una respuesta con promedio de 4 o más. Meta del proyecto: 80 %.</p>
  ${tabla(["Pregunta", "Promedio (1 a 5)"], r.promedios.map((p, i) => [PREGUNTAS[i], num(p)]), "Aún no hay respuestas que consolidar.")}</section>`;
}

/* ---------- navegación y control por rol (HU13) ---------- */
const RUTAS = {
  usuario: { panel: ["Panel", vistaPanel], lecturas: ["Registrar", vistaLecturas], historial: ["Historial", vistaHistorial], costo: ["Costo", vistaCosto],
    alertas: ["Alertas", vistaAlertas], recomendaciones: ["Consejos", vistaRecomendaciones], recibos: ["Recibos", vistaRecibos], encuesta: ["Encuesta", vistaEncuesta] },
  admin: { admin: ["Actividad", vistaAdmin], comparacion: ["Comparación", vistaComparacion], satisfaccion: ["Satisfacción", vistaSatisfaccion] }
};
const ROL = { usuario: "Usuario", admin: "Administrador" };
let turno = 0;
async function navegar() {
  const mio = ++turno;
  const [ruta = "", arg] = location.hash.replace(/^#\/?/, "").split("/");
  graficos.forEach(g => g.destroy()); graficos = [];
  menu.classList.remove("abierto"); $("#btn-menu").setAttribute("aria-expanded", "false");
  if (!yo) { try { yo = await api("yo"); } catch (e) { if (e.estado !== 401) return fallo(e); } }
  if (mio !== turno) return;
  $("#btn-menu").hidden = !yo;
  const icono = $("#campana");
  cerrarOpciones();
  $("#usuario").hidden = !yo;
  if (!yo) { menu.innerHTML = ""; icono.hidden = true; $(".globo", icono).hidden = true; return vistaAcceso(ruta === "registro"); }
  const rutas = RUTAS[yo.rol], inicio = Object.keys(rutas)[0];
  const actual = ["", "ingreso", "registro"].includes(ruta) ? inicio : ruta;
  menu.innerHTML = Object.entries(rutas).map(([k, [t]]) => `<a href="#/${k}" ${k === actual ? 'aria-current="page"' : ""}>${t}</a>`).join("")
;
  const primero = yo.nombre.trim().split(/\s+/)[0], rol = ROL[yo.rol] || yo.rol;
  $("#u-nombre").textContent = primero; $("#u-rol").textContent = rol;
  $("#u-completo").textContent = yo.nombre; $("#u-correo").textContent = yo.correo;
  $("#perfil").setAttribute("aria-label", `${primero}, ${rol}: opciones de la cuenta`);
  actual === "alertas" ? icono.setAttribute("aria-current", "page") : icono.removeAttribute("aria-current");
  actualizarCampana();
  if (!rutas[actual]) {
    main.innerHTML = `<section class="tarjeta"><h1>Acceso denegado</h1><p>Tu rol no tiene permiso para esta sección.</p><a class="btn" href="#/${inicio}">Volver al inicio</a></section>`;
    return;
  }
  document.title = rutas[actual][0] + " · EcoHogar";
  try { await rutas[actual][1](arg); main.focus({ preventScroll: true }); } catch (e) { if (yo) fallo(e); }
}
function fallo(e) {
  main.innerHTML = `<section class="tarjeta"><h1>No se pudo cargar</h1><p class="error">${esc(e.mensaje || "Error inesperado.")}</p><button class="btn" type="button" id="re">Reintentar</button></section>`;
  $("#re").onclick = navegar;
}
$("#btn-menu").onclick = () => { cerrarOpciones(); $("#btn-menu").setAttribute("aria-expanded", menu.classList.toggle("abierto")); };

/* Opciones de la cuenta: se cierran con Escape, al pulsar fuera, al salir con el teclado o al navegar */
function abrirOpciones(abrir) {
  $("#opciones").hidden = !abrir;
  $("#perfil").setAttribute("aria-expanded", abrir);
}
const cerrarOpciones = () => abrirOpciones(false);
$("#perfil").onclick = () => {
  menu.classList.remove("abierto"); $("#btn-menu").setAttribute("aria-expanded", "false");
  abrirOpciones($("#opciones").hidden);
};
addEventListener("click", e => { if (!$("#usuario").contains(e.target)) cerrarOpciones(); });
$("#usuario").addEventListener("keydown", e => {
  if (e.key === "Escape" && !$("#opciones").hidden) { cerrarOpciones(); $("#perfil").focus(); }
});
$("#usuario").addEventListener("focusout", e => { if (e.relatedTarget && !$("#usuario").contains(e.relatedTarget)) cerrarOpciones(); });
$("#salir").onclick = async () => {
  cerrarOpciones();
  try { await api("salir", { metodo: "POST" }); yo = null; location.hash = "#/ingreso"; } catch (e) { aviso(e.mensaje, true); }
};
addEventListener("hashchange", navegar);
navegar();
