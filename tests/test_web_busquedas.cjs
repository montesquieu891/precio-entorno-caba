/* Alertas guardadas en el navegador (la web publicada, TECH-DEBT D5), sin navegador ni solicitudes. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function runtime(info = { busquedas: 'navegador' }) {
  const guardado = new Map();
  const element = () => ({
    innerHTML: '', hidden: false, value: '', textContent: '', options: [], classList: { toggle() {} },
    querySelector: () => null, setAttribute() {}, add() {},
  });
  const context = vm.createContext({
    URLSearchParams, Intl, Set, Map, console, Option: class {},
    window: { matchMedia: () => ({ matches: false }), location: { search: '' } },
    localStorage: { getItem: (k) => guardado.get(k) ?? null, setItem: (k, v) => guardado.set(k, String(v)) },
    document: { querySelector: element, querySelectorAll: () => [] },
    ResizeObserver: class { observe() {} },
    maplibregl: {
      Map: class {
        constructor() { this.touchZoomRotate = { disableRotation() {} }; }
        addControl() {} on() {} getSource() { return null; }
      },
      NavigationControl: class {}, Popup: class { on() { return this; } remove() { return this; } },
    },
  });
  const source = fs.readFileSync(path.join(__dirname, '../web/app.js'), 'utf8');
  vm.runInContext(source.replace(/iniciar\(\);\s*$/, ''), context);
  vm.runInContext(`estado.info = ${JSON.stringify(info)};`, context);
  return (code) => JSON.parse(JSON.stringify(vm.runInContext(code, context) ?? null));
}

const BUSQUEDA = { modo: 'real', operacion: 'venta', barrio: 'Caballito', presupuesto: 120000, superficie: 40,
  ambientes: 2, moneda: 'USD', ambientes_o_mas: false };

test('una alerta nueva se guarda con su fecha y una repetida no se suma', () => {
  const run = runtime();
  const primera = run(`agregarBusquedaLocal([], ${JSON.stringify(BUSQUEDA)}, new Date('2026-12-10T12:00:00Z'))`);
  assert.equal(primera.creada, true);
  assert.equal(primera.lista[0].desde, '2026-12-10T12:00:00.000Z');
  assert.match(primera.lista[0].id, /^[a-z0-9]+-[a-z0-9]+$/);
  const repetida = run(`agregarBusquedaLocal(${JSON.stringify(primera.lista)}, ${JSON.stringify(BUSQUEDA)})`);
  assert.deepEqual([repetida.creada, repetida.lista.length], [false, 1]);
  // Los mismos filtros en alquiler son otra alerta.
  const alquiler = run(`agregarBusquedaLocal(${JSON.stringify(primera.lista)}, ${JSON.stringify({ ...BUSQUEDA, operacion: 'alquiler' })})`);
  assert.deepEqual([alquiler.creada, alquiler.lista.length], [true, 2]);
});

test('al servidor van solo las del modo y la operación, sin esos dos campos y como mucho 50', () => {
  const run = runtime();
  const lista = [
    ...Array.from({ length: 52 }, (_, i) => ({ ...BUSQUEDA, presupuesto: 100000 + i, id: `v${i}`, desde: 'x' })),
    { ...BUSQUEDA, operacion: 'alquiler', id: 'a', desde: 'x' },
    { ...BUSQUEDA, modo: 'demo', id: 'd', desde: 'x' },
  ];
  const pedidas = run(`busquedasParaPedir(${JSON.stringify(lista)}, 'real', 'venta')`);
  assert.equal(pedidas.length, 50);
  assert.deepEqual([pedidas[0].id, pedidas.at(-1).id], ['v2', 'v51']);
  assert.equal('modo' in pedidas[0] || 'operacion' in pedidas[0], false);
});

test('guardar en el navegador escribe la lista y sobrevive a una lectura nueva', () => {
  const run = runtime();
  run(`Object.assign(estado, { modo: 'real', operacion: 'venta', seleccionado: 'Caballito', presupuesto: 120000,
    superficie: 40, ambientes: 2, moneda: 'USD', ambientesOMas: false })`);
  assert.equal(run('guardarEnNavegador()'), true);
  assert.equal(run('guardarEnNavegador()'), false);
  assert.equal(run('leerBusquedasLocales().length'), 1);
  assert.equal(run('busquedasEnNavegador()'), true);
});

test('con la base del servidor no se usa el navegador', () => {
  assert.equal(runtime({ busquedas: 'servidor' })('busquedasEnNavegador()'), false);
});

test('la búsqueda guarda lo que te importa; una repetida se queda con lo último y al servidor no va', () => {
  const run = runtime();
  run(`Object.assign(estado, { modo: 'real', operacion: 'venta', seleccionado: 'Caballito', presupuesto: 120000,
    superficie: 40, ambientes: 2, moneda: 'USD', ambientesOMas: false,
    necesidades: new Set(['sin_auto']), prefs: new Set(['verdes']), apagadas: new Set(['trenes']),
    lugarFijo: { nombre: 'Casa', lon: -58.44, lat: -34.6 } })`);
  run('guardarEnNavegador()');
  assert.deepEqual(run('leerBusquedasLocales()[0].perfil'), { necesidades: ['sin_auto'], prefs: ['verdes'], apagadas: ['trenes'] });
  run(`estado.necesidades = new Set(['tranquilo']); guardarEnNavegador()`);
  const lista = run('leerBusquedasLocales()');
  assert.equal(lista.length, 1);
  assert.deepEqual(lista[0].perfil.necesidades, ['tranquilo']);
  assert.equal(JSON.stringify(lista).includes('Casa'), false);   // el lugar fijo no viaja con la búsqueda
  assert.equal('perfil' in run(`busquedasParaPedir(leerBusquedasLocales(), 'real', 'venta')[0]`), false);
});

test('abrir una búsqueda guardada vuelve a sus filtros y a su perfil, sin claves desconocidas', () => {
  const run = runtime();
  run(`aplicarBusquedaGuardada({ barrio: 'Almagro', presupuesto: 95000, moneda: 'USD', superficie: 50, ambientes: 3,
    ambientes_o_mas: true, perfil: { necesidades: ['familia', 'inventada'], prefs: ['subte', 'x'], apagadas: ['salud'] } })`);
  assert.deepEqual(run(`({ p: estado.presupuesto, s: estado.superficie, a: estado.ambientes, mas: estado.ambientesOMas,
    n: [...estado.necesidades], prefs: [...estado.prefs], ap: [...estado.apagadas] })`),
  { p: 95000, s: 50, a: 3, mas: true, n: ['familia'], prefs: ['subte'], ap: ['salud'] });
  // Sin perfil (búsquedas de antes o de la base del servidor), lo que te importa queda como estaba.
  run(`aplicarBusquedaGuardada({ barrio: 'Almagro', presupuesto: 80000, moneda: 'USD', superficie: 40, ambientes: 2 })`);
  assert.deepEqual(run('[estado.presupuesto, [...estado.necesidades]]'), [80000, ['familia']]);
  assert.match(run(`textoPerfil({ necesidades: ['sin_auto', 'tranquilo'] })`), /Te importaba: Me muevo sin auto y Necesito un lugar tranquilo/);
  assert.equal(run('textoPerfil(undefined)'), '');
});

test('la alerta suma barrios en comparación y parecidos, hasta 5, y los guarda en un solo campo', () => {
  const run = runtime();
  run(`Object.assign(estado, { modo: 'real', operacion: 'venta', seleccionado: 'Almagro', presupuesto: 120000,
    superficie: 40, ambientes: 2, moneda: 'USD', ambientesOMas: false, comparando: new Set(['Almagro', 'Boedo']),
    parecidos: { barrio: 'Almagro', datos: [{ barrio: 'Boedo' }, { barrio: 'Caballito' }, { barrio: 'Flores' },
      { barrio: 'Palermo' }, { barrio: 'Chacarita' }, { barrio: 'Colegiales' }, { barrio: 'Núñez' }], error: '' } })`);
  assert.deepEqual(run(`candidatosAlerta('Almagro')`), ['Boedo', 'Caballito', 'Flores', 'Palermo', 'Chacarita', 'Colegiales']);
  assert.equal(run('textoBarriosAlerta()'), 'Almagro');
  run(`['Boedo', 'Caballito', 'Flores', 'Palermo', 'Chacarita'].forEach((n) => estado.alertaExtra.add(n))`);
  assert.deepEqual(run('barriosAlerta()'), ['Almagro', 'Boedo', 'Caballito', 'Flores', 'Palermo']);
  const html = run(`renderBarriosAlerta('Almagro')`);
  assert.match(html, /data-alerta-barrio="Colegiales" disabled/);   // lleno: no se puede sumar otro
  assert.match(html, /data-alerta-barrio="Boedo" checked/);
  run('guardarEnNavegador()');
  assert.equal(run('leerBusquedasLocales()[0].barrio'), 'Almagro, Boedo, Caballito, Flores, Palermo');
  // Sin barrios para sumar, no hay casillas.
  assert.equal(run(`estado.comparando = new Set(); estado.parecidos = { barrio: null, datos: null, error: '' }; renderBarriosAlerta('Almagro')`), '');
});
