import { actualizarAlerta, renderBarriosAlerta, textoBarriosAlerta, textoBusquedaAlerta } from './alertas.js';
import { api, bloqueError } from './api.js';
import { m2 } from './celdas.js';
import { columnasExplorador, cumpleNecesidades, renderSegunNecesidades, resumenCumplen, textoNingunoCumple } from './criterios.js';
import { PREFERENCIAS, capasQueImportan } from './datos.js';
import { consulta, estado, notaVigencia } from './estado.js';
import { notaAlertaNecesidades, plegarPanel } from './filtros.js';
import { $, LUGARES_VISIBLES, MIN_RESENAS, MIN_RESENAS_BAJO, TIPOS_LUGAR, VACIO, celular, decimal, dinero, enumerar, esc, numero, plural, porcentaje, textoVisto } from './formato.js';
import { renderControles } from './leyenda.js';
import { insignias, lugaresOsm, textoGastronomia, textoRecreacion, totalRecreacion } from './lista.js';
import { encuadrar, mapa, marcarMiUbicacion, mostrarAvisoMapa, ponerDatos, popup } from './mapa.js';
import { nivelInteres, precioNivel } from './precios.js';
import { fechaCorta, renderRadarFicha } from './radar.js';
import { renderPanel } from './vista.js';

const PESTANAS = [['entorno', 'Entorno'], ['avisos', 'Avisos'], ['alerta', 'Crear alerta']];

// Entorno del barrio en piezas: una cifra grande y una frase. Son datos por barrio, nunca un puntaje.
function renderPiezas(e) {
  if (!e) return '<p class="nota">Este barrio todavía no tiene datos de entorno.</p>';
  const pieza = (cifra, texto, clase = '') => `<div class="pieza${clase ? ` ${clase}` : ''}"><p class="cifra">${cifra}</p><p>${texto}</p></div>`;
  const escuelas = e.escuelas[estado.nivel] || {};
  const total = (escuelas.Estatal || 0) + (escuelas.Privada || 0);
  const dia = porcentaje(e.ruido.diurno.alto);
  const noche = porcentaje(e.ruido.nocturno.alto);
  const piezas = [
    e.verdes_cantidad
      ? pieza(`${decimal.format(e.verdes_ha)} ha`, `de plazas y parques, en ${e.verdes_cantidad} ${plural(e.verdes_cantidad, 'espacio', 'espacios')}`, 'pieza-verde')
      : pieza('0', 'plazas y parques en el inventario oficial', 'pieza-verde'),
    e.ciclovias_km != null
      ? pieza(`${decimal.format(e.ciclovias_km)} km`, `de ciclovías${e.ecobici != null ? ` y ${e.ecobici} ${plural(e.ecobici, 'estación', 'estaciones')} de Ecobici` : ''}`)
      : '',
    `<div class="pieza pieza-ancha"><h3>Ruido de día</h3>${dia == null ? '<p>Sin cobertura suficiente en el mapa de ruido.</p>'
      : `<div class="ruido-barra" role="img" aria-label="${dia} % de las celdas con 70 dBA o más"
          style="background:linear-gradient(90deg, #FED976 0 ${100 - dia}%, #F03B20 ${100 - dia}% 100%)"></div>
        <p><strong>${dia} %</strong> de las celdas relevadas tiene 70 dBA o más en la calle${noche == null ? '' : `; de noche, el ${noche} % supera 65 dBA`}.
          No describe el interior de un departamento.</p>`}</div>`,
    pieza(numero.format(total), `escuelas de nivel ${estado.nivel}, ${escuelas.Estatal || 0} de gestión estatal`),
    e.colectivos ? pieza(numero.format(e.colectivos.length), `${plural(e.colectivos.length, 'línea', 'líneas')} de colectivo, según recorridos de 2019`) : '',
    pieza(numero.format(e.cesac + e.hospitales), `centros de salud: ${e.cesac} CeSAC y ${e.hospitales} ${plural(e.hospitales, 'hospital', 'hospitales')}`),
    e.clubes != null ? pieza(numero.format(e.clubes), `clubes de barrio y polideportivos${e.gimnasios != null ? `, y ${e.gimnasios} gimnasios en OpenStreetMap` : ''}`) : '',
    e.bibliotecas != null ? pieza(numero.format(e.bibliotecas), `${plural(e.bibliotecas, 'biblioteca', 'bibliotecas')} de la Red de la Ciudad`) : '',
    e.universidades != null ? pieza(numero.format(e.universidades), `${plural(e.universidades, 'sede', 'sedes')} de universidades y facultades`) : '',
    e.trenes ? pieza(numero.format(e.trenes), `${plural(e.trenes, 'estación', 'estaciones')} de tren: ${esc(e.trenes_lineas.join(', '))}`) : '',
    pieza(`${porcentaje(e.riesgo_hidrico)} %`, 'de la superficie en área de prevención por riesgo hídrico, según la capa de 2020'),
    e.recreacion ? pieza(numero.format(totalRecreacion(e.recreacion)), totalRecreacion(e.recreacion)
      ? `lugares de recreación: ${esc(textoRecreacion(e.recreacion))}` : 'cines, teatros, museos o centros culturales en OpenStreetMap') : '',
    e.gastronomia ? `<div class="pieza pieza-ancha"><h3>${numero.format(lugaresOsm(e.gastronomia))} cafés, bares y restaurantes</h3>
      <p>${esc(textoGastronomia(e))}</p></div>` : '',
  ].filter(Boolean);
  return `<div class="piezas">${piezas.join('')}</div>
    <p class="fuente">Datos abiertos de Buenos Aires Data, por barrio oficial. Describen el barrio, no un departamento.
      ${e.gastronomia || e.recreacion ? `${enumerar([
    e.gastronomia ? `Cafés, bares y restaurantes${e.gastronomia.captura ? ` (captura del ${fechaCorta(e.gastronomia.captura)})` : ''}` : '',
    e.recreacion ? `${e.gastronomia ? 'c' : 'C'}ines, teatros, museos y centros culturales` : '',
  ].filter(Boolean))}: © colaboradores de OpenStreetMap. La cobertura depende de quién mapea cada zona.` : ''}
      <button class="boton-texto" type="button" data-fuentes>Ver fuentes</button></p>`;
}

