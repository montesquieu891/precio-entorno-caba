"""Tarjetas de los modelos y de los datos, generadas desde los informes que dejan el entrenamiento y la evaluación.

    python -m entrenamiento.tarjetas        # reescribe docs/tarjetas/*.md

Una tarjeta por modelo (venta, alquiler, emparejador de duplicados e índice por barrio) y una de los datos. Siguen
la estructura de las *model cards* (Mitchell et al., 2019) y las *datasheets for datasets* (Gebru et al., 2021):
qué es, para qué sirve y para qué no, con qué datos, cuánto acierta con su IC, cómo cubre su rango, qué limitaciones
tiene y cómo se reproduce.

Las cifras salen de los informes, nunca se copian a mano: después de cada reentrenamiento se regeneran y quedan al
día. El texto fijo (uso previsto, fuera de alcance, limitaciones) vive acá. Una tarjeta cuyos informes no están en
esta PC (los artefactos de `data/processed/` no van a Git) se saltea con un aviso.

Fuentes de cada tarjeta:
- venta: `reports/modelo/evaluacion.json`, `actores/analytics/src/modelo/evaluacion.json` y el manifiesto del dataset;
- alquiler: `reports/modelo-alquiler/evaluacion.json`, `data/processed/inferencia-alquiler/evaluacion.json` y su
  manifiesto;
- emparejador: `reports/datos/entidades.json`;
- índice por barrio: `data/processed/valuaciones/{venta,alquiler}.json`;
- datos: `reports/datos/calidad-{venta,alquiler}.json` y los dos manifiestos.
"""

import argparse
import json
from itertools import chain
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/tarjetas'
HEADER = ('> Generada con `python -m entrenamiento.tarjetas` a partir de los informes del entrenamiento y la '
          'evaluación. No se edita a mano: se regenera después de cada reentrenamiento.\n')
PROCEDURE, REFERENCE = 'Procedimiento publicado', 'Mediana de comparables'

SOURCES = {
    'venta': {'evaluacion': ROOT / 'reports/modelo/evaluacion.json',
              'modelo': ROOT / 'actores/analytics/src/modelo/evaluacion.json',
              'manifiesto': ROOT / 'data/processed/dataset-base/manifiesto.json',
              'calidad': ROOT / 'reports/datos/calidad-venta.json',
              'valuaciones': ROOT / 'data/processed/valuaciones/venta.json'},
    'alquiler': {'evaluacion': ROOT / 'reports/modelo-alquiler/evaluacion.json',
                 'modelo': ROOT / 'data/processed/inferencia-alquiler/evaluacion.json',
                 'manifiesto': ROOT / 'data/processed/dataset-alquiler/manifiesto.json',
                 'calidad': ROOT / 'reports/datos/calidad-alquiler.json',
                 'valuaciones': ROOT / 'data/processed/valuaciones/alquiler.json'},
}
ENTITIES = ROOT / 'reports/datos/entidades.json'

UNIT = {'venta': 'USD/m²', 'alquiler': 'ARS/m² por mes'}
TARGET = {'venta': 'precio de publicación de venta en USD por m² cubierto, en su primera vista',
          'alquiler': 'alquiler mensual publicado en ARS por m² cubierto, en su primera vista (los avisos en USD se '
                      'convierten con el oficial del BCRA del día)'}
