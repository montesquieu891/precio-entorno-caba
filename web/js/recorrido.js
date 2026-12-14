import { avisar } from './api.js';
import { NECESIDADES } from './datos.js';
import { estado, guardar } from './estado.js';
import { abrirPanelImporta, aplicarNecesidades, cambiarContexto, renderNecesidades } from './filtros.js';
import { $, enteroDe, esc, numero } from './formato.js';
import { PRESUPUESTO } from './precios.js';

// Recorrido de primera visita: tres preguntas (qué, cuánto, qué te importa) antes del mapa.
// Se muestra solo si no hay nada guardado; saltearlo deja los valores de siempre y no vuelve a aparecer.
const PASOS_RECORRIDO = ['¿Qué buscás?', '¿Cuánto y de qué tamaño?', '¿Qué te importa del barrio?'];
let recorrido = null; // borrador mientras el diálogo está abierto; se aplica todo junto al final

const debeMostrarRecorrido = (g) => !g || !Object.keys(g).length;

function borradorRecorrido() {
  return { paso: 0, operacion: estado.operacion, moneda: estado.moneda, presupuesto: estado.presupuesto,
    superficie: estado.superficie, ambientes: String(estado.ambientes) + (estado.ambientesOMas ? '+' : ''),
    necesidades: [...estado.necesidades] };
}

function pasoRecorrido(b) {
  if (b.paso === 0) {
    return `<div class="recorrido-opciones" role="radiogroup" aria-label="Operación">${[
      ['venta', 'Comprar', 'Precios en dólares.'], ['alquiler', 'Alquilar', 'Precio por mes, en pesos o en dólares.'],
    ].map(([v, t, d]) => `<label class="recorrido-opcion"><input type="radio" name="recorrido-operacion" value="${v}"${
      b.operacion === v ? ' checked' : ''}><span>${t}<small>${d}</small></span></label>`).join('')}</div>`;
  }
  if (b.paso === 1) {
    const alquiler = b.operacion === 'alquiler';
    const moneda = alquiler
      ? `<select id="recorrido-moneda" aria-label="Moneda">${['ARS', 'USD'].map((m) => `<option${m === b.moneda ? ' selected' : ''}>${m}</option>`).join('')}</select>`
      : '<span class="campo-unidad">USD</span>';
    const opciones = [...$('#ambientes').options].map((o) => `<option value="${o.value}"${o.value === b.ambientes ? ' selected' : ''}>${esc(o.textContent)}</option>`).join('');
    return `<div class="recorrido-campos">
      <label>${alquiler ? 'Hasta por mes' : 'Hasta'} <span class="recorrido-precio">${moneda}
        <input id="recorrido-presupuesto" type="text" inputmode="numeric" autocomplete="off" value="${numero.format(b.presupuesto)}"></span></label>
      <label>Superficie cubierta mínima <span class="recorrido-precio"><input id="recorrido-superficie" type="text" inputmode="numeric" autocomplete="off" value="${b.superficie}"> <span class="campo-unidad">m²</span></span></label>
      <label>Ambientes <select id="recorrido-ambientes">${opciones}</select></label>
    </div>
    <p class="importa-ayuda">Son precios de publicación, no tasaciones.</p>`;
  }
  return `<fieldset class="importa-opciones necesidades recorrido-necesidades"><legend class="solo-lectura">Lo que necesitás</legend>${
    NECESIDADES.map((n) => `<label class="necesidad"><input type="checkbox" name="recorrido-necesidad" value="${n.clave}"${
      b.necesidades.includes(n.clave) ? ' checked' : ''}><span>${esc(n.nombre)}<small>${esc(n.descripcion)}</small></span></label>`).join('')}
  </fieldset>
  <p class="importa-ayuda">Suman datos y capas del mapa. No ocultan avisos ni arman un puntaje. Podés cambiarlas cuando quieras en «Lo que me importa».</p>`;
}

function renderRecorrido(b) {
  const ultimo = b.paso === PASOS_RECORRIDO.length - 1;
  return `<div class="dialogo-cabeza">
      <h2 id="titulo-recorrido">${PASOS_RECORRIDO[b.paso]}</h2>
      <button class="boton-texto" type="button" data-recorrido="saltear">Saltear</button>
    </div>
    <p class="recorrido-paso">Paso ${b.paso + 1} de ${PASOS_RECORRIDO.length}</p>
    ${pasoRecorrido(b)}
    <div class="recorrido-pie">
      ${b.paso ? '<button class="boton-texto" type="button" data-recorrido="atras">Atrás</button>' : '<span></span>'}
      <button class="boton-primario" type="button" data-recorrido="siguiente">${ultimo ? 'Ver barrios' : 'Siguiente'}</button>
    </div>`;
}