function renderFicha() {
  const b = estado.barrios.find((x) => x.barrio === estado.seleccionado);
  if (!b) return;
  const contexto = `${estado.modo}|${estado.operacion}|${b.barrio}|${textoBusquedaAlerta()}`;
  const formularioAnterior = $('#form-alerta');
  const conservar = formularioAnterior?.dataset.contexto === contexto;
  if (conservar && $('#crear-alerta')?.getAttribute('aria-busy') === 'true') return;
  const borrador = conservar ? { email: $('#mail-alerta')?.value || '', consentimiento: $('#consentimiento-alerta')?.checked,
    mensaje: $('#estado-alerta')?.innerHTML || '', clase: $('#estado-alerta')?.className || 'estado',
    invalido: $('#mail-alerta')?.getAttribute('aria-invalid') } : null;
  const focoAnterior = conservar && formularioAnterior.contains(document.activeElement) ? document.activeElement.id : '';
  const e = b.entorno;
  const alquiler = estado.operacion === 'alquiler';
  // Con necesidades elegidas, los avisos que cumplen van primero (en su orden de precio) y se marcan.
  const cumple = resumenCumplen();
  const ordenados = cumple ? [...estado.avisos.filter((a) => cumpleNecesidades(a)), ...estado.avisos.filter((a) => !cumpleNecesidades(a))]
    : estado.avisos;
  const visibles = estado.verTodos ? ordenados : ordenados.slice(0, 25);
  const extra = columnasExplorador();
  const notaCumplen = !cumple ? '' : cumple.cumplen
    ? `<p class="nota-cumplen" role="status"><strong>${cumple.cumplen} de ${cumple.total}</strong> ${plural(cumple.cumplen, 'aviso cumple', 'avisos cumplen')} lo que elegiste y ${plural(cumple.cumplen, 'va', 'van')} primero.${
      cumple.sinPunto ? ` ${cumple.sinPunto} de ${plural(cumple.cumplen, 'ese', 'esos')} no ${plural(cumple.sinPunto, 'tiene', 'tienen')} ubicación publicada, así que no ${plural(cumple.sinPunto, 'aparece', 'aparecen')} en el mapa.` : ''}</p>`
    : `<p class="nota-cumplen" role="status">${esc(textoNingunoCumple())}</p>`;
  // Dos publicaciones distintas con el mismo precio, superficie, ambientes y punto pueden ser el mismo departamento.
  // No se ocultan (también pueden ser dos unidades iguales del mismo edificio): se marcan.
  const claveRepetido = (a) => (a.lat == null ? null : [a.precio, a.moneda, Math.round(a.superficie), a.ambientes, a.lat, a.lon].join('|'));
  const vecesClave = new Map();
  for (const a of estado.avisos) { const k = claveRepetido(a); if (k) vecesClave.set(k, (vecesClave.get(k) || 0) + 1); }
  const repetido = (a) => (vecesClave.get(claveRepetido(a)) || 0) > 1;
  const conModelo = estado.avisos.some((a) => a.valuacion);
  const conPosicion = estado.avisos.filter((a) => a.comparacion?.posicion);
  const debajo = conPosicion.filter((a) => a.comparacion.posicion === 'debajo').length;
  const notaParecidos = conPosicion.length >= 5 && debajo / conPosicion.length >= 0.6
    ? `<p class="fuente">Con tu presupuesto, ${debajo} de ${conPosicion.length} avisos quedan por debajo de sus parecidos del barrio. Para compararlos entre sí, mirá el porcentaje.</p>` : '';
  // 9. Las columnas de lo que elegiste van al lado del precio: son las que la persona vino a mirar.
  const filas = visibles.map((a) => `<tr${cumple && cumpleNecesidades(a) ? ' class="cumple"' : ''}>
      <td>${dinero(a.precio, a.moneda)}${cumple && cumpleNecesidades(a) ? '<span class="marca-cumple">Cumple lo que elegiste</span>' : ''}${
        repetido(a) ? '<span class="marca-repetido" title="Otro aviso tiene el mismo precio, superficie, ambientes y punto: puede ser el mismo departamento publicado dos veces">Posible aviso repetido</span>' : ''}</td>
      ${extra.map((c) => `<td>${c.celda(a)}</td>`).join('')}
      <td>${celdaComparacion(a.comparacion, a.moneda)}</td>
      ${conModelo ? `<td>${celdaModelo(a.valuacion)}</td>` : ''}
      <td>${m2(a.superficie)}</td>
      <td>${a.ambientes}</td>
      <td>${a.cocheras == null ? 'No informada' : a.cocheras === 0 ? 'Sin cochera' : a.cocheras}</td>
      ${alquiler ? `<td>${a.expensas == null ? '—' : dinero(a.expensas, 'ARS')}</td>` : ''}
      <td>${a.enlace ? `<a href="${esc(a.enlace)}" target="_blank" rel="noopener">Ver aviso</a>` : 'Ejemplo'}${a.visto ? `<span class="visto">${textoVisto(a.visto)}</span>` : ''}</td>
      <td>${a.pin_utilizable ? `<button class="boton-texto" type="button" data-inmueble="${esc(a.id)}">${estado.delitos.inmueble === a.id ? 'Entorno elegido' : 'Ver registros cerca'}</button>`
        : a.ubicacion ? `<button class="boton-texto" type="button" data-ubicar="${esc(a.id)}" title="Ver en el mapa">Ubicar</button>`
          : '<span class="fuente">Sin ubicación</span>'}</td>
    </tr>`).join('');
  const ubicados = estado.avisos.filter((a) => a.ubicacion).length;
  const resumen = b.coincidencias
    ? `${b.coincidencias} de ${b.avisos} ${plural(b.avisos, 'aviso', 'avisos')} en ${estado.moneda} ${plural(b.coincidencias, 'encaja', 'encajan')} con tu búsqueda. Mediana ${dinero(b.mediana, estado.moneda)}.`
    : 'Ningún aviso encaja con tu búsqueda por ahora. Podés crear la alerta igual.';
  // «N ambientes o más» también se puede guardar: la base y el envío por Make ya lo comparan como mínimo.
  // El patrón del mail es el mismo que valida la API (EMAIL en api.py), así el error aparece antes de enviar.
  const interes = estado.interes && estado.modo === 'real' ? nivelInteres() : null;
  const alerta = `${interes ? `<p class="nota interes-tanda" role="status">Te estás anotando en la primera tanda de
      «${esc(interes.nombre)}» (${precioNivel(interes)}). Dejá tu mail: te escribimos cuando abra, y recién ahí decidís si pagás.
      <button class="boton-texto" type="button" data-quitar-interes>No anotarme</button></p>` : ''}
      <h2>Guardá tu búsqueda en <span class="alerta-barrios-texto">${esc(textoBarriosAlerta())}</span></h2>
      <div class="alerta-resumen"><strong>${estado.operacion === 'venta' ? 'Comprar' : 'Alquilar'} · <span class="alerta-barrios-texto">${esc(textoBarriosAlerta())}</span></strong>
        <p>${textoBusquedaAlerta()}.</p>
        <span>${estado.modo === 'demo' ? 'Datos de ejemplo · avisos ficticios' : 'Datos reales · precios de publicación'}</span></div>
      ${renderBarriosAlerta(b.barrio)}
      <p class="nota">Los avisos nuevos que encajen aparecerán en Mis alertas. Los que ya están publicados no generan una alerta.</p>
      ${notaAlertaNecesidades()}
      ${estado.modo === 'real' ? `<div class="alerta-mail">
        <label class="campo campo-mail"><span class="campo-etiqueta">Mail</span>
          <input type="email" id="mail-alerta" autocomplete="email" inputmode="email" maxlength="254"
            pattern="[^@\\s&lt;&gt;&quot;]+@[^@\\s&lt;&gt;&quot;]+\\.[A-Za-z]{2,}" title="Una dirección como nombre@dominio.com"
            aria-describedby="ayuda-mail estado-alerta" placeholder="nombre@dominio.com"></label>
        <label class="consentimiento" id="consentimiento-campo" hidden>
          <input type="checkbox" id="consentimiento-alerta">
          Acepto que usen este mail solo para mandarme los avisos nuevos de esta búsqueda.</label>
        <p class="fuente" id="ayuda-mail">El mail es opcional. Sin mail, consultá los avisos nuevos en Mis alertas. Si lo dejás, te mandamos un correo para confirmar la alerta; desde ahí también los recibís por correo, con un enlace para darte de baja.</p>
      </div>` : '<p class="nota">Esta alerta es de ejemplo: usa avisos ficticios y no envía correos.</p>'}
      <button class="boton-primario" type="submit" id="crear-alerta">Crear alerta para <span class="alerta-barrios-texto">${esc(textoBarriosAlerta())}</span></button>`;
  const panel = (clave, contenido) => `<div class="pestana-panel" role="tabpanel" id="panel-${clave}"
    aria-labelledby="pestana-${clave}"${estado.pestana === clave ? '' : ' hidden'}>${contenido}</div>`;
  const pestanas = PESTANAS.map(([clave, nombre]) => `<button type="button" role="tab" id="pestana-${clave}"
    data-pestana="${clave}" aria-controls="panel-${clave}" aria-selected="${estado.pestana === clave}"
    tabindex="${estado.pestana === clave ? 0 : -1}">${clave === 'avisos' ? `${nombre} (${b.coincidencias})` : nombre}</button>`).join('');
  $('#contenido').innerHTML = `
    <article class="ficha">
      <header class="ficha-cabeza">
        <button class="boton-texto volver" type="button" id="volver">Todos los barrios</button>
        <h1 class="titulo-barrio" id="titulo-vista" tabindex="-1">${esc(b.barrio)}</h1>
        ${e ? `<p class="ficha-sub">${e.subte_lineas.length ? `<span class="insignias">${insignias(e.subte_lineas)}</span>` : ''}
          <span>${e.subte_lineas.length ? `${e.subte_estaciones} ${plural(e.subte_estaciones, 'estación', 'estaciones')} de subte, ` : 'Sin subte, '}comuna ${e.comuna},
          ${numero.format(Math.round(e.area_ha))} ha</span></p>` : ''}
        ${b.coincidencias ? `<p class="ficha-precio"><strong>${dinero(b.mediana, estado.moneda)}</strong>
          <span>Mediana de ${b.coincidencias} ${plural(b.coincidencias, 'aviso que encaja', 'avisos que encajan')}, de ${b.avisos}
          ${plural(b.avisos, 'publicado', 'publicados')} en el barrio. Precios publicados, no tasaciones.</span></p>`
          : '<p class="ficha-resumen">Ningún aviso encaja con tu búsqueda por ahora. Podés crear la alerta igual.</p>'}
        <p class="ficha-acciones"><button class="boton-texto ir-alerta" type="button" data-ir-alerta>Crear alerta para ${esc(b.barrio)}</button>
          <button class="boton-texto" type="button" data-copiar-enlace>Copiar enlace</button>
          <button class="boton-texto" type="button" data-abrir-opinion>Revisar un aviso de otro portal</button></p>
      </header>
      <nav class="pestanas" role="tablist" aria-label="Secciones del barrio">${pestanas}</nav>
      ${panel('entorno', `${renderAnalisisDelitos()}${renderPiezas(e)}${renderColectivos(e)}${renderSegunNecesidades()}
        ${renderParecidos(b.barrio)}${renderLugares(b.barrio)}${renderRadarFicha(b.barrio)}`)}
      ${panel('avisos', `${estado.errorAvisos?.barrio === b.barrio ? bloqueError(estado.errorAvisos.mensaje, 'avisos')
        : estado.cargandoAvisos === b.barrio && b.coincidencias ? `<p class="nota cargando" role="status">Cargando los avisos de ${esc(b.barrio)}…</p>`
        : b.coincidencias ? `
        ${notaCumplen}
        ${extra.length ? '<p class="fuente">Las columnas de lo que elegiste van al lado del precio. Deslizá la tabla hacia la derecha para ver el resto.</p>' : ''}
        ${notaParecidos}
        <div class="tabla-desplazable" role="region" aria-label="Avisos que encajan; desplazá para ver todas las columnas" tabindex="0"><table class="avisos">
          <thead><tr><th>Precio publicado</th>${extra.map((c) => `<th>${esc(c.titulo)}</th>`).join('')}<th>Frente a parecidos</th>${conModelo ? '<th>Precio esperado (modelo)</th>' : ''}<th>Cubierta</th><th>Amb.</th><th>Cocheras</th>${alquiler ? '<th>Expensas</th>' : ''}<th><span hidden>Enlace</span></th><th>Mapa</th></tr></thead>
          <tbody>${filas}</tbody>
        </table></div>
        ${estado.avisos.length > visibles.length ? `<p class="fuente">Se muestran los ${visibles.length} más baratos de ${estado.avisos.length}. <button class="boton-texto" type="button" id="ver-todos">Ver todos</button></p>` : ''}
        <p class="fuente">${estado.modo === 'demo' ? 'Avisos ficticios de ejemplo.' : 'Precios de publicación del catálogo autorizado, no tasaciones ni precios de cierre.'}
          ${estado.modo === 'real' ? `${ubicados} de ${estado.avisos.length} ${plural(estado.avisos.length, 'aviso tiene', 'avisos tienen')} un punto en el mapa, publicado por la fuente sin precisión declarada.` : ''}
          ${esc(notaVigencia())}</p>
        <p class="fuente">${NOTA_COMPARACION}</p>${conModelo ? `<p class="fuente">${NOTA_MODELO}</p>` : ''}`
        : '<p class="nota">Ningún aviso encaja con tu búsqueda en este barrio. Probá cambiar los filtros o creá una alerta.</p>'}
        ${estado.modo === 'real' ? `<h2>Localizar estacionamientos</h2>
        <p class="fuente">Inventario oficial publicado en 2021, sin fecha de relevamiento informada. Confirmá funcionamiento, horarios, cupos y tarifas con el lugar.</p>
        <form id="buscar-estacionamientos">
          ${camposOrigen()}
          <button type="submit" class="boton-texto">Localizar estacionamientos</button>
        </form><div id="resultado-estacionamientos" role="status"></div>
        <h2>Cocheras en alquiler mensual</h2>
        <form id="buscar-cocheras">
          <label>Moneda <select name="moneda"><option>ARS</option><option>USD</option></select></label>
          <label>Hasta <input name="presupuesto" type="number" min="1" value="250000" required></label>
          ${camposOrigen()}
          <button type="submit" class="boton-texto">Buscar cocheras</button>
        </form><div id="resultado-cocheras" role="status"></div>
        <p class="fuente">Con «Mi ubicación actual», el navegador pide permiso al buscar. La ubicación se usa solo para esa consulta y no se guarda.</p>` : ''}`)}
      ${panel('alerta', `<form id="form-alerta" data-contexto="${esc(contexto)}" novalidate>${alerta}<p class="estado" id="estado-alerta" role="status" aria-atomic="true"></p></form>`)}
    </article>`;
  if (borrador) {
    $('#estado-alerta').innerHTML = borrador.mensaje;
    $('#estado-alerta').className = borrador.clase;
    if ($('#mail-alerta')) {
      $('#mail-alerta').value = borrador.email;
      if (borrador.invalido) $('#mail-alerta').setAttribute('aria-invalid', borrador.invalido);
      $('#consentimiento-alerta').checked = Boolean(borrador.consentimiento);
      actualizarAlerta();
    }
    if (focoAnterior) document.getElementById(focoAnterior)?.focus({ preventScroll: true });
  }
}

