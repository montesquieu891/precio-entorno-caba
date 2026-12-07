"""Cabeceras de seguridad de todas las respuestas.

La política de contenido (CSP) deja cargar código solo desde este sitio y desde unpkg (MapLibre, con hash de
integridad en index.html y app.js). El mapa base sale de CARTO; las tipografías, de Google Fonts. MapLibre arma
sus workers desde un blob. El script en línea de index.html (fija la altura de la barra antes del primer pintado)
se autoriza por su hash, que se calcula del archivo: si se edita, el hash se actualiza solo.
Los estilos en línea quedan permitidos porque la interfaz pinta colores y anchos con atributos style.
"""

import base64
import re
from functools import partial
from hashlib import sha256

from fastapi import Request

INLINE_SCRIPT = re.compile(r'<script>(.*?)</script>', re.S)
DOCS = ('/api/docs', '/api/docs/oauth2-redirect')
CARTO = 'https://basemaps.cartocdn.com https://tiles.basemaps.cartocdn.com'
FIXED = {
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    # «Usar mi ubicación» pide la posición desde la propia página; nada más.
    'Permissions-Policy': 'geolocation=(self), camera=(), microphone=(), payment=()',
}


def inline_hashes(html):
    return tuple(f"'sha256-{base64.b64encode(sha256(code.encode('utf-8')).digest()).decode()}'"
                 for code in INLINE_SCRIPT.findall(html))


def policy(script_hashes=()):
    directives = {
        'default-src': "'self'",
        'script-src': ' '.join(("'self'", 'https://unpkg.com', *script_hashes)),
        'style-src': "'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com",
        'font-src': "'self' https://fonts.gstatic.com",
        'img-src': f"'self' data: blob: {CARTO}",
        'connect-src': f"'self' {CARTO}",
        'worker-src': 'blob:',
        'child-src': 'blob:',
        'object-src': "'none'",
        'base-uri': "'self'",
        'form-action': "'self'",
        'frame-ancestors': "'none'",
    }
    return '; '.join(f'{name} {value}' for name, value in directives.items())


def page_policy(ctx):
    """CSP con los hashes de los scripts en línea de index.html; se recalcula si el archivo cambia."""
    index = ctx.web_dir / 'index.html'
    try:
        stat = index.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
    except FileNotFoundError:
        stamp = None
    hit = ctx.cache.get('csp')
    if hit is None or hit[0] != stamp:
        hashes = inline_hashes(index.read_text(encoding='utf-8')) if stamp else ()
        hit = ctx.cache['csp'] = (stamp, policy(hashes))
    return hit[1]


async def security_headers(ctx, request: Request, call_next):
    response = await call_next(request)
    for name, value in FIXED.items():
        response.headers.setdefault(name, value)
    if request.url.path not in DOCS:  # la documentación interactiva carga Swagger desde jsDelivr
        response.headers.setdefault('Content-Security-Policy', page_policy(ctx))
    return response


def install(app, ctx):
    app.middleware('http')(partial(security_headers, ctx))
