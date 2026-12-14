import { api } from './api.js';
import { m2 } from './celdas.js';
import { criteriosPines, cumpleNecesidades, escalaBarrios } from './criterios.js';
import { CAPAS_CIUDAD, CAPAS_MAPA, COLOR, DELITOS, ESCALA_BARRIOS, ESTILO, RECREACION, RUIDO, SUBTE } from './datos.js';
import { estado } from './estado.js';
import { elegirColectivo, quitarColectivo, textoComparacion } from './ficha.js';
import { fijarLugar } from './filtros.js';
import { $, VACIO, celular, dinero, esc, plural, reducido } from './formato.js';
import { lugarActivo } from './geometria.js';
import { renderControles, renderLeyenda } from './leyenda.js';
import { renderPanel, seleccionar } from './vista.js';
import { pintarZona, puntoDeZona, terminarZona } from './zona.js';

// MapLibre pesa unos 210 KB comprimido: se descarga en paralelo con la lista (precargarMapa) y el mapa se crea
// recién después de pintarla, para que no compita con el primer pantallazo. Hasta entonces, `mapa`, `popup` y
// `popupAviso` valen null y las funciones del mapa no hacen nada; prepararMapa() pinta todo al final.
const MAPLIBRE_JS = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js';
// Hash de integridad: si unpkg sirviera otro archivo, el navegador no lo ejecuta. Cambia con la versión.
const MAPLIBRE_SRI = 'sha384-SYKAG6cglRMN0RVvhNeBY0r3FYKNOJtznwA0v7B5Vp9tr31xAHsZC0DqkQ/pZDmj';
let mapa = null;
let mapaListo = null;
let popup = null;
let popupAviso = null;

function cargarMapLibre() {
  if (window.maplibregl) return Promise.resolve();
  return new Promise((resolver, rechazar) => {
    const script = document.createElement('script');
    script.src = MAPLIBRE_JS;
    script.integrity = MAPLIBRE_SRI;
    script.crossOrigin = 'anonymous';
    script.addEventListener('load', resolver, { once: true });
    script.addEventListener('error', () => rechazar(new Error('no se pudo descargar MapLibre')), { once: true });
    document.head.append(script);
  });
}

function crearMapa() {
  mapa = new maplibregl.Map({
    container: 'mapa',
    style: ESTILO,
    center: [-58.445, -34.615],
    zoom: 11.2,
    minZoom: 10,
    maxZoom: 17.5,
    dragRotate: false,
    pitchWithRotate: false,
    attributionControl: { compact: true },
    // Textos de los controles de MapLibre (por defecto, en inglés).
    locale: {
      'NavigationControl.ZoomIn': 'Acercar', 'NavigationControl.ZoomOut': 'Alejar',
      'NavigationControl.ResetBearing': 'Volver al norte',
      'GeolocateControl.FindMyLocation': 'Mostrar mi ubicación',
      'GeolocateControl.LocationNotAvailable': 'Tu ubicación no está disponible en este navegador',
      'AttributionControl.ToggleAttribution': 'Ver créditos del mapa', 'AttributionControl.MapFeedback': 'Sugerir una corrección',
      'ScrollZoomBlocker.CtrlMessage': 'Usá Ctrl + rueda para acercar el mapa',
      'ScrollZoomBlocker.CmdMessage': 'Usá ⌘ + rueda para acercar el mapa',
      'TouchPanBlocker.Message': 'Usá dos dedos para mover el mapa',
    },
    // Sin el fundido de etiquetas: el mapa no queda redibujando 300 ms después de cada movimiento.
    fadeDuration: 0,
  });
  mapa.touchZoomRotate.disableRotation();
  mapa.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
  // Centra el mapa en la ubicación del navegador; después se puede buscar desde «El centro del mapa».
  // La posición queda en el navegador y no se envía al servidor hasta que se pide una búsqueda.
  if (window.isSecureContext && navigator.geolocation) {
    mapa.addControl(new maplibregl.GeolocateControl({
      positionOptions: { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
      fitBoundsOptions: { maxZoom: 16 }, showAccuracyCircle: true, trackUserLocation: false,
    }), 'top-right');
  }
  mapaListo = new Promise((resolver) => mapa.on('load', resolver));
  new ResizeObserver(() => mapa.resize()).observe(document.querySelector('.mapa'));
  popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, maxWidth: '18rem' });
  // Lista de avisos de un punto, con enlaces. Se cierra a mano al tocar otro lugar del mapa.
  popupAviso = new maplibregl.Popup({ closeButton: true, closeOnClick: false, offset: OFFSET_PIN, maxWidth: '20rem',
    className: 'popup-avisos' });
  popupAviso.on('close', () => { estado.pinAbierto = null; });
}

