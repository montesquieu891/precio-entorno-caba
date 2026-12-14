import { metrosTexto } from './celdas.js';
import { estado, lugarValido } from './estado.js';

const M_LAT = 111320;
const M_LON = M_LAT * Math.cos((-34.62 * Math.PI) / 180);

function metrosEntre(lon1, lat1, lon2, lat2) {
  return Math.hypot((lon1 - lon2) * M_LON, (lat1 - lat2) * M_LAT);
}

// 0 si el punto cae dentro del barrio; si no, la distancia al borde más cercano.
function metrosABarrio(lon, lat, geometria) {
  const poligonos = geometria?.type === 'Polygon' ? [geometria.coordinates]
    : geometria?.type === 'MultiPolygon' ? geometria.coordinates : [];
  let dentro = false;
  let minimo = Infinity;
  for (const anillo of poligonos.flat(1)) {
    const borde = bordeDeAnillo(lon, lat, anillo);
    if (borde.cruza) dentro = !dentro;
    minimo = Math.min(minimo, borde.minimo);
  }
  return poligonos.length ? (dentro ? 0 : minimo) : null;
}

// Para un anillo: si el rayo desde el punto lo cruza un número impar de veces y la distancia a su lado más cercano.
function bordeDeAnillo(lon, lat, anillo) {
  let cruza = false;
  let minimo = Infinity;
  for (let i = 0, j = anillo.length - 1; i < anillo.length; j = i, i += 1) {
    const [x1, y1] = anillo[i];
    const [x2, y2] = anillo[j];
    if ((y1 > lat) !== (y2 > lat) && lon < ((x2 - x1) * (lat - y1)) / (y2 - y1) + x1) cruza = !cruza;
    const ax = (x1 - lon) * M_LON; const ay = (y1 - lat) * M_LAT;
    const bx = (x2 - lon) * M_LON; const by = (y2 - lat) * M_LAT;
    const dx = bx - ax; const dy = by - ay;
    const t = dx || dy ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy))) : 0;
    minimo = Math.min(minimo, Math.hypot(ax + t * dx, ay + t * dy));
  }
  return { cruza, minimo };
}

/* Zona propia: un polígono que la persona dibuja en el mapa, en [lon, lat]. Como el lugar fijo, queda solo en este
   navegador: al servidor se le piden los avisos de los barrios que la zona toca, nunca la zona. */
const ZONA_MAX_PUNTOS = 40;
// Un punto «aproximado» cae hasta 500 m fuera de su barrio (precio_entorno/ubicacion.py): los barrios a esa
// distancia de la zona también se consultan, para no perder avisos que caen adentro.
const ZONA_MARGEN_M = 500;

function zonaValida(puntos) {
  if (!Array.isArray(puntos) || puntos.length < 3 || puntos.length > ZONA_MAX_PUNTOS) return null;
  const limpios = puntos.map((p) => (Array.isArray(p) && lugarValido({ nombre: '', lon: p[0], lat: p[1] }) ? [p[0], p[1]] : null));
  return limpios.every(Boolean) ? limpios : null;
}

const anilloZona = (zona) => [...zona, zona[0]];

function enZona(lon, lat, zona) {
  return lon != null && lat != null && bordeDeAnillo(lon, lat, anilloZona(zona)).cruza;
}

// true si los segmentos ab y cd se cruzan (orientaciones opuestas en los dos sentidos).
function segmentosSeCruzan([ax, ay], [bx, by], [cx, cy], [dx, dy]) {
  const lado = (px, py, qx, qy, rx, ry) => Math.sign((qx - px) * (ry - py) - (qy - py) * (rx - px));
  return lado(ax, ay, bx, by, cx, cy) !== lado(ax, ay, bx, by, dx, dy)
    && lado(cx, cy, dx, dy, ax, ay) !== lado(cx, cy, dx, dy, bx, by);
}

// Barrios cuya forma toca la zona o queda a menos de ZONA_MARGEN_M de ella.
function barriosDeZona(zona, formas) {
  const anillo = anilloZona(zona);
  const lados = zona.map((p, i) => [p, anillo[i + 1]]);
  return (formas?.features || []).filter((f) => {
    const g = f.geometry;
    if (zona.some(([lon, lat]) => (metrosABarrio(lon, lat, g) ?? Infinity) <= ZONA_MARGEN_M)) return true;
    const anillos = (g?.type === 'Polygon' ? [g.coordinates] : g?.type === 'MultiPolygon' ? g.coordinates : []).flat(1);
    return anillos.some((a) => a.some(([lon, lat], i) => {
      const borde = bordeDeAnillo(lon, lat, anillo);
      return borde.cruza || borde.minimo <= ZONA_MARGEN_M
        || (i > 0 && lados.some(([p, q]) => segmentosSeCruzan(a[i - 1], [lon, lat], p, q)));
    }));
  }).map((f) => f.properties.barrio);
}

const lugarActivo =() => (estado.necesidades.has('lugar_fijo') && estado.lugarFijo) || null;

function metrosLugarBarrio(barrio) {
  const lugar = lugarActivo();
  const forma = lugar && estado.formas?.features.find((f) => f.properties.barrio === barrio);
  return forma ? metrosABarrio(lugar.lon, lugar.lat, forma.geometry) : null;
}

function textoLugarBarrio(barrio) {
  const m = metrosLugarBarrio(barrio);
  if (m == null) return '';
  return m === 0 ? 'Está en el barrio' : `A ${metrosTexto(Math.round(m / 10) * 10)} del borde`;
}

function celdaLugarFijo(aviso) {
  const lugar = lugarActivo();
  if (!lugar || !aviso.ubicacion || aviso.lat == null) return '<span class="fuente">Sin ubicación</span>';
  const texto = metrosTexto(Math.round(metrosEntre(aviso.lon, aviso.lat, lugar.lon, lugar.lat) / 10) * 10);
  return aviso.ubicacion === 'aproximada' ? `${texto} <span class="fuente">aprox.</span>` : texto;
}

/* Resaltado en el mapa según las necesidades. No oculta nada: los pines que cumplen se ven fuertes y el resto se
   atenúa; los barrios se pintan según el orden elegido en la lista, así nunca se mezclan dos criterios. */
const LUGAR_CERCA_M = 2000;   // pin fuerte: a esta distancia o menos del lugar fijo, en línea recta
const LUGAR_LEJOS_M = 8000;   // barrios a esta distancia o más: el tono más claro
const RUIDO_NOCHE_DBA = 65;   // mismo umbral nocturno que ruido.json

export { LUGAR_CERCA_M, LUGAR_LEJOS_M, RUIDO_NOCHE_DBA, ZONA_MAX_PUNTOS, anilloZona, barriosDeZona, celdaLugarFijo, enZona, lugarActivo, metrosEntre, metrosLugarBarrio, textoLugarBarrio, zonaValida };
