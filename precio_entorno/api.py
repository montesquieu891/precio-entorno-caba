"""API local de la interfaz web: barrios, avisos que encajan, capas del entorno y alertas.

Se ejecuta con `python -m precio_entorno.api` y sirve la página de `web/` en http://127.0.0.1:8000.
Este archivo solo arma la aplicación: la lógica está en `precio_entorno/servidor/` y las rutas, por tema, en
`precio_entorno/servidor/rutas/`.
"""

import argparse
import threading
from functools import partial

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .servidor import cache_http, delitos, rutas, seguridad
from .servidor.contexto import Contexto

VERSIONED_ASSETS = cache_http.VERSIONED_ASSETS


def create_app(documentacion=True, **opciones):
    """Arma la aplicación. Las opciones (rutas de bases y carpetas, webhook, intérprete) son las de `Contexto`.
    Con `documentacion=False` (la web publicada) no se sirven /api/docs ni el esquema OpenAPI."""
    ctx = Contexto(**opciones)
    app = FastAPI(title='Lüga', docs_url='/api/docs' if documentacion else None, redoc_url=None,
                  openapi_url='/api/openapi.json' if documentacion else None)
    app.state.ctx = ctx
    seguridad.install(app, ctx)
    cache_http.install(app, ctx)
    for grupo in rutas.GRUPOS:
        app.include_router(grupo.router(ctx))
    app.state.warm_up = partial(delitos.warm_up, ctx)
    if ctx.web_dir.exists():
        app.mount('/', StaticFiles(directory=ctx.web_dir, html=True), name='web')
    return app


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
