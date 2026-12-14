const VACIO ={ type: 'FeatureCollection', features: [] };
const reducido = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const celular = () => window.matchMedia('(max-width: 820px)').matches;

const numero = new Intl.NumberFormat('es-AR');

// Cuándo se vio el aviso por última vez en su fuente. Los vigentes que no se ven hace semanas no llegan: la API los
// deja afuera contando desde la última captura (DIAS_SIN_VER en store.py).
function textoVisto(fecha) {
  const momento = Date.parse(fecha || '');
  if (Number.isNaN(momento)) return '';
  const dias = Math.max(0, Math.floor((Date.now() - momento) / 86400000));
  return dias === 0 ? 'Visto hoy' : dias === 1 ? 'Visto ayer' : `Visto hace ${dias} días`;
}

const decimal = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 1 });
const dinero = (valor, moneda) => (valor == null ? '—' : `${moneda} ${numero.format(valor)}`);
const plural = (n, uno, varios) => (n === 1 ? uno : varios);
const enumerar = (items) => (items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} y ${items.at(-1)}`);
const porcentaje = (v) => (v == null ? null : Math.round(v * 100));
const mes = (periodo) => {
  const [anio, numeroMes] = periodo.split('-').map(Number);
  return new Intl.DateTimeFormat('es-AR', { month: 'long', year: 'numeric' }).format(new Date(anio, numeroMes - 1, 1));
};
const esc = (texto) => String(texto ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const $ = (selector) => document.querySelector(selector);

/* «Dónde comer»: datos de Google consultados a pedido. No se guardan ni se dibujan en el mapa. */
const TIPOS_LUGAR = [['restaurantes', 'Restaurantes'], ['cafes', 'Cafés'], ['bares', 'Bares']];
const MIN_RESENAS = 200;
const MIN_RESENAS_BAJO = 50;
const LUGARES_VISIBLES = 5;

function lugaresIniciales(tipo) {
  return { tipo, fase: 'inicial', datos: null, minResenas: MIN_RESENAS, todos: false, pedido: 0, mensaje: '' };
}

function enteroDe(texto) {
  const valor = parseInt(String(texto).replace(/\D/g, ''), 10);
  return Number.isFinite(valor) && valor > 0 ? valor : null;
}

export { $, LUGARES_VISIBLES, MIN_RESENAS, MIN_RESENAS_BAJO, TIPOS_LUGAR, VACIO, celular, decimal, dinero, enteroDe, enumerar, esc, lugaresIniciales, numero, plural, porcentaje, reducido, textoVisto };
