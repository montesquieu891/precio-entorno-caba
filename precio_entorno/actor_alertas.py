"""Núcleo del Actor de alertas: captura, descarta lo ya visto y cruza con las búsquedas.

Make lanza el Actor con las búsquedas activas, sin datos personales: solo número,
operación, barrio, presupuesto, moneda, superficie y ambientes. El Actor captura los
sitios autorizados con el cliente educado de siempre, valida los avisos con las reglas
de `importing`, descarta los IDs ya vistos en corridas anteriores y devuelve un ítem por
búsqueda con avisos nuevos, con el resumen listo para el correo.

Este módulo no depende del SDK de Apify: recibe el estado y devuelve el estado nuevo,
para poder probarlo sin red. `actor_main` hace la entrada y salida en Apify.
"""

import json
import tempfile
from datetime import datetime, timezone
from itertools import chain
from pathlib import Path

from precio_entorno.contrato import MAX_BARRIOS, SEPARADOR_BARRIOS, official_neighborhoods
from precio_entorno.importing import BARRIOS, CURRENCIES, OPERATIONS, parse_listings
from precio_entorno.inmobiliarias import CATALOGS, DEFAULT_SITES, PoliteClient, listing_ids, run_capture
from precio_entorno.alertas import ALERT_FIELDS, group
from precio_entorno.matching import matches

OFFICIAL = frozenset(BARRIOS.values())
MAX_SEARCHES = 200
# Plazo de captura, contado desde que arranca el Actor. Make espera la corrida 300 s como mucho: si no termina
# antes, no lee el dataset y esas alertas se pierden (TECH-DEBT D8). Con el plazo, el sitio que no llegó queda
# «detenido» y sus avisos no se marcan vistos: salen en la corrida siguiente. Deja margen para un pedido en curso
# (hasta 60 s con su reintento) y para publicar; `salud.MAX_RUN_S` (240 s) avisa si igual se acerca al corte.
CAPTURE_BUDGET_S = 180
MAX_LISTINGS_PER_SITE = 200


async def publish(push_data, save_seen, items, new_seen, date):
    """Publica los avisos nuevos y recién después los marca como vistos.

    El orden hace la entrega «al menos una vez»: si la publicación falla, los IDs no quedan
    guardados y la corrida siguiente vuelve a alertarlos. Al revés, un fallo entre los dos
    pasos perdería la alerta sin que nadie lo note. `push_data` y `save_seen` son corrutinas
    del SDK (`Actor.push_data` y el guardado en el almacén con nombre).
    """
    if items:
        await push_data(items)
    for operation, ids in new_seen.items():
        await save_seen(operation, {'actualizado': date, 'ids': ids})


def _int(value, name, minimum=1, maximum=10**9):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        raise ValueError(f'«{name}» debe ser un número entero.')
    if not minimum <= value <= maximum:
        raise ValueError(f'«{name}» debe estar entre {minimum} y {maximum}.')
    return int(value)


def parse_searches(raw):
    """Valida las búsquedas de la entrada. Una búsqueda inválida detiene la corrida con un mensaje claro."""
    if not isinstance(raw, list) or not raw:
        raise ValueError('La entrada necesita al menos una búsqueda en «busquedas».')
    if len(raw) > MAX_SEARCHES:
        raise ValueError(f'Como máximo {MAX_SEARCHES} búsquedas por corrida.')
    searches, ids = [], set()
    for n, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise ValueError(f'La búsqueda {n} no es un objeto.')
        operation = item.get('operacion', 'venta')
        if operation not in OPERATIONS:
            raise ValueError(f'Búsqueda {n}: operación desconocida «{operation}».')
        neighborhoods = official_neighborhoods(item.get('barrio', ''))
        if neighborhoods is None:
            raise ValueError(f'Búsqueda {n}: «{item.get("barrio")}» no es un barrio oficial de CABA '
                             f'ni una lista de hasta {MAX_BARRIOS} separados por coma.')
        currency = CURRENCIES[operation].get(str(item.get('moneda', 'USD')).strip().upper())
        if currency is None:
            raise ValueError(f'Búsqueda {n}: moneda no válida para {operation}.')
        search_id = item.get('id')
        if type(search_id) not in (int, str) or not str(search_id).strip() or search_id in ids:
            raise ValueError(f'Búsqueda {n}: falta un «id» único.')
        ids.add(search_id)
        searches.append({
            'id': search_id, 'operation': operation, 'neighborhood': SEPARADOR_BARRIOS.join(neighborhoods),
            'neighborhoods': neighborhoods, 'currency': currency,
            'budget': _int(item.get('presupuesto'), 'presupuesto'),
            'min_area': _int(item.get('superficie', 1), 'superficie', maximum=2000),
            'rooms': _int(item.get('ambientes', 1), 'ambientes', maximum=20),
            'or_more': bool(item.get('ambientesOMas', False)),
        })
    return searches


