import { estado } from './estado.js';

const PREFERENCIAS = [
  { clave: 'subte', nombre: 'Subte' },
  { clave: 'verdes', nombre: 'Plazas y parques' },
  { clave: 'escuelas', nombre: 'Escuelas' },
  { clave: 'salud', nombre: 'Salud' },
  { clave: 'ruido', nombre: 'Ruido' },
  { clave: 'riesgo', nombre: 'Riesgo hídrico' },
  { clave: 'recreacion', nombre: 'Recreación' },
];
// Recreación: tipo → [nombre en plural, singular, color en el mapa]. El orden es el de la ficha y la leyenda.
const RECREACION = {
  cine: ['cines', 'cine', '#4338CA'],
  teatro: ['teatros', 'teatro', '#BE123C'],
  museo: ['museos', 'museo', '#A16207'],
  cultural: ['centros culturales y galerías', 'centro cultural o galería', '#0E7490'],
};
const CAPAS_MAPA = [...PREFERENCIAS, { clave: 'estacionamiento', nombre: 'Estacionamiento' },
  { clave: 'clubes', nombre: 'Clubes' }, { clave: 'gimnasios', nombre: 'Gimnasios' },
  { clave: 'colectivos', nombre: 'Colectivos' }, { clave: 'ciclovias', nombre: 'Ciclovías' },
  { clave: 'ecobici', nombre: 'Ecobici' }, { clave: 'bibliotecas', nombre: 'Bibliotecas' },
  { clave: 'rampas', nombre: 'Rampas' }, { clave: 'universidades', nombre: 'Universidades' },
  { clave: 'trenes', nombre: 'Trenes' }];
// Capas de puntos de toda la ciudad: se piden una vez, sin importar el barrio.
const CAPAS_CIUDAD = new Set(['estacionamiento', 'clubes', 'gimnasios']);
const CAPAS = [...CAPAS_MAPA, { clave: 'delitos', nombre: 'Delitos registrados' }];
// Con un barrio elegido, la fila del mapa muestra las capas encendidas o tocadas; el resto, detrás de «Más capas».
const SUBTE = { A: '#18CCCC', B: '#EB0909', C: '#233AA8', D: '#02A17A', E: '#AE3D97', H: '#FFD600' };
const COLOR = { verdes: '#5E7D4F', riesgo: '#1E88E5', escuela: '#1E2A32', cesac: '#00897B', hospital: '#795548',
  aviso: '#6A4FB3', estacionamiento: '#1671A3', clubes: '#C2410C', gimnasios: '#0F766E', colectivo: '#D81B60',
  ascensor: '#1E2A32', ciclovias: '#00838F', ecobici: '#004F56', bibliotecas: '#AD1457', rampas: '#B26B00',
  universidades: '#6D28D9', trenes: '#37474F' };
const RUIDO = [[50, '#FFFFCC'], [55, '#FFEDA0'], [60, '#FED976'], [65, '#FEB24C'], [70, '#FD8D3C'], [75, '#F03B20'], [80, '#BD0026']];
const DELITOS = ['#D3DBE3', '#A9B8C8', '#7E93AB', '#55708E', '#2E4560'];
const ESCALA_BARRIOS = ['#F4F2F8', '#E2DAF3', '#7A62C4'];
const ESTILO = 'https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json';
const NOTA_AVISOS = 'Punto que publica la fuente, sin precisión declarada: puede marcar el edificio o una referencia cercana. '
  + 'Hueco si cae a entre 150 y 500 m del barrio del aviso. Más lejos, no se dibuja. Un punto más grande reúne varios avisos.';
