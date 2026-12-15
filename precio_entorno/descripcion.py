"""Rasgos del aviso leídos de su título y su descripción, sin guardar el texto.

La descripción es del anunciante y suele traer sus teléfonos o correos: se lee en
memoria, se convierte en indicadores y se descarta. Cada indicador vale 1 si el aviso
lo menciona, 0 si hay texto pero no lo menciona (o lo niega: «sin balcón», «no apto
crédito») y queda sin dato si no hay texto. Un 0 no prueba que la unidad no lo tenga.
"""

import html
import re
import unicodedata
from itertools import chain

from precio_entorno.contrato import TRAITS

# Columnas y patrones: están en el contrato de datos, que comparte el Actor de analytics.
DESCRIPTION_FIELDS = tuple(TRAITS)
ACCESS_FIELDS = ('elevator', 'stairs_only', 'step_free')
# Los rasgos que entran en los modelos y en la comparación de precios: los de accesibilidad se sumaron
# después (2026-11-23) y no están en los avisos anteriores, así que quedan afuera para no cambiar esos análisis.
# El ajuste del contrato es solo de alquiler y se lee desde el 12/12/2026: tampoco entra en esos análisis.
# Amueblado y temporario, también solo de alquiler, entran al modelo de alquiler (RENT_MODEL_FIELDS).
RENT_MODEL_FIELDS = ('furnished', 'short_term')
RENT_FIELDS = ('frequent_adjustment', *RENT_MODEL_FIELDS)
PRICE_FIELDS = tuple(c for c in DESCRIPTION_FIELDS if c not in ACCESS_FIELDS + RENT_FIELDS)
SPANISH_NAMES = {spanish: column for column, (spanish, _) in TRAITS.items()}
# Una mención precedida por estas palabras (con hasta una palabra en medio) no cuenta.
NEGATION = re.compile(r'\b(sin|no|ni|poco|nada|tampoco)\s+(\w+\s+)?$')
CON_O_SIN = re.compile(r'\bcon o sin\s+(\w+\s+)?$')   # «con o sin terraza»: la ofrece.
COMPILED = {column: [re.compile(p) for p in patterns] for column, (_, patterns) in TRAITS.items()}


def normalize(text):
    """Minúsculas, sin tildes, sin etiquetas HTML y con espacios simples."""
    text = html.unescape(re.sub(r'<[^>]+>', ' ', str(text or '')))
    text = unicodedata.normalize('NFKD', text.casefold())
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r'\s+', ' ', text).strip()


def matches(text, patterns):
    """Todas las apariciones de los patrones en el texto, patrón por patrón."""
    return chain.from_iterable(map(lambda pattern: pattern.finditer(text), patterns))


def mentions(text, patterns):
    for match in matches(text, patterns):
        before = text[max(0, match.start() - 30):match.start()]
        if not NEGATION.search(before) or CON_O_SIN.search(before):
            return True
    return False


def traits(*texts):
    """{columna: 1, 0 o None} a partir de los textos del aviso (título, descripción)."""
    text = normalize(' . '.join(str(t) for t in texts if t))
    if not text:
        return {column: None for column in DESCRIPTION_FIELDS}
    found = {column: int(mentions(text, COMPILED[column])) for column in DESCRIPTION_FIELDS}
    if found['stairs_only']:  # «no cuenta con ascensor» también nombra el ascensor: gana lo que dice que no.
        found['elevator'] = 0
    return found