def parse_input(raw):
    """Entrada completa del Actor, con valores por defecto prudentes."""
    if not isinstance(raw, dict):
        raise ValueError('La entrada debe ser un objeto JSON.')
    if raw.get('autorizacionConfirmada') is not True:
        raise ValueError('Falta «autorizacionConfirmada»: solo se capturan sitios con permiso de lectura.')
    sites = raw.get('sitios') or list(DEFAULT_SITES)
    unknown = [s for s in sites if s not in DEFAULT_SITES]
    if unknown:
        raise ValueError(f'Sitios no habilitados para el Actor: {", ".join(map(str, unknown))}.')
    return {
        'searches': parse_searches(raw.get('busquedas')),
        'sites': list(dict.fromkeys(sites)),
        'max_listings': _int(raw.get('maxAvisosPorSitio', 50), 'maxAvisosPorSitio', maximum=MAX_LISTINGS_PER_SITE),
        'alert_first': bool(raw.get('alertarPrimeraCorrida', False)),
    }


def _alert(listing, search):
    alert = {'operacion': search['operation'], 'busqueda': search['id'], 'aviso': listing['id'],
             'barrio': listing['neighborhood'], 'precio': listing['price'], 'moneda': listing['currency'],
             'precio_usd': listing['price'], 'expensas_ars': listing.get('expenses'),
             'superficie_m2': listing['covered_area'], 'ambientes': listing['rooms'], 'url': listing['url']}
    return {k: alert[k] for k in ALERT_FIELDS}


def run(config, seen, client=None, echo=print, workdir=None, now=None, deadline=None, compare=None):
    """Corre una vez. `seen` es {operación: lista de IDs ya vistos o None si nunca corrió}.

    `deadline` (un instante de `time.monotonic()`) corta la captura de las operaciones que ya tienen línea de
    base. La primera corrida de una operación no tiene plazo: no alerta, así que no hay nada que perder, y
    cortarla dejaría avisos viejos sin marcar que la corrida siguiente tomaría por nuevos.

    `compare(operación, avisos)` es opcional: devuelve la comparación de la web para los avisos nuevos que encajan
    (`{'metodo': ..., 'comparaciones': {id: ...}}`) y el correo la muestra. Si falla, las alertas salen igual, sin
    el juicio sobre el precio, y el resumen lo dice en `operaciones[op]['comparacion']`.

    Devuelve los ítems del dataset (uno por búsqueda con avisos nuevos), el estado nuevo
    de IDs vistos por operación y un resumen de la corrida. Un sitio bloqueado no frena la
    corrida: queda `parcial`. Un fallo inesperado de una operación se informa como `error`
    y su estado de IDs vistos no se toca, para no perder avisos.
    """
    now = now or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    searches = config['searches']
    summary = {'fecha': now, 'estado': 'ok', 'error': None, 'busquedas': len(searches),
               'busquedas_con_avisos': 0, 'alertas': 0, 'operaciones': {}}
    items, new_seen = [], {}
    client = client or PoliteClient()
    with tempfile.TemporaryDirectory() as temp:
        base = Path(workdir or temp)
        operations = sorted({s['operation'] for s in searches})
        for operation in operations:
            op, seen_ids, fresh = _capture_operation(operation, seen.get(operation), config, base / operation,
                                                     client, echo, deadline)
            summary['operaciones'][operation] = op
            if 'error' in op:
                summary['estado'], summary['error'] = 'error', op['error']
                continue
            if incomplete(op['sitios']) and summary['estado'] == 'ok':
                summary['estado'] = 'parcial'
            new_seen[operation] = seen_ids
            if op['linea_base']:
                continue
            found_items = _search_items(operation, searches, fresh, compare, op, echo)
            items += found_items
            summary['busquedas_con_avisos'] += len(found_items)
            summary['alertas'] += alert_count(found_items)
    return items, new_seen, summary


