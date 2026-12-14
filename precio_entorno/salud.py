"""Chequeo de salud: avisa al equipo cuando la captura deja de correr o algo del circuito de alertas se apaga.

Revisa:
1. el historial de `actualizar` (`data/local/actualizaciones.jsonl`): que cada operación haya corrido sin error en
   los últimos días, que ningún sitio lleve varias corridas seguidas detenido y cuántos avisos quedan sin ver;
2. en Make, que los escenarios de búsquedas y de alertas estén activos y válidos (el de alertas estuvo apagado tres
   semanas sin que nadie lo notara), que el de alertas haya terminado bien en su frecuencia más un día (hoy, 72 h):
   una corrida que falla antes de llegar al Actor (como el token vencido de D1) no le manda nada al equipo; y que lo
   publicado en Make coincida con lo que genera `make_escenarios.py`;
   También, que exista en Apify el webhook que avisa a Make el fin de cada corrida (Make lanza el Actor sin
   esperarlo) y que su última entrega no haya fallado;
3. la capacidad (fase 5, docs/PERFORMANCE.md): que Make no pase el 80 % de sus créditos del mes y que las
   búsquedas activas no se acerquen al tope de 200 que leen Make y el Actor. De la 201 en adelante quedarían sin
   alertas, sin error;
4. los modelos de venta y de alquiler (`data/local/ciclo.json` y `ciclo-alquiler.json`, que deja
   `python -m entrenamiento.ciclo`). Avisa si:
   - el último ciclo falló, incluido un dataset que no cumple el contrato de datos;
   - hay un candidato aprobado por la compuerta esperando publicación;
   - el modelo publicado subestima o sobrestima los avisos nuevos en más del 5 % de mediana (sin el dato relativo,
     150 USD/m² en venta);
   - alguna variable clave tiene una deriva alta (PSI > 0,25);
   - una cola del rango publicado se aleja de lo nominal (10 %) más de 5 puntos, con un intervalo de Wilson que lo
     confirma;
   - una regla de calidad de datos subió más de 2 puntos desde el ciclo anterior;
   - el emparejador de duplicados quedó por debajo de su precisión objetivo en etiquetas posteriores a su ajuste.
   En la captura, además, avisa si una corrida trajo muchas más alertas que lo habitual (una fuente duplicada o un
   cambio de formato suelen verse así).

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
# Por operación: estado del último ciclo y evaluación del modelo publicado (alquiler no va al Actor).
MODELS = {'venta': (CYCLE, PUBLISHED),
          'alquiler': (CYCLE.with_name('ciclo-alquiler.json'), ROOT / 'data/processed/inferencia-alquiler/evaluacion.json')}
UNITS = {'venta': 'USD/m²', 'alquiler': 'ARS/m² por mes'}
MAX_BIAS = 150  # USD/m²: sesgo mediano en avisos nuevos, solo si el ciclo no informa el relativo (anteriores a D4)
MAX_BIAS_SHARE = 0.05  # sesgo mediano relativo al precio por m² mediano de los avisos nuevos
PSI_HIGH = 0.25
RANGE_TAIL, RANGE_TOLERANCE = 0.10, 0.05  # cada cola del rango P10–P90 y la tolerancia de la compuerta
ALERT_SURGE, ALERT_FLOOR, ALERT_BASELINE_RUNS = 5, 20, 8  # alertas > 5 × la mediana de las 8 corridas previas
MAX_DAYS = 3  # sin una corrida que termine (ok o parcial) en este plazo, se avisa
STOPPED_RUNS = 2  # un sitio detenido en esta cantidad de corridas seguidas se avisa
MAX_STALE_PCT = 50  # más de esta proporción de avisos vigentes sin ver hace 21 días
REMIND_DAYS = 7  # mientras los problemas sigan iguales, se recuerdan cada tantos días
ALERT_GRACE_HOURS = 24  # margen sobre la frecuencia del escenario de alertas antes de avisar que no terminó bien
MAKE_SUCCESS = 1  # estado de una ejecución que terminó bien en el registro de Make (3 es error)
MAKE_CREDITS = 1000  # créditos por mes del plan Free de Make
CAPACITY_PCT = 80  # se avisa al llegar a esta proporción de un tope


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
    problems += check_alert_surge(runs, operation)
    stale = (finished[-1].get('frescura') or {}) if finished else {}
    if stale.get('porcentaje_sin_ver', 0) > MAX_STALE_PCT:
        problems.append(f"En {operation}, {stale['porcentaje_sin_ver']} % de los avisos vigentes no se ven hace "
                        f"más de {stale.get('dias', 21)} días: la web no los muestra.")
    return problems


def check_alert_surge(runs, operation):
    """Una corrida con muchas más alertas que lo habitual: más de ALERT_SURGE veces la mediana de las corridas
    previas y al menos ALERT_FLOOR. Suele ser una fuente que se duplicó o que cambió su formato."""
    counts = [r['alertas'] for r in runs if isinstance(r.get('alertas'), int)]
    if len(counts) < 2:
        return []
    last, baseline = counts[-1], sorted(counts[-ALERT_BASELINE_RUNS - 1:-1])
    typical = baseline[len(baseline) // 2]
    if last < max(ALERT_FLOOR, ALERT_SURGE * typical):
        return []
    return [f'La última corrida de {operation} generó {last} alertas, contra una mediana de {typical} en las '
            'corridas anteriores: revisá si una fuente se duplicó o cambió su formato antes de que lleguen correos.']


def check_models(models=None):
    """Problemas de los ciclos de venta y de alquiler."""
    problems = []
    for operation, (cycle, published) in (models or MODELS).items():
        problems += check_model(cycle, published, operation)
    return problems


def check_model(cycle=CYCLE, published=PUBLISHED, operation='venta'):
    """Problemas del último ciclo de una operación (ver el punto 4 del docstring del módulo)."""
    if not cycle.exists():
        return []
    entry = json.loads(cycle.read_text(encoding='utf-8'))
    version = json.loads(published.read_text(encoding='utf-8')).get('version') if published.exists() else None
    label = 'reentrenamiento' if operation == 'venta' else f'reentrenamiento de {operation}'
    problems = []
    if entry.get('estado') == 'error':
        problems.append(f"El ciclo de {label} falló: {entry.get('error') or 'sin detalle'}")
    if entry.get('estado') == 'candidato' and entry.get('candidato') != version:
        how = (f"publicalo con `empaquetar --candidato {entry['candidato']}`" if operation == 'venta' else
               'copialo a data/processed/inferencia-alquiler y regenerá `valuaciones --operacion alquiler`')
        problems.append(f"Hay un modelo de {operation} candidato ({entry['candidato']}) que supera al publicado en "
                        f"avisos nuevos: revisá su informe y {how}.")
    comparison = entry.get('comparacion') or {}
    if entry.get('campeon') == version:
        problems += champion_problems(comparison, operation)
    return problems + monitor_problems(entry.get('monitores') or {}, operation)


def champion_problems(comparison, operation):
    """Sesgo, deriva y cobertura del modelo publicado medidos en los avisos nuevos del ciclo."""
    drift = comparison.get('deriva') or {}
    problems = []
    bias, share = drift.get('sesgo_mediano_campeon'), drift.get('sesgo_relativo_campeon')
    if bias is not None and (abs(share) > MAX_BIAS_SHARE if share is not None else abs(bias) > MAX_BIAS):
        detail = f' ({100 * share:+.1f} %)' if share is not None else ''
        problems.append(f'El modelo de {operation} publicado tiene un sesgo mediano de {bias:+.0f} {UNITS[operation]}'
                        f'{detail} en los avisos nuevos: el mercado se movió; conviene reentrenar.')
    high = {k: v for k, v in (drift.get('psi') or {}).items() if v is not None and v > PSI_HIGH}
    if high:
        problems.append(f"En {operation}, los avisos nuevos se alejan del entrenamiento en "
                        f"{', '.join(f'{k} (PSI {v})' for k, v in high.items())}: el modelo puede estar fuera de su dominio.")
    ranges = comparison.get('rangos_campeon') or {}
    for tail, text in (('debajo', 'por debajo'), ('encima', 'por encima')):
        low, high_ci = ranges.get(f'{tail}_ic95') or (None, None)
        if low is not None and (low > RANGE_TAIL + RANGE_TOLERANCE or high_ci < RANGE_TAIL - RANGE_TOLERANCE):
            problems.append(f"El rango publicado de {operation} deja {100 * ranges[tail]:.1f} % de los avisos nuevos "
                            f"{text} (esperado {100 * RANGE_TAIL:.0f} %): hay que recalibrarlo.")
    return problems


def monitor_problems(monitors, operation):
    """Calidad de datos que empeoró entre ciclos y precisión del emparejador en etiquetas nuevas."""
    problems = [f"En {operation}, «{rule}» pasó de {before} % a {now} % de los avisos desde el ciclo anterior: "
                'revisá si una fuente cambió su formato.'
                for rule, (before, now) in ((monitors.get('calidad') or {}).get('subas') or {}).items()]
    matcher = monitors.get('entidades') or {}
    upper = (matcher.get('precision_ic95') or [None, None])[1]
    if matcher.get('marcados', 0) >= 10 and upper is not None and upper < matcher['precision_objetivo']:
        problems.append(f"El emparejador de duplicados acierta {matcher['aciertos']} de {matcher['marcados']} pares "
                        f"en etiquetas nuevas (precisión {matcher['precision']}, objetivo "
                        f"{matcher['precision_objetivo']}): reajustalo con `python -m entrenamiento.entidades`.")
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
            'de alertas gasta unos 7 más 3 por búsqueda con avisos y 1 por aviso: pasá al plan Core o bajá la frecuencia '
            '(docs/PERFORMANCE.md, Capacity Model).']


def check_run_webhook(webhook, dispatch):
    """`webhook`: el webhook de Apify que avisa a Make el fin de cada corrida (o None); `dispatch`: el estado de su
    última entrega. Sin él, Make lanza el Actor pero nadie lee el resultado: no sale ningún correo, sin error."""
    from precio_entorno.make_escenarios import NAMES
    if not webhook:
        return ['En Apify no existe el webhook que avisa a Make el fin de cada corrida de alertas: el Actor corre pero '
                'no sale ningún correo. Crealo con «python -m precio_entorno.make_escenarios actualizar-alertas».']
    if dispatch == 'FAILED':
        return [f'La última entrega del webhook de Apify a «{NAMES["busquedas"]}» falló: esa corrida no mandó sus '
                'correos. Revisá que el escenario esté activo y la URL del webhook.']
    return []


def webhook_problems():
    from precio_entorno.apify_alertas import find_webhook, last_dispatch, token
    from precio_entorno.apify_analytics import Apify
    key = token()
    if not key:
        return ['No se pudo revisar el webhook de las corridas: falta APIFY_ALERTAS_TOKEN.']
    try:
        api = Apify(key)
        webhook = find_webhook(api)
        return check_run_webhook(webhook, webhook and last_dispatch(api, webhook['id']))
    except (SystemExit, OSError, ValueError, KeyError) as error:
        return [f'No se pudo consultar Apify: {error}']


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
            problems += check_alert_runs(logs, now or datetime.now(timezone.utc))
        problems += check_credits(sum(credits(s['id']) for s in found.values()))
        return problems + check_blueprints(found) + search_problems() + webhook_problems()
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


def check(now=None, history=HISTORY, make=make_problems, models=None):
    """`history=None` saltea la captura local y los ciclos de los modelos: en GitHub Actions no está esta PC."""
    now = now or datetime.now(timezone.utc)
    return (check_runs(read_history(history), now) + check_models(models) if history else []) + make()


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