let marcadorUbicacion = null;
function marcarMiUbicacion({ lat, lon, precision }) {
  if (!mapa) return;
  if (!marcadorUbicacion) {
    const punto = document.createElement('div');
    punto.className = 'mi-ubicacion';
    marcadorUbicacion = new maplibregl.Marker({ element: punto });
  }
  marcadorUbicacion.setLngLat([lon, lat]).addTo(mapa);
  marcadorUbicacion.getElement().title = `Tu ubicación (precisión aproximada ${precision} m)`;
  mapa.flyTo({ center: [lon, lat], zoom: Math.max(mapa.getZoom(), 15) });
}
// Los pines de avisos se dibujan hacia arriba desde el punto: el globo no tiene que taparlos.
const OFFSET_PIN = { top: [0, 4], 'top-left': [0, 4], 'top-right': [0, 4], bottom: [0, -34],
  'bottom-left': [0, -34], 'bottom-right': [0, -34], left: [12, -16], right: [-12, -16] };

// Pin de aviso dibujado en un canvas al doble de resolución: gota con punta, borde y un punto en el centro.
function imagenPin(relleno, borde) {
  const r = 2, margen = 3 * r, ancho = 22 * r, alto = 30 * r;
  const lienzo = document.createElement('canvas');
  lienzo.width = ancho + 2 * margen;
  lienzo.height = alto + 2 * margen;
  const c = lienzo.getContext('2d');
  const cx = lienzo.width / 2, cy = margen + 10.5 * r, radio = 9.5 * r, punta = margen + alto;
  const abertura = Math.acos(radio / (punta - cy)); // tangentes desde la punta al círculo
  const gota = () => {
    c.beginPath();
    c.arc(cx, cy, radio, Math.PI / 2 + abertura, Math.PI * 2.5 - abertura);
    c.lineTo(cx, punta);
    c.closePath();
  };
  c.shadowColor = 'rgba(30, 42, 50, 0.35)';
  c.shadowBlur = 3 * r;
  c.shadowOffsetY = r;
  gota();
  c.fillStyle = relleno;
  c.fill();
  c.shadowColor = 'transparent';
  c.lineWidth = 2 * r;
  c.strokeStyle = borde;
  gota();
  c.stroke();
  c.beginPath();
  c.arc(cx, cy, 3.5 * r, 0, Math.PI * 2);
  c.fillStyle = borde;
  c.fill();
  return c.getImageData(0, 0, lienzo.width, lienzo.height);
}
// La descarga de MapLibre y de las formas arranca junto con la lista (iniciar): el script entra con prioridad baja
// y no demora los datos de los barrios, pero ya está en el navegador cuando la lista termina de pintarse.
let precargaMapa = null;
function precargarMapa() {
  if (!precargaMapa) {
    precargaMapa = { formas: api('/api/mapa/barrios'), libreria: cargarMapLibre() };
    // Si fallan, el error se informa en prepararMapa(); acá se evita el aviso de promesa sin atender y se
    // permite volver a pedirlas.
    const olvidar = () => { precargaMapa = null; };
    precargaMapa.formas.catch(olvidar);
    precargaMapa.libreria.catch(olvidar);
  }
  return precargaMapa;
}

