"""Ruta de la portada: index.html con los archivos versionados. Sin web/index.html no se suma."""

from fastapi import APIRouter, Request

from .. import cache_http


def router(ctx):
    rutas = APIRouter()
    if not (ctx.web_dir / 'index.html').exists():
        return rutas

    @rutas.get('/', include_in_schema=False)
    @rutas.get('/index.html', include_in_schema=False)
    def index_page(request: Request):
        return cache_http.index_page(ctx, request)

    return rutas
