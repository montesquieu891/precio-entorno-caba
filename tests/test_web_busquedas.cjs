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
