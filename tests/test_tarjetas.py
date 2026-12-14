"""Tarjetas de modelos y datos: se arman con informes ficticios, sin leer los artefactos reales."""

import json
import tempfile
import unittest
from pathlib import Path

from entrenamiento import tarjetas


def score(mae, n=100, low=None, high=None, bias=-10.0):
    return {'n': n, 'grupos': n - 10, 'mae': mae, 'mae_ic95': [low or mae - 5, high or mae + 5], 'mdape_pct': 12.0,
            'dentro_20_pct': 0.7, 'sesgo_mediano': bias}


def coverage(n=50, below=0.08, above=0.12):
    return {'n': n, 'esperado_por_cola': 0.1, 'debajo': below, 'debajo_ic95': [0.03, 0.18], 'encima': above,
            'encima_ic95': [0.06, 0.24], 'ancho_relativo_mediano': 0.5}


EVALUATION = {
    'cv_anidada': {'modelos': {
        'Mediana de comparables': {'todos': score(600.0)},
        'Procedimiento publicado': {'todos': score(400.0),
                                    'vs_referencia': {'delta_mae': -200.0, 'ic95': [-220.0, -180.0]}}}},
    'hacia_adelante': {
        'corte': '2026-11-29', 'entrenamiento': 900, 'referencia': score(700.0, 60),
        'procedimiento': score(550.0, 60, bias=-150.0), 'vs_referencia': {'delta_mae': -150.0, 'ic95': [-250.0, -40.0]},
        'por_fuente': {'fuente_a': score(500.0, 40), 'fuente_b': score(650.0, 20)},
        'por_edificio': {'unidad suelta': score(450.0, 35)},
        'calibracion_alerta': {'p_menor_0.10': {'proporcion': 0.08, 'ic95': [0.03, 0.17], 'esperado': 0.1,
                                                'anticonservadora': False}},
        'rangos': {'metodo_elegido': 'cv', 'dentro_de_tolerancia': True, 'tolerancia': 0.05,
                   'cobertura': {'cv': coverage(), 'por_tipo': {'unidad suelta': coverage(35)}}}}}
MODEL = {'version': 'abc123', 'familia': 'HGB (log)', 'sklearn': '1.7.2', 'fecha_utc': '2026-12-12T01:00:00+00:00',
         'avisos_ajuste': 1950, 'avisos_excluidos_por_error_de_carga': 50, 'variables_numericas': ['a', 'b'],
         'variables_categoricas': ['neighborhood'], 'protocolo': 'CV anidada agrupada 5×3',
         'rango': {'tipos_confiables': ['unidad suelta']}}
MANIFEST = {'avisos': 2000, 'grupos': 1700, 'ventana': {'dias': 180, 'hasta': '2026-12-07'},
            'por_mes': {'2026-11': 1200, '2026-12': 800}, 'por_fuente': {'fuente_a': 1500, 'fuente_b': 500},
            'por_origen': {'stock': 1000, 'incremental': 1000},
            'errores_de_carga': {'fuera_del_entrenamiento': 50, 'por_regla': {'precio_menor_25k': 30, 'revisar_p01': 9},
                                 'reglas': {'precio_bajo_minimo': 'precio < mínimo'},
                                 'solo_revisar': {'p01_barrio': 'precio por m² en el 1 % más bajo (solo revisar)'}}}
QUALITY = {'avisos': 2000, 'duras': {'id_repetido': 0, 'precio_fuera_de_rango': 3}, 'blandas': {'pin_impreciso': 12},
           'faltantes_pct_por_fuente': {'fuente_a': {'expenses': 10.0}, 'fuente_b': {'expenses': 100.0}},
           'precision_pin_por_fuente': {'fuente_a': {'≤ 2 m': 1400, 'sin pin': 100}}}
ENTITIES = {'umbral': 0.9, 'precision_objetivo': 0.95, 'pares_candidatos': 12000, 'etiquetados': 200, 'positivos': 80,
            'etiquetador': {'persona': 150, 'regla': 50},
            'medicion': {'emparejador': {'precision': 0.96, 'recall': 0.3,
                                         'ic95': {'precision': [0.88, 1.0], 'recall': [0.2, 0.4]}},
                         'regla_anterior': {'precision': 0.93, 'recall': 0.2,
                                            'ic95': {'precision': [0.83, 1.0], 'recall': [0.13, 0.3]}},
                         'diferencia_ic95': {'precision': [0.0, 0.1], 'recall': [-0.02, 0.16]}},
            'auditoria_regla': {'n': 17, 'acuerdos': 16, 'acuerdo': 0.941, 'ic95': [0.73, 0.99]},
            'coeficientes_estandarizados': {'dif_precio_log': -2.8, 'misma_fuente': -0.1}}


def barrio(value, n, weight):
    return {'valor_m2': value, 'ic95': [value * 0.9, value * 1.1], 'avisos': n, 'sin_contraer_m2': value * 1.02,
            'peso_del_barrio': weight}


VALUATIONS = {'modelo_version': 'abc123', 'generado_utc': '2026-12-12T02:00:00+00:00',
              'indice': {'unidad': {'texto': '2 ambientes, 50 m²'},
                         'barrios': {'Caballito': barrio(2100.0, 300, 0.98), 'Lugano': barrio(1000.0, 20, 0.8)}}}


