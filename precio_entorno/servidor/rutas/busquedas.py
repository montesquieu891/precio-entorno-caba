"""Rutas de preferencias y búsquedas guardadas."""

from fastapi import APIRouter, Request

from ... import preferencias
from .. import busquedas as logica
from ..busquedas import GuardadasIn, PreferenciasIn, SearchIn
from ..contexto import Mode, Operation


def router(ctx):
    rutas = APIRouter()

    @rutas.post('/api/preferencias/interpretar', response_model=preferencias.Propuesta)
    def interpretar_preferencias(pedido: PreferenciasIn):
        return logica.interpret(ctx, pedido)

    @rutas.get('/api/busquedas')
    def searches(modo: Mode = 'demo', operacion: Operation = 'venta'):
        return logica.searches(ctx, modo, operacion)

    @rutas.post('/api/busquedas/coincidencias')
    def browser_matches(pedido: GuardadasIn, modo: Mode = 'demo', operacion: Operation = 'venta'):
        """Avisos nuevos de las búsquedas que guarda el navegador. No guarda nada."""
        return logica.browser_matches(ctx, pedido, modo, operacion)

    @rutas.delete('/api/busquedas/{busqueda_id}')
    def delete_search(busqueda_id: int, modo: Mode = 'demo', operacion: Operation = 'venta'):
        return logica.delete_search(ctx, busqueda_id, modo, operacion)

    @rutas.post('/api/busquedas')
    def save_search(search: SearchIn, request: Request, modo: Mode = 'demo', operacion: Operation = 'venta'):
        return logica.save_search(ctx, search, modo, operacion, logica.client_ip(request))

    return rutas
