const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function runtime(guardado = null) {
  const elements = new Map();
  const context = vm.createContext({
    Intl, URLSearchParams, Set, Map, console,
    window: { matchMedia: () => ({ matches: false }), location: { search: '' } },
    localStorage: { getItem: () => guardado },
    document: { querySelector: (id) => {
      if (!elements.has(id)) elements.set(id, { innerHTML: '', querySelector: () => null });
      return elements.get(id);
    } },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../web/app.js'), 'utf8').replace(/iniciar\(\);\s*$/, ''), context);
  return (code) => vm.runInContext(code, context);
}

// Dos barrios cuadrados de unos 2,7 km de lado, uno al lado del otro, y un tercero lejos.
const cuadrado = (lon, lat, lado = 0.03) => ({ type: 'Polygon',
  coordinates: [[[lon, lat], [lon + lado, lat], [lon + lado, lat + lado], [lon, lat + lado], [lon, lat]]] });
const FORMAS = JSON.stringify({ type: 'FeatureCollection', features: [
  { type: 'Feature', properties: { barrio: 'Oeste' }, geometry: cuadrado(-58.50, -34.65) },
  { type: 'Feature', properties: { barrio: 'Este' }, geometry: cuadrado(-58.47, -34.65) },
  { type: 'Feature', properties: { barrio: 'Lejos' }, geometry: cuadrado(-58.40, -34.56) },
] });

test('la zona guardada se valida: al menos tres puntos, todos dentro de CABA', () => {
  const run = runtime();
  assert.equal(run('zonaValida([[-58.45,-34.6],[-58.44,-34.6]])'), null);
  assert.equal(run('zonaValida([[-58.45,-34.6],[-58.44,-34.6],[-57,-34.6]])'), null); // un punto fuera de la Ciudad
  assert.equal(run('zonaValida([[-58.45,-34.6],[-58.44,-34.6],["x",-34.6]])'), null);
  assert.equal(run('zonaValida("nada")'), null);
  assert.equal(run('zonaValida(Array.from({length:41},(_, i)=>[-58.45+i*1e-4,-34.6+(i%2)*1e-3]))'), null);
  assert.equal(run('zonaValida([[-58.45,-34.6,9],[-58.44,-34.6],[-58.44,-34.59]]).length'), 3);
  assert.equal(run('zonaValida([[-58.45,-34.6,9],[-58.44,-34.6],[-58.44,-34.59]])[0].length'), 2);
});

test('la zona se recupera de localStorage al cargar la página', () => {
  const zona = [[-58.45, -34.6], [-58.44, -34.6], [-58.44, -34.59]];
  assert.equal(runtime(JSON.stringify({ zona }))('estado.zona.length'), 3);
  assert.equal(runtime(JSON.stringify({ zona: zona.slice(0, 2) }))('estado.zona'), null);
});

test('un aviso está en la zona solo si su punto cae adentro', () => {
  const run = runtime();
  run('var z=[[-58.46,-34.62],[-58.44,-34.62],[-58.44,-34.60],[-58.46,-34.60]]');
  assert.equal(run('enZona(-58.45,-34.61,z)'), true);
  assert.equal(run('enZona(-58.43,-34.61,z)'), false);
  assert.equal(run('enZona(null,null,z)'), false);
});

test('se consultan los barrios que la zona toca, incluso una franja angosta que los cruza', () => {
  const run = runtime();
  run(`var formas=${FORMAS}`);
  // Adentro de Oeste, lejos de los bordes.
  assert.deepEqual([...run('barriosDeZona([[-58.49,-34.64],[-58.485,-34.64],[-58.485,-34.635]],formas)')], ['Oeste']);
  // Cruza el límite entre Oeste y Este.
  assert.deepEqual([...run('barriosDeZona([[-58.48,-34.64],[-58.46,-34.64],[-58.46,-34.63],[-58.48,-34.63]],formas)')], ['Oeste', 'Este']);
  // Franja angosta que atraviesa Este de punta a punta: ningún vértice adentro, ningún vértice del barrio en la franja.
  assert.deepEqual([...run('barriosDeZona([[-58.456,-34.67],[-58.455,-34.67],[-58.455,-34.61],[-58.456,-34.61]],formas)')], ['Este']);
  // La zona contiene a Lejos entero.
  assert.deepEqual([...run('barriosDeZona([[-58.41,-34.57],[-58.36,-34.57],[-58.36,-34.52],[-58.41,-34.52]],formas)')], ['Lejos']);
});

test('un barrio a menos de 500 m de la zona también se consulta, por los puntos aproximados', () => {
  const run = runtime();
  run(`var formas=${FORMAS}`);
  // Zona en Oeste a unos 300 m del límite con Este (0,003° de longitud ≈ 275 m).
  assert.deepEqual([...run('barriosDeZona([[-58.48,-34.64],[-58.473,-34.64],[-58.473,-34.635],[-58.48,-34.635]],formas)')], ['Oeste', 'Este']);
});

test('la sección de la zona resume los avisos, avisa los que no tienen punto y aclara que la zona no se envía', () => {
  const run = runtime();
  run(`estado.zona=[[-58.46,-34.62],[-58.44,-34.62],[-58.44,-34.60]];estado.zonaInfo={barrios:['Almagro','Boedo'],sinUbicacion:3};
    estado.zonaAvisos=[{id:'a',barrio:'Almagro',precio:100000,moneda:'USD',superficie:40,ambientes:2,ubicacion:'publicada',lat:-34.61,lon:-58.45,comparacion:null},
      {id:'b',barrio:'Boedo',precio:90000,moneda:'USD',superficie:38,ambientes:2,ubicacion:'aproximada',lat:-34.61,lon:-58.45,comparacion:null}]`);
  const html = run('seccionZona()');
  assert.ok(html.includes('2 avisos encajan'));
  assert.ok(html.includes('Almagro y Boedo'));
  assert.ok(html.includes('Ubicación aprox.'));
  assert.ok(html.includes('3 avisos de esos barrios no tienen un punto'));
  assert.ok(html.includes('Lüga no la recibe'));
  assert.ok(html.includes('data-ubicar="a"'));
  run('estado.zonaAvisos=[];estado.zonaInfo={barrios:[],sinUbicacion:0}');
  assert.ok(run('seccionZona()').includes('Ningún aviso que encaja tiene su punto dentro de tu zona'));
  run('estado.cargandoZona=true');
  assert.ok(run('seccionZona()').includes('Buscando los avisos'));
  run('estado.zona=null');
  assert.equal(run('seccionZona()'), '');
});

test('sin barrio elegido, el mapa muestra los avisos de la zona; con barrio, los del barrio', () => {
  const run = runtime();
  run("estado.zona=[[-58.46,-34.62],[-58.44,-34.62],[-58.44,-34.60]];estado.zonaAvisos=[{id:'z'}];estado.avisos=[{id:'b'}]");
  assert.equal(run('avisosEnMapa()[0].id'), 'z');
  run("estado.seleccionado='Almagro'");
  assert.equal(run('avisosEnMapa()[0].id'), 'b');
  run('estado.seleccionado=null;estado.zona=null');
  assert.equal(run('avisosEnMapa().length'), 0);
});