function renderColectivos(e) {
  if (!e?.colectivos?.length) return '';
  const elegido = estado.colectivo?.linea;
  const ramales = estado.colectivo?.datos?.properties.ramales || [];
  return `<h2>Colectivos</h2>
    <p class="fuente">Tocá una línea para ver su recorrido en el mapa.</p>
    <div class="lineas-colectivo">${e.colectivos.map((l) => `<button type="button" class="chip" data-colectivo="${esc(l)}"
      aria-pressed="${l === elegido}">${esc(l)}</button>`).join('')}</div>
    ${elegido ? `<p class="estado" role="status">Línea ${esc(elegido)}${estado.colectivo.datos
      ? ` · ${ramales.length} ${plural(ramales.length, 'ramal', 'ramales')}: ${esc(ramales.join(' · '))}` : ' · cargando recorrido…'}
      <button class="boton-texto" type="button" data-quitar-colectivo>Quitar recorrido</button></p>` : ''}
    <p class="fuente">GTFS oficial de colectivos de Buenos Aires Data, con calendario de septiembre a diciembre de 2019.
      Los recorridos pueden haber cambiado: confirmalos en la app oficial o con la empresa.</p>`;
}

async function elegirColectivo(linea) {
  if (estado.colectivo?.linea === linea) { quitarColectivo(); return; }
  estado.colectivo = { linea, datos: null };
  renderPanel();
  renderControles();
  try {
    const datos = await api(`/api/colectivos/${encodeURIComponent(linea)}`);
    if (estado.colectivo?.linea !== linea) return;
    datos.properties.tooltip = `Línea ${linea} · Recorrido del GTFS de 2019 · Tocá para quitarlo`;
    estado.colectivo.datos = datos;
    ponerDatos('colectivo', { type: 'FeatureCollection', features: [datos] });
    const coords = datos.geometry.coordinates.flat();
    const lons = coords.map((c) => c[0]);
    const lats = coords.map((c) => c[1]);
    mapa?.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]],
      { padding: 40, maxZoom: 14 });
    if (celular()) plegarPanel(false);
  } catch (error) {
    if (estado.colectivo?.linea === linea) estado.colectivo = null;
    mostrarAvisoMapa(`No se pudo cargar el recorrido de la línea ${linea}. ${error.message}`, 'recorrido', linea);
  }
  renderPanel();
  renderControles();
}

