"use strict";

const $ = (s) => document.querySelector(s);
const formulario = $("#busqueda");
const detalle = $("#vista-detalle");
const EJEMPLOS = [
  "Extremo zurdo sub 23 de la liga argentina",
  "Delantero goleador hasta 3 millones",
  "Parecido a Leandro Paredes",
  "Arquero con vallas invictas de la liga peruana",
  "Delantero de la segunda argentina con más de 10 goles",
];
let elegidos = []; // hasta dos jugadores para comparar
let pedidoActual = 0;

/** Crea un elemento. Los textos entran como texto, nunca como HTML. */
function h(etiqueta, atributos = {}, ...hijos) {
  const e = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(atributos)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined && v !== false) e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...hijos.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return e;
}

async function pedir(ruta, parametros = {}) {
  const r = await fetch(`/api/${ruta}?${new URLSearchParams(parametros)}`);
  const datos = await r.json();
  if (!r.ok) throw new Error(datos.error);
  return datos;
}

const numero = (n) => n.toLocaleString("es-AR", { maximumFractionDigits: 2 });
const euros = (n) => (n >= 1e6 ? `€ ${numero(n / 1e6)} M` : `€ ${numero(n / 1e3)} mil`);
const conValor = (m) => (m.valor === null ? "sin dato" : m.unidad === "€" ? euros(m.valor) : m.unidad === "%" ? `${numero(Math.round(m.valor))} %` : `${numero(m.valor)} ${m.unidad}`);
const pierna = { izquierda: "Zurdo", derecha: "Diestro", ambas: "Las dos piernas" };
const enlace = (j) => h("a", { href: `#/jugador/${j.id}` }, j.nombre);

function pista(m, clase = "") {
  const ayuda = m.percentil === null ? "" : `Mejor que el ${m.percentil} % de su puesto: ${conValor(m)}`;
  return h("div", { class: `pista ${clase}`, title: ayuda },
    h("div", { class: "relleno", style: `width:${m.percentil ?? 0}%` }));
}

// ---------- Búsqueda ----------

function parametros() {
  const p = { q: $("#q").value.trim() };
  for (const c of formulario.elements) if (c.name && c.value) p[c.name] = c.value;
  return p;
}

/** El valor de mercado se escribe en millones y la búsqueda lo espera en euros. */
function enEuros(p) {
  const q = { ...p };
  for (const k of ["min.valorMercado", "max.valorMercado"]) if (q[k]) q[k] = String(q[k] * 1e6);
  return q;
}

function pintarRangos() {
  let activos = 0;
  document.querySelectorAll(".rango").forEach((r) => {
    const activo = [...r.querySelectorAll("input")].some((i) => i.value);
    r.classList.toggle("activo", activo);
    activos += activo;
  });
  $("#activos").textContent = activos ? `(${activos} en uso)` : "";
}

// Si la búsqueda salió del formulario no hay que volver a llenarlo: borraría lo que se está escribiendo.
let desdeFormulario = false;

function irABuscar() {
  const destino = `#/?${new URLSearchParams(parametros())}`;
  if (location.hash === destino) mostrarBusqueda(new URLSearchParams(destino.slice(3)));
  else {
    desdeFormulario = true;
    location.hash = destino;
  }
}

async function mostrarBusqueda(p) {
  detalle.hidden = true;
  $("#vista-busqueda").hidden = false;
  document.title = "Buscador de scouting";
  if (!desdeFormulario) {
    $("#q").value = p.get("q") || "";
    for (const c of formulario.elements) if (c.name) c.value = p.get(c.name) || "";
  }
  desdeFormulario = false;
  pintarRangos();
  const turno = ++pedidoActual;
  let r;
  try {
    r = await pedir("buscar", enEuros(parametros()));
  } catch (e) {
    if (turno === pedidoActual) mostrarError($("#lectura"), e);
    return;
  }
  if (turno !== pedidoActual) return; // llegó tarde: ya hay otra búsqueda
  $("#lectura").replaceChildren(...lectura(r));
  $("#resultados").replaceChildren(...r.resultados.map(fila));
}

function mostrarError(donde, e) {
  donde.replaceChildren(h("p", { class: "aviso" }, e instanceof TypeError
    ? "No hay conexión con el buscador. Revisá que siga abierto en la terminal." : e.message));
}

