"""Caché HTTP, compresión y portada.

index.html pide app.js y styles.css con ?v=<hash del contenido>: con esa versión el navegador los guarda un año
sin volver a preguntar, y un cambio en el archivo cambia la URL. El HTML y lo que depende de los avisos se
revalida siempre (no-cache, con ETag); la geometría de los barrios y el radar semanal se guardan un rato.
Sin Cache-Control, el navegador estimaba la vigencia por la fecha del archivo y podía usar un app.js viejo.
"""

import re
from functools import partial
from hashlib import sha256

from fastapi import Request, Response
from fastapi.middleware.gzip import GZipMiddleware

VERSIONED_ASSETS = ('app.js', 'styles.css')
ASSET_REF = re.compile(r'(?P<attr>href|src)="(?P<file>app\.js|styles\.css)"')
IMMUTABLE = 'public, max-age=31536000, immutable'
API_CACHE = {
    '/api/mapa/barrios': 'public, max-age=86400, stale-while-revalidate=604800',
    '/api/radar': 'public, max-age=3600, stale-while-revalidate=86400',
}


def conditional(request, body, media_type, cache_control):
    """Respuesta con ETag del contenido; devuelve 304 sin cuerpo si el navegador ya tiene esa versión."""
    etag = f'"{sha256(body).hexdigest()[:20]}"'
    headers = {'ETag': etag, 'Cache-Control': cache_control}
    if etag in (tag.strip() for tag in request.headers.get('if-none-match', '').split(',')):
        return Response(status_code=304, headers=headers)
    return Response(body, media_type=media_type, headers=headers)


async def http_cache(ctx, request: Request, call_next):
    response = await call_next(request)
    if request.method not in ('GET', 'HEAD') or 'cache-control' in response.headers:
        return response
    if response.status_code not in (200, 304):
        response.headers['Cache-Control'] = 'no-store'  # que un error no quede guardado
        return response
    path = request.url.path
    name = path.lstrip('/')
    if name in VERSIONED_ASSETS and request.query_params.get('v') == ctx.asset_version(name):
        response.headers['Cache-Control'] = IMMUTABLE
    elif path in API_CACHE and response.status_code == 200:
        body = b''.join([chunk async for chunk in response.body_iterator])
        return conditional(request, body, response.headers.get('content-type'), API_CACHE[path])
    else:
        response.headers['Cache-Control'] = 'no-cache'
    return response


def install(app, ctx):
    """Suma el middleware de caché y, por fuera, la compresión."""
    app.middleware('http')(partial(http_cache, ctx))
    # Comprime en gzip lo que pasa de 1 KB: las capas del mapa son JSON muy repetitivo y bajan de 1,6 MB a ~200 KB.
    # Se agrega después del middleware de caché para quedar por fuera y comprimir la respuesta final. Nivel 5:
    # casi el mismo tamaño que el 9 con una fracción del tiempo de CPU.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)


def index_page(ctx, request):
    """index.html con app.js y styles.css apuntando a su versión actual."""
    html = (ctx.web_dir / 'index.html').read_text(encoding='utf-8')

    def versioned(match):
        version = ctx.asset_version(match['file'])
        return f'{match["attr"]}="{match["file"]}?v={version}"' if version else match[0]

    return conditional(request, ASSET_REF.sub(versioned, html).encode('utf-8'), 'text/html; charset=utf-8', 'no-cache')
