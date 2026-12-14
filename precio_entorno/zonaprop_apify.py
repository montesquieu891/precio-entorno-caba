"""Avisos de Zonaprop con el actor de Apify igolaizola/zonaprop-scraper.

Zonaprop autorizó por escrito la consulta automatizada. Cada corrida lleva un tope de
gasto (maxTotalChargeUsd) y se verifica antes la tarifa vigente del actor. El actor
devuelve datos del anunciante (nombre, correos, teléfonos), la descripción y las fotos:
nunca se guardan. De la descripción solo quedan indicadores (a estrenar, apto crédito,
balcón...; ver `descripcion.py`). Solo se escriben los campos del contrato de datos, en
el mismo catálogo consolidado que las inmobiliarias, con el prefijo `zonaprop:`.

Con `--sin-ficha` el actor lee solo el listado (cerca de USD 0,001 por aviso, sin el cobro de
la ficha) y `--max-avisos 0` trae todos los avisos del barrio. Sirve para volver a ver los
avisos que ya están en la base: la importación solo actualiza su última vista, su estado y su
precio. Sin ficha, el barrio sale de la dirección y los rasgos que el resumen no menciona
quedan sin dato, no en 0.

**Avisos nuevos.** Una lectura de los más recientes de cada barrio (`--barrios todos --max-avisos 25
--sin-ficha --importar`) suma a la base los avisos recién publicados en Zonaprop. El registro guarda
`max_avisos`, y con eso `entrenamiento.dataset` los cuenta como nuevos en el mercado: entran a la prueba
hacia adelante de los modelos. Una lectura de barrios completos cuenta como stock.

El portal devuelve como mucho unos 1.000 avisos por búsqueda (`PORTAL_MAX`). Con
`--partir-ambientes`, cada barrio se busca en cuatro tramos (1, 2, 3 y 4 o más ambientes), cada
uno con su propio tope, para leer completos los barrios grandes. Los avisos sin ambientes
declarados no entran en ningún tramo. La corrida que llega al máximo queda marcada en el registro
(`tope_portal`): esa búsqueda no se leyó completa.
"""

import argparse
import json
import re
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from urllib.parse import urlsplit

from precio_entorno.actualizar import BASES
from precio_entorno.apify_client import ApifyClient
from precio_entorno.descripcion import DESCRIPTION_FIELDS, traits
from precio_entorno.importing import BARRIOS, import_listings, key, parse_listings
from precio_entorno.inmobiliarias import CATALOGS, coordinate, local_number, mob_barrio, number, record
from precio_entorno.run_pilot import apify_tokens
from precio_entorno.store import Store

ACTOR = 'igolaizola/zonaprop-scraper'
ACTOR_PATH = 'acts/' + ACTOR.replace('/', '~')
ROOT = Path(__file__).resolve().parents[1]
MAX_EVENT_USD = 0.002          # Tarifa verificada el 8/11/2026: USD 0,001 por evento.
MAX_RUN_USD = 5.0              # Tope de cada cuenta de Apify.
MIN_RUN_USD = 0.05             # Una corrida con menos saldo que esto no vale el arranque.
PORTAL_MAX = 1000              # Avisos por búsqueda que devuelve el portal (Caballito, Palermo... el 13/12).
ROOM_BANDS = ((1, 1), (2, 2), (3, 3), (4, 0))   # (mínimo, máximo) de ambientes; 0 es sin máximo.
PILOT_BARRIOS = ('Caballito', 'Almagro')
CABA_BARRIOS = tuple(sorted(set(BARRIOS.values())))
ACCOUNT_LIMIT_USD = 5.0
OPERATIONS = {'venta': ('sale', 'Venta'), 'alquiler': ('rent', 'Alquiler')}
# Códigos de características de Zonaprop.
AMBIENTES, SUP_TOTAL, SUP_CUBIERTA, EXPENSAS = 'CFT1', 'CFT100', 'CFT101', 'CFT6'
ANTIGUEDAD, COCHERAS = 'CFT5', 'CFT7'   # Zonaprop no publica estado ni piso como característica.
# Subbarrios de Zonaprop que caen en un único barrio oficial.
ZONAPROP_SUBZONES = {'almagro_sur': 'Almagro', 'parque_rivadavia': 'Caballito', 'parque_centenario': None,
                     'pompeya': 'Nueva Pompeya'}
