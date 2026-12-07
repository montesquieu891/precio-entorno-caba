"""Delitos registrados en el Mapa del Delito: celdas del barrio y concentración alrededor de un aviso."""

import logging

from fastapi import HTTPException

from .. import concentracion, entorno
from .contexto import OFFICIAL
from .geo import collection, square

CELL_M = 200  # lado de la celda de /api/delitos
log = logging.getLogger(__name__)


def crimes(ctx, barrio, periodo, tipo, modo, operacion):
    ctx.check_barrio(barrio)
    if modo == 'demo':
        return {'disponible': False, 'motivo': 'En la demo los delitos son ficticios y no se ubican en el mapa.'}
    data = ctx.layers()
    path, periods, reason = ctx.crime_source(ctx.store_for(modo, operacion))
    if reason or data is None:
        return {'disponible': False, 'motivo': reason or 'Las capas no se generaron.', 'periodos': periods}
    if not periods:
        return {'disponible': False, 'motivo': 'El archivo de delitos no tiene períodos con fecha.', 'periodos': []}
    period = periodo if periodo in periods else periods[0]
    bbox = entorno.bbox_of(data['barrios'], barrio)
    cells, kinds = cached_cells(ctx, path, period, None, bbox)
    if tipo:
        # Solo se guarda en caché un tipo que existe: un tipo inventado no agrega entradas.
        cells = cached_cells(ctx, path, period, tipo, bbox)[0] if tipo in kinds else []
    return {'disponible': True, 'archivo': path.name, 'periodo': period, 'periodos': periods,
            'tipo': tipo, 'tipos': kinds, 'maximo': max((c['hechos'] for c in cells), default=0),
            'celdas': collection([{'type': 'Feature', 'geometry': square(c['lon'], c['lat'], CELL_M),
                                   'properties': {'hechos': c['hechos']}} for c in cells])}


def cached_cells(ctx, path, period, tipo, bbox):
    key = ('delitos', str(path), period, tipo, bbox)
    if key not in ctx.cache:
        ctx.cache[key] = entorno.crime_cells(path, period, tipo, bbox)
    return ctx.cache[key]


def find_listing(ctx, store, barrio, inmueble):
    if inmueble is None:
        return None
    listing = next((i for i in ctx.listings(store, 'real') if i['id'] == inmueble and i['neighborhood'] == barrio), None)
    if listing is None:
        raise HTTPException(404, 'El inmueble no pertenece al catálogo y barrio seleccionados.')
    return listing


def cell_feature(c):
    return {'type': 'Feature', 'geometry': square(c['lon'], c['lat'], concentracion.CELL_M),
            'properties': {k: v for k, v in c.items() if k not in ('lon', 'lat')}}


def radius_features(listing, radio):
    if not listing:
        return collection([])
    return collection([{'type': 'Feature', 'geometry': concentracion.circle(listing['longitude'], listing['latitude'], r),
                        'properties': {'radio_m': r, 'seleccionado': r == radio}} for r in concentracion.RADIOS])


def crime_concentration(ctx, barrio, inmueble, radio, tipo, franja, anio, modo, operacion):
    ctx.check_barrio(barrio)
    if modo == 'demo':
        return {'disponible': False, 'motivo': 'Los avisos ficticios no se cruzan con delitos reales.'}
    store = ctx.store_for(modo, operacion)
    listing = find_listing(ctx, store, barrio, inmueble)
    paths = concentracion.source_paths(ctx.raw_dir)
    if not paths:
        path, _, reason = ctx.crime_source(store)
        if reason:
            return {'disponible': False, 'motivo': reason}
        paths = (path,)
    try:
        index = ctx.crime_index(paths)
        data = ctx.layers()
        if data is None:
            return {'disponible': False, 'motivo': 'Las capas no se generaron.'}
        result = index.analyze(entorno.bbox_of(data['barrios'], barrio), listing, radio, tipo, franja, anio)
    except ValueError as error:  # mensajes propios: año, radio o columnas que no corresponden
        raise HTTPException(422, str(error)) from error
    except OSError as error:  # el detalle (rutas del disco) va al registro, no a la respuesta
        log.exception('No se pudieron leer los delitos')
        raise HTTPException(503, 'No se pudieron leer los registros de delitos.') from error
    if result['disponible']:
        result['celdas'] = collection([cell_feature(c) for c in result['celdas']])
        result['radios'] = radius_features(listing, radio)
    return result


def warm_up(ctx):
    """Carga las capas y arma el índice de delitos antes del primer pedido (el índice tarda unos 8 s)."""
    try:
        if ctx.layers() is not None:
            ctx.proximity_index()
            crime_concentration(ctx, OFFICIAL[0], None, 500, 'todos', 'todas', None, 'real', 'venta')
    except Exception:  # noqa: BLE001 — precalentar es opcional; el pedido real informa el error
        log.warning('No se pudo precalentar el índice de delitos', exc_info=True)
