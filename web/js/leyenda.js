import { metrosTexto } from './celdas.js';
import { criteriosPines, cumpleNecesidades, escalaBarrios, resumenCumplen, textoNingunoCumple } from './criterios.js';
import { CAPAS, CAPAS_MAPA, COLOR, DELITOS, ESCALA_BARRIOS, NECESIDADES, NOTAS, NOTA_AVISOS, RECREACION, RUIDO, SUBTE, explorador } from './datos.js';
import { estado, guardar } from './estado.js';
import { $, esc, numero, plural, porcentaje } from './formato.js';
import { LUGAR_LEJOS_M, RUIDO_NOCHE_DBA, lugarActivo } from './geometria.js';
import { claveCapa } from './mapa.js';
import { sincronizarControles } from './vista.js';

// Capas al elegir un barrio. Sin el explorador, las de «Lo que me importa», como siempre.
function capasIniciales() {
  return new Set(explorador().capas);
}

/* Prende o apaga una capa desde los chips del mapa. Con el explorador, la decisión se recuerda: prender la suma a
   «Lo que me importa» y apagar una capa sugerida por una necesidad la deja apagada al cambiar de barrio. Delitos
   nunca se recuerda. */
function alternarCapa(clave) {
  const prender = !estado.capas.has(clave);
  if (prender) estado.capas.add(clave); else estado.capas.delete(clave);
  if (!CAPAS_MAPA.some((c) => c.clave === clave)) return;
  if (prender) {
    estado.prefs.add(clave);
    estado.apagadas.delete(clave);
  } else {
    estado.prefs.delete(clave);
    if (NECESIDADES.some((n) => estado.necesidades.has(n.clave) && n.capas.includes(clave))) estado.apagadas.add(clave);
  }
  guardar();
  sincronizarControles();
}

// Punto de color de cada capa en los chips del mapa (el mismo que usa la capa).
const PUNTO_CAPA = { subte: '#02A17A', verdes: '#5E7D4F', escuelas: '#1E2A32', salud: '#00897B', ruido: '#FD8D3C',
  riesgo: '#1E88E5', estacionamiento: '#1671A3', clubes: '#C2410C', gimnasios: '#0F766E', colectivos: '#D81B60',
  ciclovias: '#00838F', ecobici: '#004F56', bibliotecas: '#AD1457', rampas: '#B26B00', recreacion: '#BE123C', delitos: '#55708E',
  universidades: '#6D28D9', trenes: '#37474F' };

function chipCapa(c) {
  return `<button class="chip" type="button" data-capa="${c.clave}" aria-pressed="${estado.capas.has(c.clave)}">`
    + `<i class="chip-punto" style="background:${PUNTO_CAPA[c.clave] || '#55626B'}"></i>${esc(c.nombre)}</button>`;
}

function renderChips() {
  const cantidad = estado.capas.size;
  const herramientas = $('#abrir-mapa');
  if (herramientas) herramientas.textContent = `Filtros y leyenda${estado.seleccionado ? ` (${cantidad})` : ''}`;
  const centrar = $('#centrar-mapa');
  if (centrar) centrar.textContent = estado.seleccionado ? 'Centrar barrio' : 'Ver CABA';
  const resumen = $('#estado-capas');
  if (resumen) resumen.textContent = estado.seleccionado
    ? `${estado.seleccionado} · ${cantidad} ${plural(cantidad, 'capa activada', 'capas activadas')}. Los puntos de los avisos se muestran por separado.`
    : 'Elegí un barrio en la lista o en el mapa para activar sus capas.';
  const resumenMapa = $('#estado-capas-mapa');
  if (resumenMapa) resumenMapa.textContent = estado.seleccionado ? `${estado.seleccionado}: ${cantidad} capas activadas.` : '';
  for (const id of ['capas-preferidas', 'apagar-capas']) {
    const boton = $(`#${id}`);
    if (boton) boton.disabled = !estado.seleccionado;
  }
  $('#capas-fila').hidden = !estado.seleccionado;
  pistaMapa();
  if (!estado.seleccionado) return;
  const todas = CAPAS;
  const visibles = estado.capasAbiertas ? todas : todas.filter((c) => estado.capas.has(c.clave) || estado.capasTocadas.has(c.clave));
  const ocultas = todas.length - visibles.length;
  $('#capas').innerHTML = visibles.map(chipCapa).join('')
    + (estado.capasAbiertas ? '<button class="chip chip-mas" type="button" data-mas-capas aria-expanded="true">Menos capas</button>'
      : ocultas ? `<button class="chip chip-mas" type="button" data-mas-capas aria-expanded="false">Más capas (${ocultas})</button>` : '');
  const ayuda = document.querySelector('.capas-ayuda');
  if (ayuda) ayuda.hidden = !estado.capasAbiertas;
}