# Nombres de barrio que el buscador de Zonaprop reconoce cuando el oficial no devuelve resultados.
SEARCH_NAMES = {'Montserrat': 'Monserrat', 'Núñez': 'Nuñez', 'Nueva Pompeya': 'Pompeya'}


def check_pricing(client):
    """Detiene la corrida si la tarifa del actor subió desde que se verificó. Devuelve el evento más caro."""
    price = client.request(ACTOR_PATH)['data']['pricingInfos'][-1]
    if price.get('pricingModel') != 'PAY_PER_EVENT':
        raise RuntimeError('Cambió el modelo de cobro del actor. Revisá la tarifa.')
    highest = 0.0
    for name, event in price['pricingPerEvent']['actorChargeEvents'].items():
        unit = event.get('eventPriceUsd')
        if unit is None:
            unit = (event.get('eventTieredPricingUsd') or {}).get('FREE', {}).get('tieredEventPriceUsd')
        if type(unit) not in (int, float) or unit > MAX_EVENT_USD:
            raise RuntimeError(f'La tarifa del evento {name} cambió ({unit}). Revisá los topes.')
        highest = max(highest, unit)
    return highest


def payload(barrio, operation, max_items, details=True, rooms=None):
    body = {'maxItems': max_items, 'fetchDetails': details, 'operation': OPERATIONS[operation][0],
            'location': barrio, 'locationType': 'neighborhood', 'propertyType': 'apartment',
            'sortBy': 'newest'}
    if rooms:
        body.update(minRooms=rooms[0], maxRooms=rooms[1])
    return body


def rooms_label(rooms):
    """(2, 2) -> '2'; (4, 0) -> '4+'; sin tramo -> None."""
    if not rooms:
        return None
    return f'{rooms[0]}+' if not rooms[1] else (str(rooms[0]) if rooms[0] == rooms[1] else f'{rooms[0]}-{rooms[1]}')


def features(item):
    """{código: valor} de las características del aviso.

    El listado omite algunos códigos cuando valen 0 (por ejemplo, cocheras); la ficha
    (`_details`) los trae, así que completa con ella lo que falta.
    """
    out = {}
    entries = (item.get('features') or []) + ((item.get('_details') or {}).get('features') or [])
    for entry in entries:
        feature = (entry or {}).get('feature') or {}
        if feature.get('feature_id') is not None and 'value' in entry:
            out.setdefault(str(feature['feature_id']), entry.get('value'))
    return out


def hierarchy(location):
    """Nombres de la jerarquía de ubicación de la ficha, del más chico al más grande."""
    names, node = [], location
    while isinstance(node, dict):
        names.append('CABA' if node.get('acronym') == 'CABA' else node.get('name') or '')
        node = node.get('parent')
    return names


def address_names(item):
    """Sin ficha, la ubicación sale de la dirección del listado: 'Pola 1100, Naón, Mataderos, Capital Federal'.

    La primera parte es la calle y se descarta: hay calles con nombre de barrio (Belgrano, Boedo).
    """
    address = str(((item.get('location') or {}).get('address') or {}).get('name') or '')
    parts = [part.strip() for part in address.split(',')]
    return parts[1:] if len(parts) > 2 else []


def zonaprop_barrio(names):
    """Primer barrio oficial de la lista de nombres, del más chico al más grande."""
    for name in names:
        sub = key(name or '')
        if sub in ZONAPROP_SUBZONES:
            return ZONAPROP_SUBZONES[sub]
        found = mob_barrio(name)
        if found:
            return found
    return None


def in_caba(names):
    return any(name == 'CABA' or key(name or '') == 'capital_federal' for name in names)


def listing_url(value):
    parts = urlsplit(str(value or ''))
    if parts.scheme == 'https' and parts.netloc in ('www.zonaprop.com.ar', 'zonaprop.com.ar'):
        return parts._replace(query='', fragment='').geturl()
    return None


