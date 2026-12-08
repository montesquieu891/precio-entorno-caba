"""Arma la aplicación FastAPI: seguridad, caché HTTP, rutas por tema y la página de `web/`."""

from functools import partial

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import cache_http, delitos, rutas, seguridad
from .contexto import Contexto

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
