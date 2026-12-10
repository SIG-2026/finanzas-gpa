// Finanzas GPA — PWA. Habla con la API /api/* (la misma que usa Copilot).
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const cop = (v) => (v < 0 ? "-$" : "$") + Math.abs(Math.round(v)).toLocaleString("es-CO");
const pct = (v) => `${Math.round(v * 100)} %`;
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (v) => (v === "" || v == null ? null : Number(String(v).replace(/[^\d,-]/g, "").replace(",", ".")));
const ICONO = { verde: "✓", amarillo: "!", rojo: "✕" };
const ETIQUETA = { verde: "Saludable", amarillo: "Precaución", rojo: "Alerta" };

let config, msal, cuenta;
let periodo = new Date().toISOString().slice(0, 7);

// ---------------------------------------------------------------- autenticación
async function iniciarAuth() {
  config = await fetch("/config.json").then((r) => r.json());
  if (config.modo === "dev") {
    const u = localStorage.getItem("usuarioDev") || "demo";
    $("#nombre-usuario").textContent = `${u} (modo local)`;
    return true;
  }
  if (config.modo === "local") return iniciarCuentaLocal();
  await cargarScript("https://alcdn.msauth.net/browser/2.38.3/js/msal-browser.min.js");
  msal = new window.msal.PublicClientApplication({
    auth: { clientId: config.clientId, authority: `https://login.microsoftonline.com/${config.tenantId}`, redirectUri: location.origin + "/" },
    cache: { cacheLocation: "localStorage" },
  });
  const r = await msal.handleRedirectPromise();
  cuenta = r?.account || msal.getAllAccounts()[0];
  if (!cuenta) {
    $("#pantalla-login").hidden = false;
    $("#btn-entrar").onclick = () => msal.loginRedirect({ scopes: [config.scope] });
    return false;
  }
  $("#nombre-usuario").textContent = cuenta.name || cuenta.username;
  $("#btn-salir").hidden = false;
  $("#btn-salir").onclick = () => msal.logoutRedirect({ account: cuenta });
  return true;
}

// Usuario y contraseña propios (AUTH_MODO=local)
function iniciarCuentaLocal() {
  const token = localStorage.getItem("token");
  const usuario = localStorage.getItem("usuario");
  const salir = () => { localStorage.removeItem("token"); localStorage.removeItem("usuario"); location.reload(); };
  if (token && usuario) {
    $("#nombre-usuario").textContent = usuario;
    $("#btn-salir").hidden = false;
    $("#btn-salir").onclick = salir;
    return true;
  }
  let registro = false;
  const pantalla = $("#pantalla-cuenta"); pantalla.hidden = false;
  const pintar = () => {
    $("#titulo-cuenta").textContent = registro ? "Crear cuenta" : "Ingresar";
    $("#btn-cuenta").textContent = registro ? "Crear cuenta" : "Ingresar";
    $("#btn-cambiar-modo").textContent = registro ? "¿Ya tienes cuenta? Ingresa" : "¿No tienes cuenta? Regístrate";
    $("#campo-codigo").hidden = !(registro && config.registroConCodigo);
    const clave = $("#form-cuenta").clave;
    clave.minLength = registro ? 8 : 1;
    clave.autocomplete = registro ? "new-password" : "current-password";
    clave.placeholder = registro ? "Mínimo 8 caracteres" : "";
  };
  $("#btn-cambiar-modo").onclick = () => { registro = !registro; pintar(); };
  $("#form-cuenta").onsubmit = async (ev) => {
    ev.preventDefault();
    const d = datosForm(ev.target);
    const cuerpo = { usuario: d.usuario, clave: d.clave, ...(registro && d.codigo ? { codigo: d.codigo } : {}) };
    const r = await fetch(registro ? "/auth/registro" : "/auth/ingreso",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });
    const datos = await r.json().catch(() => ({}));
    if (!r.ok) {
      const det = datos.detail;
      return aviso(typeof det === "string" ? det : "Revisa usuario (mín. 3 caracteres) y contraseña (mín. 8 al registrarte).");
    }
    localStorage.setItem("token", datos.token);
    localStorage.setItem("usuario", datos.usuario);
    location.reload();
  };
  pintar();
  return false;
}

function cargarScript(src) {
  return new Promise((ok, mal) => {
    const s = document.createElement("script");
    s.src = src; s.onload = ok; s.onerror = () => mal(new Error("No se pudo cargar el inicio de sesión"));
    document.head.append(s);
  });
}