SERVED_BY = {
    'venta': 'el Actor de Apify (inferencia en cada corrida, con salida a Google Sheets y Looker Studio), la web '
             '(rango en cada aviso e índice por barrio) y la lectura de las alertas.',
    'alquiler': 'la web, con el rango en cada aviso e índice por barrio en búsquedas en pesos. No va al Actor de '
                'Apify ni a Git: tiene coordenadas e ids de avisos.',
}
INTENDED = [
    'Dar una referencia del precio de publicación esperado para un aviso con estas características y esta ubicación, '
    'con un rango P10–P90 donde caen 8 de cada 10 avisos parecidos.',
    'Ordenar y filtrar avisos: cuánto se aparta un aviso de lo esperado, con un p-valor conformal y control de falsas '
    'alarmas (Benjamini–Hochberg por barrio).',
    'Comparar ubicaciones con el índice por barrio (misma unidad estándar en cada ubicación).',
]
OUT_OF_SCOPE = [
    'No es una tasación ni un precio de cierre: aprende precios **publicados**, que suelen ser más altos que los de '
    'operación.',
    'No dice si un aviso conviene ni si es una oportunidad: «debajo de lo esperado» exige un desvío grande y pasar el '
    'control de falsas alarmas.',
    'No sirve para casas, PH, locales ni para fuera de CABA: se entrenó solo con departamentos de los 48 barrios.',
    'No usa ni infiere datos personales. Los delitos registrados se muestran como contexto, con su período y unidad '
    'geográfica, pero no son variable del modelo: no superaron al placebo.',
]
LIMITS = {
    'venta': [
        'Los emprendimientos (3 o más unidades publicadas en el mismo edificio) se publican más caros y con más '
        'dispersión; ahí el rango no alcanzó la cobertura nominal y se muestra solo la estimación.',
        'Una parte de los pines es imprecisa o genérica (ver la tarjeta de datos): las variables espaciales tienen '
        'error de medición en esos avisos.',
    ],
    'alquiler': [
        'El oficial del BCRA reemplaza al MEP, que el BCRA no publica: con una brecha que se mueve, el segmento en '
        'dólares puede quedar sesgado.',
        'No hay pares de duplicados etiquetados de alquiler: los grupos salen de la regla anterior.',
        'El objetivo no está deflactado: con alquileres en pesos e inflación mensual, el modelo envejece rápido. Hay '
        'que deflactar por IPC cuando la base cubra varios meses.',
    ],
}
COMMON_LIMITS = [
    'La base cubre pocas semanas de avisos nuevos: la prueba hacia adelante tiene pocos cientos de avisos y su IC es '
    'ancho. El ciclo de reentrenamiento (`entrenamiento.ciclo`) la repite con cada tirada.',
    'Los avisos de stock viejo (barridos completos) se publicaron antes de entrar a la base: su «primera vista» no es '
    'su fecha de publicación. La prueba hacia adelante usa solo avisos nuevos en el mercado.',
]
REPRODUCE = {
    'venta': ['python -m entrenamiento.dataset',
              'python -m entrenamiento.evaluar',
              'python -m entrenamiento.entrenar entrenar',
              'python -m precio_entorno.apify_analytics empaquetar   # publicar requiere autorización'],
    'alquiler': ['python -m entrenamiento.cotizaciones --desde 2026-10-01',
                 'python -m entrenamiento.dataset --operacion alquiler',
                 'python -m entrenamiento.evaluar --dataset data/processed/dataset-alquiler/dataset_modelo.csv '
                 '--informe reports/modelo-alquiler --salida data/processed/evaluacion-alquiler',
                 'python -m entrenamiento.entrenar entrenar --dataset data/processed/dataset-alquiler/dataset_modelo.csv '
                 '--evaluacion reports/modelo-alquiler/evaluacion.json '
                 '--oof data/processed/evaluacion-alquiler/predicciones_oof.csv --salida data/processed/inferencia-alquiler',
                 'python -m precio_entorno.valuaciones --operacion alquiler'],
}


def read(path):
    """El JSON de `path`, o None si no está en esta PC."""
    path = Path(path)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None


CATEGORICAL_NAMES = {'neighborhood': 'el barrio', 'moneda': 'la moneda de publicación', 'agency': 'la fuente'}
ALERT_NAMES = {'p_menor_0.05': 'p < 0,05', 'p_menor_0.10': 'p < 0,10'}

ALERT_METHODS = {'cv': '`cv` (fuera de pliegue)', 'reciente': '`reciente` (avisos nuevos de la validación interna)'}


def alert_rows(method, rates):
    label = ALERT_METHODS.get(method, method or '—')
    return [f"| {label} | {ALERT_NAMES.get(name, name)} | {pct(a['proporcion'])} [{pct_ci(a['ic95'])}] | "
            f"{pct(a['esperado'], 0)} | {'sí' if a['anticonservadora'] else 'no'} |\n" for name, a in rates.items()]


