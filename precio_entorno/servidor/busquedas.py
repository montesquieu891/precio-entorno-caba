"""Preferencias en texto libre y búsquedas guardadas, con el alta por correo que se manda a Make."""

import re
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timezone
from functools import partial
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from .. import make_webhook, preferencias

EMAIL = re.compile(r'[^@\s<>"]+@[^@\s<>"]+\.[A-Za-z]{2,}')
# Altas con correo: cada una manda un mail de confirmación y gasta operaciones de Make.
ALTAS_POR_IP, ALTAS_POR_INSTANCIA, VENTANA_S = 5, 30, 3600
# Una sola espera corta: la persona está mirando el botón. Si Make no responde, se le pide que pruebe más tarde.
WEBHOOK_TIMEOUT_S = 8
MAXIMO = 10**9  # Tope de presupuesto y superficie: por encima, SQLite no guarda el entero.


class Limite:
    """Ventana deslizante en memoria: a lo sumo `maximo` eventos por clave en `ventana` segundos.

    Vive en cada instancia del servidor: en Vercel frena el abuso de una misma conexión, no
    reemplaza un límite global. Por eso se combina con un tope por instancia.
    """

    def __init__(self, maximo, ventana=VENTANA_S, reloj=time.monotonic):
        self.maximo, self.ventana, self.reloj = maximo, ventana, reloj
        self.eventos = {}
        self.lock = threading.Lock()

    def permitir(self, clave):
        ahora = self.reloj()
        limite = ahora - self.ventana
        with self.lock:
            vencidas = [k for k, cola in self.eventos.items() if cola[-1] <= limite]
            for k in vencidas:
                del self.eventos[k]
            cola = self.eventos.setdefault(clave, deque())
            while cola and cola[0] <= limite:
                cola.popleft()
            if len(cola) >= self.maximo:
                return False
            cola.append(ahora)
            return True


def client_ip(request):
    """IP de quien pide. En Vercel la da su propio encabezado; en local el servidor solo escucha 127.0.0.1."""
    for header in ('x-vercel-forwarded-for', 'x-real-ip'):
        value = request.headers.get(header, '').split(',')[0].strip()
        if value:
            return value
    return request.client.host if request.client else 'desconocida'


class SearchIn(BaseModel):
    barrio: str
    presupuesto: int = Field(ge=1, le=MAXIMO)
    superficie: int = Field(ge=1, le=MAXIMO)
    ambientes: int = Field(ge=1, le=20)
    moneda: str = 'USD'
    # Opcional: aviso por correo. El mail se reenvía a Make y no se guarda en la base local.
    email: str | None = Field(default=None, max_length=254)
    consentimiento: bool = False
    ambientes_o_mas: bool = False
    # Nivel pago elegido en «Precios» para anotarse en la primera tanda. Solo viaja con el alta por mail.
    interes: Literal['buscar', 'acompanado'] | None = None


class PreferenciasIn(BaseModel):
    texto: str = Field(min_length=1, max_length=2000)


def interpret(ctx, pedido):
    try:
        return ctx.interprete.interpretar(pedido.texto)
    except preferencias.ErrorPreferencias as error:
        raise HTTPException(error.status, str(error)) from None


def search_out(s):
    return {'id': s['id'], 'barrio': s['neighborhood'], 'presupuesto': s['budget'], 'superficie': s['min_area'],
            'ambientes': s['rooms'], 'moneda': s.get('currency') or 'USD', 'ambientes_o_mas': bool(s['rooms_or_more'])}


def alert_out(a, modo):
    return {'busqueda': a['search_id'], 'id': a['id'], 'barrio': a['neighborhood'], 'precio': a['price'],
            'moneda': a['currency'], 'superficie': a['covered_area'], 'ambientes': a['rooms'],
            'expensas': a.get('expenses'), 'estado': a.get('status') or 'activo',
            'enlace': a.get('url') if modo == 'real' else None}


def searches(ctx, modo, operacion):
    store = ctx.bases.store(modo, operacion)
    return {'busquedas': [search_out(s) for s in store.searches()],
            'alertas': [alert_out(a, modo) for a in store.alerts()]}


def delete_search(ctx, busqueda_id, modo, operacion):
    # El alta por correo vive en Make: se da de baja con el enlace de cada correo, no desde acá.
    if not ctx.bases.store(modo, operacion).delete_search(busqueda_id):
        raise HTTPException(404, 'Esa alerta ya no existe. Puede que la hayas quitado en otra pestaña.')
    return {'quitada': True}


def check_email(email, modo, consentimiento):
    if modo != 'real':
        raise HTTPException(422, 'El aviso por correo solo funciona con datos reales.')
    if not EMAIL.fullmatch(email):
        raise HTTPException(422, 'Revisá el mail: no parece una dirección válida.')
    if not consentimiento:
        raise HTTPException(422, 'Para recibir correos, aceptá el aviso de uso del mail.')


def check_rate(ctx, ip):
    """Frena altas con correo en serie antes de tocar la base o Make."""
    if not ctx.altas_por_ip.permitir(ip) or not ctx.altas_por_instancia.permitir('*'):
        raise HTTPException(429, 'Se crearon muchas alertas con aviso por correo en la última hora. '
                                 'Probá de nuevo más tarde.')


def send_subscription(ctx, search, email, operacion):
    url = ctx.subscriptions_webhook()
    if not url:
        return {'enviado': False, 'motivo': 'El aviso por correo no está configurado.'}
    body = make_webhook.subscription(secrets.token_urlsafe(9), operacion, search.model_dump(), email,
                                     datetime.now(timezone.utc).replace(microsecond=0).isoformat())
    post = ctx.post or partial(make_webhook._post, timeout=WEBHOOK_TIMEOUT_S)
    sent = make_webhook.send(url, body, post=post, retries=0)
    if sent['enviado']:
        # Make guarda el alta como pendiente y manda un correo con el enlace para confirmarla.
        return {'enviado': True, 'confirmar': True}
    return {'enviado': False, 'motivo': 'Make no recibió el alta. Probá de nuevo más tarde.'}


def save_search(ctx, search, modo, operacion, ip='desconocida'):
    ctx.check_barrio(search.barrio)
    ctx.check_currency(operacion, search.moneda)
    email = (search.email or '').strip() or None
    if email:
        check_email(email, modo, search.consentimiento)
        check_rate(ctx, ip)
    created = ctx.bases.store(modo, operacion).save_search(
        search.barrio, search.presupuesto, search.superficie, search.ambientes, search.moneda, search.ambientes_o_mas)
    return {'creada': created, 'correo': send_subscription(ctx, search, email, operacion) if email else None}
