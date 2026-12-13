"""Lo que el servidor lee del disco y guarda en memoria entre pedidos, cada cosa con su regla para renovarse.

Tres clases, una por tipo de dato, y cada una esconde cuándo su copia en memoria deja de valer:

- `Capas`: las capas del entorno se recargan cuando cambia `resumen.json`.
- `Bases`: cada base SQLite se abre una vez; sus lecturas valen hasta que cambia el archivo (o su -wal).
- `Delitos`: el archivo del Mapa del Delito se verifica contra su huella y su índice se arma una sola vez.

Las rutas no ven claves de caché ni candados: piden el dato y reciben la versión vigente.
"""

import json
import threading
from hashlib import sha256
from pathlib import Path

from fastapi import HTTPException

from .. import cercania, comparables, concentracion, entorno
from ..bases import REAL_BASE, demo_base, open_store
from ..store import freshness

RENDERED_LIMIT = 300  # capas ya convertidas a JSON que se guardan; la más vieja sale primero


class Capas:
    """Capas del entorno que genera `python -m precio_entorno.entorno`, el índice de cercanía armado sobre ellas y
    cada capa del mapa ya convertida a JSON. Cuando las capas cambian, lo derivado de la versión anterior deja de
    usarse. Dos pedidos simultáneos no las cargan dos veces."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self._lock = threading.Lock()
        self._loaded = False
        self._stamp = self._data = self._proximity = None
        self._rendered = {}

    def data(self):
        """Las capas vigentes, o None si no se generaron."""
        marker = self.directory / 'resumen.json'
        stamp = marker.stat().st_mtime if marker.exists() else None
        if not self._loaded or self._stamp != stamp:
            with self._lock:  # el precalentado y el primer pedido no las cargan dos veces
                if not self._loaded or self._stamp != stamp:
                    self._data = entorno.load(self.directory) if stamp else None
                    self._stamp, self._proximity, self._loaded = stamp, None, True
        return self._data

    def required(self):
        """Las capas vigentes; si no se generaron, el pedido termina con 503."""
        data = self.data()
        if data is None:
            raise HTTPException(503, 'Las capas no se generaron. Ejecutá python -m precio_entorno.entorno.')
        return data

    def proximity(self):
        """Índice de cercanía de las capas vigentes, o None si no hay capas."""
        data = self.data()
        if data is not None and self._proximity is None:
            self._proximity = cercania.Cercania(data)
        return self._proximity

    def rendered(self, variant, build):
        """Texto JSON de una capa del mapa. `variant` identifica la capa y su variante; `build()` la arma si no está.
        Convertir cientos de KB en cada pedido era lo que más tardaba."""
        key = (self._stamp, *variant)
        if key not in self._rendered:
            if len(self._rendered) >= RENDERED_LIMIT:
                self._rendered.pop(next(iter(self._rendered)))
            self._rendered[key] = build()
        return self._rendered[key]


class Bases:
    """Bases SQLite de avisos por modo y operación. Abrir una base corre las migraciones y, en la demo, vuelve a
    cargar el lote ficticio (unos 100 ms): se hace una vez por archivo. Las lecturas que se repiten en cada pedido
    se guardan hasta que el archivo cambia, también si lo escribe Streamlit o Make."""

    def __init__(self, demo_path=None, real_path=None):
        self.demo_path, self.real_path = demo_path, real_path
        self._stores = {}  # (modo, operación, rutas) → Store ya abierto
        self._reads = {}   # (base, método) → (firma del archivo, resultado)
        self._fresh = {}   # base → (lectura de avisos, vigencia calculada sobre ella)
        self._compared = {}  # base → (avisos vigentes, {id: comparación} de los que ya se pidieron)

    def store(self, mode, operation):
        paths = (self.demo_path or demo_base(), self.real_path or REAL_BASE)
        key = (mode, operation, *map(str, paths))
        store = self._stores.get(key)
        if store is None or not store.path.exists():  # si el archivo desaparece, se vuelve a abrir
            store = self._stores[key] = open_store(mode == 'demo', operation, *paths)
        return store

    @staticmethod
    def _signature(path):
        """Fecha y tamaño de la base y de su -wal: cambian con cada escritura."""
        out = []
        for file in (path, path.with_name(path.name + '-wal')):
            try:
                stat = file.stat()
                out.append((stat.st_mtime_ns, stat.st_size))
            except FileNotFoundError:
                out.append(None)
        return tuple(out)

    def read(self, store, method):
        """Resultado de `store.method()` (los 4.000 avisos: ~70 ms; los períodos de delitos: ~35 ms). Se comparte
        entre pedidos: quien lo recibe no lo modifica."""
        key = (str(store.path), method)
        signature = self._signature(store.path)
        hit = self._reads.get(key)
        if hit is None or hit[0] != signature:
            hit = self._reads[key] = (signature, getattr(store, method)())
        return hit[1]

    def freshness(self, store, mode):
        """Vigencia de los avisos (ver `store.freshness`); `['avisos']` son los que se muestran. En la demo no se
        aplica: los avisos son ficticios y se muestran todos."""
        rows = self.read(store, 'listings')
        if mode != 'real':
            return {'avisos': rows, 'referencia': None, 'desde': None, 'dias': None, 'ocultos': 0}
        hit = self._fresh.get(str(store.path))
        if hit is None or hit[0] is not rows:  # se recalcula cuando la lectura de la base se renueva
            hit = self._fresh[str(store.path)] = (rows, freshness(rows))
        return hit[1]

    def comparisons(self, store, mode, avisos, own):
        """{id: comparación} de `avisos` con los parecidos de `own`, los vigentes de su barrio (ver `comparables`).
        No depende del filtro del pedido: cada aviso se compara una vez y se guarda hasta que se renueva la vigencia.
        Así el filtro más amplio de Palermo (unos 500 avisos, ~350 ms) se calcula una sola vez por instancia."""
        rows = self.freshness(store, mode)['avisos']
        hit = self._compared.get(str(store.path))
        if hit is None or hit[0] is not rows:
            hit = self._compared[str(store.path)] = (rows, {})
        missing = [a for a in avisos if a['id'] not in hit[1]]
        if missing:
            hit[1].update(comparables.comparar_todos(missing, own))
        return hit[1]


class Delitos:
    """Registros del Mapa del Delito: qué archivo usar, si es el mismo que se cargó en la base, su índice para la
    concentración alrededor de un aviso y las celdas por barrio y período."""

    def __init__(self, raw_dir, index_file, bases):
        self.raw_dir = Path(raw_dir)
        self.index_file = index_file  # dónde guardar el índice armado; None para no guardarlo (pruebas)
        self.bases = bases
        self._lock = threading.Lock()
        self._digests = {}  # (ruta, mtime) → SHA-256
        self._index = self._index_signature = None
        self._cells = {}  # (ruta, período, tipo, bbox) → celdas y tipos

    def paths(self):
        """Archivos de delitos de la carpeta de datos crudos, si hay."""
        return concentracion.source_paths(self.raw_dir)

    def source(self, store):
        """(ruta, períodos, motivo): la ruta del archivo cargado en `store`, o el motivo por el que no se puede usar."""
        crime_file, periods = self.bases.read(store, 'crime_periods')
        if not crime_file:
            return None, periods, 'Todavía no se cargó un archivo del Mapa del Delito.'
        path = self.raw_dir / crime_file['filename']
        if not path.exists():
            return None, periods, f"Falta {crime_file['filename']} en data/raw/ para ubicar los hechos."
        key = (str(path), path.stat().st_mtime)
        if key not in self._digests:
            self._digests[key] = sha256(path.read_bytes()).hexdigest()
        if self._digests[key] != crime_file['digest']:
            return None, periods, f"{crime_file['filename']} en data/raw/ no es el mismo archivo que se cargó."
        return path, periods, None

    def index(self, paths):
        """Índice de delitos de `paths`. Tarda varios segundos: con el candado, el precalentado y un pedido no lo
        arman dos veces. Se rearma si algún archivo cambia."""
        signature = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths)
        with self._lock:
            if self._index_signature != signature:
                self._index = concentracion.load_index(paths, self.index_file)
                self._index_signature = signature
        return self._index

    def cells(self, path, period, tipo, bbox):
        """Celdas con hechos del período dentro de `bbox`, y los tipos presentes. Quien llama solo pide tipos que
        existen, así un tipo inventado no agrega entradas."""
        key = (str(path), period, tipo, bbox)
        if key not in self._cells:
            self._cells[key] = entorno.crime_cells(path, period, tipo, bbox)
        return self._cells[key]


class Valuaciones:
    """Valuaciones del modelo (`precio_entorno.valuaciones`): la referencia de cada aviso vigente y el índice por
    barrio, un archivo por operación (`venta.json`, `alquiler.json`). Se generan en cada captura con el mismo
    servicio que usa el Actor; acá solo se leen, y se vuelven a leer cuando el archivo cambia. Sin archivo, la web
    muestra solo los comparables."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self._hits = {}  # operación → (mtime_ns, datos)

    def data(self, operacion='venta'):
        path = self.folder / f'{operacion}.json'
        try:
            mtime = path.stat().st_mtime_ns
        except FileNotFoundError:
            return None
        hit = self._hits.get(operacion)
        if hit is None or hit[0] != mtime:
            hit = self._hits[operacion] = (mtime, json.loads(path.read_text(encoding='utf-8')))
        return hit[1]

    def for_listing(self, listing_id, modo, operacion):
        """La valuación de un aviso, solo con datos reales (la demo es ficticia)."""
        data = self.data(operacion) if modo == 'real' else None
        found = (data or {}).get('avisos', {}).get(listing_id)
        if not found:
            return None
        return {**found, 'modelo_version': data['modelo_version'], 'generado_utc': data['generado_utc'],
                'cotizacion': data.get('cotizacion')}

    def index(self, modo, operacion, moneda):
        """El índice por barrio si la búsqueda está en la moneda del modelo (USD en venta, ARS en alquiler)."""
        data = self.data(operacion) if modo == 'real' else None
        index = (data or {}).get('indice')
        return index if index and index['unidad'].get('moneda', 'USD') == moneda else None
