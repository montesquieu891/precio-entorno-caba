"""Alertas de avisos nuevos: qué campos viajan y cómo se agrupan y se cuentan en un correo por búsqueda.

Es dominio puro, sin red ni proveedor: lo usan el Actor de alertas (que no necesita hablar con Make) y
`make_webhook` (que arma el cuerpo para Make). Solo viajan datos del aviso: búsqueda, ID, barrio, precio,
superficie, ambientes y enlace; nunca datos personales.
"""

import html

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


def group(alerts, searches=()):
    """Agrupa las alertas por búsqueda y arma asunto, texto y HTML para un solo correo por búsqueda."""
    known = {s['id']: s for s in searches}
    groups = {}
    for alert in alerts:
        groups.setdefault(alert['busqueda'], []).append(alert)
    return [search_email(search_id, items, known.get(search_id)) for search_id, items in groups.items()]


def search_email(search_id, items, search):
    """Asunto, texto y HTML del correo de una búsqueda con sus avisos nuevos."""
    description = describe_search(search) if search else f'Búsqueda {search_id}'
    noun = 'aviso nuevo' if len(items) == 1 else 'avisos nuevos'
    rows = ''.join(f'<li>{html.escape(_line(a))} {_link(a.get("url"))}{_copies(a)}</li>' for a in items)
    return {
        'busqueda': search_id, 'descripcion': description, 'cantidad': len(items),
        'asunto': f'{len(items)} {noun} · {description}',
        'texto': '\n'.join(f"- {_line(a)}\n  {a.get('url') or ''}" for a in items),
        'html': (f'<p><strong>{html.escape(description)}</strong></p><ul>{rows}</ul>'
                 '<p>Precios de publicación, no tasaciones.</p>'),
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
