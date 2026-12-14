"""Contrato de datos de los avisos: cómo se lee y se valida un archivo del catálogo.

Lo comparten el producto (`importing`, que además guarda en la base) y el Actor de analytics, que copia
este archivo a su carpeta. Por eso no importa nada del resto del paquete.
"""

import csv
import io
import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime


def key(value):
    plain = unicodedata.normalize('NFKD', str(value))
    return ''.join(c for c in plain if not unicodedata.combining(c)).strip().lower().replace('-', '_').replace(' ', '_')


BARRIOS = {key(name): name for name in (
    'Agronomía|Almagro|Balvanera|Barracas|Belgrano|Boedo|Caballito|Chacarita|Coghlan|'
    'Colegiales|Constitución|Flores|Floresta|La Boca|La Paternal|Liniers|Mataderos|'
    'Monte Castro|Montserrat|Nueva Pompeya|Núñez|Palermo|Parque Avellaneda|Parque Chacabuco|'
    'Parque Chas|Parque Patricios|Puerto Madero|Recoleta|Retiro|Saavedra|San Cristóbal|'
    'San Nicolás|San Telmo|Vélez Sarsfield|Versalles|Villa Crespo|Villa del Parque|'
    'Villa Devoto|Villa General Mitre|Villa Lugano|Villa Luro|Villa Ortúzar|Villa Pueyrredón|'
    'Villa Real|Villa Riachuelo|Villa Santa Rita|Villa Soldati|Villa Urquiza'
).split('|')}

# Una búsqueda puede seguir varios barrios en el mismo campo «barrio»: «Almagro, Caballito». Así la planilla de
# Make y el correo no cambian, y el Actor sigue capturando por sitio, no por barrio: más barrios no cuestan más.
SEPARADOR_BARRIOS = ', '
MAX_BARRIOS = 5


def official_neighborhoods(value):
    """Barrios oficiales de un texto como «almagro, Caballito», sin repetir y en su orden.

    Devuelve None si no hay ninguno, si alguno no es oficial o si son más de MAX_BARRIOS.
    """
    found = [BARRIOS.get(key(part)) for part in str(value or '').split(',') if part.strip()]
    unique = tuple(dict.fromkeys(found))
    return unique if unique and None not in unique and len(unique) <= MAX_BARRIOS else None
BARRIOS.update({
    'boca': 'La Boca', 'paternal': 'La Paternal', 'monserrat': 'Montserrat',
    'villa_gral._mitre': 'Villa General Mitre',
})

