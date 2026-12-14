"""Alertas de avisos nuevos: qué campos viajan y cómo se agrupan y se cuentan en un correo por búsqueda.

Es dominio puro, sin red ni proveedor: lo usan el Actor de alertas (que no necesita hablar con Make) y
`make_webhook` (que arma el cuerpo para Make). Solo viajan datos del aviso: búsqueda, ID, barrio, precio,
superficie, ambientes y enlace; nunca datos personales.
"""

import html

from precio_entorno.contrato import BARRIOS, key

# Una búsqueda puede seguir varios barrios en el mismo campo «barrio»: «Almagro, Caballito». Así la planilla de
# Make y el correo no cambian, y el Actor sigue capturando por sitio, no por barrio: más barrios no cuestan más.
# Vive acá y no en contrato.py porque contrato.py también va en el Actor de analytics, que no lo usa (PatternTree C8).
SEPARADOR_BARRIOS = ', '
MAX_BARRIOS = 5


def official_neighborhoods(value):
    """Barrios oficiales de un texto como «almagro, Caballito», sin repetir y en su orden.

    Devuelve None si no hay ninguno, si alguno no es oficial o si son más de MAX_BARRIOS.
    """
    found = [BARRIOS.get(key(part)) for part in str(value or '').split(',') if part.strip()]
    unique = tuple(dict.fromkeys(found))
    return unique if unique and None not in unique and len(unique) <= MAX_BARRIOS else None


ALERT_FIELDS = ('operacion', 'busqueda', 'aviso', 'barrio', 'precio', 'moneda', 'precio_usd', 'expensas_ars',
                'superficie_m2', 'ambientes', 'url')


def money(value, currency):
    """Monto con separador de miles argentino: USD 110.000."""
    if value is None:
        return '—'
    return f"{currency or 'USD'} {value:,.0f}".replace(',', '.')


def describe_search(search):
    """Texto corto de una búsqueda guardada, para el asunto y el cuerpo del correo."""
    rooms = f"{search['rooms']} ambientes" + (' o más' if search.get('or_more', search.get('rooms_or_more')) else '')
    return (f"{search['neighborhood']} · hasta {money(search['budget'], search.get('currency'))} · "
            f"{search['min_area']:g} m² o más · {rooms}")


def _line(alert):
    parts = [alert['barrio'], money(alert['precio'], alert['moneda'])]
    if alert.get('expensas_ars'):
        parts.append(f"expensas {money(alert['expensas_ars'], 'ARS')}")
    parts += [f"{alert['superficie_m2']:g} m²" if alert.get('superficie_m2') is not None else '— m²',
              f"{alert['ambientes']} amb."]
    return ' · '.join(str(p) for p in parts)


POSICIONES = {'debajo': 'Más bajo que la mayoría', 'dentro': 'En línea', 'arriba': 'Más alto que la mayoría'}


def verdict(comparison, currency):
    """El juicio sobre el precio, con las mismas palabras que la ficha de la web: «En línea · USD 2.110/m², −3 % vs.
    la mediana de 14 parecidos (USD 2.180/m²)». Vacío si no hay comparación o si hubo pocos parecidos."""
    if not comparison or not comparison.get('posicion'):
        return ''
    pct = comparison['diferencia_pct']
    sign = '+' if pct > 0 else '−' if pct < 0 else ''
    noun = 'parecido' if comparison['n'] == 1 else 'parecidos'
    return (f"{POSICIONES[comparison['posicion']]} · {money(comparison['precio_m2'], currency)}/m², {sign}{abs(pct)} % "
            f"vs. la mediana de {comparison['n']} {noun} ({money(comparison['mediana_m2'], currency)}/m²)")


def _link(url):
    """Enlace solo si la URL es absoluta http(s); el texto del aviso nunca se interpreta como HTML.

    Se compara el prefijo en vez de usar urllib: así el dominio no importa nada que PatternTree cuente como red.
    """
    if url and url.lower().startswith(('http://', 'https://')):
        return f'<a href="{html.escape(url, quote=True)}">Ver aviso</a>'
    return ''


