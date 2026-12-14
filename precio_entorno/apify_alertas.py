"""Sube a Apify el código del Actor de alertas y lo construye, sin la CLI.

    python -m precio_entorno.apify_alertas subir --account 4

Manda `.actor/` y los módulos que copia el Dockerfile como archivos fuente de la versión 0.1,
guarda antes una copia de la versión vigente en `data/local/` y construye. No corre el Actor:
una corrida marca avisos como vistos y eso solo lo hace el escenario de Make.
"""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

from precio_entorno.ajustes import variable
from precio_entorno.apify_analytics import Apify, check_budget
from precio_entorno.run_pilot import apify_token

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = 4  # cuenta de Apify del Actor, en el orden del .env
ACTOR_ID = '3wcrJJOBg9qg00cHl'  # Actor privado de la cuenta 4 (ver docs/arquitectura.md, sección 8.1)
VERSION = '0.1'
ACTOR_DIR = ROOT / '.actor'
# Solo la configuración del Actor; la entrada del piloto no hace falta para construir.
CONFIG_FILES = ('actor.json', 'input_schema.json', 'Dockerfile', 'requirements.txt')


def modules(dockerfile=ACTOR_DIR / 'Dockerfile'):
    """Módulos del paquete que copia el Dockerfile: la misma lista que la imagen, sin repetirla acá."""
    return sorted(set(re.findall(r'precio_entorno/\w+\.py', dockerfile.read_text(encoding='utf-8'))))


def source_files():
    files = [{'name': f'.actor/{name}', 'format': 'TEXT', 'content': (ACTOR_DIR / name).read_text(encoding='utf-8')}
             for name in CONFIG_FILES]
    files += [{'name': name, 'format': 'TEXT', 'content': (ROOT / name).read_text(encoding='utf-8')}
              for name in modules()]
    return files


def upload(api, actor_id=ACTOR_ID):
    check_budget(api)
    current = api.json('GET', f'acts/{actor_id}/versions/{VERSION}')
    backup = ROOT / 'data/local' / f'apify-alertas-{datetime.now():%Y%m%d-%H%M}.json'
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(json.dumps(current, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'Versión anterior guardada en {backup.relative_to(ROOT)}.')
    # Se conservan las variables y la etiqueta de la versión; solo cambia el código.
    version = {key: current[key] for key in ('versionNumber', 'buildTag', 'envVars') if current.get(key) is not None}
    version.update({'sourceType': 'SOURCE_FILES', 'sourceFiles': source_files()})
    api.json('PUT', f'acts/{actor_id}/versions/{VERSION}', body=version)
    build = api.json('POST', f'acts/{actor_id}/builds', params={'version': VERSION, 'waitForFinish': 60})
    for _ in range(40):  # Hasta unos 20 minutos: una construcción normal tarda 1 o 2.
        if build['status'] not in ('READY', 'RUNNING'):
            break
        build = api.json('GET', f'actor-builds/{build["id"]}', params={'waitForFinish': 30})
    print(f'Construcción {build.get("buildNumber")} ({build["id"]}): {build["status"]}')
    if build['status'] != 'SUCCEEDED':
        log = api.call('GET', f'logs/{build["id"]}')[0].decode('utf-8', 'replace')
        raise SystemExit(log[-3000:])
    return build


def token():
    """Token de la cuenta del Actor: APIFY_ALERTAS_TOKEN (el secreto de GitHub Actions) o la cuenta 4 del .env."""
    try:
        return variable('APIFY_ALERTAS_TOKEN') or apify_token(ACCOUNT)
    except ValueError:  # sin .env no hay cuarta cuenta
        return None


def last_searches(api, actor_id=ACTOR_ID):
    """Cuántas búsquedas recibió la última corrida buena del Actor, según su resumen OUTPUT. None si no hay corridas."""
    runs = api.json('GET', f'acts/{actor_id}/runs', params={'desc': 1, 'limit': 1, 'status': 'SUCCEEDED'})['items']
    if not runs:
        return None
    output = api.call('GET', f'key-value-stores/{runs[0]["defaultKeyValueStoreId"]}/records/OUTPUT')[0]
    return json.loads(output).get('busquedas')


# Webhook que avisa a Make cuando termina una corrida: Make lanza el Actor sin esperarlo (make_escenarios, D8).
WEBHOOK_EVENTS = ('ACTOR.RUN.SUCCEEDED', 'ACTOR.RUN.FAILED', 'ACTOR.RUN.TIMED_OUT', 'ACTOR.RUN.ABORTED')
WEBHOOK_DESCRIPTION = 'Lüga: avisa a Make que terminó una corrida de alertas'


def webhook_spec(url, key, actor_id=ACTOR_ID):
    """El webhook del Actor de alertas. Apify reemplaza `{{eventType}}` y `{{resource}}` (la corrida) por JSON."""
    payload = '{"tipo": "corrida", "clave": "' + key + '", "evento": {{eventType}}, "run": {{resource}}}'
    return {'eventTypes': list(WEBHOOK_EVENTS), 'condition': {'actorId': actor_id}, 'requestUrl': url,
            'payloadTemplate': payload, 'description': WEBHOOK_DESCRIPTION, 'isAdHoc': False}


def find_webhook(api, actor_id=ACTOR_ID):
    """El webhook de Lüga en el Actor, o None. Solo lee."""
    items = api.json('GET', f'acts/{actor_id}/webhooks', params={'limit': 100})['items']
    return next((item for item in items if item.get('description') == WEBHOOK_DESCRIPTION), None)


def ensure_webhook(api, url, key, actor_id=ACTOR_ID):
    """Crea el webhook o lo deja igual a `webhook_spec`. Devuelve su id. No corre el Actor."""
    spec, current = webhook_spec(url, key, actor_id), find_webhook(api, actor_id)
    if current:
        return api.json('PUT', f'webhooks/{current["id"]}', body=spec)['id']
    return api.json('POST', 'webhooks', body=spec)['id']


def last_dispatch(api, webhook_id):
    """Estado de la última entrega del webhook (SUCCEEDED, FAILED, ACTIVE) o None si todavía no entregó nada."""
    items = api.json('GET', f'webhooks/{webhook_id}/dispatches', params={'desc': 1, 'limit': 1})['items']
    return items[0]['status'] if items else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('accion', choices=('subir',))
    parser.add_argument('--account', type=int, required=True, help='Cuenta de Apify según el orden del .env')
    args = parser.parse_args()
    upload(Apify(apify_token(args.account)))


if __name__ == '__main__':
    main()