function quitarColectivo() {
  if (!estado.colectivo) return;
  estado.colectivo = null;
  ponerDatos('colectivo', VACIO);
  popup?.remove();
  renderPanel();
  renderControles();
  if (estado.seleccionado) encuadrar(estado.seleccionado);
}

// Origen compartido por las búsquedas de estacionamientos y cocheras.
function camposOrigen() {
  return `<label>Buscar desde <select name="origen"><option value="barrio">Todo el barrio</option>
      <option value="actual">Mi ubicación actual</option>
      <option value="mapa">El centro del mapa</option>
      ${estado.avisos.filter((a) => a.ubicacion).map((a) => `<option value="${esc(a.id)}">Aviso ${esc(a.id)}</option>`).join('')}
    </select></label>
    <label>Radio para búsqueda cercana <select name="radio"><option value="300">300 m</option><option value="500" selected>500 m</option><option value="1000">1 km</option></select></label>`;
}

function enCaba(lat, lon) {
  return lat >= -34.73 && lat <= -34.52 && lon >= -58.54 && lon <= -58.32;
}

function ubicacionActual() {
  if (!navigator.geolocation || !window.isSecureContext) {
    return Promise.reject(new Error('Este navegador no permite consultar la ubicación en esta página. Elegí el centro del mapa.'));
  }
  return new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(
    (p) => resolve({ lat: p.coords.latitude, lon: p.coords.longitude, precision: Math.round(p.coords.accuracy) }),
    (error) => reject(new Error(error.code === 1 ? 'No se autorizó el acceso a la ubicación. Podés usar el centro del mapa.'
      : error.code === 3 ? 'La consulta de ubicación tardó demasiado. Intentá otra vez o usá el mapa.'
        : 'No se pudo obtener tu ubicación. Podés usar el centro del mapa.')),
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }));
}