def _copies(alert):
    """Enlaces a las otras publicaciones del mismo inmueble, si las hay."""
    links = [_link(url).replace('Ver aviso', 'otra publicación') for url in alert.get('tambien_en') or []]
    links = [link for link in links if link]
    return f" · también en {', '.join(links)}" if links else ''


def group(alerts, searches=(), method=''):
    """Agrupa las alertas por búsqueda y arma asunto, texto y HTML para un solo correo por búsqueda."""
    known = {s['id']: s for s in searches}
    groups = {}
    for alert in alerts:
        groups.setdefault(alert['busqueda'], []).append(alert)
    return [search_email(search_id, items, known.get(search_id), method) for search_id, items in groups.items()]


def _verdict_html(alert):
    text = verdict(alert.get('comparacion'), alert.get('moneda'))
    return f'<br><em>{html.escape(text)}</em>' if text else ''


def _verdict_text(alert):
    text = verdict(alert.get('comparacion'), alert.get('moneda'))
    return f'\n  {text}' if text else ''


def search_email(search_id, items, search, method=''):
    """Asunto, texto y HTML del correo de una búsqueda con sus avisos nuevos.

    Si los avisos traen `comparacion` (la de la web, ver `servidor.barrios.compare_listings`), cada uno dice si su
    precio por m² está más bajo, en línea o más alto que el de sus parecidos, y el pie explica cómo se compara
    (`method`, el texto que manda la web). Sin comparación, el correo es el de siempre.
    """
    description = describe_search(search) if search else f'Búsqueda {search_id}'
    noun = 'aviso nuevo' if len(items) == 1 else 'avisos nuevos'
    rows = ''.join(f'<li>{html.escape(_line(a))} {_link(a.get("url"))}{_copies(a)}{_verdict_html(a)}</li>' for a in items)
    compared = method and any(verdict(a.get('comparacion'), a.get('moneda')) for a in items)
    footer = f'Frente a parecidos: {method}' if compared else 'Precios de publicación, no tasaciones.'
    return {
        'busqueda': search_id, 'descripcion': description, 'cantidad': len(items),
        'asunto': f'{len(items)} {noun} · {description}',
        'texto': '\n'.join(f"- {_line(a)}{_verdict_text(a)}\n  {a.get('url') or ''}" for a in items)
                 + f'\n\n{footer}',
        'html': (f'<p><strong>{html.escape(description)}</strong></p><ul>{rows}</ul>'
                 f'<p>{html.escape(footer)}</p>'),
        'avisos': [a['aviso'] for a in items],
    }


def dedupe(alerts, previous, inmueble_of):
    """Una alerta por inmueble y búsqueda: (alertas que quedan, cuántas se descartaron).

    El mismo departamento publicado en dos portales, o dos veces en uno, es un solo aviso nuevo para quien busca.
    - Si la búsqueda ya recibió ese inmueble en una corrida anterior (`previous`: pares (búsqueda, aviso)), la
      alerta se descarta: no es nuevo.
    - Si llega varias veces en la misma corrida, queda la primera (por ID) con los enlaces de las otras en
      `tambien_en`.
    `inmueble_of` es {aviso: inmueble} (`entrenamiento.entidades`); un aviso que no está es su propio inmueble.
    Sin mapa (vacío) no se deduplica nada.
    """
    if not inmueble_of:
        return list(alerts), 0
    seen = {(search, inmueble_of.get(listing, listing)) for search, listing in previous}
    groups = {}
    for alert in sorted(alerts, key=lambda a: str(a['aviso'])):
        groups.setdefault((alert['busqueda'], inmueble_of.get(alert['aviso'], alert['aviso'])), []).append(alert)
    kept = [with_copies(items) for key, items in groups.items() if key not in seen]
    return kept, len(alerts) - len(kept)


def with_copies(items):
    """La primera alerta de un inmueble, con los enlaces de sus otras publicaciones."""
    return {**items[0], 'tambien_en': [a['url'] for a in items[1:] if a.get('url')]}


def alert_row(alert):
    """Solo los campos de una alerta que viajan a Make (y las otras publicaciones del inmueble, si las hay)."""
    copies = {'tambien_en': alert['tambien_en']} if alert.get('tambien_en') else {}
    return {**{k: alert.get(k) for k in ALERT_FIELDS}, **copies}
