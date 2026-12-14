import { api, avisar, bloqueError } from './api.js';
import { m2 } from './celdas.js';
import { cumpleNecesidades } from './criterios.js';
import { estado, guardar, lugarValido } from './estado.js';
import { celdaComparacion } from './ficha.js';
import { plegarPanel } from './filtros.js';
import { $, VACIO, celular, dinero, enumerar, esc, numero, plural, reducido } from './formato.js';
import { ZONA_MAX_PUNTOS, anilloZona, barriosDeZona, enZona, zonaValida } from './geometria.js';
import { pistaMapa } from './leyenda.js';
import { mapa, margenesLibres, ponerDatos, popup, popupAviso, precargarMapa } from './mapa.js';
import { pedidoAvisos, renderPanel, seleccionar } from './vista.js';

let pedidoZona = 0;
// Pide los avisos que encajan de cada barrio que toca la zona y se queda con los que tienen su punto adentro.
async function cargarZona() {
  const turno = ++pedidoZona;
  estado.verTodosZona = false;
  // Alcanzan las formas de los barrios: no hace falta esperar a que el mapa termine de dibujarse.
  const formas = estado.formas || (estado.zona ? await precargarMapa().formas.catch(() => null) : null);
  if (turno !== pedidoZona) return;
  if (!estado.zona || !formas) {
    estado.zonaAvisos = [];
    estado.zonaInfo = null;
    estado.cargandoZona = false;
    return;
  }
  const conAvisos = new Set(estado.barrios.filter((b) => b.coincidencias > 0).map((b) => b.barrio));
  const barrios = barriosDeZona(estado.zona, formas).filter((b) => conAvisos.has(b));
  estado.cargandoZona = true;
  estado.errorZona = '';
  try {
    const pedido = pedidoAvisos();
    const listas = await Promise.all(barrios.map((barrio) => api(`/api/barrios/${encodeURIComponent(barrio)}/avisos?${pedido}`)
      .then((datos) => datos.avisos.map((a) => ({ ...a, barrio })))));
    if (turno !== pedidoZona) return;
    const todos = listas.flat();
    estado.zonaAvisos = todos.filter((a) => a.ubicacion && enZona(a.lon, a.lat, estado.zona))
      .sort((a, b) => a.precio - b.precio || b.superficie - a.superficie);
    estado.zonaInfo = {
      barrios: [...new Set(estado.zonaAvisos.map((a) => a.barrio))].sort((a, b) => a.localeCompare(b, 'es')),
      // De estos no se sabe si caen en la zona: no tienen un punto usable.
      sinUbicacion: todos.filter((a) => !a.ubicacion).length,
    };
  } catch (error) {
    if (turno !== pedidoZona) return;
    estado.zonaAvisos = [];
    estado.zonaInfo = null;
    estado.errorZona = `No se pudieron cargar los avisos de tu zona. ${error.message}`;
  } finally {
    if (turno === pedidoZona) estado.cargandoZona = false;
  }
}

async function actualizarZona() {
  const carga = cargarZona();
  renderPanel();
  await carga;
  renderPanel();
  pintarZona();
}

function pintarZona() {
  const d = estado.dibujandoZona;
  const features = [];
  if (d) {
    const linea = estado.cursorZona && d.length ? [...d, estado.cursorZona] : d;
    if (linea.length >= 2) features.push({ type: 'Feature', geometry: { type: 'LineString', coordinates: linea }, properties: {} });
    d.forEach((p, i) => features.push({ type: 'Feature', geometry: { type: 'Point', coordinates: p },
      properties: { cierra: i === 0 && d.length >= 3 } }));
  } else if (estado.zona) {
    features.push({ type: 'Feature', geometry: { type: 'Polygon', coordinates: [anilloZona(estado.zona)] }, properties: {} });
  }
  ponerDatos('zona', features.length ? { type: 'FeatureCollection', features } : VACIO);
}

function encuadrarZona() {
  if (!mapa || !estado.zona) return;
  const lons = estado.zona.map((p) => p[0]);
  const lats = estado.zona.map((p) => p[1]);
  mapa.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]],
    { padding: margenesLibres(), duration: reducido ? 0 : 600, maxZoom: 16 });
}

