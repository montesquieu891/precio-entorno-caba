import { busquedasEnNavegador } from './alertas.js';
import { api, avisar } from './api.js';
import { columnasExplorador } from './criterios.js';
import { CAPAS, NECESIDADES, explorador } from './datos.js';
import { estado, guardar, lugarValido } from './estado.js';
import { cargarParecidos } from './ficha.js';
import { $, VACIO, celular, enumerar, esc, reducido } from './formato.js';
import { lugarActivo } from './geometria.js';
import { capasIniciales, renderChips, renderLeyenda } from './leyenda.js';
import { actualizarCapas, encuadrar, mapa, pintarCoropletas, ponerDatos } from './mapa.js';
import { cargarAvisos, cargarBarrios, cargarEstado, mostrarErrorArriba, renderPanel, sincronizarControles } from './vista.js';
import { actualizarZona, cargarZona } from './zona.js';

function casillaCapa(p) {
  const { origen } = explorador();
  const por = (origen[p.clave] || []).filter((o) => o !== 'manual')
    .map((o) => `«${NECESIDADES.find((n) => n.clave === o).nombre}»`);
  const apagada = estado.apagadas.has(p.clave) && NECESIDADES.some((n) => estado.necesidades.has(n.clave) && n.capas.includes(p.clave));
  const nota = por.length ? `por ${enumerar(por)}` : apagada ? 'apagada a mano' : '';
  return `<label><input type="checkbox" value="${p.clave}"${origen[p.clave] ? ' checked' : ''}>${esc(p.nombre)}${
    nota ? `<small class="sugerida">${esc(nota)}</small>` : ''}</label>`;
}

// Casillas de necesidades. Se dibujan al iniciar y al restablecer, no en cada cambio, para no perder el foco.
function renderNecesidades() {
  // Sin el interruptor no se toca nada; con una página vieja en caché tampoco hay casillas que dibujar.
  const contenedor = $('#necesidades');
  if (!contenedor) return;
  contenedor.hidden = false;
  $('#necesidades-pie').hidden = false;
  contenedor.innerHTML = `<legend class="importa-titulo">Lo que necesitás</legend>${NECESIDADES.map((n) => `
    <label class="necesidad"><input type="checkbox" value="${n.clave}"${estado.necesidades.has(n.clave) ? ' checked' : ''}>
      <span>${esc(n.nombre)}<small>${esc(n.descripcion)}</small></span></label>`).join('')}`;
}

function renderResumenNecesidades() {
  if (!$('#necesidades-resumen')) return;
  const r = explorador();
  const nombres = r.capas.map((c) => CAPAS.find((x) => x.clave === c)?.nombre || c);
  const columnas = columnasExplorador().map((c) => c.titulo);
  $('#necesidades-resumen').textContent = estado.necesidades.size
    ? `En el mapa: ${nombres.length ? enumerar(nombres) : 'ninguna capa'}.`
      + (columnas.length ? ` En la tabla de avisos: ${enumerar(columnas)}.` : '') + ' No se oculta ningún aviso.'
    : 'Elegí una o más para ver capas y datos relacionados. No filtran avisos ni arman puntajes.';
}

// La alerta compara barrio, precio, superficie y ambientes. Si hay necesidades elegidas, se aclara que no las usa.
function notaAlertaNecesidades() {
  if (!estado.necesidades.size) return '';
  const nombres = NECESIDADES.filter((n) => estado.necesidades.has(n.clave)).map((n) => `«${n.nombre}»`);
  const guarda = busquedasEnNavegador() ? ' Igual lo guardamos con la alerta: desde Mis alertas la abrís con todo marcado.' : '';
  return `<p class="nota nota-alerta-necesidades">La alerta elige los avisos nuevos solo por barrio, precio, superficie y ambientes: no tiene en cuenta ${enumerar(nombres)}.${guarda} Cuando llegue un aviso nuevo, revisalo en la pestaña Avisos.</p>`;
}

// Qué cambió al marcar una necesidad: sin barrio abierto, casi todo se ve recién en la ficha.
function textoNecesidadMarcada(clave) {
  const n = NECESIDADES.find((x) => x.clave === clave);
  if (!n) return '';
  if (clave === 'tranquilo' && !estado.seleccionado) return 'El mapa ahora pinta los barrios según el ruido de noche. Abrí uno para ver sus avisos.';
  if (clave === 'lugar_fijo' && !estado.lugarFijo) return 'Elegí el lugar en la lista de hospitales o marcalo en el mapa.';
  if (clave === 'lugar_fijo' && !estado.seleccionado) return 'El mapa ahora pinta los barrios según la cercanía a tu lugar fijo.';
  return estado.seleccionado ? `Sumamos «${n.nombre}» a ${estado.seleccionado}: mirá la pestaña Avisos y el mapa.`
    : `Sumamos «${n.nombre}». Abrí un barrio para ver qué avisos cumplen.`;
}

