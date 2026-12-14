"""Dataset desde la base: una fila por aviso, precio de la primera vista, origen y errores de carga (datos ficticios)."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import pandas as pd

from entrenamiento.dataset import build, capture_origins, load_error_flags, read_store, read_zonaprop_capture
from precio_entorno.store import Store


def row(i, barrio='Caballito', price=100_000, area=50, rooms=2, total=55.0, captured='2026-11-20T12:00:00+00:00',
        **extra):
    base = {'id': i, 'neighborhood': barrio, 'covered_area': area, 'rooms': rooms, 'status': 'activo',
            'status_at': None, 'last_seen': captured, 'price_actual': price, 'captured_at': captured,
            'currency': 'USD', 'total_area_m2': total, 'latitude': -34.61, 'longitude': -58.44,
            'location_accuracy_m': None, 'expenses': None, 'age_years': 10, 'condition': None, 'garages': 0,
            'new_build': 0, 'price': price, 'cambios_de_precio': 0}
    return {**base, **extra}


class StoreDatasetTests(unittest.TestCase):
    def test_reads_first_price_without_touching_the_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'base.sqlite3'
            Store(path)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO listings (id, neighborhood, price, covered_area, rooms) "
                           "VALUES ('century21:1', 'Caballito', 90000, 50, 2)")
                db.execute("INSERT INTO listing_details (listing_id, source, url, captured_at, currency) "
                           "VALUES ('century21:1', 'cat', 'https://example.invalid/1', '2026-11-13T12:00:00+00:00', 'USD')")
                db.executemany("INSERT INTO listing_prices VALUES ('century21:1', ?, 'USD', ?)",
                               [(100000, '2026-11-13T12:00:00+00:00'), (90000, '2026-11-29T12:00:00+00:00')])
            before = path.read_bytes()
            rows = read_store(path)
            self.assertEqual(path.read_bytes(), before)
        self.assertEqual((rows.loc[0, 'price'], rows.loc[0, 'price_actual'], rows.loc[0, 'cambios_de_precio']),
                         (100000, 90000, 1))

    def test_origin_separates_new_listings_from_stock_and_sweeps(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)

            def capture(name, ids, sweep=None):
                folder = raw / f'inmobiliarias-{name}'
                folder.mkdir()
                (folder / 'avisos.json').write_text(json.dumps([{'listing_id': i} for i in ids]), encoding='utf-8')
                if sweep is not None:
                    (folder / 'vistos.json').write_text(json.dumps({'century21': {'barrido_completo': sweep}}),
                                                        encoding='utf-8')

            capture('20261107', ['century21:1'])
            capture('20261107-1857', ['century21:2'])           # primer día de la fuente: stock
            capture('20261113-0900', ['century21:1', 'century21:3'], sweep=False)
            capture('20261207-1455', ['century21:4'], sweep=True)  # barrido completo: stock viejo
            origins = capture_origins(raw)
        self.assertEqual(origins, {'century21:1': 'stock', 'century21:2': 'stock',
                                   'century21:3': 'incremental', 'century21:4': 'stock'})

    def test_origin_treats_wide_reads_and_earlier_sightings_as_stock(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)

            def capture(name, ids, seen=None, max_avisos=None):
                folder = raw / f'inmobiliarias-{name}'
                folder.mkdir()
                (folder / 'avisos.json').write_text(json.dumps([{'listing_id': i} for i in ids]), encoding='utf-8')
                if seen is not None:
                    (folder / 'vistos.json').write_text(json.dumps(seen), encoding='utf-8')
                if max_avisos is not None:
                    (folder / 'registro.json').write_text(json.dumps({'max_avisos': max_avisos}), encoding='utf-8')

            capture('20261107', ['mob:1'])
            capture('20261113-0900', ['mob:2', 'mob:3'], seen={'mob': {'barrido_completo': False, 'ids': ['mob:2']}})
            wide = [f'mob:{i}' for i in range(10, 13)]   # Mob nunca prueba un barrido completo, pero leyó todo
            capture('20261207-1510', wide, seen={'mob': {'barrido_completo': False, 'ids': wide}}, max_avisos=2)
            origins = capture_origins(raw, first_seen={'mob:3': '2026-11-08T13:33:32+00:00',  # carga inicial
                                                       'mob:2': '2026-11-13T12:02:00+00:00'})
        self.assertEqual(origins['mob:2'], 'incremental')
        self.assertEqual(origins['mob:3'], 'stock')
        self.assertEqual({origins[i] for i in wide}, {'stock'})

    def test_zonaprop_recent_reads_are_new_listings_and_full_reads_are_stock(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)

            def capture(name, ids, received, **log):
                folder = raw / f'zonaprop-alquiler-{name}'
                folder.mkdir()
                (folder / 'avisos.json').write_text(json.dumps([{'listing_id': i} for i in ids]), encoding='utf-8')
                runs = [{'barrio': 'Caballito', 'recibidos': received}]
                (folder / 'registro.json').write_text(json.dumps({'captura': name, 'corridas': runs, **log}),
                                                      encoding='utf-8')

            capture('20261108', ['zonaprop:1'], 50)                        # primera lectura: stock
            (raw / 'zonaprop-alquiler-20261108-descripcion').mkdir()     # relectura: no cuenta
            capture('20261118-2309', ['zonaprop:1', 'zonaprop:2', 'zonaprop:3'], 25)  # 25 más nuevos, sin max_avisos
            capture('20261213-sin-ficha', ['zonaprop:4'], 1000, con_ficha=False)      # barrio completo
            capture('20261220-0900', ['zonaprop:5'], 25, con_ficha=False, max_avisos=25)
            capture('20261221-0900', ['zonaprop:6'], 300, con_ficha=False, max_avisos=0)
            origins = capture_origins(raw, 'zonaprop-alquiler-', {'zonaprop:3': '2026-11-10T10:00:00+00:00'},
                                      read_zonaprop_capture)
        self.assertEqual(origins, {'zonaprop:1': 'stock', 'zonaprop:2': 'incremental',
                                   'zonaprop:3': 'stock',  # la base ya lo había visto
                                   'zonaprop:4': 'stock', 'zonaprop:5': 'incremental', 'zonaprop:6': 'stock'})

    def test_build_keeps_load_errors_out_of_training_only_and_zonaprop_zero_age_as_missing(self):
        rows = pd.DataFrame([
            row('century21:1'), row('century21:2', price=120_000),
            row('zonaprop:3', age_years=0), row('zonaprop:4', age_years=0, new_build=1),
            row('century21:5', total=200.0),                       # cubierta < 50 % de la total
            row('century21:6', captured='2026-01-01T12:00:00+00:00'),
        ])
        df, summary = build(rows, {'century21:1': 'incremental'}, points={}, window_days=180)
        self.assertNotIn('century21:6', set(df['id']))
        self.assertEqual(summary['ventana']['fuera_de_ventana'], 1)
        by_id = df.set_index('id')
        self.assertEqual(by_id.loc['century21:1', 'origen_captura'], 'incremental')
        self.assertEqual(by_id.loc['zonaprop:3', 'origen_captura'], 'importacion')
        self.assertTrue(pd.isna(by_id.loc['zonaprop:3', 'age_years']))
        self.assertEqual(by_id.loc['zonaprop:4', 'age_years'], 0)
        self.assertFalse(by_id.loc['century21:5', 'entrena'])
        self.assertEqual(summary['errores_de_carga']['fuera_del_entrenamiento'], 1)
        self.assertEqual(by_id.loc['century21:2', 'precio_m2'], 2400)

    def test_low_price_per_m2_is_review_only(self):
        df = pd.DataFrame([row(f'c:{i}', price=100_000 + 1000 * i) for i in range(20)] + [row('c:x', price=60_000)])
        df['precio_m2'] = df['price'] / df['covered_area']
        flags = load_error_flags(df)
        self.assertTrue(flags['revisar_p01'].iloc[-1])
        self.assertFalse(flags['error_de_carga'].iloc[-1])


if __name__ == '__main__':
    unittest.main()
