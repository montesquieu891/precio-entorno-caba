"""Capa de datos: contrato, historia de cada aviso y resolución de entidades (datos ficticios)."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from entrenamiento import contrato_datos, entidades, historia

SQUARE = {'type': 'Polygon', 'coordinates': [[[-58.45, -34.62], [-58.43, -34.62], [-58.43, -34.60],
                                               [-58.45, -34.60], [-58.45, -34.62]]]}


def listing(i, price=100_000, area=50, rooms=2, lat=-34.6101234, lon=-58.4401234, **extra):
    base = {'id': i, 'neighborhood': 'Caballito', 'price': price, 'covered_area': area, 'rooms': rooms,
            'currency': 'USD', 'captured_at': '2026-11-20T12:00:00+00:00', 'total_area_m2': area + 5,
            'latitude': lat, 'longitude': lon, 'expenses': None, 'age_years': 10, 'garages': 0}
    return {**base, **extra}


class ContractTests(unittest.TestCase):
    def test_pin_precision_comes_from_published_decimals(self):
        precision = contrato_datos.pin_precision_m(pd.Series([-34.61, -34.612, -34.6123456, np.nan]),
                                                   pd.Series([-58.44123, -58.441, -58.4412345, -58.44]))
        self.assertAlmostEqual(precision[0], 1_113.2, places=1)   # 2 decimales en la latitud
        self.assertAlmostEqual(precision[1], 111.32, places=2)
        self.assertLess(precision[2], 1)
        self.assertTrue(np.isnan(precision[3]))

    def test_clean_base_passes_and_soft_rules_are_counted(self):
        df = pd.DataFrame([listing('remax:1'), listing('remax:2', lat=-34.7001234, lon=-58.5001234),
                           listing('century21:3', lat=-34.61, lon=-58.44)])
        columns, report = contrato_datos.check(df, 'venta', {'Caballito': SQUARE}, today='2026-12-01')
        contrato_datos.validate(report)
        self.assertEqual(report['blandas']['pin_fuera_del_barrio'], 1)
        self.assertEqual(report['blandas']['pin_impreciso'], 1)
        self.assertEqual(columns['pin_calidad'].tolist(), ['publicada', None, 'publicada'])

    def test_hard_rules_stop_the_dataset(self):
        df = pd.DataFrame([listing('remax:1'), listing('remax:1'), listing('remax:2', currency='ARS'),
                           listing('remax:3', captured_at='2027-05-01T00:00:00+00:00')])
        _, report = contrato_datos.check(df, 'venta', today='2026-12-01')
        self.assertEqual((report['duras']['id_repetido'], report['duras']['moneda_invalida'],
                          report['duras']['captura_ilegible_o_futura']), (2, 1, 1))
        with self.assertRaisesRegex(ValueError, 'no cumple el contrato'):
            contrato_datos.validate(report)

    def test_shared_pins_are_counted(self):
        df = pd.DataFrame([listing(f'century21:{i}', lat=-34.61, lon=-58.44) for i in range(5)]
                          + [listing('remax:9')])
        self.assertEqual(contrato_datos.pin_shared(df).tolist(), [5, 5, 5, 5, 5, 1])

    def test_compare_reports_changes_against_previous_run(self):
        now = {'operacion': 'venta', 'avisos': 12, 'blandas': dict.fromkeys(contrato_datos.SOFT, 2)}
        before = {'operacion': 'venta', 'avisos': 10, 'blandas': dict.fromkeys(contrato_datos.SOFT, 3)}
        deltas = contrato_datos.compare(now, before)
        self.assertEqual((deltas['avisos'], deltas['blandas.pin_impreciso']), (2, -1))
        self.assertEqual(contrato_datos.compare(now, {**before, 'operacion': 'alquiler'}), {})


class HistoryTests(unittest.TestCase):
    def test_price_changes_and_unseen_listings(self):
        prices = pd.DataFrame({'id': ['c:1', 'c:1', 'c:2'], 'price': [100, 90, 50], 'currency': 'USD',
                               'seen_at': ['2026-11-01T00:00:00+00:00', '2026-11-11T00:00:00+00:00',
                                           '2026-11-05T00:00:00+00:00']})
        listings = pd.DataFrame({'id': ['c:1', 'c:2'], 'status': ['activo', 'no_visto'],
                                 'status_at': [None, '2026-11-25T00:00:00+00:00'],
                                 'last_seen': ['2026-11-30T00:00:00+00:00', '2026-11-05T00:00:00+00:00']})
        h = historia.build(prices, listings).set_index('id')
        self.assertEqual((h.loc['c:1', 'cambios_de_precio'], h.loc['c:1', 'cambio_pct']), (1, -10.0))
        self.assertEqual(h.loc['c:1', 'dias_hasta_primer_cambio'], 10)
        self.assertEqual((h.loc['c:1', 'dias_publicado'], bool(h.loc['c:1', 'dado_de_baja'])), (29, False))
        self.assertEqual((h.loc['c:2', 'dias_publicado'], bool(h.loc['c:2', 'dado_de_baja'])), (20, True))

    def test_kaplan_meier_matches_hand_computation(self):
        km = historia.kaplan_meier([1, 2, 2, 3, 4], [1, 1, 0, 1, 0])
        self.assertEqual(km['en_riesgo'].tolist(), [5, 4, 2])
        np.testing.assert_allclose(km['supervivencia'], [0.8, 0.6, 0.3])

    def test_logrank_detects_a_group_that_leaves_earlier(self):
        rng = np.random.default_rng(0)
        fast, slow = rng.exponential(5, 200), rng.exponential(15, 200)
        durations = np.concatenate([fast, slow])
        group = np.r_[np.ones(200, bool), np.zeros(200, bool)]
        result = historia.logrank(durations, np.ones(400, bool), group)
        self.assertLess(result['p_valor'], 0.001)
        self.assertGreater(result['observados'], result['esperados'])
        same = historia.logrank(rng.exponential(10, 400), np.ones(400, bool), group)
        self.assertGreater(same['p_valor'], 0.01)


class EntityTests(unittest.TestCase):
    def frame(self):
        rows = [
            listing('zonaprop:1', 120_000, 60, lat=-34.6101234, lon=-58.4401234),
            listing('century21:9', 121_000, 61, lat=-34.6101300, lon=-58.4401300),   # copia del 1
            listing('remax:4', 200_000, 60, lat=-34.6001234, lon=-58.4301234),       # otro inmueble
            listing('remax:5', 120_000, 90, rooms=4),                                # otro bloque
            listing('zonaprop:7', 80_000, 40, rooms=1, neighborhood='Almagro'),
        ]
        return pd.DataFrame(rows)

    def test_blocking_keeps_same_barrio_rooms_and_area(self):
        pairs = entidades.candidate_pairs(entidades.prepare(self.frame()))
        keys = set(zip(pairs['id_a'], pairs['id_b']))
        self.assertEqual(keys, {('century21:9', 'zonaprop:1'), ('century21:9', 'remax:4'),
                                ('remax:4', 'zonaprop:1')})

    def test_distance_only_when_both_pins_are_precise(self):
        df = self.frame()
        df.loc[2, ['latitude', 'longitude']] = [-34.61, -58.44]            # redondeado: ~1 km
        pairs = entidades.candidate_pairs(entidades.prepare(df))
        features = entidades.pair_features(pairs).set_index(pairs['id_a'] + '|' + pairs['id_b'])
        self.assertLess(np.expm1(features.loc['century21:9|zonaprop:1', 'distancia_log']), 5)
        self.assertTrue(np.isnan(features.loc['remax:4|zonaprop:1', 'distancia_log']))

    def test_sample_weights_add_up_to_all_candidate_pairs(self):
        rng = np.random.default_rng(1)
        n = 400
        df = pd.DataFrame([listing(f'remax:{i}', price=float(rng.integers(90, 110) * 1000),
                                   area=float(rng.integers(48, 53)), lat=-34.61 - rng.random() / 1000,
                                   lon=-58.44 - rng.random() / 1000) for i in range(n)])
        pairs = entidades.candidate_pairs(entidades.prepare(df))
        sample = entidades.stratified_sample(pairs, entidades.pair_features(pairs), per_stratum=20)
        self.assertAlmostEqual(sample['peso'].sum(), len(pairs), delta=1e-6)
        self.assertLessEqual(sample['estrato'].value_counts().max(), 20)

    def test_threshold_reaches_target_precision(self):
        probability = np.array([0.95, 0.9, 0.8, 0.7, 0.4, 0.2])
        y = np.array([1, 1, 1, 0, 1, 0])
        threshold, _ = entidades.choose_threshold(probability, y, np.ones(6), target=0.95)
        self.assertEqual(threshold, 0.8)
        weighted = entidades.weighted_rates(y, probability >= threshold, np.array([1, 1, 1, 1, 10, 1]))
        self.assertAlmostEqual(weighted['recall'], 3 / 13)

    def test_chains_are_cut_when_area_or_price_spread_too_much(self):
        class Fixed:
            def predict_proba(self, X):
                return np.column_stack([np.zeros(len(X)), np.full(len(X), 0.9)])

        rows = [listing('remax:1', 100_000, 50), listing('remax:2', 112_000, 56), listing('remax:3', 125_000, 63),
                listing('zonaprop:8', 300_000, 120, rooms=4), listing('century21:8', 301_000, 121, rooms=4)]
        groups = entidades.group_ids(pd.DataFrame(rows), {'model': Fixed(), 'threshold': 0.5,
                                                          'features': entidades.FEATURES})
        self.assertEqual(len(set(groups[:3])), 3)                  # 1–2–3 encadenados: 63/50 > 1,25
        self.assertEqual(groups[3], groups[4])
        self.assertEqual(groups[3], 'inm:century21:8')

    def test_matcher_learns_duplicates_and_beats_the_old_rule_on_recall(self):
        rng = np.random.default_rng(2)
        rows = []
        for i in range(120):
            price, area = float(rng.integers(80, 300) * 1000), float(rng.integers(40, 120))
            lat, lon = -34.61 - rng.random() / 50, -58.44 - rng.random() / 50
            rows.append(listing(f'zonaprop:{i}', price, area, lat=round(lat, 7), lon=round(lon, 7)))
            if i % 2 == 0:                                           # copia con precio un poco distinto
                rows.append(listing(f'century21:{i}', price * 1.03, area + 1, lat=round(lat + 1e-5, 7),
                                    lon=round(lon, 7)))
        df = pd.DataFrame(rows)
        pairs = entidades.candidate_pairs(entidades.prepare(df))
        y = (pairs['id_a'].str.split(':').str[1] == pairs['id_b'].str.split(':').str[1]).astype(int)
        labeled = pairs[['id_a', 'id_b']].assign(estrato=0, peso=1.0, y=y.to_numpy())
        bundle = entidades.fit(df, labeled)
        measured = bundle['report']['medicion']
        self.assertGreaterEqual(measured['emparejador']['precision'], 0.9)
        self.assertGreater(measured['emparejador']['recall'], measured['regla_anterior']['recall'])
        groups = pd.Series(entidades.group_ids(df, bundle), index=df['id'])
        self.assertEqual(groups['zonaprop:0'], groups['century21:0'])
        self.assertNotEqual(groups['zonaprop:1'], groups['zonaprop:0'])


class LabelSplitTests(unittest.TestCase):
    def features(self, **over):
        base = {'misma_fuente': 0.0, 'misma_ambientes': 1.0, 'dif_cubierta': 0.0, 'dif_total': 0.0,
                'dif_precio_log': 0.0, 'dif_edad': np.nan}
        return pd.DataFrame([{**base, **o} for o in over.get('rows', [{}])])

    def test_rules_settle_only_what_the_listing_already_says(self):
        f = self.features(rows=[{'dif_cubierta': 0.10},                              # distinto
                                {'misma_ambientes': 0.0, 'dif_cubierta': 0.03},      # distinto
                                {'misma_ambientes': 0.0},                            # ambientes solos: dudoso
                                {'dif_edad': 20.0},                                  # antigüedad sola: dudoso
                                {},                                                  # mismo
                                {'misma_fuente': 1.0},                               # misma fuente: dudoso
                                {'dif_precio_log': 0.08}])                           # precio a 8 %: dudoso
        label, reason = entidades.rule_label(f)
        self.assertEqual(label.tolist(), ['distinto', 'distinto', None, None, 'mismo', None, None])
        self.assertEqual(reason[0], 'cubierta a más de 5 %')
        self.assertIsNone(reason[2])

    def test_person_sees_doubtful_and_audited_pairs_and_wins_over_the_rule(self):
        sample = pd.DataFrame({'id_a': ['a', 'b', 'c'], 'id_b': ['x', 'y', 'z'], 'estrato': 0, 'peso': 1.0})
        rules = pd.DataFrame({'id_a': ['a', 'b'], 'id_b': ['x', 'y'], 'etiqueta': ['distinto', 'mismo'],
                              'motivo': ['m1', 'm2'], 'auditar': [False, True]})
        self.assertEqual(entidades.human_queue(sample, rules)['id_a'].tolist(), ['b', 'c'])
        human = pd.DataFrame({'id_a': ['b', 'c'], 'id_b': ['y', 'z'], 'etiqueta': ['distinto', 'mismo'],
                              'fecha_utc': '2026-12-11'})
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / n for n in ('muestra.csv', 'pares.csv', 'reglas.csv')]
            for frame, path in zip((sample, human, rules), paths):
                frame.to_csv(path, index=False)
            labels = entidades.read_labels(*paths).set_index('id_a')
        self.assertEqual(labels.loc['b', 'etiquetador'], 'persona')
        self.assertEqual(labels.loc['b', 'y'], 0)
        self.assertEqual(labels.loc['a', 'etiquetador'], 'regla')
        result = entidades.audit(rules, human)
        self.assertEqual((result['n'], result['acuerdos']), (1, 0))
        self.assertEqual(result['desacuerdos'][0]['motivo'], 'm2')
        gone = pd.concat([human, pd.DataFrame([{'id_a': 'a', 'id_b': 'x', 'etiqueta': 'no_se_caido'}])])
        self.assertEqual(entidades.undecided(sample, gone), {'total': 1, 'por_motivo': {'no_se_caido': 1},
                                                             'por_estrato': {0: 1}})


if __name__ == '__main__':
    unittest.main()
