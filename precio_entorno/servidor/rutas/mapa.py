"""Rutas del mapa: contornos, hospitales, capas, radar de prensa y fuentes."""

from typing import Literal

from fastapi import APIRouter, Query

from .. import mapa as logica
from ..contexto import Nivel


def router(ctx):
    rutas = APIRouter()

    @rutas.get('/api/mapa/barrios')
    def neighborhood_shapes():
        return logica.neighborhood_shapes(ctx)

    @rutas.get('/api/hospitales')
    def hospitals():
        """Hospitales de toda la ciudad para elegir un lugar fijo. Se manda la lista completa: la elección de la
        persona (que puede revelar un tratamiento) queda en su navegador y no viaja en ningún pedido."""
        return logica.hospitals(ctx)

    @rutas.get('/api/mapa/capas')
    def map_layers(barrio: str, capas: list[str] = Query(default=[], max_length=20), nivel: Nivel = 'primario',
                   ruido: Literal['diurno', 'nocturno'] = 'diurno'):
        return logica.map_layers(ctx, barrio, capas, nivel, ruido)

    @rutas.get('/api/radar')
    def news_radar(periodo: str | None = Query(None, max_length=10)):
        """Capa editorial: cobertura de prensa por barrio. No depende del modo ni de la operación."""
        return logica.news_radar(ctx, periodo)

    @rutas.get('/api/fuentes')
    def sources():
        return logica.sources(ctx)

    return rutas