async function cabeceras() {
  const h = { "Content-Type": "application/json" };
  if (config.modo === "dev") {
    h["X-Usuario-Dev"] = localStorage.getItem("usuarioDev") || "demo";
  } else if (config.modo === "local") {
    h.Authorization = `Bearer ${localStorage.getItem("token")}`;
  } else {
    let t;
    try { t = await msal.acquireTokenSilent({ scopes: [config.scope], account: cuenta }); }
    catch { return msal.acquireTokenRedirect({ scopes: [config.scope] }); }
    h.Authorization = `Bearer ${t.accessToken}`;
  }
  return h;
}

async function api(ruta, opciones = {}) {
  const r = await fetch(`/api${ruta}`, { ...opciones, headers: await cabeceras(),
    body: opciones.body ? JSON.stringify(opciones.body) : undefined });
  if (r.status === 204) return null;
  if (r.status === 401 && config.modo === "local") {  // sesión vencida: volver a ingresar
    localStorage.removeItem("token"); localStorage.removeItem("usuario"); location.reload();
  }
  const datos = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = datos.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join("; ") : `Error ${r.status}`);
  }
  return datos;
}

function aviso(texto) {
  const el = $("#aviso"); el.textContent = texto; el.hidden = false;
  clearTimeout(aviso.t); aviso.t = setTimeout(() => (el.hidden = true), 3800);
}

const datosForm = (f) => Object.fromEntries(new FormData(f).entries());

// ------------------------------------------------------------------- navegación
function mostrar(vista) {
  $$(".vista").forEach((v) => v.classList.toggle("activa", v.id === `vista-${vista}`));
  $$(".pestanas button").forEach((b) => b.classList.toggle("activa", b.dataset.vista === vista));
  ({ inicio: cargarInicio, registrar: cargarMovimientos, deudas: cargarDeudas, ahorro: cargarAhorro })[vista]();
  scrollTo(0, 0);
}

// ----------------------------------------------------------------------- inicio
async function cargarInicio() {
  const [y, m] = periodo.split("-").map(Number);
  $("#mes-actual").textContent = new Date(y, m - 1, 1).toLocaleDateString("es-CO", { month: "long", year: "numeric" });
  const [res, al, diag] = await Promise.all([api(`/resumen?periodo=${periodo}`), api("/alertas"), api("/endeudamiento")]);
  $("#kpi-ingresos").textContent = cop(res.ingresos);
  $("#kpi-gastos").textContent = cop(res.gastos);
  $("#kpi-balance").textContent = cop(res.balance);
  $("#kpi-balance").className = res.balance < 0 ? "" : "ingreso";
  pintarSemaforo($("#semaforo"), diag);
  $("#lista-alertas").innerHTML = al.alertas.length
    ? al.alertas.map((a) => `<li><span class="chip ${a.nivel}">${ICONO[a.nivel]} ${ETIQUETA[a.nivel]}</span>${esc(a.mensaje)}
        ${a.accion ? `<div class="accion">${esc(a.accion)}</div>` : ""}</li>`).join("")
    : `<li class="vacio">Sin alertas. ¡Vas bien!</li>`;
  pintarBarras(res.por_categoria);
}

function pintarSemaforo(el, d) {
  el.className = `tarjeta semaforo nivel-${d.nivel}`;
  const razon = d.razon_cuota_ingreso == null ? "sin ingreso registrado" : `cuotas = ${pct(d.razon_cuota_ingreso)} del ingreso`;
  el.innerHTML = `<div class="icono" aria-hidden="true">${ICONO[d.nivel]}</div>
    <div><strong>Endeudamiento: ${ETIQUETA[d.nivel]}</strong><small>${esc(d.mensaje)} · ${razon}</small></div>`;
}

function pintarBarras(lineas) {
  const cont = $("#grafico-categorias");
  if (!lineas.length) { cont.innerHTML = `<p class="vacio">Aún no hay gastos este mes.</p>`; return; }
  const max = Math.max(...lineas.map((l) => Math.max(l.gastado, l.presupuesto || 0))) || 1;
  cont.innerHTML = lineas.map((l) => {
    const ancho = (l.gastado / max) * 58; // deja espacio a la etiqueta de valor
    const posTope = l.presupuesto ? (l.presupuesto / max) * 58 : 0;
    const excedido = l.presupuesto && l.gastado > l.presupuesto;
    const texto = l.presupuesto ? `${cop(l.gastado)} de ${cop(l.presupuesto)}` : cop(l.gastado);
    const tip = `${l.categoria}: ${cop(l.gastado)}` + (l.presupuesto ? ` · presupuesto ${cop(l.presupuesto)} (${pct(l.porcentaje_presupuesto)})` : " · sin presupuesto");
    return `<div class="barra-fila"><span class="etq" title="${esc(l.categoria)}">${esc(l.categoria)}</span>
      <div class="pista" data-tip="${esc(tip)}">
        <div class="relleno" style="width:${ancho}%"></div>
        ${l.presupuesto ? `<div class="tope" style="left:${posTope}%"></div>` : ""}
        <span class="valor ${excedido ? "excedido" : ""}" style="left:calc(${Math.max(ancho, posTope)}% + 2px)">${excedido ? "✕ " : ""}${texto}</span>
      </div></div>`;
  }).join("");
}