def _capture_operation(operation, previous, config, folder, client, echo, deadline=None):
    """Captura y valida los avisos de una operación. `previous` son sus IDs ya vistos, o None si nunca corrió.

    Devuelve (op, vistos, nuevos): `op` es el resumen de la operación; `vistos`, los IDs que quedan vistos;
    `nuevos`, los avisos válidos que no se habían visto. Si la captura falla, `op` trae el error y los otros
    dos son None: el estado de IDs vistos no se toca.
    """
    known = frozenset(previous or ())
    op = {'linea_base': previous is None and not config['alert_first']}
    client.deadline = None if op['linea_base'] else deadline
    try:
        raw, log = run_capture(config['sites'], config['max_listings'], folder, client=client,
                               known=known, echo=echo, operation=operation)
        listings, report = parse_listings(json.dumps(raw).encode(), 'avisos.json', CATALOGS[operation],
                                          operation)
    except Exception as error:  # noqa: BLE001 - se informa en el resumen y en el estado de la corrida
        op['error'] = f'{type(error).__name__}: {error}'[:300]
        echo(f'{operation}: error · {op["error"]}')
        return op, None, None
    fresh = _fresh(listings, known)
    # Se guardan también los IDs descartados, para no volver a pedir su ficha en cada corrida.
    seen_ids = sorted(known.union(listing_ids(raw)))
    op.update(sitios=site_states(log), leidos=report.read, validos=len(listings), descartados=report.discarded,
              nuevos=len(fresh))
    if op['linea_base']:
        echo(f'{operation}: primera corrida, {len(seen_ids)} IDs quedan como línea de base')
    return op, seen_ids, fresh


def site_states(log):
    return {s: v['estado'] for s, v in log['sitios'].items()}


def incomplete(sites_status):
    """Si algún sitio no terminó completo (bloqueado o con error)."""
    return any(v != 'completo' for v in sites_status.values())


def alert_count(items):
    return sum(len(item['alertas']) for item in items)


def _found(fresh, search):
    """Alertas de los avisos nuevos que cumplen la búsqueda."""
    return [_alert(l, search) for l in fresh if l['neighborhood'] in search['neighborhoods']
            and matches(l, search['budget'], search['min_area'], search['rooms'], search['currency'],
                        search['or_more'])]


def _fresh(listings, known):
    """Avisos que no estaban entre los vistos, sin repetir ID."""
    fresh, ids = [], set()
    for listing in listings:
        if listing['id'] not in known and listing['id'] not in ids:
            ids.add(listing['id'])
            fresh.append(listing)
    return fresh


def _search_items(operation, searches, fresh, compare=None, op=None, echo=print):
    """Un ítem por cada búsqueda de la operación que tiene avisos nuevos que la cumplen."""
    mine = [s for s in searches if s['operation'] == operation]
    found = {s['id']: _found(fresh, s) for s in mine}
    method = _add_comparisons(operation, fresh, found, compare, op if op is not None else {}, echo)
    items = []
    for search in mine:
        if found[search['id']]:
            summary_item, = group(found[search['id']], [search], method)
            items.append({'operacion': operation, **summary_item, 'alertas': found[search['id']]})
    return items


def _add_comparisons(operation, fresh, found, compare, op, echo):
    """Suma a cada alerta la comparación de su aviso con los parecidos de la web. Devuelve el texto del método.

    Se pide una sola vez por operación, con los avisos nuevos que encajan en alguna búsqueda.
    """
    alerts = list(chain.from_iterable(found.values()))
    wanted = {a['aviso'] for a in alerts}
    if not compare or not wanted:
        return ''
    listings = [l for l in fresh if l['id'] in wanted]
    try:
        answer = compare(operation, listings)
        comparisons = answer['comparaciones']
    except Exception as error:  # noqa: BLE001 - sin comparación, el correo sale igual
        op['comparacion'] = f'sin comparación: {type(error).__name__}: {error}'[:300]
        echo(f'{operation}: {op["comparacion"]}')
        return ''
    for alert in alerts:
        if comparisons.get(alert['aviso']):
            alert['comparacion'] = comparisons[alert['aviso']]
    op['comparacion'] = f'{sum(1 for c in comparisons.values() if c.get("posicion"))} de {len(listings)} con posición'
    return answer.get('metodo') or ''
