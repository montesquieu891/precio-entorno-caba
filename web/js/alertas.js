import { api, avisar, bloqueError } from './api.js';
import { NECESIDADES, PREFERENCIAS } from './datos.js';
import { estado } from './estado.js';
import { renderLugarFijo, renderNecesidades } from './filtros.js';
import { $, dinero, enumerar, esc, plural } from './formato.js';
import { nivelInteres } from './precios.js';
import { recargar, seleccionar, sincronizarControles } from './vista.js';

// Los filtros que guarda la alerta, dichos como se ven en la barra.
// Una alerta puede seguir hasta 5 barrios: el abierto y los que se sumen. El Actor y la planilla los reciben en
// el mismo campo, separados por coma (contrato.official_neighborhoods).
const MAX_BARRIOS_ALERTA = 5;

function candidatosAlerta(barrio) {
  const parecidos = estado.parecidos.barrio === barrio ? (estado.parecidos.datos || []).map((x) => x.barrio) : [];
  return [...new Set([...estado.comparando, ...parecidos])].filter((n) => n !== barrio).slice(0, 6);
}

function barriosAlerta() {
  return [estado.seleccionado, ...[...estado.alertaExtra].filter((n) => n !== estado.seleccionado)]
    .filter(Boolean).slice(0, MAX_BARRIOS_ALERTA);
}

const textoBarriosAlerta = () => enumerar(barriosAlerta());

function renderBarriosAlerta(barrio) {
  const candidatos = candidatosAlerta(barrio);
  if (!candidatos.length) return '';
  const lleno = barriosAlerta().length >= MAX_BARRIOS_ALERTA;
  return `<fieldset class="alerta-barrios"><legend>Sumá barrios a la misma alerta</legend>
      ${candidatos.map((n) => {
        const marcado = estado.alertaExtra.has(n);
        return `<label><input type="checkbox" data-alerta-barrio="${esc(n)}"${marcado ? ' checked' : ''}${
          !marcado && lleno ? ' disabled' : ''}> ${esc(n)}</label>`;
      }).join('')}
      <p class="fuente">Los que estás comparando y los parecidos por su entorno. Hasta ${MAX_BARRIOS_ALERTA} barrios en total:
        los avisos nuevos de todos llegan juntos, en un solo correo.</p>
    </fieldset>`;
}

// Marcar un barrio no redibuja la ficha (se perdería el mail a medio escribir): se actualizan los textos y las casillas.
function cambiarBarrioAlerta(casilla) {
  const nombre = casilla.dataset.alertaBarrio;
  if (casilla.checked && barriosAlerta().length < MAX_BARRIOS_ALERTA) estado.alertaExtra.add(nombre);
  else { estado.alertaExtra.delete(nombre); casilla.checked = false; }
  document.querySelectorAll('.alerta-barrios-texto').forEach((n) => { n.textContent = textoBarriosAlerta(); });
  const lleno = barriosAlerta().length >= MAX_BARRIOS_ALERTA;
  document.querySelectorAll('[data-alerta-barrio]').forEach((c) => { c.disabled = !c.checked && lleno; });
}

function textoBusquedaAlerta() {
  const ambientes = `${estado.ambientes} ${plural(estado.ambientes, 'ambiente', 'ambientes')}${estado.ambientesOMas ? ' o más' : ''}`;
  return `hasta ${dinero(estado.presupuesto, estado.moneda)}, desde ${estado.superficie} m², ${ambientes}`;
}

// La alerta queda guardada por operación y por datos de trabajo: se dice cuál, para encontrarla después en Mis alertas.
function contextoAlerta() {
  return `${estado.operacion === 'venta' ? 'compra' : 'alquiler'}, ${estado.modo === 'demo' ? 'datos de ejemplo' : 'datos reales'}`;
}

function actualizarAlerta() {
  const campoMail = $('#mail-alerta');
  const boton = $('#crear-alerta');
  if (!campoMail || !boton || boton.getAttribute('aria-busy') === 'true') return;
  const conMail = Boolean(campoMail.value.trim());
  const acepta = $('#consentimiento-alerta')?.checked;
  $('#consentimiento-campo').hidden = !conMail;
  boton.disabled = conMail && !acepta;
}

