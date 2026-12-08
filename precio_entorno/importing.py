"""Carga de archivos locales en la base: avisos de un catálogo autorizado y el CSV del Mapa del Delito.

Cómo se lee y se valida un aviso está en `contrato.py`, que también usa el Actor de analytics. Este módulo
lo reexporta para que el resto del producto siga importando desde acá.
"""

from datetime import date, datetime
from hashlib import sha256

from precio_entorno.contrato import (  # noqa: F401 - reexportados
    BARRIOS, CURRENCIES, OPERATIONS, Report, csv_rows, field_value, identifier, key, normalized, number,
    parse_listings, value,
)


def import_listings(store, content, filename, source, operation='venta'):
    source = source.strip().casefold()
    listings, report = parse_listings(content, filename, source, operation)
    stats = {}
    report.added, report.alerts = store.ingest(listings, source=source, stats=stats)
    report.price_changes, report.reactivated = stats['cambios_de_precio'], stats['reactivados']
    report.duplicates = len(listings) - report.added
    return report


def usable_pin(item):
    accuracy = item.get('location_accuracy_m')
    return (item.get('latitude') is not None and item.get('longitude') is not None
            and accuracy is not None and accuracy <= 100)


def crime_date(raw):
    text = str(raw).strip()
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return datetime.strptime(text, '%d/%m/%Y').date().isoformat()


def import_crimes(store, content, filename):
    headers, rows = csv_rows(content)
    required = [
        {'id_mapa'}, {'fecha'}, {'barrio'}, {'tipo_delito', 'tipo'},
        {'franja_horaria', 'franja'}, {'cantidad', 'cantidad_registrada'},
    ]
    if any(not names.intersection(headers) for names in required):
        raise ValueError('El CSV no tiene las columnas requeridas del Mapa del Delito.')

    report = Report(read=len(rows))
    events = {}
    for raw in rows:
        if None in raw:
            report.invalid['fila'] += 1
            report.discarded += 1
            continue
        row = normalized(raw)
        day = field_value(report, 'fecha', value(row, 'fecha'), crime_date)
        event_id = field_value(report, 'id_mapa', value(row, 'id_mapa'), identifier)
        barrio = field_value(report, 'barrio', value(row, 'barrio'), lambda x: BARRIOS[key(x)])
        kind = field_value(report, 'tipo', value(row, 'tipo_delito', 'tipo'), identifier)
        hour = field_value(report, 'franja', value(row, 'franja_horaria', 'franja'),
                           lambda x: number(x, maximum=23, whole=True))
        count = field_value(report, 'cantidad', value(row, 'cantidad', 'cantidad_registrada'),
                            lambda x: number(x, whole=True))
        # Una franja faltante o inválida se muestra como desconocida.
        if None in (day, event_id, barrio, kind, count):
            report.discarded += 1
            continue
        event_key = (day[:4], event_id)
        if event_key in events:
            report.duplicates += 1
            continue
        events[event_key] = (day, barrio, kind, hour, count, event_id)

    if events:
        changed = store.replace_crimes(events.values(), filename, sha256(content).hexdigest())
        if changed:
            report.added = len(events)
        else:
            report.duplicates += len(events)
    return report