// La pista del mapa: invita a elegir un barrio, o avisa mientras se cargan los barrios o los avisos de uno.
function pistaMapa() {
  const pista = $('#mapa-pista');
  if (!pista) return;
  const d = estado.dibujandoZona;
  const texto = d ? (d.length < 3 ? `Tocá el mapa para marcar las esquinas de tu zona (${d.length} de al menos 3).`
    : 'Seguí marcando o tocá el primer punto para cerrar la zona.')
    : !estado.barriosCargados ? 'Cargando barrios y avisos…'
    : estado.seleccionado && estado.cargandoAvisos === estado.seleccionado ? `Cargando los avisos de ${estado.seleccionado}…`
      : estado.seleccionado ? '' : 'Elegí un barrio para ver subte, plazas, ruido y más en el mapa.';
  pista.hidden = !texto;
  pista.textContent = texto;
  pista.classList.toggle('cargando', texto.startsWith('Cargando'));
}

function renderControles() {
  const controlActivo = document.activeElement?.dataset?.control;
  const ruidoActivo = document.activeElement?.dataset?.ruido;
  const partes = [];
  if (estado.seleccionado && estado.capas.has('escuelas')) {
    partes.push(`<label class="control-flotante">Escuelas de nivel
      <select data-control="nivel">${['inicial', 'primario', 'secundario'].map((n) =>
        `<option value="${n}"${n === estado.nivel ? ' selected' : ''}>${n}</option>`).join('')}</select></label>`);
  }
  if (estado.seleccionado && estado.capas.has('ruido')) {
    partes.push(`<div class="control-flotante">Ruido
      <div class="segmentado segmentado-chico" role="radiogroup" aria-label="Momento del día">
        <button type="button" role="radio" data-ruido="diurno" tabindex="${estado.ruido === 'diurno' ? 0 : -1}" aria-checked="${estado.ruido === 'diurno'}">De día</button>
        <button type="button" role="radio" data-ruido="nocturno" tabindex="${estado.ruido === 'nocturno' ? 0 : -1}" aria-checked="${estado.ruido === 'nocturno'}">De noche</button>
      </div></div>`);
  }
  if (estado.seleccionado && estado.capas.has('delitos') && estado.delitosDatos) {
    const d = estado.delitosDatos;
    if (d.disponible) {
      partes.push(`<div class="control-flotante">
        <label>Vista <select data-control="anio">${[['persistencia', 'Persistencia entre años'], ...d.anios.map((y) => [String(y), String(y)])].map(([v, t]) => `<option value="${v}"${v === estado.delitos.anio ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
        <label>Tipo <select data-control="tipo">${[['todos', 'Robos y hurtos'], ['robo', 'Robos · fuerza o violencia'], ['hurto', 'Hurtos · sin violencia']].map(([v, t]) => `<option value="${v}"${v === estado.delitos.tipo ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
        <label>Horario <select data-control="franja">${[['todas', 'Todos los horarios'], ['diurno', 'Día · 06–19:59'], ['nocturno', 'Noche · 20–05:59'], ['sin_dato', 'Sin horario informado']].map(([v, t]) => `<option value="${v}"${v === estado.delitos.franja ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
        ${d.inmueble ? `<label>Radio <select data-control="radio">${[250, 500, 1000].map((r) => `<option value="${r}"${String(r) === estado.delitos.radio ? ' selected' : ''}>${numero.format(r)} m</option>`).join('')}</select></label><button class="boton-texto" type="button" data-quitar-inmueble>Vista general</button>` : ''}
        <p class="fuente">${d.celdas.features.length ? `${d.celdas.features.length} celdas visibles` : estado.delitos.anio === 'persistencia' ? 'Sin celdas persistentes con estos filtros; no implica ausencia de delitos.' : 'Sin registros geolocalizados con estos filtros; no implica ausencia de delitos.'}</p>
      </div>`);
    } else {
      partes.push(`<p class="control-flotante">${esc(d.motivo)}</p>`);
    }
  }
  if (estado.colectivo) {
    partes.push(`<div class="control-flotante">Línea ${esc(estado.colectivo.linea)}
      <button class="boton-texto" type="button" data-quitar-colectivo>Quitar recorrido</button></div>`);
  }
  $('#capa-controles').innerHTML = partes.join('');
  if (controlActivo) $(`[data-control="${controlActivo}"]`)?.focus({ preventScroll: true });
  if (ruidoActivo) $(`[data-ruido="${ruidoActivo}"]`)?.focus({ preventScroll: true });
}

function muestra(color, etiqueta) {
  return `<li><span class="chip-muestra" style="background:${color}"></span>${esc(etiqueta)}</li>`;
}

const muestraLinea = (linea) => muestra(SUBTE[linea] || '#55626B', `Línea ${linea}`);
const muestraRuido = ([v, color]) => muestra(color, v === 80 ? '80 dBA o más' : `${v} a ${v + 5} dBA`);

function renderLeyenda() {
  const leyenda = $('#leyenda');
  if (!estado.seleccionado && !estado.barriosCargados) {
    leyenda.innerHTML = '<p class="nota cargando" role="status">Cargando barrios…</p>';
    return;
  }
  if (estado.seleccionado && estado.cargandoAvisos === estado.seleccionado) {
    leyenda.innerHTML = `<p class="nota cargando" role="status">Cargando los avisos de ${esc(estado.seleccionado)}…</p>`;
    return;
  }
  if (!estado.seleccionado) {
    leyenda.innerHTML = leyendaBarrios();
    return;
  }
  const { bloques, notas } = leyendaAvisos();
  for (const c of CAPAS.filter((capa) => estado.capas.has(capa.clave))) {
    const { bloque, nota } = leyendaCapa(c);
    bloques.push(bloque);
    if (nota) notas.push(nota);
  }
  leyenda.innerHTML = bloques.length
    ? `<details class="leyenda-caja"${estado.leyendaCerrada ? '' : ' open'}><summary>Leyenda · ${esc(estado.seleccionado)}</summary>
      ${bloques.join('')}<details class="leyenda-mas"${estado.leyendaAbierta ? ' open' : ''}><summary>Cómo leer el mapa</summary>
      <ul class="leyenda-notas">${notas.join('')}</ul>
      <button class="boton-texto" type="button" data-fuentes>Ver fuentes</button></details></details>`
    : '<p class="nota">No hay capas de entorno activas. Elegí una para ver sus colores y símbolos.</p>';
  leyenda.querySelector('.leyenda-mas')?.addEventListener('toggle', (e) => { estado.leyendaAbierta = e.target.open; });
  leyenda.querySelector('.leyenda-caja')?.addEventListener('toggle', (e) => {
    if (e.target.classList.contains('leyenda-caja')) estado.leyendaCerrada = !e.target.open;
  });
}

// Leyenda de la vista de todos los barrios: la escala sigue al orden de la lista (avisos, lugar fijo o ruido).
function leyendaBarrios() {
  const maximo = Math.max(0, ...estado.barrios.map((b) => b.coincidencias));
  const escala = escalaBarrios();
  const gradiente = `<div class="gradiente" style="background:linear-gradient(90deg,${ESCALA_BARRIOS[1]},${ESCALA_BARRIOS[2]})"></div>`;
  const sinAvisos = `<ul class="leyenda-items">${muestra(ESCALA_BARRIOS[0], 'Sin avisos que encajen')}</ul>`;
  if (maximo && escala.orden === 'lugar') {
    return `<h3>Cerca de tu lugar fijo</h3>${gradiente}
        <div class="gradiente-extremos"><span>A ${metrosTexto(LUGAR_LEJOS_M)} o más</span><span>En el barrio</span></div>
        <ul class="leyenda-items"><li><span class="chip-muestra chip-lugar-fijo"></span>${esc(lugarActivo().nombre)}</li>
          ${muestra(ESCALA_BARRIOS[0], 'Sin avisos que encajen')}</ul>
        <p class="fuente">Distancia en línea recta desde tu lugar fijo hasta el borde de cada barrio con avisos que encajan. Sigue al orden «Más cerca de tu lugar fijo» de la lista.</p>`;
  }
  if (maximo && escala.orden === 'ruido' && Number.isFinite(escala.min)) {
    return `<h3>Menos ruido de noche</h3>${gradiente}
        <div class="gradiente-extremos"><span>${porcentaje(escala.max)} % ruidoso</span><span>${porcentaje(escala.min)} % ruidoso</span></div>
        ${sinAvisos}
        <p class="fuente">Parte del barrio con ${RUIDO_NOCHE_DBA} dBA o más de noche en la calle (celdas de 100 m). Más oscuro: más tranquilo. Mide la calle, no el interior. Sigue al orden «Menos ruido de noche» de la lista.</p>`;
  }
  return maximo ? `<h3>Avisos que encajan por barrio</h3>
      <div class="gradiente" style="background:linear-gradient(90deg,${ESCALA_BARRIOS[1]},${ESCALA_BARRIOS[2]})"></div>
      <div class="gradiente-extremos"><span>1 aviso</span><span>${maximo} ${plural(maximo, 'aviso', 'avisos')}</span></div>
      <ul class="leyenda-items">${muestra(ESCALA_BARRIOS[0], 'Sin avisos que encajen')}</ul>
      <p class="fuente">Cantidad por barrio oficial con tus filtros actuales. Un tono más oscuro indica más avisos, no un mejor barrio.</p>`
    : '<p class="nota">Ningún barrio tiene avisos que encajen con estos filtros.</p>';
}

// Bloques de la leyenda para los pines de avisos del barrio: punto publicado o aproximado y, si hay necesidades
// elegidas, cuáles cumplen. Sin avisos con punto, no hay bloques.
function leyendaAvisos() {
  const bloques = [];
  const notas = [];
  const conPunto = estado.avisos.filter((a) => a.ubicacion);
  if (!conPunto.length) return { bloques, notas };
  const dibujoPin = (hueco) => `<svg class="muestra-pin" viewBox="0 0 22 30" aria-hidden="true">
      <path d="M11 29 2.85 15.4A9.5 9.5 0 1 1 19.15 15.4Z" fill="${hueco ? '#FFFFFF' : COLOR.aviso}" stroke="${hueco ? COLOR.aviso : '#FFFFFF'}" stroke-width="2"/>
      <circle cx="11" cy="10.5" r="3.5" fill="${hueco ? COLOR.aviso : '#FFFFFF'}"/></svg>`;
  const pin = (hueco, etiqueta) => `<li>${dibujoPin(hueco)}${esc(etiqueta)}</li>`;
  bloques.push(`<h3>Avisos que encajan</h3><ul class="leyenda-items">${pin(false, 'Punto publicado')}${
    conPunto.some((a) => a.ubicacion === 'aproximada') ? pin(true, 'Aproximado') : ''}</ul>`);
  const criterios = criteriosPines();
  if (criterios.length) {
    const cumplen = conPunto.filter((a) => cumpleNecesidades(a)).length;
    const r = resumenCumplen();
    const fuera = r.sinPunto ? `<p class="leyenda-nota"><strong>${r.sinPunto} ${plural(r.sinPunto, 'aviso más cumple', 'avisos más cumplen')}</strong> pero no ${plural(r.sinPunto, 'tiene', 'tienen')} ubicación publicada: ${plural(r.sinPunto, 'está', 'están')} primeros en la pestaña Avisos.</p>`
      : !r.cumplen ? `<p class="leyenda-nota">${esc(textoNingunoCumple())}</p>` : '';
    bloques.push(`<h3>Según lo que necesitás</h3><ul class="leyenda-items">
        <li>${dibujoPin(false)}Fuerte: cumple (${cumplen} de ${conPunto.length} en el mapa)</li>
        <li><span class="pin-atenuado">${dibujoPin(false)}</span>Tenue: no cumple o el aviso no lo dice</li></ul>
        ${fuera}<p class="leyenda-nota">Fuerte si: ${esc(criterios.join('; '))}. No se oculta ningún aviso.</p>`);
  }
  notas.push(`<li><strong>Avisos.</strong> ${esc(NOTA_AVISOS)}</li>`);
  return { bloques, notas };
}

// Bloque y nota de una capa encendida. Una capa sin datos explica por qué; los delitos sin datos no llevan nota.
function leyendaCapa(c) {
  if (c.clave !== 'delitos') {
    const capa = estado.capasDatos[claveCapa(c.clave)];
    if (!capa || capa.disponible === false || capa.features?.length === 0) {
      return { bloque: `<h3>${esc(c.nombre)}</h3><p>${!capa ? 'Datos pendientes de carga.' : capa.disponible === false
        ? 'Capa sin datos disponibles.' : 'Sin elementos registrados en esta capa para la zona consultada.'}</p>`,
      nota: `<li><strong>${esc(c.nombre)}.</strong> ${esc(NOTAS[c.clave])}</li>` };
    }
  } else if (!estado.delitosDatos?.disponible) {
    return { bloque: `<h3>Delitos registrados</h3><p>${esc(estado.delitosDatos?.motivo || 'Datos pendientes de carga.')}</p>`, nota: null };
  }
  const items = (ITEMS_LEYENDA[c.clave] || (() => []))(estado.capasDatos[claveCapa(c.clave)]);
  const titulo = c.clave === 'ruido' ? `Ruido ${estado.ruido === 'diurno' ? 'de día' : 'de noche'}` : c.nombre;
  return { bloque: `<h3>${esc(titulo)}</h3>${items.length ? `<ul class="leyenda-items">${items.join('')}</ul>` : ''}`,
    nota: `<li><strong>${esc(titulo)}.</strong> ${esc(NOTAS[c.clave])}</li>` };
}

// Muestras de la leyenda por capa: reciben los datos cargados de la capa y devuelven los ítems de la lista.
const NOMBRES_PUNTOS = { ciclovias: 'Tramo de ciclovía', ecobici: 'Estación de Ecobici', bibliotecas: 'Biblioteca',
  universidades: 'Sede de universidad o facultad', trenes: 'Estación de tren (listado de 2019)',
  rampas: 'Rampa registrada en obras 2011–2016 (no es un inventario)' };
const itemsPuntos = (clave) => (capa) => {
  if (capa?.features.length) return [muestra(COLOR[clave], NOMBRES_PUNTOS[clave])];
  return capa ? [esc(capa.disponible === false ? 'Capa sin cargar.' : 'Ninguna en esta zona.')] : [];
};
const itemsLugares = (clave, nombre) => (capa) => {
  if (capa?.features.length) return [muestra(COLOR[clave], `${nombre} · ${numero.format(capa.features.length)} en toda la ciudad`)];
  return capa ? [esc(capa.disponible ? 'Sin lugares registrados.' : 'Capa sin cargar.')] : [];
};
const ITEMS_LEYENDA = {
  subte: (capa) => [
    ...[...new Set((capa?.features || []).map((f) => f.properties.line))].sort().map(muestraLinea),
    `<li><span class="chip-muestra chip-ascensor"></span>Con ascensor informado</li>`,
  ],
  verdes: () => [muestra(COLOR.verdes, 'Plaza o parque')],
  escuelas: () => [muestra(COLOR.escuela, `Escuela de nivel ${estado.nivel}`)],
  salud: () => [muestra(COLOR.cesac, 'CeSAC'), muestra(COLOR.hospital, 'Hospital')],
  estacionamiento: (capa) => {
    if (capa?.features.length) return [muestra(COLOR.estacionamiento, `Garaje comercial · ${numero.format(capa.features.length)} en toda la ciudad`)];
    return capa ? [esc(capa.disponible ? 'Sin garajes registrados.' : 'Inventario de garajes sin cargar.')] : [];
  },
  clubes: itemsLugares('clubes', 'Club o polideportivo'),
  gimnasios: itemsLugares('gimnasios', 'Gimnasio'),
  ciclovias: itemsPuntos('ciclovias'),
  ecobici: itemsPuntos('ecobici'),
  bibliotecas: itemsPuntos('bibliotecas'),
  rampas: itemsPuntos('rampas'),
  universidades: itemsPuntos('universidades'),
  trenes: itemsPuntos('trenes'),
  recreacion: (capa) => {
    const tipos = new Set((capa?.features || []).map((f) => f.properties.kind));
    if (tipos.size) return Object.entries(RECREACION).filter(([k]) => tipos.has(k)).map(([, [, uno, color]]) => muestra(color, uno[0].toUpperCase() + uno.slice(1)));
    return capa ? [esc(capa.disponible === false ? 'Capa sin cargar.' : 'Ninguno en esta zona.')] : [];
  },
  colectivos: (capa) => {
    if (capa?.features.length) return [muestra(COLOR.colectivo, `${capa.features.length} ${plural(capa.features.length, 'línea', 'líneas')} · cada color es una línea; tocá una para ver su recorrido completo`)];
    return capa ? [esc(capa.disponible ? 'Ninguna línea en el recorrido cargado.' : 'Recorridos sin cargar.')] : [];
  },
  riesgo: () => [muestra(COLOR.riesgo, 'Área de prevención')],
  ruido: () => {
    const umbral = estado.ruido === 'diurno' ? 70 : 65;
    return [...RUIDO.filter(([v]) => v >= umbral).map(muestraRuido),
      `<li class="leyenda-nota">Solo se marcan las calles del barrio con ${umbral} dBA o más.</li>`];
  },
  delitos: () => {
    const d = estado.delitosDatos;
    const items = estado.delitos.anio === 'persistencia'
      ? [muestra(DELITOS[4], 'Zonas del barrio con concentración alta en más de un año')]
      : [muestra(DELITOS[4], `Zonas del barrio con más hechos registrados en ${estado.delitos.anio}`
        + (d.celdas.corte ? ` (${d.celdas.corte} o más por celda)` : ''))];
    if (d.inmueble) items.push(muestra('#6A4FB3', `Pin del aviso · círculos 250, 500 y 1.000 m`));
    items.push(`<li class="leyenda-nota">${estado.delitos.anio === 'persistencia' ? `Años ${esc((d.anios || []).join(', '))}` : `Año ${esc(estado.delitos.anio)}`} · registros por celda de 200 m, dentro del barrio.</li>`);
    return items;
  },
};

/* Carga de datos */

export { alternarCapa, capasIniciales, pistaMapa, renderChips, renderControles, renderLeyenda };