class TestFormatos(unittest.TestCase):
    def test_numbers_use_decimal_comma_and_typographic_minus(self):
        self.assertEqual(tarjetas.num(1234.56), '1.234,6')
        self.assertEqual(tarjetas.num(-184.1), '−184,1')
        self.assertEqual(tarjetas.num(None), '—')

    def test_interval_separator_avoids_a_dash_between_negative_numbers(self):
        self.assertEqual(tarjetas.ci([419.6, 773.2]), '419,6–773,2')
        self.assertEqual(tarjetas.ci([-293.1, -73.6]), '−293,1; −73,6')

    def test_iso_dates_become_day_month_year(self):
        self.assertEqual(tarjetas.day('2026-11-29T00:00:00'), '29/11/2026')


class TestTarjetas(unittest.TestCase):
    def test_model_card_has_every_section_and_the_report_figures(self):
        text = tarjetas.model_card('venta', EVALUATION, MODEL, MANIFEST)
        for section in ('## Qué es', '## Uso previsto', '## Fuera de alcance', '## Datos', '## Desempeño',
                        '## Prueba hacia adelante', '## Rango P10–P90', '## Alerta conformal', '## Limitaciones',
                        '## Cómo reproducirlo'):
            self.assertIn(section, text)
        self.assertIn('| Procedimiento publicado | 100 | 400,0 | 395,0–405,0 |', text)
        self.assertIn('−150,0 [−250,0; −40,0]', text)
        self.assertIn('subestima', text)
        self.assertIn('USD/m²', text)
        self.assertIn('No es una tasación', text)
        self.assertIn('el barrio', text)

    def test_alert_section_shows_each_calibration_and_the_one_the_model_uses(self):
        rate = {'proporcion': 0.069, 'ic95': [0.055, 0.086], 'esperado': 0.05, 'anticonservadora': True}
        ok = {'proporcion': 0.056, 'ic95': [0.043, 0.072], 'esperado': 0.05, 'anticonservadora': False}
        text = ''.join(tarjetas.alert_section({'p_menor_0.05': ok, 'metodo_elegido': 'reciente',
                                               'por_metodo': {'cv': {'p_menor_0.05': rate},
                                                              'reciente': {'p_menor_0.05': ok}}}))
        self.assertIn('| `cv` (fuera de pliegue) | p < 0,05 | 6,9 % [5,5–8,6] | 5 % | sí |', text)
        self.assertIn('El modelo publicado usa la calibración `reciente`', text)
        self.assertIn('| — | p < 0,10 |', ''.join(tarjetas.alert_section(EVALUATION['hacia_adelante']['calibracion_alerta'])))

    def test_rent_card_uses_its_unit_and_its_limitations(self):
        text = tarjetas.model_card('alquiler', EVALUATION, {**MODEL, 'variables_categoricas': ['neighborhood', 'moneda']})
        self.assertIn('ARS/m² por mes', text)
        self.assertIn('la moneda de publicación', text)
        self.assertIn('deflactar', text)
        self.assertNotIn('## Datos', text)

    def test_matcher_card_reports_precision_recall_and_audit(self):
        text = tarjetas.matcher_card(ENTITIES)
        self.assertIn('| Emparejador | 0,960 [0,880–1,000] | 0,300 [0,200–0,400] |', text)
        self.assertIn('16 de 17', text)
        self.assertLess(text.index('dif_precio_log'), text.index('misma_fuente'))

    def test_index_card_orders_barrios_and_reports_shrinkage(self):
        text = tarjetas.index_card({'venta': VALUATIONS, 'alquiler': None})
        self.assertLess(text.index('| Lugano |'), text.index('| Caballito |'))
        self.assertIn('entre 0,80 y 0,98', text)
        self.assertNotIn('## Alquiler', text)

    def test_data_card_flags_failing_hard_rules_and_reads_old_rule_names(self):
        text = tarjetas.data_card({'venta': QUALITY}, {'venta': MANIFEST})
        self.assertIn('Reglas duras que fallan: precio_fuera_de_rango 3', text)
        self.assertIn('precio_menor_25k: 30', text)
        self.assertIn('precio por m² en el 1 % más bajo (solo revisar): 9', text)
        self.assertIn('| fuente_b | 100,0 |', text)
        self.assertIn('| fuente_a | 1.400 | 100 |', text)
        self.assertIn('Stock contra nuevos', text)

    def test_cards_never_carry_listing_ids_or_coordinates(self):
        text = ''.join([tarjetas.model_card('venta', EVALUATION, MODEL, MANIFEST), tarjetas.matcher_card(ENTITIES),
                        tarjetas.index_card({'venta': VALUATIONS}), tarjetas.data_card({'venta': QUALITY}, {})])
        for forbidden in ('latitude', 'longitude', 'zonaprop:', '"id"'):
            self.assertNotIn(forbidden, text.replace('`latitude`', ''))


class TestBuild(unittest.TestCase):
    def test_build_writes_what_it_can_and_skips_the_rest(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            files = {'evaluacion': EVALUATION, 'modelo': MODEL, 'manifiesto': MANIFEST, 'calidad': QUALITY}
            for name, data in files.items():
                (tmp / f'{name}.json').write_text(json.dumps(data), encoding='utf-8')
            sources = {'venta': {**{name: tmp / f'{name}.json' for name in files}, 'valuaciones': tmp / 'no.json'},
                       'alquiler': {name: tmp / 'no.json' for name in (*files, 'valuaciones')}}
            cards, skipped = tarjetas.build(sources, entities=tmp / 'no.json')
            self.assertEqual(sorted(cards), ['datos.md', 'modelo-venta.md'])
            self.assertEqual(len(skipped), 3)
            written = tarjetas.write(cards, tmp / 'tarjetas')
            self.assertTrue((tmp / 'tarjetas' / 'modelo-venta.md').read_text(encoding='utf-8').startswith('# Tarjeta'))
            self.assertEqual(written, ['datos.md', 'modelo-venta.md'])


if __name__ == '__main__':
    unittest.main()
