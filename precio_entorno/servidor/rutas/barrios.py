"""Rutas del estado, la comparación de barrios y lo que muestra la ficha de un barrio."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from .. import barrios as logica
from ..barrios import Filtro, filtro
from ..contexto import Mode, Nivel, Operation


class AvisoAComparar(BaseModel):
    id: str = Field(max_length=200)
    barrio: str = Field(max_length=80)
    moneda: str = Field(max_length=3)
    precio: float = Field(gt=0, le=10**10)
    superficie: float = Field(gt=0, le=100_000)
    ambientes: int = Field(ge=1, le=50)
    antiguedad: int | None = Field(default=None, ge=0, le=300)


class PedidoComparacion(BaseModel):
    avisos: list[AvisoAComparar] = Field(min_length=1, max_length=200)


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
                     pedido: Filtro = Depends(filtro), capas: list[str] = Query(default=[], max_length=20), nivel: Nivel = 'primario'):
        return logica.listings_for(ctx, barrio, modo, operacion, pedido, capas, nivel)

    @rutas.post('/api/comparar')
    def compare_listings(pedido: PedidoComparacion, modo: Mode = 'real', operacion: Operation = 'venta'):
        """Avisos de afuera frente a los parecidos vigentes de la base: lo usa el Actor de alertas para el correo."""
        return logica.compare_listings(ctx, modo, operacion, pedido.avisos)

    @rutas.get('/api/barrios/{barrio}/parecidos')
    def similar(barrio: str, modo: Mode = 'demo', operacion: Operation = 'venta', pedido: Filtro = Depends(filtro),
                prefs: list[str] = Query(default=[], max_length=20), nivel: Nivel = 'primario'):
        """Barrios con un entorno parecido, sin puntaje. Los precios se informan aparte, no se comparan."""
        return logica.similar(ctx, barrio, modo, operacion, pedido, prefs, nivel)

    @rutas.get('/api/barrios/{barrio}/lugares')
    def places(barrio: str, tipo: Literal['restaurantes', 'cafes', 'bares'] = 'restaurantes', modo: Mode = 'real'):
        """Lugares más valorados en Google, consultados en vivo. La respuesta no se guarda ni se cachea."""
        return logica.places(ctx, barrio, tipo, modo)

    return rutas
