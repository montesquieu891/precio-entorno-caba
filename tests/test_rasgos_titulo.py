"""Amueblado y temporario de avisos viejos de Zonaprop, leídos del título de la URL (datos ficticios)."""

import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from precio_entorno.rasgos_titulo import backfill, title_from_url, title_traits
from precio_entorno.store import Store

URL = 'https://www.zonaprop.com.ar/propiedades/clasificado/alclapin-{}-{}.html'


def add(store, listing_id, url, furnished=None):
    with closing(store.connect()) as db:
        db.execute("INSERT INTO listings (id, neighborhood, price, covered_area, rooms) VALUES (?, 'Palermo', 1, 40, 2)",
                   (listing_id,))
        db.execute("INSERT INTO listing_details (listing_id, source, url, captured_at, currency, furnished) "
                   "VALUES (?, 'zonaprop', ?, '2026-12-01', 'ARS', ?)", (listing_id, url, furnished))
        db.commit()


class TitleTraitsTests(unittest.TestCase):
    def test_title_comes_from_the_zonaprop_slug_and_other_urls_have_none(self):
        self.assertEqual(title_from_url(URL.format('monoambiente-amoblado-con-balcon', 60756080)),
                         'monoambiente amoblado con balcon')
        self.assertIsNone(title_from_url('https://century21.com.ar/propiedades/506670'))
        self.assertIsNone(title_traits(None))
        self.assertEqual(title_traits(URL.format('alquiler-temporario-2-amb', 1)), {'furnished': 0, 'short_term': 1})

    def test_backfill_fills_only_missing_values_and_skips_urls_without_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'base.sqlite3')
            add(store, 'zonaprop:1', URL.format('depto-amueblado-3-amb', 1))
            add(store, 'zonaprop:2', URL.format('dos-ambientes-luminoso', 2))
            add(store, 'zonaprop:3', URL.format('depto-amueblado', 3), furnished=0)   # ya leído de la descripción
            add(store, 'century21:4', 'https://century21.com.ar/propiedades/4')
            result = backfill(store)
            again = backfill(store)
            with closing(store.connect()) as db:
                rows = {r['listing_id']: (r['furnished'], r['short_term'])
                        for r in db.execute('SELECT listing_id, furnished, short_term FROM listing_details')}
        self.assertEqual(rows['zonaprop:1'], (1, 0))
        self.assertEqual(rows['zonaprop:2'], (0, 0))
        self.assertEqual(rows['zonaprop:3'], (0, 0))   # el dato que había no se pisa
        self.assertEqual(rows['century21:4'], (None, None))
        self.assertEqual((result['completados'], result['furnished']), (3, 1))
        self.assertEqual(again['revisados'], 0)


if __name__ == '__main__':
    unittest.main()
