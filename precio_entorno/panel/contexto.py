"""Contexto de delitos del barrio: ficticio en la demo, Mapa del Delito de CABA con datos reales."""

import streamlit as st

from .sesion import FIXTURES


def demo_context(neighborhood):
    context = [dict(Tipo=r['kind'], Franja=r['time_band'], Hechos=r['count'], Período=r['period'])
               for r in FIXTURES['context'] if r['neighborhood'] == neighborhood]
    if context:
        with st.expander('Contexto del barrio · Datos ficticios'):
            st.dataframe(context, hide_index=True)


def registered_crimes(store, neighborhood):
    """Hechos registrados del barrio en el mes elegido, con el archivo y su huella."""
    with st.expander('Delitos registrados por barrio · Mapa del Delito de CABA'):
        crime_file, periods = store.crime_periods()
        if not crime_file:
            st.info('Sin cobertura. Todavía no se cargó un archivo del Mapa del Delito.')
            return
        st.caption(f"Archivo {crime_file['filename']} · SHA-256 {crime_file['digest']}")
        period = st.selectbox('Mes del hecho', periods)
        context = store.crime_summary(neighborhood, period)
        if not context:
            st.info(f'{neighborhood} · {period} · Sin cobertura observada en el archivo.')
            return
        st.caption(f'{neighborhood} · {period} · Hechos registrados en las filas válidas del archivo.')
        st.dataframe([{'Tipo': r['kind'], 'Franja': 'Sin dato' if r['hour'] is None else f"{r['hour']:02d}:00",
                       'Hechos': r['count']} for r in context], hide_index=True)


def mostrar(sesion, eleccion):
    if sesion.demo:
        demo_context(eleccion.neighborhood)
    else:
        registered_crimes(sesion.store, eleccion.neighborhood)