# Columna de la base → (nombre en castellano, patrones sobre texto sin tildes ni mayúsculas).
TRAITS = {
    'new_build': ('a_estrenar', (r'\b(a|para) estrenar\b', r'\bnunca habitad[oa]\b')),
    'needs_renovation': ('a_reciclar', (r'\b(a|para) (reciclar|refaccionar|remodelar|renovar)\b',
                                         r'\b(necesita|requiere) (refacciones|reciclaje|arreglos)\b')),
    'mortgage_eligible': ('apto_credito', (r'\bapt[oa]s?\s+(a\s+|para\s+)?(credito|hipotec\w*)\b',
                                           r'\bacepta\s+credito\b')),
    'balcony': ('balcon', (r'\bbalcon(es)?\b',)),
    'terrace': ('terraza', (r'\bterrazas?\b',)),
    'patio': ('patio', (r'\bpatio(s)?\b(?!\s+de\s+(luz|aire))',)),
    'amenities': ('amenities', (r'\bamenities\b', r'\b(pileta|piscina|gimnasio|gym|solarium)\b',
                                r'\bs\.?u\.?m\.?(?=[\s,.;)]|$)', r'\bsalon de usos multiples\b')),
    'bright': ('luminoso', (r'\bluminos[oa]s?\b', r'\b(muy buena|mucha|excelente) (luz|luminosidad)\b')),
    'rear_facing': ('contrafrente', (r'\bcontra\s*-?\s*frente\b', r'\bc/\s?frente\b')),
    # Accesibilidad: sirven para la necesidad «Evitar escaleras» de la web, no para los análisis de precio
    # (ver PRICE_FIELDS). «Sin ascensor» se guarda aparte porque decirlo es un dato, no la falta de uno.
    'elevator': ('ascensor', (r'\bascensor(es)?\b', r'\belevador(es)?\b')),
    'stairs_only': ('sin_ascensor', (r'\bsin ascensor(es)?\b', r'\bno (tiene|posee|cuenta con|hay) ascensor(es)?\b',
                                     r'\bpor escaleras?\b(?! (y|o) (por )?(ascensor|elevador))')),
    'step_free': ('acceso_sin_escalones', (r'\bsin escalones\b', r'\bacceso a nivel\b', r'\brampa de (acceso|ingreso)\b',
                                           r'\b(apto|accesible|preparado) (para )?(silla de ruedas|personas con movilidad reducida)\b')),
    # Alquiler: el contrato ajusta cada tres meses o menos. Se lee desde el 12/12/2026, solo lo usa el modelo
    # de alquiler cuando haya cobertura (ver RENT_FIELDS en descripcion.py) y no entra en los análisis de venta.
    'frequent_adjustment': ('ajuste_frecuente', (
        r'\b(ajust\w*|actualiza\w*|aumento\w*)\s+(mensual|bimestral|trimestral)(es)?\b',
        r'\b(ajust\w*|actualiza\w*|aumenta\w*)\s+cada\s+(1|2|3|un|uno|dos|tres)\s+mes(es)?\b')),
}

# Rangos plausibles para departamentos en venta en CABA. Un separador de miles
# leído como decimal ("105.000" -> 105) queda fuera de rango y se descarta.
PRICE_USD = (10_000, 10_000_000)
COVERED_AREA_M2 = (10, 2_000)
TOTAL_AREA_M2 = (10, 10_000)
ROOMS = (1, 20)
PRICE_PER_M2_USD = (200, 20_000)

# Alquileres: precio mensual publicado, en pesos o en dólares, sin conversión.
OPERATIONS = ('venta', 'alquiler')
USD_ALIASES = {'USD': 'USD', 'U$S': 'USD', 'US$': 'USD'}
CURRENCIES = {
    'venta': USD_ALIASES,
    'alquiler': {**USD_ALIASES, 'ARS': 'ARS', '$': 'ARS', 'AR$': 'ARS', 'ARS$': 'ARS', 'PESOS': 'ARS'},
}
PRICE_RANGES = {('venta', 'USD'): PRICE_USD, ('alquiler', 'ARS'): (50_000, 50_000_000),
                ('alquiler', 'USD'): (100, 30_000)}
# Datos opcionales del edificio y la unidad (hoy solo los publican algunas fuentes).
AGE_YEARS = (0, 200)
GARAGES = (0, 10)
FLOOR = (0, 80)
# Estado de la propiedad, con las etiquetas que usan las fuentes llevadas a una sola escala.
CONDITIONS = {
    'a_estrenar': 'a estrenar', 'nuevo': 'a estrenar', 'en_construccion': 'en construcción',
    'en_pozo': 'en construcción', 'de_pozo': 'en construcción',
    'excelente': 'excelente', 'muy_bueno': 'muy bueno', 'bueno': 'bueno', 'regular': 'regular',
    'reciclado': 'reciclado', 'a_reciclar': 'a reciclar', 'a_refaccionar': 'a reciclar',
}
# Rasgos leídos de la descripción: 1 lo menciona, 0 no lo menciona.
FLAGS = {'1': 1, '0': 0, 'true': 1, 'false': 0, 'si': 1, 'no': 0}


def flag(raw):
    if isinstance(raw, (bool, int, float)) and raw in (0, 1):
        return int(raw)
    return FLAGS[key(str(raw))]


