"""Chequeo de salud: avisa al equipo cuando la captura deja de correr o algo del circuito de alertas se apaga.

Revisa:
1. el historial de `actualizar` (`data/local/actualizaciones.jsonl`): que cada operación haya corrido sin error en
   los últimos días, que ningún sitio lleve varias corridas seguidas detenido y cuántos avisos quedan sin ver;
2. en Make, que los escenarios de búsquedas y de alertas estén activos y válidos (el de alertas estuvo apagado tres
   semanas sin que nadie lo notara), que el de alertas haya terminado bien en su frecuencia más un día (hoy, 72 h):
   una corrida que falla antes de llegar al Actor (como el token vencido de D1) no le manda nada al equipo; y que lo
   publicado en Make coincida con lo que genera `make_escenarios.py`.

Con `--sin-historial` saltea el punto 1: así corre en GitHub Actions, con MAKE_API_TOKEN y MAKE_EQUIPO_EMAIL como
secretos (`.github/workflows/salud.yml`).

Con `--avisar` manda el resultado al equipo por el webhook de búsquedas (ruta `salud` del escenario de Make, que lo
reenvía a MAKE_EQUIPO_EMAIL). Escribe cuando la lista de problemas cambia, la recuerda cada 7 días mientras siga
igual y avisa una vez cuando todo se normaliza. Termina con código 1 si hay problemas, para que el Programador de
tareas lo muestre. Lo corren `scripts/actualizar.cmd` después de cada captura y `scripts/radar.cmd` los lunes: si la
tarea de avisos deja de correr pero la PC sigue prendida, el aviso llega igual.
"""

import argparse
import hashlib
import html
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from precio_entorno import make_webhook
from precio_entorno.contrato import OPERATIONS

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / 'data/local/actualizaciones.jsonl'
STATE = ROOT / 'data/local/salud.json'
MAX_DAYS = 3  # sin una corrida que termine (ok o parcial) en este plazo, se avisa
STOPPED_RUNS = 2  # un sitio detenido en esta cantidad de corridas seguidas se avisa
MAX_STALE_PCT = 50  # más de esta proporción de avisos vigentes sin ver hace 21 días
REMIND_DAYS = 7  # mientras los problemas sigan iguales, se recuerdan cada tantos días
ALERT_GRACE_HOURS = 24  # margen sobre la frecuencia del escenario de alertas antes de avisar que no terminó bien
MAKE_SUCCESS = 1  # estado de una ejecución que terminó bien en el registro de Make (3 es error)


def _when(text):
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def read_history(path=HISTORY):
    entries = []
    if not path.exists():
        return entries
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            entry = json.loads(line)
            entry['_cuando'] = _when(entry['fecha'])
        except (ValueError, KeyError, TypeError):
            continue
        entries.append(entry)
    return entries


def check_runs(entries, now, operations=OPERATIONS):
    """Problemas de la captura, uno por línea, en el orden en que conviene leerlos."""
    problems = []
    for operation in operations:
        problems += check_operation(entries, now, operation)
    return problems