def whole(value):
    """Entero no negativo escrito sin decimales ('0', '15'). Lo demás queda sin dato."""
    text = str(value if value is not None else '').strip()
    return int(text) if re.fullmatch(r'\d{1,3}', text) else None


def ars_amount(text):
    """'$ 200.000' -> 200000. Las expensas en otra moneda se descartan."""
    text = str(text or '').strip()
    if not text.startswith('$'):
        return None
    return local_number(text.lstrip('$').strip())


def adapt(item, captured_at, operation):
    """Convierte un resultado del actor al contrato. Devuelve (aviso o None, motivo)."""
    details = item.get('_details') or {}
    location = ((details.get('location') or {}).get('location')) or {}
    names = hierarchy(location) if details else address_names(item)
    pricing = item.get('pricing') or {}
    url = listing_url(item.get('url') or details.get('url'))
    pid = str(item.get('posting_id') or item.get('id') or '')
    if not url or not re.fullmatch(r'\d+', pid):
        return None, 'sin_id_o_enlace'
    if key(pricing.get('operation') or '') != key(OPERATIONS[operation][1]):
        return None, 'fuera_de_alcance'
    if key((item.get('propertyDetails') or {}).get('type') or '') != 'departamento':
        return None, 'fuera_de_alcance'
    if not in_caba(names):
        return None, 'fuera_de_caba'
    feats = features(item)
    covered, total = number(feats.get(SUP_CUBIERTA)), number(feats.get(SUP_TOTAL))
    geo = ((item.get('location') or {}).get('posting_geolocation') or {}).get('geolocation') or {}
    rooms = number(feats.get(AMBIENTES))
    # La ficha trae la descripción completa; el listado, solo un resumen.
    text = traits(details.get('title') or item.get('title'), details.get('description') or item.get('description'))
    if not details:  # Que el resumen no nombre un rasgo no prueba que falte.
        text = {column: flag or None for column, flag in text.items()}
    listing = record(
        'zonaprop', pid, url, captured_at, operation,
        price=number(pricing.get('amount')), currency=pricing.get('currency'),
        covered_area_m2=covered, total_area_m2=total if total and covered and total >= covered else None,
        rooms=int(rooms) if rooms else None, neighborhood=zonaprop_barrio(names),
        latitude=coordinate(geo.get('latitude')), longitude=coordinate(geo.get('longitude')),
        expenses=ars_amount(feats.get(EXPENSAS)),
        age_years=whole(feats.get(ANTIGUEDAD)), garages=whole(feats.get(COCHERAS)), **text)
    return listing, None if listing['neighborhood'] else 'barrio_ambiguo'


def adapt_all(items, captured_at, operation):
    listings, skipped, seen = [], {}, set()
    for item in items:
        listing, why = adapt(item, captured_at, operation)
        if why:
            skipped[why] = skipped.get(why, 0) + 1
        if listing and listing['listing_id'] not in seen:
            seen.add(listing['listing_id'])
            listings.append(listing)
    return listings, skipped


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def account_usage(client):
    return float(client.request('users/me/limits')['data'].get('current', {}).get('monthlyUsageUsd') or 0)


def pick_account(accounts, cap_usd, margin_usd, use_rest=False, ledger=None):
    """(cuenta, cliente, tope de la corrida) de la primera cuenta con saldo para correr.

    Por defecto, la cuenta tiene que poder pagar una corrida completa más el margen sin pasar
    USD 5. Con `use_rest`, la última corrida de cada cuenta se achica a lo que le queda.

    El uso que informa Apify llega con minutos de atraso: el 13/12 dos cuentas pasaron el corte
    por decidir con saldos viejos. `ledger` ({cuenta: [uso al empezar, cobrado desde entonces]})
    lleva la cuenta propia, y manda la mayor de las dos.
    """
    ledger = {} if ledger is None else ledger
    for number_, client in accounts:
        live = account_usage(client)
        start, charged = ledger.setdefault(number_, [live, 0.0])
        room = ACCOUNT_LIMIT_USD - margin_usd - max(live, start + charged)
        if room >= cap_usd:
            return number_, client, cap_usd
        if use_rest and room >= MIN_RUN_USD:
            return number_, client, round(room, 3)
    return None, None, None


