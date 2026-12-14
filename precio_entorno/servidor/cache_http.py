"""Caché HTTP, compresión y portada.

index.html pide styles.css con ?v=<hash del contenido> y los módulos de web/js/ bajo v/<hash de la carpeta>/js/: con
esa versión el navegador (y la CDN de Vercel) los guardan un año sin volver a preguntar, y un cambio cambia la URL.
La versión de los módulos va en la ruta y no en la consulta para que los `import './x.js'` relativos la hereden: así
todos los módulos de una página son de la misma versión. index.html suma un modulepreload por módulo, para que se
pidan juntos y no en cascada a medida que aparecen los import. El HTML y lo que depende de los avisos se
revalida siempre (no-cache, con ETag); la geometría de los barrios y el radar semanal se guardan un rato.
Sin Cache-Control, el navegador estimaba la vigencia por la fecha del archivo y podía usar una versión vieja del código de la web.
"""

import re
from functools import partial
from hashlib import sha256

from fastapi import HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse

VERSIONED_ASSETS = ('styles.css',)
ASSET_REF = re.compile(r'(?P<attr>href|src)="(?P<file>styles\.css)"')
MODULES = 'js'  # carpeta de los módulos ES de la web; se versiona entera
MODULE_ENTRY = re.compile(r'<script type="module" src="js/main\.js"></script>')
MODULE_PATH = re.compile(r'/v/(?P<version>\w+)/js/[a-z_]+\.js')
MODULE_NAME = re.compile(r'[a-z_]+\.js')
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
    module = MODULE_PATH.fullmatch(path)
    if (name in VERSIONED_ASSETS and request.query_params.get('v') == ctx.asset_version(name)) or (
            module and module['version'] == ctx.asset_version(MODULES)):
        response.headers['Cache-Control'] = IMMUTABLE
    elif path in API_CACHE and response.status_code == 200:
        body = b''.join([chunk async for chunk in response.body_iterator])
        return conditional(request, body, response.headers.get('content-type'), API_CACHE[path])
    else:
        response.headers['Cache-Control'] = 'no-cache'
    return response


def module_file(ctx, nombre):
    """Un módulo de web/js/. Una versión vieja en la ruta igual recibe el archivo actual, sin caché larga."""
    path = ctx.web_dir / MODULES / nombre
    if not MODULE_NAME.fullmatch(nombre) or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type='text/javascript; charset=utf-8')


def install(app, ctx):
    """Suma la ruta de los módulos versionados, el middleware de caché y, por fuera, la compresión."""
    app.get('/v/{version}/js/{nombre}', include_in_schema=False)(lambda version, nombre: module_file(ctx, nombre))
    app.middleware('http')(partial(http_cache, ctx))
    # Comprime en gzip lo que pasa de 1 KB: las capas del mapa son JSON muy repetitivo y bajan de 1,6 MB a ~200 KB.
    # Se agrega después del middleware de caché para quedar por fuera y comprimir la respuesta final. Nivel 5:
    # casi el mismo tamaño que el 9 con una fracción del tiempo de CPU.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)


def modules_tag(ctx, match):
    """La entrada de los módulos bajo su versión, precedida por un modulepreload de cada módulo."""
    version = ctx.asset_version(MODULES)
    if not version:
        return match[0]
    names = sorted(p.name for p in (ctx.web_dir / MODULES).glob('*.js'))
    preload = ''.join(f'<link rel="modulepreload" href="v/{version}/js/{n}">\n  ' for n in names if n != 'main.js')
    return f'{preload}<script type="module" src="v/{version}/js/main.js"></script>'


def index_page(ctx, request):
    """index.html con styles.css y los módulos apuntando a su versión actual."""
    html = (ctx.web_dir / 'index.html').read_text(encoding='utf-8')

    def versioned(match):
        version = ctx.asset_version(match['file'])
        return f'{match["attr"]}="{match["file"]}?v={version}"' if version else match[0]

    html = MODULE_ENTRY.sub(partial(modules_tag, ctx), ASSET_REF.sub(versioned, html))
    return conditional(request, html.encode('utf-8'), 'text/html; charset=utf-8', 'no-cache')
