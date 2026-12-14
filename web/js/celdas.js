import { RECREACION } from './datos.js';
import { estado } from './estado.js';
import { decimal, enumerar, esc, numero } from './formato.js';

// Superficie de un aviso: algunas fuentes publican decimales («49.21»); se muestra redondeada, con formato local.
const m2 = (valor) => (valor == null ? '—' : `${numero.format(Math.round(valor))} m²`);
const metrosTexto = (m) => (m < 1000 ? `${numero.format(m)} m` : `${decimal.format(m / 1000)} km`);
// Nombre del lugar más cercano, debajo de la distancia: visible también en celular, donde no hay «pasar el mouse».
const nombreCelda = (nombre) => (nombre ? `<span class="celda-nombre" title="${esc(nombre)}">${esc(nombre)}</span>` : '');
// Columnas de distancia de la tabla de avisos: la capa tiene que estar prendida para que la API la calcule.
const COLUMNAS_DISTANCIA = {
  subte: { capa: 'subte', titulo: () => 'Subte', valor: (c) => c.subte,
    texto: (v) => `${metrosTexto(v.m)} · ${esc(v.linea)}${nombreCelda(v.estacion)}` },
  subte_ascensor: { capa: 'subte', titulo: () => 'Subte con ascensor', valor: (c) => c.subte_ascensor,
    texto: (v) => `${metrosTexto(v.m)} · ${esc(v.linea)}${nombreCelda(v.estacion)}` },
  escuela: { capa: 'escuelas', titulo: () => `Escuela (${estado.nivel})`, valor: (c) => c.escuela },
  cesac: { capa: 'salud', titulo: () => 'CeSAC', valor: (c) => c.cesac },
  hospital: { capa: 'salud', titulo: () => 'Hospital', valor: (c) => c.hospital },
  plaza: { capa: 'verdes', titulo: () => 'Plaza', valor: (c) => c.plaza },
  ciclovia: { capa: 'ciclovias', titulo: () => 'Ciclovía', valor: (c) => c.ciclovia },
  ecobici: { capa: 'ecobici', titulo: () => 'Ecobici', valor: (c) => c.ecobici },
  biblioteca: { capa: 'bibliotecas', titulo: () => 'Biblioteca', valor: (c) => c.biblioteca },
  universidad: { capa: 'universidades', titulo: () => 'Universidad', valor: (c) => c.universidad,
    texto: (v) => `${metrosTexto(v.m)}${nombreCelda(v.unidad && v.unidad !== 'Rectorado' ? `${v.nombre} · ${v.unidad}` : v.nombre)}` },
  tren: { capa: 'trenes', titulo: () => 'Tren', valor: (c) => c.tren,
    texto: (v) => `${metrosTexto(v.m)} · ${esc(v.linea)}${nombreCelda(v.estacion)}` },
  recreacion: { capa: 'recreacion', titulo: () => 'Cine, teatro o museo', valor: (c) => c.recreacion,
    texto: (v) => `${metrosTexto(v.m)} · ${esc(RECREACION[v.tipo]?.[1] || '')}${nombreCelda(v.nombre)}` },
  ruido_diurno: { capa: 'ruido', titulo: () => 'Ruido de día', valor: (c) => c.ruido_diurno,
    texto: (v) => (v.dba == null ? 'Sin celda relevada' : `${v.dba} dBA`) },
  ruido_nocturno: { capa: 'ruido', titulo: () => 'Ruido de noche', valor: (c) => c.ruido_nocturno,
    texto: (v) => (v.dba == null ? 'Sin celda relevada' : `${v.dba} dBA`) },
};
const RASGOS_TEXTO = { patio: 'patio', balcon: 'balcón', luminoso: 'luminoso', contrafrente: 'contrafrente' };

function celdaDistancia(def, aviso) {
  const v = aviso.cercania && def.valor(aviso.cercania);
  if (!v || (!('dba' in v) && v.m == null)) return '—';
  const texto = def.texto ? def.texto(v) : metrosTexto(v.m);
  return aviso.ubicacion === 'aproximada' ? `${texto} <span class="fuente">aprox.</span>` : texto;
}

function celdaRasgos(claves, aviso) {
  if (claves.every((k) => aviso.rasgos?.[k] == null)) return '<span class="fuente">Sin texto</span>';
  const menciona = claves.filter((k) => aviso.rasgos[k] === 1).map((k) => RASGOS_TEXTO[k]);
  return menciona.length ? esc(enumerar(menciona)) : '<span class="fuente">No los menciona</span>';
}

/* Acceso según el aviso: texto de la descripción (ascensor, sin ascensor, sin escalones) y piso informado.
   Nunca dice «no tiene» si el aviso no lo dice: «No lo menciona» y «Sin dato» son cosas distintas. */
function celdaAcceso(aviso) {
  const r = aviso.rasgos || {};
  const pb = aviso.piso === 0;
  if (r.sin_ascensor === 1) return pb ? 'Planta baja; dice que no tiene ascensor' : 'Dice que no tiene ascensor';
  const partes = [r.acceso_sin_escalones === 1 && 'acceso sin escalones', pb && 'planta baja', r.ascensor === 1 && 'ascensor']
    .filter(Boolean);
  if (partes.length) { const t = enumerar(partes); return esc(t[0].toUpperCase() + t.slice(1)); }
  return r.ascensor == null ? '<span class="fuente">Sin dato</span>' : '<span class="fuente">No lo menciona</span>';
}

/* Lugar fijo: un punto que la persona elige (hospital de la lista o marca en el mapa). Las distancias se calculan
   acá, en línea recta y en metros planos, para que el lugar no viaje en ningún pedido al servidor. */

export { COLUMNAS_DISTANCIA, RASGOS_TEXTO, celdaAcceso, celdaDistancia, celdaRasgos, m2, metrosTexto };