const NOTAS = {
  subte: 'Indican conectividad, no tiempos de viaje. Borde oscuro: estación con ascensores informados por SBASE; '
    + 'no indica si funcionan, y hay estaciones sin dato.',
  verdes: 'Plazas, parques, jardines y paseos. No incluye canteros ni plazoletas.',
  escuelas: 'Estar cerca no asegura una vacante. Consultá cada escuela.',
  salud: 'Estar cerca no asegura turnos.',
  ruido: 'Se marcan solo las celdas de 100 m del barrio con nivel exterior típico de 70 dBA o más de día (65 de noche), medido sobre todo en calles. No describe el interior de un departamento.',
  riesgo: 'Áreas de prevención publicadas en 2020. Si una dirección cae dentro, conviene preguntarlo en la visita.',
  estacionamiento: 'Inventario oficial publicado en 2021, sin fecha de relevamiento informada. Confirmá que el garaje siga funcionando y consultá cupos y abonos mensuales.',
  clubes: 'Clubes de barrio y polideportivos del listado de la Ciudad. Consultá actividades, cuotas y horarios con cada club.',
  gimnasios: 'Gimnasios cargados en OpenStreetMap. La cobertura depende de quién mapea cada zona y puede haber cierres o aperturas recientes.',
  colectivos: 'Líneas que pasan por el barrio, según el GTFS oficial con calendario de 2019. Los recorridos pueden haber cambiado: confirmalos en la app oficial.',
  ciclovias: 'Tramos de ciclovía publicados por la Ciudad (recurso de marzo de 2025). Que haya una cerca no garantiza un recorrido continuo ni protegido.',
  ecobici: 'Estaciones del listado oficial de abril de 2025. No informa si cada estación está operativa ni cuántas bicis tiene: consultalo en la app de Ecobici.',
  bibliotecas: 'Bibliotecas de la Red de la Ciudad, incluidas las populares (listado de marzo de 2025). Confirmá horarios y servicios con cada una.',
  universidades: 'Sedes de universidades y facultades del listado del Ministerio de Educación (recurso de septiembre de 2025). '
    + 'No informa la oferta académica ni los horarios: confirmá en qué sede se cursa cada carrera.',
  trenes: 'Estaciones de tren dentro de la Ciudad, del listado oficial de 2019. No informa frecuencias, obras ni estaciones '
    + 'nuevas: confirmá los horarios en Trenes Argentinos.',
  recreacion: 'Cines, teatros, museos, centros culturales y galerías cargados en OpenStreetMap. La cobertura depende de quién mapea cada zona: '
    + 'faltan salas independientes y puede haber cierres recientes. Confirmá la programación con cada lugar.',
  rampas: 'Rampas registradas en obras de 2011 a 2016 (BA Data), ubicadas por dirección. No es un inventario: que una esquina no tenga punto no '
    + 'significa que no tenga rampa, y una rampa registrada pudo haber cambiado. No certifica recorridos accesibles.',
  delitos: 'Se marcan las zonas del barrio con más hechos registrados: el 20 % de las celdas de 200 m con más hechos en el año elegido, o las que se repiten entre años. Hechos registrados por celda de 200 m. Más circulación puede concentrar más eventos y existe subregistro. No equivalen a la probabilidad individual de victimización.',
};
/* Explorador de necesidades (docs/plan-explorador-necesidades.md). Cada necesidad sugiere capas y columnas;
   no filtra avisos ni arma puntajes. */
