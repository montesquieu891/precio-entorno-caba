"""Crea por la API de Make los dos escenarios del flujo de alertas.

- «Precio y Entorno CABA - Búsquedas» (webhook): un Router separa `alta` (fila nueva en la
  pestaña «Búsquedas» con `activa` = pendiente y un correo con el enlace para confirmarla),
  `confirmar` (pasa de pendiente a `activa` = si) y `baja` (marca `activa` = no, desde el
  enlace del correo). Sin confirmar, el escenario de alertas no la lee: nadie recibe avisos
  que no pidió.
- «Precio y Entorno CABA - Alertas con Apify» (programado): lee las búsquedas activas sin los
  mails y lanza el Actor `precio-entorno-alertas` sin esperarlo.
- Al terminar la corrida, un webhook de Apify llama a la ruta `corrida` del escenario de búsquedas:
  registra la corrida en «Corridas» y, por cada búsqueda con avisos nuevos, busca el mail en la
  planilla, manda el correo y agrega una fila por aviso en la pestaña de alertas. Así una corrida
  larga no pierde sus alertas (D8) y siguen siendo dos escenarios activos, el tope del plan Free.

El token se lee de MAKE_API_TOKEN y nunca se imprime. La URL del webhook de búsquedas se guarda
en el .env (MAKE_BUSQUEDAS_WEBHOOK_URL), fuera de Git. Los blueprints se arman acá, así el flujo
queda documentado en el repositorio sin secretos.

Uso: python -m precio_entorno.make_escenarios {encabezados|crear|actualizar-busquedas|actualizar-alertas|estado}
"""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from precio_entorno.ajustes import guardar, variable
from precio_entorno.actor_alertas import MAX_SEARCHES
from precio_entorno.apify_alertas import ACTOR_ID

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://us2.make.com/api/v2'
TEAM = 1056449
SPREADSHEET = '1CMyNpexq3e1xblk5GH7Mvs7D_Z85l1nIUZNKyH-dFtk'
# Sin tildes: Make no lee bien un nombre de pestaña con caracteres no ASCII en el rango.
SHEET_SEARCHES, SHEET_RUNS, SHEET_ALERTS = 'Busquedas', 'Corridas', 'Untitled'
CONN = {'google': 12194946, 'gmail': 12209245, 'apify': 12235451}
OLD_SCENARIO = 6946933
HOOK_NAME = 'precio-entorno-busquedas'
NAMES = {'busquedas': 'Precio y Entorno CABA - Búsquedas', 'alertas': 'Precio y Entorno CABA - Alertas con Apify'}
EVERY_TWO_DAYS = 2 * 24 * 3600
# Encabezados de las pestañas nuevas. El orden define las columnas que mapean los escenarios.
SEARCH_COLUMNS = ('id', 'fecha_alta', 'operacion', 'barrio', 'presupuesto', 'moneda', 'superficie', 'ambientes',
                  'ambientesOMas', 'descripcion', 'email', 'activa', 'fecha_baja')
RUN_COLUMNS = ('fecha', 'estado', 'mensaje', 'corrida', 'costo_usd')
COL = {name: i for i, name in enumerate(SEARCH_COLUMNS)}
LETTER = {name: chr(ord('A') + i) for i, name in enumerate(SEARCH_COLUMNS)}
NOW = '{{formatDate(now; "YYYY-MM-DD HH:mm"; "America/Argentina/Buenos_Aires")}}'


def call(method, path, params=None, body=None):
    token = variable('MAKE_API_TOKEN')
    if not token:
        raise SystemExit('Falta MAKE_API_TOKEN en el entorno o en el .env.')
    url = f'{BASE}/{path}' + ('?' + urlencode(params) if params else '')
    request = Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                      headers={'Authorization': f'Token {token}', 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=120) as response:
            text = response.read().decode('utf-8')
            return json.loads(text) if text else {}
    except HTTPError as error:
        raise SystemExit(f'Make respondió HTTP {error.code}: {error.read().decode("utf-8", "replace")[:600]}')


# ---------------------------------------------------------------- Piezas de los blueprints

def col(module, name):
    """Referencia a una columna de «Búsquedas» en la salida de un módulo de Sheets: {{n.`3`}}."""
    return f'{{{{{module}.`{COL[name]}`}}}}'


