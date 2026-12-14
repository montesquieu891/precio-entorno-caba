const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { CARPETA, ordenDeEvaluacion } = require('./ayudas/web_app.cjs');

const modulos = () => fs.readdirSync(CARPETA).filter((n) => n.endsWith('.js')).sort();
const leer = (nombre) => fs.readFileSync(path.join(CARPETA, nombre), 'utf8');

test('main.js llega a todos los módulos de web/js', () => {
  assert.deepEqual([...ordenDeEvaluacion()].sort(), modulos());
});

test('ningún módulo reasigna una variable que importa (los import son de solo lectura)', () => {
  const problemas = [];
  for (const nombre of modulos()) {
    const texto = leer(nombre);
    const importados = [...texto.matchAll(/^import \{([^}]*)\}/gm)].flatMap(([, lista]) => lista.split(',').map((n) => n.trim()));
    for (const variable of importados) {
      const v = variable.replace(/\$/g, '\\$');
      // `x = …`, `x += …`, `x++`, `++x`. No cuenta una declaración local con el mismo nombre (`const x = …`), que tapa
      // al import sin tocarlo, ni `++x.campo` (cambia una propiedad) ni `--x` dentro de un nombre de CSS.
      const asignacion = new RegExp(`(?<!(?:const|let|var)\\s+)(?<![\\w$.])${v}\\s+[-+*/]?=\\s`
        + `|(?<![\\w$.])${v}(?:\\+\\+|--)|(?<![\\w$-])(?:\\+\\+|--)${v}(?![\\w$.])`);
      if (asignacion.test(texto.replace(/^import .*$/gm, ''))) problemas.push(`${nombre}: ${variable}`);
    }
  }
  assert.deepEqual(problemas, []);
});

test('los módulos se enlazan y se evalúan en el orden del navegador sin errores', async () => {
  // Lo mínimo del navegador que usa el código al cargarse. Cada import tiene que tener su export (si no, falla el
  // enlace) y ninguna constante se puede leer antes de definirse al recorrer los ciclos entre módulos.
  const nada = () => null;
  const ventana = { matchMedia: () => ({ matches: false, addEventListener: nada }), location: { search: '' }, addEventListener: nada };
  Object.assign(globalThis, {
    window: ventana,
    localStorage: { getItem: nada, setItem: nada },
    document: { querySelector: nada, querySelectorAll: () => [], addEventListener: nada },
  });
  // Lo mismo que main.js, sin llamar a iniciar().
  const entrada = leer('main.js');
  const imports = [...entrada.matchAll(/^import .*'\.\/([a-z_]+\.js)';$/gm)].map(([, n]) => n);
  assert.deepEqual(imports, ['estado.js', 'inicio.js']);
  for (const nombre of imports) await import(pathToFileURL(path.join(CARPETA, nombre)).href);
  const { iniciar } = await import(pathToFileURL(path.join(CARPETA, 'inicio.js')).href);
  assert.equal(typeof iniciar, 'function');
});