// Lleva lo elegido al estado. Los números vacíos o en cero dejan el valor anterior.
function aplicarRecorrido(b) {
  if (b.operacion !== estado.operacion) {
    estado.operacion = b.operacion;
    estado.moneda = b.operacion === 'venta' ? 'USD' : b.moneda;
  } else if (b.operacion === 'alquiler') estado.moneda = b.moneda;
  estado.presupuesto = b.presupuesto || PRESUPUESTO[`${estado.operacion}-${estado.moneda}`];
  if (b.superficie) estado.superficie = b.superficie;
  estado.ambientes = parseInt(b.ambientes, 10) || estado.ambientes;
  estado.ambientesOMas = b.ambientes.endsWith('+');
  estado.necesidades = new Set(b.necesidades.filter((c) => NECESIDADES.some((n) => n.clave === c)));
  if (estado.necesidades.has('tranquilo')) { estado.ordenBarrios = 'ruido'; estado.ruido = 'nocturno'; }
}

function leerPasoRecorrido(dialogo) {
  const b = recorrido;
  if (b.paso === 0) b.operacion = dialogo.querySelector('[name="recorrido-operacion"]:checked')?.value || b.operacion;
  if (b.paso === 1) {
    const moneda = dialogo.querySelector('#recorrido-moneda')?.value;
    if (moneda && moneda !== b.moneda) { b.moneda = moneda; b.presupuesto = PRESUPUESTO[`alquiler-${moneda}`]; }
    else b.presupuesto = enteroDe(dialogo.querySelector('#recorrido-presupuesto').value) || b.presupuesto;
    b.superficie = enteroDe(dialogo.querySelector('#recorrido-superficie').value) || b.superficie;
    b.ambientes = dialogo.querySelector('#recorrido-ambientes').value;
  }
  if (b.paso === 2) b.necesidades = [...dialogo.querySelectorAll('[name="recorrido-necesidad"]:checked')].map((i) => i.value);
}

function abrirRecorrido() {
  const dialogo = $('#dialogo-recorrido');
  if (!dialogo?.showModal) return;
  recorrido = borradorRecorrido();
  const dibujar = (foco) => {
    dialogo.innerHTML = renderRecorrido(recorrido);
    (foco && dialogo.querySelector(foco) || dialogo.querySelector('input'))?.focus();
  };
  dialogo.addEventListener('change', (e) => {
    // Al pasar de comprar a alquilar cambian la moneda y el presupuesto sugerido.
    if (e.target.name !== 'recorrido-operacion' && e.target.id !== 'recorrido-moneda') return;
    const antes = recorrido.operacion;
    leerPasoRecorrido(dialogo);
    if (recorrido.operacion !== antes) {
      recorrido.moneda = recorrido.operacion === 'venta' ? 'USD' : 'ARS';
      recorrido.presupuesto = PRESUPUESTO[`${recorrido.operacion}-${recorrido.moneda}`];
    }
    if (e.target.id === 'recorrido-moneda') dibujar('#recorrido-moneda');
  });
  dialogo.addEventListener('click', (e) => {
    const accion = e.target.closest('[data-recorrido]')?.dataset.recorrido;
    if (!accion) return;
    if (accion === 'saltear') { dialogo.close(); return; }
    leerPasoRecorrido(dialogo);
    if (accion === 'atras') { recorrido.paso -= 1; dibujar(); return; }
    if (recorrido.paso < PASOS_RECORRIDO.length - 1) { recorrido.paso += 1; dibujar(); return; }
    terminarRecorrido(recorrido);
    dialogo.close();
  });
  // Cerrar con Escape o «Saltear» cuenta como visto: se guardan los valores de siempre.
  dialogo.addEventListener('close', () => { recorrido = null; guardar(); }, { once: true });
  dibujar();
  dialogo.showModal();
}

async function terminarRecorrido(b) {
  aplicarRecorrido(b);
  renderNecesidades();
  await cambiarContexto();
  aplicarNecesidades();
  // El lugar fijo se elige en el panel: se abre ahí mismo para no dejarlo a medias.
  if (estado.necesidades.has('lugar_fijo') && !estado.lugarFijo) {
    abrirPanelImporta();
    $('#lugar-fijo')?.scrollIntoView({ block: 'nearest' });
    $('#lugar-fijo select, #lugar-fijo button')?.focus();
  }
  const falta = estado.necesidades.has('lugar_fijo') && !estado.lugarFijo;
  avisar(falta ? 'Listo. Falta elegir tu lugar: buscalo en la lista de hospitales o marcalo en el mapa.'
    : estado.necesidades.size ? 'Listo. Elegí un barrio en la lista o en el mapa para ver sus avisos.'
      : 'Listo. Elegí un barrio para ver sus avisos. «Lo que me importa» suma capas cuando quieras.');
}

export { abrirRecorrido, debeMostrarRecorrido, recorrido };