def alert_section(alert):
    """La alerta con cada calibración y la elegida (los informes viejos traen solo las tasas, sin método)."""
    if not alert:
        return []
    methods = alert.get('por_metodo') or {alert.get('metodo_elegido', ''): {
        k: v for k, v in alert.items() if k.startswith('p_menor_')}}
    chosen = alert.get('metodo_elegido')
    lines = ['\n## Alerta conformal\n\n',
             '| Calibración | Umbral | Proporción en avisos nuevos [IC 95 %] | Esperado | ¿Anticonservadora? |\n'
             '|---|---|---|---|---|\n']
    lines += list(chain.from_iterable(alert_rows(m, rates) for m, rates in methods.items()))
    if chosen:
        lines.append(f"\nEl modelo publicado usa la calibración {ALERT_METHODS.get(chosen, chosen)}. La regla: la que menos "
                     'se pasa de lo prometido en el peor umbral; si ninguna se pasa, `cv`.\n')
    return lines


def num(value, digits=1):
    """Número con coma decimal, punto de miles y signo menos tipográfico, como el resto de la documentación."""
    if value is None:
        return '—'
    text = f'{value:,.{digits}f}'
    return text.replace(',', '_').replace('.', ',').replace('_', '.').replace('-', '−')


def count(value):
    return num(value, 0) if isinstance(value, (int, float)) else str(value)


def ci(pair, digits=1):
    """Intervalo: «a–b» si los dos extremos son positivos; «a; b» si hay signos (un guion entre negativos confunde)."""
    if not pair or pair[0] is None:
        return '—'
    sep = '–' if min(pair) >= 0 else '; '
    return f'{num(pair[0], digits)}{sep}{num(pair[1], digits)}'


def day(iso):
    """AAAA-MM-DD… → DD/MM/AAAA."""
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}' if iso and len(iso) >= 10 else '—'


def pct_ci(pair):
    """IC de una proporción, en puntos porcentuales."""
    return ci([100 * pair[0], 100 * pair[1]]) if pair else '—'


def pct(value, digits=1):
    return '—' if value is None else f'{num(100 * value, digits)} %'


def bullets(items):
    return ''.join(f'- {item}\n' for item in items)


def code_block(lines):
    return '```\n' + '\n'.join(lines) + '\n```\n'


def score_row(name, s, delta=None):
    """Fila de una tabla de desempeño: MAE con IC, MdAPE, ±20 %, sesgo mediano y ΔMAE contra la referencia."""
    change = f"{num(delta['delta_mae'])} [{ci(delta['ic95'])}]" if delta else '—'
    return (f"| {name} | {count(s.get('n', '—'))} | {num(s['mae'])} | {ci(s['mae_ic95'])} | {num(s['mdape_pct'])} % | "
            f"{pct(s.get('dentro_20_pct'), 0)} | {num(s['sesgo_mediano'])} | {change} |\n")


SCORE_HEAD = ('| | n | MAE | IC 95 % | MdAPE | ±20 % | Sesgo mediano | ΔMAE contra comparables [IC 95 %] |\n'
              '|---|---|---|---|---|---|---|---|\n')


def group_rows(groups):
    return [score_row(name, s) for name, s in sorted(groups.items(), key=lambda kv: -kv[1]['n'])]


def coverage_row(name, c):
    return (f"| {name} | {count(c['n'])} | {pct(c['debajo'])} [{pct_ci(c['debajo_ic95'])}] | "
            f"{pct(c['encima'])} [{pct_ci(c['encima_ic95'])}] | {pct(c['ancho_relativo_mediano'], 0)} |\n")


