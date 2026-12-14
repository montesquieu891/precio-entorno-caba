import { COLUMNAS_DISTANCIA, RASGOS_TEXTO, celdaAcceso, celdaDistancia, celdaRasgos, metrosTexto } from './celdas.js';
import { CAPAS, NECESIDADES, explorador } from './datos.js';
import { estado } from './estado.js';
import { dinero, enumerar, esc, plural } from './formato.js';
import { LUGAR_CERCA_M, LUGAR_LEJOS_M, RUIDO_NOCHE_DBA, celdaLugarFijo, lugarActivo, metrosEntre, metrosLugarBarrio } from './geometria.js';

// Qué tiene que cumplir un aviso para verse fuerte, según las necesidades marcadas. Vacío: no se atenúa nada.
function criteriosPines() {
  const out = [];
  if (estado.necesidades.has('sin_escaleras')) out.push('planta baja, acceso sin escalones o ascensor, según el aviso');
  if (estado.necesidades.has('tranquilo')) out.push(`menos de ${RUIDO_NOCHE_DBA} dBA de noche en la calle, o contrafrente`);
  if (lugarActivo()) out.push(`a ${metrosTexto(LUGAR_CERCA_M)} o menos de tu lugar fijo, en línea recta`);
  return out;
}

// true si cumple todo lo elegido, false si no o si falta el dato, null si no hay nada elegido.
function cumpleNecesidades(a) {
  if (!criteriosPines().length) return null;
  const r = a.rasgos || {};
  if (estado.necesidades.has('sin_escaleras')
    && !(a.piso === 0 || r.acceso_sin_escalones === 1 || (r.ascensor === 1 && r.sin_ascensor !== 1))) return false;
  if (estado.necesidades.has('tranquilo')) {
    const dba = a.cercania?.ruido_nocturno?.dba;
    if (!((dba != null && dba < RUIDO_NOCHE_DBA) || r.contrafrente === 1)) return false;
  }
  const lugar = lugarActivo();
  if (lugar && (!a.ubicacion || a.lat == null || metrosEntre(a.lon, a.lat, lugar.lon, lugar.lat) > LUGAR_CERCA_M)) return false;
  return true;
}

// Cuántos avisos del barrio cumplen lo elegido, y cuántos de esos no tienen punto en el mapa.
function resumenCumplen(avisos = estado.avisos) {
  if (!criteriosPines().length) return null;
  const cumplen = avisos.filter((a) => cumpleNecesidades(a));
  return { total: avisos.length, cumplen: cumplen.length, sinPunto: cumplen.filter((a) => !a.ubicacion).length };
}

// Texto para cuando ningún aviso cumple: si está «evitar escaleras», el dato del aviso todavía es escaso.
function textoNingunoCumple() {
  return estado.necesidades.has('sin_escaleras')
    ? 'Ningún aviso que encaja lo dice por ahora. El ascensor figura en pocos avisos todavía: preguntalo al anunciante.'
    : 'Ningún aviso que encaja cumple todo lo que elegiste. Probá con menos necesidades o en otro barrio.';
}

// El orden de la lista que vale de verdad: si la necesidad que lo habilita no está, se vuelve a «Más avisos».
function ordenEfectivo() {
  const tranquilo = estado.necesidades.has('tranquilo');
  return (estado.ordenBarrios === 'lugar' && !lugarActivo()) || (estado.ordenBarrios === 'ruido' && !tranquilo)
    ? 'avisos' : estado.ordenBarrios;
}

// Tono de cada barrio en el mapa (0 = sin avisos que encajen; de 0,001 a 1, más oscuro). Sigue al orden de la lista.
function escalaBarrios() {
  const orden = ordenEfectivo();
  const con = estado.barrios.filter((b) => b.coincidencias > 0);
  const tono = (x) => Math.max(0.001, Math.min(1, x));
  const valores = new Map(estado.barrios.map((b) => [b.barrio, 0]));
  if (orden === 'lugar') {
    for (const b of con) {
      const m = metrosLugarBarrio(b.barrio);
      valores.set(b.barrio, m == null ? 0 : tono(1 - Math.min(m, LUGAR_LEJOS_M) / LUGAR_LEJOS_M));
    }
    return { orden, valores };
  }
  if (orden === 'ruido') {
    const altos = con.map((b) => b.entorno?.ruido?.nocturno?.alto).filter((v) => v != null);
    const min = Math.min(...altos);
    const max = Math.max(...altos);
    for (const b of con) {
      const alto = b.entorno?.ruido?.nocturno?.alto;
      valores.set(b.barrio, alto == null ? 0 : tono(max > min ? (max - alto) / (max - min) : 1));
    }
    return { orden, valores, min, max };
  }
  const maximo = Math.max(1, ...estado.barrios.map((b) => b.coincidencias));
  for (const b of con) valores.set(b.barrio, b.coincidencias / maximo);
  return { orden: 'avisos', valores, maximo };
}

