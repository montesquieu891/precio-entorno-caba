"""Lo que comparten todas las rutas: los recursos del disco, la configuración de la web y las validaciones comunes."""

from hashlib import sha256
from pathlib import Path
from typing import Literal

from fastapi import HTTPException

from .. import lugares as lugares_google, make_webhook, preferencias, radar
from ..bases import ROOT
from ..contrato import CURRENCIES as CURRENCY_ALIASES
from ..importing import BARRIOS
from .busquedas import ALTAS_POR_INSTANCIA, ALTAS_POR_IP, Limite
from .recursos import Bases, Capas, Delitos, Valuaciones

Mode = Literal['demo', 'real']
Operation = Literal['venta', 'alquiler']
Nivel = Literal['inicial', 'primario', 'secundario']  # nivel escolar de la capa de escuelas
# Monedas que acepta cada operación. La regla vive en el contrato de importación: acá solo se leen sus nombres.
CURRENCIES = {op: tuple(sorted(set(aliases.values()))) for op, aliases in CURRENCY_ALIASES.items()}
OFFICIAL = sorted(set(BARRIOS.values()))


class Contexto:
    """Estado de una aplicación. `create_app` arma uno y se lo pasa a cada grupo de rutas.

    Es la raíz de composición: elige las rutas de los archivos y arma los recursos (`capas`, `bases`, `delitos`,
    ver recursos.py), el intérprete de preferencias, «Dónde comer» y los límites de altas. Las pruebas cambian
    cualquiera de esas piezas por parámetro. Guarda además lo propio de la web: la huella de los archivos
    estáticos y la política de seguridad de la portada.

    `subscriptions_url` es el webhook de altas de Make; por defecto se lee MAKE_BUSQUEDAS_WEBHOOK_URL.
    `lugares` consulta Google Places para «Dónde comer»; por defecto se configura con GOOGLE_MAPS_API_KEY.
    Con `busquedas_en_navegador` (la web publicada, abierta a cualquiera) el servidor no guarda búsquedas: cada
    persona las guarda en su navegador y el servidor solo calcula qué avisos les encajan (TECH-DEBT D5).
    """

    def __init__(self, demo_path=None, real_path=None, entorno_dir=None, raw_dir=None, web_dir=None,
                 subscriptions_url=..., post=None, radar_dir=None, interprete=None, lugares=None,
                 busquedas_en_navegador=False, valuaciones_dir=None):
        self.capas = Capas(entorno_dir or ROOT / 'data/processed/entorno')
        self.bases = Bases(demo_path, real_path)
        self.valuaciones = Valuaciones(valuaciones_dir or ROOT / 'data/processed/valuaciones')
        # El índice de delitos armado se guarda solo con los CSV de siempre; con otra carpeta (las pruebas), no.
        self.delitos = Delitos(raw_dir or ROOT / 'data/raw',
                               ROOT / 'data/local/indice_delitos.json' if raw_dir is None else None, self.bases)
        self.web_dir = Path(web_dir or ROOT / 'web')
        self.radar_dir = Path(radar_dir or radar.RADAR_DIR)
        self.subscriptions_url, self.post = subscriptions_url, post
        self.busquedas_en_navegador = busquedas_en_navegador
        self.interprete = interprete if interprete is not None else preferencias.Interprete.from_env(ROOT / 'data/local')
        self.lugares = lugares if lugares is not None else lugares_google.Lugares.from_env(ROOT / 'data/local')
        self.versions = {}  # archivo o carpeta → (huella de sus archivos, hash corto); se recalcula si cambian
        self.csp = None  # (huella de index.html, política); ver seguridad.page_policy
        self.altas_por_ip = Limite(ALTAS_POR_IP)
        self.altas_por_instancia = Limite(ALTAS_POR_INSTANCIA)

    def asset_version(self, name):
        """Hash corto del contenido de un archivo de web/, o de todos los .js de una carpeta (los módulos)."""
        path = self.web_dir / name
        files = sorted(path.glob('*.js')) if path.is_dir() else [path] if path.exists() else []
        if not files:
            return None
        stamp = tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files)
        known = self.versions.get(name)
        if not known or known[0] != stamp:
            digest = sha256()
            for f in files:
                digest.update(f.name.encode() + b'\0' + f.read_bytes() + b'\0')
            known = self.versions[name] = (stamp, digest.hexdigest()[:12])
        return known[1]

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

    def subscriptions_webhook(self):
        if self.subscriptions_url is not ...:
            return self.subscriptions_url
        try:
            return make_webhook.webhook_url(variable='MAKE_BUSQUEDAS_WEBHOOK_URL')
        except ValueError:
            return None