def model_card(operation, evaluation, model, manifest=None):
    """Tarjeta de un modelo de precios (venta o alquiler)."""
    unit = UNIT[operation]
    cv = evaluation['cv_anidada']['modelos']
    proc, fwd = cv[PROCEDURE], evaluation['hacia_adelante']
    ranges = fwd.get('rangos') or {}
    chosen = (ranges.get('cobertura') or {}).get(ranges.get('metodo_elegido'))
    lines = [f'# Tarjeta del modelo de {operation}\n\n', HEADER,
             '\n## Qué es\n\n',
             bullets([f'**Estima** el {TARGET[operation]}. La unidad de todas las métricas es {unit}.',
                      f"**Versión** `{model.get('version', 'sin versión')}`: {model['familia']}, scikit-learn "
                      f"{model['sklearn']}, ajustado el {day(model['fecha_utc'])} con {count(model['avisos_ajuste'])} "
                      f"avisos ({count(model['avisos_excluidos_por_error_de_carga'])} errores de carga quedaron fuera "
                      'del ajuste).',
                      f"**Variables:** {len(model['variables_numericas'])} numéricas (estructura, rasgos de la "
                      f"descripción, entorno, vecinos, edificio y calidad del pin) y, como categóricas, "
                      f"{' y '.join(CATEGORICAL_NAMES.get(c, c) for c in model['variables_categoricas'])}. Diccionario: "
                      '[`docs/diccionario-modelo.md`](../diccionario-modelo.md).',
                      f'**Lo usan** {SERVED_BY[operation]}',
                      f"**Protocolo:** {model.get('protocolo', 'CV anidada agrupada')}, con prueba hacia adelante en "
                      'avisos nuevos en el mercado ([`docs/modelo-protocolo-unico.md`](../modelo-protocolo-unico.md)).']),
             '\n## Uso previsto\n\n', bullets(INTENDED),
             '\n## Fuera de alcance\n\n', bullets(OUT_OF_SCOPE)]
    if manifest:
        lines += ['\n## Datos\n\n', manifest_lines(manifest)]
    lines += ['\n## Desempeño: CV anidada agrupada por edificio\n\n',
              f"{count(proc['todos']['n'])} avisos en {count(proc['todos']['grupos'])} grupos. La familia y los hiperparámetros se "
              'eligen en el pliegue interno: el MAE mide el procedimiento que se publica.\n\n', SCORE_HEAD]
    lines += [score_row(name, s['todos'], s.get('vs_referencia')) for name, s in cv.items()]
    lines += ['\n## Prueba hacia adelante (confirmatoria)\n\n',
              f"Entrena con {count(fwd['entrenamiento'])} avisos vistos antes del {day(fwd['corte'])} y se mide con "
              f"{count(fwd['procedimiento']['n'])} avisos nuevos en el mercado desde esa fecha, sin los que ya estaban en el "
              'entrenamiento con otro id.\n\n', SCORE_HEAD,
              score_row(REFERENCE, fwd['referencia']), score_row(PROCEDURE, fwd['procedimiento'], fwd['vs_referencia']),
              f"\nSesgo mediano = estimación − precio publicado: {num(fwd['procedimiento']['sesgo_mediano'])} {unit} "
              f"({'subestima' if fwd['procedimiento']['sesgo_mediano'] < 0 else 'sobrestima'} los avisos nuevos).\n",
              '\n**Por fuente**\n\n', SCORE_HEAD, *group_rows(fwd.get('por_fuente') or {}),
              '\n**Por tipo de unidad**\n\n', SCORE_HEAD, *group_rows(fwd.get('por_edificio') or {})]
    if chosen:
        trusted = ', '.join((model.get('rango') or {}).get('tipos_confiables') or []) or 'ninguno'
        lines += ['\n## Rango P10–P90 (regresión cuantílica conformalizada)\n\n',
                  f"Cada cola debería dejar afuera el {pct(chosen['esperado_por_cola'], 0)} de los avisos. Calibración "
                  f"elegida: `{ranges['metodo_elegido']}`, "
                  f"{'dentro' if ranges.get('dentro_de_tolerancia') else 'fuera'} de la tolerancia de "
                  f"±{num(100 * ranges.get('tolerancia', 0), 0)} puntos por cola.\n\n"
                  '| Avisos nuevos | n | Por debajo [IC 95 %] | Por encima [IC 95 %] | Ancho relativo mediano |\n'
                  '|---|---|---|---|---|\n', coverage_row('todos', chosen)]
        lines += [coverage_row(kind, c) for kind, c in ((ranges.get('cobertura') or {}).get('por_tipo') or {}).items()]
        lines.append(f'\nEl rango se muestra solo para los tipos de unidad que cubrieron bien: {trusted}.\n')
    lines += alert_section(fwd.get('calibracion_alerta') or {})
    lines += ['\n## Limitaciones\n\n', bullets(LIMITS[operation] + COMMON_LIMITS),
              '\n## Cómo reproducirlo\n\n', code_block(REPRODUCE[operation]),
              '\nEl notebook [`notebooks/reproduccion.ipynb`](../../notebooks/reproduccion.ipynb) corre todo desde la '
              'base y compara las cifras con estas.\n']
    return ''.join(lines)