def module(id_, name, version, mapper, x, y=0, parameters=None, filter_=None):
    item = {'id': id_, 'module': name, 'version': version, 'parameters': parameters or {}, 'mapper': mapper,
            'metadata': {'designer': {'x': x, 'y': y}}}
    if filter_:
        item['filter'] = filter_
    return item


def ignore(id_, x, y):
    """Directiva «Ignorar» al final de un manejador de error: la ejecución sigue con el próximo paquete y Make no la
    cuenta entre los errores seguidos que apagan el escenario (`maxErrors`)."""
    return {'id': id_, 'module': 'builtin:Ignore', 'version': 1, 'metadata': {'designer': {'x': x, 'y': y}}}


def condition(label, left, right, op='text:equal'):
    return {'name': label, 'conditions': [[{'a': left, 'b': right, 'o': op}]]}


def add_row(id_, sheet, values, x, y=0, headers=True, filter_=None):
    return module(id_, 'google-sheets:addRow', 2, {
        'from': 'drive', 'mode': 'select', 'spreadsheetId': f'/{SPREADSHEET}', 'sheetId': sheet,
        'includesHeaders': headers, 'useColumnHeaders': False, 'insertDataOption': 'INSERT_ROWS',
        'valueInputOption': 'RAW', 'insertUnformatted': False,
        'values': {str(i): v for i, v in enumerate(values)}}, x, y, {'__IMTCONN__': CONN['google']}, filter_)


def find_rows(id_, conditions, x, y=0, limit=MAX_SEARCHES):
    """Search rows en «Búsquedas»: `conditions` es una lista de (columna, valor) unidas con Y."""
    return module(id_, 'google-sheets:filterRows', 2, {
        'from': 'drive', 'spreadsheetId': SPREADSHEET, 'sheetId': SHEET_SEARCHES, 'tableFirstRow': 'A1:CZ1',
        'includesHeaders': True, 'valueRenderOption': 'FORMATTED_VALUE',
        'dateTimeRenderOption': 'FORMATTED_STRING', 'sortOrder': 'asc', 'limit': str(limit),
        'filter': [[{'a': LETTER[c], 'b': v, 'o': 'text:equal'} for c, v in conditions]]},
        x, y, {'__IMTCONN__': CONN['google']})


def respond(id_, status, body, content_type, x, y):
    return module(id_, 'gateway:WebhookRespond', 1, {
        'status': str(status), 'body': body, 'headers': [{'key': 'Content-Type', 'value': content_type}]}, x, y)


def blueprint(name, flow, instant):
    return {'name': name, 'flow': flow, 'metadata': {
        'instant': instant, 'version': 1, 'designer': {'orphans': []},
        'scenario': {'roundtrips': 1, 'maxErrors': 3, 'autoCommit': True, 'autoCommitTriggerLast': True,
                     'sequential': False, 'confidential': False, 'dataloss': False, 'dlq': False,
                     'freshVariables': False}}}


# ---------------------------------------------------------------- Escenarios

def page(title, text):
    """Página mínima que muestra el webhook después de un clic en un enlace del correo."""
    return ('<!doctype html><html lang="es"><meta charset="utf-8"><title>Lüga</title>'
            '<body style="font-family:sans-serif;max-width:32rem;margin:3rem auto;padding:0 1rem">'
            f'<h1>{title}</h1><p>{text}</p></body></html>')


def confirmation_email(hook_url):
    """Correo de doble confirmación: sin el clic, la búsqueda queda pendiente y no recibe avisos."""
    link = f'{hook_url}?tipo=confirmar&id={{{{1.busqueda.id}}}}'
    return ('<p>Pediste avisos de departamentos nuevos para: <strong>{{1.descripcion}}</strong>.</p>'
            f'<p><a href="{link}">Confirmar mi alerta</a></p>'
            '<p>Si no fuiste vos, ignorá este correo: sin confirmar no te vamos a escribir.</p>'
            '<p style="color:#666;font-size:12px">Lüga. Precios de publicación, no tasaciones.</p>')