// Alertas guardadas en el navegador. La web publicada (`busquedas: 'navegador'` en /api/estado) no guarda búsquedas en
// el servidor: una instancia la comparten todos los visitantes y se recicla sola (TECH-DEBT D5). Cada alerta lleva
// su modo, su operación y `desde`: los avisos que ya estaban cuando se creó no cuentan. El servidor solo calcula los
// avisos que encajan. El correo no depende de esto: lo manda Make desde su propia hoja.
const CLAVE_BUSQUEDAS = 'precio-entorno-busquedas';
const GUARDADAS_POR_PEDIDO = 50; // lo que acepta /api/busquedas/coincidencias de una vez
const FILTROS_ALERTA = ['modo', 'operacion', 'barrio', 'presupuesto', 'superficie', 'ambientes', 'moneda', 'ambientes_o_mas'];

function busquedasEnNavegador() {
  return estado.info?.busquedas === 'navegador';
}

function leerBusquedasLocales() {
  try {
    const lista = JSON.parse(localStorage.getItem(CLAVE_BUSQUEDAS));
    return Array.isArray(lista) ? lista : [];
  } catch { return []; }
}

function escribirBusquedasLocales(lista) {
  try {
    localStorage.setItem(CLAVE_BUSQUEDAS, JSON.stringify(lista));
  } catch {
    throw new Error('Este navegador no deja guardar datos (por ejemplo, en una ventana privada).');
  }
}

function mismosFiltros(a, b) {
  return FILTROS_ALERTA.every((clave) => a[clave] === b[clave]);
}

// Lo que te importa, para guardar con la búsqueda y recuperarlo al abrirla. El lugar fijo no viaja:
// queda solo en las preferencias de este navegador.
function perfilActual() {
  return { necesidades: [...estado.necesidades], prefs: [...estado.prefs], apagadas: [...estado.apagadas] };
}

// Devuelve la lista con la búsqueda agregada y si era nueva. Una repetida (mismos filtros, modo y operación) no se
// suma, pero se queda con el perfil nuevo: es lo último que la persona marcó.
function agregarBusquedaLocal(lista, busqueda, ahora = new Date()) {
  if (lista.some((b) => mismosFiltros(b, busqueda))) {
    const actualizada = lista.map((b) => (mismosFiltros(b, busqueda) && busqueda.perfil ? { ...b, perfil: busqueda.perfil } : b));
    return { lista: actualizada, creada: false };
  }
  const id = `${ahora.getTime().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
  return { lista: [...lista, { ...busqueda, id, desde: ahora.toISOString() }], creada: true };
}

// Lo que se manda a /api/busquedas/coincidencias: las del modo y la operación, las más nuevas primero si son muchas.
function busquedasParaPedir(lista, modo, operacion) {
  return busquedasDelContexto(lista, modo, operacion).map(sinContexto);
}

function busquedasDelContexto(lista, modo, operacion) {
  return lista.filter((b) => b.modo === modo && b.operacion === operacion).slice(-GUARDADAS_POR_PEDIDO);
}

// El perfil no se manda: el servidor compara solo barrio, precio, superficie y ambientes.
function sinContexto({ modo: _m, operacion: _o, perfil: _p, ...busqueda }) {
  return busqueda;
}

function guardarEnNavegador() {
  const { lista, creada } = agregarBusquedaLocal(leerBusquedasLocales(), {
    modo: estado.modo, operacion: estado.operacion, barrio: barriosAlerta().join(', '), presupuesto: estado.presupuesto,
    superficie: estado.superficie, ambientes: estado.ambientes, moneda: estado.moneda,
    ambientes_o_mas: Boolean(estado.ambientesOMas), perfil: perfilActual(),
  });
  escribirBusquedasLocales(lista);
  return creada;
}

function cargarAlertas() {
  const params = new URLSearchParams({ modo: estado.modo, operacion: estado.operacion });
  if (!busquedasEnNavegador()) return api(`/api/busquedas?${params}`);
  const busquedas = busquedasParaPedir(leerBusquedasLocales(), estado.modo, estado.operacion);
  if (!busquedas.length) return Promise.resolve({ busquedas: [], alertas: [] });
  return api(`/api/busquedas/coincidencias?${params}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ busquedas }),
  });
}

