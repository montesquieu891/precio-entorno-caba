import { $, esc } from './formato.js';

// Nombres de los campos que la API puede rechazar, para decir cuál revisar.
const CAMPOS_API = { presupuesto: 'el presupuesto', superficie: 'la superficie', ambientes: 'los ambientes',
  moneda: 'la moneda', email: 'el mail', barrio: 'el barrio', texto: 'la descripción' };

// Traduce un fallo a un mensaje que dice qué pasó y qué hacer. El detalle técnico queda en la consola, no en pantalla.
function mensajeDeError(status, cuerpo) {
  const detalle = cuerpo?.detail;
  if (Array.isArray(detalle)) { // validación de FastAPI, en inglés: se nombra el campo y nada más
    const campo = CAMPOS_API[detalle[0]?.loc?.at(-1)];
    return campo ? `Revisá ${campo}: el valor no es válido.` : 'Revisá los filtros: hay un valor que no es válido.';
  }
  if (typeof detalle === 'string' && detalle && !/python -m/.test(detalle)) return detalle;
  if (status === 503) return 'Una parte de los datos todavía no está lista. Probá de nuevo en un rato.';
  if (status >= 500) return 'Lüga tuvo un problema de su lado. Probá de nuevo en un momento.';
  return 'No se pudo completar el pedido. Probá de nuevo.';
}

async function api(ruta, opciones) {
  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    console.error('Sin respuesta de la API', ruta, error);
    throw new Error('No hay conexión con Lüga. Revisá tu conexión y probá de nuevo.');
  }
  if (!respuesta.ok) {
    let cuerpo = null;
    try { cuerpo = await respuesta.json(); } catch { /* sin cuerpo */ }
    console.error('Error de la API', ruta, respuesta.status, cuerpo);
    throw new Error(mensajeDeError(respuesta.status, cuerpo));
  }
  return respuesta.json();
}

// Bloque de error con «Probar de nuevo». `accion` es una clave de REINTENTOS; `dato` viaja con ella.
function bloqueError(mensaje, accion, dato = '') {
  return `<div class="aviso-error" role="alert"><p>${esc(mensaje)}</p>
    <button class="boton-texto" type="button" data-reintentar="${accion}" data-dato="${esc(dato)}">Probar de nuevo</button></div>`;
}

// Aviso breve arriba del mapa, con «Deshacer» opcional. Reemplaza a las confirmaciones «¿Estás seguro?».
let avisoTimer;
function avisar(texto, deshacer) {
  let caja = $('#aviso-flotante');
  if (!caja) {
    caja = document.createElement('div');
    caja.id = 'aviso-flotante';
    caja.className = 'aviso-flotante';
    caja.setAttribute('role', 'status');
    document.body.append(caja);
  }
  caja.innerHTML = `<span>${esc(texto)}</span>${deshacer ? '<button class="boton-texto" type="button">Deshacer</button>' : ''}`;
  caja.hidden = false;
  caja.querySelector('button')?.addEventListener('click', () => { caja.hidden = true; deshacer(); }, { once: true });
  clearTimeout(avisoTimer);
  avisoTimer = setTimeout(() => { caja.hidden = true; }, deshacer ? 10000 : 6000);
}

/* Textos del entorno */

export { api, avisar, bloqueError };
