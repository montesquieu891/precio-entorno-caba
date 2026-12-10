"""Golden master de `comparables.comparar_todos`: fija la comparación de cada aviso en un catálogo sintético.

Se escribió antes de indexar los avisos parecidos (cierre del recorrido de arquitectura, 10/12/2026): la ruta
de avisos de un barrio comparaba cada aviso con todos los del barrio, O(n²). El archivo
`tests/comparables_golden.json` se revisa como código: si un cambio en la comparación es buscado, se regenera con
COMPARABLES_ACTUALIZAR=1 python -m unittest tests.test_comparables_golden y el diff muestra qué cambió.
"""

import json
import os
import random
import unittest
from pathlib import Path

from precio_entorno import comparables

GOLDEN = Path(__file__).with_name('comparables_golden.json')
FUENTES = ('remax', 'zonaprop', 'century21', 'argenprop')


def catalogo(seed=20261210, n=320):
    """Avisos de dos barrios y dos monedas, con copias entre fuentes, repetidos de una fuente y datos faltantes."""
    rnd = random.Random(seed)
    avisos = []
    for i in range(n):
        rooms = rnd.randint(1, 5)
        area = rnd.choice([None, 0]) if rnd.random() < 0.03 else round(rnd.uniform(22, 40) * rooms, 1)
        currency = 'ARS' if rnd.random() < 0.15 else 'USD'
        m2 = rnd.uniform(1_500, 3_500) * (1_200 if currency == 'ARS' else 1)
        price = None if rnd.random() < 0.02 else round((area or 50) * m2, -2)
        age = rnd.choice([None, None, 0, rnd.randint(0, 60)])
        avisos.append({'id': f'{rnd.choice(FUENTES)}:{i}', 'price': price, 'covered_area': area, 'rooms': rooms,
                       'neighborhood': rnd.choice(('Palermo', 'Caballito')), 'currency': currency, 'age_years': age})
    for i, original in enumerate(rnd.sample(avisos, 40)):  # posibles copias y repetidos de la misma fuente
        copia = dict(original, id=f'{rnd.choice(FUENTES)}:copia{i}')
        if copia['price']:
            copia['price'] += rnd.choice((0, 100, 300))
        avisos.append(copia)
    rnd.shuffle(avisos)
    return avisos


class ComparablesGoldenTests(unittest.TestCase):
    def test_every_listing_compares_as_pinned(self):
        avisos = catalogo()
        found = json.loads(json.dumps(comparables.comparar_todos(avisos, avisos), ensure_ascii=False))
        if os.environ.get('COMPARABLES_ACTUALIZAR'):
            GOLDEN.write_text(json.dumps(found, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
        expected = json.loads(GOLDEN.read_text(encoding='utf-8'))
        self.assertEqual(len(found), len(avisos))
        self.assertEqual(found, expected)

    def test_the_catalog_reaches_every_branch(self):
        results = comparables.comparar_todos(catalogo(), catalogo()).values()
        self.assertTrue({'debajo', 'dentro', 'arriba', None} <= {r['posicion'] for r in results})
        self.assertTrue(any(r.get('sin_antiguedad') for r in results))
        self.assertTrue(any('antigüedad ±10 años' in r.get('criterios', []) for r in results))
        self.assertTrue(any('no informa' in r.get('motivo', '') for r in results))


if __name__ == '__main__':
    unittest.main()
