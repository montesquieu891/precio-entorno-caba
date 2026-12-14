import { contextoAlerta, textoBusquedaAlerta } from './alertas.js';
import { api, avisar, bloqueError } from './api.js';
import { PREFERENCIAS, cantidadElegida, capasQueImportan, explorador } from './datos.js';
import { consulta, estado, guardar, urlVista } from './estado.js';
import { cargarParecidos, renderFicha } from './ficha.js';
import { casillaCapa, plegarPanel, renderResumenNecesidades } from './filtros.js';
import { $, celular, lugaresIniciales, numero } from './formato.js';
import { capasIniciales, pistaMapa, renderChips, renderLeyenda } from './leyenda.js';
import { actualizarComparador, renderLista } from './lista.js';
import { actualizarCapas, encuadrar, mapa, pintarAvisos, pintarCoropletas, popup, popupAviso } from './mapa.js';
import { cargarZona } from './zona.js';

function renderPanel() {
  const foco = $('#contenido').contains(document.activeElement) ? document.activeElement.id : '';
  if (estado.seleccionado) renderFicha();
  else renderLista();
  if (estado.seleccionado) actualizarComparador();
  if (foco) document.getElementById(foco)?.focus({ preventScroll: true });
  pintarAvisos();
  const salida = $('#estado-resultados');
  if (salida) {
    const con = estado.barrios.filter((b) => b.coincidencias > 0);
    const barrio = estado.barrios.find((b) => b.barrio === estado.seleccionado);
    const mensaje = barrio ? `${barrio.barrio}: ${barrio.coincidencias} avisos que encajan.`
      : `${con.length} barrios con ${con.reduce((s, b) => s + b.coincidencias, 0)} avisos que encajan.`;
    const resumen = `${mensaje} ${contextoAlerta()}. ${textoBusquedaAlerta()}.`;
    if (salida.textContent !== resumen) salida.textContent = resumen;
  }
}

/* Mapa */

async function cargarEstado() {
  estado.info = await api(`/api/estado?${new URLSearchParams({ modo: estado.modo, operacion: estado.operacion })}`);
}

async function cargarBarrios() {
  const datos = await api(`/api/barrios?${consulta()}`);
  estado.barrios = datos.barrios;
  estado.indiceUnidad = datos.indice_unidad || null;
  estado.barriosCargados = true;
  pintarCoropletas();
}

// Filtros de la búsqueda y, con necesidades elegidas, las capas de cercanía que suman columnas a los avisos.
function pedidoAvisos() {
  const pedido = consulta();
  if (estado.necesidades.size) {
    const { cercania } = explorador();
    cercania.forEach((c) => pedido.append('capas', c));
    if (cercania.includes('escuelas')) pedido.set('nivel', estado.nivel);
  }
  return pedido;
}

async function cargarAvisos() {
  if (!estado.seleccionado) return;
  estado.errorAvisos = null;
  const barrio = estado.seleccionado;
  const pedido = pedidoAvisos();
  estado.cargandoAvisos = barrio;
  pistaMapa();
  renderLeyenda();
  try {
    const datos = await api(`/api/barrios/${encodeURIComponent(barrio)}/avisos?${pedido}`);
    if (barrio === estado.seleccionado) {
      estado.avisos = datos.avisos;
      estado.cercaniaInfo = datos.cercania || null;
    }
  } finally {
    if (estado.cargandoAvisos === barrio) estado.cargandoAvisos = null;
    pistaMapa();
    renderLeyenda();
  }
}

// Las alertas son por barrio: desde la lista, el botón pide elegir uno y lleva a su pestaña de alerta.
function elegirBarrioAlerta() {
  estado.eligiendoAlerta = true;
  renderLista();
  const aviso = $('#contenido .eligiendo-alerta');
  const quieto = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  aviso?.scrollIntoView({ block: 'start', behavior: quieto ? 'auto' : 'smooth' });
  ($('#contenido .barrios .fila') || $('#contenido .lista-compacta [data-barrio]'))?.focus({ preventScroll: true });
}

let ultimaLista = null;

