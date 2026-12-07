"""Rutas de delitos registrados."""

from typing import Literal

from fastapi import APIRouter, Query

from .. import delitos as logica
from ..contexto import Mode, Operation


def router(ctx):
    rutas = APIRouter()

    @rutas.get('/api/delitos')
    def crimes(barrio: str, periodo: str | None = Query(None, max_length=7), tipo: str | None = Query(None, max_length=80),
               modo: Mode = 'real', operacion: Operation = 'venta'):
        return logica.crimes(ctx, barrio, periodo, tipo, modo, operacion)

    @rutas.get('/api/delitos/concentracion')
    def crime_concentration(barrio: str, inmueble: str | None = Query(None, max_length=200), radio: int = Query(500, ge=250, le=1000),
                            tipo: Literal['todos', 'robo', 'hurto'] = 'todos',
                            franja: Literal['todas', 'diurno', 'nocturno', 'sin_dato'] = 'todas',
                            anio: int | None = Query(None, ge=2000, le=2100), modo: Mode = 'real', operacion: Operation = 'venta'):
        return logica.crime_concentration(ctx, barrio, inmueble, radio, tipo, franja, anio, modo, operacion)

    return rutas
