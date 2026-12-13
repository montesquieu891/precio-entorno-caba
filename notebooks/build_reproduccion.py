"""Genera notebooks/reproduccion.ipynb: reproduce los modelos de punta a punta desde las bases y compara las cifras.

    python notebooks/build_reproduccion.py
    python -m jupyter nbconvert --to notebook --execute --inplace notebooks/reproduccion.ipynb \
        --ExecutePreprocessor.timeout=7200

El notebook se edita acá y se regenera; así el diff de Git es legible.
"""

from pathlib import Path

import nbformat as nbf

cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip('\n')))


def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip('\n')))


md(r"""
# Lüga · reproducción de los modelos desde las bases

Este notebook rehace todo el camino de los modelos de venta y de alquiler, **sin tocar lo publicado**, y compara
cada resultado con el informe o el artefacto en uso:

1. contrato de datos de las dos bases;
2. datasets (una fila por aviso, precio de la primera vista);
3. evaluación con el protocolo único (CV anidada agrupada 5×3 y prueba hacia adelante);
4. reentrenamiento y comparación de las predicciones con el modelo publicado;
5. índice por barrio;
6. tarjetas de los modelos y de los datos.

Todo lo que genera queda en `data/processed/reproduccion/`. Los informes de `reports/` y los modelos publicados no
se modifican.

**Qué hace falta.** Corre en la PC del proyecto: las bases (`data/local/real*.sqlite3`), los puntos de interés, la
serie del BCRA y los modelos publicados no van a Git, porque tienen coordenadas, ids de avisos o datos del catálogo
autorizado. No corre en Colab.

**Qué muestra.** Solo cifras agregadas: ningún id, coordenada ni contacto de un aviso.

**Tiempo.** Unos 40 minutos en una PC de escritorio, la mayor parte en las evaluaciones y en los 50 reajustes del
índice por barrio. Con `REAJUSTAR = False` se saltean el reentrenamiento y el índice (≈ 15 minutos).
""")