def manifest_lines(manifest):
    window = manifest.get('ventana') or {}
    months = ', '.join(f'{m[5:7]}/{m[:4]} {count(n)}' for m, n in (manifest.get('por_mes') or {}).items())
    items = [f"{count(manifest['avisos'])} avisos y {count(manifest.get('grupos', '—'))} grupos (copias del mismo "
             f"inmueble y unidades del mismo edificio). Ventana de {window.get('dias', '—')} días hasta el "
             f"{day(window.get('hasta'))}; primera vista por mes: {months}.",
             'Fuentes: ' + ', '.join(f'{s} {count(n)}' for s, n in (manifest.get('por_fuente') or {}).items()) + '.',
             'Origen: ' + ', '.join(f'{o} {count(n)}' for o, n in (manifest.get('por_origen') or {}).items())
             + ' («incremental» = nuevo en el mercado).']
    if manifest.get('por_moneda'):
        items.append('Moneda publicada: ' + ', '.join(f'{c} {count(n)}' for c, n in manifest['por_moneda'].items()) + '.')
    return bullets(items) + '\nMás detalle en la [tarjeta de datos](datos.md).\n'


def matcher_card(report):
    """Tarjeta del emparejador de duplicados (resolución de entidades)."""
    m = report['medicion']
    lines = ['# Tarjeta del emparejador de duplicados\n\n', HEADER, '\n## Qué es\n\n',
             bullets(['Decide si dos avisos son **el mismo inmueble** publicado en dos fuentes, o dos veces en la '
                      'misma. Es una regresión logística sobre variables del par (estandarizadas, con indicador de faltantes): diferencia de superficie, '
                      'de precio y de expensas, distancia entre pines, coincidencia de ambientes, cocheras y rasgos.',
                      f"Umbral de decisión {num(report['umbral'], 3)}, elegido para una precisión de al menos "
                      f"{num(report['precision_objetivo'], 2)}. Los grupos salen por componentes conexas, con un control "
                      'de encadenamiento: la superficie y el precio dentro de un grupo no pueden dispersarse de más.',
                      'Lo usan los grupos de la validación cruzada (un inmueble nunca queda a los dos lados), la '
                      'deduplicación de alertas y los conteos por barrio. Solo venta: en alquiler no hay etiquetas.']),
             '\n## Datos\n\n',
             bullets([f"{count(report['pares_candidatos'])} pares candidatos tras el bloqueo (mismo barrio, ambientes ±1 y "
                      'cubierta ±15 %).',
                      f"{report['etiquetados']} pares etiquetados ({report['positivos']} «mismo inmueble»): "
                      + ', '.join(f'{n} por {who}' for who, n in (report.get('etiquetador') or {}).items())
                      + '. La muestra es estratificada por probabilidad, con pesos de diseño.']),
             '\n## Desempeño (fuera de pliegue, ponderado por el diseño)\n\n',
             '| | Precisión [IC 95 %] | Recall [IC 95 %] |\n|---|---|---|\n',
             matcher_row('Emparejador', m['emparejador']), matcher_row('Regla anterior', m['regla_anterior']),
             f"\nDiferencia emparejador − regla (IC 95 %): precisión [{ci(m['diferencia_ic95']['precision'], 3)}], recall "
             f"[{ci(m['diferencia_ic95']['recall'], 3)}].\n"]
    audit = report.get('auditoria_regla')
    if audit:
        lines.append(f"\nLas etiquetas puestas por regla se auditaron a ciegas: una persona coincidió en "
                     f"{audit['acuerdos']} de {audit['n']} ({pct(audit['acuerdo'])}, IC {pct_ci(audit['ic95'])} %).\n")
    lines += ['\n## Coeficientes estandarizados\n\n', '| Variable | Coeficiente |\n|---|---|\n']
    lines += [f'| `{k}` | {num(v, 3)} |\n' for k, v in sorted(report['coeficientes_estandarizados'].items(),
                                                               key=lambda kv: -abs(kv[1]))]
    lines += ['\n## Uso previsto y límites\n\n',
              bullets(['Es conservador a propósito: prefiere dejar dos copias separadas antes que juntar dos inmuebles '
                       'distintos. Con un recall bajo, los conteos por barrio todavía pueden contar dos veces algunos '
                       'inmuebles.',
                       'La precisión se vigila en cada ciclo con las etiquetas posteriores al ajuste '
                       '(`entrenamiento.ciclo`, monitor «entidades»).',
                       'Se guardan solo los ids del par y la etiqueta; nunca contactos ni textos de los avisos.']),
              '\n## Cómo reproducirlo\n\n', code_block(['python -m entrenamiento.entidades']),
              '\nInforme completo: [`reports/datos/entidades.md`](../../reports/datos/entidades.md).\n']
    return ''.join(lines)