def check_operation(entries, now, operation):
    """Problemas de la captura de una operación."""
    runs = sorted((e for e in entries if e.get('operacion') == operation), key=lambda e: e['_cuando'])
    if not runs:
        return [f'No hay ninguna corrida de {operation} en el historial.']
    problems = []
    finished = [e for e in runs if e.get('estado') in ('ok', 'parcial')]
    last_ok = finished[-1]['_cuando'] if finished else None
    if last_ok is None or now - last_ok > timedelta(days=MAX_DAYS):
        since = f'desde el {last_ok:%d/%m}' if last_ok else 'nunca'
        problems.append(f'La captura de {operation} no termina bien {since}: revisá la tarea «Actualizar avisos» '
                        'y que la PC esté prendida.')
    last = runs[-1]
    if last.get('estado') == 'error':
        problems.append(f"La última corrida de {operation} ({last['_cuando']:%d/%m %H:%M}) falló: "
                        f"{last.get('error') or 'sin detalle'}")
    recent = runs[-STOPPED_RUNS:]
    if len(recent) == STOPPED_RUNS:
        sites = set.intersection(*map(incomplete_sites, recent))
        for site in sorted(sites):
            reason = recent[-1]['sitios'][site].split(':', 1)[0]
            problems.append(f'{site} lleva {STOPPED_RUNS} o más corridas de {operation} sin completarse '
                            f'({reason}).')
    stale = (finished[-1].get('frescura') or {}) if finished else {}
    if stale.get('porcentaje_sin_ver', 0) > MAX_STALE_PCT:
        problems.append(f"En {operation}, {stale['porcentaje_sin_ver']} % de los avisos vigentes no se ven hace "
                        f"más de {stale.get('dias', 21)} días: la web no los muestra.")
    return problems


def incomplete_sites(entry):
    """Sitios que no terminaron completos en una corrida."""
    return {s for s, v in (entry.get('sitios') or {}).items() if v != 'completo'}


def check_make(scenarios):
    """`scenarios`: nombre → datos de Make (isActive, isinvalid). Falta un escenario o está apagado: problema."""
    from precio_entorno.make_escenarios import NAMES
    problems = []
    for key, label in (('busquedas', 'altas y bajas de alertas'), ('alertas', 'envío de alertas por correo')):
        scenario = scenarios.get(NAMES[key])
        if scenario is None:
            problems.append(f'En Make no existe el escenario «{NAMES[key]}» ({label}).')
        elif scenario.get('isinvalid'):
            problems.append(f'En Make, «{NAMES[key]}» ({label}) quedó inválido: suele ser una conexión vencida. '
                            'Reautorizala y volvé a activarlo.')
        elif not scenario.get('isActive'):
            problems.append(f'En Make, «{NAMES[key]}» ({label}) está apagado.')
    return problems


def check_alert_runs(logs, now):
    """`logs`: registro del escenario de alertas en Make. Sin una ejecución buena en su frecuencia (48 h) más
    ALERT_GRACE_HOURS: problema.

    Cubre lo que el correo de la corrida no ve: esa ruta solo corre si Make llegó al Actor."""
    from precio_entorno.make_escenarios import EVERY_TWO_DAYS, NAMES
    good = [_when(log['timestamp']) for log in logs
            if log.get('eventType') == 'EXECUTION_END' and log.get('status') == MAKE_SUCCESS]
    last = max(good, default=None)
    if last and now - last <= timedelta(seconds=EVERY_TWO_DAYS, hours=ALERT_GRACE_HOURS):
        return []
    since = f'desde el {last:%d/%m %H:%M} UTC' if last else f'en las últimas {len(logs)} entradas de su registro'
    return [f'En Make, «{NAMES["alertas"]}» no termina bien {since}: nadie recibe alertas. '
            'Revisá el historial del escenario.']


def check_blueprints(found):
    """Que lo publicado en Make sea lo que genera make_escenarios.py: un cambio a mano en Make no tiene prueba."""
    from precio_entorno.ajustes import variable
    from precio_entorno.make_escenarios import NAMES, drift, find_hook, generated, published
    team_email, target = variable('MAKE_EQUIPO_EMAIL'), find_hook()
    if not team_email or not target:
        return ['No se pudo comparar Make con make_escenarios.py: '
                + ('falta MAKE_EQUIPO_EMAIL.' if not team_email else 'no existe el webhook de búsquedas.')]
    problems = []
    for key in ('busquedas', 'alertas'):
        scenario = found.get(NAMES[key])
        changed = scenario and drift(published(scenario['id']), generated(key, target, team_email))
        if changed:
            problems.append(f'En Make, «{NAMES[key]}» no coincide con make_escenarios.py en los módulos '
                            f'{", ".join(map(str, changed))}: o se editó a mano en Make, o falta publicar con '
                            f'«python -m precio_entorno.make_escenarios actualizar-{key}».')
    return problems