// Devuelve null para todo el barrio, o el punto de partida de una búsqueda cercana.
async function puntoDeBusqueda(origen, output) {
  if (origen === 'barrio') return null;
  let punto;
  if (origen === 'actual') {
    output.textContent = 'Esperando tu ubicación…';
    punto = await ubicacionActual();
    if (!enCaba(punto.lat, punto.lon)) {
      throw new Error('Tu ubicación está fuera del área de consulta de CABA. Mové el mapa hasta la zona que querés explorar y elegí el centro del mapa.');
    }
    marcarMiUbicacion(punto);
  } else if (origen === 'mapa') {
    if (!mapa) throw new Error('El mapa todavía se está cargando. Probá de nuevo en un momento.');
    const centro = mapa.getCenter();
    punto = { lat: centro.lat, lon: centro.lng };
  } else {
    const aviso = estado.avisos.find((a) => a.id === origen);
    punto = aviso && { lat: aviso.lat, lon: aviso.lon, aviso };
  }
  if (!punto) throw new Error('Elegí una ubicación disponible.');
  if (!enCaba(punto.lat, punto.lon)) {
    throw new Error('La ubicación está fuera del área de consulta de CABA. Mové el mapa hasta la zona que querés explorar.');
  }
  return punto;
}

function notaPrecision(punto, radio) {
  if (punto?.precision == null) return '';
  return `<p class="fuente">Precisión informada por el dispositivo: aproximadamente ${punto.precision} m.${
    punto.precision > radio ? ' Supera el radio elegido; usá el centro del mapa para precisar la búsqueda.' : ''}</p>`;
}

const NOTA_COMPARACION = '«Frente a parecidos» compara el precio publicado por m² cubierto con el de avisos vigentes '
  + 'del mismo barrio y moneda, con ±1 ambiente y superficie cubierta ±25 %. Si el aviso declara antigüedad, '
  + 'se usan los que declaran ±10 años, cuando alcanzan. «Más bajo» o «más alto que la mayoría» significa '
  + 'fuera de la mitad central de esos avisos. Compara precios de publicación: no es una tasación ni dice si conviene.';

const NOTA_MODELO = '«Precio esperado (modelo)» es el precio de publicación que el modelo espera para un aviso con estas '
  + 'características y esta ubicación, con un rango donde cae 8 de cada 10 avisos parecidos (P10–P90). El rango se '
  + 'muestra solo para los tipos de unidad en los que acertó así con avisos nuevos. En alquiler, el modelo compara '
  + 'en pesos: un aviso en dólares se pasa al oficial del BCRA y la estimación vuelve a dólares. '
  + '«Debajo de lo esperado» exige estar 20 % o más por debajo y pasar un control de falsas alarmas. No es una '
  + 'tasación, ni un precio de cierre, ni dice si conviene.';