function renderHerramientasZona() {
  const caja = $('#zona-herramientas');
  if (!caja) return;
  const d = estado.dibujandoZona;
  caja.innerHTML = d
    ? `<button class="chip chip-zona" type="button" data-zona="terminar"${d.length < 3 ? ' disabled' : ''}>Terminar zona</button>
      <button class="chip" type="button" data-zona="deshacer"${d.length ? '' : ' disabled'}>Deshacer punto</button>
      <button class="chip" type="button" data-zona="cancelar">Cancelar</button>`
    : estado.zona
      ? `<button class="chip" type="button" data-zona="dibujar">Redibujar mi zona</button>
        <button class="chip" type="button" data-zona="quitar">Quitar zona</button>`
      : '<button class="chip" type="button" data-zona="dibujar">Dibujar mi zona</button>';
}

function empezarZona() {
  if (!mapa) { avisar('El mapa todavía no está listo. Probá de nuevo en un momento.'); return; }
  estado.eligiendoLugar = false;
  estado.dibujandoZona = [];
  estado.cursorZona = null;
  popup?.remove();
  popupAviso?.remove();
  // El doble clic cierra la zona: mientras se dibuja no acerca el mapa.
  mapa.doubleClickZoom.disable();
  mapa.getCanvas().style.cursor = 'crosshair';
  if (celular()) plegarPanel(false);
  renderHerramientasZona();
  pintarZona();
  pistaMapa();
  avisar('Tocá el mapa para marcar las esquinas de tu zona. Para cerrarla, tocá el primer punto o «Terminar zona».');
}

function salirDelDibujo() {
  estado.dibujandoZona = null;
  estado.cursorZona = null;
  if (mapa) {
    mapa.getCanvas().style.cursor = '';
    // Después del doble clic que cierra la zona, para que ese mismo gesto no acerque el mapa.
    setTimeout(() => mapa.doubleClickZoom.enable(), 350);
  }
  renderHerramientasZona();
  pintarZona();
  pistaMapa();
}

function terminarZona() {
  const zona = zonaValida(estado.dibujandoZona);
  if (!zona) { avisar('Marcá al menos tres puntos dentro de la Ciudad para cerrar la zona.'); return; }
  estado.zona = zona;
  salirDelDibujo();
  guardar();
  avisar('Zona guardada en este navegador. En la lista, arriba, ves los avisos que caen adentro.');
  if (estado.seleccionado) seleccionar(null);
  actualizarZona();
}

function quitarZona() {
  const anterior = estado.zona;
  pedidoZona += 1;
  estado.zona = null;
  estado.zonaAvisos = [];
  estado.zonaInfo = null;
  estado.cargandoZona = false;
  estado.errorZona = '';
  guardar();
  renderHerramientasZona();
  pintarZona();
  renderPanel();
  avisar('Quitaste tu zona.', () => { estado.zona = anterior; guardar(); renderHerramientasZona(); actualizarZona(); });
}

// Un toque en el mapa mientras se dibuja: cierra si es el primer punto; si no, suma un punto dentro de CABA.
function puntoDeZona(evento) {
  const d = estado.dibujandoZona;
  const cerca = (p, px) => {
    const q = mapa.project(p);
    return Math.hypot(q.x - evento.point.x, q.y - evento.point.y) <= px;
  };
  if (d.length >= 3 && cerca(d[0], 14)) { terminarZona(); return; }
  // El segundo toque de un doble clic cae en el mismo lugar: no suma un punto repetido.
  if (d.length && cerca(d.at(-1), 6)) return;
  const punto = [evento.lngLat.lng, evento.lngLat.lat];
  if (!lugarValido({ nombre: '', lon: punto[0], lat: punto[1] })) {
    avisar('Ese punto queda fuera de la Ciudad. Marcá tu zona dentro de CABA.');
    return;
  }
  d.push(punto);
  if (d.length === ZONA_MAX_PUNTOS) { terminarZona(); return; }
  renderHerramientasZona();
  pintarZona();
  pistaMapa();
}

