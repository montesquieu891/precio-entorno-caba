"""Chequeo de salud: avisa al equipo cuando la captura deja de correr o algo del circuito de alertas se apaga.

Revisa:
1. el historial de `actualizar` (`data/local/actualizaciones.jsonl`): que cada operación haya corrido sin error en
   los últimos días, que ningún sitio lleve varias corridas seguidas detenido y cuántos avisos quedan sin ver;
2. en Make, que los escenarios de búsquedas y de alertas estén activos y válidos (el de alertas estuvo apagado tres
   semanas sin que nadie lo notara), que el de alertas haya terminado bien en su frecuencia más un día (hoy, 72 h):
   una corrida que falla antes de llegar al Actor (como el token vencido de D1) no le manda nada al equipo; y que lo
   publicado en Make coincida con lo que genera `make_escenarios.py`;
3. la capacidad (fase 5, docs/PERFORMANCE.md): que Make no pase el 80 % de sus créditos del mes, que la última
   corrida de alertas no se acerque a los 300 s en que Apify corta la espera de Make y que las búsquedas activas no
   se acerquen al tope de 200 que leen Make y el Actor. De la 201 en adelante quedarían sin alertas, sin error;
4. el modelo (`data/local/ciclo.json`, que deja `python -m entrenamiento.ciclo`): que el último ciclo no haya fallado,
   que no haya un candidato aprobado por la compuerta esperando publicación y que el modelo publicado no subestime ni
   sobrestime los avisos nuevos en más de 150 USD/m² de mediana.

Con `--sin-historial` saltea los puntos 1 y 4: así corre en GitHub Actions, con MAKE_API_TOKEN, MAKE_EQUIPO_EMAIL y
APIFY_ALERTAS_TOKEN como secretos (`.github/workflows/salud.yml`).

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
CYCLE = ROOT / 'data/local/ciclo.json'
PUBLISHED = ROOT / 'actores/analytics/src/modelo/evaluacion.json'
MAX_BIAS = 150  # USD/m²: sesgo mediano del modelo publicado en avisos nuevos antes de avisar
MAX_DAYS = 3  # sin una corrida que termine (ok o parcial) en este plazo, se avisa
STOPPED_RUNS = 2  # un sitio detenido en esta cantidad de corridas seguidas se avisa
MAX_STALE_PCT = 50  # más de esta proporción de avisos vigentes sin ver hace 21 días
REMIND_DAYS = 7  # mientras los problemas sigan iguales, se recuerdan cada tantos días
ALERT_GRACE_HOURS = 24  # margen sobre la frecuencia del escenario de alertas antes de avisar que no terminó bien
MAKE_SUCCESS = 1  # estado de una ejecución que terminó bien en el registro de Make (3 es error)
MAKE_CREDITS = 1000  # créditos por mes del plan Free de Make
CAPACITY_PCT = 80  # se avisa al llegar a esta proporción de un tope
# Make corre el Actor en modo sincrónico: Apify corta esa espera a los 300 s (el Actor sigue, marca los avisos como
# vistos y Make nunca lee el resultado) y Make Free corta la ejecución entera a los 5 minutos.
MAX_RUN_S = 240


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


def check_model(cycle=CYCLE, published=PUBLISHED):
    """Problemas del ciclo de reentrenamiento: falla, candidato sin publicar o sesgo alto en avisos nuevos."""
    if not cycle.exists():
        return []
    entry = json.loads(cycle.read_text(encoding='utf-8'))
    version = json.loads(published.read_text(encoding='utf-8')).get('version') if published.exists() else None
    problems = []
    if entry.get('estado') == 'error':
        problems.append(f"El ciclo de reentrenamiento falló: {entry.get('error') or 'sin detalle'}")
    if entry.get('estado') == 'candidato' and entry.get('candidato') != version:
        problems.append(f"Hay un modelo candidato ({entry['candidato']}) que supera al publicado en avisos nuevos: "
                        f"revisá su informe y publicalo con `empaquetar --candidato {entry['candidato']}`.")
    bias = ((entry.get('comparacion') or {}).get('deriva') or {}).get('sesgo_mediano_campeon')
    if bias is not None and abs(bias) > MAX_BIAS and entry.get('campeon') == version:
        problems.append(f'El modelo publicado tiene un sesgo mediano de {bias:+.0f} USD/m² en los avisos nuevos: '
                        'el mercado se movió; conviene reentrenar.')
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


def check_credits(used):
    """`used`: créditos de Make gastados en los últimos 30 días, sumando todos los escenarios."""
    if used * 100 < CAPACITY_PCT * MAKE_CREDITS:
        return []
    return [f'Make gastó {used:.0f} de los {MAKE_CREDITS} créditos del plan Free en los últimos 30 días. Cada corrida '
            'de alertas gasta 5 más 3 por búsqueda con avisos y 1 por aviso: pasá al plan Core o bajá la frecuencia '
            '(docs/PERFORMANCE.md, Capacity Model).']


def check_duration(logs):
    """`logs`: registro del escenario de alertas. Avisa si la última ejecución terminada pasó MAX_RUN_S."""
    ends = [log for log in logs if log.get('eventType') == 'EXECUTION_END' and log.get('duration')]
    last = max(ends, key=lambda log: log['timestamp'], default=None)
    if not last or last['duration'] <= MAX_RUN_S * 1000:
        return []
    return [f"La corrida de alertas del {_when(last['timestamp']):%d/%m %H:%M} UTC tardó {last['duration'] // 1000} s. "
            'A los 300 s Apify corta la espera de Make y esas alertas se pierden: bajá maxAvisosPorSitio en '
            'make_escenarios.py o revisá qué sitio se demora.']


def check_searches(count):
    """`count`: búsquedas que recibió la última corrida del Actor. Avisa cerca del tope que leen Make y el Actor."""
    from precio_entorno.actor_alertas import MAX_SEARCHES
    if count is None or count * 100 < CAPACITY_PCT * MAX_SEARCHES:
        return []
    return [f'Hay {count} búsquedas activas y Make y el Actor leen como máximo {MAX_SEARCHES}: las que pasen ese '
            'número no van a recibir alertas, sin ningún error. Hay que rediseñar el circuito (docs/PERFORMANCE.md, '
            'Capacity Model).']


def search_problems():
    """Cuenta las búsquedas activas en la última corrida del Actor (Make no las expone sin acceso a Sheets)."""
    from precio_entorno.apify_alertas import last_searches, token
    from precio_entorno.apify_analytics import Apify
    key = token()
    if not key:
        return ['No se pudo contar las búsquedas activas: falta APIFY_ALERTAS_TOKEN.']
    try:
        return check_searches(last_searches(Apify(key)))
    except (SystemExit, OSError, ValueError, KeyError) as error:
        return [f'No se pudo consultar Apify: {error}']


def make_problems(now=None):
    try:
        from precio_entorno.make_escenarios import NAMES, credits, execution_logs, scenarios
        found = scenarios()
        problems = check_make(found)
        alerts = found.get(NAMES['alertas'])
        if alerts and alerts.get('isActive') and not alerts.get('isinvalid'):
            logs = execution_logs(alerts['id'])
            problems += check_alert_runs(logs, now or datetime.now(timezone.utc)) + check_duration(logs)
        problems += check_credits(sum(credits(s['id']) for s in found.values()))
        return problems + check_blueprints(found) + search_problems()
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


def check(now=None, history=HISTORY, make=make_problems, cycle=CYCLE):
    """`history=None` saltea la captura local y el ciclo del modelo: en GitHub Actions no está esta PC."""
    now = now or datetime.now(timezone.utc)
    return (check_runs(read_history(history), now) + check_model(cycle) if history else []) + make()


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
