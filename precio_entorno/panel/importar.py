"""Probar la actualización con la demo o importar archivos locales autorizados."""

from datetime import datetime, timezone

import streamlit as st

from ..bases import demo_rentals
from ..importing import import_crimes, import_listings
from ..inmobiliarias import CATALOGS
from .sesion import FIXTURES


def show_report(label, report):
    st.info(f'{label} · Filas leídas {report.read} · Incorporadas {report.added} · '
            f'Duplicadas {report.duplicates} · Descartadas {report.discarded}')
    fields = sorted(report.missing.keys() | report.invalid.keys())
    if fields:
        st.dataframe([{'Campo': name, 'Faltantes': report.missing[name], 'Inválidos': report.invalid[name]}
                      for name in fields], hide_index=True)


def demo_batch(operation, now=None):
    """El lote nuevo ficticio, con la hora de importación como captura: así la web lo cuenta como entrado después
    de las alertas que ya estaban guardadas en el navegador."""
    captured = (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
    batch = FIXTURES['new'] if operation == 'venta' else demo_rentals(FIXTURES['alquiler']['new'])
    return [{**item, 'captured_at': captured} for item in batch]


def demo_update(sesion):
    """Importa el lote nuevo ficticio. Las alertas se ven en la web: las búsquedas viven en el navegador."""
    operation, store = sesion.operation, sesion.store
    st.subheader('Probá la actualización')
    example = 'Caballito con los filtros iniciales' + (' en ARS' if operation == 'alquiler' else '')
    st.write(f'Primero, en la web con «De ejemplo», creá una alerta: por ejemplo, {example}. Después importá el '
             'lote nuevo y abrí «Mis alertas» en la web: los avisos que entraron y encajan aparecen ahí.')
    if st.button('Importar lote nuevo de la demo'):
        source = None if operation == 'venta' else 'demo-alquiler'
        added, _ = store.ingest(demo_batch(operation), source=source)
        st.session_state[f'demo_report-{operation}'] = f'Avisos nuevos: {added}. Miralos en «Mis alertas» de la web.'
        st.rerun()
    if f'demo_report-{operation}' in st.session_state:
        st.info(st.session_state[f'demo_report-{operation}'])


def listings_form(sesion):
    """Formulario de avisos vigentes de un catálogo autorizado."""
    operation = sesion.operation
    listings = sesion.store.listings()
    with st.form(f'listings-import-{operation}'):
        catalog = st.text_input('Nombre del catálogo autorizado',
                                value=listings[0]['source'] if listings else CATALOGS[operation])
        kind = 'en venta' if operation == 'venta' else 'en alquiler'
        listings_file = st.file_uploader(f'Avisos vigentes de departamentos {kind}', type=['csv', 'json'])
        authorized = st.checkbox('Confirmo que el archivo proviene del catálogo autorizado indicado.')
        if st.form_submit_button('Importar avisos'):
            if not listings_file or not authorized:
                st.error('Elegí el archivo y confirmá el acceso autorizado al catálogo.')
            else:
                try:
                    st.session_state[f'listings_report-{operation}'] = import_listings(
                        sesion.store, listings_file.getvalue(), listings_file.name, catalog, operation)
                except ValueError as error:
                    st.error(str(error))
                else:
                    st.rerun()
    if f'listings_report-{operation}' in st.session_state:
        show_report('Avisos', st.session_state[f'listings_report-{operation}'])


def crimes_form(sesion):
    """Formulario del CSV oficial del Mapa del Delito."""
    operation = sesion.operation
    with st.form(f'crime-import-{operation}'):
        crime_csv = st.file_uploader('CSV oficial del Mapa del Delito de CABA', type=['csv'])
        st.caption('La carga reemplaza el archivo de contexto anterior.')
        if st.form_submit_button('Cargar contexto'):
            if not crime_csv:
                st.error('Elegí el CSV oficial.')
            else:
                try:
                    st.session_state[f'crime_report-{operation}'] = import_crimes(
                        sesion.store, crime_csv.getvalue(), crime_csv.name)
                except ValueError as error:
                    st.error(str(error))
                else:
                    st.rerun()
    if f'crime_report-{operation}' in st.session_state:
        show_report('Mapa del Delito', st.session_state[f'crime_report-{operation}'])


def mostrar(sesion):
    if sesion.demo:
        demo_update(sesion)
        return
    st.subheader('Importá datos locales')
    listings_form(sesion)
    crimes_form(sesion)