// La referencia del modelo para un aviso (precio_entorno/valuaciones.py), con su rango si el tipo de unidad lo cubre.
function celdaModelo(v) {
  if (!v) return '<span class="fuente">Sin estimación</span>';
  if (v.probable_error_de_carga) {
    return '<span class="fuente" title="La superficie, los ambientes o el precio no son coherentes entre sí: el modelo no lo compara.">Sin lectura: posible error de carga</span>';
  }
  if (v.barrio_no_visto) return '<span class="fuente">Sin lectura: barrio sin avisos de entrenamiento</span>';
  const moneda = v.moneda || 'USD';
  const estimado = v.rango_confiable && v.rango_bajo != null
    ? `Entre ${dinero(v.rango_bajo, moneda)} y ${dinero(v.rango_alto, moneda)}`
    : `Cerca de ${dinero(v.referencia, moneda)}`;
  const sinRango = v.rango_confiable ? '' : `<span class="fuente" title="En este tipo de unidad (${esc(v.tipo_unidad || 'sin dato')}) el modelo todavía no acierta el rango con avisos nuevos: se muestra solo la estimación.">${
    (v.tipo_unidad || '').startsWith('emprendimiento') ? 'Sin rango (edificio con varias unidades)' : 'Sin rango para este tipo de unidad'}</span>`;
  const cambio = v.cotizacion && moneda === 'USD'
    ? `<span class="fuente">Comparado en pesos al oficial del BCRA del ${fechaCorta(v.cotizacion.fecha)} (ARS ${numero.format(v.cotizacion.ars_por_usd)})</span>` : '';
  const signo = v.diferencia_pct > 0 ? '+' : v.diferencia_pct < 0 ? '−' : '';
  const debajo = v.lectura === 'debajo de la referencia' ? '<span class="comparacion comparacion-debajo">Debajo de lo esperado</span>' : '';
  const titulo = v.en_entrenamiento ? 'El modelo vio este aviso al entrenarse: la estimación puede quedar más cerca del precio de lo que quedaría para un aviso nuevo.' : '';
  return `<span${titulo ? ` title="${esc(titulo)}"` : ''}>${estimado}</span>${debajo}
    <span class="fuente comparacion-detalle">Publicado ${signo}${numero.format(Math.abs(v.diferencia_pct))} % vs. la estimación</span>${sinRango}${cambio}`;
}

const POSICIONES = { debajo: 'Más bajo que la mayoría', dentro: 'En línea', arriba: 'Más alto que la mayoría' };

// Versión en una línea para el pin del mapa.
function textoComparacion(c) {
  if (!c) return '';
  if (!c.posicion) return 'Pocos avisos parecidos para comparar';
  const signo = c.diferencia_pct > 0 ? '+' : c.diferencia_pct < 0 ? '−' : '';
  return `${POSICIONES[c.posicion]} · ${signo}${Math.abs(c.diferencia_pct)} % vs. mediana de ${c.n} ${plural(c.n, 'parecido', 'parecidos')}`;
}

function celdaComparacion(c, moneda) {
  if (!c) return '—';
  if (!c.posicion) return `<span class="fuente" title="${esc(c.motivo || '')}">Pocos parecidos</span>`;
  const signo = c.diferencia_pct > 0 ? '+' : c.diferencia_pct < 0 ? '−' : '';
  const detalle = `${dinero(c.precio_m2, moneda)}/m² · mediana ${dinero(c.mediana_m2, moneda)}/m² · `
    + `mitad central entre ${numero.format(c.p25_m2)} y ${numero.format(c.p75_m2)} · ${enumerar(c.criterios)}`
    + (c.sin_antiguedad ? ' · sin antigüedad: no alcanzaban los parecidos con antigüedad declarada' : '');
  return `<span class="comparacion comparacion-${c.posicion}" title="${esc(detalle)}">${POSICIONES[c.posicion]}</span>
    <span class="fuente comparacion-detalle">${signo}${Math.abs(c.diferencia_pct)} % vs. mediana de ${c.n} ${plural(c.n, 'parecido', 'parecidos')}</span>`;
}

function costoMensual(vivienda, cochera) {
  const totales = {};
  const componentes = [
    [vivienda.precio, vivienda.moneda],
    [cochera.precio, cochera.moneda],
    [vivienda.expensas, 'ARS'],
    [cochera.expensas, cochera.moneda_expensas],
  ];
  for (const [importe, moneda] of componentes) {
    if (importe != null) totales[moneda] = (totales[moneda] || 0) + importe;
  }
  const pendientes = [];
  if (vivienda.expensas == null) pendientes.push('expensas de la vivienda');
  if (cochera.expensas == null) pendientes.push('expensas de la cochera');
  const total = Object.entries(totales).map(([moneda, importe]) => dinero(importe, moneda)).join(' + ');
  return `<p>Vivienda y cochera por mes · ${pendientes.length ? 'Subtotal conocido' : 'Alquileres y expensas'} ${total}.
    ${pendientes.length ? 'Falta informar ' + pendientes.join(' y ') + '.' : ''}</p>`;
}

function textoPrecioParecido(p, barrio) {
  if (!p.coincidencias) return 'Ningún aviso encaja con tu búsqueda';
  const base = `${p.coincidencias} ${plural(p.coincidencias, 'aviso encaja', 'avisos encajan')}, mediana ${dinero(p.mediana, estado.moneda)}`;
  if (p.diferencia_mediana == null) return base;
  if (p.diferencia_mediana === 0) return `${base}, igual que en ${barrio}`;
  return `${base}, ${dinero(Math.abs(p.diferencia_mediana), estado.moneda)} ${p.diferencia_mediana < 0 ? 'menos' : 'más'} que en ${barrio}`;
}