async function prepararMapa() {
  const { formas: pedidoFormas, libreria } = precargarMapa();
  await libreria;
  crearMapa();
  const [formas] = await Promise.all([pedidoFormas, mapaListo]);
  estado.formas = formas;
  mapa.resize();
  if (!estado.seleccionado) encuadrar(null, true);
  // Del mapa base se ocultan edificios, números de calle y lugares: no aportan a elegir barrio y son lo que
  // más cuesta dibujar al mover el mapa (medido en docs/ui-rediseno.md).
  for (const capa of mapa.getStyle().layers) {
    if (/^(poi|building|housenumber)/.test(capa.id)) mapa.setLayoutProperty(capa.id, 'visibility', 'none');
  }
  const simbolo = mapa.getStyle().layers.find((capa) => capa.type === 'symbol')?.id;
  mapa.addSource('barrios', { type: 'geojson', data: formas, promoteId: 'barrio' });
  for (const id of ['delitos', 'radios', 'inmueble', 'colectivo', 'lugar-fijo', 'zona', ...CAPAS_MAPA.map((c) => c.clave), 'avisos']) {
    // Teselas hasta zoom 16 (por defecto, 18): más cerca se agranda la última, con precisión de centímetros. Cortar
    // las capas grandes (rampas, verdes, garajes) en dos niveles menos es lo que más se nota al acercarse.
    mapa.addSource(id, { type: 'geojson', data: VACIO, maxzoom: 16 });
  }
  const sel = ['boolean', ['feature-state', 'sel'], false];
  const hover = ['boolean', ['feature-state', 'hover'], false];
  mapa.addLayer({
    id: 'barrios-relleno', type: 'fill', source: 'barrios',
    paint: {
      'fill-color': ['interpolate', ['linear'], ['coalesce', ['feature-state', 'r'], 0],
        0, ESCALA_BARRIOS[0], 0.001, ESCALA_BARRIOS[1], 1, ESCALA_BARRIOS[2]],
      'fill-opacity': 0.62,
    },
  }, simbolo);
  const escalaRuido = ['step', ['get', 'tipico'], RUIDO[0][1], ...RUIDO.slice(1).flat()];
  // Ruido: un brillo suave por celda, solo donde la calle llega al umbral (filtro en actualizarCapas).
  mapa.addLayer({ id: 'ruido', type: 'circle', source: 'ruido', filter: ['>=', ['get', 'tipico'], 70],
    paint: { 'circle-color': escalaRuido, 'circle-opacity': 0.42, 'circle-blur': 0.85,
      'circle-radius': ['interpolate', ['exponential', 2], ['zoom'], 12, 9, 15, 34, 17, 80] } }, simbolo);
  // Delitos: el mismo brillo, en gris azulado, sobre las zonas del barrio con más hechos registrados.
  mapa.addLayer({ id: 'delitos', type: 'circle', source: 'delitos',
    paint: { 'circle-color': DELITOS[4], 'circle-opacity': 0.34, 'circle-blur': 0.9,
      'circle-radius': ['interpolate', ['exponential', 2], ['zoom'], 12, 15, 15, 64, 17, 150] } }, simbolo);
  mapa.addLayer({ id: 'riesgo', type: 'fill', source: 'riesgo',
    paint: { 'fill-color': COLOR.riesgo, 'fill-opacity': 0.26 } }, simbolo);
  mapa.addLayer({ id: 'riesgo-borde', type: 'line', source: 'riesgo',
    paint: { 'line-color': COLOR.riesgo, 'line-width': 1 } }, simbolo);
  mapa.addLayer({ id: 'verdes', type: 'fill', source: 'verdes',
    paint: { 'fill-color': COLOR.verdes, 'fill-opacity': 0.5 } }, simbolo);
  mapa.addLayer({ id: 'verdes-borde', type: 'line', source: 'verdes',
    paint: { 'line-color': COLOR.verdes, 'line-width': 0.8 } }, simbolo);
  mapa.addLayer({ id: 'barrios-borde', type: 'line', source: 'barrios',
    paint: {
      'line-color': ['case', sel, '#4B3487', hover, '#6A4FB3', '#FFFFFF'],
      'line-width': ['case', sel, 3.5, hover, 2.4, 1.1],
      'line-opacity': ['case', sel, 1, hover, 0.95, 0.9],
    } });
  // Todas las líneas del barrio, recortadas a su zona; cada color es una línea.
  mapa.addLayer({ id: 'colectivos', type: 'line', source: 'colectivos',
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': ['get', 'color'], 'line-width': ['interpolate', ['linear'], ['zoom'], 12, 1.5, 15, 3.5],
      'line-opacity': 0.7 } });
  // Recorrido completo de la línea elegida, por encima de las demás y debajo de los puntos.
  mapa.addLayer({ id: 'colectivo', type: 'line', source: 'colectivo',
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': COLOR.colectivo, 'line-width': ['interpolate', ['linear'], ['zoom'], 11, 2.5, 15, 5], 'line-opacity': 0.85 } });
  mapa.addLayer({ id: 'escuelas', type: 'circle', source: 'escuelas',
    paint: { 'circle-radius': 4.5, 'circle-color': COLOR.escuela, 'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': 1.2 } });
  mapa.addLayer({ id: 'salud', type: 'circle', source: 'salud',
    paint: { 'circle-radius': ['match', ['get', 'kind'], 'hospital', 7.5, 5.5],
      'circle-color': ['match', ['get', 'kind'], 'hospital', COLOR.hospital, COLOR.cesac],
      'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': 1.5 } });
  mapa.addLayer({ id: 'subte', type: 'circle', source: 'subte',
    paint: { 'circle-radius': 6.5, 'circle-color': ['match', ['get', 'line'], ...Object.entries(SUBTE).flat(), '#55626B'],
      // Borde oscuro y más grueso: estación con ascensores informados.
      'circle-stroke-color': ['case', ['>', ['coalesce', ['get', 'elevators'], 0], 0], COLOR.ascensor, '#FFFFFF'],
      'circle-stroke-width': ['case', ['>', ['coalesce', ['get', 'elevators'], 0], 0], 2.5, 2] } });
  mapa.addLayer({ id: 'estacionamiento', type: 'circle', source: 'estacionamiento',
    // Toda la ciudad: puntos chicos con el mapa alejado para que se lean los 2.700 garajes.
    paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 11, 2.5, 14, 4.5, 16, 6],
      'circle-color': COLOR.estacionamiento,
      'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 11, 0.5, 14, 1.5] } });
  mapa.addLayer({ id: 'ciclovias', type: 'line', source: 'ciclovias', layout: { 'line-cap': 'round' },
    paint: { 'line-color': COLOR.ciclovias, 'line-width': ['interpolate', ['linear'], ['zoom'], 12, 1.5, 16, 4] } },
  'escuelas'); // debajo de las capas de puntos
  for (const id of ['rampas', 'ecobici', 'bibliotecas', 'universidades', 'trenes']) {
    mapa.addLayer({ id, type: 'circle', source: id,
      paint: { 'circle-radius': { bibliotecas: 6, ecobici: 4.5, rampas: 3, universidades: 6, trenes: 6.5 }[id], 'circle-color': COLOR[id],
        'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': 1.5 } });
  }
  mapa.addLayer({ id: 'recreacion', type: 'circle', source: 'recreacion',
    paint: { 'circle-radius': 6, 'circle-color': ['match', ['get', 'kind'],
      ...Object.entries(RECREACION).flatMap(([k, [, , color]]) => [k, color]), '#55626B'],
    'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': 1.5 } });
  for (const id of ['clubes', 'gimnasios']) {
    mapa.addLayer({ id, type: 'circle', source: id,
      paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 11, 3, 14, 5, 16, 6.5], 'circle-color': COLOR[id],
        'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 11, 0.6, 14, 1.5] } });
  }
  // Avisos que encajan: un pin con punta, la única forma del mapa que no es un círculo, para que no se pierda
  // entre las capas de puntos. Relleno si la ubicación publicada es coherente con el barrio, hueco si es
  // aproximada. Un punto con varios avisos (un mismo edificio) se dibuja más grande. Va encima de todo.
  // Zona propia: relleno suave y borde oscuro, debajo de los pines. Mientras se dibuja, una línea punteada.
  mapa.addLayer({ id: 'zona-relleno', type: 'fill', source: 'zona', filter: ['==', ['geometry-type'], 'Polygon'],
    paint: { 'fill-color': '#6A4FB3', 'fill-opacity': 0.12 } });
  mapa.addLayer({ id: 'zona-borde', type: 'line', source: 'zona', filter: ['==', ['geometry-type'], 'Polygon'],
    layout: { 'line-join': 'round' }, paint: { 'line-color': '#2E1F5C', 'line-width': 2.5 } });
  mapa.addLayer({ id: 'zona-borrador', type: 'line', source: 'zona', filter: ['==', ['geometry-type'], 'LineString'],
    layout: { 'line-join': 'round' }, paint: { 'line-color': '#2E1F5C', 'line-width': 2.5, 'line-dasharray': [2, 1.5] } });
  mapa.addImage('pin-aviso', imagenPin(COLOR.aviso, '#FFFFFF'), { pixelRatio: 2 });
  mapa.addImage('pin-aviso-hueco', imagenPin('#FFFFFF', COLOR.aviso), { pixelRatio: 2 });
  const porCantidad = ['interpolate', ['linear'], ['get', 'cantidad'], 1, 1, 5, 1.15, 20, 1.3];
  mapa.addLayer({ id: 'avisos', type: 'symbol', source: 'avisos',
    layout: {
      'icon-image': ['case', ['get', 'aproximada'], 'pin-aviso-hueco', 'pin-aviso'],
      'icon-size': ['interpolate', ['linear'], ['zoom'], 12, ['*', 0.7, porCantidad], 15, porCantidad],
      'icon-anchor': 'bottom', 'icon-offset': [0, 3], // la imagen tiene 3 px de margen debajo de la punta
      'icon-allow-overlap': true, 'icon-ignore-placement': true,
    },
    paint: { 'icon-opacity': ['case', ['get', 'atenuado'], 0.3, 1] } });
  mapa.addLayer({ id: 'radios', type: 'line', source: 'radios',
    paint: { 'line-color': '#6A4FB3', 'line-width': ['case', ['get', 'seleccionado'], 2.5, 1], 'line-dasharray': [3, 2] } });
  mapa.addLayer({ id: 'inmueble', type: 'circle', source: 'inmueble',
    paint: { 'circle-radius': 7, 'circle-color': '#6A4FB3', 'circle-stroke-color': '#FFFFFF', 'circle-stroke-width': 2 } });
  // El lugar fijo: un anillo oscuro con centro blanco, distinto de los pines de avisos y de los puntos de capas.
  mapa.addLayer({ id: 'lugar-fijo', type: 'circle', source: 'lugar-fijo',
    paint: { 'circle-radius': 9, 'circle-color': '#FFFFFF', 'circle-stroke-color': '#1E2A32', 'circle-stroke-width': 4 } });
  // Puntos de la zona mientras se dibuja; el primero, más grande, es donde se toca para cerrarla.
  mapa.addLayer({ id: 'zona-puntos', type: 'circle', source: 'zona', filter: ['==', ['geometry-type'], 'Point'],
    paint: { 'circle-radius': ['case', ['get', 'cierra'], 8, 5], 'circle-color': '#FFFFFF',
      'circle-stroke-color': '#2E1F5C', 'circle-stroke-width': ['case', ['get', 'cierra'], 3, 2] } });

  const puntos = ['subte', 'salud', 'escuelas', 'estacionamiento', 'clubes', 'gimnasios', 'ecobici', 'bibliotecas', 'rampas', 'recreacion',
    'universidades', 'trenes'];
  const conTexto = [...puntos, 'colectivo', 'colectivos', 'ciclovias', 'verdes', 'riesgo', 'ruido', 'delitos'];

  let movimiento = null;
  mapa.on('mousemove', (evento) => {
    if (!movimiento) requestAnimationFrame(() => { const e = movimiento; movimiento = null; alMoverMouse(e); });
    movimiento = evento;
  });
  // Una sola consulta por cuadro con todas las capas (antes eran tres). MapLibre devuelve primero lo que está más
  // arriba, así que el pin, el elemento y el barrio salen de la misma lista.
  const capasHover = ['avisos', ...conTexto, 'barrios-relleno'];
  const conTextoSet = new Set(conTexto);
  let textoPopup = null;
  let offsetPopup = null;
  const mostrarPopup = (lngLat, texto, offset) => {
    if (offsetPopup !== offset) { popup.setOffset(offset); offsetPopup = offset; }
    popup.setLngLat(lngLat);
    if (textoPopup !== texto) { popup.setHTML(esc(texto)); textoPopup = texto; }
    if (!popup.isOpen()) popup.addTo(mapa);
  };
  const ocultarPopup = () => { if (popup.isOpen()) popup.remove(); };
  popup.on('close', () => { textoPopup = null; });
  let cursor = '';
  const ponerCursor = (valor) => { if (cursor !== valor) { cursor = valor; mapa.getCanvas().style.cursor = valor; } };
  const alMoverMouse = (evento) => {
    // Mientras se arrastra o se hace zoom, consultar el mapa en cada cuadro compite con el dibujo.
    if (!evento || mapa.isMoving()) return;
    if (estado.eligiendoLugar) { ocultarPopup(); ponerCursor('crosshair'); return; }
    if (estado.dibujandoZona) {
      ocultarPopup();
      ponerCursor('crosshair');
      if (estado.dibujandoZona.length) { estado.cursorZona = [evento.lngLat.lng, evento.lngLat.lat]; pintarZona(); }
      return;
    }
    const debajo = mapa.queryRenderedFeatures(evento.point, { layers: capasHover });
    const barrio = debajo.find((f) => f.layer.id === 'barrios-relleno');
    marcarHover(barrio ? barrio.id : null, 'mapa');
    const pin = debajo[0]?.layer.id === 'avisos' ? debajo[0] : null;
    if (pin) {
      ponerCursor('pointer');
      if (estado.pinAbierto === pin.properties.clave) ocultarPopup();
      else mostrarPopup(pin.geometry.coordinates, textoPin(pin.properties.clave), OFFSET_PIN);
      return;
    }
    const elemento = debajo.find((f) => conTextoSet.has(f.layer.id));
    const texto = elemento ? textoElemento(elemento) : (barrio && !estado.seleccionado ? textoBarrio(barrio.id) : null);
    ponerCursor(barrio || elemento ? 'pointer' : '');
    if (texto) mostrarPopup(evento.lngLat, texto, 10);
    else ocultarPopup();
  };
  mapa.on('mouseout', () => {
    popup?.remove();
    marcarHover(null, 'mapa');
    if (estado.cursorZona) { estado.cursorZona = null; pintarZona(); }
  });
  mapa.on('dblclick', () => { if (estado.dibujandoZona?.length >= 3) terminarZona(); });
  mapa.on('click', (evento) => {
    if (estado.dibujandoZona) {
      puntoDeZona(evento);
      return;
    }
    if (estado.eligiendoLugar) {
      fijarLugar({ nombre: 'Punto marcado en el mapa', lon: evento.lngLat.lng, lat: evento.lngLat.lat });
      return;
    }
    const pin = mapa.queryRenderedFeatures(evento.point, { layers: ['avisos'] })[0];
    if (pin) {
      abrirPin(pin.properties.clave);
      return;
    }
    popupAviso?.remove();
    if (estado.colectivo && mapa.queryRenderedFeatures(evento.point, { layers: ['colectivo'] }).length) {
      quitarColectivo();
      return;
    }
    const linea = mapa.queryRenderedFeatures(evento.point, { layers: ['colectivos'] })[0];
    if (linea) {
      elegirColectivo(String(linea.properties.linea));
      return;
    }
    const elemento = mapa.queryRenderedFeatures(evento.point, { layers: conTexto })[0];
    if (elemento) {
      mostrarPopup(evento.lngLat, textoElemento(elemento), 10);
      return;
    }
    const barrio = mapa.queryRenderedFeatures(evento.point, { layers: ['barrios-relleno'] })[0];
    if (barrio && barrio.id !== estado.seleccionado) seleccionar(barrio.id);
  });
  pintarZona();
  pintarAvisos();
}

/* Pines de los avisos */

function claveUbicacion(a) {
  return `${a.lat.toFixed(6)},${a.lon.toFixed(6)}`;
}

// En la ficha, los avisos del barrio; en la lista, los de la zona propia si hay una. Ninguno, si no.
const SIN_AVISOS = Object.freeze([]);
const avisosEnMapa = () => (estado.seleccionado ? estado.avisos : estado.zona ? estado.zonaAvisos : SIN_AVISOS);

// Las listas de avisos siempre se reemplazan enteras (nunca se modifican en el lugar): los grupos se calculan una vez.
let gruposCalculados = { avisos: null, grupos: new Map() };
function gruposAvisos() {
  const avisos = avisosEnMapa();
  if (gruposCalculados.avisos === avisos) return gruposCalculados.grupos;
  const grupos = new Map();
  for (const a of avisos) {
    if (!a.ubicacion) continue;
    const clave = claveUbicacion(a);
    if (!grupos.has(clave)) grupos.set(clave, []);
    grupos.get(clave).push(a);
  }
  gruposCalculados = { avisos, grupos };
  return grupos;
}

// renderPanel() llama a esto en cada cambio del panel; los pines se reenvían al mapa solo si cambió la lista.
let pinesPintados;
function pintarAvisos() {
  const fuente = mapa?.getSource('avisos');
  if (!fuente) return;
  const grupos = gruposAvisos();
  // Se vuelve a dibujar si cambian los avisos o lo que hay que resaltar (necesidades o lugar fijo).
  const resalte = JSON.stringify([criteriosPines(), lugarActivo()]);
  const firma = avisosEnMapa();
  if (pinesPintados?.avisos !== firma || pinesPintados?.resalte !== resalte) {
    pinesPintados = { avisos: firma, resalte };
    fuente.setData({ type: 'FeatureCollection', features: [...grupos].map(([clave, lista]) => ({
      type: 'Feature', geometry: { type: 'Point', coordinates: [lista[0].lon, lista[0].lat] },
      properties: { clave, cantidad: lista.length, aproximada: lista.every((a) => a.ubicacion === 'aproximada'),
        // Atenuado si ningún aviso del punto cumple lo elegido. Sin necesidades con criterio, nada se atenúa.
        atenuado: lista.every((a) => cumpleNecesidades(a) === false) },
    })) });
  }
  if (estado.pinAbierto && !grupos.has(estado.pinAbierto)) popupAviso?.remove();
}

function textoPin(clave) {
  const lista = gruposAvisos().get(clave) || [];
  if (lista.length === 1) {
    const a = lista[0];
    return `${dinero(a.precio, a.moneda)} · ${m2(a.superficie)} · ${a.ambientes} amb.${a.ubicacion === 'aproximada' ? ' Ubicación aproximada.' : ''}`;
  }
  const precios = lista.map((a) => a.precio);
  return `${lista.length} avisos en este punto, de ${dinero(Math.min(...precios), lista[0].moneda)} a ${dinero(Math.max(...precios), lista[0].moneda)}. Tocá para verlos.`;
}

function abrirPin(clave) {
  const lista = gruposAvisos().get(clave);
  if (!lista || !popupAviso) return;
  popup?.remove();
  estado.pinAbierto = clave;
  const filas = lista.map((a) => `<li><strong>${esc(dinero(a.precio, a.moneda))}</strong> · ${m2(a.superficie)} · ${a.ambientes} amb.
    ${a.enlace ? `<a href="${esc(a.enlace)}" target="_blank" rel="noopener">Ver aviso</a>` : ''}
    <span class="pin-comparacion">${textoComparacion(a.comparacion)}</span></li>`).join('');
  const nota = (lista.every((a) => a.ubicacion === 'aproximada')
    ? 'Ubicación aproximada: el punto publicado cae a entre 150 y 500 m del barrio.'
    : 'Punto publicado por la fuente, sin precisión declarada.')
    + ' Frente a parecidos: precio por m² contra avisos del barrio de tamaño parecido; no es una tasación.';
  popupAviso.setLngLat([lista[0].lon, lista[0].lat])
    .setHTML(`<p class="pin-titulo">${lista.length === 1 ? '1 aviso' : `${lista.length} avisos`} en este punto</p>
      <ul class="pin-lista">${filas}</ul><p class="pin-nota">${nota}</p>`)
    .addTo(mapa);
  estado.pinAbierto = clave;
}

function textoBarrio(nombre) {
  const b = estado.barrios.find((x) => x.barrio === nombre);
  if (!b) return nombre;
  return `${nombre}: ${b.coincidencias} ${plural(b.coincidencias, 'aviso encaja', 'avisos encajan')}`;
}

function textoElemento(f) {
  const p = f.properties;
  if (f.layer.id === 'ruido') {
    return `Nivel exterior típico de ${p.tipico} a ${p.tipico + 5} dBA. El máximo en la celda es de ${p.maximo} a ${p.maximo + 5} dBA.`;
  }
  if (f.layer.id === 'delitos') {
    const detalle = JSON.parse(typeof p.por_anio === 'string' ? p.por_anio : JSON.stringify(p.por_anio));
    const altos = JSON.parse(typeof p.anios_altos === 'string' ? p.anios_altos : JSON.stringify(p.anios_altos));
    return `Celda de 200 m · ${Object.entries(detalle).map(([y, n]) => `${y}: ${n}`).join(' · ')} hechos. ${estado.delitos.tipo}; ${estado.delitos.franja}. Años de concentración alta: ${altos.join(', ') || 'ninguno'}. La celda puede cruzar el círculo; los conteos por radio usan cada registro.`;
  }
  return `${String(p.tooltip || p.name || '').split(' · ').join('. ')}.`.replace(/\.\.$/, '.');
}

function marcarHover(nombre, origen) {
  if (estado.hover === nombre) return;
  if (estado.hover && mapa?.getSource('barrios')) mapa.setFeatureState({ source: 'barrios', id: estado.hover }, { hover: false });
  estado.hover = nombre;
  if (nombre && mapa?.getSource('barrios')) mapa.setFeatureState({ source: 'barrios', id: nombre }, { hover: true });
  if (origen === 'mapa') {
    document.querySelectorAll('.fila.resaltada').forEach((fila) => fila.classList.remove('resaltada'));
    if (nombre) document.querySelector(`.fila[data-barrio="${CSS.escape(nombre)}"]`)?.classList.add('resaltada');
  }
}

function pintarCoropletas() {
  if (!mapa?.getSource('barrios')) return;
  const { valores } = escalaBarrios();
  for (const b of estado.barrios) mapa.setFeatureState({ source: 'barrios', id: b.barrio }, { r: valores.get(b.barrio) || 0 });
  mapa.setPaintProperty('barrios-relleno', 'fill-opacity',
    estado.seleccionado ? ['case', ['boolean', ['feature-state', 'sel'], false], 0, 0.28] : 0.62);
}

function limites(nombre) {
  const feature = estado.formas.features.find((f) => f.properties.barrio === nombre);
  const puntos = feature.geometry.coordinates.flatMap((poligono) => poligono[0]);
  const lons = puntos.map((p) => p[0]);
  const lats = puntos.map((p) => p[1]);
  return [[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]];
}

function limitesCiudad() {
  const puntos = estado.formas.features.flatMap((f) => f.geometry.coordinates.flatMap((poligono) => poligono[0]));
  const lons = puntos.map((p) => p[0]);
  const lats = puntos.map((p) => p[1]);
  return [[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]];
}

// Lo que tapa el mapa: la barra de filtros arriba, la hoja a la izquierda (abajo en celular) y las capas abajo.
function margenesLibres() {
  const alto = mapa.getContainer().clientHeight;
  const barra = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--barra-real')) || 60;
  const hoja = document.querySelector('#panel')?.getBoundingClientRect();
  const controles = document.querySelector('.mapa-arriba')?.getBoundingClientRect().height || 44;
  const top = Math.min(barra + 30, alto * 0.35);
  if (celular()) {
    return { top, bottom: Math.max(24, Math.min(alto - top - 80, Math.round(alto - (hoja?.top ?? alto * 0.72)) + controles + 24)), left: 24, right: 24 };
  }
  return { top, bottom: Math.max(24, Math.min(alto - top - 80, controles + 32)), left: Math.round((hoja?.right ?? 460) + 24), right: 70 };
}

function encuadrar(nombre, inmediato = false) {
  if (!estado.formas || !mapa) return;
  const duracion = reducido || inmediato ? 0 : 700;
  mapa.fitBounds(nombre ? limites(nombre) : limitesCiudad(), { padding: margenesLibres(), duration: duracion });
}

function encuadrarPin(pin) {
  if (!mapa) return;
  const dlat = 1100 / 111320;
  const dlon = dlat / Math.cos(pin.lat * Math.PI / 180);
  mapa.fitBounds([[pin.lon - dlon, pin.lat - dlat], [pin.lon + dlon, pin.lat + dlat]], {
    padding: margenesLibres(), duration: reducido ? 0 : 500,
  });
}

/* Capas del barrio elegido */

/* Mandar un GeoJSON al mapa obliga a MapLibre a volver a cortarlo en teselas en su worker: con los garajes de toda la
   ciudad o las rampas son cientos de miles de vértices. Antes, prender una capa reenviaba todas las demás; ahora solo
   se manda la fuente cuyo contenido cambió (mismo objeto = mismos datos). */
const datosFuente = new Map();
let ultimoUmbralRuido = null;
function ponerDatos(id, datos) {
  const fuente = mapa?.getSource(id);
  if (!fuente || datosFuente.get(id) === datos) return;
  datosFuente.set(id, datos);
  fuente.setData(datos);
}

let inmuebleMarcado = null;
function puntoInmueble({ lon, lat }) {
  if (inmuebleMarcado?.lon !== lon || inmuebleMarcado?.lat !== lat) {
    inmuebleMarcado = { lon, lat, datos: { type: 'FeatureCollection', features: [{ type: 'Feature',
      geometry: { type: 'Point', coordinates: [lon, lat] }, properties: {} }] } };
  }
  return inmuebleMarcado.datos;
}

function claveCapa(clave) {
  // Los garajes cubren toda la ciudad: se piden una vez, sin importar el barrio.
  return [CAPAS_CIUDAD.has(clave) ? 'CABA' : estado.seleccionado, clave, clave === 'escuelas' ? estado.nivel : '', clave === 'ruido' ? estado.ruido : ''].join('|');
}

async function actualizarCapas() {
  const barrio = estado.seleccionado;
  const fijas = CAPAS_MAPA.map((c) => c.clave);
  if (!barrio) {
    fijas.concat('delitos', 'radios', 'inmueble', 'colectivo').forEach((id) => ponerDatos(id, VACIO));
    estado.colectivo = null;
    renderControles();
    renderLeyenda();
    return;
  }
  const faltan = fijas.filter((c) => estado.capas.has(c) && !estado.capasDatos[claveCapa(c)]);
  try {
    if (faltan.length) {
      const pedido = new URLSearchParams({ barrio, nivel: estado.nivel, ruido: estado.ruido });
      faltan.forEach((c) => pedido.append('capas', c));
      const respuesta = await api(`/api/mapa/capas?${pedido}`);
      if (barrio !== estado.seleccionado) return;
      faltan.forEach((c) => { estado.capasDatos[claveCapa(c)] = respuesta[c]; });
    }
    if (estado.capas.has('delitos') && !await cargarDelitos()) return;
  } catch (error) {
    mostrarAvisoMapa(`No se pudieron cargar las capas del mapa. ${error.message}`, 'capas');
  }
  if (barrio !== estado.seleccionado) return;
  for (const c of fijas) ponerDatos(c, estado.capas.has(c) ? estado.capasDatos[claveCapa(c)] || VACIO : VACIO);
  const umbralRuido = estado.ruido === 'diurno' ? 70 : 65;
  if (mapa?.getLayer('ruido') && umbralRuido !== ultimoUmbralRuido) {
    ultimoUmbralRuido = umbralRuido;
    mapa.setFilter('ruido', ['>=', ['get', 'tipico'], umbralRuido]);
  }
  const delitos = estado.capas.has('delitos') && estado.delitosDatos?.disponible ? estado.delitosDatos.celdas : VACIO;
  ponerDatos('delitos', delitos);
  const d = estado.capas.has('delitos') && estado.delitosDatos?.disponible ? estado.delitosDatos : null;
  ponerDatos('radios', d?.radios || VACIO);
  ponerDatos('inmueble', d?.inmueble ? puntoInmueble(d.inmueble) : VACIO);
  renderControles();
  renderLeyenda();
  renderPanel();
}

async function cargarDelitos() {
  const secuencia = ++estado.pedidoDelitos;
  const pedido = new URLSearchParams({ barrio: estado.seleccionado, modo: estado.modo, operacion: estado.operacion });
  for (const clave of ['tipo', 'franja', 'radio', 'inmueble']) if (estado.delitos[clave]) pedido.set(clave, estado.delitos[clave]);
  if (estado.delitos.anio && estado.delitos.anio !== 'persistencia') pedido.set('anio', estado.delitos.anio);
  const datos = await api(`/api/delitos/concentracion?${pedido}`);
  if (secuencia !== estado.pedidoDelitos) return false;
  if (datos.disponible) {
    if (!estado.delitos.anio) estado.delitos.anio = datos.persistencia.disponible ? 'persistencia' : String(datos.anios.at(-1));
    const persistencia = estado.delitos.anio === 'persistencia';
    for (const f of datos.celdas.features) {
      const p = f.properties;
      p.hechos = persistencia ? p.anios_altos.length : (p.por_anio[estado.delitos.anio] || 0);
      p.paso = persistencia ? Math.min(4, p.hechos) : [5, 10, 20, 50].filter((n) => p.hechos >= n).length;
    }
    datos.celdas.features = datos.celdas.features.filter((f) => persistencia ? f.properties.persistente : f.properties.hechos > 0);
    zonasAltas(datos.celdas, estado.seleccionado, !persistencia);
  }
  estado.delitosDatos = datos;
  return true;
}

// ¿El punto cae dentro del barrio? Ray casting sobre su polígono oficial, con agujeros.
function dentroDelBarrio(nombre) {
  const forma = estado.formas?.features.find((f) => f.properties.barrio === nombre)?.geometry;
  if (!forma) return () => true;
  const poligonos = forma.type === 'Polygon' ? [forma.coordinates] : forma.coordinates;
  const enAnillo = ([x, y], anillo) => {
    let dentro = false;
    for (let a = 0, b = anillo.length - 1; a < anillo.length; b = a++) {
      const [xa, ya] = anillo[a];
      const [xb, yb] = anillo[b];
      if ((ya > y) !== (yb > y) && x < ((xb - xa) * (y - ya)) / (yb - ya) + xa) dentro = !dentro;
    }
    return dentro;
  };
  return (punto) => poligonos.some(([exterior, ...agujeros]) => enAnillo(punto, exterior) && !agujeros.some((h) => enAnillo(punto, h)));
}

/* Celdas de delitos → punto en su centro, solo dentro del barrio. Con `soloAltas`, se queda con el 20 % de las celdas
   con más hechos; en la vista de persistencia ya vienen solo las que se repiten entre años. */
function zonasAltas(celdas, barrio, soloAltas) {
  const dentro = dentroDelBarrio(barrio);
  const puntos = celdas.features.map((f) => {
    if (f.geometry?.type !== 'Polygon') return f;
    const anillo = f.geometry.coordinates[0];
    const centro = [(anillo[0][0] + anillo[2][0]) / 2, (anillo[0][1] + anillo[2][1]) / 2];
    return { ...f, geometry: { type: 'Point', coordinates: centro } };
  }).filter((f) => !f.geometry || dentro(f.geometry.coordinates));
  if (soloAltas && puntos.length) {
    const valores = puntos.map((f) => f.properties.hechos).sort((a, b) => a - b);
    const corte = valores[Math.floor(0.8 * (valores.length - 1))];
    celdas.corte = corte;
    celdas.features = puntos.filter((f) => f.properties.hechos >= corte);
  } else {
    celdas.features = puntos;
  }
}

function mostrarAvisoMapa(texto, accion, dato = '') {
  $('#mapa-pista').hidden = false;
  $('#mapa-pista').innerHTML = esc(texto) + (accion
    ? ` <button class="boton-texto" type="button" data-reintentar="${accion}" data-dato="${esc(dato)}">Probar de nuevo</button>` : '');
}

export { abrirPin, actualizarCapas, avisosEnMapa, claveCapa, claveUbicacion, encuadrar, encuadrarPin, mapa, marcarHover, marcarMiUbicacion, margenesLibres, mostrarAvisoMapa, pintarAvisos, pintarCoropletas, ponerDatos, popup, popupAviso, precargarMapa, prepararMapa };
