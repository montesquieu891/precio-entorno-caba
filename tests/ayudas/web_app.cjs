// Arma el código de la web (los módulos ES de web/js/) como un solo script, para las pruebas con `vm`.
// Sigue el orden en que el navegador evalúa los módulos: desde main.js, cada import antes que quien lo importa, y un
// módulo ya empezado no se vuelve a entrar (así se resuelven los ciclos). Saca los import/export y la llamada a
// iniciar() de main.js. Todo queda en un mismo ámbito global, con los mismos nombres que usa la web.
const fs = require('node:fs');
const path = require('node:path');

const CARPETA = path.join(__dirname, '../../web/js');
const IMPORT = /^import\s+(?:\{[^}]*\}\s+from\s+)?'\.\/([a-z_]+\.js)';\s*$/gm;
const EXPORT = /^export\s+\{[^}]*\};\s*$/gm;

function ordenDeEvaluacion(entrada = 'main.js') {
  const orden = [];
  const vistos = new Set();
  const visitar = (nombre) => {
    if (vistos.has(nombre)) return;
    vistos.add(nombre);
    const texto = fs.readFileSync(path.join(CARPETA, nombre), 'utf8');
    for (const [, dependencia] of texto.matchAll(IMPORT)) visitar(dependencia);
    orden.push(nombre);
  };
  visitar(entrada);
  return orden;
}

function codigoWeb() {
  const partes = ordenDeEvaluacion().map((nombre) => {
    const texto = fs.readFileSync(path.join(CARPETA, nombre), 'utf8').replace(IMPORT, '').replace(EXPORT, '');
    return nombre === 'main.js' ? texto.replace(/^iniciar\(\);\s*$/m, '') : texto;
  });
  return `'use strict';\n${partes.join('\n')}`;
}

module.exports = { CARPETA, codigoWeb, ordenDeEvaluacion };