function lectura(r) {
  const p = [];
  const cuantos = r.total === 1 ? "1 resultado" : `${numero(r.total)} resultados`;
  const recorte = r.total > r.resultados.length ? `, se muestran los ${r.resultados.length} mejores` : "";
  p.push(h("p", {}, h("strong", {}, cuantos), recorte, r.interpretacion.length ? `. Entendí: ${r.interpretacion.join(" · ")}` : ""));
  if (r.noEntendido.length) p.push(h("p", { class: "aviso" }, `No entendí: ${r.noEntendido.join(", ")}. No lo tuve en cuenta.`));
  if (r.sinDato) p.push(h("p", { class: "aviso" }, `Quedaron afuera ${numero(r.sinDato)} por no tener un dato pedido (como edad, altura, pierna, valor o tiros).`));
  for (const s of r.sinMetrica) p.push(h("p", { class: "aviso" }, `Sin datos de ${s.metrica} en: ${s.ambitos.join(", ")}. Esos jugadores no aparecen.`));
  for (const c of r.parciales) p.push(h("p", { class: "aviso" }, `${c.nombre}: la fuente solo trae el detalle de ${c.con} de ${c.total} partidos.`));
  if (!r.total && r.pocosMinutos) p.push(h("p", { class: "tenue" }, `Hay ${numero(r.pocosMinutos)} que cumplen, pero con muy pocos minutos para evaluarlos.`));
  else if (!r.total && !r.sinDato) p.push(h("p", { class: "tenue" }, "Probá sacando algún filtro."));
  return p;
}

function datosCortos(j) {
  return [j.puestoNombre, pierna[j.pierna], j.edad && `${j.edad} años`, j.nacionalidad, j.valorMercado && euros(j.valorMercado)].filter(Boolean).join(" · ");
}

function fila(j) {
  return h("li", { class: "fila" },
    h("span", { class: "puntaje", title: "Encaje de 0 a 100" }, j.puntaje),
    h("div", {}, h("h3", {}, enlace(j)), h("p", {}, j.equipos.join(", ")), h("p", {}, datosCortos(j)),
      h("p", {}, `${j.ambitoNombre} · ${numero(j.minutos)} min`)),
    h("div", { class: "motivos" }, j.motivos.map((m) => h("div", { class: "barra" },
      h("span", {}, m.nombre), pista(m), h("span", { class: "numero" }, m.percentil)))),
    botonComparar(j));
}

// ---------- Comparar ----------

function botonComparar(j) {
  const b = h("button", { type: "button", "data-comparar": j.id, onclick: () => alternar(j) });
  pintarBoton(b);
  return b;
}

function pintarBoton(b) {
  const puesto = elegidos.some((x) => x.id === b.dataset.comparar);
  b.textContent = puesto ? "Quitar" : "Comparar";
  b.setAttribute("aria-pressed", puesto);
}

function alternar(j) {
  elegidos = elegidos.some((x) => x.id === j.id) ? elegidos.filter((x) => x.id !== j.id) : [...elegidos, j].slice(-2);
  pintarBandeja();
}

function pintarBandeja() {
  document.querySelectorAll("[data-comparar]").forEach(pintarBoton);
  const b = $("#bandeja");
  b.hidden = !elegidos.length || location.hash.startsWith("#/comparar");
  b.replaceChildren(
    h("span", {}, elegidos.map((j) => `${j.nombre} (${j.ambitoNombre})`).join("  y  ")),
    elegidos.length < 2 ? h("span", { class: "tenue" }, "Elegí otro para comparar")
      : h("button", { class: "principal", onclick: () => { location.hash = `#/comparar/${elegidos[0].id}/${elegidos[1].id}`; } }, "Comparar los dos"),
    h("button", { class: "enlace", onclick: () => { elegidos = []; pintarBandeja(); } }, "Vaciar"));
}

// ---------- Ficha ----------

const volver = () => h("button", { class: "enlace", onclick: () => history.back() }, "Volver");
const dato = (nombre, valor) => h("div", {}, h("dt", {}, nombre), h("dd", {}, valor ?? "Sin dato"));

function barras(metricas) {
  return h("div", { class: "metricas" }, metricas.map((m) => h("div", { class: "barra" },
    h("span", {}, m.nombre), pista(m), h("span", { class: "numero" }, m.percentil ?? "–"),
    h("span", { class: "valor" }, conValor(m)))));
}