def matcher_row(name, r):
    return (f"| {name} | {num(r['precision'], 3)} [{ci(r['ic95']['precision'], 3)}] | "
            f"{num(r['recall'], 3)} [{ci(r['ic95']['recall'], 3)}] |\n")


def index_card(valuations):
    """Tarjeta del índice hedónico por barrio, una sección por operación."""
    lines = ['# Tarjeta del índice por barrio\n\n', HEADER, '\n## Qué es\n\n',
             bullets(['Cuánto espera el modelo, por m², para **la misma unidad estándar** puesta en la ubicación de '
                      'cada aviso vigente del barrio. La mediana cruda mezcla tamaños y antigüedades; el índice compara '
                      'lo mismo en todos los barrios.',
                      'Media geométrica sobre los avisos del barrio. La varianza suma la de las ubicaciones (bootstrap '
                      'por edificio) y la del modelo (desvío entre 50 reajustes con remuestreo por bloques).',
                      'Contracción empírica de Bayes hacia la media de CABA: el peso del barrio es τ²/(τ²+v). Un '
                      'barrio con pocos avisos se acerca al promedio, y su IC lo dice.',
                      'Lo calcula `precio_entorno.valuaciones` en cada captura; la web lo muestra en la comparación de '
                      'barrios.']),
             '\n## Uso previsto y límites\n\n',
             bullets(['Comparar ubicaciones, no tasar: es un precio de publicación esperado.',
                      'Describe a los avisos vigentes: un barrio con pocos avisos, o concentrados en una zona, queda '
                      'descrito por esa zona.',
                      'En alquiler se calcula solo sobre los avisos publicados en pesos y se muestra solo en búsquedas '
                      'en pesos: el segmento en dólares es otro mercado.'])]
    for operation, data in valuations.items():
        index = (data or {}).get('indice')
        if index:
            lines += index_section(operation, data, index)
    return ''.join(lines)


def index_section(operation, data, index):
    barrios = index['barrios']
    ordered = sorted(barrios.items(), key=lambda kv: kv[1]['valor_m2'])
    widths = sorted((b['ic95'][1] - b['ic95'][0]) / b['valor_m2'] for b in barrios.values())
    weights = sorted(b['peso_del_barrio'] for b in barrios.values())
    unit = UNIT[operation]
    return [f'\n## {operation.capitalize()} · modelo `{data["modelo_version"]}`, generado el {day(data["generado_utc"])}\n\n',
            f"Unidad estándar: {index['unidad']['texto']}. {len(barrios)} barrios. Ancho relativo mediano del IC 95 %: "
            f"{pct(widths[len(widths) // 2])}. Peso del barrio frente a la media de CABA: entre "
            f"{num(weights[0], 2)} y {num(weights[-1], 2)} (mediana {num(weights[len(weights) // 2], 2)}).\n\n",
            f'| Barrio | Índice ({unit}) | IC 95 % | Avisos | Sin contraer | Peso del barrio |\n'
            '|---|---|---|---|---|---|\n',
            *[index_row(name, b) for name, b in ordered]]


