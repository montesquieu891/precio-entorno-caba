"""Arma la carpeta que se despliega en Vercel, con el código confirmado y los datos locales.

    python scripts/preparar_vercel.py              # solo arma .vercel-build/
    python scripts/preparar_vercel.py --desplegar  # la arma y la despliega a producción

`--desplegar` corre la CLI sin acceso al repositorio Git: si la CLI adjunta el commit, Vercel bloquea el
despliegue porque el autor del commit no es miembro del proyecto.

- Código: lo confirmado en HEAD (`git archive`), no el árbol de trabajo, para no publicar cambios a medias.
  Solo viajan los módulos que alcanza la web desde `precio_entorno.vercel_app` (`web_modules`): los análisis del
  capstone, Make, Apify y Streamlit quedan fuera. Se suma `precio_entorno/vercel_app.py` del disco por si todavía
  no se confirmó.
- Datos: las bases reales (copiadas con la API de respaldo de SQLite, consistentes aunque estén abiertas),
  las capas del mapa, el catálogo de cocheras, los CSV anuales del Mapa del Delito y el radar. No se copian `.env`, crudos de
  captura ni la app de Streamlit.
- Índice de delitos: se arma dentro del paquete (`data/local/indice_delitos.json`), porque en Vercel el disco es de
  solo lectura y sin él cada arranque relee los CSV.
- Conserva `.vercel/`, donde la CLI guarda a qué proyecto está vinculada la carpeta.

Los datos reales son para uso privado: el proyecto de Vercel tiene que tener activa la protección con
Vercel Authentication (ver docs/despliegue-vercel.md).
"""

import ast
import io
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from itertools import chain
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.vercel-build'
CODE = ('web', 'data/fixtures')
PACKAGE = 'precio_entorno'
ENTRY = 'precio_entorno.vercel_app'
DATA = {
    'data/processed/entorno': '*',
    'data/processed/valuaciones': '*.json',  # referencias del modelo e índice por barrio (precio_entorno.valuaciones)
    'data/local/radar': '**/*',
    'data/local': 'cocheras.json',  # catálogo autorizado de cocheras mensuales (docs/cocheras.md)
    'data/raw': 'delitos_20[0-9][0-9].csv',
}
BASES = ('real.sqlite3', 'real-alquiler.sqlite3')
VERCEL_CLI = 'vercel@65.15.0'
PYPROJECT = '''[project]
name = "precio-entorno-caba"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["fastapi>=0.115,<1", "numpy>=1.26,<3", "matplotlib>=3.8,<4", "httpx>=0.27,<1"]

[tool.vercel]
entrypoint = "precio_entorno.vercel_app:app"
'''
VERCEL_JSON = '''{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "functions": {
    "precio_entorno/vercel_app.py": {
      "includeFiles": "{data/**,web/**}",
      "excludeFiles": "{tests/**,**/__pycache__/**}"
    }
  }
}
'''


def clean(out):
    out.mkdir(exist_ok=True)
    for child in out.iterdir():
        if child.name == '.vercel':
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()


def module_file(name):
    """Archivo de un módulo del paquete, o None si el nombre no es un módulo (por ejemplo, una clase importada)."""
    base = ROOT / name.replace('.', '/')
    return next((path for path in (base.with_suffix('.py'), base / '__init__.py') if path.is_file()), None)


