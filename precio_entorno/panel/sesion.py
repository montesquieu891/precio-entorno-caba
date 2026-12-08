"""Encabezado del panel: qué quiere hacer la persona, con qué datos, y la base que corresponde."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from ..bases import demo_rentals, operation_path
from ..store import Store

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = json.loads((ROOT / 'data/fixtures/demo.json').read_text(encoding='utf-8'))
REAL_BASE = ROOT / 'data/local/real.sqlite3'


@dataclass
class Sesion:
    goal: str
    mode: str
    operation: str
    demo: bool
    store: Store


def money(value, currency):
    return f"{currency} {value:,.0f}".replace(',', '.') if value is not None else '—'


def seed_demo(store, operation):
    """Carga el lote inicial ficticio de la operación elegida."""
    if operation == 'venta':
        store.seed(FIXTURES['initial'])
    else:
        store.ingest(demo_rentals(FIXTURES['alquiler']['initial']), source='demo-alquiler')
    st.caption('Los avisos y los delitos de la demo son ficticios. Las capas del mapa y las columnas de entorno '
               'son datos abiertos reales de Buenos Aires Data.')


def abrir():
    """Título, operación y datos de trabajo. Devuelve la sesión con la base abierta (y la demo sembrada)."""
    st.set_page_config(page_title='Lüga', layout='centered')
    st.title('Lüga')
    goal = st.radio('¿Qué querés hacer?', ('Comprar', 'Alquilar'), horizontal=True)
    operation = 'venta' if goal == 'Comprar' else 'alquiler'
    mode = st.radio('Datos de trabajo', ('Demo ficticia', 'Datos reales'), horizontal=True)
    demo = mode == 'Demo ficticia'
    demo_base = Path(os.environ.get('PRECIO_ENTORNO_DB', ROOT / 'data/local/demo.sqlite3'))
    demo_path, real_path = operation_path(demo_base, operation), operation_path(REAL_BASE, operation)
    if demo_path.resolve() == real_path.resolve():
        st.error('Las bases de la demo y de datos reales deben usar rutas distintas.')
        st.stop()
    store = Store(demo_path if demo else real_path)
    if demo:
        seed_demo(store, operation)
    else:
        st.caption('Datos reales · Catálogo autorizado y Mapa del Delito de CABA, cargados desde archivos locales.')
    st.write('Compará barrios según tu presupuesto y guardá una búsqueda para ver nuevos avisos que encajen.'
             if operation == 'venta' else
             'Compará barrios según tu presupuesto mensual y guardá una búsqueda para ver nuevos alquileres que encajen.')
    return Sesion(goal, mode, operation, demo, store)
