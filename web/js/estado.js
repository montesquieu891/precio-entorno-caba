import { NECESIDADES } from './datos.js';
import { enteroDe, lugaresIniciales, numero } from './formato.js';
import { zonaValida } from './geometria.js';

function notaVigencia(info = estado.info) {
  const v = estado.modo === 'real' ? info?.vigencia : null;
  if (!v?.referencia) return '';
  const fecha = new Date(v.referencia).toLocaleDateString('es-AR', { day: 'numeric', month: 'numeric', timeZone: 'America/Argentina/Buenos_Aires' });
  return `Mostramos los avisos vistos en los ${v.dias} días previos a la última captura (${fecha}).`
    + (v.ocultos ? ` En toda la ciudad quedan afuera ${numero.format(v.ocultos)} que no volvimos a ver: pueden haberse vendido o alquilado.` : '');
}

function leerGuardado() {
  try { return JSON.parse(localStorage.getItem('precio-entorno-filtros')) || {}; } catch { return {}; }
}

function lugarValido(l) {
  const ok = l && typeof l.nombre === 'string' && Number.isFinite(l.lon) && Number.isFinite(l.lat)
    && l.lon > -58.6 && l.lon < -58.3 && l.lat > -34.75 && l.lat < -34.5;
  return ok ? { nombre: l.nombre.slice(0, 120), lon: l.lon, lat: l.lat } : null;
}

// La búsqueda en la URL, para compartirla o guardarla como marcador: barrio, operación, presupuesto, superficie,
// ambientes y necesidades. El lugar fijo y la zona dibujada no viajan: son de la persona y quedan en su navegador.
function leerParametrosVista(search) {
  const q = new URLSearchParams(search);
  const v = {};
  if (['venta', 'alquiler'].includes(q.get('operacion'))) v.operacion = q.get('operacion');
  if (q.get('modo') === 'demo') v.modo = 'demo';
  if (v.operacion === 'alquiler' && ['ARS', 'USD'].includes(q.get('moneda'))) v.moneda = q.get('moneda');
  else if (v.operacion) v.moneda = v.operacion === 'venta' ? 'USD' : 'ARS';
  const hasta = enteroDe(q.get('hasta') ?? '');
  const desde = enteroDe(q.get('desde') ?? '');
  if (hasta >= 100) v.presupuesto = hasta; // menos de 100 no es un presupuesto en USD ni en ARS
  if (desde && desde <= 1000) v.superficie = desde;
  const amb = /^([1-5])(\+?)$/.exec(q.get('ambientes') || '');
  if (amb) { v.ambientes = Number(amb[1]); v.ambientesOMas = amb[2] === '+'; }
  if (q.has('importa')) {
    v.necesidades = q.get('importa').split(',').filter((c) => NECESIDADES.some((n) => n.clave === c));
  }
  const barrio = (q.get('barrio') || '').trim().slice(0, 80);
  if (barrio) v.barrio = barrio;
  return Object.keys(v).length ? v : null;
}

function parametrosVista() {
  const q = new URLSearchParams();
  if (estado.seleccionado) q.set('barrio', estado.seleccionado);
  q.set('operacion', estado.operacion);
  if (estado.operacion === 'alquiler') q.set('moneda', estado.moneda);
  q.set('hasta', estado.presupuesto);
  q.set('desde', estado.superficie);
  q.set('ambientes', `${estado.ambientes}${estado.ambientesOMas ? '+' : ''}`);
  if (estado.necesidades.size) q.set('importa', [...estado.necesidades].join(','));
  if (estado.modo === 'demo') q.set('modo', 'demo');
  return q;
}

function urlVista() {
  return `${window.location?.pathname || '/'}?${parametrosVista()}`;
}