def searches_blueprint(hook_id, hook_url, team_email, key):
    b = 'busqueda'
    alta = [
        add_row(3, SHEET_SEARCHES, [
            f'{{{{1.{b}.id}}}}', '{{1.fecha}}', f'{{{{1.{b}.operacion}}}}', f'{{{{1.{b}.barrio}}}}',
            f'{{{{1.{b}.presupuesto}}}}', f'{{{{1.{b}.moneda}}}}', f'{{{{1.{b}.superficie}}}}',
            f'{{{{1.{b}.ambientes}}}}', f'{{{{if(1.{b}.ambientesOMas; "true"; "false")}}}}', '{{1.descripcion}}',
            '{{1.email}}', 'pendiente', ''], 600, -300, filter_=condition('Alta', '{{1.tipo}}', 'alta')),
        # Se responde antes del correo: la web espera poco y el envío no cambia el resultado del alta.
        respond(4, 200, '{"ok": true}', 'application/json', 900, -300),
        module(8, 'google-email:sendAnEmail', 4, {
            'to': ['{{1.email}}'], 'subject': 'Confirmá tu alerta de Lüga · {{1.descripcion}}',
            'content': confirmation_email(hook_url), 'bodyType': 'rawHtml'},
            1200, -300, {'__IMTCONN__': CONN['gmail']}),
    ]
    confirmar = [
        find_rows(9, [('id', '{{1.id}}'), ('activa', 'pendiente')], 600, 0, limit=1) | {
            'filter': condition('Confirmar', '{{1.tipo}}', 'confirmar')},
        module(10, 'google-sheets:updateRow', 2, {
            'from': 'drive', 'mode': 'select', 'spreadsheetId': f'/{SPREADSHEET}', 'sheetId': SHEET_SEARCHES,
            'rowNumber': '{{9.`__ROW_NUMBER__`}}', 'includesHeaders': True, 'useColumnHeaders': False,
            'valueInputOption': 'RAW', 'values': {str(COL['activa']): 'si'}},
            900, 0, {'__IMTCONN__': CONN['google']}),
        respond(11, 200, page('Listo', 'Tu alerta quedó activa: te vamos a escribir cuando entre un aviso que encaje.'),
                'text/html; charset=utf-8', 1200, 0),
    ]
    baja = [
        find_rows(5, [('id', '{{1.id}}')], 600, 300, limit=1) | {
            'filter': condition('Baja', '{{1.tipo}}', 'baja')},
        module(6, 'google-sheets:updateRow', 2, {
            'from': 'drive', 'mode': 'select', 'spreadsheetId': f'/{SPREADSHEET}', 'sheetId': SHEET_SEARCHES,
            'rowNumber': '{{5.`__ROW_NUMBER__`}}', 'includesHeaders': True, 'useColumnHeaders': False,
            'valueInputOption': 'RAW', 'values': {str(COL['activa']): 'no', str(COL['fecha_baja']): NOW}},
            900, 300, {'__IMTCONN__': CONN['google']}),
        respond(7, 200, page('Listo', 'No vas a recibir más avisos de esta búsqueda.'),
                'text/html; charset=utf-8', 1200, 300),
    ]
    # Chequeo de salud (precio_entorno/salud.py): reenvía al equipo el aviso de captura detenida o escenario apagado.
    # Va por este escenario porque el plan gratuito de Make admite dos activos y este es el que nunca se apaga.
    salud = [
        respond(12, 200, '{"ok": true}', 'application/json', 600, 600) | {
            'filter': condition('Salud', '{{1.tipo}}', 'salud')},
        module(13, 'google-email:sendAnEmail', 4, {
            'to': [team_email], 'subject': '{{1.asunto}}', 'content': '{{1.html}}', 'bodyType': 'rawHtml'},
            900, 600, {'__IMTCONN__': CONN['gmail']}),
    ]
    flow = [
        module(1, 'gateway:CustomWebHook', 1, {}, 0, parameters={'hook': hook_id, 'maxResults': 1}),
        {'id': 2, 'module': 'builtin:BasicRouter', 'version': 1, 'mapper': None,
         'metadata': {'designer': {'x': 300, 'y': 0}},
         'routes': [{'flow': alta}, {'flow': confirmar}, {'flow': baja}, {'flow': salud},
                    {'flow': run_result_route(hook_url, team_email, key)}]},
    ]
    return blueprint(NAMES['busquedas'], flow, instant=True)