def run(accounts, out, barrios, operation, max_items, cap_usd, margin_usd=0.25, details=True, use_rest=False,
        split_rooms=False):
    """Una corrida por barrio (o por barrio y tramo de ambientes), rotando de cuenta cuando una se acerca a su tope.

    `accounts` es una lista de (número de cuenta, ApifyClient). Guarda solo avisos
    adaptados y el registro de costos.
    """
    out.mkdir(parents=True, exist_ok=False)
    unit, ledger = check_pricing(accounts[0][1]), {}
    captured_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    listings, log = [], {'actor': ACTOR, 'catalogo': CATALOGS[operation], 'operacion': operation,
                         'captura': captured_at, 'cuentas': [n for n, _ in accounts],
                         'tope_por_corrida_usd': cap_usd, 'margen_por_cuenta_usd': margin_usd, 'con_ficha': details,
                         'max_avisos': max_items,
                         'partir_ambientes': split_rooms, 'corridas': []}
    for barrio, rooms in product(barrios, ROOM_BANDS if split_rooms else (None,)):
        label = barrio + (f' ({rooms_label(rooms)} amb.)' if rooms else '')
        account, client, cap = pick_account(accounts, cap_usd, margin_usd, use_rest, ledger)
        if client is None:
            log['detenido'] = f'Sin saldo en las cuentas antes de {label}.'
            write_json(out / 'registro.json', log)
            print(log['detenido'], flush=True)
            break
        run_ = client.request(f'{ACTOR_PATH}/runs', params={'maxTotalChargeUsd': cap, 'timeout': 1800,
                                                           'memory': 1024},
                              payload=payload(barrio, operation, max_items, details, rooms))['data']
        run_ = client.wait(run_['id'], max_seconds=1900)
        # Lo cobrado sale de los eventos: `usageTotalUsd` también llega atrasado.
        ledger[account][1] += sum((run_.get('chargedEventCounts') or {}).values()) * unit
        items = client.request(f"datasets/{run_['defaultDatasetId']}/items", params={'format': 'json', 'clean': 'true'})
        batch, skipped = adapt_all(items, captured_at, operation)
        listings += not_in(batch, listings)
        log['corridas'].append({'barrio': barrio, 'ambientes': rooms_label(rooms), 'cuenta': account,
                                'estado': run_['status'], 'recibidos': len(items), 'tope_portal': len(items) >= PORTAL_MAX,
                                'avisos': len(batch), 'omitidos': skipped, 'eventos': run_.get('chargedEventCounts'),
                                'tope_usd': cap, 'uso_usd': run_.get('usageTotalUsd'), 'run_id': run_['id']})
        write_json(out / 'avisos.json', listings)
        write_json(out / 'registro.json', log)
        print(f"{label}: {run_['status']} · {len(batch)} avisos" + (' · llegó al tope del portal' if len(items) >= PORTAL_MAX
                                                                  else ''), flush=True)
    return listings, log


def not_in(batch, listings):
    """Avisos de `batch` cuyo ID no está en `listings`."""
    known = {x['listing_id'] for x in listings}
    return [x for x in batch if x['listing_id'] not in known]


def by_listing_id(batch):
    """{ID: aviso}; si un ID se repite, gana el último."""
    return {x['listing_id']: x for x in batch}


def trait_total(listings, column):
    """Avisos que mencionan el rasgo."""
    return sum(x[column] or 0 for x in listings)