function renderParecidos(barrio) {
  const p = estado.parecidos;
  if (p.barrio !== barrio || (!p.datos && !p.error)) return '';
  if (p.error) return `<section class="parecidos"><h2>Barrios parecidos</h2>${bloqueError(p.error, 'parecidos')}</section>`;
  if (!p.datos.length) return '';
  const elegidas = PREFERENCIAS.filter((x) => capasQueImportan().includes(x.clave)).map((x) => x.nombre.toLowerCase());
  const items = p.datos.map((x) => `<li class="parecido">
      <button type="button" class="parecido-boton" data-barrio="${esc(x.barrio)}">
        <span class="parecido-nombre">${esc(x.barrio)}</span>
        <span class="parecido-precio">${esc(textoPrecioParecido(x, barrio))}</span>
      </button>
      <ul class="parecido-motivos">
        ${x.parecido_en.map((m) => `<li><span class="motivo-marca" aria-hidden="true">=</span>${esc(m.texto)}</li>`).join('')}
        ${x.diferencias.map((m) => `<li class="motivo-difiere"><span class="motivo-marca" aria-hidden="true">≠</span>${esc(m.texto)}</li>`).join('')}
      </ul>
    </li>`).join('');
  return `<section class="parecidos" aria-labelledby="titulo-parecidos">
      <h2 id="titulo-parecidos">Barrios parecidos</h2>
      <p class="fuente">Por su entorno, no por su precio.${elegidas.length ? ` Pesa doble lo que marcaste: ${esc(enumerar(elegidas))}.` : ''}
        Primero, los que tienen avisos que encajan con tu búsqueda.</p>
      <ol class="lista-parecidos">${items}</ol>
    </section>`;
}

async function cargarParecidos() {
  const barrio = estado.seleccionado;
  if (!barrio) return;
  const params = consulta({ nivel: estado.nivel });
  capasQueImportan().forEach((clave) => params.append('prefs', clave));
  try {
    const datos = await api(`/api/barrios/${encodeURIComponent(barrio)}/parecidos?${params}`);
    if (barrio !== estado.seleccionado) return;
    estado.parecidos = { barrio, datos: datos.parecidos, error: '' };
  } catch (error) {
    if (barrio !== estado.seleccionado) return;
    estado.parecidos = { barrio, datos: null, error: `No se pudieron calcular los barrios parecidos. ${error.message}` };
  }
  renderPanel();
}

function renderLugares(barrio) {
  if (estado.modo !== 'real' || !estado.info?.lugares) return '';
  const l = estado.lugares;
  const tipos = TIPOS_LUGAR.map(([clave, nombre]) => `<button type="button" class="chip-lugar" data-lugares-tipo="${clave}"
      aria-pressed="${l.tipo === clave}">${nombre}</button>`).join('');
  const nombreTipo = TIPOS_LUGAR.find(([clave]) => clave === l.tipo)[1].toLowerCase();
  let cuerpo;
  if (l.fase === 'inicial') {
    cuerpo = `<p class="fuente">Se consulta a Google solo cuando lo pedís.</p>
      <button class="boton-secundario" type="button" id="cargar-lugares">Ver los más valorados en Google</button>`;
  } else if (l.fase === 'cargando') {
    cuerpo = '<p class="fuente" role="status">Consultando a Google…</p>';
  } else if (l.fase === 'error') {
    cuerpo = `<p>${esc(l.mensaje)}</p>
      <p class="fuente">Mientras tanto, las capas del mapa siguen disponibles.</p>`;
  } else {
    const filtrados = l.datos.lugares.filter((x) => x.resenas >= l.minResenas);
    const visibles = l.todos ? filtrados : filtrados.slice(0, LUGARES_VISIBLES);
    const filas = visibles.map((x) => `<li class="lugar">
        <span class="lugar-nombre">${esc(x.nombre)}</span>
        <span class="lugar-datos">★ ${decimal.format(x.nota)}, ${numero.format(x.resenas)} ${plural(x.resenas, 'reseña', 'reseñas')}${x.precio ? `, ${esc(x.precio)}` : ''}</span>
        ${x.enlace ? `<a class="lugar-enlace" href="${esc(x.enlace)}" target="_blank" rel="noopener">Abrir en Maps</a>` : ''}
      </li>`).join('');
    cuerpo = filtrados.length
      ? `<ol class="lugares">${filas}</ol>
        ${filtrados.length > visibles.length ? `<button class="boton-texto" type="button" id="lugares-todos">Ver los ${filtrados.length} más valorados</button>` : ''}`
      : `<p>Google no devolvió ${nombreTipo} con al menos ${numero.format(l.minResenas)} reseñas en ${esc(barrio)}.</p>
        ${l.minResenas > MIN_RESENAS_BAJO ? `<button class="boton-texto" type="button" id="lugares-menos">Mostrar los que tienen al menos ${MIN_RESENAS_BAJO}</button>` : ''}`;
    cuerpo += `<p class="fuente">Los más valorados entre los ${l.datos.en_barrio} lugares de ${esc(barrio)} que devolvió Google,
      con al menos ${numero.format(l.minResenas)} reseñas. Calificaciones de usuarios de Google, no de Lüga.
      Se consultan al momento y no se guardan.</p>`;
  }
  return `<section class="lugares-google" aria-labelledby="titulo-lugares">
      <div class="lugares-encabezado"><h2 id="titulo-lugares">Dónde comer</h2><span class="atribucion-google">Google Maps</span></div>
      <div class="chips-lugar" role="group" aria-label="Tipo de lugar">${tipos}</div>
      ${cuerpo}
    </section>`;
}