function porMes(aviso) {
  if (aviso.expensas == null) return `${dinero(aviso.precio, aviso.moneda)} <span class="fuente">+ expensas sin informar</span>`;
  if (aviso.moneda === 'ARS') return dinero(aviso.precio + aviso.expensas, 'ARS');
  return `${dinero(aviso.precio, aviso.moneda)} + ${dinero(aviso.expensas, 'ARS')}`;
}

// Columnas extra de la tabla según las necesidades: [{ titulo, celda(aviso) }].
function columnasExplorador() {
  if (!estado.necesidades.size) return [];
  const { columnas, capas } = explorador();
  const extra = Object.entries(COLUMNAS_DISTANCIA)
    .filter(([clave, def]) => columnas.includes(clave) && capas.includes(def.capa))
    .map(([, def]) => ({ titulo: def.titulo(), celda: (a) => celdaDistancia(def, a) }));
  if (columnas.includes('acceso')) extra.unshift({ titulo: 'Acceso según el aviso', celda: celdaAcceso });
  if (columnas.includes('lugar_fijo') && lugarActivo()) extra.unshift({ titulo: 'A tu lugar fijo', celda: celdaLugarFijo });
  const rasgos = Object.keys(RASGOS_TEXTO).filter((k) => columnas.includes(k));
  if (rasgos.length) extra.push({ titulo: 'El texto menciona', celda: (a) => celdaRasgos(rasgos, a) });
  if (columnas.includes('expensas')) {
    extra.push(estado.operacion === 'alquiler'
      ? { titulo: 'Por mes', celda: porMes }
      : { titulo: 'Expensas', celda: (a) => (a.expensas == null ? '<span class="fuente">No informadas</span>' : dinero(a.expensas, 'ARS')) });
  }
  return extra;
}

// Una línea en la ficha con cuántos avisos cumplen lo elegido; los detalles están en la pestaña Avisos.
function cumpleFicha() {
  const r = estado.cargandoAvisos === estado.seleccionado ? null : resumenCumplen();
  if (!r || !r.total) return '';
  return r.cumplen
    ? `<p><strong>${r.cumplen} de ${r.total}</strong> ${plural(r.cumplen, 'aviso cumple', 'avisos cumplen')} lo que elegiste. Están primeros en la pestaña Avisos${r.sinPunto ? `; ${r.sinPunto} no ${plural(r.sinPunto, 'tiene', 'tienen')} ubicación en el mapa` : ''}.</p>`
    : `<p>${esc(textoNingunoCumple())}</p>`;
}

function renderSegunNecesidades() {
  if (!estado.necesidades.size) return '';
  const r = explorador();
  const nombres = NECESIDADES.filter((n) => estado.necesidades.has(n.clave)).map((n) => n.nombre);
  const nombreCapa = (c) => CAPAS.find((x) => x.clave === c)?.nombre || c;
  const origen = (c) => (r.origen[c].includes('manual') ? 'Elegida por vos'
    : `Sugerida por «${r.origen[c].map((k) => NECESIDADES.find((n) => n.clave === k).nombre).join('» y «')}»`);
  const filas = r.capas.filter((c) => c !== 'delitos').map((c) => `<dt>${esc(nombreCapa(c))}</dt><dd>${esc(origen(c))}</dd>`);
  const conCercania = estado.avisos.filter((a) => a.cercania).length;
  const sinUbicacion = estado.avisos.filter((a) => !a.ubicacion).length;
  const distancias = r.cercania.length && estado.avisos.length && estado.cercaniaInfo
    ? `<p class="fuente">${conCercania} de ${estado.avisos.length} ${plural(estado.avisos.length, 'aviso tiene', 'avisos tienen')} distancias en la tabla.
        ${sinUbicacion ? `${sinUbicacion} sin ubicación publicada ${plural(sinUbicacion, 'queda', 'quedan')} sin distancia.` : ''}
        ${esc(estado.cercaniaInfo.metodo || '')}</p>` : '';
  return `<section class="segun" aria-labelledby="titulo-segun">
      <h2 id="titulo-segun">Según lo que elegiste</h2>
      <p class="fuente">${esc(enumerar(nombres))}. <button class="boton-texto" type="button" data-abrir-importa>Cambiar</button></p>
      ${filas.length ? `<dl class="hechos">${filas.join('')}</dl>` : ''}
      ${cumpleFicha()}
      ${distancias}
      ${r.advertencias.length ? `<ul class="segun-avisos">${r.advertencias.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}
    </section>`;
}

export { columnasExplorador, criteriosPines, cumpleNecesidades, escalaBarrios, ordenEfectivo, renderSegunNecesidades, resumenCumplen, textoNingunoCumple };