// Tooltip compartido para barras
document.addEventListener("pointermove", (ev) => {
  const t = ev.target.closest?.("[data-tip]"); const tip = $("#tooltip");
  if (!t) { tip.hidden = true; return; }
  tip.textContent = t.dataset.tip; tip.hidden = false;
  tip.style.left = Math.min(ev.clientX + 12, innerWidth - 250) + "px"; tip.style.top = ev.clientY + 14 + "px";
});

// ------------------------------------------------------------------- registrar
let previa = null;
async function cargarMovimientos() {
  const movs = await api("/movimientos?limite=30");
  $("#lista-movimientos").innerHTML = movs.length ? movs.map((m) => `<li>
      <div>${esc(m.categoria)}<span class="sub">${esc(m.descripcion)} · ${m.fecha.split("-").reverse().join("/")}</span></div>
      <div><strong class="${m.tipo === "ingreso" ? "ingreso" : ""}">${m.tipo === "ingreso" ? "+" : "-"}${cop(m.monto)}</strong>
      <button class="borrar" data-borrar-mov="${m.id}" aria-label="Eliminar">×</button></div></li>`).join("")
    : `<li class="vacio">Sin movimientos todavía.</li>`;
}

async function llenarCategorias() {
  const cats = await api("/categorias");
  const opciones = (lista) => lista.map((c) => `<option>${esc(c)}</option>`).join("");
  const poner = () => { $("#sel-categoria").innerHTML = opciones(cats[$("#sel-tipo").value]); };
  $("#sel-tipo").onchange = poner; poner();
  $("#sel-presupuesto").innerHTML = opciones(cats.gasto);
}

// ---------------------------------------------------------------------- deudas
async function cargarDeudas() {
  const [diag, deudas] = await Promise.all([api("/endeudamiento"), api("/deudas")]);
  const fondo = diag.meses_fondo_emergencia == null ? "—" : `${diag.meses_fondo_emergencia} meses`;
  $("#diag-deudas").innerHTML = `<h2>Diagnóstico</h2><div class="semaforo nivel-${diag.nivel}">
      <div class="icono" aria-hidden="true">${ICONO[diag.nivel]}</div><div><strong>${ETIQUETA[diag.nivel]}</strong><small>${esc(diag.mensaje)}</small></div></div>
    <ul class="lista" style="margin-top:.6rem">
      <li>Deuda total<strong>${cop(diag.deuda_total)}</strong></li>
      <li>Cuotas al mes<strong>${cop(diag.cuotas_mensuales)}</strong></li>
      <li>Cuotas / ingreso (sano &lt; 30 %)<strong>${diag.razon_cuota_ingreso == null ? "—" : pct(diag.razon_cuota_ingreso)}</strong></li>
      <li>Deuda de consumo<strong>${pct(diag.porcentaje_consumo)}</strong></li>
      <li>Fondo de emergencia<strong>${fondo}</strong></li></ul>`;
  $("#lista-deudas").innerHTML = deudas.length ? deudas.map((d) => `<li>
      <div>${esc(d.nombre)}<span class="sub">${esc(d.tipo)} · ${(d.tasa_ea * 100).toFixed(1)} % E.A. · cuota ${cop(d.cuota_mensual)}</span></div>
      <div><strong>${cop(d.saldo)}</strong><button class="borrar" data-borrar-deuda="${d.id}" aria-label="Eliminar">×</button></div></li>`).join("")
    : `<li class="vacio">No tienes deudas registradas.</li>`;
}