def reread_runs(source, clients, by_id, log):
    """Relee el dataset de cada corrida de un registro y suma sus avisos a `by_id`."""
    for entry in source['corridas']:
        # Una corrida que ya no se puede leer (cuenta sin acceso, resultados vencidos) se anota y se saltea.
        try:
            client = clients[entry.get('cuenta') or 1]
            run_ = client.request(f"actor-runs/{entry['run_id']}")['data']
            items = client.request(f"datasets/{run_['defaultDatasetId']}/items",
                                   params={'format': 'json', 'clean': 'true'})
        except (RuntimeError, KeyError) as error:
            log['corridas'].append({'barrio': entry['barrio'], 'run_id': entry['run_id'], 'error': str(error)})
            print(f"{entry['barrio']}: sin leer ({error})", flush=True)
            continue
        batch, skipped = adapt_all(items, source['captura'], source['operacion'])
        by_id.update(by_listing_id(batch))
        log['corridas'].append({'barrio': entry['barrio'], 'run_id': entry['run_id'], 'avisos': len(batch),
                                'omitidos': skipped})
        print(f"{entry['barrio']}: {len(batch)} avisos", flush=True)


def reread(registros, clients, out):
    """Vuelve a adaptar los resultados de corridas ya hechas, sin correr el actor.

    Lee el dataset de cada corrida registrada (no genera eventos cobrables) y conserva la
    fecha de captura original. `clients` es {número de cuenta: ApifyClient}. Si un aviso
    aparece en más de un registro, gana el último.
    """
    out.mkdir(parents=True, exist_ok=False)
    by_id, log = {}, {'actor': ACTOR, 'releido_de': [], 'corridas': [],
                      'nota': 'Relectura de datasets existentes, sin corridas nuevas del actor.'}
    for path in registros:
        source = json.loads(Path(path).read_text(encoding='utf-8'))
        log['releido_de'].append(Path(path).parent.name)
        reread_runs(source, clients, by_id, log)
    listings = list(by_id.values())
    log['avisos'] = len(listings)
    log['corridas_sin_leer'] = sum('error' in entry for entry in log['corridas'])
    log['con_antiguedad'] = sum(x['age_years'] is not None for x in listings)
    log['con_descripcion'] = sum(x[DESCRIPTION_FIELDS[0]] is not None for x in listings)
    log['rasgos'] = {c: trait_total(listings, c) for c in DESCRIPTION_FIELDS}
    write_json(out / 'avisos.json', listings)
    write_json(out / 'registro.json', log)
    return listings, log


def import_base(avisos, operation, base=None):
    """Importa un avisos.json a la base de la operación, como cualquier lote: los avisos nuevos generan las
    alertas de las búsquedas guardadas, y los conocidos actualizan su última vista, su estado y su precio."""
    path = Path(avisos)
    return import_listings(Store(Path(base or BASES[operation])), path.read_bytes(), path.name, CATALOGS[operation],
                           operation)


