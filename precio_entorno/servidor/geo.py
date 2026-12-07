"""Piezas de GeoJSON que arman las respuestas del mapa."""

import math

from .. import entorno


def square(lon, lat, size_m):
    half_lat = size_m / 2 / 111_320
    half_lon = size_m / 2 / (111_320 * math.cos(math.radians(lat)))
    ring = [[lon - half_lon, lat - half_lat], [lon + half_lon, lat - half_lat], [lon + half_lon, lat + half_lat],
            [lon - half_lon, lat + half_lat], [lon - half_lon, lat - half_lat]]
    return {'type': 'Polygon', 'coordinates': [[[round(x, 6), round(y, 6)] for x, y in ring]]}


def collection(features):
    return {'type': 'FeatureCollection', 'features': features}


def point_features(items, kind, bbox):
    return [{'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [i['lon'], i['lat']]},
             'properties': {'kind': kind or i.get('kind'), 'name': i['name'], 'tooltip': i['tooltip'],
                            'line': i.get('line'), 'web': i.get('web'), 'elevators': i.get('elevators')}}
            for i in items if bbox is None or entorno.in_bbox(i['lon'], i['lat'], bbox)]


def barrio_shape(layers, barrio):
    """Contorno del barrio en las capas cargadas, o None si las capas no se generaron."""
    return next((f['geometry'] for f in (layers['barrios']['features'] if layers else [])
                 if f['properties'].get('barrio') == barrio), None)
