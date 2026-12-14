const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function runtime() {
  const context = vm.createContext({
    Intl, URLSearchParams, Set, Map, console,
    window: { matchMedia: () => ({ matches: false }), location: { search: '' } },
    localStorage: { getItem: () => null },
    document: { querySelector: () => null, querySelectorAll: () => [] },
  });
  const source = fs.readFileSync(path.join(__dirname, '../web/app.js'), 'utf8');
  vm.runInContext(source.replace(/iniciar\(\);\s*$/, ''), context);
  return (code) => JSON.parse(JSON.stringify(vm.runInContext(code, context)));
}

test('la comparación distingue cero, dato faltante y cobertura insuficiente', () => {
  const run = runtime();
  assert.equal(run("datoComparacion('verdes', null)"), 'Sin datos de entorno');
  assert.equal(run("datoComparacion('verdes', {verdes_cantidad:0, verdes_ha:0})"), '0 espacios · 0 ha');
  assert.equal(run("datoComparacion('verdes', {verdes_cantidad:0})"), 'Sin dato');
  assert.equal(run("datoComparacion('ruido', {ruido:{diurno:{alto:0}}})"), '0 % de celdas con 70 dBA o más de día');
  assert.equal(run("datoComparacion('ruido', {ruido:{diurno:{alto:null}}})"), 'Sin cobertura suficiente');
});

test('las filas siguen las preferencias y el nivel escolar elegidos', () => {
  const run = runtime();
  assert.deepEqual(run("(estado.prefs = new Set(['ruido','escuelas']), preferenciasComparacion().map(p=>p.clave))"), ['escuelas', 'ruido']);
  assert.equal(run("(estado.nivel='secundario', datoComparacion('escuelas',{escuelas:{primario:{Estatal:20},secundario:{Privada:3}}}))"), '3 de nivel secundario');
  assert.deepEqual(run("(estado.prefs.clear(), preferenciasComparacion())"), []);
});

test('sin coincidencias no se inventa mediana y la demo mantiene su identificación', () => {
  const run = runtime();
  const html = run(`estado.modo='demo'; estado.comparando=new Set(['Almagro','Caballito']);
    estado.prefs=new Set(['subte']); estado.barrios=[
      {barrio:'Almagro',coincidencias:0,avisos:3,mediana:null},
      {barrio:'Caballito',coincidencias:1,avisos:2,mediana:100000}]; renderComparacion()`);
  assert.ok(html.includes('Sin avisos que encajen'));
  assert.ok(html.includes('USD 100.000'));
  assert.ok(html.includes('Avisos ficticios de ejemplo'));
  assert.ok(html.includes('Sin datos de entorno'));
  assert.ok(!html.includes('USD 0'));
  assert.ok(!html.includes('Plazas y parques'));
});

test('cada aviso dice cuándo se vio y la nota cuenta los que quedan afuera', () => {
  const run = runtime();
  assert.equal(run("textoVisto(new Date(Date.now() - 2 * 3600e3).toISOString())"), 'Visto hoy');
  assert.equal(run("textoVisto(new Date(Date.now() - 30 * 3600e3).toISOString())"), 'Visto ayer');
  assert.equal(run("textoVisto(new Date(Date.now() - 5.5 * 86400e3).toISOString())"), 'Visto hace 5 días');
  assert.equal(run("textoVisto(null)"), '');
  const vigencia = "{vigencia: {dias: 21, referencia: '2026-12-07T12:00:00+00:00', ocultos: 4036}}";
  assert.equal(run(`(estado.modo = 'real', notaVigencia(${vigencia}))`),
    'Mostramos los avisos vistos en los 21 días previos a la última captura (7/12). '
    + 'En toda la ciudad quedan afuera 4.036 que no volvimos a ver: pueden haberse vendido o alquilado.');
  assert.equal(run(`(estado.modo = 'demo', notaVigencia(${vigencia}))`), '');
});

test('segunda opinión: el formulario se valida y la moneda sigue a la operación', () => {
  const run = runtime();
  assert.deepEqual(run(`leerOpinion({ operacion: 'venta', barrio: 'Almagro', moneda: 'ARS', precio: 'USD 118.000',
    superficie: '52', ambientes: '2', antiguedad: '' })`),
  { operacion: 'venta', aviso: { id: 'consulta', barrio: 'Almagro', moneda: 'USD', precio: 118000, superficie: 52,
    ambientes: 2, antiguedad: null } });
  assert.equal(run(`leerOpinion({ operacion: 'alquiler', barrio: 'Boedo', moneda: 'USD', precio: '700',
    superficie: '40', ambientes: '1', antiguedad: '35' }).aviso.moneda`), 'USD');
  assert.match(run(`leerOpinion({ operacion: 'venta', barrio: '', precio: '1', superficie: '1' }).error`), /barrio/);
  assert.match(run(`leerOpinion({ operacion: 'venta', barrio: 'Almagro', precio: '', superficie: '1' }).error`), /precio/);
  assert.match(run(`leerOpinion({ operacion: 'venta', barrio: 'Almagro', precio: '9', superficie: '0' }).error`), /superficie/);
  assert.match(run(`leerOpinion({ operacion: 'venta', barrio: 'Almagro', precio: '9', superficie: '40', antiguedad: '900' }).error`), /antigüedad/);
});

test('segunda opinión: el veredicto dice posición, mediana y rango, y aclara que no es una tasación', () => {
  const run = runtime();
  const aviso = { id: 'consulta', barrio: 'Almagro', moneda: 'USD', precio: 118000, superficie: 52, ambientes: 2 };
  const html = run(`renderOpinion({ n: 14, posicion: 'debajo', precio_m2: 2269, mediana_m2: 2600, p25_m2: 2350,
    p75_m2: 2800, diferencia_pct: -13, criterios: ['mismo barrio y moneda', '±1 ambiente'] }, ${JSON.stringify(aviso)}, 'venta')`);
  assert.match(html, /Más bajo que la mayoría/);
  assert.match(html, /14 avisos parecidos/);
  assert.match(html, /−13 %/);
  assert.match(html, /no es una tasación/);
  assert.match(html, /data-ver-barrio-opinion="Almagro"/);
  // Con otra operación que la de la búsqueda activa no se ofrece abrir el barrio.
  assert.doesNotMatch(run(`renderOpinion({ n: 9, posicion: 'dentro', precio_m2: 1, mediana_m2: 1, p25_m2: 1, p75_m2: 1,
    diferencia_pct: 0, criterios: [] }, ${JSON.stringify(aviso)}, 'alquiler')`), /data-ver-barrio-opinion/);
  const sin = run(`renderOpinion({ n: 3, posicion: null, motivo: 'Hay 3 avisos parecidos; hacen falta al menos 8 para comparar.' },
    ${JSON.stringify(aviso)}, 'venta')`);
  assert.match(sin, /Sin veredicto/);
  assert.match(sin, /hacen falta al menos 8/);
});