def criteria_json(m):
    """Un objeto JSON por búsqueda, solo con criterios. El mail no sale de la planilla."""
    return ('{"id":"' + col(m, 'id') + '","operacion":"' + col(m, 'operacion') + '","barrio":"' + col(m, 'barrio')
            + '","presupuesto":' + col(m, 'presupuesto') + ',"moneda":"' + col(m, 'moneda')
            + '","superficie":' + col(m, 'superficie') + ',"ambientes":' + col(m, 'ambientes')
            + ',"ambientesOMas":' + col(m, 'ambientesOMas') + '}')


# Al menos una búsqueda con id: sin búsquedas activas, el agregador arma un objeto con celdas vacías
# ({"id":"","presupuesto":,...}), que no es JSON válido.
HAS_SEARCHES = {'name': 'Hay búsquedas activas',
                'conditions': [[{'a': '{{2.text}}', 'b': '"id":"[^"]+"', 'o': 'text:pattern'}]]}


def alerts_blueprint(max_listings=100):
    """Programado: lee las búsquedas activas sin los mails y lanza el Actor **sin esperarlo**. El resultado vuelve
    por el webhook de Apify a la ruta `corrida` del escenario de búsquedas (`run_result_route`), así una corrida
    larga ya no pierde sus alertas por el corte de 300 s de la espera sincrónica (D8)."""
    actor_input = ('{"busquedas":[{{2.text}}],"autorizacionConfirmada":true,'
                   f'"maxAvisosPorSitio":{max_listings},"alertarPrimeraCorrida":false}}')
    flow = [
        find_rows(1, [('activa', 'si')], 0),
        module(2, 'util:TextAggregator', 1, {'value': criteria_json(1)}, 300,
               parameters={'feeder': 1, 'rowSeparator': 'other', 'otherRowSeparator': ','}),
        # Sin búsquedas activas el agregador sale vacío y el input no es JSON válido: no se corre nada.
        module(3, 'apify:runActorNew', 1, {'actorId': ACTOR_ID, 'runSync': False, 'actor_search_type': 'user',
                                           f'inputBody{ACTOR_ID}': actor_input},
               600, parameters={'__IMTCONN__': CONN['apify']}, filter_=HAS_SEARCHES),
    ]
    return blueprint(NAMES['alertas'], flow, instant=False)


def run_key(token=None):
    """Clave que el webhook de Apify manda en cada aviso de corrida y la ruta `corrida` exige: sin ella, quien conozca
    la URL del webhook podría hacer leer a Make un dataset público ajeno y mandar ese texto a una persona.

    Se deriva de MAKE_API_TOKEN (que ya tienen este equipo y GitHub Actions) para no sumar otro secreto. Si se rota
    el token, cambia la clave: `salud.py` lo nota como diferencia y hay que volver a publicar `actualizar-alertas`."""
    token = token or variable('MAKE_API_TOKEN')
    if not token:
        raise SystemExit('Falta MAKE_API_TOKEN en el entorno o en el .env.')
    return hashlib.sha256(f'luga-corrida:{token}'.encode()).hexdigest()[:32]


