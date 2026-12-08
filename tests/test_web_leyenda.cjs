// Golden master de renderLeyenda: fija el HTML de la leyenda en una matriz de estados, antes de partirla en
// funciones (fase 4, docs/TECH-DEBT.md). El archivo tests/leyenda_golden.json se revisa como código: si un
// cambio de la leyenda es buscado, se regenera con LEYENDA_ACTUALIZAR=1 node --test tests/test_web_leyenda.cjs
// y el diff del JSON muestra qué cambió.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const GOLDEN = path.join(__dirname, 'leyenda_golden.json');

function runtime() {
  const elements = new Map();
  const context = vm.createContext({
    Intl, URLSearchParams, Set, Map, console,
    window: { matchMedia: () => ({ matches: false }), location: { search: '' } },
    localStorage: { getItem: () => null },
    document: { querySelector: (id) => {
      if (!elements.has(id)) elements.set(id, { innerHTML: '', querySelector: () => null });
      return elements.get(id);
    } },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../web/app.js'), 'utf8').replace(/iniciar\(\);\s*$/, ''), context);
  return (code) => { vm.runInContext(`${code}; renderLeyenda();`, context); return elements.get('#leyenda').innerHTML; };
}

const BARRIOS = "estado.barriosCargados=true;estado.barrios=["
  + "{barrio:'Almagro',coincidencias:7,entorno:{ruido:{nocturno:{alto:0.4}}}},"
  + "{barrio:'Caballito',coincidencias:2,entorno:{ruido:{nocturno:{alto:0.1}}}},"
  + "{barrio:'Boedo',coincidencias:0}]";
const ALMAGRO = "estado.seleccionado='Almagro'";
const capa = (clave, datos) => `estado.capas=new Set(['${clave}']);estado.capasDatos[claveCapa('${clave}')]=${datos}`;
const CON_DATOS = "{disponible:true,features:[{properties:{line:'B',kind:'cine'}},{properties:{line:'A',kind:'cine'}}]}";
const CLAVES = ['subte', 'verdes', 'escuelas', 'salud', 'estacionamiento', 'clubes', 'gimnasios', 'ciclovias', 'ecobici',
  'bibliotecas', 'rampas', 'universidades', 'trenes', 'recreacion', 'colectivos', 'riesgo', 'ruido'];

function cases() {
  const out = {
    'cargando barrios': '',
    'cargando avisos': `${ALMAGRO};estado.cargandoAvisos='Almagro'`,
    'barrios con avisos': BARRIOS,
    'barrios sin avisos': "estado.barriosCargados=true;estado.barrios=[{barrio:'Boedo',coincidencias:0}]",
    'barrios por ruido': `${BARRIOS};estado.necesidades=new Set(['tranquilo']);estado.ordenBarrios='ruido'`,
    'barrios por lugar fijo': `${BARRIOS};estado.necesidades=new Set(['lugar_fijo']);estado.ordenBarrios='lugar';`
      + "estado.lugarFijo={nombre:'Trabajo',lon:-58.42,lat:-34.61}",
    'barrio sin capas': ALMAGRO,
    'pines exactos y aproximados': `${ALMAGRO};estado.avisos=[{id:'a',ubicacion:'exacta'},{id:'b',ubicacion:'aproximada'}]`,
    'pines con criterios': `${ALMAGRO};estado.necesidades=new Set(['sin_escaleras']);`
      + "estado.avisos=[{id:'a',ubicacion:'exacta',piso:0},{id:'b',ubicacion:'exacta',piso:3},{id:'c',piso:0}]",
    'pines con criterios y ninguno cumple': `${ALMAGRO};estado.necesidades=new Set(['sin_escaleras']);`
      + "estado.avisos=[{id:'b',ubicacion:'exacta',piso:3}]",
    'ruido de día': `${ALMAGRO};${capa('ruido', '{features:[{}]}')};estado.ruido='diurno'`,
    'delitos sin datos': `${ALMAGRO};estado.capas=new Set(['delitos']);estado.delitosDatos={disponible:false,motivo:'Sin archivo.'}`,
    'delitos pendientes': `${ALMAGRO};estado.capas=new Set(['delitos'])`,
    'delitos por año con pin': `${ALMAGRO};estado.capas=new Set(['delitos']);estado.delitos.anio=2025;`
      + "estado.delitosDatos={disponible:true,inmueble:'x',celdas:{corte:4,features:[]}}",
    'delitos persistencia': `${ALMAGRO};estado.capas=new Set(['delitos']);estado.delitos.anio='persistencia';`
      + 'estado.delitosDatos={disponible:true,anios:[2024,2025],celdas:{features:[]}}',
    'varias capas y cajas abiertas': `${ALMAGRO};estado.capas=new Set(['subte','verdes','delitos']);`
      + `estado.capasDatos[claveCapa('subte')]=${CON_DATOS};estado.capasDatos[claveCapa('verdes')]=${CON_DATOS};`
      + 'estado.leyendaAbierta=true;estado.leyendaCerrada=true',
  };
  for (const clave of CLAVES) {
    out[`${clave} con datos`] = `${ALMAGRO};${capa(clave, CON_DATOS)}`;
    out[`${clave} pendiente`] = `${ALMAGRO};estado.capas=new Set(['${clave}'])`;
    out[`${clave} no disponible`] = `${ALMAGRO};${capa(clave, '{disponible:false,features:[]}')}`;
    out[`${clave} vacía`] = `${ALMAGRO};${capa(clave, '{disponible:true,features:[]}')}`;
  }
  return out;
}

function render() {
  return Object.fromEntries(Object.entries(cases()).map(([nombre, codigo]) => [nombre, runtime()(codigo)]));
}

test('renderLeyenda produce el mismo HTML que el golden master en cada estado', () => {
  const actual = render();
  if (process.env.LEYENDA_ACTUALIZAR === '1' || !fs.existsSync(GOLDEN)) {
    fs.writeFileSync(GOLDEN, `${JSON.stringify(actual, null, 1)}\n`);
  }
  const golden = JSON.parse(fs.readFileSync(GOLDEN, 'utf8'));
  assert.deepEqual(Object.keys(actual), Object.keys(golden));
  for (const nombre of Object.keys(golden)) assert.equal(actual[nombre], golden[nombre], nombre);
});

test('el golden master cubre cada rama de la leyenda', () => {
  const golden = JSON.parse(fs.readFileSync(GOLDEN, 'utf8'));
  const textos = {
    'cargando barrios': 'Cargando barrios', 'barrios con avisos': '7 avisos', 'barrios sin avisos': 'Ningún barrio',
    'barrios por ruido': 'Menos ruido de noche', 'barrios por lugar fijo': 'Cerca de tu lugar fijo',
    'barrio sin capas': 'No hay capas de entorno activas', 'pines exactos y aproximados': 'Aproximado',
    'pines con criterios': 'Según lo que necesitás', 'subte con datos': 'Con ascensor informado',
    'recreacion con datos': 'Cine', 'delitos sin datos': 'Sin archivo.', 'delitos por año con pin': 'Pin del aviso',
  };
  for (const [nombre, texto] of Object.entries(textos)) assert.ok(golden[nombre].includes(texto), `${nombre}: ${texto}`);
});
