"""Mapa del entorno del barrio elegido: capas, registros del Mapa del Delito, ficha y fuentes."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import pandas as pd
import streamlit as st

from .. import concentracion, entorno, mapa
from ..alertas import money
from ..importing import usable_pin
from .sesion import ROOT

RAW = ROOT / 'data/raw'
KINDS = {'todos': 'Robos y hurtos', 'robo': 'Robo · fuerza o violencia', 'hurto': 'Hurto · sin violencia'}
BANDS = {'todas': 'Todos', 'diurno': 'Día · 06–19:59', 'nocturno': 'Noche · 20–05:59', 'sin_dato': 'Sin horario'}
SUMMARY_COLUMNS = {'anio': 'Año', 'radio_m': 'Radio (m)', 'tipo': 'Tipo', 'diurno': 'Día', 'nocturno': 'Noche',
                   'sin_dato': 'Sin horario', 'total': 'Total'}


@dataclass
class Registros:
    """Lo que la capa «Delitos registrados» le pasa al mapa y al detalle."""
    crime: list | None = None
    crime_label: str = ''
    analysis: dict | None = None
    focus: dict | None = None
    radius: int = 500
    persistent: bool = False
    kind: str = 'todos'
    band: str = 'todas'


@st.cache_data(show_spinner=False)
def file_digest(path, stamp):
    return sha256(Path(path).read_bytes()).hexdigest()


@st.cache_resource(show_spinner='Preparando los años del Mapa del Delito…')
def crime_index(signature):
    return concentracion.CrimeIndex([item[0] for item in signature])


def crime_files(store):
    """CSV anuales oficiales; si no están, el archivo importado, solo si conserva su huella."""
    paths = concentracion.source_paths(RAW)
    if paths:
        return paths
    crime_file, _ = store.crime_periods()
    path = RAW / crime_file['filename'] if crime_file else None
    if path and path.exists() and file_digest(str(path), path.stat().st_mtime) == crime_file['digest']:
        return (path,)
    return paths


def analyze_crimes(found, paths, listings, layers, neighborhood):
    """Controles de la capa y análisis por celdas. Completa `found` a medida que avanza."""
    index = crime_index(tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths))
    c1, c2, c3 = st.columns(3)
    chosen = c1.selectbox('Vista de registros', ['Persistencia'] + index.years, key='crime-year')
    found.kind = c2.selectbox('Tipo', list(KINDS), key='crime-kind', format_func=KINDS.get)
    found.band = c3.selectbox('Horario', list(BANDS), key='crime-band', format_func=BANDS.get)
    candidates = {i['id']: i for i in listings if i['neighborhood'] == neighborhood and usable_pin(i)}
    selected = st.selectbox('Entorno de un inmueble', [''] + list(candidates),
                            format_func=lambda i: f"{i} · {money(candidates[i]['price'], candidates[i]['currency'])}"
                            if i else 'Vista general · celdas de 200 m')
    found.radius = st.select_slider('Radio acumulativo (m)', options=list(concentracion.RADIOS), value=500)
    found.persistent = chosen == 'Persistencia'
    found.analysis = index.analyze(entorno.bbox_of(layers['barrios'], neighborhood), candidates.get(selected),
                                   found.radius, found.kind, found.band, None if found.persistent else chosen)
    found.focus = found.analysis['inmueble']
    cells = found.analysis['celdas']
    found.crime = [dict(cell, hechos=len(cell['anios_altos'])) for cell in cells if cell['persistente']] \
        if found.persistent else [cell for cell in cells if cell['hechos'] > 0]
    period = ', '.join(map(str, index.years)) if found.persistent else chosen
    found.crime_label = f'{period} · {found.kind} · {found.band} · celda de 200 m'
    if not found.crime:
        st.info('Sin celdas persistentes con estos filtros; no implica ausencia de delitos.' if found.persistent
                else 'Sin registros geolocalizados con estos filtros; no implica ausencia de delitos.')


def crime_layer(sesion, eleccion):
    """La capa «Delitos registrados»: en la demo solo avisa; con datos reales analiza los CSV oficiales."""
    found = Registros()
    if sesion.demo:
        st.info('En la demo los delitos son ficticios y no se ubican en el mapa.')
        return found
    paths = crime_files(sesion.store)
    if not paths:
        st.info('Faltan CSV anuales oficiales en data/raw/ o el archivo que se importó, con su misma huella.')
        return found
    try:
        analyze_crimes(found, paths, eleccion.listings, eleccion.layers, eleccion.neighborhood)
    except (OSError, ValueError) as error:
        st.error(f'No se pudo analizar el Mapa del Delito: {error}')
    return found


def layer_controls(active, prefs, level):
    """Nivel educativo (si las escuelas no venían de las preferencias) y franja del ruido."""
    controls = st.columns(3)
    school, noise_period = level, 'diurno'
    if 'Escuelas' in active and 'Escuelas' not in prefs:
        school = controls[0].selectbox('Nivel educativo', mapa.LEVEL_NAMES, index=1, format_func=str.capitalize)
    if 'Ruido' in active:
        noise_period = controls[1].segmented_control(
            'Ruido', ('diurno', 'nocturno'), default='diurno', key='noise-period',
            format_func=lambda p: 'De día' if p == 'diurno' else 'De noche') or 'diurno'
    return school, noise_period


def radii_summary(found):
    """Gráfico y tabla de los tres radios alrededor del inmueble elegido."""
    analysis, radius, kind, band = found.analysis, found.radius, found.kind, found.band
    summary = pd.DataFrame(analysis['resumen_radios'])
    selected_summary = summary[summary['radio_m'] == radius]
    if kind != 'todos':
        selected_summary = selected_summary[selected_summary['tipo'] == kind]
    chart = selected_summary.pivot(index='anio', columns='tipo', values='total' if band == 'todas' else band)
    chart.index = chart.index.astype(str)
    st.bar_chart(chart, stack=False, x_label='Año del hecho', y_label=f'Hechos registrados a {radius} m')
    st.caption(f'Gráfico: {kind}, horario {band}. Los años con meses faltantes son parciales, sin anualizar.')
    st.dataframe(summary.rename(columns=SUMMARY_COLUMNS), hide_index=True)
    st.caption('Conteos acumulativos sin filtros de tipo ni horario. No sumar radios. '
               f"Precisión informada del pin del aviso: {found.focus['precision_m']} m.")


def crime_details(found):
    """Registros y contexto: limitaciones, revisión de 2025, radios, persistencia y cobertura."""
    analysis = found.analysis
    st.markdown('**Registros y contexto**')
    st.write(concentracion.LIMITACIONES[0])
    if analysis['revision_2025']:
        st.warning(analysis['revision_2025'])
        st.markdown(f'[Ficha oficial de 2025]({concentracion.REVISION_URL})')
    st.caption(analysis['unidad'])
    if analysis['resumen_radios']:
        radii_summary(found)
    else:
        st.caption('Elegí un inmueble con pin preciso para comparar los tres radios. No se usa el centro del barrio.')
    with st.expander('Persistencia, cobertura y limitaciones'):
        st.write(analysis['persistencia']['definicion'])
        if not analysis['persistencia']['disponible']:
            st.info('Faltan dos años con registros observados en los 12 meses para evaluar persistencia.')
        st.dataframe(analysis['cobertura'], hide_index=True)
        for note in analysis['limitaciones'][1:]:
            st.write(note)
        st.json(analysis['calidad'])
        st.dataframe(analysis['fuentes'], hide_index=True)


def neighborhood_sheet(layers, neighborhood, school):
    """Ficha del barrio y fuentes de las capas."""
    summary = layers['resumen'][neighborhood]
    with st.expander(f'Ficha de {neighborhood}'):
        facts = {'Comuna': summary['comuna'], 'Superficie del barrio (ha)': summary['area_ha']}
        facts.update(entorno.comparison_columns(summary, mapa.PREFERENCES, school))
        st.dataframe([{'Dato': k, 'Valor': '—' if v is None else str(v)} for k, v in facts.items()], hide_index=True)
        st.caption('Los porcentajes de ruido usan las celdas de 100 m relevadas por el Mapa de Ruido. '
                   'Los cortes de 70 dBA de día y 65 dBA de noche son descriptivos, no límites normativos.')
    with st.expander('Fuentes de las capas'):
        st.dataframe([{'Capa': f['titulo'], 'Período': f['periodo'], 'Archivo': f['archivo'], 'Enlace': f['url'],
                       'Licencia': f['licencia']} for f in layers['fuentes']['fuentes']],
                     hide_index=True, column_config={'Enlace': st.column_config.LinkColumn()})
        st.caption(f"Capas generadas el {layers['fuentes']['generado']}. "
                   'Unidad geográfica: barrio oficial de CABA.')


def mostrar(sesion, eleccion):
    """Mapa del barrio elegido con las capas activas y, debajo, el detalle de registros y la ficha."""
    layers, neighborhood = eleccion.layers, eleccion.neighborhood
    if layers is None:
        st.info('Las capas del mapa todavía no se generaron. Ejecutá `python -m precio_entorno.entorno`.')
        return
    if neighborhood not in layers['resumen']:
        return
    st.markdown(f'**Entorno de {neighborhood}**')
    active = st.pills('Capas del mapa', mapa.LAYERS, selection_mode='multi', default=list(eleccion.prefs),
                      key=f"layers-{'|'.join(eleccion.prefs)}") or []
    school, noise_period = layer_controls(active, eleccion.prefs, eleccion.level)
    found = crime_layer(sesion, eleccion) if 'Delitos registrados' in active else Registros()
    deck, legend = mapa.build(layers, neighborhood, active, school, noise_period, found.crime, found.crime_label,
                              focus=found.focus, radius=found.radius, persistence=found.persistent)
    st.pydeck_chart(deck, height=520)
    if legend:
        st.markdown(mapa.legend_html(legend), unsafe_allow_html=True)
    notes = [layer for layer in active if layer != 'Delitos registrados' or found.crime]
    for layer in notes:
        st.caption(mapa.NOTES[layer])
    if found.analysis:
        crime_details(found)
    neighborhood_sheet(layers, neighborhood, school)