function seccionZona() {
  if (!estado.zona) return '';
  const info = estado.zonaInfo;
  const lista = estado.zonaAvisos;
  const visibles = estado.verTodosZona ? lista : lista.slice(0, 25);
  const alquiler = estado.operacion === 'alquiler';
  const resumen = estado.errorZona ? bloqueError(estado.errorZona, 'zona')
    : estado.cargandoZona || !info ? '<p class="nota cargando" role="status">Buscando los avisos que caen en tu zona…</p>'
      : lista.length
        ? `<p class="zona-resumen" role="status"><strong>${numero.format(lista.length)} ${plural(lista.length, 'aviso encaja', 'avisos encajan')}</strong>
          con tu búsqueda y ${plural(lista.length, 'tiene', 'tienen')} su punto dentro de tu zona, en ${esc(enumerar(info.barrios))}.</p>`
        : '<p class="zona-resumen" role="status">Ningún aviso que encaja tiene su punto dentro de tu zona. Probá agrandarla o cambiar los filtros.</p>';
  const filas = visibles.map((a) => `<tr${cumpleNecesidades(a) ? ' class="cumple"' : ''}>
      <td>${esc(a.barrio)}</td>
      <td>${dinero(a.precio, a.moneda)}${a.ubicacion === 'aproximada' ? '<span class="fuente">Ubicación aprox.</span>' : ''}</td>
      <td>${celdaComparacion(a.comparacion, a.moneda)}</td>
      <td>${m2(a.superficie)}</td>
      <td>${a.ambientes}</td>
      ${alquiler ? `<td>${a.expensas == null ? '—' : dinero(a.expensas, 'ARS')}</td>` : ''}
      <td>${a.enlace ? `<a href="${esc(a.enlace)}" target="_blank" rel="noopener">Ver aviso</a>` : 'Ejemplo'}</td>
      <td><button class="boton-texto" type="button" data-ubicar="${esc(a.id)}" title="Ver en el mapa">Ubicar</button></td>
    </tr>`).join('');
  return `<section class="zona-propia" aria-labelledby="titulo-zona">
      <div class="zona-cabeza"><h2 id="titulo-zona">Tu zona</h2>
        <span class="zona-acciones"><button class="boton-texto" type="button" data-zona="ver">Verla en el mapa</button>
        <button class="boton-texto" type="button" data-zona="dibujar">Redibujar</button>
        <button class="boton-texto" type="button" data-zona="quitar">Quitar</button></span></div>
      ${resumen}
      ${!estado.cargandoZona && lista.length ? `<div class="tabla-desplazable" role="region" aria-label="Avisos de tu zona; desplazá para ver todas las columnas" tabindex="0"><table class="avisos">
        <thead><tr><th>Barrio</th><th>Precio publicado</th><th>Frente a parecidos</th><th>Cubierta</th><th>Amb.</th>${alquiler ? '<th>Expensas</th>' : ''}<th><span hidden>Enlace</span></th><th>Mapa</th></tr></thead>
        <tbody>${filas}</tbody></table></div>
        ${lista.length > visibles.length ? `<p class="fuente">Se muestran los ${visibles.length} más baratos de ${lista.length}. <button class="boton-texto" type="button" id="ver-todos-zona">Ver todos</button></p>` : ''}` : ''}
      ${info?.sinUbicacion ? `<p class="fuente">${numero.format(info.sinUbicacion)} ${plural(info.sinUbicacion, 'aviso', 'avisos')} de esos barrios no ${plural(info.sinUbicacion, 'tiene', 'tienen')} un punto en el mapa, así que no se puede saber si ${plural(info.sinUbicacion, 'cae', 'caen')} en tu zona.</p>` : ''}
      <p class="fuente">La zona queda guardada solo en este navegador: Lüga no la recibe. Para buscar los avisos se piden los barrios que toca. Las alertas, por ahora, siguen siendo por barrio.</p>
    </section>`;
}

export { actualizarZona, cargarZona, empezarZona, encuadrarZona, pintarZona, puntoDeZona, quitarZona, renderHerramientasZona, salirDelDibujo, seccionZona, terminarZona };
