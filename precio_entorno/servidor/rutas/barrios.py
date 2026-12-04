"""Rutas del estado, la comparación de barrios y lo que muestra la ficha de un barrio."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from .. import barrios as logica
from ..barrios import Filtro, filtro
from ..contexto import Mode, Operation

Nivel = Literal['inicial', 'primario', 'secundario']


def router(ctx):
    rutas = APIRouter()

    @rutas.get('/api/estado')
    def state(modo: Mode = 'demo', operacion: Operation = 'venta'):
        return logica.state(ctx, modo, operacion)

    @rutas.get('/api/barrios')
    def neighborhoods(modo: Mode = 'demo', operacion: Operation = 'venta', pedido: Filtro = Depends(filtro)):
        return logica.neighborhoods(ctx, modo, operacion, pedido)

    @rutas.get('/api/barrios/{barrio}/avisos')
    def listings_for(barrio: str, modo: Mode = 'demo', operacion: Operation = 'venta',
                     pedido: Filtro = Depends(filtro), capas: list[str] = Query(default=[]), nivel: Nivel = 'primario'):
        return logica.listings_for(ctx, barrio, modo, operacion, pedido, capas, nivel)

    @rutas.get('/api/barrios/{barrio}/parecidos')
    def similar(barrio: str, modo: Mode = 'demo', operacion: Operation = 'venta', pedido: Filtro = Depends(filtro),
                prefs: list[str] = Query(default=[]), nivel: Nivel = 'primario'):
        """Barrios con un entorno parecido, sin puntaje. Los precios se informan aparte, no se comparan."""
        return logica.similar(ctx, barrio, modo, operacion, pedido, prefs, nivel)

    @rutas.get('/api/barrios/{barrio}/lugares')
    def places(barrio: str, tipo: Literal['restaurantes', 'cafes', 'bares'] = 'restaurantes', modo: Mode = 'real'):
        """Lugares más valorados en Google, consultados en vivo. La respuesta no se guarda ni se cachea."""
        return logica.places(ctx, barrio, tipo, modo)

    return rutas
