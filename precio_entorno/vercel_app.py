"""Entrada de la interfaz web en Vercel (`[tool.vercel] entrypoint`).

En Vercel el disco es de solo lectura salvo /tmp. Al arrancar, cada instancia copia las bases reales a /tmp y
las abre desde ahí; la demo se crea también en /tmp. Esas copias son de solo lectura para la web: la base que
cuenta sigue siendo la local, que actualiza `actualizar.py`. Las búsquedas guardadas viven en el navegador de cada
persona (`busquedas_en_navegador`), porque una instancia la comparten todos los visitantes y se recicla sola. El
alta con mail se manda a Make igual que en local: la hoja «Búsquedas» es la fuente de los correos.

La carpeta que se despliega la arma `scripts/preparar_vercel.py`.
"""

import os
import shutil
from pathlib import Path

TMP = Path(os.environ.get('PRECIO_ENTORNO_TMP', '/tmp/precio-entorno'))
# Matplotlib (solo se usa matplotlib.path) necesita una carpeta de configuración con escritura.
os.environ.setdefault('MPLCONFIGDIR', str(TMP / 'matplotlib'))

from .api import create_app  # noqa: E402 - después de fijar MPLCONFIGDIR
from .bases import ROOT  # noqa: E402

BASES = ('real.sqlite3', 'real-alquiler.sqlite3')


def writable_bases(source=ROOT / 'data/local', target=TMP):
    """Copia a `target` las bases que todavía no están ahí y devuelve la ruta de la base real de venta."""
    target.mkdir(parents=True, exist_ok=True)
    for name in BASES:
        if (source / name).exists() and not (target / name).exists():
            shutil.copyfile(source / name, target / name)
    return target / 'real.sqlite3'


app = create_app(documentacion=False, demo_path=TMP / 'demo.sqlite3', real_path=writable_bases(),
                 busquedas_en_navegador=True)