function vistaActual() {
  return { barrio: estado.seleccionado, pestana: estado.pestana, scroll: $('#contenido').scrollTop,
    expandido: $('#panel').classList.contains('expandido'), foco: document.activeElement?.dataset?.barrio || '' };
}

function recordarVista(nueva = false, ajustes = {}) {
  if (!window.history) return;
  window.history[nueva ? 'pushState' : 'replaceState'](
    { ...window.history.state, lugaVista: { ...vistaActual(), ...ajustes } }, '', urlVista());
}

function restaurarPosicion(vista) {
  if (!vista) return;
  if (celular()) plegarPanel(vista.expandido);
  $('#contenido').scrollTop = vista.scroll || 0;
  if (vista.foco) [...document.querySelectorAll('[data-barrio]')]
    .find((b) => b.dataset.barrio === vista.foco)?.focus({ preventScroll: true });
}

async function seleccionar(nombre, { historial = true } = {}) {
  const cambia = nombre !== estado.seleccionado;
  if (cambia && !estado.seleccionado) ultimaLista = vistaActual();
  if (cambia && historial) recordarVista();
  if (estado.seleccionado && mapa?.getSource('barrios')) {
    mapa.setFeatureState({ source: 'barrios', id: estado.seleccionado }, { sel: false });
  }
  estado.seleccionado = nombre;
  if (cambia) estado.alertaExtra = new Set();
  estado.pestana = nombre && estado.eligiendoAlerta ? 'alerta' : 'entorno';
  if (cambia && historial) recordarVista(true, { scroll: 0, foco: '' });
  estado.eligiendoAlerta = false;
  estado.verTodos = false;
  estado.avisos = [];
  // Antes de dibujar la ficha: así la pestaña Avisos y la leyenda dicen «Cargando» y no «ningún aviso».
  estado.cargandoAvisos = nombre || null;
  estado.delitosDatos = null;
  estado.delitos.inmueble = '';
  estado.pedidoDelitos += 1;
  estado.lugares = { ...lugaresIniciales(estado.lugares.tipo), pedido: estado.lugares.pedido + 1 };
  popup?.remove();
  popupAviso?.remove();
  if (nombre && mapa?.getSource('barrios')) mapa.setFeatureState({ source: 'barrios', id: nombre }, { sel: true });
  estado.capas = nombre ? capasIniciales() : new Set();
  pintarCoropletas();
  renderChips();
  encuadrar(nombre);
  renderPanel();
  $('#contenido').scrollTop = 0;
  $('#titulo-vista')?.focus({ preventScroll: true });
  if (celular()) plegarPanel(estado.pestana === 'alerta');
  estado.parecidos = { barrio: null, datos: null, error: '' };
  cargarParecidos();
  try {
    await cargarAvisos();
    if (nombre === estado.seleccionado) renderPanel();
  } catch (error) {
    // Antes el mensaje se agregaba al final y el siguiente redibujo lo borraba: la tabla quedaba vacía, como si no hubiera avisos.
    if (nombre === estado.seleccionado) {
      estado.errorAvisos = { barrio: nombre, mensaje: `No se pudieron cargar los avisos de ${nombre}. ${error.message}` };
      renderPanel();
    }
  }
  await actualizarCapas();
  if (!nombre && estado.seleccionado === null) restaurarPosicion(ultimaLista);
}

// Pone el error arriba del panel y deja debajo lo que ya se estaba viendo (la lista o la ficha anteriores).
function mostrarErrorArriba(mensaje, accion) {
  const contenido = $('#contenido');
  contenido.querySelector(':scope > .aviso-error')?.remove();
  contenido.insertAdjacentHTML('afterbegin', bloqueError(mensaje, accion));
  contenido.scrollTop = 0;
}