// ---------------------------------------------------------------------- ahorro
async function cargarAhorro() {
  const [perfil, plan, metas] = await Promise.all([api("/perfil"), api("/plan-ahorro"), api("/metas")]);
  const f = $("#form-perfil");
  f.ingreso_mensual.value = perfil.ingreso_mensual || ""; f.ahorro_liquido.value = perfil.ahorro_liquido || "";
  f.perfil_riesgo.value = perfil.perfil_riesgo;
  const port = plan.portafolio.length ? `<h2>Portafolio ilustrativo (${esc(plan.perfil)})</h2>
      <p class="nota">% del ahorro mensual disponible para invertir</p>
      <div class="barras apiladas">${plan.portafolio.map((p) => `<div class="barra-fila"><span class="etq" title="${esc(p.clase)}">${esc(p.clase)}</span>
        <div class="pista" data-tip="${esc(`${p.clase}: ${p.porcentaje} % · ${cop(p.monto_mensual)}/mes · riesgo ${p.riesgo}, liquidez ${p.liquidez}. ${p.descripcion}`)}">
        <div class="relleno" style="width:${p.porcentaje * 0.78}%"></div>
        <span class="valor" style="left:${p.porcentaje * 0.78}%">${p.porcentaje} % · ${cop(p.monto_mensual)}</span></div></div>`).join("")}</div>` : "";
  $("#plan").innerHTML = `<h2>Plan de ahorro</h2><p>${esc(plan.mensaje)}</p>
    <ul class="lista"><li>Capacidad de ahorro/mes<strong>${cop(plan.capacidad_ahorro_mensual)}</strong></li>
      <li>Fondo de emergencia<strong>${cop(plan.fondo_emergencia_actual)} / ${cop(plan.fondo_emergencia_objetivo)}</strong></li>
      <li>Regla 50/30/20<strong>${cop(plan.regla_50_30_20.necesidades_50)} · ${cop(plan.regla_50_30_20.deseos_30)} · ${cop(plan.regla_50_30_20.ahorro_y_deuda_20)}</strong></li></ul>
    <ol class="pasos">${plan.pasos.map((p) => `<li><strong>${esc(p.titulo)}</strong>${p.monto_mensual ? ` — ${cop(p.monto_mensual)}/mes` : ""}<br><span class="nota">${esc(p.detalle)}</span></li>`).join("")}</ol>
    ${port}<p class="legal">${esc(plan.aviso)}</p>`;
  $("#lista-metas").innerHTML = metas.length ? metas.map((m) => `<li class="meta-item"><div class="cab">
      <div>${esc(m.nombre)}<span class="sub">${cop(m.ahorrado)} de ${cop(m.objetivo)}${m.ahorro_mensual_necesario ? ` · ahorra ${cop(m.ahorro_mensual_necesario)}/mes` : ""}</span></div>
      <div><button class="secundario" data-abonar="${m.id}">Abonar</button><button class="borrar" data-borrar-meta="${m.id}" aria-label="Eliminar">×</button></div></div>
      <div class="progreso" role="progressbar" aria-valuenow="${Math.round(m.porcentaje * 100)}" aria-valuemin="0" aria-valuemax="100"><div style="width:${m.porcentaje * 100}%"></div></div></li>`).join("")
    : `<li class="vacio">Crea tu primera meta.</li>`;
}

