"""Modelo de alquiler: conversión de moneda, regla de precio mínimo y valuaciones en la moneda del aviso
(datos ficticios)."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from actores.analytics.src.entrada import load_error_flags
from entrenamiento import cotizaciones
from entrenamiento.dataset import OPERACIONES, in_pesos
from precio_entorno import valuaciones

SERIES = pd.Series([1500.0, 1510.0, 1530.0], index=pd.to_datetime(['2026-11-06', '2026-11-09', '2026-11-10']))


class ExchangeTests(unittest.TestCase):
    def test_a_weekend_uses_the_last_business_day_and_nothing_is_invented_backwards(self):
        rates = cotizaciones.rate_on(['2026-11-08 14:00', '2026-11-10', '2026-11-01'], SERIES)
        self.assertEqual(rates[:2].tolist(), [1500.0, 1530.0])
        self.assertTrue(np.isnan(rates[2]))

    def test_a_stale_series_leaves_later_listings_unconverted_and_fails_the_latest_quote(self):
        rates = cotizaciones.rate_on(['2026-11-14', '2026-11-16'], SERIES)
        self.assertEqual(rates[0], 1530.0)          # 4 días después del último dato: fin de semana largo
        self.assertTrue(np.isnan(rates[1]))         # 6 días: la serie dejó de actualizarse
        self.assertEqual(cotizaciones.latest(SERIES, today='2026-11-12')[1], 1530.0)
        with self.assertRaises(ValueError):
            cotizaciones.latest(SERIES, today='2026-11-20')

    def test_the_saved_series_reads_back_with_its_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = cotizaciones.save({'2026-11-06': 1500.0, '2026-11-09': 1510.0}, Path(tmp) / 'usd.json',
                                     '2026-11-01', '2026-11-09')
            series, meta = cotizaciones.load(path)
        self.assertEqual(series.tolist(), [1500.0, 1510.0])
        self.assertIn('BCRA', json.dumps(meta, ensure_ascii=False))

    def test_dollar_rents_are_converted_on_their_first_day_and_keep_the_published_price(self):
        df = pd.DataFrame({'currency': ['USD', 'ARS'], 'price': [800.0, 900_000.0],
                           'primera_vista': ['2026-11-09', '2026-11-09'], 'captured_at': ['2026-11-12'] * 2})
        out = in_pesos(df, SERIES)
        self.assertEqual(out['price'].tolist(), [800.0 * 1510.0, 900_000.0])
        self.assertEqual(out['precio_publicado'].tolist(), [800.0, 900_000.0])
        self.assertEqual(out['moneda'].tolist(), ['USD', 'ARS'])


class MinimumPriceTests(unittest.TestCase):
    def test_the_minimum_depends_on_the_operation(self):
        batch = pd.DataFrame({'neighborhood': ['Palermo'] * 2, 'rooms': [2, 2], 'covered_area': [50.0, 50.0],
                              'price': [60_000.0, 600_000.0]})
        sale = load_error_flags(batch)
        rent = load_error_flags(batch, min_price=OPERACIONES['alquiler']['precio_minimo'])
        self.assertEqual(sale['precio_bajo_minimo'].tolist(), [False, False])
        self.assertEqual(rent['precio_bajo_minimo'].tolist(), [True, False])


class RentValuationTests(unittest.TestCase):
    def test_the_rent_frame_keeps_both_currencies_and_compares_in_pesos(self):
        class Store:
            def listings(self):
                return [{'id': 'a:1', 'currency': 'USD', 'price': 1000.0},
                        {'id': 'b:1', 'currency': 'ARS', 'price': 1_200_000.0}]

        frame = valuaciones.frame_from(Store(), rate=1500.0)
        self.assertEqual(frame['price'].tolist(), [1_500_000.0, 1_200_000.0])
        self.assertEqual(frame['precio_publicado'].tolist(), [1000.0, 1_200_000.0])
        self.assertNotIn('currency', frame)
        self.assertEqual(valuaciones.frame_from(Store())['id'].tolist(), ['a:1'])

    def test_the_rent_index_only_describes_pesos_listings_and_the_sale_index_everything(self):
        frame = pd.DataFrame({'id': ['a', 'b', 'c'], 'moneda': ['ARS', 'USD', 'ARS']})
        self.assertEqual(valuaciones.index_locations(frame, {'moneda': 'ARS'})['id'].tolist(), ['a', 'c'])
        self.assertEqual(len(valuaciones.index_locations(frame.drop(columns='moneda'), {'rooms': 2})), 3)

    def test_amounts_round_to_their_scale(self):
        self.assertEqual(valuaciones.rounded([1234.0, 1_234_567.0], [-1, -3]), [1230.0, 1_235_000.0])
        self.assertTrue(np.isnan(valuaciones.rounded([np.nan], [-3])[0]))


if __name__ == '__main__':
    unittest.main()
