"""Lo que comparten todas las rutas: dónde están los archivos, las bases abiertas, las capas y las cachés."""

import threading
from hashlib import sha256
from pathlib import Path
from typing import Literal

from fastapi import HTTPException

from .. import cercania, concentracion, entorno, lugares as lugares_google, make_webhook, preferencias, radar
from ..bases import REAL_BASE, ROOT, demo_base, open_store
from ..contrato import CURRENCIES as CURRENCY_ALIASES
from ..importing import BARRIOS
from ..store import freshness
from .busquedas import ALTAS_POR_INSTANCIA, ALTAS_POR_IP, Limite

Mode = Literal['demo', 'real']
Operation = Literal['venta', 'alquiler']
Nivel = Literal['inicial', 'primario', 'secundario']  # nivel escolar de la capa de escuelas
# Monedas que acepta cada operación. La regla vive en el contrato de importación: acá solo se leen sus nombres.
CURRENCIES = {op: tuple(sorted(set(aliases.values()))) for op, aliases in CURRENCY_ALIASES.items()}
OFFICIAL = sorted(set(BARRIOS.values()))


class Contexto:
    """Estado de una aplicación. `create_app` arma uno y se lo pasa a cada grupo de rutas.

    `subscriptions_url` es el webhook de altas de Make; por defecto se lee MAKE_BUSQUEDAS_WEBHOOK_URL.
    `lugares` consulta Google Places para «Dónde comer»; por defecto se configura con GOOGLE_MAPS_API_KEY.
    """

    def __init__(self, demo_path=None, real_path=None, entorno_dir=None, raw_dir=None, web_dir=None,
                 subscriptions_url=..., post=None, radar_dir=None, interprete=None, lugares=None):
        self.demo_path, self.real_path = demo_path, real_path
        self.entorno_dir = Path(entorno_dir or ROOT / 'data/processed/entorno')
        # El índice de delitos armado se guarda solo con los CSV de siempre; con otra carpeta (las pruebas), no.
        self.crime_index_file = ROOT / 'data/local/indice_delitos.json' if raw_dir is None else None
        self.raw_dir = Path(raw_dir or ROOT / 'data/raw')
        self.web_dir = Path(web_dir or ROOT / 'web')
        self.radar_dir = Path(radar_dir or radar.RADAR_DIR)
        self.subscriptions_url, self.post = subscriptions_url, post
        self.interprete = interprete if interprete is not None else preferencias.Interprete.from_env(ROOT / 'data/local')
        self.lugares = lugares if lugares is not None else lugares_google.Lugares.from_env(ROOT / 'data/local')
        self.cache = {}
        self.layer_cache = {}  # (versión, capa, barrio, variante) → GeoJSON listo para el mapa
        self.stores = {}  # (modo, operación, rutas) → Store ya abierto
        self.versions = {}  # archivo → (mtime_ns, tamaño, hash corto); se recalcula si el archivo cambia
        self.index_lock = threading.Lock()
        self.layers_lock = threading.Lock()
        self.altas_por_ip = Limite(ALTAS_POR_IP)
        self.altas_por_instancia = Limite(ALTAS_POR_INSTANCIA)

    def asset_version(self, name):
        path = self.web_dir / name
        if not path.exists():
            return None
        stat = path.stat()
        known = self.versions.get(name)
        if not known or known[:2] != (stat.st_mtime_ns, stat.st_size):
            known = self.versions[name] = (stat.st_mtime_ns, stat.st_size, sha256(path.read_bytes()).hexdigest()[:12])
        return known[2]

    def layers(self):
        marker = self.entorno_dir / 'resumen.json'
        stamp = marker.stat().st_mtime if marker.exists() else None
        cache = self.cache
        if 'layers' not in cache or cache.get('stamp') != stamp:
            with self.layers_lock:  # el precalentado y el primer pedido no las cargan dos veces
                if 'layers' not in cache or cache.get('stamp') != stamp:
                    cache.update(stamp=stamp, layers=entorno.load(self.entorno_dir) if stamp else None, cercania=None)
        return cache['layers']

    def layers_or_503(self):
        data = self.layers()
        if data is None:
            raise HTTPException(503, 'Las capas no se generaron. Ejecutá python -m precio_entorno.entorno.')
        return data

    def proximity_index(self):
        data = self.layers()
        if data is not None and self.cache.get('cercania') is None:
            self.cache['cercania'] = cercania.Cercania(data)
        return self.cache.get('cercania')

    def store_for(self, mode, operation):
        # Abrir la base corre las migraciones y, en la demo, vuelve a cargar el lote ficticio: son escrituras en
        # disco (unos 100 ms por pedido). Se hace una vez por base; si el archivo desaparece, se vuelve a abrir.
        paths = (self.demo_path or demo_base(), self.real_path or REAL_BASE)
        key = (mode, operation, *map(str, paths))
        store = self.stores.get(key)
        if store is None or not store.path.exists():
            store = self.stores[key] = open_store(mode == 'demo', operation, *paths)
        return store

    @staticmethod
    def db_signature(path):
        """Fecha y tamaño de la base (y de su -wal): cambian con cada escritura, también desde Streamlit o Make."""
        out = []
        for file in (path, path.with_name(path.name + '-wal')):
            try:
                stat = file.stat()
                out.append((stat.st_mtime_ns, stat.st_size))
            except FileNotFoundError:
                out.append(None)
        return tuple(out)

    def read(self, store, method):
        """Lecturas de la base que se repiten en cada pedido (los 4.000 avisos: ~70 ms; los períodos de delitos:
        ~35 ms). Se guardan hasta que el archivo cambia. El resultado se comparte: los llamadores no lo modifican."""
        key = ('lectura', str(store.path), method)
        signature = self.db_signature(store.path)
        hit = self.cache.get(key)
        if hit is None or hit[0] != signature:
            hit = self.cache[key] = (signature, getattr(store, method)())
        return hit[1]

    def freshness(self, store, mode):
        """Vigencia de los avisos de la base (ver store.freshness). En la demo no se aplica: son ficticios."""
        rows = self.read(store, 'listings')
        if mode != 'real':
            return {'avisos': rows, 'referencia': None, 'desde': None, 'dias': None, 'ocultos': 0}
        key = ('vigencia', str(store.path))
        hit = self.cache.get(key)
        if hit is None or hit[0] is not rows:  # se recalcula cuando la lectura de la base se renueva
            hit = self.cache[key] = (rows, freshness(rows))
        return hit[1]

    def listings(self, store, mode):
        """Avisos que se muestran: vigentes y vistos hace poco (en la demo, todos los ficticios)."""
        return self.freshness(store, mode)['avisos']

    @staticmethod
    def check_barrio(name):
        if name not in OFFICIAL:
            raise HTTPException(404, f'{name} no es un barrio oficial de CABA.')
        return name

    @staticmethod
    def check_currency(operation, currency):
        if currency not in CURRENCIES[operation]:
            raise HTTPException(422, f"En {operation} la moneda tiene que ser {' o '.join(CURRENCIES[operation])}.")
        return currency

    def crime_source(self, store):
        crime_file, periods = self.read(store, 'crime_periods')
        if not crime_file:
            return None, periods, 'Todavía no se cargó un archivo del Mapa del Delito.'
        path = self.raw_dir / crime_file['filename']
        if not path.exists():
            return None, periods, f"Falta {crime_file['filename']} en data/raw/ para ubicar los hechos."
        key = ('digest', str(path), path.stat().st_mtime)
        if key not in self.cache:
            self.cache[key] = sha256(path.read_bytes()).hexdigest()
        if self.cache[key] != crime_file['digest']:
            return None, periods, f"{crime_file['filename']} en data/raw/ no es el mismo archivo que se cargó."
        return path, periods, None

    def crime_index(self, paths):
        """Índice de delitos de `paths`. Tarda varios segundos en armarse: con el candado, el precalentado y un
        pedido no lo arman dos veces."""
        signature = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths)
        with self.index_lock:
            if self.cache.get('concentracion_signature') != signature:
                index = concentracion.load_index(paths, self.crime_index_file)
                self.cache.update(concentracion_signature=signature, concentracion_index=index)
        return self.cache['concentracion_index']

    def subscriptions_webhook(self):
        if self.subscriptions_url is not ...:
            return self.subscriptions_url
        try:
            return make_webhook.webhook_url(variable='MAKE_BUSQUEDAS_WEBHOOK_URL')
        except ValueError:
            return None