// Selector del lugar fijo, debajo de las necesidades. Solo se ve con «Tengo que ir seguido a un lugar» marcada.
function renderLugarFijo() {
  const caja = $('#lugar-fijo');
  if (!caja) return;
  caja.hidden = !(estado.necesidades.has('lugar_fijo'));
  if (caja.hidden) return;
  const l = estado.lugarFijo;
  const opciones = (estado.hospitales || []).map((h, i) => `<option value="${i}">${esc(h.nombre)}${h.barrio ? ` · ${esc(h.barrio)}` : ''}</option>`);
  caja.innerHTML = `
    <p class="lugar-fijo-actual">${l ? `Tu lugar fijo: <strong>${esc(l.nombre)}</strong>
      <button class="boton-texto" type="button" id="quitar-lugar">Quitar</button>` : 'Todavía no elegiste el lugar.'}</p>
    <label class="lugar-fijo-campo">Elegir un hospital
      <select id="lugar-hospital"><option value="">${estado.hospitales ? 'Elegí de la lista…' : 'Cargando hospitales…'}</option>${opciones.join('')}</select></label>
    <button class="boton-texto" type="button" id="marcar-lugar">${estado.eligiendoLugar ? 'Tocá el mapa…' : 'O marcalo en el mapa'}</button>
    <p class="importa-ayuda">Queda guardado solo en este navegador: Lüga no lo recibe.</p>`;
  if (!estado.hospitales) cargarHospitales();
}

async function cargarHospitales() {
  if (estado.hospitales || cargarHospitales.pendiente) return;
  cargarHospitales.pendiente = true;
  try {
    estado.hospitales = (await api('/api/hospitales')).hospitales;
  } catch {
    estado.hospitales = [];
  } finally {
    cargarHospitales.pendiente = false;
  }
  renderLugarFijo();
}

function pintarLugarFijo() {
  const l = lugarActivo();
  ponerDatos('lugar-fijo', l ? { type: 'FeatureCollection', features: [
    { type: 'Feature', geometry: { type: 'Point', coordinates: [l.lon, l.lat] }, properties: { nombre: l.nombre } }] } : VACIO);
}

function fijarLugar(lugar) {
  estado.lugarFijo = lugarValido(lugar);
  estado.eligiendoLugar = false;
  if (mapa) mapa.getCanvas().style.cursor = '';
  if (!estado.lugarFijo && lugar) avisar('Ese punto queda fuera de la Ciudad. Elegí un lugar dentro de CABA.');
  else if (estado.lugarFijo) avisar(`Lugar fijo: ${estado.lugarFijo.nombre}.`);
  estado.ordenBarrios = estado.lugarFijo ? 'lugar' : (estado.ordenBarrios === 'lugar' ? 'avisos' : estado.ordenBarrios);
  guardar();
  renderLugarFijo();
  pintarLugarFijo();
  renderResumenNecesidades();
  renderPanel();
  pintarCoropletas();
  renderLeyenda();
}

/* Zona propia: dibujo en el mapa, avisos que caen adentro y su sección en la lista */

async function aplicarNecesidades() {
  guardar();
  sincronizarControles();
  renderLugarFijo();
  pintarLugarFijo();
  pintarCoropletas();
  if (estado.zona) actualizarZona();
  if (!estado.seleccionado) { renderPanel(); renderLeyenda(); return; }
  const delitos = estado.capas.has('delitos');
  estado.capas = capasIniciales();
  if (delitos) estado.capas.add('delitos');
  renderChips();
  actualizarCapas();
  cargarParecidos(); // lo que marcaste pesa doble en los barrios parecidos
  try { await cargarAvisos(); } catch { /* La ficha sigue con los avisos anteriores. */ }
  renderPanel();
  renderLeyenda();
}

async function cambiarContexto() {
  // Invalida antes de los awaits para no mostrar un resultado de la base anterior.
  estado.pedidoDelitos += 1;
  estado.delitosDatos = null;
  estado.delitos = { anio: '', tipo: 'todos', franja: 'todas', radio: '500', inmueble: '' };
  estado.avisos = [];
  for (const id of ['delitos', 'radios', 'inmueble']) ponerDatos(id, VACIO);
  renderPanel();
  sincronizarControles();
  guardar();
  try {
    await cargarEstado();
    await cargarBarrios();
    await cargarZona();
    if (estado.seleccionado) {
      await cargarAvisos();
      await actualizarCapas();
    }
    renderPanel();
    renderLeyenda();
  } catch (error) {
    mostrarErrorArriba(`No se pudieron cargar los datos. ${error.message}`, 'contexto');
  }
}

function plegarPanel(expandir) {
  const panel = $('#panel');
  panel.classList.toggle('expandido', expandir);
  $('#panel-asa').setAttribute('aria-expanded', expandir);
  $('#panel-asa').textContent = expandir ? 'Ver mapa' : 'Ver lista';
  if (!expandir && mapa && estado.formas) setTimeout(() => {
    if (!panel.classList.contains('expandido')) encuadrar(estado.seleccionado);
  }, reducido ? 0 : 230);
}

// Abre «Lo que me importa»; en el celular, primero despliega los filtros donde vive el panel.
function abrirPanelImporta() {
  if (celular()) {
    $('.barra').classList.add('filtros-abiertos');
    $('#alternar-filtros').setAttribute('aria-expanded', 'true');
    $('#alternar-filtros').textContent = 'Listo, ver barrios';
  }
  $('#importa').hidden = false;
  $('#abrir-importa').setAttribute('aria-expanded', 'true');
}

export { abrirPanelImporta, aplicarNecesidades, cambiarContexto, casillaCapa, fijarLugar, notaAlertaNecesidades, pintarLugarFijo, plegarPanel, renderLugarFijo, renderNecesidades, renderResumenNecesidades, textoNecesidadMarcada };
