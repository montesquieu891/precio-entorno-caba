"""Estacionamientos, cocheras en alquiler y líneas de colectivo de un barrio."""

from dataclasses import dataclass

from fastapi import HTTPException, Query

from .. import cocheras, colectivos, concentracion, entorno


@dataclass(frozen=True)
class Cerca:
    """Punto opcional y radio para buscar alrededor; sin punto se busca en todo el barrio."""
    lat: float | None
    lon: float | None
    radio: int

    def distancia(self, row):
        return concentracion.distance_m(self.lon, self.lat, row['lon'], row['lat']) if self.lat is not None else None


def cerca(lat: float | None = Query(None, ge=-34.73, le=-34.52), lon: float | None = Query(None, ge=-58.54, le=-58.32),
          radio: int = Query(500, ge=100, le=2000)):
    """Parámetros del punto en la URL; se usa como dependencia de las rutas."""
    if (lat is None) != (lon is None):
        raise HTTPException(422, 'Se requieren ambas coordenadas.')
    return Cerca(lat, lon, radio)


def parking_row(row, distance):
    return dict(nombre=row['name'], detalle=row['tooltip'], barrio=row['barrio'], lat=row['lat'], lon=row['lon'],
                distancia_m=None if distance is None else round(distance))


def parking_locations(ctx, barrio, punto):
    ctx.check_barrio(barrio)
    points = (ctx.capas.data() or {}).get('puntos', {})
    candidates = [(row, punto.distancia(row)) for row in points.get('estacionamiento', [])]
    kept = [(row, d) for row, d in candidates
            if (row['barrio'] == barrio if d is None else d <= punto.radio)]
    kept.sort(key=lambda pair: (pair[1] or 0, pair[0]['tooltip']))
    return dict(disponible='estacionamiento' in points, estacionamientos=[parking_row(r, d) for r, d in kept],
                periodo=entorno.GARAJES_PERIODO, fuente=entorno.GARAJES_FUENTE)


def parking_rentals(ctx, barrio, moneda, presupuesto, punto):
    ctx.check_barrio(barrio)
    try:
        rows = cocheras.load()
    except (ValueError, KeyError, TypeError, OSError):
        raise HTTPException(503, 'El catálogo de cocheras requiere revisión.') from None
    candidates = [r for r in (rows or []) if r['moneda'] == moneda and r['precio'] <= presupuesto]
    if punto.lat is None:
        candidates = [r for r in candidates if r['barrio'] == barrio]
    else:
        candidates = [dict(r, distancia_m=punto.distancia(r)) for r in candidates if r['lat'] is not None]
        candidates = [dict(r, distancia_m=round(r['distancia_m'])) for r in candidates if r['distancia_m'] <= punto.radio]
    return {'disponible': rows is not None, 'avisos': sorted(candidates, key=lambda r: r['precio'])}


def bus_lines(ctx, barrio):
    ctx.check_barrio(barrio)
    lines = (ctx.capas.data() or {}).get('colectivos')
    found = [] if lines is None else [
        {'linea': name, 'ramales': len(line['ramales'])} for name, line in lines.items() if barrio in line['barrios']]
    return {'disponible': lines is not None, 'lineas': found, 'periodo': colectivos.PERIODO, 'fuente': colectivos.FUENTE}


def bus_route(ctx, linea):
    line = ((ctx.capas.data() or {}).get('colectivos') or {}).get(linea)
    if line is None:
        raise HTTPException(404, 'Línea sin recorrido cargado.')
    return {'type': 'Feature', 'geometry': {'type': 'MultiLineString', 'coordinates': line['recorrido']},
            'properties': {'linea': linea, 'ramales': line['ramales'], 'barrios': line['barrios'],
                           'periodo': colectivos.PERIODO}}