code(r"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path.cwd().resolve()
if not (ROOT / 'entrenamiento').exists():
    ROOT = ROOT.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings('ignore')
pd.set_option('display.width', 140)

REAJUSTAR = True
OUT = ROOT / 'data/processed/reproduccion'
OUT.mkdir(parents=True, exist_ok=True)
OPERACIONES = ('venta', 'alquiler')
INICIO = time.time()
print('Raíz del proyecto:', ROOT.name, '· salida:', OUT.relative_to(ROOT))
""")

md(r"""
## 1. Contrato de datos

Reglas duras (si una falla, el dataset no se arma) y reglas blandas (se informan) de cada base, con el mismo código que
usan el entrenamiento y el ciclo (`entrenamiento.contrato_datos`).
""")

code(r"""
from entrenamiento import contrato_datos
from entrenamiento.dataset import OPERACIONES as CONFIG, read_store

shapes = contrato_datos.shapes_by_barrio(contrato_datos.DEFAULT_BARRIOS)
contratos = {}
for operacion in OPERACIONES:
    _, informe = contrato_datos.check(read_store(CONFIG[operacion]['base'], operacion), operacion, shapes)
    contratos[operacion] = informe
pd.DataFrame({op: {**{f'dura · {k}': v for k, v in i['duras'].items()},
                   **{f'blanda · {k}': v for k, v in i['blandas'].items()}} for op, i in contratos.items()})
""")

md(r"""
## 2. Datasets

`dataset.assemble` es el mismo armado que usan `python -m entrenamiento.dataset` y el ciclo: contrato de datos,
emparejador de duplicados (venta) y la serie oficial del BCRA (alquiler). La comparación con el dataset en uso es
**contenido contra contenido** en las columnas que tienen los dos. Un dataset en uso armado antes de D3 no tiene las
columnas que se agregaron después (`moneda_primera`, `primera_vista`) y llama `precio_menor_25k` a la regla que hoy se
llama `precio_bajo_minimo`: se alinea ese nombre y se listan las columnas nuevas.
""")

code(r"""
from entrenamiento.comparar_modelos import load_dataset
from entrenamiento.dataset import assemble

datasets, resumenes, comparacion = {}, {}, {}
for operacion in OPERACIONES:
    frame, resumen = assemble(operacion)
    path = OUT / f'dataset-{operacion}.csv'
    frame.to_csv(path, index=False)
    datasets[operacion], resumenes[operacion] = load_dataset(path), resumen
    en_uso = pd.read_csv(CONFIG[operacion]['salida'] / 'dataset_modelo.csv').rename(
        columns={'precio_menor_25k': 'precio_bajo_minimo'})
    nuevo = pd.read_csv(path)
    comunes = sorted(set(en_uso.columns) & set(nuevo.columns))
    comparacion[operacion] = {'avisos': len(nuevo), 'grupos': int(nuevo['grupo'].nunique()),
                              'columnas nuevas': ', '.join(sorted(set(nuevo.columns) - set(en_uso.columns))) or '—',
                              'columnas que faltan': ', '.join(sorted(set(en_uso.columns) - set(nuevo.columns))) or '—',
                              'contenido idéntico al dataset en uso': en_uso[comunes].equals(nuevo[comunes])}
pd.DataFrame(comparacion)
""")

md(r"""
## 3. Evaluación con el protocolo único

La misma función que `python -m entrenamiento.evaluar` (semilla fija, 1.000 remuestreos por bootstrap de grupos). Se
omite la sensibilidad espacial, que no entra en la comparación. Se compara el MAE del procedimiento publicado en la CV
anidada y en la prueba hacia adelante con el informe en uso.
""")

code(r"""
from entrenamiento.evaluar import evaluate, prepare

INFORMES = {'venta': ROOT / 'reports/modelo/evaluacion.json', 'alquiler': ROOT / 'reports/modelo-alquiler/evaluacion.json'}
evaluaciones, oofs, filas = {}, {}, []
for operacion in OPERACIONES:
    t = time.time()
    df = prepare(datasets[operacion])
    informe, oof = evaluate(df, f'dataset-{operacion}.csv', spatial=False, progress=lambda _: None)
    evaluaciones[operacion], oofs[operacion] = informe, oof
    publicado = json.loads(INFORMES[operacion].read_text(encoding='utf-8'))
    for nombre, nuevo_, viejo in (
            ('CV anidada', informe['cv_anidada']['modelos']['Procedimiento publicado']['todos'],
             publicado['cv_anidada']['modelos']['Procedimiento publicado']['todos']),
            ('Hacia adelante', informe['hacia_adelante']['procedimiento'], publicado['hacia_adelante']['procedimiento'])):
        filas.append({'operación': operacion, 'prueba': nombre, 'MAE reproducido': nuevo_['mae'],
                      'IC 95 %': nuevo_['mae_ic95'], 'MAE del informe': viejo['mae'],
                      'igual': nuevo_['mae'] == viejo['mae'] and nuevo_['mae_ic95'] == viejo['mae_ic95']})
    print(f'{operacion}: evaluación en {time.time() - t:.0f} s')
pd.DataFrame(filas)
""")

md(r"""
## 4. Reentrenamiento y comparación con el modelo publicado

`entrenar.train` reajusta el procedimiento con todos los avisos aptos y arma el artefacto completo: rango P10–P90,
calibración conformal y desvío del índice por barrio. El HGB tiene semilla fija, así que el modelo reajustado debería
predecir **lo mismo** que el publicado sobre los mismos avisos. Se mide la mayor diferencia relativa.
""")

code(r"""
from actores.analytics.src.inferencia import load, predict
from entrenamiento.dataset import DEFAULT_POI, poi_references
from entrenamiento.entrenar import train
from entrenamiento.modelo import load_osm

PUBLICADOS = {'venta': None, 'alquiler': ROOT / 'data/processed/inferencia-alquiler'}
modelos, filas = {}, []
if REAJUSTAR:
    referencias = poi_references(load_osm(*DEFAULT_POI))
    for operacion in OPERACIONES:
        t = time.time()
        df = prepare(datasets[operacion])
        bundle, informe = train(df, oofs[operacion], evaluaciones[operacion], referencias)
        modelos[operacion] = bundle
        publicado = load(PUBLICADOS[operacion])
        nuevo_ = predict(bundle, df)['referencia_publicacion_usd_m2'].to_numpy()
        viejo = predict(publicado, df)['referencia_publicacion_usd_m2'].to_numpy()
        filas.append({'operación': operacion, 'familia reajustada': informe['familia'],
                      'familia publicada': publicado['report']['familia'],
                      'avisos de ajuste': informe['avisos_ajuste'],
                      'mayor diferencia relativa de predicción': float(np.max(np.abs(nuevo_ / viejo - 1))),
                      'tiempo (s)': round(time.time() - t)})
pd.DataFrame(filas) if filas else 'REAJUSTAR = False: se saltea.'
""")

md(r"""
## 5. Índice por barrio

`valuaciones.build` con el modelo reajustado, sobre los avisos vigentes de cada base, contra el índice que lee la web
(`data/processed/valuaciones/`). El índice usa un bootstrap con semilla fija, así que debería coincidir barrio por barrio.
""")

code(r"""
from precio_entorno import valuaciones
from precio_entorno.bases import REAL_BASE, operation_path
from precio_entorno.store import Store

filas = []
if REAJUSTAR:
    for operacion in OPERACIONES:
        cambio = valuaciones.latest_exchange() if operacion == 'alquiler' else None
        nuevo_ = valuaciones.build(Store(operation_path(REAL_BASE, operacion)), modelos[operacion], cambio)['indice']
        en_uso = valuaciones.read(valuaciones.OUT_DIR / f'{operacion}.json')['indice']
        a = pd.Series({b: v['valor_m2'] for b, v in nuevo_['barrios'].items()})
        b = pd.Series({b: v['valor_m2'] for b, v in en_uso['barrios'].items()})
        filas.append({'operación': operacion, 'barrios': len(a), 'barrios iguales': int((a == b.reindex(a.index)).sum()),
                      'mayor diferencia relativa': float((a / b.reindex(a.index) - 1).abs().max())})
pd.DataFrame(filas) if filas else 'REAJUSTAR = False: se saltea.'
""")

md(r"""
## 6. Tarjetas de los modelos y de los datos

Las tarjetas de `docs/tarjetas/` salen de los informes con `entrenamiento.tarjetas`. Acá se arman en memoria y se
comparan con las versionadas: si un informe cambió y nadie regeneró las tarjetas, aparece la diferencia.
""")

code(r"""
from entrenamiento import tarjetas

armadas, salteadas = tarjetas.build()
estado = {nombre: (tarjetas.OUT / nombre).exists() and (tarjetas.OUT / nombre).read_text(encoding='utf-8') == texto
          for nombre, texto in armadas.items()}
print('Salteadas:', salteadas or 'ninguna')
pd.Series(estado, name='igual a la versionada')
""")

md(r"""
## Resumen
""")

code(r"""
print(f'Tiempo total: {(time.time() - INICIO) / 60:.0f} minutos.')
print('Datasets idénticos:', {op: c['contenido idéntico al dataset en uso'] for op, c in comparacion.items()})
""")

nb = nbf.v4.new_notebook()
nb['cells'] = cells
nb['metadata'] = {'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
                  'language_info': {'name': 'python'}}
out = Path(__file__).with_name('reproduccion.ipynb')
nbf.write(nb, out)
print(f'Notebook escrito en {out}')