def run_result_route(unsubscribe_url, team_email, key):
    """Ruta `corrida` del escenario de búsquedas: la llama el webhook de Apify al terminar cada corrida del Actor de
    alertas, con la corrida en `1.run`. Registra la corrida, avisa al equipo si falló y manda un correo por búsqueda
    con avisos nuevos."""
    run = '1.run'
    unsubscribe = f'{unsubscribe_url}?tipo=baja&id={{{{16.busqueda}}}}'
    email_body = ('{{16.html}}<p style="color:#666;font-size:12px">Lüga. '
                  f'<a href="{unsubscribe}">No quiero recibir más avisos de esta búsqueda</a>.</p>')
    run_log = [
        add_row(14, SHEET_RUNS, [NOW, f'{{{{{run}.status}}}}', f'{{{{{run}.statusMessage}}}}', f'{{{{{run}.id}}}}',
                                 f'{{{{{run}.usageTotalUsd}}}}'], 1200, 750),
        module(15, 'google-email:sendAnEmail', 4, {
            'to': [team_email], 'subject': f'Lüga: la corrida de alertas terminó en {{{{{run}.status}}}}',
            'content': f'<p>Corrida {{{{{run}.id}}}}: {{{{{run}.status}}}}.</p><p>{{{{{run}.statusMessage}}}}</p>',
            'bodyType': 'rawHtml'},
            1500, 750, {'__IMTCONN__': CONN['gmail']},
            condition('Falló', f'{{{{{run}.status}}}}', 'SUCCEEDED', 'text:notequal')),
    ]
    emails = [
        module(16, 'apify:fetchDatasetItems', 1, {'type': 'clean', 'format': 'json', 'limit': str(MAX_SEARCHES),
                                                  'datasetId': f'{{{{{run}.defaultDatasetId}}}}'},
               1200, 1050, {'__IMTCONN__': CONN['apify']},
               condition('Terminó bien', f'{{{{{run}.status}}}}', 'SUCCEEDED')),
        # Con el dataset vacío, Apify igual entrega un paquete vacío: sin estos filtros llega al Gmail sin
        # destinatario y Make marca la ejecución con error (y apaga el escenario a los tres errores seguidos).
        find_rows(17, [('id', '{{16.busqueda}}'), ('activa', 'si')], 1500, 1050, limit=1) | {
            'filter': condition('Hay avisos', '{{16.busqueda}}', '', 'exist')},
        # Un correo que falla (dirección rechazada, cupo de Gmail) no frena los de las otras búsquedas ni cuenta
        # para apagar el escenario: se avisa al equipo y la ejecución sigue (bulkhead por búsqueda).
        module(18, 'google-email:sendAnEmail', 4, {
            'to': [col(17, 'email')], 'subject': '{{16.asunto}}', 'content': email_body, 'bodyType': 'rawHtml'},
            1800, 1050, {'__IMTCONN__': CONN['gmail']}, condition('Con mail', col(17, 'email'), '', 'exist')) | {
            'onerror': [
                module(19, 'google-email:sendAnEmail', 4, {
                    'to': [team_email], 'subject': 'Lüga: no salió el correo de alertas de la búsqueda {{16.busqueda}}',
                    'content': '<p>Make no pudo mandar el correo de la búsqueda {{16.busqueda}} ({{16.asunto}}). '
                               'Las otras búsquedas siguieron. El detalle está en el historial del escenario.</p>',
                    'bodyType': 'rawHtml'}, 1800, 1350, {'__IMTCONN__': CONN['gmail']}),
                ignore(20, 2100, 1350)]},
        module(21, 'builtin:BasicFeeder', 1, {'array': '{{16.alertas}}'}, 2100, 1050),
        # El registro de alertas en Sheets es auxiliar: si falla, la ejecución sigue.
        add_row(22, SHEET_ALERTS, [NOW, '{{21.operacion}}', '{{21.busqueda}}', '{{21.aviso}}', '{{21.barrio}}',
                                   '{{21.precio}}', '{{21.moneda}}', '{{21.expensas_ars}}', '{{21.superficie_m2}}',
                                   '{{21.ambientes}}', '{{21.url}}'], 2400, 1050) | {'onerror': [ignore(23, 2400, 1350)]},
    ]
    # Se responde enseguida: Apify da el aviso por entregado y Make sigue con el registro y los correos.
    check = {'name': 'Corrida de Apify', 'conditions': [[
        {'a': '{{1.tipo}}', 'b': 'corrida', 'o': 'text:equal'}, {'a': '{{1.clave}}', 'b': key, 'o': 'text:equal'}]]}
    return [
        respond(24, 200, '{"ok": true}', 'application/json', 600, 900) | {'filter': check},
        {'id': 25, 'module': 'builtin:BasicRouter', 'version': 1, 'mapper': None,
         'metadata': {'designer': {'x': 900, 'y': 900}}, 'routes': [{'flow': run_log}, {'flow': emails}]},
    ]