function vistaFicha(f) {
  document.title = `${f.nombre} · Buscador de scouting`;
  return [volver(),
    h("div", { class: "encabezado" },
      h("div", {}, h("h1", {}, f.nombre), h("p", {}, f.equipos.join(", ")),
        h("p", { class: "tenue" }, `${f.puestoNombre} · ${f.competiciones.join(", ")}`)),
      h("div", { class: "acciones" },
        f.evaluada && h("button", { class: "principal", onclick: () => { location.hash = `#/?${new URLSearchParams({ q: `parecido a ${f.nombre}` })}`; } }, "Buscar parecidos"),
        botonComparar(f))),
    h("dl", {}, dato("Nivel en su puesto", f.general === null ? null : `${f.general} de 100`), dato("Partidos", `${f.partidos} (${f.titular} de titular)`),
      dato("Minutos", numero(f.minutos)), dato("Goles", f.goles), dato("Asistencias", f.asistencias),
      dato("Edad en ese torneo", f.edad), dato("Altura", f.estatura && `${numero(f.estatura)} m`),
      dato("Pierna", pierna[f.pierna]), dato("Nacionalidad", f.nacionalidad),
      dato("Valor de mercado", f.valorMercado && euros(f.valorMercado)),
      dato("Fin de contrato", f.finContrato && f.finContrato.split("-").reverse().join("/"))),
    !f.completa && h("p", { class: "tenue" }, "En este torneo la fuente mide goles, asistencias, minutos, tarjetas y, en casi todos, tiros, faltas y atajadas. No mide pases, duelos ni recuperaciones."),
    !f.evaluada && h("p", { class: "aviso" }, `Jugó menos de ${f.minimoMinutos} minutos: es muy poco para compararlo con otros.`),
    h("h2", {}, "Lo que más importa en su puesto"),
    f.evaluada && h("p", { class: "tenue" }, `La barra muestra a qué porcentaje de su puesto supera, dentro de ${f.ambitoNombre}. En tarjetas, pérdidas y goles en contra, una barra más larga significa menos.`),
    barras(f.claves), f.otras.length > 0 && [h("h2", {}, "Otros números"), barras(f.otras)],
    f.parecidos.length > 0 && [h("h2", {}, "Jugadores parecidos"),
      h("ul", { class: "parecidos" }, f.parecidos.map((j) => h("li", {}, h("strong", {}, j.puntaje),
        h("span", {}, enlace(j), h("span", { class: "tenue" }, ` ${j.equipos[0]} · ${j.ambitoNombre}`)),
        h("button", { class: "enlace", onclick: () => { location.hash = `#/comparar/${f.id}/${j.id}`; } }, "Comparar"))))],
    f.otrasCampanas.length > 0 && [h("h2", {}, "Otros torneos de este jugador"),
      f.otrasCampanas.map((j) => h("p", {}, h("a", { href: `#/jugador/${j.id}` }, `${j.ambitoNombre}: ${j.equipos.join(", ")}`)))],
  ];
}

function vistaComparar(c) {
  document.title = `${c.a.nombre} y ${c.b.nombre} · Buscador de scouting`;
  const quien = (j, serie) => h("div", {}, h("span", { class: `muestra ${serie}` }), enlace(j),
    h("div", { class: "tenue" }, `${j.puestoNombre} · ${j.equipos[0]} · ${j.ambitoNombre}`));
  return [volver(), h("div", { class: "encabezado" }, h("h1", {}, `${c.a.nombre} y ${c.b.nombre}`)),
    h("div", { class: "leyenda" }, quien(c.a, "serie-1"), quien(c.b, "serie-2")),
    c.parecido !== null && h("p", {}, `Parecido en sus números: ${c.parecido} de 100.`),
    !c.mismoPuesto && h("p", { class: "aviso" }, "Juegan en puestos distintos: cada barra los mide contra los de su propio puesto."),
    c.a.ambito !== c.b.ambito && h("p", { class: "aviso" }, "Son de torneos distintos: cada barra los mide contra los de su propio torneo."),
    c.metricas.map(({ a, b }) => h("div", { class: "par" }, h("h3", {}, a.nombre),
      [[a, "serie-1"], [b, "serie-2"]].map(([m, serie]) => h("div", { class: "barra" }, pista(m, serie),
        h("span", { class: "numero" }, m.percentil ?? "–"), h("span", { class: "valor tenue numero" }, conValor(m)))))),
  ];
}

