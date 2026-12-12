"""Variables de entorno del aviso (distancias y conteos de puntos de interés), iguales en entrenamiento y servicio.

Los puntos viajan dentro del artefacto del modelo (`bundle['referencias_poi']`): el Actor no lee otros
archivos ni descarga nada. El entrenamiento calcula las mismas columnas con esta misma función, así el
modelo nunca recibe en servicio variables vacías que en el entrenamiento tenían dato.

Solo se calculan para avisos con pin publicado; sin pin quedan sin dato y el modelo los trata como faltantes.
"""

import numpy as np
import pandas as pd

RADIUS_M = 500
CHUNK = 256
M_PER_DEG_LAT = 110_574
M_PER_DEG_LON = 111_320


def _chunk_values(lat, lon, pts, kind, radius_m):
    """Distancia mínima o cantidad en el radio para un bloque de avisos contra todos los puntos."""
    dx = (pts[None, :, 1] - lon[:, None]) * np.cos(np.radians(lat))[:, None] * M_PER_DEG_LON
    dy = (pts[None, :, 0] - lat[:, None]) * M_PER_DEG_LAT
    d2 = dx * dx + dy * dy
    return np.sqrt(d2.min(axis=1)) if kind == 'nearest' else (d2 <= radius_m ** 2).sum(axis=1).astype(float)


def poi_values(lat, lon, pts, kind, radius_m=RADIUS_M):
    """Valores de un grupo de puntos para arrays de lat/lon (NaN donde falta el pin)."""
    out = np.full(len(lat), np.nan)
    ok = np.flatnonzero(~(np.isnan(lat) | np.isnan(lon)))
    if len(pts) == 0:
        return out
    for start in range(0, len(ok), CHUNK):
        rows = ok[start:start + CHUNK]
        out[rows] = _chunk_values(lat[rows], lon[rows], pts, kind, radius_m)
    return out


def poi_features(df, refs, radius_m=RADIUS_M):
    """Avisos con `latitude`/`longitude` → DataFrame con una columna por grupo de `refs`.

    `refs` es `{columna: (tipo, array [lat, lon])}`, con tipo `nearest` (metros al más cercano) o
    `count` (puntos a menos de `radius_m`).
    """
    missing = pd.Series(np.nan, index=df.index)
    lat = pd.to_numeric(df.get('latitude', missing), errors='coerce').to_numpy(dtype=float)
    lon = pd.to_numeric(df.get('longitude', missing), errors='coerce').to_numpy(dtype=float)
    return pd.DataFrame({name: poi_values(lat, lon, np.asarray(pts, dtype=float).reshape(-1, 2), kind, radius_m)
                         for name, (kind, pts) in refs.items()}, index=df.index)


def with_poi(df, refs):
    """Copia del frame con las columnas de entorno recalculadas desde los puntos del artefacto."""
    if not refs:
        return df
    out = df.copy()
    out[list(refs)] = poi_features(out, refs)
    return out
