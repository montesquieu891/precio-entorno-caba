"""Entrada del Actor de Apify «precio-entorno-alertas»: `python -m precio_entorno.actor_main`.

Lee la entrada, recupera los IDs ya vistos de un almacén con nombre (persiste entre
corridas), corre `actor_alertas.run`, publica un ítem del dataset por búsqueda con avisos
nuevos, recién entonces guarda los IDs vistos y deja el resumen en el registro OUTPUT. Si la corrida falla, igual deja el
resumen y termina en FAILED, para que Make tome la ruta de error.
"""

import asyncio
import json
import time

from apify import Actor

from precio_entorno.actor_alertas import CAPTURE_BUDGET_S, parse_input, publish, run
from precio_entorno.inmobiliarias import USER_AGENT, PoliteClient

SEEN_STORE = 'precio-entorno-vistos'
# La web publicada compara cada aviso nuevo con sus parecidos vigentes, igual que en la ficha (TECH-DEBT, propuesta 1).
COMPARE_URL = 'https://precio-entorno-caba.vercel.app/api/comparar'
COMPARE_TIMEOUT_S = 20


def compare_on_the_web(operation, listings, post=None):
    """Comparación de la web para los avisos nuevos (`servidor.barrios.compare_listings`). Si falla, levanta: quien
    llama sigue sin el juicio. `post` se reemplaza en las pruebas."""
    body = {'avisos': [{'id': l['id'], 'barrio': l['neighborhood'], 'moneda': l['currency'], 'precio': l['price'],
                        'superficie': l['covered_area'], 'ambientes': l['rooms'], 'antiguedad': l.get('age_years')}
                       for l in listings]}
    status, text = (post or _post)(f'{COMPARE_URL}?modo=real&operacion={operation}', body)
    if status != 200:
        raise RuntimeError(f'la web respondió {status}')
    return json.loads(text)


def _post(url, body):
    from scrapling.fetchers import Fetcher
    response = Fetcher.post(url, json=body, stealthy_headers=False, impersonate=None,
                            headers={'User-Agent': USER_AGENT}, retries=1, timeout=COMPARE_TIMEOUT_S)
    payload = response.body
    return response.status, payload.decode('utf-8', 'replace') if isinstance(payload, bytes) else str(payload)


async def main():
    async with Actor:
        deadline = time.monotonic() + CAPTURE_BUDGET_S
        try:
            config = parse_input(await Actor.get_input() or {})
        except ValueError as error:
            await Actor.set_value('OUTPUT', {'estado': 'error', 'error': f'Entrada inválida: {error}'})
            raise
        store = await Actor.open_key_value_store(name=SEEN_STORE)
        operations = sorted({s['operation'] for s in config['searches']})
        seen = {}
        for operation in operations:
            record = await store.get_value(f'vistos-{operation}')
            seen[operation] = record['ids'] if record else None
        items, new_seen, summary = await asyncio.to_thread(
            run, config, seen, PoliteClient(), lambda line: Actor.log.info(line), deadline=deadline,
            compare=compare_on_the_web)
        # Primero se publica y después se marcan los vistos: un fallo entre los dos pasos repite la alerta, no la pierde.
        await publish(Actor.push_data, lambda operation, record: store.set_value(f'vistos-{operation}', record),
                      items, new_seen, summary['fecha'])
        await Actor.set_value('OUTPUT', summary)
        message = (f"{summary['estado']} · {summary['alertas']} alertas en "
                   f"{summary['busquedas_con_avisos']} de {summary['busquedas']} búsquedas")
        await Actor.set_status_message(message)
        if summary['estado'] == 'error':
            raise RuntimeError(summary['error'])


if __name__ == '__main__':
    asyncio.run(main())
