"""Pasos 1 y 2 del panel: qué busca la persona y la comparación de barrios."""

from dataclasses import dataclass

import streamlit as st

from .. import entorno, mapa
from ..importing import BARRIOS, usable_pin
from ..matching import compare_neighborhoods
from .sesion import ROOT

ENTORNO_DIR = ROOT / 'data/processed/entorno'


@dataclass
class Eleccion:
    currency: str
    budget: float
    min_area: int
    rooms: int
    layers: dict | None
    prefs: list
    level: str
    listings: list
    neighborhood: str | None


@st.cache_resource(show_spinner='Cargando capas del entorno…')
def load_layers(folder, stamp):
    """Capas de datos abiertos; `stamp` invalida la caché cuando se regeneran."""
    return entorno.load(folder)


def filters(operation):
    """Moneda, presupuesto, superficie y ambientes."""
    st.subheader('1. Qué estás buscando')
    if operation == 'venta':
        currency = 'USD'
        c1, c2, c3 = st.columns(3)
        budget = c1.number_input('Presupuesto (USD)', min_value=1, value=110000, step=5000)
    else:
        c0, c1, c2, c3 = st.columns(4)
        currency = c0.selectbox('Moneda', ('ARS', 'USD'),
                                help='Los avisos se comparan en la moneda en que se publicaron, sin conversión.')
        budget = c1.number_input(f'Alquiler mensual máximo ({currency})', min_value=1,
                                 value=800000 if currency == 'ARS' else 900, step=50000 if currency == 'ARS' else 50,
                                 key=f'budget-{currency}')
    min_area = c2.number_input('Superficie cubierta mínima (m²)', min_value=1, value=40)
    rooms = c3.number_input('Ambientes', min_value=1, value=2)
    return currency, budget, min_area, rooms


def current_layers():
    """Capas del entorno si ya se generaron; si no, None."""
    summary = ENTORNO_DIR / 'resumen.json'
    stamp = summary.stat().st_mtime if summary.exists() else None
    return load_layers(str(ENTORNO_DIR), stamp) if stamp else None


def preferences():
    """Qué le importa del entorno y, si eligió escuelas, el nivel educativo."""
    prefs = st.pills('¿Qué te importa del entorno?', mapa.PREFERENCES, selection_mode='multi',
                     default=['Subte', 'Plazas y parques'], key='prefs',
                     help='Suma columnas descriptivas a la comparación y enciende esas capas en el mapa. '
                          'No se combinan en un puntaje.') or []
    level = 'primario'
    if 'Escuelas' in prefs:
        level = st.segmented_control('Nivel educativo', mapa.LEVEL_NAMES, default='primario',
                                     format_func=str.capitalize, key='school-level') or 'primario'
    return prefs, level


def catalog_note(listings, operation, currency):
    """Cuántos avisos reales se pueden comparar y cuántos tienen pin utilizable."""
    in_currency = [item for item in listings if (item.get('currency') or 'USD') == currency]
    source = listings[0]['source'] if listings else 'sin cargar'
    word = 'precios publicados' if operation == 'venta' else 'alquileres publicados'
    st.caption(f'Catálogo {source} · {len(in_currency)} avisos aptos para comparar {word} en {currency} · '
               f'{sum(map(usable_pin, in_currency))} también tienen pin utilizable.')
    st.caption('La comparación general resume el barrio. La capa de registros permite elegir un inmueble '
               'y contar hechos en tres radios. Un pin utilizable tiene coordenadas plausibles '
               'y precisión de hasta 100 m declarada por la fuente.')


def comparison_table(comparison, layers, prefs, level, listings, currency):
    """Tabla de barrios, con las columnas de entorno que pidió la persona."""
    if comparison and layers:
        for row in comparison:
            row.update(entorno.comparison_columns(layers['resumen'].get(row['Barrio']), prefs, level))
    if comparison:
        st.dataframe(comparison, hide_index=True)
        if layers and prefs:
            st.caption('Columnas de entorno por barrio oficial · Datos abiertos de Buenos Aires Data. '
                       'Describen el barrio, no un aviso en particular.')
    else:
        st.info('Importá un catálogo para comparar barrios.' if not listings
                else f'No hay avisos publicados en {currency} para comparar.')


def mostrar(sesion):
    """Filtros, comparación y barrio elegido para la alerta."""
    currency, budget, min_area, rooms = filters(sesion.operation)
    layers = current_layers()
    prefs, level = preferences()
    st.subheader('2. Compará barrios y elegí uno')
    listings = sesion.store.listings()
    comparison = compare_neighborhoods(listings, budget, min_area, rooms, currency)
    if not sesion.demo:
        catalog_note(listings, sesion.operation, currency)
    if sesion.operation == 'alquiler':
        st.caption('Precios de alquiler mensuales publicados, sin expensas. No se convierten pesos a dólares.')
    comparison_table(comparison, layers, prefs, level, listings, currency)
    zones = sorted(row['Barrio'] for row in comparison) if sesion.demo else sorted(set(BARRIOS.values()))
    neighborhood = st.selectbox('Barrio para la alerta', zones, key=f'neighborhood-{sesion.mode}-{sesion.operation}')
    return Eleccion(currency, budget, min_area, rooms, layers, prefs, level, listings, neighborhood)