const NECESIDADES = [
  { clave: 'sin_auto', nombre: 'Me muevo sin auto', descripcion: 'Subte y tren cercanos, y líneas de colectivo del barrio.',
    capas: ['subte', 'trenes', 'colectivos'], columnas: ['subte', 'subte_ascensor', 'tren'], advertencias: [] },
  { clave: 'estudio', nombre: 'Voy a estudiar a una facultad', descripcion: 'Universidades y facultades, tren, subte y bibliotecas cerca.',
    capas: ['universidades', 'trenes', 'subte', 'bibliotecas'], columnas: ['universidad', 'tren', 'subte', 'biblioteca'],
    advertencias: ['Si ya sabés a qué sede vas a ir, marcá también «Tengo que ir seguido a un lugar» y elegila en el mapa.'] },
  { clave: 'sin_escaleras', nombre: 'Necesito evitar escaleras',
    descripcion: 'Ascensor, planta baja o acceso sin escalones según el aviso, subte con ascensor y salud cerca.',
    capas: ['subte', 'salud'], columnas: ['acceso', 'subte_ascensor', 'hospital', 'cesac'],
    advertencias: [
      'El acceso sale del texto del aviso: que no mencione el ascensor no significa que no tenga. Por ahora lo tienen los '
        + 'avisos de Migliorisi y los capturados desde el 23/11/2026; en los demás figura «Sin dato».',
      'Un ascensor no asegura llegar sin escalones. Antes de visitar, preguntale al anunciante: ¿hay escalones entre la '
        + 'vereda y el ascensor? ¿Cuánto miden la puerta del ascensor y la del baño? ¿Hay espacio para girar con una silla de ruedas?',
    ] },
  { clave: 'lugar_fijo', nombre: 'Tengo que ir seguido a un lugar',
    descripcion: 'Un hospital, un tratamiento, una escuela o el trabajo: distancia desde cada barrio y cada aviso.',
    capas: [], columnas: ['lugar_fijo'],
    advertencias: [
      'La distancia al lugar fijo es en línea recta: no es un recorrido por calles ni un tiempo de viaje.',
      'El lugar que elegís queda guardado solo en este navegador: Lüga no lo recibe.',
    ] },
  { clave: 'tranquilo', nombre: 'Necesito un lugar tranquilo',
    descripcion: 'Ruido de la calle de día y de noche, y si el aviso dice contrafrente.',
    capas: ['ruido'], columnas: ['ruido_diurno', 'ruido_nocturno', 'contrafrente'],
    advertencias: [
      'El mapa de ruido mide la calle, no el interior: un contrafrente o un piso alto puede ser mucho más silencioso. '
        + 'Antes de visitar, preguntá por las ventanas (doble vidrio) y si enfrente hay bares, boliches, obras o una parada de colectivo.',
      'Para dormir importa el ruido de noche. Si podés, visitá el lugar a la hora en que más te afecta.',
    ] },
  { clave: 'familia', nombre: 'Escuelas y salud cerca', descripcion: 'Escuelas del nivel elegido, centros de salud y plazas.',
    capas: ['escuelas', 'salud', 'verdes'],
    columnas: ['escuela', 'cesac', 'hospital', 'plaza', 'ambientes', 'superficie', 'patio', 'balcon'], advertencias: [] },
  { clave: 'teletrabajo', nombre: 'Trabajo desde casa', descripcion: 'Ruido exterior de día, bibliotecas, ambientes, luz y contrafrente.',
    capas: ['ruido', 'bibliotecas'], columnas: ['ruido_diurno', 'biblioteca', 'ambientes', 'superficie', 'luminoso', 'contrafrente'],
    advertencias: [] },
  { clave: 'bicicleta', nombre: 'Me muevo en bici', descripcion: 'Ciclovías y estaciones de Ecobici.',
    capas: ['ciclovias', 'ecobici'], columnas: ['ciclovia', 'ecobici'], advertencias: [] },
  { clave: 'salidas', nombre: 'Salir: cine, teatro y museos', descripcion: 'Cines, teatros, museos y centros culturales.',
    capas: ['recreacion'], columnas: ['recreacion'], advertencias: [] },
  { clave: 'costo_mensual', nombre: 'Quiero ver el costo mensual', descripcion: 'Precio publicado, expensas y cocheras.',
    capas: [], columnas: ['precio', 'expensas', 'cocheras'],
    advertencias: ['Los importes se suman por moneda, sin convertir. Si el aviso no informa las expensas, se indica.'] },
];
// Capas con distancia por aviso en /api/barrios/{barrio}/avisos (precio_entorno/cercania.py).
const CAPAS_CERCANIA = ['subte', 'escuelas', 'salud', 'verdes', 'ruido', 'ciclovias', 'ecobici', 'bibliotecas', 'recreacion',
  'universidades', 'trenes'];

/* Combina las necesidades elegidas con las decisiones manuales. La elección manual gana: una capa apagada a mano
   no vuelve aunque una necesidad la sugiera. Devuelve capas en el orden del mapa, sin duplicados. */
function resolverNecesidades(seleccion, manual = { encendidas: new Set(), apagadas: new Set() }) {
  const elegidas = NECESIDADES.filter((n) => seleccion.has(n.clave));
  const origen = {};
  for (const n of elegidas) for (const c of n.capas) (origen[c] ||= []).push(n.clave);
  for (const c of manual.encendidas) (origen[c] ||= []).push('manual');
  const capas = CAPAS.map((c) => c.clave).filter((c) => origen[c] && !manual.apagadas.has(c));
  return {
    capas,
    columnas: [...new Set(elegidas.flatMap((n) => n.columnas))],
    cercania: capas.filter((c) => CAPAS_CERCANIA.includes(c)),
    advertencias: [...new Set([...capas.map((c) => NOTAS[c]), ...elegidas.flatMap((n) => n.advertencias)].filter(Boolean))],
    origen: Object.fromEntries(capas.map((c) => [c, origen[c]])),
  };
}

function explorador() {
  return resolverNecesidades(estado.necesidades, { encendidas: estado.prefs, apagadas: estado.apagadas });
}

/* Lo que le importa a la persona, en un solo lugar: las capas que eligió a mano más las que encienden sus necesidades,
   menos las que apagó. La lista, la comparación, los barrios parecidos, el nivel de escuela y el mapa leen de acá. */
const capasQueImportan = () => explorador().capas;

// Cuántas cosas eligió: cada necesidad, y cada capa marcada a mano que ninguna necesidad enciende.
function cantidadElegida() {
  const { origen } = explorador();
  return estado.necesidades.size + Object.values(origen).filter((o) => o.every((x) => x === 'manual')).length;
}

export { CAPAS, CAPAS_CIUDAD, CAPAS_MAPA, COLOR, DELITOS, ESCALA_BARRIOS, ESTILO, NECESIDADES, NOTAS, NOTA_AVISOS, PREFERENCIAS, RECREACION, RUIDO, SUBTE, cantidadElegida, capasQueImportan, explorador };