const guardado = leerGuardado();
const desdeEnlace = leerParametrosVista(window.location?.search || '');
const estado = {
  modo: guardado.modo || 'real',
  operacion: guardado.operacion || 'venta',
  moneda: guardado.moneda || 'USD',
  presupuesto: guardado.presupuesto || 110000,
  superficie: guardado.superficie || 40,
  ambientes: guardado.ambientes || 2,
  ambientesOMas: Boolean(guardado.ambientesOMas),
  verTodos: false,
  prefs: new Set(guardado.prefs || ['subte', 'verdes']),
  necesidades: new Set(guardado.necesidades || []),
  apagadas: new Set(guardado.apagadas || []),
  // { nombre, lon, lat } elegido por la persona. Solo en localStorage: no se manda en ningún pedido.
  lugarFijo: lugarValido(guardado.lugarFijo),
  eligiendoLugar: false,
  // Zona dibujada en el mapa: [[lon, lat], …]. Solo en localStorage, como el lugar fijo.
  zona: zonaValida(guardado.zona),
  dibujandoZona: null,   // puntos marcados mientras se dibuja; null fuera del dibujo
  cursorZona: null,      // dónde está el mouse mientras se dibuja, para la línea de prueba
  zonaAvisos: [],        // avisos que encajan con la búsqueda y tienen su punto dentro de la zona
  zonaInfo: null,        // { barrios, sinUbicacion } de la última carga
  cargandoZona: false,
  errorZona: '',
  verTodosZona: false,
  hospitales: null, // lista para elegir el lugar fijo; se pide una vez, completa
  nivel: guardado.nivel || 'primario',
  ruido: 'diurno',
  delitos: { anio: '', tipo: 'todos', franja: 'todas', radio: '500', inmueble: '' },
  pedidoDelitos: 0,
  info: null,
  barrios: [],
  indiceUnidad: null, // unidad estándar del índice del modelo por barrio (datos reales, en la moneda del modelo)
  comparando: new Set(),
  ordenBarrios: 'avisos',
  formas: null,
  seleccionado: null,
  colectivo: null, // { linea, datos } de la línea de colectivo dibujada en el mapa
  avisos: [],
  capasAbiertas: false,   // el panel de capas muestra solo las encendidas hasta que se pide «Más capas»
  capasTocadas: new Set(), // capas que la persona prendió o apagó: siguen a la vista con el panel plegado
  barriosCargados: false, // hasta la primera respuesta de /api/barrios, la leyenda dice «Cargando»
  cargandoAvisos: null,   // barrio cuyos avisos se están pidiendo: la ficha y el mapa lo avisan
  cercaniaInfo: null,
  pestana: 'entorno',
  eligiendoAlerta: false, // tras «Activar una alerta», el próximo barrio elegido abre su pestaña de alerta
  interes: '', // nivel pago elegido en Precios ('buscar' o 'acompanado'); viaja con el alta por mail
  capas: new Set(),
  capasDatos: {},
  delitosDatos: null,
  hover: null,
  leyendaCerrada: window.matchMedia('(max-width: 820px)').matches,
  leyendaAbierta: false,
  lugares: lugaresIniciales('restaurantes'),
  parecidos: { barrio: null, datos: null, error: '' },
  alertaExtra: new Set(), // barrios sumados a la alerta del barrio abierto (parecidos o en comparación)
};
if (desdeEnlace) {
  const { barrio: _b, necesidades, ...filtros } = desdeEnlace;
  Object.assign(estado, filtros);
  if (necesidades) estado.necesidades = new Set(necesidades);
  if (necesidades?.includes('tranquilo')) { estado.ordenBarrios = 'ruido'; estado.ruido = 'nocturno'; }
}

function guardar() {
  const { modo, operacion, moneda, presupuesto, superficie, ambientes, nivel } = estado;
  try {
    localStorage.setItem('precio-entorno-filtros', JSON.stringify(
      { modo, operacion, moneda, presupuesto, superficie, ambientes, ambientesOMas: estado.ambientesOMas, nivel, prefs: [...estado.prefs],
        zona: estado.zona,
        necesidades: [...estado.necesidades], apagadas: [...estado.apagadas], lugarFijo: estado.lugarFijo }));
  } catch { /* Sin almacenamiento local: los filtros vuelven a los valores iniciales. */ }
  // La URL sigue a los filtros sin sumar entradas al historial: «Atrás» vuelve entre barrios, no entre tecleos.
  if (window.history?.replaceState) window.history.replaceState(window.history.state, '', urlVista());
}

function consulta(extra = {}) {
  const { modo, operacion, presupuesto, superficie, ambientes, moneda } = estado;
  return new URLSearchParams({ modo, operacion, presupuesto, superficie, ambientes, moneda,
    ambientes_o_mas: estado.ambientesOMas, ...extra });
}

export { consulta, desdeEnlace, estado, guardado, guardar, lugarValido, notaVigencia, urlVista };
