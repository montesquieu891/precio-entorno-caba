import { contextoAlerta, textoBusquedaAlerta } from './alertas.js';
import { ordenEfectivo } from './criterios.js';
import { CAPAS_MAPA, NOTAS, RECREACION, SUBTE, capasQueImportan } from './datos.js';
import { estado, notaVigencia } from './estado.js';
import { $, decimal, dinero, enumerar, esc, numero, plural, porcentaje } from './formato.js';
import { lugarActivo, metrosLugarBarrio, textoLugarBarrio } from './geometria.js';
import { nivelInteres } from './precios.js';
import { prensaFila, renderRadarLista } from './radar.js';
import { seccionZona } from './zona.js';

// «3 cines, 5 teatros y 2 museos»: solo los tipos que el barrio tiene.
function textoRecreacion(r) {
  const partes = Object.entries(RECREACION).filter(([k]) => r[k])
    .map(([k, [varios, uno]]) => `${r[k]} ${plural(r[k], uno, varios)}`);
  return partes.length ? enumerar(partes) : 'Sin cines, teatros, museos ni centros culturales en OpenStreetMap';
}

const totalRecreacion = (r) => Object.keys(RECREACION).reduce((suma, k) => suma + (r[k] || 0), 0);

/* Panel: lista de barrios */

// Insignias redondas de las líneas de subte, con sus colores oficiales.
// A, D y H llevan texto oscuro: en blanco no llegan a 4,5:1 sobre su color.
const LINEAS_CLARAS = ['A', 'D', 'H'];
function insignias(lineas, clase = 'insignia') {
  return lineas.map((l) => `<span class="${clase}${LINEAS_CLARAS.includes(l) ? ' insignia-clara' : ''}" style="background:${SUBTE[l] || '#55626B'}"
    title="Línea ${esc(l)}">${esc(l)}</span>`).join('');
}

function preferenciasComparacion() {
  const claves = capasQueImportan();
  return CAPAS_MAPA.filter((p) => claves.includes(p.clave));
}

function datoComparacion(clave, e) {
  if (!e) return 'Sin datos de entorno';
  const faltante = 'Sin dato';
  const valor = (v, unidad) => v == null ? faltante : `${numero.format(v)} ${unidad}`;
  switch (clave) {
    case 'subte': return e.subte_lineas == null ? faltante : e.subte_lineas.length
      ? `${plural(e.subte_lineas.length, 'Línea', 'Líneas')} ${enumerar(e.subte_lineas)} · ${valor(e.subte_estaciones, plural(e.subte_estaciones, 'estación', 'estaciones'))}` : 'Sin estaciones de subte';
    case 'verdes': return e.verdes_cantidad == null || e.verdes_ha == null ? faltante
      : `${numero.format(e.verdes_cantidad)} ${plural(e.verdes_cantidad, 'espacio', 'espacios')} · ${decimal.format(e.verdes_ha)} ha`;
    case 'escuelas': {
      const nivel = e.escuelas?.[estado.nivel];
      return nivel == null ? faltante : `${numero.format((nivel.Estatal || 0) + (nivel.Privada || 0))} de nivel ${estado.nivel}`;
    }
    case 'salud': return e.cesac == null || e.hospitales == null ? faltante : `${e.cesac} CeSAC · ${e.hospitales} hospitales`;
    case 'ruido':
      if (e.ruido?.diurno?.alto == null) return 'Sin cobertura suficiente';
      // Con «Necesito un lugar tranquilo» se suma la noche, que es la que importa para dormir.
      return estado.necesidades.has('tranquilo') && e.ruido.nocturno?.alto != null
        ? `${porcentaje(e.ruido.diurno.alto)} % de celdas con 70 dBA o más de día · ${porcentaje(e.ruido.nocturno.alto)} % con 65 dBA o más de noche`
        : `${porcentaje(e.ruido.diurno.alto)} % de celdas con 70 dBA o más de día`;
    case 'riesgo': return e.riesgo_hidrico == null ? faltante : `${porcentaje(e.riesgo_hidrico)} % del área en prevención`;
    case 'recreacion': return e.recreacion == null ? faltante : `${totalRecreacion(e.recreacion)} lugares en OpenStreetMap`;
    case 'colectivos': return e.colectivos == null ? faltante : `${e.colectivos.length} líneas · recorridos de 2019`;
    case 'ciclovias': return e.ciclovias_km == null ? faltante : `${decimal.format(e.ciclovias_km)} km de ciclovías`;
    case 'ecobici': return valor(e.ecobici, 'estaciones');
    case 'bibliotecas': return valor(e.bibliotecas, 'bibliotecas');
    case 'universidades': return valor(e.universidades, 'sedes universitarias');
    case 'trenes':
      if (e.trenes == null) return faltante;
      return e.trenes ? `${e.trenes} ${plural(e.trenes, 'estación', 'estaciones')} · ${e.trenes_lineas.join(', ')}` : 'Sin estaciones de tren';
    case 'clubes': return valor(e.clubes, 'clubes y polideportivos');
    case 'gimnasios': return valor(e.gimnasios, 'gimnasios en OpenStreetMap');
    default: return faltante;
  }
}