def import_targets(node, package):
    """Nombres que importa un nodo. `from .x import y` da x y x.y, porque y puede ser un submódulo."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if not isinstance(node, ast.ImportFrom):
        return []
    parts = package.split('.')[:len(package.split('.')) - node.level + 1] if node.level else []
    base = '.'.join(parts + ([node.module] if node.module else []))
    return [base] + [f'{base}.{alias.name}' for alias in node.names]


def imported_names(path, name):
    """Lo que importa un módulo, también dentro de funciones, y el paquete que lo contiene."""
    package = name if path.name == '__init__.py' else name.rpartition('.')[0]
    tree = ast.parse(path.read_text(encoding='utf-8'))
    return [package, *chain.from_iterable(import_targets(node, package) for node in ast.walk(tree))]


def web_modules():
    """Archivos del paquete que alcanza la web desde su entrada, siguiendo las importaciones."""
    found, pending = {}, [ENTRY]
    while pending:
        name = pending.pop()
        path = name not in found and name.split('.')[0] == PACKAGE and module_file(name)
        if path:
            found[name] = path
            pending += imported_names(path, name)
    return sorted(found.values())


def export_code(out):
    modules = [path.relative_to(ROOT).as_posix() for path in web_modules()]
    modules.remove('precio_entorno/vercel_app.py')
    archive = subprocess.run(['git', 'archive', '--format=tar', 'HEAD', *CODE, *modules], cwd=ROOT,
                             capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(out, filter='data')
    shutil.copyfile(ROOT / 'precio_entorno/vercel_app.py', out / 'precio_entorno/vercel_app.py')
    print(f'Código: {len(modules) + 1} módulos de la web')


def copy_data(out):
    found = chain.from_iterable((ROOT / folder).glob(pattern) for folder, pattern in DATA.items())
    paths = [path for path in found if path.is_file()]
    for path in paths:
        target = out / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    (out / 'data/local').mkdir(parents=True, exist_ok=True)
    for name in BASES:
        source = ROOT / 'data/local' / name
        if not source.exists():
            sys.exit(f'Falta {source}. Importá primero el catálogo real.')
        with sqlite3.connect(source) as src, sqlite3.connect(out / 'data/local' / name) as dst:
            src.backup(dst)
            # Las búsquedas y alertas locales son de quien despliega: la web publicada guarda las de cada persona
            # en su navegador y no debe mostrar estas.
            dst.execute('DELETE FROM alerts')
            dst.execute('DELETE FROM searches')
        dst.close()
        src.close()


def build_crime_index(out):
    """Arma el índice de delitos dentro del paquete, con el código y los CSV del paquete.

    En Vercel el disco es de solo lectura: si el índice no viaja armado, cada arranque relee los CSV (unos 8 s).
    Se arma con el código exportado de HEAD para que la firma coincida con la que calcula la función en Vercel.
    """
    codigo = ('import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; '
              'from precio_entorno import concentracion as c; o = Path(sys.argv[1]); '
              "i = c.load_index(c.source_paths(o / 'data/raw'), o / 'data/local/indice_delitos.json'); "
              'print(len(i.events))')
    eventos = subprocess.run([sys.executable, '-I', '-c', codigo, str(out)], capture_output=True, text=True, check=True)
    print(f'Índice de delitos armado: {int(eventos.stdout.strip()):,} registros'.replace(',', '.'))


def deploy(out):
    if not (out / '.vercel/project.json').exists():
        sys.exit('La carpeta no está vinculada a un proyecto de Vercel. Ver docs/despliegue-vercel.md.')
    # Sin Git a la vista, la CLI no adjunta el commit (ver la nota del principio).
    env = dict(os.environ, GIT_DIR=str(out / '.sin-git'), GIT_CEILING_DIRECTORIES=str(out.parent))
    npx = shutil.which('npx') or sys.exit('Falta npx (Node.js).')
    subprocess.run([npx, '-y', VERCEL_CLI, 'deploy', '--prod', '--yes', '--cwd', str(out)], env=env, check=True)


def main():
    clean(OUT)
    export_code(OUT)
    copy_data(OUT)
    build_crime_index(OUT)
    (OUT / 'pyproject.toml').write_text(PYPROJECT, encoding='utf-8')
    (OUT / '.python-version').write_text('3.13\n', encoding='utf-8')
    (OUT / 'vercel.json').write_text(VERCEL_JSON, encoding='utf-8')
    size = sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file() and '.vercel' not in p.parts)
    print(f'Carpeta lista: {OUT} ({size / 1e6:.1f} MB)')
    if '--desplegar' in sys.argv[1:]:
        deploy(OUT)


if __name__ == '__main__':
    main()