let espera;
let turnoRecarga = 0;
function recargar() {
  clearTimeout(espera);
  espera = setTimeout(async () => {
    const turno = ++turnoRecarga;
    guardar();
    try {
      // Dos ramas a la vez: la zona necesita la lista de barrios; los avisos del barrio elegido, no.
      await Promise.all([cargarBarrios().then(cargarZona), cargarAvisos()]);
      if (turno !== turnoRecarga) return; // ya hay una recarga más nueva: que pinte esa
      cargarParecidos();
      if (!estado.avisos.some((a) => a.id === estado.delitos.inmueble)) estado.delitos.inmueble = '';
      if (estado.capas.has('delitos')) await actualizarCapas();
      renderPanel();
      renderLeyenda();
    } catch (error) {
      mostrarErrorArriba(`No se pudo actualizar la búsqueda. ${error.message}`, 'barrios');
    }
  }, 280);
}

/* Barra de filtros */

// Marca la opción elegida de un grupo de botones de radio y deja solo esa en el orden de tabulación.
function marcarOpcion(atributo, valor) {
  document.querySelectorAll(`[data-${atributo}]`).forEach((b) => {
    const activo = b.dataset[atributo] === valor;
    b.setAttribute('aria-checked', activo);
    b.tabIndex = activo ? 0 : -1;
  });
}

function sincronizarControles() {
  marcarOpcion('operacion', estado.operacion);
  marcarOpcion('modo', estado.modo);
  const alquiler = estado.operacion === 'alquiler';
  $('#moneda').hidden = !alquiler;
  $('#moneda-fija').hidden = alquiler;
  $('#moneda').value = estado.moneda;
  $('#etiqueta-presupuesto').textContent = alquiler ? 'Hasta por mes' : 'Hasta';
  $('#presupuesto').setAttribute('aria-label', `Presupuesto máximo${alquiler ? ' por mes' : ''} en ${estado.moneda}`);
  $('#presupuesto').value = numero.format(estado.presupuesto);
  $('#superficie').value = estado.superficie;
  const ambientes = $('#ambientes');
  const valor = String(estado.ambientes) + (estado.ambientesOMas ? '+' : '');
  if (![...ambientes.options].some((o) => o.value === valor)) {
    ambientes.add(new Option(estado.ambientes + ' ambientes' + (estado.ambientesOMas ? ' o más' : ''), valor));
  }
  ambientes.value = valor;
  $('#nivel').value = estado.nivel;
  $('#franja-demo').hidden = estado.modo !== 'demo';
  $('#preferencias').innerHTML = `<legend class="importa-titulo">Además, en la lista y el mapa</legend>${
    PREFERENCIAS.map(casillaCapa).join('')}`;
  $('#nivel-campo').hidden = !capasQueImportan().includes('escuelas');
  renderResumenNecesidades();
  const elegidas = cantidadElegida();
  $('#abrir-importa').textContent = elegidas ? `Lo que me importa: ${elegidas}` : 'Lo que me importa';
  $('#abrir-importa').classList.toggle('con-eleccion', elegidas > 0);
}

/* Casilla de una capa en «Lo que me importa». Marcada es lo que se ve: una capa que enciende una necesidad aparece
   marcada y dice por cuál; desmarcarla la apaga aunque la necesidad siga elegida. */
// El enlace lleva la búsqueda, no el lugar fijo ni la zona dibujada.
async function copiarEnlace() {
  const enlace = new URL(urlVista(), window.location.href).href;
  const copiado = await navigator.clipboard?.writeText(enlace).then(() => true, () => false) || copiarConTexto(enlace);
  avisar(copiado ? 'Copiamos el enlace: abre este barrio con la misma búsqueda y lo que te importa. No lleva tu lugar fijo ni tu zona.'
    : 'No se pudo copiar el enlace. Es el de la barra de direcciones: copialo de ahí.');
}

// Segundo intento, para navegadores o marcos que no dan acceso al portapapeles moderno.
function copiarConTexto(texto) {
  const campo = document.createElement('textarea');
  campo.value = texto;
  campo.setAttribute('readonly', '');
  campo.style.cssText = 'position:fixed;opacity:0;top:0;left:0';
  document.body.append(campo);
  campo.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch { ok = false; }
  campo.remove();
  return ok;
}

export { cargarAvisos, cargarBarrios, cargarEstado, copiarEnlace, elegirBarrioAlerta, mostrarErrorArriba, pedidoAvisos, recargar, recordarVista, renderPanel, restaurarPosicion, seleccionar, sincronizarControles };