function celdaIndice(b) {
  if (!b.indice) return 'Sin índice';
  const [bajo, alto] = b.indice.ic95;
  const u = estado.indiceUnidad || {};
  return `${dinero(b.indice.valor_m2, u.moneda || 'USD')}/m²${u.por_mes ? ' por mes' : ''} <span class="fuente">[${numero.format(bajo)}–${numero.format(alto)}]</span>`;
}

function renderComparacion() {
  const barrios = [...estado.comparando].map((nombre) => estado.barrios.find((b) => b.barrio === nombre)).filter(Boolean);
  const prefs = preferenciasComparacion();
  const fila = (nombre, valores) => `<tr><th scope="row">${esc(nombre)}</th>${valores.map((v) => `<td>${v}</td>`).join('')}</tr>`;
  return `<p class="busqueda-resumen">${contextoAlerta()} · ${textoBusquedaAlerta()}.</p>
    <p class="nota">Los mismos criterios para cada barrio. Cada dato se muestra por separado, sin un puntaje general.</p>
    <p class="fuente">En celular, desplazá la tabla para ver los barrios; el nombre de cada criterio queda fijo.</p>
    <div class="comparacion-tabla" role="region" aria-label="Comparación de barrios según tus preferencias" tabindex="0">
      <table><caption class="solo-lectura">Avisos, precios publicados y preferencias por barrio oficial</caption>
      <thead><tr><th scope="col">Tu búsqueda</th>${barrios.map((b) => `<th scope="col">${esc(b.barrio)}</th>`).join('')}</tr></thead>
      <tbody>
      ${fila('Avisos que encajan', barrios.map((b) => `<strong>${b.coincidencias}</strong> de ${b.avisos} en ${esc(estado.moneda)}`))}
      ${fila('Mediana publicada de los que encajan', barrios.map((b) => b.mediana == null ? 'Sin avisos que encajen' : dinero(b.mediana, estado.moneda)))}
      ${estado.indiceUnidad ? fila('Precio esperado por m² de una misma unidad', barrios.map(celdaIndice)) : ''}
      ${prefs.map((p) => fila(p.nombre, barrios.map((b) => esc(datoComparacion(p.clave, b.entorno))))).join('')}
      ${fila('Seguir con este barrio', barrios.map((b) => `<button class="boton-comparar" type="button" data-elegir-comparado="${esc(b.barrio)}">Ver ${esc(b.barrio)}</button>`))}
      </tbody></table>
    </div>
    ${!prefs.length ? '<p class="nota">No elegiste preferencias de entorno. Podés sumarlas desde «Lo que me importa».</p>' : ''}
    <p class="fuente">Precios de publicación, no tasaciones ni precios de cierre. Las medianas corresponden a los avisos que encajan en cada barrio; pueden describir propiedades distintas.${
      estado.indiceUnidad ? ` El precio esperado de una misma unidad sí compara lo mismo: el modelo pone la misma unidad (${esc(estado.indiceUnidad.texto)}) en la ubicación de cada aviso del barrio. Entre corchetes, el intervalo del 95 %; los barrios con pocos avisos se acercan al promedio de CABA.` : ''}</p>
    ${estado.modo === 'demo' ? '<p class="franja-comparacion">Avisos ficticios de ejemplo. El entorno usa datos abiertos reales.</p>' : ''}
    <details class="comparacion-notas"><summary>Cómo leer los datos y consultar fuentes</summary>
      <p>Datos agregados por barrio oficial. Los conteos de lugares no miden cercanía a un departamento ni calidad del servicio.</p>
      ${prefs.map((p) => `<p><strong>${esc(p.nombre)}.</strong> ${esc(NOTAS[p.clave] || '')}</p>`).join('')}
      <button class="boton-texto" type="button" data-fuentes-comparacion>Ver fuentes y períodos</button>
    </details>`;
}