def index_row(name, b):
    return (f"| {name} | {num(b['valor_m2'], 0)} | {ci(b['ic95'], 0)} | {b['avisos']} | "
            f"{num(b['sin_contraer_m2'], 0)} | {num(b['peso_del_barrio'], 2)} |\n")


def data_card(qualities, manifests):
    """Tarjeta de los datos: fuentes, período, calidad, sesgos y reglas de exclusión."""
    lines = ['# Tarjeta de los datos\n\n', HEADER, '\n## Qué son\n\n',
             bullets(['Avisos vigentes de departamentos en CABA, de un catálogo con acceso autorizado (Zonaprop, '
                      'Century 21, RE/MAX, Migliorisi, Mob, Clarín), en dos bases: venta y alquiler. Son **precios de '
                      'publicación**, no de cierre.',
                      'Una fila por aviso con el precio y la moneda de su **primera vista**: un aviso que sigue publicado '
                      'semanas suele estar caro (sesgo de supervivencia).',
                      'Contexto (no son variables de precio): puntos de interés de OpenStreetMap y BA Data. Los delitos '
                      'registrados del Mapa del Delito se muestran aparte, con su período y unidad geográfica.',
                      'Privacidad: nunca se guardan contactos de anunciantes ni el texto de las descripciones; de la '
                      'descripción quedan solo indicadores (balcón, amenities, ajuste del contrato, etc.).'])]
    for operation in ('venta', 'alquiler'):
        quality, manifest = qualities.get(operation), manifests.get(operation)
        if quality:
            lines += data_section(operation, quality, manifest)
    lines += ['\n## Sesgos conocidos\n\n',
              bullets(['**Stock contra nuevos.** Los barridos completos traen avisos publicados mucho antes de entrar a '
                       'la base. Su «primera vista» no es su fecha de publicación: por eso la prueba hacia adelante usa '
                       'solo avisos `incremental`.',
                       '**Composición por fuente.** Cada fuente cubre barrios y segmentos distintos, y algunas no '
                       'informan antigüedad, superficie total o pin. El error se informa por fuente en cada tarjeta.',
                       '**Pines.** La precisión sale de los decimales publicados. Los pines redondeados o genéricos (el '
                       'mismo punto en muchos avisos) se marcan; la calidad del pin es una variable del modelo.',
                       '**Período corto.** Pocas semanas de avisos nuevos: en alquiler, la inflación mensual ya se nota '
                       'en el sesgo hacia adelante.']),
              '\n## Reglas de exclusión\n\n',
              bullets(['**Reglas duras** (contrato de datos, `entrenamiento/contrato_datos.py`): id repetido, moneda '
                       'inválida, precio, superficie o ambientes fuera de rango, captura ilegible o futura, coordenadas '
                       'fuera de CABA. Si alguna falla, el dataset no se arma y el ciclo queda en error.',
                       '**Errores de carga** (`entrada.LOAD_ERROR_RULES`, iguales en entrenamiento y servicio): cubierta '
                       'menor a la mitad de la total, menos de 12 m² por ambiente, precio bajo el mínimo de la operación '
                       '(USD 25.000 en venta; ARS 100.000 por mes en alquiler) y cubierta mayor a 2,5 veces la mediana de '
                       'su barrio y ambientes. Esos avisos se miden pero no se ajustan, y no reciben lectura.',
                       'Ventana móvil de 180 días.'])]
    return ''.join(lines)


