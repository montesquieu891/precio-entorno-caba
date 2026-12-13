"""Etiquetado de pares de avisos: ¿son el mismo inmueble?

    python -m entrenamiento.entidades muestra      # una sola vez: sortea los pares
    python -m entrenamiento.entidades dividir      # una sola vez: los pares obvios quedan etiquetados por regla
    python -m streamlit run etiquetar.py           # etiquetar; se puede cortar y retomar cuando quieras
    python -m entrenamiento.entidades ajustar      # con las etiquetas, ajusta el emparejador

Muestra dos avisos lado a lado y guarda solo los dos ids y la respuesta en `data/local/etiquetas/pares.csv`
(fuera de Git). Criterio: «mismo» si es la misma unidad (no solo el mismo edificio); «no sé» si los datos no
alcanzan para decidir. Los enlaces abren la ficha original del aviso.

Solo aparecen los pares dudosos, con una pista de los datos, y 20 pares de regla sorteados para auditarla. Estos
últimos se muestran sin pista, para que la respuesta no dependa de lo que dijo la regla.
"""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from entrenamiento.dataset import DEFAULT_DB, DEFAULT_OUT
from entrenamiento.entidades import LABELS, RULE_LABELS, SAMPLE, hint, human_queue, sample_features

FIELDS = {'agency': 'Fuente', 'neighborhood': 'Barrio', 'price': 'Precio (USD)', 'covered_area': 'Cubierta (m²)',
          'total_area_m2': 'Total (m²)', 'rooms': 'Ambientes', 'age_years': 'Antigüedad', 'garages': 'Cocheras',
          'expenses': 'Expensas', 'pin_precision_m': 'Precisión del pin (m)', 'captured_at': 'Primera vista'}
ANSWERS = {'Mismo inmueble': 'mismo', 'Distintos': 'distinto', 'No sé': 'no_se', 'No sé · la ficha ya no está': 'no_se_caido'}


@st.cache_data
def dataset():
    return pd.read_csv(DEFAULT_OUT / 'dataset_modelo.csv')


@st.cache_data
def hints(queue):
    """Pista de cada par dudoso, por (id_a, id_b)."""
    _, features = sample_features(dataset(), queue)
    return dict(zip(zip(queue['id_a'], queue['id_b']), hint(features)))


@st.cache_data
def listings():
    df = dataset().set_index('id')
    with closing(sqlite3.connect(f'file:{DEFAULT_DB.as_posix()}?mode=ro', uri=True)) as db:
        urls = pd.read_sql_query('SELECT listing_id AS id, url FROM listing_details', db).set_index('id')['url']
    return df.join(urls)


def labeled():
    if not LABELS.exists():
        return pd.DataFrame(columns=['id_a', 'id_b', 'etiqueta', 'fecha_utc'])
    return pd.read_csv(LABELS)


def save(id_a, id_b, answer):
    row = pd.DataFrame([{'id_a': id_a, 'id_b': id_b, 'etiqueta': answer,
                         'fecha_utc': datetime.now(timezone.utc).isoformat(timespec='seconds')}])
    LABELS.parent.mkdir(parents=True, exist_ok=True)
    row.to_csv(LABELS, mode='a', header=not LABELS.exists(), index=False)


def card(column, listing_id, data):
    column.subheader(listing_id)
    shown = data.reindex(list(FIELDS)).rename(FIELDS)
    column.table(shown.astype(str).replace('nan', '—').to_frame('dato'))
    if isinstance(data.get('url'), str):
        column.link_button('Abrir la ficha original', data['url'])


def main():
    st.set_page_config(page_title='Etiquetar pares', layout='wide')
    st.title('¿Son el mismo inmueble?')
    if not SAMPLE.exists():
        st.error('No hay muestra. Corré primero `python -m entrenamiento.entidades muestra`.')
        return
    sample = pd.read_csv(SAMPLE)
    rules = pd.read_csv(RULE_LABELS) if RULE_LABELS.exists() else sample.head(0).assign(auditar=False)
    audited = set(zip(rules.loc[rules['auditar'], 'id_a'], rules.loc[rules['auditar'], 'id_b']))
    sample = human_queue(sample, rules)
    done = labeled()
    keys = set(zip(done['id_a'], done['id_b']))
    pending = sample[[(a, b) not in keys for a, b in zip(sample['id_a'], sample['id_b'])]]
    st.progress(1 - len(pending) / len(sample), text=f'{len(sample) - len(pending)} de {len(sample)} etiquetados')
    if pending.empty:
        st.success('Listo. Ahora corré `python -m entrenamiento.entidades ajustar`.')
        return
    pair = pending.iloc[0]
    data = listings()
    if (pair['id_a'], pair['id_b']) not in audited:
        st.info('Pista de los datos (no decide): ' + hints(sample)[(pair['id_a'], pair['id_b'])])
    left, right = st.columns(2)
    card(left, pair['id_a'], data.loc[pair['id_a']])
    card(right, pair['id_b'], data.loc[pair['id_b']])
    points = data.loc[[pair['id_a'], pair['id_b']], ['latitude', 'longitude']].dropna()
    if len(points):
        st.map(points.rename(columns={'latitude': 'lat', 'longitude': 'lon'}), zoom=14)
        st.caption('Un pin con precisión peor que 150 m puede estar lejos del inmueble real.')
    buttons = st.columns(len(ANSWERS))
    for column, (text, answer) in zip(buttons, ANSWERS.items()):
        column.button(text, use_container_width=True, on_click=save, args=(pair['id_a'], pair['id_b'], answer))
    st.caption('«Mismo» es la misma unidad, no solo el mismo edificio. Si una ficha ya no está publicada, decidí con '
               'los datos de arriba solo si alcanzan; si no, «No sé · la ficha ya no está». Se guardan solo los ids '
               'y tu respuesta.')


main()