function actualizarComparador() {
  const n = estado.comparando.size;
  const pie = $('#comparacion-pie');
  if (pie) {
    pie.hidden = !n || Boolean(estado.seleccionado);
    pie.innerHTML = `<span>${n} de 3 barrios elegidos</span><button class="boton-comparar" type="button"${n < 2 ? ' disabled' : ''}>${n < 2 ? 'Elegí otro barrio' : `Comparar ${n} barrios`}</button>`;
  }
  const boton = $('#abrir-comparacion');
  if (!boton) return;
  boton.disabled = n < 2;
  boton.textContent = `Comparar (${n}/3)`;
  $('#resumen-comparacion').textContent = n ? `${n} ${plural(n, 'barrio elegido', 'barrios elegidos')}: ${[...estado.comparando].join(', ')}.` : 'Elegí 2 o 3 barrios para comparar.';
  document.querySelectorAll('[data-comparar]').forEach((input) => {
    input.checked = estado.comparando.has(input.dataset.comparar);
    input.disabled = n >= 3 && !input.checked;
  });
}

function renderLista() {
  const lugar = lugarActivo();
  const tranquilo = estado.necesidades.has('tranquilo');
  const orden = ordenEfectivo();
  const ruidoNoche = (b) => b.entorno?.ruido?.nocturno?.alto ?? Infinity;
  const cercania = lugar ? Object.fromEntries(estado.barrios.map((b) => [b.barrio, metrosLugarBarrio(b.barrio) ?? Infinity])) : {};
  const con = estado.barrios.filter((b) => b.coincidencias > 0).sort((a, b) =>
    (orden === 'precio' ? a.mediana - b.mediana
      : orden === 'lugar' ? cercania[a.barrio] - cercania[b.barrio]
        : orden === 'ruido' ? ruidoNoche(a) - ruidoNoche(b)
        : orden === 'nombre' ? 0 : b.coincidencias - a.coincidencias) || a.barrio.localeCompare(b.barrio, 'es'));
  const sin = estado.barrios.filter((b) => !b.coincidencias);
  const total = estado.barrios.reduce((s, b) => s + b.avisos, 0);
  const encajan = con.reduce((s, b) => s + b.coincidencias, 0);
  // Portada con SB7: quien busca es el protagonista y Lüga lo guía. Las cifras salen de los datos cargados.
  const acciones = `<div class="acciones-portada">
      <button class="boton-texto" type="button" id="activar-alerta">Crear una alerta por barrio</button>
      <button class="boton-texto" type="button" data-fuentes>Ver de dónde salen los datos</button>
    </div>`;
  // Idea central (Made to Stick): elegí el barrio antes que el departamento. Todo lo concreto sale de los datos
  // de la búsqueda actual: el ejemplo es el primer barrio de la lista y la proporción se calcula con los totales.
  const ejemplo = con[0];
  const e = ejemplo?.entorno;
  const cadaCuantos = encajan ? Math.round(total / encajan) : 0; // 4.257 / 670 → 1 de cada 6
  const proporcion = cadaCuantos >= 2
    ? `de cada ${cadaCuantos} avisos publicados, ${cadaCuantos - 1} no son para vos. Te mostramos el que sí`
    : 'te mostramos los avisos que encajan';
  const guia = estado.modo === 'demo'
    ? 'Sabemos lo que es saltar entre pestañas de portales. Por eso juntamos avisos y datos abiertos de la Ciudad, cada uno con su fuente y su período. En esta demo, los avisos son de ejemplo.'
    : `Sabemos lo que es saltar entre pestañas de portales: ${proporcion}, con datos abiertos de la Ciudad que citan su fuente y su período.`;
  const sub = ejemplo
    ? `Hasta ${dinero(estado.presupuesto, estado.moneda)}: hay avisos que encajan en ${con.length} ${plural(con.length, 'barrio', 'barrios')}.
      En ${esc(ejemplo.barrio)}, por ejemplo: ${ejemplo.coincidencias} ${plural(ejemplo.coincidencias, 'aviso', 'avisos')},
      mediana ${dinero(ejemplo.mediana, estado.moneda)}${e?.subte_lineas.length ? `, subte ${enumerar(e.subte_lineas)} en el barrio` : ''}.`
    : '';
  const ruidoDia = e ? porcentaje(e.ruido?.diurno?.alto) : null;
  const alrededor = e ? [
    e.subte_estaciones ? `${e.subte_estaciones} ${plural(e.subte_estaciones, 'estación', 'estaciones')} de subte` : '',
    e.verdes_cantidad ? `${decimal.format(e.verdes_ha)} ha de plazas` : '',
    ruidoDia != null ? `ruido fuerte en ${Math.round(ruidoDia / 10)} de cada 10 puntos medidos de día` : '',
  ].filter(Boolean) : [];
  const paso2 = alrededor.length
    ? `Mirá qué hay a la vuelta: en ${esc(ejemplo.barrio)}, ${enumerar(alrededor)}`
    : 'Mirá qué hay a la vuelta de cada barrio: subte, plazas, ruido y delitos registrados';
  const portada = con.length
    ? `<header class="portada">
      <p class="recorrido-etapa">Comparación de barrios</p>
      <h1 class="titulo-lista" id="titulo-vista" tabindex="-1">Elegí dónde buscar</h1>
      <p class="portada-sub"><strong>${con.length} ${plural(con.length, 'barrio', 'barrios')}</strong> con ${numero.format(encajan)} avisos que encajan.</p>
      <p class="busqueda-resumen">${estado.operacion === 'venta' ? 'Comprar' : 'Alquilar'} · ${textoBusquedaAlerta()}.</p>
      <p class="portada-guia">Elegí un barrio para revisar el entorno y los avisos. Después podés guardar tu búsqueda y recibir alertas.</p>
      <p class="opinion-entrada">¿Viste un aviso en otro portal? <button class="boton-texto" type="button" data-abrir-opinion>Revisá si su precio está en línea</button></p>
      <details class="como-seguir"><summary>Cómo funciona y qué datos usamos</summary>
        <p>${guia}</p><p>${sub}</p><p>${paso2}.</p>
        <p>${numero.format(encajan)} de ${numero.format(total)} avisos en ${estado.moneda}. Precios publicados, no tasaciones. ${esc(notaVigencia())}</p>
        ${acciones}
      </details>
    </header>`
    : `<header class="portada">
      <h1 class="titulo-lista" id="titulo-vista" tabindex="-1">Ningún aviso encaja con estos filtros</h1>
      <p class="portada-sub">Probá subir el presupuesto, bajar la superficie mínima o cambiar los ambientes.
        También podés activar una alerta y te avisamos cuando aparezca algo.</p>
      <p class="busqueda-resumen">${textoBusquedaAlerta()}.</p>${acciones}
    </header>`;
  const eligiendo = estado.eligiendoAlerta
    ? `<p class="eligiendo-alerta" role="status">${estado.interes
      ? `Elegí el barrio de tu búsqueda para anotarte en «${esc(nivelInteres().nombre)}»`
      : 'Elegí el barrio de tu alerta'}
        <button class="boton-texto" type="button" id="cancelar-alerta">Cancelar</button></p>`
    : '';
  const filas = con.map((b) => `
    <li><button class="fila" type="button" data-barrio="${esc(b.barrio)}">
      <span class="fila-nombre">${esc(b.barrio)}</span>
      <span class="fila-cuenta">${b.coincidencias} ${plural(b.coincidencias, 'aviso', 'avisos')}<small>de ${b.avisos}</small></span>
      <span class="fila-mediana">Mediana ${dinero(b.mediana, estado.moneda)}</span>
      <span></span>
      <span class="fila-criterios">${lugar && textoLugarBarrio(b.barrio) ? `<span><strong>Tu lugar fijo</strong><span>${esc(textoLugarBarrio(b.barrio))}</span></span>` : ''}${preferenciasComparacion().map((p) => `<span><strong>${esc(p.nombre)}</strong><span>${esc(datoComparacion(p.clave, b.entorno))}</span></span>`).join('')}</span>
      ${prensaFila(b.barrio)}
    </button><label class="elegir-comparacion"><input type="checkbox" data-comparar="${esc(b.barrio)}" aria-label="Comparar ${esc(b.barrio)}" aria-describedby="resumen-comparacion">Comparar ${esc(b.barrio)}</label></li>`).join('');
  const compactos = sin.map((b) => `<li><button type="button" data-barrio="${esc(b.barrio)}">${esc(b.barrio)} · ${b.avisos}</button></li>`).join('');
  $('#contenido').innerHTML = `
    ${portada}
    ${seccionZona()}
    ${con.length || estado.comparando.size ? `<section class="comparador" aria-label="Elegir barrios para comparar">
      <p class="comparador-preferencias">${preferenciasComparacion().length ? `Tus prioridades: ${esc(preferenciasComparacion().map((p) => p.nombre).join(' · '))}.` : 'Elegí qué te importa del entorno.'}
        <button class="boton-texto" type="button" data-abrir-importa>Cambiar</button></p>
      <label class="orden-barrios">Ordenar por <select id="orden-barrios">
        <option value="avisos"${orden === 'avisos' ? ' selected' : ''}>Más avisos que encajan</option>
        <option value="precio"${orden === 'precio' ? ' selected' : ''}>Menor mediana publicada</option>
        <option value="nombre"${orden === 'nombre' ? ' selected' : ''}>Nombre del barrio</option>
        ${lugar ? `<option value="lugar"${orden === 'lugar' ? ' selected' : ''}>Más cerca de tu lugar fijo</option>` : ''}
        ${tranquilo ? `<option value="ruido"${orden === 'ruido' ? ' selected' : ''}>Menos ruido de noche</option>` : ''}
      </select></label>
      <p class="fuente" id="resumen-comparacion" role="status" aria-atomic="true"></p>
      <div class="comparador-acciones"><button class="boton-comparar" id="abrir-comparacion" type="button" disabled>Comparar (0/3)</button>
        <button class="boton-texto" id="limpiar-comparacion" type="button">Limpiar selección</button></div>
    </section>` : ''}
    ${eligiendo}
    ${con.length ? `<ul class="barrios">${filas}</ul>` : ''}
    ${sin.length ? `<details class="sin-coincidencias"${con.length && !estado.eligiendoAlerta ? '' : ' open'}>
      <summary>${sin.length} ${plural(sin.length, 'barrio', 'barrios')} sin avisos que encajen</summary>
      <ul class="lista-compacta">${compactos}</ul></details>` : ''}
    ${renderRadarLista()}`;
  actualizarComparador();
}