def headers_blueprint():
    return blueprint('Precio y Entorno CABA - Encabezados (un solo uso)', [
        add_row(1, SHEET_SEARCHES, list(SEARCH_COLUMNS), 0, headers=False),
        add_row(2, SHEET_RUNS, list(RUN_COLUMNS), 300, headers=False),
    ], instant=False)


# ---------------------------------------------------------------- Operaciones

def create_scenario(bp, scheduling):
    data = call('POST', 'scenarios', {'confirmed': 'true'},
                {'blueprint': json.dumps(bp, ensure_ascii=False), 'teamId': TEAM, 'scheduling': json.dumps(scheduling)})
    return data['scenario']


def scenarios():
    return {s['name']: s for s in call('GET', 'scenarios', {'teamId': TEAM, 'pg[limit]': 100})['scenarios']}


def find_hook():
    """El webhook de búsquedas, o None si todavía no existe. Solo lee."""
    return next((item for item in call('GET', 'hooks', {'teamId': TEAM})['hooks'] if item['name'] == HOOK_NAME), None)


def hook():
    return find_hook() or call('POST', 'hooks', body={'name': HOOK_NAME, 'teamId': TEAM, 'typeName': 'gateway-webhook',
                                       'method': False, 'headers': False, 'stringify': False})['hook']


def generated(key, target, team_email):
    """Blueprint que este archivo publica para `key` ('busquedas' o 'alertas'), con el webhook `target`."""
    if key == 'busquedas':
        return searches_blueprint(target['id'], target['url'], team_email, run_key())
    return alerts_blueprint()


def published(scenario_id):
    return call('GET', f'scenarios/{scenario_id}/blueprint')['response']['blueprint']


def _children(item):
    routes = sum((route['flow'] for route in item.get('routes') or []), [])
    return routes + list(item.get('onerror') or [])


def modules(flow):
    """Todos los módulos de un flujo, incluidos los de las rutas y los manejadores de error, en orden."""
    pending = list(reversed(flow))
    while pending:
        item = pending.pop()
        yield item
        pending.extend(reversed(_children(item)))


def drift(live, expected):
    """IDs de los módulos que cambian entre dos blueprints: tipo, mapeo o filtro (lo que decide qué hace la corrida).
    Se ignoran la posición en el lienzo y los metadatos que Make agrega al guardar."""
    def summary(bp):
        return {m['id']: (m['module'], m.get('mapper'), m.get('filter')) for m in modules(bp['flow'])}
    a, b = summary(live), summary(expected)
    return sorted(i for i in a.keys() | b.keys() if a.get(i) != b.get(i))


def credits(scenario_id):
    """Créditos que gastó un escenario en los últimos 30 días. Make los informa por día y en centésimos."""
    days = call('GET', f'scenarios/{scenario_id}/usage').get('data', [])
    return sum(day.get('centicredits') or 0 for day in days) / 100


def execution_logs(scenario_id, limit=50):
    """Últimas entradas del registro de un escenario (ejecuciones y cambios), de la más nueva a la más vieja."""
    return call('GET', f'scenarios/{scenario_id}/logs', {'pg[limit]': limit}).get('scenarioLogs', [])


def last_error(scenario_id):
    """Mensaje de error de la última ejecución, para diagnosticar sin abrir Make."""
    for log in execution_logs(scenario_id, limit=10):
        if log.get('eventType') == 'EXECUTION_END' and log.get('error'):
            error = log['error']
            return f"{error.get('causeModule', {}).get('appName')}:{error.get('causeModule', {}).get('name')} · " \
                   f"{error.get('message')}"
    return 'sin detalle'


def replace_blueprint(key, bp):
    """Reemplaza el blueprint de un escenario que ya existe: mismo ID, mismo webhook, misma programación.
    Antes guarda el vigente en data/local (fuera de Git), para volver atrás si hiciera falta."""
    scenario = scenarios().get(NAMES[key])
    if not scenario:
        raise SystemExit(f'No existe el escenario «{NAMES[key]}»: crealo con «crear».')
    current = published(scenario['id'])
    backup = ROOT / 'data/local' / f"make-{key}-{datetime.now():%Y%m%d-%H%M}.json"
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(json.dumps(current, ensure_ascii=False, indent=1), encoding='utf-8')
    call('PATCH', f"scenarios/{scenario['id']}", {'confirmed': 'true'}, {'blueprint': json.dumps(bp, ensure_ascii=False)})
    print(scenario['id'], NAMES[key], f'actualizado. Blueprint anterior en {backup.relative_to(ROOT)}.')


