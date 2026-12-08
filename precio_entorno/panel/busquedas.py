"""Búsquedas guardadas y alertas generadas al incorporar avisos nuevos."""

import streamlit as st

from ..alertas import money

STATUS = {'baja': 'Ya no está publicado', 'reservado': 'Reservado', 'no_visto': 'No visto en el último barrido'}


def guardar(sesion, eleccion):
    """Botón para guardar la búsqueda y lista de búsquedas guardadas, que devuelve."""
    store = sesion.store
    if st.button('Guardar búsqueda', disabled=not eleccion.neighborhood):
        if store.save_search(eleccion.neighborhood, eleccion.budget, eleccion.min_area, eleccion.rooms,
                             eleccion.currency):
            st.success('Búsqueda guardada. Las alertas se generan al incorporar avisos nuevos.')
        else:
            st.info('Esta búsqueda ya está guardada.')
    searches = store.searches()
    if searches:
        st.caption('Búsquedas guardadas')
        st.dataframe([{'ID': s['id'], 'Barrio': s['neighborhood'],
                       'Hasta': money(s['budget'], s.get('currency') or 'USD'),
                       'Desde (m²)': s['min_area'], 'Ambientes': s['rooms']} for s in searches], hide_index=True)
    return searches


def alert_row(alert, sesion):
    row = {'Búsqueda': alert['search_id'], 'Aviso': alert['id'], 'Barrio': alert['neighborhood'],
           'Precio publicado': money(alert['price'], alert['currency']),
           'Superficie cubierta (m²)': alert['covered_area'], 'Ambientes': alert['rooms'],
           'Vigencia': STATUS.get(alert.get('status'), 'Publicado')}
    if sesion.operation == 'alquiler':
        row['Expensas'] = money(alert.get('expenses'), 'ARS')
    if not sesion.demo:
        row['Enlace'] = alert['url']
    return row


def alertas(sesion):
    alerts = sesion.store.alerts()
    if not alerts:
        st.caption('Aún no hay alertas.')
        return
    st.caption(f'Alertas · {sesion.goal} · {sesion.mode}')
    st.dataframe([alert_row(alert, sesion) for alert in alerts], hide_index=True,
                 column_config={'Enlace': st.column_config.LinkColumn()})