/* Panel: ficha del barrio */

const lugaresOsm = (g) => g.restaurantes + g.cafes + g.bares;
const densidadOsm = (e) => (e.area_ha ? (lugaresOsm(e.gastronomia) / e.area_ha) * 100 : null);

function textoGastronomia(e) {
  const g = e.gastronomia;
  const valores = estado.barrios.map((b) => (b.entorno?.gastronomia ? densidadOsm(b.entorno) : null))
    .filter((v) => v != null).sort((a, b) => a - b);
  const medio = Math.floor(valores.length / 2);
  const mediana = valores.length ? (valores.length % 2 ? valores[medio] : (valores[medio - 1] + valores[medio]) / 2) : null;
  const densidad = densidadOsm(e);
  return `${numero.format(lugaresOsm(g))} registrados en OpenStreetMap: ${g.restaurantes} ${plural(g.restaurantes, 'restaurante', 'restaurantes')}, `
    + `${g.cafes} ${plural(g.cafes, 'café', 'cafés')} y ${g.bares} ${plural(g.bares, 'bar', 'bares')}`
    + (densidad == null ? '' : `. ${numero.format(Math.round(densidad))} cada 100 ha`)
    + (mediana == null ? '' : ` (barrio mediano: ${numero.format(Math.round(mediana))})`);
}

export { actualizarComparador, insignias, lugaresOsm, renderComparacion, renderLista, textoGastronomia, textoRecreacion, totalRecreacion };