PRICE_PER_M2_RANGES = {('venta', 'USD'): PRICE_PER_M2_USD, ('alquiler', 'ARS'): (1_000, 2_000_000),
                       ('alquiler', 'USD'): (1, 1_000)}


@dataclass
class Report:
    read: int = 0
    added: int = 0
    duplicates: int = 0
    alerts: int = 0
    discarded: int = 0
    price_changes: int = 0   # Avisos ya conocidos cuyo precio publicado cambió.
    reactivated: int = 0     # Avisos dados de baja que volvieron a publicarse.
    missing: Counter = field(default_factory=Counter)
    invalid: Counter = field(default_factory=Counter)


def csv_rows(content):
    try:
        data = content.decode('utf-8-sig')
    except UnicodeDecodeError:
        data = content.decode('cp1252')
    try:
        dialect = csv.Sniffer().sniff(data.splitlines()[0], delimiters=',;\t')
        reader = csv.DictReader(io.StringIO(data, newline=''), dialect=dialect, strict=True)
        headers = [key(name) for name in reader.fieldnames]
        if len(set(headers)) != len(headers):
            raise ValueError('El CSV tiene encabezados duplicados.')
        return headers, list(reader)
    except (IndexError, csv.Error) as error:
        raise ValueError('El CSV está vacío o tiene un formato inválido.') from error


def value(row, *names):
    for name in names:
        item = row.get(name)
        if item is not None and str(item).strip().casefold() not in ('', 'null'):
            return item
    return None


def number(raw, *, minimum=0, maximum=1e12, whole=False):
    if isinstance(raw, bool):
        raise ValueError
    parsed = float(str(raw).strip().replace(',', '.'))
    if not math.isfinite(parsed) or not minimum <= parsed <= maximum:
        raise ValueError
    if whole:
        if not parsed.is_integer():
            raise ValueError
        return int(parsed)
    return parsed


def identifier(raw):
    if type(raw) not in (str, int) or not str(raw).strip():
        raise ValueError
    return str(raw).strip()
# http o https, con un nombre de host y sin usuario: el enlace del aviso se valida como texto, sin abrir
# conexiones. Un host entre corchetes (una IP v6) no es el de un portal, así que se descarta.
WEB_URL = re.compile(r'(?i)https?://([^/?#]*)')


def web_url(raw):
    url = str(raw).strip()
    match = WEB_URL.match(url)
    netloc = match.group(1) if match else ''
    if (not netloc.partition(':')[0] or set('@[]') & set(netloc)
            or any(c.isspace() for c in url)):
        raise ValueError
    return url


def field_value(report, name, raw, parse):
    if raw is None:
        report.missing[name] += 1
        return None
    try:
        return parse(raw)
    except (ValueError, TypeError, KeyError, OverflowError):
        report.invalid[name] += 1
        return None

def parse_listings(content, filename, source, operation='venta'):
    """Valida un archivo del catálogo y devuelve todas las observaciones válidas.

    Venta: precio en USD. Alquiler: precio mensual en pesos o en dólares, con
    rangos propios y expensas opcionales. No descarta capturas repetidas del
    mismo aviso: eso lo decide quien guarda.
    """
    source = source.strip().casefold()
    if not source:
        raise ValueError('Identificá el catálogo autorizado.')
    if operation not in OPERATIONS:
        raise ValueError(f'Operación desconocida: {operation}.')
    if filename.lower().endswith('.json'):
        rows = json.loads(content.decode('utf-8-sig'))
        if isinstance(rows, dict):
            rows = rows.get('listings')
        if not isinstance(rows, list):
            raise ValueError('El JSON debe contener una lista de avisos.')
    elif filename.lower().endswith('.csv'):
        _, rows = csv_rows(content)
    else:
        raise ValueError('Elegí un archivo CSV o JSON.')

    report = Report(read=len(rows))
    listings = []
    for raw in rows:
        listing = parse_row(raw, report, operation, source)
        if listing is None:
            report.discarded += 1
        else:
            listings.append(listing)
    return listings, report