async function crearAlerta(boton) {
  if (boton.disabled || boton.getAttribute('aria-busy') === 'true') return;
  const salida = $('#estado-alerta');
  const campoMail = $('#mail-alerta');
  const email = campoMail ? campoMail.value.trim() : '';
  if (campoMail && email && !campoMail.checkValidity()) {
    salida.className = 'estado error';
    salida.textContent = 'Revisá el mail: tiene que ser una dirección como nombre@dominio.com.';
    campoMail.setAttribute('aria-invalid', 'true');
    campoMail.focus();
    return;
  }
  const consentimiento = Boolean(email && $('#consentimiento-alerta')?.checked);
  if (email && !consentimiento) return; // el botón ya está deshabilitado; por si llega un clic igual
  // Anotarse en la primera tanda necesita el mail: es la única forma de escribirle cuando abra.
  const interes = estado.interes && campoMail ? estado.interes : '';
  if (interes && !email) {
    salida.className = 'estado error';
    salida.textContent = 'Para anotarte en la primera tanda, dejá tu mail. Si no, borrá la anotación con «No anotarme».';
    campoMail.setAttribute('aria-invalid', 'true');
    campoMail.focus();
    return;
  }
  const textoBoton = boton.textContent;
  boton.disabled = true;
  boton.setAttribute('aria-busy', 'true');
  boton.textContent = 'Creando alerta…';
  salida.className = 'estado';
  salida.textContent = '';
  try {
    const respuesta = await api(`/api/busquedas?${new URLSearchParams({ modo: estado.modo, operacion: estado.operacion })}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ barrio: barriosAlerta().join(', '), presupuesto: estado.presupuesto,
        superficie: estado.superficie, ambientes: estado.ambientes, moneda: estado.moneda,
        ambientes_o_mas: estado.ambientesOMas,
        ...(email ? { email, consentimiento } : {}), ...(interes ? { interes } : {}) }),
    });
    const { correo } = respuesta;
    const creada = busquedasEnNavegador() ? guardarEnNavegador() : respuesta.creada;
    const barrio = esc(textoBarriosAlerta());
    const anotado = interes && correo && correo.enviado
      ? ` Quedaste anotado en la primera tanda de «${esc(nivelInteres().nombre)}»: te escribimos cuando abra.` : '';
    const local = creada
      ? `Búsqueda guardada. Alerta creada para ${barrio}: ${contextoAlerta()}. Cuando entre un aviso nuevo que encaje, aparece en Mis alertas.`
      : `Ya tenías una alerta para ${barrio} con estos mismos filtros (${contextoAlerta()}).`;
    salida.className = correo && !correo.enviado ? 'estado error' : 'estado ok';
    salida.innerHTML = `${!correo ? local
      : correo.enviado && correo.confirmar
        ? `${local} Te mandamos un correo a ${esc(email)}: confirmá la alerta desde el enlace para empezar a recibir avisos.${anotado}`
      : correo.enviado ? `${local} También te vamos a escribir a ${esc(email)}.${anotado}`
        : `${local} No se activó el aviso por correo: ${esc(correo.motivo)}`}
      <button class="boton-texto" type="button" data-ver-alertas>Ver mis alertas</button>`;
    salida.scrollIntoView({ block: 'nearest' });
    if (correo && correo.enviado) {
      campoMail.value = '';
      $('#consentimiento-alerta').checked = false;
      if (anotado) {
        estado.interes = '';
        $('.interes-tanda')?.remove();
      }
    }
  } catch (error) {
    salida.className = 'estado error';
    salida.textContent = `No se creó la alerta: ${error.message}`;
    salida.scrollIntoView({ block: 'nearest' });
  } finally {
    boton.removeAttribute('aria-busy');
    boton.textContent = textoBoton;
    boton.disabled = false;
    actualizarAlerta();
  }
}

// Quitar una alerta: la fila ofrece «Deshacer» unos segundos y recién entonces se borra en el servidor. No hace
// falta una confirmación «¿Estás seguro?», y el esquema de la base no cambia. Al cerrar el diálogo o la página,
// lo pendiente se confirma.
const QUITAR_MS = 8000;
const quitando = new Map(); // id → { timer, modo, operacion }

function filasDeBusqueda(id) {
  return document.querySelectorAll(`#alertas-contenido tr[data-busqueda="${CSS.escape(id)}"]`);
}

function quitarBusqueda(boton) {
  const id = boton.dataset.quitarBusqueda;
  if (quitando.has(id)) return;
  const fila = boton.closest('tr');
  filasDeBusqueda(id).forEach((tr) => { tr.hidden = true; });
  fila.insertAdjacentHTML('afterend', `<tr class="fila-quitada" data-quitada="${esc(id)}"><td colspan="5">
    Quitaste la alerta de ${esc(boton.dataset.nombre)}.
    <button class="boton-texto" type="button" data-deshacer-quitar="${esc(id)}">Deshacer</button></td></tr>`);
  document.querySelector(`[data-deshacer-quitar="${CSS.escape(id)}"]`).focus();
  quitando.set(id, { modo: estado.modo, operacion: estado.operacion, navegador: busquedasEnNavegador(),
    timer: setTimeout(() => confirmarQuitar(id), QUITAR_MS) });
}

function deshacerQuitar(id) {
  const pendiente = quitando.get(id);
  if (!pendiente) return;
  clearTimeout(pendiente.timer);
  quitando.delete(id);
  filasDeBusqueda(id).forEach((tr) => { tr.hidden = false; });
  document.querySelector(`[data-quitada="${CSS.escape(id)}"]`)?.remove();
  document.querySelector(`[data-quitar-busqueda="${CSS.escape(id)}"]`)?.focus();
}

async function confirmarQuitar(id, alSalir = false) {
  const pendiente = quitando.get(id);
  if (!pendiente) return;
  clearTimeout(pendiente.timer);
  quitando.delete(id);
  if (pendiente.navegador) {
    try {
      escribirBusquedasLocales(leerBusquedasLocales().filter((b) => b.id !== id));
    } catch { /* sin almacenamiento no había nada guardado */ }
    marcarQuitada(id);
    return;
  }
  const ruta = `/api/busquedas/${encodeURIComponent(id)}?${new URLSearchParams({ modo: pendiente.modo, operacion: pendiente.operacion })}`;
  if (alSalir) { fetch(ruta, { method: 'DELETE', keepalive: true }); return; }
  const respuesta = await fetch(ruta, { method: 'DELETE' }).catch(() => null);
  if (respuesta?.ok || respuesta?.status === 404) { // 404: ya la habían quitado, por ejemplo en otra pestaña
    marcarQuitada(id);
    return;
  }
  const aviso = document.querySelector(`[data-quitada="${CSS.escape(id)}"] td`);
  // No se pudo: la alerta vuelve a su lugar, con su botón «Quitar» para intentar otra vez.
  filasDeBusqueda(id).forEach((tr) => { tr.hidden = false; });
  if (aviso) {
    aviso.parentElement.classList.add('fila-error');
    aviso.textContent = respuesta ? 'No se pudo quitar la alerta: Lüga tuvo un problema de su lado. Probá de nuevo en un momento.'
      : 'No se pudo quitar la alerta: no hay conexión con Lüga. Revisá tu conexión y probá de nuevo.';
  }
}

function marcarQuitada(id) {
  filasDeBusqueda(id).forEach((tr) => tr.remove());
  const aviso = document.querySelector(`[data-quitada="${CSS.escape(id)}"] td`);
  if (aviso) aviso.textContent = 'Alerta quitada.';
}

let busquedasAbiertas = new Map(); // id → búsqueda de «Mis alertas», con su perfil si se guardó en este navegador

function textoPerfil(perfil) {
  const nombres = NECESIDADES.filter((n) => perfil?.necesidades?.includes(n.clave)).map((n) => n.nombre);
  return nombres.length ? `<small class="perfil-busqueda">Te importaba: ${esc(enumerar(nombres))}</small>` : '';
}

// Vuelve a los filtros de una búsqueda guardada y, si lo tiene, a su perfil. No cambia el modo ni la operación:
// «Mis alertas» ya muestra solo las del contexto actual.
function aplicarBusquedaGuardada(b) {
  estado.presupuesto = b.presupuesto;
  estado.moneda = b.moneda;
  estado.superficie = b.superficie;
  estado.ambientes = b.ambientes;
  estado.ambientesOMas = Boolean(b.ambientes_o_mas);
  if (!b.perfil) return;
  const validas = (lista, claves) => (Array.isArray(lista) ? lista.filter((c) => claves.includes(c)) : []);
  const capas = PREFERENCIAS.map((p) => p.clave);
  estado.necesidades = new Set(validas(b.perfil.necesidades, NECESIDADES.map((n) => n.clave)));
  estado.prefs = new Set(validas(b.perfil.prefs, capas));
  estado.apagadas = new Set(validas(b.perfil.apagadas, capas));
}

function abrirBusqueda(id) {
  const b = busquedasAbiertas.get(id);
  if (!b) return;
  aplicarBusquedaGuardada(b);
  $('#dialogo-alertas').close();
  renderNecesidades();
  sincronizarControles();
  renderLugarFijo();
  recargar();
  const [primero] = String(b.barrio).split(',').map((n) => n.trim());
  seleccionar(primero);
  avisar(b.perfil ? `Abriste ${primero} con los filtros y lo que te importaba en esa alerta.`
    : `Abriste ${primero} con los filtros de esa alerta.`);
}

async function abrirAlertas() {
  const dialogo = $('#dialogo-alertas');
  const contenido = $('#alertas-contenido');
  contenido.innerHTML = '<p class="nota">Cargando…</p>';
  if (!dialogo.open) dialogo.showModal();
  try {
    const { busquedas, alertas } = await cargarAlertas();
    const contexto = `${estado.operacion === 'venta' ? 'Compra' : 'Alquiler'} con ${estado.modo === 'demo' ? 'datos de ejemplo' : 'datos reales'}.`
      + (busquedasEnNavegador() ? ' Tus alertas se guardan en este navegador: en otro dispositivo no aparecen.' : '');
    if (!busquedas.length) {
      contenido.innerHTML = `<p class="nota">${contexto} Todavía no creaste alertas. Elegí un barrio y tocá Crear alerta.</p>`;
      return;
    }
    const locales = new Map(leerBusquedasLocales().map((b) => [b.id, b]));
    busquedasAbiertas = new Map(busquedas.map((b) => [String(b.id), { ...b, perfil: locales.get(b.id)?.perfil }]));
    contenido.innerHTML = `<p class="nota">${contexto}</p>
      <h3>Alertas creadas</h3>
      <table class="tabla"><thead><tr><th>Barrio</th><th>Hasta</th><th>Desde</th><th><abbr title="Ambientes">Amb.</abbr></th><th><span hidden>Acciones</span></th></tr></thead><tbody>
      ${busquedas.map((b) => `<tr data-busqueda="${esc(b.id)}"><td>${esc(b.barrio)}${textoPerfil(busquedasAbiertas.get(String(b.id)).perfil)}</td>
        <td>${dinero(b.presupuesto, b.moneda)}</td>
        <td>${b.superficie} m²</td><td>${b.ambientes}${b.ambientes_o_mas ? ' o más' : ''}</td>
        <td class="acciones-busqueda"><button class="boton-texto" type="button" data-abrir-busqueda="${esc(b.id)}"
          aria-label="Abrir ${esc(b.barrio)} con esta búsqueda">Abrir</button>
          <button class="boton-texto" type="button" data-quitar-busqueda="${esc(b.id)}" data-nombre="${esc(b.barrio)}"
          aria-label="Quitar la alerta de ${esc(b.barrio)}">Quitar</button></td></tr>`).join('')}</tbody></table>
      ${estado.modo === 'real' ? '<p class="fuente">Quitar una alerta no da de baja los correos: para eso está el enlace que trae cada correo.</p>' : ''}
      <h3>Avisos nuevos que encajan</h3>
      ${alertas.length ? `<table class="tabla"><thead><tr><th>Barrio</th><th>Precio publicado</th><th>Cubierta</th><th>Amb.</th><th></th></tr></thead><tbody>
      ${alertas.map((a) => `<tr data-busqueda="${esc(a.busqueda)}"><td>${esc(a.barrio)}</td><td>${dinero(a.precio, a.moneda)}</td><td>${a.superficie} m²</td>
        <td>${a.ambientes}</td><td>${{ baja: 'Ya no está publicado', reservado: 'Reservado' }[a.estado]
          ?? (a.enlace ? `<a href="${esc(a.enlace)}" target="_blank" rel="noopener">Ver aviso</a>` : 'Ejemplo')}</td></tr>`).join('')}
      </tbody></table>` : '<p class="nota">Todavía no entró ningún aviso nuevo que encaje. Los avisos que ya estaban cuando creaste la alerta no cuentan.</p>'}`;
  } catch (error) {
    contenido.innerHTML = bloqueError(`No se pudieron cargar tus alertas. ${error.message}`, 'alertas');
  }
}

export { abrirAlertas, abrirBusqueda, actualizarAlerta, busquedasEnNavegador, cambiarBarrioAlerta, confirmarQuitar, contextoAlerta, crearAlerta, deshacerQuitar, quitando, quitarBusqueda, renderBarriosAlerta, textoBarriosAlerta, textoBusquedaAlerta };
