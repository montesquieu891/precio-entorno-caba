"""Variables de entorno del aviso (distancias y conteos de puntos de interés), iguales en entrenamiento y servicio.

Los puntos viajan dentro del artefacto del modelo (`bundle['referencias_poi']`): el Actor no lee otros
archivos ni descarga nada. El entrenamiento calcula las mismas columnas con esta misma función, así el
modelo nunca recibe en servicio variables vacías que en el entrenamiento tenían dato.

Solo se calculan para avisos con pin publicado; sin pin quedan sin dato y el modelo los trata como faltantes.

También calcula, con referencias del artefacto (`bundle['referencias_vecinos']`):
- `pin_precision_m`: la precisión del pin deducida de los decimales publicados (ninguna fuente la declara).
- `vecinos_precio_m2` y `vecinos_n`: mediana del USD/m² de hasta 10 avisos del entrenamiento a menos de 500 m.
- `edificio_precio_m2`: mediana de los que están a menos de 25 m (en la práctica, el mismo edificio).
- `unidades_mismo_edificio`: avisos publicados a menos de 10 m (el mismo pin), contando el propio: en el
  entrenamiento y en la tanda que se puntúa. Distingue un emprendimiento con muchas unidades a la venta de
  una unidad suelta.
Las tres de vecinos exigen que el pin del aviso y los de la referencia sean precisos (≤ 150 m): con un pin
redondeado a 1 km, «los vecinos» serían de otro lado.
"""

import numpy as np
import pandas as pd
from sklearn.neighbors import KDTree

RADIUS_M = 500
CHUNK = 256
CHUNK_CELLS = 2_000_000  # avisos × puntos por bloque: ~16 MB por matriz, también con 231.708 vértices de parques
M_PER_DEG_LAT = 110_574
M_PER_DEG_LON = 111_320
LAT_CABA = -34.61
PRECISE_PIN_M = 150
NEIGHBOR_K = 10
NEIGHBOR_RADIUS_M = 500
BUILDING_RADIUS_M = 25
SAME_PIN_M = 10
PIN_EXACTO_M = 15          # 4 decimales o más: alcanza para decir «el mismo edificio»
NEIGHBOR_COLUMNS = ['vecinos_precio_m2', 'vecinos_n', 'edificio_precio_m2']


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
    step = max(1, min(CHUNK, CHUNK_CELLS // len(pts)))
    for start in range(0, len(ok), step):
        rows = ok[start:start + step]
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


def decimals(values):
    """Decimales significativos de cada coordenada (NaN si falta), leídos de su representación más corta."""
    text = pd.Series(values, dtype=float).map(lambda v: repr(v) if np.isfinite(v) else '')
    fraction = text.str.partition('.')[2].str.rstrip('0')
    return fraction.str.len().where(text.ne(''))


def pin_precision_m(lat, lon):
    """Precisión aproximada del pin en metros: un paso del último decimal publicado de la coordenada más corta."""
    places = pd.concat([decimals(lat), decimals(lon)], axis=1).min(axis=1, skipna=False)
    return M_PER_DEG_LON * np.power(10.0, -places)


def plane(lat, lon):
    """Coordenadas planas en metros (equirectangular a la latitud de CABA), válidas a escala de ciudad."""
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    return np.column_stack([lon * M_PER_DEG_LON * np.cos(np.radians(LAT_CABA)), lat * M_PER_DEG_LAT])


def location(df):
    """lat, lon y precisión del pin de cada aviso (la precisión se calcula si el frame no la trae)."""
    missing = pd.Series(np.nan, index=df.index)
    lat = pd.to_numeric(df.get('latitude', missing), errors='coerce')
    lon = pd.to_numeric(df.get('longitude', missing), errors='coerce')
    precision = (pd.to_numeric(df['pin_precision_m'], errors='coerce') if 'pin_precision_m' in df
                 else pin_precision_m(lat, lon))
    return lat.to_numpy(dtype=float), lon.to_numpy(dtype=float), precision.to_numpy(dtype=float)


def neighbor_refs(df, price_m2):
    """Referencia de vecinos: avisos con pin preciso y su log(USD/m²). Viaja en el artefacto."""
    lat, lon, precision = location(df)
    value = np.log(np.asarray(price_m2, dtype=float))
    ok = np.isfinite(lat) & np.isfinite(lon) & (precision <= PRECISE_PIN_M) & np.isfinite(value)
    return {'xy': plane(lat[ok], lon[ok]), 'log_precio_m2': value[ok]}


def masked_median(values, keep):
    """Mediana por fila de los valores marcados; NaN si la fila no tiene ninguno."""
    count = keep.sum(axis=1)
    filled = np.where(keep, values, np.nan)
    out = np.full(len(values), np.nan)
    rows = count > 0
    out[rows] = np.nanmedian(filled[rows], axis=1)
    return out, count


def neighbor_features(df, refs):
    """Columnas de vecinos para cada aviso de `df` contra la referencia `refs` (ver `neighbor_refs`)."""
    out = pd.DataFrame(np.nan, index=df.index, columns=NEIGHBOR_COLUMNS)
    n_ref = len(refs['log_precio_m2']) if refs else 0
    if not n_ref:
        return out
    lat, lon, precision = location(df)
    ok = np.isfinite(lat) & np.isfinite(lon) & (precision <= PRECISE_PIN_M)
    if not ok.any():
        return out
    dist, idx = KDTree(refs['xy']).query(plane(lat[ok], lon[ok]), k=min(NEIGHBOR_K, n_ref))
    values = refs['log_precio_m2'][idx]
    near, count = masked_median(values, dist <= NEIGHBOR_RADIUS_M)
    same, _ = masked_median(values, dist <= BUILDING_RADIUS_M)
    out.loc[out.index[ok], 'vecinos_precio_m2'] = np.exp(near)
    out.loc[out.index[ok], 'vecinos_n'] = count
    out.loc[out.index[ok], 'edificio_precio_m2'] = np.exp(same)
    return out


def building_counts(df, refs):
    """Avisos a menos de `SAME_PIN_M` en la referencia del artefacto más los de la misma tanda (con el propio)."""
    lat, lon, precision = location(df)
    ok = np.isfinite(lat) & np.isfinite(lon) & (precision <= PIN_EXACTO_M)
    out = np.full(len(df), np.nan)
    if not ok.any():
        return out
    xy = plane(lat[ok], lon[ok])
    batch = KDTree(xy).query_radius(xy, SAME_PIN_M, count_only=True)
    known = (KDTree(refs['xy']).query_radius(xy, SAME_PIN_M, count_only=True)
             if refs and len(refs['xy']) else np.zeros(len(xy)))
    out[ok] = batch + known
    return out


def with_neighbors(df, refs):
    """Copia del frame con la precisión del pin, las columnas de vecinos y las unidades del mismo edificio."""
    out = df.copy()
    out['pin_precision_m'] = location(out)[2]
    out[NEIGHBOR_COLUMNS] = neighbor_features(out, refs)
    out['unidades_mismo_edificio'] = building_counts(out, refs)
    return out


def building_segment(units):
    """Tipo de unidad según cuántos avisos comparten su edificio: los emprendimientos se publican más caros
    y con más dispersión, así que los rangos se calibran aparte (Mondrian)."""
    units = pd.Series(units, dtype=float)
    return np.where(units.ge(3), 'emprendimiento (3+ avisos en el edificio)',
                    np.where(units.notna(), 'unidad suelta', 'sin pin exacto'))
