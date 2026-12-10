"""Calidad de la ubicación publicada de un aviso, para dibujarlo en el mapa.

Las fuentes publican coordenadas sin precisión en metros. Solo se controla que el punto sea coherente con
el barrio del aviso:

- `publicada`: cae dentro del barrio o a menos de BORDE_M de su límite (un pin en la vereda de enfrente
  del límite sigue siendo plausible);
- `aproximada`: cae a entre BORDE_M y MAX_M del barrio;
- `None`: no hay coordenadas o el punto queda a más de MAX_M, lo que contradice el barrio del aviso.

Sirve para mostrar el aviso en el mapa. No habilita el cruce con delitos alrededor del aviso, que sigue
exigiendo precisión declarada (`importing.usable_pin`).
"""

import math
from itertools import chain

import numpy as np

from .entorno import inside_shape, polygons

BORDE_M = 150
MAX_M = 500
PUBLICADA, APROXIMADA = 'publicada', 'aproximada'


def distance_to_polygons_m(lon, lat, shapes):
    """Distancia en metros del punto al borde más cercano (aproximación plana, válida a escala de barrio)."""
    scale = 111_320 * math.cos(math.radians(lat))
    rings = chain.from_iterable(shapes)
    return min((distance_to_ring_m(lon, lat, ring, scale) for ring in rings), default=math.inf)


def distance_to_ring_m(lon, lat, ring, scale):
    """Distancia en metros del punto al tramo más cercano de un anillo; infinito si no tiene tramos."""
    ring = np.asarray(ring, float)[:, :2]
    x, y = (ring[:, 0] - lon) * scale, (ring[:, 1] - lat) * 111_320
    x1, y1, dx, dy = x[:-1], y[:-1], np.diff(x), np.diff(y)
    t = np.clip(-(x1 * dx + y1 * dy) / np.maximum(dx * dx + dy * dy, 1e-9), 0, 1)
    return float(np.hypot(x1 + t * dx, y1 + t * dy).min()) if len(t) else math.inf


def quality(lon, lat, geometry):
    """`publicada`, `aproximada` o None para un punto y la geometría GeoJSON de su barrio."""
    return qualities([(lon, lat)], geometry)[0]


def qualities(points, geometry):
    """`quality` de varios puntos (lon, lat) contra la misma geometría. Arma cada polígono una sola vez: la lista
    de avisos de un barrio lo hacía una vez por aviso, y era el 40 % de la ruta con unos 500 avisos."""
    out = [None] * len(points)
    known = [i for i, (lon, lat) in enumerate(points) if lon is not None and lat is not None]
    if not geometry or not known:
        return out
    shapes = polygons(geometry)
    hits = inside_shape(np.array([points[i] for i in known], float), shapes)
    for i, hit in zip(known, hits):
        out[i] = PUBLICADA if hit else _by_distance(*points[i], shapes)
    return out


def _by_distance(lon, lat, shapes):
    """Calidad de un punto que cae fuera del barrio, según su distancia al límite."""
    distance = distance_to_polygons_m(lon, lat, shapes)
    if distance <= BORDE_M:
        return PUBLICADA
    return APROXIMADA if distance <= MAX_M else None