def make_problems(now=None):
    try:
        from precio_entorno.make_escenarios import NAMES, execution_logs, scenarios
        found = scenarios()
        problems = check_make(found)
        alerts = found.get(NAMES['alertas'])
        if alerts and alerts.get('isActive') and not alerts.get('isinvalid'):
            problems += check_alert_runs(execution_logs(alerts['id']), now or datetime.now(timezone.utc))
        return problems + check_blueprints(found)
    except (SystemExit, OSError, ValueError, KeyError) as error:
        return [f'No se pudo consultar Make: {error}']


def message(problems, now):
    if problems:
        subject = f"Lüga: {len(problems)} {'problema' if len(problems) == 1 else 'problemas'} en la captura o las alertas"
        body = '<ul>' + ''.join(f'<li>{html.escape(p)}</li>' for p in problems) + '</ul>'
    else:
        subject = 'Lüga: la captura y las alertas volvieron a funcionar'
        body = '<p>No quedan problemas pendientes.</p>'
    footer = (f'<p style="color:#666;font-size:12px">Chequeo de salud del {now:%d/%m/%Y %H:%M} UTC '
              '(python -m precio_entorno.salud).</p>')
    return {'tipo': 'salud', 'asunto': subject, 'html': body + footer}


def should_send(problems, state, now):
    """Se escribe si cambió la lista de problemas, si siguen iguales hace REMIND_DAYS días o si se resolvieron."""
    signature = hashlib.sha256('\n'.join(sorted(problems)).encode('utf-8')).hexdigest()[:16]
    previous = state.get('firma')
    if signature == previous:
        sent = state.get('enviado')
        due = problems and (not sent or now - _when(sent) >= timedelta(days=REMIND_DAYS))
        return bool(due), signature
    # Sin problemas ahora: solo se avisa si antes los había (no en la primera corrida limpia).
    return bool(problems) or bool(previous and state.get('problemas')), signature


def check(now=None, history=HISTORY, make=make_problems):
    """`history=None` saltea la captura local: en GitHub Actions no está el historial de esta PC."""
    now = now or datetime.now(timezone.utc)
    return (check_runs(read_history(history), now) if history else []) + make()


def notify(problems, now, url, state_path=STATE, **send_options):
    """Manda el aviso si corresponde y lo anota en `state_path`. `send_options` va a make_webhook.send."""
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    send, signature = should_send(problems, state, now)
    if not send:
        return {'enviado': False, 'motivo': 'sin cambios desde el último aviso'}
    result = make_webhook.send(url, message(problems, now), **send_options)
    if result.get('enviado'):
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps({'firma': signature, 'enviado': now.isoformat(),
                                          'problemas': problems}, ensure_ascii=False, indent=1) + '\n',
                              encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--avisar', action='store_true', help='Manda el resultado al equipo por Make')
    parser.add_argument('--sin-make', action='store_true', help='No consulta el estado de los escenarios de Make')
    parser.add_argument('--sin-historial', action='store_true',
                        help='No revisa la captura local (para GitHub Actions, que no tiene data/local)')
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    problems = check(now, history=None if args.sin_historial else HISTORY,
                     make=(lambda: []) if args.sin_make else make_problems)
    print(f'{now:%Y-%m-%d %H:%M} UTC · ' + (f'{len(problems)} problemas:' if problems else 'sin problemas'))
    for problem in problems:
        print(f'- {problem}')
    if args.avisar:
        url = make_webhook.webhook_url(variable='MAKE_BUSQUEDAS_WEBHOOK_URL')
        if not url:
            parser.exit(1, 'Error: falta MAKE_BUSQUEDAS_WEBHOOK_URL en el entorno o en .env.\n')
        print(json.dumps(notify(problems, now, url), ensure_ascii=False))
    if problems:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