def normalized(raw):
    """Fila cruda → {nombre de columna normalizado: valor}."""
    return {key(name): item for name, item in raw.items()}


def parse_row(raw, report, operation, source):
    """Una fila del catálogo → aviso válido, o None si se descarta (el motivo queda en `report`)."""
    if not isinstance(raw, dict) or None in raw:
        report.invalid['fila'] += 1
        return None
    row = normalized(raw)

    def get(name, parse, *aliases):
        return field_value(report, name, value(row, name, *aliases), parse)

    currency = get('currency', lambda x: CURRENCIES[operation][str(x).strip().upper()], 'moneda')
    price = get('price', lambda x: number(x, minimum=0.01), 'precio')
    # Sin moneda válida, la venta se sigue controlando contra el rango en USD.
    price_range = PRICE_RANGES.get((operation, currency or ('USD' if operation == 'venta' else None)))
    if price is not None and price_range and not price_range[0] <= price <= price_range[1]:
        report.invalid['price'] += 1
        price = None
    listing = {
        'id': get('listing_id', identifier, 'id'),
        'url': get('url', web_url, 'enlace'),
        'captured_at': get('captured_at', lambda x: datetime.fromisoformat(str(x)).isoformat(), 'fecha_captura'),
        'price': price,
        'currency': currency,
        'covered_area': get('covered_area_m2', lambda x: number(
            x, minimum=COVERED_AREA_M2[0], maximum=COVERED_AREA_M2[1]), 'covered_area', 'superficie_cubierta'),
        'rooms': get('rooms', lambda x: number(x, minimum=ROOMS[0], maximum=ROOMS[1], whole=True), 'ambientes'),
        'neighborhood': get('neighborhood', lambda x: BARRIOS[key(x)], 'barrio'),
    }
    valid = all(item is not None for item in listing.values())
    per_m2 = PRICE_PER_M2_RANGES.get((operation, currency))
    if valid and not per_m2[0] <= listing['price'] / listing['covered_area'] <= per_m2[1]:
        report.invalid['precio_m2'] += 1
        valid = False
    # Expensas mensuales en pesos; el rango descarta un "95.000" leído como 95.
    listing['expenses'] = get('expenses', lambda x: number(x, minimum=1_000, maximum=10_000_000), 'expensas')
    listing['total_area_m2'] = get('total_area_m2', lambda x: number(
        x, minimum=TOTAL_AREA_M2[0], maximum=TOTAL_AREA_M2[1]), 'superficie_total')
    listing['latitude'] = get('latitude', lambda x: number(x, minimum=-34.73, maximum=-34.52), 'latitud', 'lat')
    listing['longitude'] = get('longitude', lambda x: number(x, minimum=-58.54, maximum=-58.32), 'longitud', 'lon')
    listing['location_accuracy_m'] = get('location_accuracy_m', lambda x: number(x, minimum=0.01), 'precision_m')
    listing['age_years'] = get('age_years', lambda x: number(
        x, minimum=AGE_YEARS[0], maximum=AGE_YEARS[1], whole=True), 'antiguedad')
    listing['condition'] = get('condition', lambda x: CONDITIONS[key(x)], 'estado')
    listing['garages'] = get('garages', lambda x: number(
        x, minimum=GARAGES[0], maximum=GARAGES[1], whole=True), 'cocheras')
    listing['floor'] = get('floor', lambda x: number(x, minimum=FLOOR[0], maximum=FLOOR[1], whole=True), 'piso')
    listing.update({column: get(column, flag, spanish) for column, (spanish, _) in TRAITS.items()})
    if listing['total_area_m2'] is not None and listing['covered_area'] is not None:
        if listing['total_area_m2'] < listing['covered_area']:
            report.invalid['total_area_m2'] += 1
            listing['total_area_m2'] = None
    declared_source = value(row, 'source', 'fuente')
    if declared_source is not None and str(declared_source).strip().casefold() != source:
        raise ValueError('El archivo declara un catálogo distinto del indicado.')
    return listing if valid else None