def complete_base(avisos, operation, base=None):
    """Suma a la base los datos opcionales de una relectura, solo donde la base no los tiene.

    Valida el archivo como cualquier importación. Devuelve (avisos válidos, avisos completados).
    """
    path = Path(avisos)
    listings, _ = parse_listings(path.read_bytes(), path.name, CATALOGS[operation], operation)
    return len(listings), Store(Path(base or BASES[operation])).complete_details(listings)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--barrios', nargs='+', default=list(PILOT_BARRIOS),
                        help='Barrios a buscar, o "todos" para los 48 barrios oficiales')
    parser.add_argument('--operacion', choices=sorted(OPERATIONS), default='venta')
    parser.add_argument('--max-avisos', type=int, default=25, help='Avisos por barrio (0: todos)')
    parser.add_argument('--sin-ficha', action='store_true',
                        help='Lee solo el listado, para volver a ver avisos de la base a menor costo')
    parser.add_argument('--partir-ambientes', action='store_true',
                        help='Busca cada barrio en tramos de 1, 2, 3 y 4+ ambientes, para pasar el tope del portal')
    parser.add_argument('--usar-resto', action='store_true',
                        help='Achica la última corrida de cada cuenta a lo que le queda de saldo')
    parser.add_argument('--tope-usd', type=float, default=0.5, help='Tope de gasto de cada corrida')
    parser.add_argument('--cuentas', type=int, nargs='+', default=[1],
                        help='Cuentas de Apify según el orden del .env, en orden de uso')
    parser.add_argument('--margen-usd', type=float, default=0.25, help='Saldo que se deja libre en cada cuenta')
    parser.add_argument('--salida', type=Path)
    parser.add_argument('--importar', action='store_true',
                        help='Al terminar, importa los avisos a la base de la operación (genera las alertas)')
    parser.add_argument('--ejecutar', action='store_true', help='Sin esta opción solo muestra el plan')
    parser.add_argument('--autorizacion-confirmada', action='store_true',
                        help='Confirma que Zonaprop autorizó por escrito la consulta automatizada')
    parser.add_argument('--releer', type=Path, nargs='+', metavar='REGISTRO',
                        help='Vuelve a adaptar corridas ya hechas a partir de sus registro.json, sin costo de actor')
    parser.add_argument('--completar-base', type=Path, metavar='AVISOS',
                        help='Completa la base de la operación con un avisos.json releído, sin pisar datos')
    args = parser.parse_args()
    if args.completar_base:
        valid, done = complete_base(args.completar_base, args.operacion)
        print(f'Avisos válidos: {valid} · completados en la base de {args.operacion}: {done}')
        return
    if args.releer:
        if not args.salida:
            parser.exit(1, 'Error: --releer necesita --salida.\n')
        try:
            tokens = apify_tokens()
            listings, log = reread(args.releer, {n: ApifyClient(t) for n, t in enumerate(tokens, 1)}, args.salida)
        except (ValueError, RuntimeError, OSError, KeyError) as error:
            parser.exit(1, f'Error: {error}\n')
        print(f"Avisos: {len(listings)} · con antigüedad: {log['con_antiguedad']}"
              f" · con descripción: {log['con_descripcion']}")
        return
    if args.barrios == ['todos']:
        args.barrios = [SEARCH_NAMES.get(name, name) for name in CABA_BARRIOS]
    per_listing = 0.001 if args.sin_ficha else 2 * 0.001
    searches = len(args.barrios) * (len(ROOM_BANDS) if args.partir_ambientes else 1)
    estimate = searches * (0.001 + (args.max_avisos * per_listing if args.max_avisos else args.tope_usd))
    plan = {'actor': ACTOR, 'operacion': args.operacion, 'barrios': args.barrios, 'avisos_por_barrio': args.max_avisos,
            'busquedas': searches, 'tope_por_corrida_usd': args.tope_usd, 'estimado_maximo_usd': round(estimate, 3),
            'entrada': payload(args.barrios[0], args.operacion, args.max_avisos, not args.sin_ficha,
                               ROOM_BANDS[0] if args.partir_ambientes else None)}
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    if not args.ejecutar:
        return
    if not args.autorizacion_confirmada:
        parser.exit(1, 'Error: falta --autorizacion-confirmada.\n')
    if not 0 < args.tope_usd <= 1:
        parser.exit(1, 'Error: el tope de cada corrida debe estar entre 0 y USD 1.\n')
    try:
        tokens = apify_tokens()
        if not tokens or any(not 1 <= n <= len(tokens) for n in args.cuentas):
            raise ValueError(f'Las cuentas deben estar entre 1 y {len(tokens)}.')
        accounts = [(n, ApifyClient(tokens[n - 1])) for n in args.cuentas]
        out = args.salida or ROOT / f"data/raw/zonaprop-{args.operacion}-{datetime.now():%Y%m%d-%H%M}"
        listings, log = run(accounts, out, args.barrios, args.operacion, args.max_avisos,
                            args.tope_usd, args.margen_usd, not args.sin_ficha, args.usar_resto, args.partir_ambientes)
    except (ValueError, RuntimeError, OSError) as error:
        parser.exit(1, f'Error: {error}\n')
    print(f'Avisos: {len(listings)} · Archivo: {out / "avisos.json"}')
    if args.importar and listings:
        report = import_base(out / 'avisos.json', args.operacion)
        print(f'Importados a la base de {args.operacion}: {report.added} nuevos · {report.duplicates} ya conocidos'
              f' · {report.price_changes} con precio nuevo · {report.alerts} alertas')


if __name__ == '__main__':
    main()