async function cargarLugares() {
  const barrio = estado.seleccionado;
  if (!barrio) return;
  const l = estado.lugares;
  const pedido = l.pedido + 1;
  Object.assign(l, { fase: 'cargando', pedido, todos: false, minResenas: MIN_RESENAS });
  renderFicha();
  try {
    const datos = await api(`/api/barrios/${encodeURIComponent(barrio)}/lugares?${new URLSearchParams({ tipo: l.tipo, modo: estado.modo })}`);
    if (barrio !== estado.seleccionado || pedido !== estado.lugares.pedido) return;
    if (datos.disponible) Object.assign(l, { fase: 'listo', datos });
    else Object.assign(l, { fase: 'error', mensaje: datos.motivo === 'cupo' ? 'La consulta a Google no está disponible por este mes.' : datos.mensaje });
  } catch (error) {
    if (barrio !== estado.seleccionado || pedido !== estado.lugares.pedido) return;
    Object.assign(l, { fase: 'error', mensaje: `No se pudo consultar a Google: ${error.message}` });
  }
  renderFicha();
}

function renderAnalisisDelitos() {
  if (!estado.capas.has('delitos')) return '';
  const d = estado.delitosDatos;
  if (!d?.disponible) return `<section class="analisis-delitos" aria-live="polite"><h2>Registros y contexto</h2><p class="nota">${esc(d?.motivo || 'Cargando registros…')}</p></section>`;
  const filas = d.resumen_radios.map((r) => `<tr${r.radio_m === Number(estado.delitos.radio) ? ' class="radio-elegido"' : ''}>
    <th scope="row">${r.anio} · ${numero.format(r.radio_m)} m · ${r.tipo === 'robo' ? 'Robo' : 'Hurto'}</th>
    <td>${numero.format(r.diurno)}</td><td>${numero.format(r.nocturno)}</td><td>${numero.format(r.sin_dato)}</td><td>${numero.format(r.total)}</td></tr>`).join('');
  const series = d.resumen_radios.filter((r) => r.radio_m === Number(estado.delitos.radio)
    && (estado.delitos.tipo === 'todos' || r.tipo === estado.delitos.tipo));
  const valor = (r) => estado.delitos.franja === 'todas' ? r.total : r[estado.delitos.franja];
  const maximo = Math.max(1, ...series.map(valor));
  const barras = series.map((r) => `<div class="serie-registros"><span>${r.anio} · ${r.tipo === 'robo' ? 'Robo' : 'Hurto'}</span>
    <div class="barra-registros" aria-hidden="true"><i style="width:${valor(r) / maximo * 100}%"></i></div><strong>${numero.format(valor(r))}</strong></div>`).join('');
  return `<section class="analisis-delitos" aria-live="polite"><h2>Registros y contexto</h2>
    <p class="nota"><strong>Los registros no indican tu probabilidad de sufrir un delito.</strong> Más peatones y actividad pueden concentrar más eventos. Existe subregistro.</p>
    ${d.revision_2025 ? `<p class="revision-fuente">${esc(d.revision_2025)} <a href="${esc(d.revision_url)}" target="_blank" rel="noopener">Ficha oficial</a></p>` : ''}
    <p class="fuente">${esc(d.unidad)} Día: 06–19:59 h. Noche: 20–05:59 h. Sin horario se informa aparte.</p>
    ${d.inmueble ? `<h3>Alrededor del aviso ${esc(d.inmueble.id)}</h3><p class="fuente">Precisión informada del pin: ${d.inmueble.precision_m} m. Los círculos pueden cruzar límites de barrio.</p>
      <figure class="comparacion-registros"><figcaption>Hechos registrados a ${numero.format(Number(estado.delitos.radio))} m · ${esc(estado.delitos.tipo)} · horario ${esc(estado.delitos.franja)}</figcaption>${barras}</figure>
      <details><summary>Los tres radios · día y noche, por año y tipo</summary><div class="tabla-registros"><table class="avisos"><caption>Conteos acumulativos sin filtros de tipo ni franja; no sumar los radios.</caption>
      <thead><tr><th>Año · radio · tipo</th><th>Día</th><th>Noche</th><th>Sin hora</th><th>Total</th></tr></thead><tbody>${filas}</tbody></table></div></details>`
      : '<p class="nota">Elegí «Ver registros cerca» en un aviso con pin preciso para comparar radios de 250, 500 y 1.000 m. Esta vista general usa celdas, no totales por barrio.</p>'}
    <h3>Persistencia entre años</h3><p class="fuente">${esc(d.persistencia.definicion)}</p>
    ${!d.persistencia.disponible ? '<p class="nota">Faltan al menos dos años con los 12 meses observados para evaluar persistencia.</p>' : ''}
    <p class="fuente">Cobertura observada: ${d.cobertura.map((c) => `${c.anio}: ${c.meses_observados.length}/12 meses`).join(' · ')}. Los conteos de años parciales no se anualizan.</p>
    <details><summary>Fuente, calidad y límites</summary><ul class="nota">${d.limitaciones.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>
      <p class="fuente">Robos y hurtos excluidos por falta de coordenadas válidas: ${numero.format(d.calidad.robos_hurtos_sin_pin || 0)}. Sin horario entre los geolocalizados: ${numero.format(d.calidad.robos_hurtos_sin_horario || 0)}. Estos valores corresponden al conjunto de fuentes.</p>
      ${d.fuentes.map((f) => `<p class="fuente">${esc(f.archivo)} · <a href="${esc(f.url)}" target="_blank" rel="noopener">Mapa del Delito CABA</a><br>SHA-256: <span class="huella-fuente">${esc(f.sha256)}</span></p>`).join('')}</details></section>`;
}

/* Radar de tendencias barriales: capa editorial, separada de avisos, delitos y datos de ejemplo. */

export { PESTANAS, POSICIONES, cargarLugares, cargarParecidos, celdaComparacion, costoMensual, elegirColectivo, notaPrecision, puntoDeBusqueda, quitarColectivo, renderFicha, textoComparacion };
