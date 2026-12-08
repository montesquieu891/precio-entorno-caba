"""API local de la interfaz web: barrios, avisos que encajan, capas del entorno y alertas.

Se ejecuta con `python -m precio_entorno.api` y sirve la página de `web/` en http://127.0.0.1:8000.
Este archivo solo orquesta: la aplicación se arma en `precio_entorno/servidor/aplicacion.py` y las rutas,
por tema, están en `precio_entorno/servidor/rutas/`.
"""

import argparse
import threading

from .servidor.aplicacion import VERSIONED_ASSETS, create_app

__all__ = ['VERSIONED_ASSETS', 'app', 'create_app', 'main']

app = create_app()


def main():
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--puerto', type=int, default=8000)
    args = parser.parse_args()
    threading.Thread(target=app.state.warm_up, name='precalentar', daemon=True).start()
    uvicorn.run(app, host='127.0.0.1', port=args.puerto)


if __name__ == '__main__':
    main()