def point_webhook(target):
    """Crea o corrige el webhook de Apify que avisa a la ruta `corrida` cuando termina una corrida de alertas."""
    from precio_entorno.apify_alertas import ensure_webhook, token
    from precio_entorno.apify_analytics import Apify
    apify_key = token()
    if not apify_key:
        raise SystemExit('Falta APIFY_ALERTAS_TOKEN o la cuenta 4 de Apify en el .env.')
    webhook = ensure_webhook(Apify(apify_key), target['url'], run_key())
    print(f'Webhook de Apify {webhook} apuntado a la ruta «corrida» del escenario de búsquedas.')


def publish_alerts(target, team_email):
    """Pasa las alertas a corrida sin espera, en el orden que no pierde avisos: primero el webhook de Apify y la
    ruta `corrida` que lo recibe, y recién después el escenario programado que lanza el Actor sin esperarlo."""
    point_webhook(target)
    replace_blueprint('busquedas', generated('busquedas', target, team_email))
    replace_blueprint('alertas', generated('alertas', target, team_email))
    print('El escenario de alertas lanza el Actor sin esperarlo. La programación y el estado activo no cambian.')


def required_team_email():
    team_email = variable('MAKE_EQUIPO_EMAIL')
    if not team_email:
        raise SystemExit('Falta MAKE_EQUIPO_EMAIL en el entorno o en el .env: el mail del equipo para avisos de fallo.')
    return team_email


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('accion', choices=('encabezados', 'crear', 'actualizar-busquedas', 'actualizar-alertas',
                                           'estado'))
    args = parser.parse_args()
    if args.accion == 'encabezados':
        bp = headers_blueprint()
        leftover = scenarios().get(bp['name'])
        if leftover:  # Quedó de un intento fallido: se recrea con el blueprint actual.
            call('DELETE', f"scenarios/{leftover['id']}", {'confirmed': 'true'})
        scenario = create_scenario(bp, {'type': 'on-demand'})
        call('POST', f"scenarios/{scenario['id']}/start")
        try:
            result = call('POST', f"scenarios/{scenario['id']}/run", body={'responsive': True})
        finally:
            call('POST', f"scenarios/{scenario['id']}/stop")
        if result.get('status') != 1:  # 1 = éxito; se deja el escenario para revisar el error.
            raise SystemExit(f"La ejecución falló (estado {result.get('status')}): {last_error(scenario['id'])}")
        call('DELETE', f"scenarios/{scenario['id']}", {'confirmed': 'true'})
        print('Encabezados escritos en «Búsquedas» y «Corridas»; el escenario de un solo uso se borró.')
    elif args.accion == 'crear':
        team_email = required_team_email()
        existing = scenarios()
        target = hook()
        guardar('MAKE_BUSQUEDAS_WEBHOOK_URL', target['url'])
        if NAMES['busquedas'] not in existing:
            existing[NAMES['busquedas']] = create_scenario(generated('busquedas', target, team_email),
                                                           {'type': 'immediately'})
        if NAMES['alertas'] not in existing:
            existing[NAMES['alertas']] = create_scenario(
                generated('alertas', target, team_email), {'type': 'indefinitely', 'interval': EVERY_TWO_DAYS})
        point_webhook(target)
        for key in ('busquedas', 'alertas'):
            print(existing[NAMES[key]]['id'], NAMES[key])
        print('MAKE_BUSQUEDAS_WEBHOOK_URL quedó en el .env.')
    elif args.accion == 'actualizar-busquedas':
        replace_blueprint('busquedas', generated('busquedas', hook(), required_team_email()))
        print('Altas con confirmación, bajas y avisos de salud al equipo.')
    elif args.accion == 'actualizar-alertas':
        publish_alerts(hook(), required_team_email())
    else:
        for name, s in scenarios().items():
            print(s['id'], name, 'activo' if s['isActive'] else 'inactivo')


if __name__ == '__main__':
    main()
