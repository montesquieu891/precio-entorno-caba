"""Rutas de estacionamientos, cocheras y colectivos."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from .. import movilidad as logica
from ..movilidad import Cerca, cerca


def router(ctx):
    rutas = APIRouter()

    @rutas.get('/api/estacionamientos')
    def parking_locations(barrio: str, punto: Cerca = Depends(cerca)):
        return logica.parking_locations(ctx, barrio, punto)

    @rutas.get('/api/cocheras')
    def parking_rentals(barrio: str, moneda: Literal['ARS', 'USD'] = 'ARS',
                        presupuesto: float = Query(1_000_000, gt=0, allow_inf_nan=False), punto: Cerca = Depends(cerca)):
        return logica.parking_rentals(ctx, barrio, moneda, presupuesto, punto)

    @rutas.get('/api/colectivos')
    def bus_lines(barrio: str):
        return logica.bus_lines(ctx, barrio)

    @rutas.get('/api/colectivos/{linea}')
    def bus_route(linea: str):
        return logica.bus_route(ctx, linea)

    return rutas