// ------------------------------------------------------------------- eventos
function conectar() {
  $$(".pestanas button").forEach((b) => (b.onclick = () => mostrar(b.dataset.vista)));
  $$("[data-mes]").forEach((b) => (b.onclick = () => {
    const [y, m] = periodo.split("-").map(Number); const d = new Date(y, m - 1 + Number(b.dataset.mes), 1);
    periodo = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`; cargarInicio();
  }));

  $("#form-texto").onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      previa = { texto: $("#txt-frase").value };
      const i = await api("/movimientos/interpretar", { method: "POST", body: previa });
      const box = $("#vista-previa"); box.hidden = false;
      box.innerHTML = `<strong>${i.tipo === "ingreso" ? "Ingreso" : "Gasto"} de ${cop(i.monto)}</strong> · ${esc(i.categoria)} · ${i.fecha.split("-").reverse().join("/")}
        ${i.advertencias.map((a) => `<div class="nota">⚠ ${esc(a)}</div>`).join("")}
        <div class="botones"><button class="primario" id="btn-confirmar">Confirmar</button><button class="secundario" id="btn-cancelar">Cancelar</button></div>`;
      $("#btn-confirmar").onclick = async () => {
        const r = await api("/movimientos", { method: "POST", body: previa });
        box.hidden = true; $("#txt-frase").value = ""; aviso(r.mensaje); cargarMovimientos();
      };
      $("#btn-cancelar").onclick = () => (box.hidden = true);
    } catch (e) { aviso(e.message); }
  };

  $("#form-movimiento").onsubmit = async (ev) => {
    ev.preventDefault(); const d = datosForm(ev.target);
    try {
      const r = await api("/movimientos", { method: "POST", body: { tipo: d.tipo, monto: num(d.monto), categoria: d.categoria,
        fecha: d.fecha || null, descripcion: d.descripcion || d.categoria } });
      ev.target.reset(); llenarCategorias(); aviso(r.mensaje); cargarMovimientos();
    } catch (e) { aviso(e.message); }
  };

  $("#form-presupuesto").onsubmit = async (ev) => {
    ev.preventDefault(); const d = datosForm(ev.target);
    try { await api("/presupuestos", { method: "PUT", body: { categoria: d.categoria, monto_mensual: num(d.monto_mensual) } });
      ev.target.reset(); aviso("Presupuesto guardado"); cargarInicio(); } catch (e) { aviso(e.message); }
  };

  $("#form-deuda").onsubmit = async (ev) => {
    ev.preventDefault(); const d = datosForm(ev.target);
    try { await api("/deudas", { method: "POST", body: { nombre: d.nombre, tipo: d.tipo, saldo: num(d.saldo),
        cuota_mensual: num(d.cuota_mensual), tasa_ea: num(d.tasa_ea) || 0 } });
      ev.target.reset(); aviso("Deuda agregada"); cargarDeudas(); } catch (e) { aviso(e.message); }
  };

  $("#form-estrategia").onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      const r = await api(`/estrategia-deudas?pago_extra_mensual=${num(datosForm(ev.target).extra) || 0}`);
      const caja = (k, titulo) => { const x = r[k]; return `<div class="${r.recomendada === k ? "rec" : ""}"><strong>${titulo}</strong>${r.recomendada === k ? " ✓" : ""}<br>
        ${x.pagable ? `${x.meses} meses<br>Intereses: ${cop(x.intereses_totales)}` : "No alcanza a pagarse"}<br><span class="nota">Orden: ${esc(x.orden_pago.join(" → ") || "—")}</span></div>`; };
      $("#res-estrategia").innerHTML = `<div class="comparacion">${caja("avalancha", "Avalancha (mayor tasa primero)")}${caja("bola_de_nieve", "Bola de nieve (menor saldo primero)")}</div><p>${esc(r.mensaje)}</p>`;
    } catch (e) { aviso(e.message); }
  };

  $("#form-perfil").onsubmit = async (ev) => {
    ev.preventDefault(); const d = datosForm(ev.target);
    try { await api("/perfil", { method: "PUT", body: { ingreso_mensual: num(d.ingreso_mensual), ahorro_liquido: num(d.ahorro_liquido),
        perfil_riesgo: d.perfil_riesgo } }); aviso("Perfil guardado"); cargarAhorro(); } catch (e) { aviso(e.message); }
  };

  $("#form-meta").onsubmit = async (ev) => {
    ev.preventDefault(); const d = datosForm(ev.target);
    try { await api("/metas", { method: "POST", body: { nombre: d.nombre, objetivo: num(d.objetivo), fecha_limite: d.fecha_limite || null } });
      ev.target.reset(); cargarAhorro(); } catch (e) { aviso(e.message); }
  };

  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    try {
      if (b.dataset.borrarMov && confirm("¿Eliminar este movimiento?")) { await api(`/movimientos/${b.dataset.borrarMov}`, { method: "DELETE" }); cargarMovimientos(); }
      if (b.dataset.borrarDeuda && confirm("¿Eliminar esta deuda?")) { await api(`/deudas/${b.dataset.borrarDeuda}`, { method: "DELETE" }); cargarDeudas(); }
      if (b.dataset.borrarMeta && confirm("¿Eliminar esta meta?")) { await api(`/metas/${b.dataset.borrarMeta}`, { method: "DELETE" }); cargarAhorro(); }
      if (b.dataset.abonar) {
        const v = num(prompt("¿Cuánto abonas a la meta? (negativo para retirar)"));
        if (v) { await api(`/metas/${b.dataset.abonar}/abonos`, { method: "POST", body: { monto: v } }); cargarAhorro(); }
      }
    } catch (e) { aviso(e.message); }
  });
}

// ---------------------------------------------------------------------- arranque
(async () => {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  try {
    if (!(await iniciarAuth())) return;
    $("#app").hidden = false; $("#pestanas").hidden = false;
    conectar(); await llenarCategorias(); await cargarInicio();
  } catch (e) { aviso(e.message); }
})();