def data_section(operation, quality, manifest):
    soft = quality.get('blandas') or {}
    hard_failures = {k: v for k, v in (quality.get('duras') or {}).items() if v}
    lines = [f"\n## {operation.capitalize()} ({count(quality['avisos'])} avisos)\n\n"]
    if manifest:
        lines.append(manifest_lines(manifest).replace('\nMás detalle en la [tarjeta de datos](datos.md).\n', ''))
        loads = manifest.get('errores_de_carga') or {}
        if loads:
            lines.append(f"- Errores de carga fuera del ajuste: {count(loads.get('fuera_del_entrenamiento', 0))} ("
                         + '; '.join(load_rule_items(loads)) + '). Un aviso puede cumplir más de una regla.\n')
    lines.append(f"- Reglas duras que fallan: {', '.join(f'{k} {v}' for k, v in hard_failures.items()) or 'ninguna'}. "
                 'Reglas blandas: ' + ', '.join(f'{k} {v}' for k, v in soft.items()) + '.\n')
    missing = quality.get('faltantes_pct_por_fuente') or {}
    if missing:
        fields = sorted(set().union(*map(set, missing.values())))
        lines += ['\n**Faltantes por fuente (%)**\n\n', '| Fuente | ' + ' | '.join(f'`{f}`' for f in fields) + ' |\n',
                  '|---|' + '---|' * len(fields) + '\n']
        lines += [missing_row(source, values, fields) for source, values in missing.items()]
    pins = quality.get('precision_pin_por_fuente') or {}
    if pins:
        bands = list(next(iter(pins.values())))
        lines += ['\n**Precisión del pin por fuente (avisos)**\n\n', '| Fuente | ' + ' | '.join(bands) + ' |\n',
                  '|---|' + '---|' * len(bands) + '\n']
        lines += [missing_row(source, values, bands) for source, values in pins.items()]
    return lines


def load_rule_items(loads):
    """«descripción: n» de cada regla de carga, con la descripción que guardó el manifiesto. Así también se leen los
    manifiestos anteriores al cambio de nombre de una regla (precio_menor_25k → precio_bajo_minimo)."""
    labels, review = loads.get('reglas') or {}, loads.get('solo_revisar') or {}
    review_label = next(iter(review.values()), 'solo revisar')
    return [f"{labels.get(rule) or (review_label if rule.startswith('revisar_') else rule)}: {count(n)}"
            for rule, n in (loads.get('por_regla') or {}).items()]


def missing_row(source, values, fields):
    return f'| {source} | ' + ' | '.join(num(values.get(f), 1) if isinstance(values.get(f), float) else
                                         count(values.get(f, '—')) for f in fields) + ' |\n'


def read_all(paths):
    """{nombre: JSON o None} de los informes de una operación."""
    return {name: read(path) for name, path in paths.items()}


def build(sources=None, entities=ENTITIES):
    """{archivo: texto} de las tarjetas que se pueden armar con los informes de esta PC, y los avisos de las que no."""
    sources = sources or SOURCES
    cards, skipped = {}, []
    loaded = {op: read_all(paths) for op, paths in sources.items()}
    for operation, data in loaded.items():
        if data['evaluacion'] and data['modelo']:
            cards[f'modelo-{operation}.md'] = model_card(operation, data['evaluacion'], data['modelo'], data['manifiesto'])
        else:
            skipped.append(f'modelo-{operation}.md: faltan la evaluación o el modelo en esta PC')
    matcher = read(entities)
    if matcher:
        cards['emparejador.md'] = matcher_card(matcher)
    else:
        skipped.append('emparejador.md: falta reports/datos/entidades.json')
    valuations = {op: data['valuaciones'] for op, data in loaded.items() if data['valuaciones']}
    if valuations:
        cards['indice-barrios.md'] = index_card(valuations)
    else:
        skipped.append('indice-barrios.md: faltan las valuaciones (python -m precio_entorno.valuaciones)')
    qualities = {op: data['calidad'] for op, data in loaded.items() if data['calidad']}
    if qualities:
        cards['datos.md'] = data_card(qualities, {op: data['manifiesto'] for op, data in loaded.items()})
    else:
        skipped.append('datos.md: faltan los informes de calidad (python -m entrenamiento.contrato_datos)')
    return cards, skipped


def write(cards, out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    for name, text in cards.items():
        (out / name).write_text(text, encoding='utf-8')
    return sorted(cards)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--salida', type=Path, default=OUT)
    args = parser.parse_args(argv)
    cards, skipped = build()
    written = write(cards, args.salida)
    print(f"{len(written)} tarjetas en {args.salida}: {', '.join(written)}")
    for reason in skipped:
        print(f'Salteada · {reason}')


if __name__ == '__main__':
    main()