async function mostrarDetalle(ruta, consulta, vista) {
  const turno = ++pedidoActual;
  $("#vista-busqueda").hidden = true;
  detalle.hidden = false;
  try {
    const datos = await pedir(ruta, consulta);
    if (turno !== pedidoActual) return;
    detalle.replaceChildren(...vista(datos).flat(2).filter(Boolean));
    scrollTo(0, 0);
  } catch (e) {
    if (turno === pedidoActual) mostrarError(detalle, e);
  }
}

// ---------- Navegación y arranque ----------

function navegar() {
  const [camino, consulta = ""] = location.hash.slice(2).split("?");
  const [vista, a, b] = camino.split("/");
  if (vista === "jugador") mostrarDetalle("ficha", { id: a }, vistaFicha);
  else if (vista === "comparar") mostrarDetalle("comparar", { a, b }, vistaComparar);
  else mostrarBusqueda(new URLSearchParams(consulta));
  pintarBandeja();
}

function campoRango(d) {
  const millones = d.clave === "valorMercado";
  const unidad = millones ? "millones de €" : d.unidad;
  const casilla = (borde, palabra) => h("input", { name: `${borde}.${d.clave}`, type: "number", step: "any", min: 0,
    "aria-label": `${d.nombre}, ${palabra}`,
    placeholder: d[borde] === null ? palabra : `${palabra} ${numero(d[borde] / (millones ? 1e6 : 1))}` });
  return h("fieldset", { class: "rango" }, h("legend", {}, d.nombre, unidad && h("span", { class: "tenue" }, ` (${unidad})`)),
    casilla("min", "mín."), casilla("max", "máx."));
}

async function cargarOpciones() {
  const o = await pedir("opciones");
  const llenar = (nombre, pares) => {
    const s = formulario.elements[nombre];
    s.replaceChildren(s.options[0], ...pares.map(([v, t]) => h("option", { value: v }, t)));
  };
  llenar("puestos", Object.entries(o.puestos));
  llenar("ambitos", Object.entries(o.ambitos));
  llenar("metricas", Object.entries(o.metricas));
  llenar("nacionalidades", o.nacionalidades.map((n) => [n, n]));
  $("#rangos-perfil").replaceChildren(...o.rangos.perfil.map(campoRango));
  $("#rangos-copa").replaceChildren(...o.rangos.soloCopa.map(campoRango));
  $("#rangos-rendimiento").replaceChildren(...o.rangos.rendimiento.map(campoRango));
}

let cargando = false;
async function vigilarEstado() {
  let espera = 60000;
  try {
    const e = await pedir("estado");
    if (e.activa) {
      espera = 1000;
      const primera = e.campanas ? "" : " La primera vez tarda unos minutos.";
      $("#estado").replaceChildren(`${e.texto || "Preparando"}${e.total ? ` ${e.hechos} de ${e.total}` : ""}.${primera}`,
        e.total ? h("progress", { max: e.total, value: e.hechos }) : "");
    } else {
      const revision = e.actualizado && new Date(e.actualizado).toLocaleDateString("es-AR");
      const ultimo = e.ultimoPartido && e.ultimoPartido.split("-").reverse().join("/");
      $("#estado").textContent = e.errores.length
        ? "Faltó actualizar una parte de los datos. Se reintenta solo en una hora."
        : ultimo ? `Partidos hasta el ${ultimo}. Última revisión: ${revision}` : "";
      if (cargando) { await cargarOpciones(); navegar(); }
    }
    cargando = e.activa;
  } catch {
    $("#estado").textContent = "Sin conexión con el buscador.";
    espera = 5000;
  }
  setTimeout(vigilarEstado, espera);
}

formulario.addEventListener("submit", (e) => { e.preventDefault(); irABuscar(); });
formulario.addEventListener("change", (e) => { if (e.target.name) irABuscar(); });
$("#limpiar").addEventListener("click", () => { location.hash = "#/"; });
$("#ejemplos").append(...EJEMPLOS.map((t) => h("button", { type: "button", class: "enlace",
  onclick: () => { location.hash = `#/?${new URLSearchParams({ q: t })}`; } }, t)));
window.addEventListener("hashchange", navegar);
cargarOpciones().catch(() => {}).then(navegar);
vigilarEstado();
